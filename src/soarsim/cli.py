"""SoarSim engineering CLI for glider validation, virtual test flights, and replay."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import typer

from soarsim.airfoils import validate_airfoil
from soarsim.classes import CLASS_RULES, carbon_stock_mass_kg
from soarsim.schema import (
    Design, body_to_frame, design_error_lines, design_from_yaml, design_version, frame_axes_text,
)
from soarsim.stability import layout_report, stability_report, trim_report
from soarsim.structure import ValidationResult, validate_design
from soarsim.viewer import generate_replay_html
from soarsim.wind import DEV_WIND_PROFILES, get_wind_profile

app = typer.Typer(
    name="soarsim",
    help="Built-up balsa glider static verifier, 6-DoF virtual test field, and 3D replay utility.",
    no_args_is_help=True,
)

TELEMETRY_COLUMNS = (
    "t",
    "x",
    "y",
    "z",
    "vx",
    "vy",
    "vz",
    "roll_deg",
    "pitch_deg",
    "yaw_deg",
    "p_dps",
    "q_dps",
    "r_dps",
    "airspeed",
    "alpha_deg",
    "beta_deg",
    "load_factor_g",
    "peak_stress_ratio",
)


def _resolve_ledger_path() -> Optional[Path]:
    """Return external ledger path if configured via SOARSIM_LEDGER_PATH, or local fallback."""
    env_path = os.environ.get("SOARSIM_LEDGER_PATH")
    if env_path:
        return Path(env_path)
    local_path = Path(".soarsim") / "ledger.json"
    if local_path.exists():
        return local_path
    return None


def _read_ledger(ledger_path: Path) -> dict[str, Any]:
    if not ledger_path.exists():
        raise FileNotFoundError(f"Flight ledger not found at {ledger_path}")
    return json.loads(ledger_path.read_text(encoding="utf-8"))


def _write_ledger(ledger_path: Path, data: dict[str, Any]) -> None:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = ledger_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp_path.replace(ledger_path)


TERMINAL_EVENT_TYPES = ("ground_contact", "time_limit", "numerical_failure", "airframe_destroyed")


def _ledger_sidecar_dir(ledger_path: Path, kind: str) -> Path:
    """Directory next to the ledger (never inside the workspace) for flight records or the locked entry."""
    return ledger_path.parent / f"{ledger_path.stem}_{kind}"


def design_digest(data: bytes) -> str:
    """SHA-256 of a design file's bytes, with line endings normalized so the same design
    written on Windows and on Linux has the same digest."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _termination_of(sim_result: Any, events: list[dict[str, Any]]) -> str:
    """How the flight ended, from the simulator's own record (never guessed from the last row)."""
    term = getattr(sim_result, "termination", None)
    if isinstance(term, str) and term:
        return term
    for ev in reversed(events):
        et = str(ev.get("type", ev.get("event_type", ev.get("event", "")))).lower()
        if et in TERMINAL_EVENT_TYPES:
            return et
        if et in {"impact", "landing"}:
            return "ground_contact"
    return "unknown"


def _ledger_class() -> str | None:
    """The construction class of this workspace's ledger (None if there is no ledger or no class)."""
    ledger_path = _resolve_ledger_path()
    ledger = _read_ledger(ledger_path) if ledger_path and ledger_path.is_file() else {}
    return ledger.get("construction_class")


def _run_static_validation(design_bytes: bytes) -> tuple[Design, ValidationResult]:
    # Every command here refuses a v1 file with no `frame` key, so a design written from scratch
    # cannot silently be read in the legacy body frame. A v2 file is always in the station frame.
    ledger_path = _resolve_ledger_path()
    ledger = _read_ledger(ledger_path) if ledger_path and ledger_path.is_file() else {}
    design = design_from_yaml(design_bytes.decode("utf-8"), require_frame=True,
                              expected_version=ledger.get("design_version"))
    res = validate_design(design, airfoil_validator=validate_airfoil,
                          allowed_construction=ledger.get("construction_class"))
    return design, res


def _refuse_design(exc: Exception, headline: str = "Validation: FAIL") -> typer.Exit:
    """Report a file that could not be read as a design, one line per problem, and return the exit to raise."""
    lines = "".join(f"\n    - {line}" for line in design_error_lines(exc))
    typer.echo(f"{headline}\n  Errors:{lines}", err=True)
    return typer.Exit(code=1)


def _layout_and_stability_lines(design: Design, res: ValidationResult) -> list[str]:
    """Where the parts sit and whether the glider is statically stable, in the file's own frame."""
    layout = layout_report(res)
    if layout is None:
        return []

    def x_of(x_body: float) -> float:
        return body_to_frame((x_body, 0.0, 0.0), design.frame)[0]

    main_wing = " + ".join(repr(name) for name in layout.main_surfaces)
    lines = [f"  Layout   : nose at x={x_of(layout.nose_x_m):+.4f} m, tail at x={x_of(layout.tail_x_m):+.4f} m"]
    width = max(len(sf.name) for sf in layout.surfaces)
    for sf in layout.surfaces:
        tag = " (main wing)" if sf.is_main else ""
        if design_version(design) == 2:
            # A v2 surface follows a spar path and has no root: quote its fore-aft extent.
            where = f"foremost LE x={x_of(sf.le_front_x_m):+.4f}, aftmost TE x={x_of(sf.te_aft_x_m):+.4f} m"
        else:
            where = f"root LE x={x_of(sf.root_le_m[0]):+.4f}, root TE x={x_of(sf.root_te_m[0]):+.4f} m"
        lines.append(f"    {sf.name:<{width}} : {where}, area={sf.area_m2:.4f} m^2{tag}")
    if layout.cg_frac_mac is not None:
        lines.append(
            f"  Balance  : CG at {layout.cg_frac_mac * 100:+.1f}% MAC of {main_wing} "
            f"(MAC={layout.mac_m:.4f} m, MAC LE x={x_of(layout.mac_le_x_m):+.4f} m)"
        )

    trim = None
    try:
        from soarsim.aero import AeroModel

        aero_model = AeroModel.from_design(design, res)
        stab = stability_report(design, res, layout, aero_model)
        if design_version(design) == 2:
            trim = trim_report(design, res, aero_model)
    except Exception as exc:  # the aerodynamic model could not be built for this geometry
        lines.append(f"  Stability: not available ({type(exc).__name__}: {exc})")
        return lines
    if stab is None:
        lines.append("  Stability: not available (the design generates no usable lift slope)")
        return lines

    np_mac = f" ({stab.neutral_point_frac_mac * 100:+.1f}% MAC)" if stab.neutral_point_frac_mac is not None else ""
    pitch = "stable" if stab.pitch_stable else "UNSTABLE: the CG is aft of the neutral point"
    yaw = "stable" if stab.yaw_stable else "UNSTABLE: the side area acts ahead of the CG"
    lines.append(
        f"  Stability: at {stab.airspeed_mps:.1f} m/s, neutral point x={x_of(stab.neutral_point_x_m):+.4f} m{np_mac}"
    )
    lines.append(f"    pitch : static margin {stab.static_margin_frac_mac * 100:+.1f}% MAC ({pitch})")
    lines.append(f"    yaw   : Cn_beta {stab.cn_beta_per_rad:+.4f} /rad ({yaw}, on the area and span of {main_wing})")
    if trim is not None and trim.alpha_deg is None:
        lines.append(f"  Trim     : at launch speed {trim.airspeed_mps:.1f} m/s, no stable trim in the attached-flow range")
    elif trim is not None:
        lines.append(
            f"  Trim     : at launch speed {trim.airspeed_mps:.1f} m/s, angle of attack {trim.alpha_deg:+.1f} deg, "
            f"lift {trim.lift_over_weight:+.2f} x weight"
        )
    return lines


def _print_validation_summary(design: Design, res: ValidationResult) -> None:
    status = "PASS" if res.valid else "FAIL"
    typer.echo(f"Validation: {status} ({design.name})")
    typer.echo(f"  Frame    : {design.frame} ({frame_axes_text(design.frame)})")
    if res.structural_model is None:
        typer.echo("  Mass, CG, size and stability are not known until the errors below are fixed.")
    else:
        _print_numbers(design, res)
    if res.warnings:
        typer.echo("  Warnings:")
        for w in res.warnings:
            typer.echo(f"    - {w}")
    if res.errors:
        typer.echo("  Errors:")
        for e in res.errors:
            typer.echo(f"    - {e}")


def _print_numbers(design: Design, res: ValidationResult) -> None:
    """What an assembled design weighs, how big it is and how it balances."""
    cg = body_to_frame(res.cg_m, design.frame)
    typer.echo(
        f"  Envelope : span={res.span_m:.3f} m, length={res.length_m:.3f} m, "
        f"wing_area={res.total_wing_area_m2:.4f} m^2"
    )
    typer.echo(
        f"  Mass/CG  : mass={res.mass_kg * 1000:.2f} g ({res.mass_kg:.5f} kg), "
        f"CG=({cg[0]:+.4f}, {cg[1]:+.4f}, {cg[2]:+.4f}) m"
    )
    ixx, iyy, izz = res.inertia_kg_m2[0][0], res.inertia_kg_m2[1][1], res.inertia_kg_m2[2][2]
    typer.echo(
        f"  Inertia  : Ixx={ixx:.6f}, Iyy={iyy:.6f}, Izz={izz:.6f} kg*m^2"
    )
    if design_version(design) == 2:
        carbon_g = carbon_stock_mass_kg(design) * 1000
        rules = CLASS_RULES.get(_ledger_class() or "open")
        limit = f" (limit {rules.carbon_limit_g:g} g in class {rules.name})" if rules and rules.carbon_limit_g is not None else ""
        typer.echo(f"  Carbon   : {carbon_g:.2f} g of carbon stock{limit}")
    typer.echo(
        f"  Launch   : speed={design.launch.speed_mps:.2f} m/s "
        f"(v_max={res.max_launch_speed_mps:.2f} m/s), "
        f"elevation={design.launch.elevation_deg:.1f} deg"
    )
    for line in _layout_and_stability_lines(design, res):
        typer.echo(line)


def _apply_sensor_noise(rows: list[dict[str, float]], seed: int) -> list[dict[str, str]]:
    """Corrupt ground-truth telemetry with realistic IMU/baro/GPS/pitot noise and blank alpha/beta."""
    import numpy as np

    rng = np.random.default_rng(seed)
    # Slow sensor biases per flight (typical MEMS IMU + pitot + baro)
    b_p, b_q, b_r = rng.normal(0.0, 0.4, size=3)  # deg/s gyro bias
    b_baro = float(rng.normal(0.0, 0.08))  # m baro offset
    b_pitot = float(rng.normal(0.0, 0.12))  # m/s pitot offset

    noisy_rows: list[dict[str, str]] = []
    for r in rows:
        out_r: dict[str, str] = {}
        out_r["t"] = f"{r['t']:.6f}"
        out_r["x"] = f"{r['x'] + float(rng.normal(0.0, 0.12)):.6f}"
        out_r["y"] = f"{r['y'] + float(rng.normal(0.0, 0.12)):.6f}"
        out_r["z"] = f"{max(0.0, r['z'] + b_baro + float(rng.normal(0.0, 0.08))):.6f}"
        out_r["vx"] = f"{r['vx'] + float(rng.normal(0.0, 0.15)):.6f}"
        out_r["vy"] = f"{r['vy'] + float(rng.normal(0.0, 0.15)):.6f}"
        out_r["vz"] = f"{r['vz'] + float(rng.normal(0.0, 0.15)):.6f}"
        out_r["roll_deg"] = f"{r['roll_deg'] + float(rng.normal(0.0, 0.7)):.6f}"
        out_r["pitch_deg"] = f"{r['pitch_deg'] + float(rng.normal(0.0, 0.7)):.6f}"
        out_r["yaw_deg"] = f"{r['yaw_deg'] + float(rng.normal(0.0, 1.0)):.6f}"
        out_r["p_dps"] = f"{r['p_dps'] + b_p + float(rng.normal(0.0, 1.8)):.6f}"
        out_r["q_dps"] = f"{r['q_dps'] + b_q + float(rng.normal(0.0, 1.8)):.6f}"
        out_r["r_dps"] = f"{r['r_dps'] + b_r + float(rng.normal(0.0, 1.8)):.6f}"
        out_r["airspeed"] = f"{max(0.0, r['airspeed'] + b_pitot + float(rng.normal(0.0, 0.22))):.6f}"
        # No direct AoA/sideslip vane on a lightweight hand-launched glider in noisy-sensor mode
        out_r["alpha_deg"] = ""
        out_r["beta_deg"] = ""
        out_r["load_factor_g"] = f"{r['load_factor_g'] + float(rng.normal(0.0, 0.05)):.6f}"
        out_r["peak_stress_ratio"] = f"{max(0.0, r['peak_stress_ratio'] + float(rng.normal(0.0, 0.015))):.6f}"
        noisy_rows.append(out_r)
    return noisy_rows


def _write_flight_outputs(
    out_dir: Path,
    sim_result: Any,
    wind_name: str,
    *,
    noisy_sensors: bool = False,
    noise_seed: int = 0,
) -> tuple[Path, Path, dict[str, Any]]:
    """Write strictly raw physical telemetry.csv and physical-only events.json.

    The returned last-row dict also carries ``_termination`` (how the flight ended).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "telemetry.csv"
    events_path = out_dir / "events.json"

    # Extract rows from telemetry list or columnar arrays
    rows: list[dict[str, float]] = []
    telemetry = getattr(sim_result, "telemetry", None)
    if telemetry is None:
        telemetry = getattr(sim_result, "frames", None)

    if isinstance(telemetry, list):
        for item in telemetry:
            if isinstance(item, dict):
                rows.append({col: float(item.get(col, 0.0)) for col in TELEMETRY_COLUMNS})
            else:
                rows.append({col: float(getattr(item, col, 0.0)) for col in TELEMETRY_COLUMNS})
    elif hasattr(sim_result, "t"):
        n = len(sim_result.t)
        for i in range(n):
            row: dict[str, float] = {}
            for col in TELEMETRY_COLUMNS:
                arr = getattr(sim_result, col, None)
                row[col] = float(arr[i]) if arr is not None else 0.0
            rows.append(row)

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(TELEMETRY_COLUMNS))
        writer.writeheader()
        if noisy_sensors:
            for nr in _apply_sensor_noise(rows, noise_seed):
                writer.writerow(nr)
        else:
            for r in rows:
                writer.writerow({k: f"{v:.6f}" for k, v in r.items()})

    # Filter events to purely physical hardware/contact fields
    raw_events = getattr(sim_result, "events", None) or []
    clean_events: list[dict[str, Any]] = []
    for ev in raw_events:
        ev_d = dict(ev) if isinstance(ev, dict) else dict(getattr(ev, "__dict__", {}))
        clean_events.append(ev_d)

    last_row = rows[-1] if rows else {"t": 0.0, "x": 0.0, "y": 0.0, "z": 0.0}
    # The simulator records how the flight ended (ground contact, logger time limit, ...).
    # Nothing is added here: a flight that never touched down must not log a ground contact.
    termination = _termination_of(sim_result, clean_events)

    events_payload = {
        "wind_profile": wind_name,
        "events": clean_events,
    }
    events_path.write_text(json.dumps(events_payload, indent=2), encoding="utf-8")
    last_row = dict(last_row)
    last_row["_termination"] = termination  # type: ignore[assignment]
    return csv_path, events_path, last_row


def _execute_sim(design: Design, val_res: ValidationResult, wind_field: Any) -> Any:
    """Build aerodynamic model and run 6-DoF simulation."""
    from soarsim.aero import AeroModel
    from soarsim.sim import simulate_flight

    aero_model = AeroModel.from_design(design, val_res)
    return simulate_flight(design, wind_field, validation=val_res, aero_model=aero_model)


@app.command("validate")
def validate_cmd(
    design_path: Path = typer.Argument(..., exists=True, readable=True, help="Path to design.yaml."),
) -> None:
    """Run pre-flight static verification, mass/CG/inertia integration, and launch-limit checks."""
    try:
        design, res = _run_static_validation(design_path.read_bytes())
    except Exception as exc:
        raise _refuse_design(exc)

    _print_validation_summary(design, res)
    if not res.valid:
        raise typer.Exit(code=1)


@app.command("fly")
def fly_cmd(
    design_path: Path = typer.Argument(..., exists=True, readable=True, help="Path to design.yaml."),
    wind: str = typer.Option("calm", "--wind", "-w", help="Field wind profile (calm, light_breeze, crosswind, gusty, thermal, storm)."),
    out: Path = typer.Option(Path("runs/run_01"), "--out", "-o", help="Output directory for design.yaml, telemetry.csv and events.json."),
    noisy_sensors: bool = typer.Option(False, "--noisy-sensors", help="Simulate noisy IMU/baro/GPS/pitot logger (no direct alpha/beta)."),
) -> None:
    """Run a 6-DoF virtual test flight and log raw sensor telemetry and physical events."""
    if wind not in DEV_WIND_PROFILES:
        valid = ", ".join(sorted(DEV_WIND_PROFILES))
        typer.echo(f"Error: Unknown wind profile {wind!r}. Available: {valid}", err=True)
        raise typer.Exit(code=1)

    ledger_path = _resolve_ledger_path()
    ledger_data: dict[str, Any] | None = None
    if ledger_path is not None:
        ledger_data = _read_ledger(ledger_path)
        budget = int(ledger_data.get("flight_budget", 0))
        used = int(ledger_data.get("flights_used", 0))
        if ledger_data.get("submitted"):
            typer.echo("The final design is already locked; no further test flights are possible.", err=True)
            raise typer.Exit(code=1)
        if budget <= 0:
            typer.echo("Virtual test flights are disabled in this workspace (flight_budget=0).", err=True)
            raise typer.Exit(code=1)
        if used >= budget:
            typer.echo(f"Test-flight budget exhausted ({used}/{budget} flights used).", err=True)
            raise typer.Exit(code=1)

    try:
        design_bytes = design_path.read_bytes()
        design, res = _run_static_validation(design_bytes)
    except Exception as exc:
        raise _refuse_design(exc, "Pre-flight check failed")

    if not res.valid:
        _print_validation_summary(design, res)
        raise typer.Exit(code=1)

    # A flight costs a credit, so say here too what `validate` would have warned about.
    for warning in res.warnings:
        typer.echo(f"Warning: {warning}")

    # Only replace an earlier flight snapshot. An output directory may also
    # contain the working design, especially when flying a different input file.
    snapshot = out / "design.yaml"
    previous_flight = (out / "telemetry.csv").is_file() and (out / "events.json").is_file()
    if snapshot.is_symlink() or (snapshot.exists() and (
        not previous_flight or not snapshot.is_file() or snapshot.samefile(design_path) or out.resolve() == Path.cwd()
    )):
        typer.echo(f"Error: {snapshot} already contains a design. Choose a separate --out directory.", err=True)
        raise typer.Exit(code=1)

    wind_field = get_wind_profile(wind)
    sim_result = _execute_sim(design, res, wind_field)
    use_noisy = noisy_sensors or bool(ledger_data and ledger_data.get("noisy_sensors", False))
    n_seed = int(wind_field.seed) + 1000 * (int(ledger_data.get("flights_used", 0)) if ledger_data else 0)
    out.mkdir(parents=True, exist_ok=True)
    snapshot.write_bytes(design_bytes)
    csv_path, events_path, last_row = _write_flight_outputs(
        out, sim_result, wind, noisy_sensors=use_noisy, noise_seed=n_seed
    )

    termination = str(last_row.get("_termination", "unknown"))
    structural_failure = bool(getattr(sim_result, "structural_failure", False))

    remaining_msg = ""
    if ledger_path is not None and ledger_data is not None:
        run_index = int(ledger_data.get("flights_used", 0)) + 1
        # Keep the exact airframe and logs of this flight next to the ledger, outside the
        # workspace, so later edits to design.yaml or a reused --out directory cannot change
        # what this flight is on record as having been.
        record_dir = _ledger_sidecar_dir(ledger_path, "flights") / f"flight_{run_index:03d}"
        record_rel: str | None = None
        try:
            record_dir.mkdir(parents=True, exist_ok=True)
            (record_dir / "design.yaml").write_bytes(design_bytes)
            shutil.copyfile(csv_path, record_dir / "telemetry.csv")
            shutil.copyfile(events_path, record_dir / "events.json")
            record_rel = str(record_dir.relative_to(ledger_path.parent))
        except OSError:
            record_rel = None
        ledger_data["flights_used"] = run_index
        ledger_data.setdefault("runs", []).append(
            {
                "run_index": run_index,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "design": str(design_path),
                "wind": wind,
                "out_dir": str(out),
                "design_name": design.name,
                "design_sha256": design_digest(design_bytes),
                "record_dir": record_rel,
                "termination": termination,
                "structural_failure": structural_failure,
                "t_end_s": round(float(last_row["t"]), 4),
                "x_end_m": round(float(last_row["x"]), 4),
                "y_end_m": round(float(last_row["y"]), 4),
                "z_end_m": round(float(last_row["z"]), 4),
            }
        )
        _write_ledger(ledger_path, ledger_data)
        rem = int(ledger_data["flight_budget"]) - int(ledger_data["flights_used"])
        remaining_msg = f" | Credits remaining: {rem}/{ledger_data['flight_budget']}"

    pos = f"({last_row['x']:.2f}, {last_row['y']:.2f}, {last_row['z']:.2f}) m"
    if termination in ("ground_contact", "unknown"):
        outcome = f"Flight complete ({design.name}, wind={wind}): t={last_row['t']:.2f} s, landing={pos}"
    elif termination == "time_limit":
        outcome = (
            f"Flight ended without landing ({design.name}, wind={wind}): flight-logger time limit reached at "
            f"t={last_row['t']:.2f} s, still airborne at {pos}"
        )
    elif termination == "airframe_destroyed":
        outcome = (
            f"Flight ended in the air ({design.name}, wind={wind}): the airframe broke up completely at "
            f"t={last_row['t']:.2f} s, last position={pos}"
        )
    else:
        outcome = (
            f"Flight ended without landing ({design.name}, wind={wind}): the flight logger lost a valid "
            f"state at t={last_row['t']:.2f} s, last position={pos}"
        )
    typer.echo(f"{outcome}{remaining_msg}")
    typer.echo(f"  Design   : {snapshot}")
    typer.echo(f"  Telemetry: {csv_path}")
    typer.echo(f"  Events   : {events_path}")


@app.command("submit")
def submit_cmd(
    design_path: Path = typer.Argument(..., exists=True, readable=True, help="Path to final design.yaml."),
    out: Path = typer.Option(Path("submission.json"), "--out", "-o", help="Submission manifest path."),
) -> None:
    """Validate and lock the final glider design submission."""
    ledger_path = _resolve_ledger_path()
    ledger_data: dict[str, Any] | None = None
    if ledger_path is not None and ledger_path.exists():
        ledger_data = _read_ledger(ledger_path)
        if ledger_data.get("submitted"):
            typer.echo("Submission rejected: a final design is already locked for this session.", err=True)
            raise typer.Exit(code=1)

    try:
        design_bytes = design_path.read_bytes()
        design, res = _run_static_validation(design_bytes)
    except Exception as exc:
        raise _refuse_design(exc, "Submission rejected")

    if not res.valid:
        _print_validation_summary(design, res)
        raise typer.Exit(code=1)

    design_sha = design_digest(design_bytes)
    manifest = {
        "design_version": design_version(design),
        "design_name": design.name,
        "design_path": str(design_path.resolve()),
        "design_sha256": design_sha,
        "submitted_at_utc": datetime.now(timezone.utc).isoformat(),
        "mass_kg": round(res.mass_kg, 6),
        "frame": design.frame,
        "cg_m": [round(c, 5) for c in body_to_frame(res.cg_m, design.frame)],
        "v_max_mps": round(res.max_launch_speed_mps, 4),
        "launch": {
            "elevation_deg": design.launch.elevation_deg,
            "speed_mps": design.launch.speed_mps,
        },
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    if ledger_path is not None and ledger_data is not None:
        # Freeze the exact bytes that were submitted next to the ledger, outside the workspace.
        # That copy, not the editable file in the workspace, is the entry of record.
        frozen_dir = _ledger_sidecar_dir(ledger_path, "submission")
        frozen_dir.mkdir(parents=True, exist_ok=True)
        frozen_path = frozen_dir / "design.yaml"
        frozen_path.write_bytes(design_bytes)
        ledger_data["submitted"] = True
        ledger_data["submission_path"] = str(design_path.resolve())
        ledger_data["manifest_path"] = str(out.resolve())
        ledger_data["submission"] = {
            "kind": "explicit",
            "design_name": design.name,
            "design_sha256": design_sha,
            "frozen_design": str(frozen_path.relative_to(ledger_path.parent)),
            "submitted_at_utc": manifest["submitted_at_utc"],
            "flights_used": int(ledger_data.get("flights_used", 0)),
        }
        _write_ledger(ledger_path, ledger_data)

    typer.echo(f"Submission locked: {design.name} -> {out}")


@app.command("replay")
def replay_cmd(
    design_path: Path = typer.Argument(..., exists=True, readable=True, help="Path to design.yaml."),
    wind: str = typer.Option("calm", "--wind", "-w", help="Field wind profile (calm, light_breeze, crosswind, gusty)."),
    out: Path = typer.Option(Path("replay.html"), "--out", "-o", help="Output HTML replay file."),
) -> None:
    """Simulate a flight and generate an interactive 3D HTML replay viewer."""
    if wind not in DEV_WIND_PROFILES:
        valid = ", ".join(sorted(DEV_WIND_PROFILES))
        typer.echo(f"Error: Unknown wind profile {wind!r}. Available: {valid}", err=True)
        raise typer.Exit(code=1)

    try:
        design, res = _run_static_validation(design_path.read_bytes())
    except Exception as exc:
        raise _refuse_design(exc)
    if not res.valid:
        _print_validation_summary(design, res)
        raise typer.Exit(code=1)

    wind_field = get_wind_profile(wind)
    sim_result = _execute_sim(design, res, wind_field)
    html_path = generate_replay_html(design, sim_result, wind_field, out, title=f"SoarSim Replay — {design.name} ({wind})")
    typer.echo(f"Interactive 3D replay generated: {html_path}")


if __name__ == "__main__":
    app()
