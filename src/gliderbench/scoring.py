"""Multi-seed evaluation and leaderboard metrics aggregation for GliderBench."""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

from gliderbench.seeds import HELD_OUT_SEEDS, SplitType, TrackType, WindSeed, get_eval_seeds
from soarsim.materials import GRAVITY_MPS2, RELEASE_HEIGHT_M, max_launch_speed
from soarsim.schema import Design, design_version, load_design


@dataclass
class SeedRunResult:
    """Evaluation outcome for a single held-out wind seed."""

    seed_id: int
    name: str
    regime: str
    seed: int
    mean_speed_mps: float
    heading_deg: float
    turbulence_intensity: float
    x_land_m: float
    y_land_m: float
    z_land_m: float
    score_m: float
    flight_time_s: float
    max_altitude_m: float
    effective_glide_ratio: float
    steady_glide_ratio: float
    structural_failure: bool
    break_component: str | None
    peak_stress_ratio: float
    # How the simulation ended: "ground_contact", "time_limit", "numerical_failure",
    # "airframe_destroyed", or "unknown" for results that did not record it.
    termination: str = "ground_contact"


# Terminations that are not a landing. A numerical failure scores zero: the simulator lost a
# valid state, so the last position it reported is not a distance the glider flew. A flight
# still airborne at the time limit keeps the distance it had covered by then.
ZERO_SCORE_TERMINATIONS = frozenset({"numerical_failure"})


@dataclass
class EvalScorecard:
    """Aggregated multi-seed benchmark scorecard for a glider submission."""

    design_name: str
    design_path: str | None
    valid: bool
    validation_errors: list[str]
    mass_kg: float
    cg_m: list[float]
    v_max_mps: float
    launch_speed_mps: float
    launch_elevation_deg: float
    n_seeds: int
    primary_score_m: float
    median_distance_m: float
    std_distance_m: float
    min_distance_m: float
    max_distance_m: float
    worst_seed_name: str | None
    best_seed_name: str | None
    median_seed_name: str | None
    structural_failure_rate: float
    mean_flight_time_s: float
    mean_effective_glide_ratio: float
    mean_steady_glide_ratio: float
    calm_steady_glide_ratio: float
    rms_lateral_drift_m: float
    regime_breakdown: dict[str, dict[str, float]] = field(default_factory=dict)
    seed_results: list[SeedRunResult] = field(default_factory=list)
    # Secondary metric: mean distance with every structurally failed flight counted as zero.
    intact_score_m: float = 0.0
    # How many seeds ended each way, e.g. {"ground_contact": 19, "time_limit": 1}.
    termination_counts: dict[str, int] = field(default_factory=dict)
    # What was evaluated, and with what.
    track: str | None = None
    split: str | None = None
    design_sha256: str | None = None
    # Frame the design file was written in: "station", or "body_frd" for files that predate it.
    design_frame: str | None = None
    simulator_fingerprint: str | None = None
    seed_set_fingerprint: str | None = None
    # Paired comparison against the starter design on the same seeds (see gliderbench.stats).
    vs_starter: dict[str, Any] | None = None
    design_version: int = 1

    def to_dict(self) -> dict[str, Any]:
        """Serialize the scorecard to a JSON-compatible dictionary."""
        return asdict(self)


def scorecard_from_dict(data: dict[str, Any]) -> EvalScorecard:
    """Rebuild a scorecard saved with ``to_dict`` (unknown keys are ignored)."""
    card_fields = set(EvalScorecard.__dataclass_fields__)
    seed_fields = set(SeedRunResult.__dataclass_fields__)
    kwargs = {k: v for k, v in data.items() if k in card_fields and k != "seed_results"}
    seeds = [SeedRunResult(**{k: v for k, v in row.items() if k in seed_fields}) for row in data.get("seed_results") or []]
    return EvalScorecard(seed_results=seeds, **kwargs)


def _extract_sim_metrics(sim_result: Any, launch_speed_mps: float) -> dict[str, Any]:
    """Normalize landing, altitude, stress, and break-event fields from a SimResult."""
    # Support either telemetry list of dicts/objects or columnar arrays
    telemetry = getattr(sim_result, "telemetry", None)
    if telemetry is None:
        telemetry = getattr(sim_result, "frames", None)

    if isinstance(telemetry, list) and telemetry:
        last = telemetry[-1]
        if isinstance(last, dict):
            x_land = float(last.get("x", 0.0))
            y_land = float(last.get("y", 0.0))
            z_land = float(last.get("z", 0.0))
            t_end = float(last.get("t", 0.0))
            max_alt = max(float(r.get("z", 0.0)) for r in telemetry)
            max_stress = max(float(r.get("peak_stress_ratio", 0.0)) for r in telemetry)
        else:
            x_land = float(getattr(last, "x", 0.0))
            y_land = float(getattr(last, "y", 0.0))
            z_land = float(getattr(last, "z", 0.0))
            t_end = float(getattr(last, "t", 0.0))
            max_alt = max(float(getattr(r, "z", 0.0)) for r in telemetry)
            max_stress = max(float(getattr(r, "peak_stress_ratio", 0.0)) for r in telemetry)
    elif hasattr(sim_result, "x") and hasattr(sim_result, "t"):
        xs = sim_result.x
        ys = sim_result.y
        zs = sim_result.z
        ts = sim_result.t
        x_land = float(xs[-1]) if len(xs) else 0.0
        y_land = float(ys[-1]) if len(ys) else 0.0
        z_land = float(zs[-1]) if len(zs) else 0.0
        t_end = float(ts[-1]) if len(ts) else 0.0
        max_alt = float(max(zs)) if len(zs) else 0.0
        stress_arr = getattr(sim_result, "peak_stress_ratio", None)
        max_stress = float(max(stress_arr)) if stress_arr is not None and len(stress_arr) else 0.0
    else:
        x_land = float(getattr(sim_result, "x_land_m", getattr(sim_result, "landing_x", 0.0)))
        y_land = float(getattr(sim_result, "y_land_m", getattr(sim_result, "landing_y", 0.0)))
        z_land = float(getattr(sim_result, "z_land_m", 0.0))
        t_end = float(getattr(sim_result, "flight_time_s", getattr(sim_result, "duration_s", 0.0)))
        max_alt = float(getattr(sim_result, "max_altitude_m", RELEASE_HEIGHT_M))
        max_stress = float(getattr(sim_result, "peak_stress_ratio", 0.0))

    raw_events = getattr(sim_result, "events", None) or []
    break_comp: str | None = None
    broken = False
    for ev in raw_events:
        ev_dict = ev if isinstance(ev, dict) else getattr(ev, "__dict__", {})
        ev_type = str(
            ev_dict.get("type", ev_dict.get("event_type", ev_dict.get("event", "")))
        ).lower()
        if ev_type in {"structural_failure", "structural_break", "break", "failure", "snap"}:
            broken = True
            break_comp = str(ev_dict.get("component", "unknown"))
            break

    termination = getattr(sim_result, "termination", None)
    if not isinstance(termination, str) or not termination:
        termination = "unknown"
        for ev in reversed(list(raw_events)):
            ev_dict = ev if isinstance(ev, dict) else getattr(ev, "__dict__", {})
            ev_type = str(ev_dict.get("type", ev_dict.get("event_type", ev_dict.get("event", "")))).lower()
            if ev_type in {"ground_contact", "impact", "landing"}:
                termination = "ground_contact"
                break
            if ev_type in {"time_limit", "numerical_failure", "airframe_destroyed"}:
                termination = ev_type
                break

    score_m = 0.0 if termination in ZERO_SCORE_TERMINATIONS else max(0.0, x_land)
    # Energy-height effective glide ratio: x_land / (z0 + v0^2 / (2g))
    energy_height = RELEASE_HEIGHT_M + (launch_speed_mps ** 2) / (2.0 * GRAVITY_MPS2)
    eff_glide = score_m / energy_height if energy_height > 0.0 else 0.0

    # Steady-state descending glide ratio: median horizontal speed / sink rate during calm attached descent
    steady_samples: list[float] = []
    if isinstance(telemetry, list) and telemetry:
        for r in telemetry:
            if isinstance(r, dict):
                t_r = float(r.get("t", 0.0))
                vx_r = float(r.get("vx", 0.0))
                vy_r = float(r.get("vy", 0.0))
                vz_r = float(r.get("vz", 0.0))
                alpha_r = abs(float(r.get("alpha_deg", 0.0)))
                q_r = abs(float(r.get("q_dps", 0.0)))
            else:
                t_r = float(getattr(r, "t", 0.0))
                vx_r = float(getattr(r, "vx", 0.0))
                vy_r = float(getattr(r, "vy", 0.0))
                vz_r = float(getattr(r, "vz", 0.0))
                alpha_r = abs(float(getattr(r, "alpha_deg", 0.0)))
                q_r = abs(float(getattr(r, "q_dps", 0.0)))
            if t_r >= 0.4 and vz_r < -0.15 and alpha_r < 14.0 and q_r < 35.0:
                vh = math.hypot(vx_r, vy_r)
                if vh > 1.0:
                    steady_samples.append(min(50.0, vh / (-vz_r)))
    steady_glide = statistics.median(steady_samples) if steady_samples else eff_glide

    return {
        "x_land_m": x_land,
        "y_land_m": y_land,
        "z_land_m": z_land,
        "score_m": score_m,
        "flight_time_s": t_end,
        "max_altitude_m": max_alt,
        "effective_glide_ratio": eff_glide,
        "steady_glide_ratio": steady_glide,
        "structural_failure": broken,
        "break_component": break_comp,
        "peak_stress_ratio": max_stress,
        "termination": termination,
    }


def _default_validate_and_prepare(
    design: Design,
    allowed_construction: str | None = None,
) -> tuple[Any, Any]:
    """Validate design and build reusable aerodynamic model for multi-seed simulation."""
    from soarsim.aero import AeroModel
    from soarsim.airfoils import validate_airfoil
    from soarsim.structure import validate_design

    val_res = validate_design(
        design,
        airfoil_validator=validate_airfoil,
        allowed_construction=allowed_construction,
    )
    if not val_res.valid:
        return val_res, None
    aero_model = AeroModel.from_design(design, val_res)
    return val_res, aero_model


def _default_simulate(design: Design, val_res: Any, aero_model: Any, wind_field: Any) -> Any:
    """Run one 6-DoF flight simulation."""
    from soarsim.sim import simulate_flight

    return simulate_flight(design, wind_field, validation=val_res, aero_model=aero_model)


def evaluate_design(
    design_or_path: Design | str | Path,
    seeds: Sequence[WindSeed] | None = None,
    *,
    track: TrackType = "standard",
    split: SplitType = "val",
    allowed_construction: str | None = None,
    sim_fn: Callable[[Design, Any, Any, Any], Any] | None = None,
    expected_version: int | None = None,
    return_sim_results: bool = False,
    require_frame: bool = False,
) -> EvalScorecard | tuple[EvalScorecard, dict[int, tuple[WindSeed, Any]]]:
    """Evaluate a glider design across held-out wind seeds for a track/split.

    Parameters
    ----------
    design_or_path:
        Parsed ``GliderDesign`` or path to a ``design.yaml`` file.
    seeds:
        Optional custom sequence of ``WindSeed`` instances (overrides ``track``/``split``).
    track:
        Environmental challenge track: ``"standard"``, ``"thermal"``, or ``"storm"``.
    split:
        Seed split for ``"standard"`` track: ``"val"`` (20 seeds) or ``"test"`` (30 private seeds).
    allowed_construction:
        Optional class enforcement: a v2 class id (``"chuck"``, ``"built_up"``, ``"foamie"``, ``"printed"``), a legacy
        build-method name for a v1 design (``"balsa_rib"``, ``"foamboard"``, ``"printed_pla"``), or None/``"open"``.
    sim_fn:
        Optional override simulation callable ``(design, val_res, aero_model, wind_field) -> sim_result``.
    return_sim_results:
        If True, also returns a mapping ``{seed_id: (WindSeed, sim_result)}`` for replay generation.
    require_frame:
        If True, a design file with no ``frame`` key is scored as unusable instead of being read
        in the legacy body frame. Set for runs whose workspace asked for the station frame.
    """
    from gliderbench.config import simulator_fingerprint
    from gliderbench.seeds import seed_set_fingerprint
    from soarsim.cli import design_digest

    eval_seeds = list(seeds) if seeds is not None else get_eval_seeds(track=track, split=split)
    provenance: dict[str, Any] = {
        "design_version": expected_version or 1,
        "track": track if seeds is None else None,
        "split": split if seeds is None else None,
        "design_sha256": None,
        "design_frame": None,
        "simulator_fingerprint": simulator_fingerprint(),
        "seed_set_fingerprint": seed_set_fingerprint(eval_seeds),
    }

    def _unusable(name: str, errors: list[str], path_str: str | None) -> Any:
        """Scorecard for a design that cannot be loaded at all: invalid, zero score."""
        bad = EvalScorecard(
            design_name=name, design_path=path_str, valid=False, validation_errors=errors,
            mass_kg=0.0, cg_m=[0.0, 0.0, 0.0], v_max_mps=0.0, launch_speed_mps=0.0, launch_elevation_deg=0.0,
            n_seeds=len(eval_seeds), primary_score_m=0.0, median_distance_m=0.0, std_distance_m=0.0,
            min_distance_m=0.0, max_distance_m=0.0, worst_seed_name=None, best_seed_name=None,
            median_seed_name=None, structural_failure_rate=0.0, mean_flight_time_s=0.0,
            mean_effective_glide_ratio=0.0, mean_steady_glide_ratio=0.0, calm_steady_glide_ratio=0.0,
            rms_lateral_drift_m=0.0, **provenance,
        )
        return (bad, {}) if return_sim_results else bad

    design_path_str: str | None = None
    if isinstance(design_or_path, (str, Path)):
        p = Path(design_or_path)
        design_path_str = str(p)
        # A missing or unparsable design is a property of the entry, not a harness crash:
        # it is scored as an invalid design.
        try:
            provenance["design_sha256"] = design_digest(p.read_bytes())
            design = load_design(p, require_frame=require_frame)
        except Exception as exc:
            return _unusable(p.stem, [f"Design could not be loaded: {type(exc).__name__}: {exc}"], design_path_str)
    else:
        design = design_or_path
    provenance["design_frame"] = design.frame

    version = design_version(design)
    if expected_version is not None and expected_version != version:
        return _unusable(design.name, [f"Expected design v{expected_version}, received v{version}"], design_path_str)
    provenance["design_version"] = version
    val_res, aero_model = _default_validate_and_prepare(design, allowed_construction=allowed_construction)

    mass_kg = float(getattr(val_res, "mass_kg", 0.0))
    cg_raw = getattr(val_res, "cg_m", getattr(val_res, "cg", [0.0, 0.0, 0.0]))
    cg_m = [float(cg_raw[0]), float(cg_raw[1]), float(cg_raw[2])]
    v_max = float(getattr(val_res, "v_max_mps", max_launch_speed(mass_kg) if mass_kg > 0 else 20.0))

    if not getattr(val_res, "valid", False):
        errs = list(getattr(val_res, "errors", ["Design failed static validation"]))
        card = EvalScorecard(
            design_name=design.name,
            design_path=design_path_str,
            valid=False,
            validation_errors=errs,
            mass_kg=mass_kg,
            cg_m=cg_m,
            v_max_mps=v_max,
            launch_speed_mps=design.launch.speed_mps,
            launch_elevation_deg=design.launch.elevation_deg,
            n_seeds=len(eval_seeds),
            primary_score_m=0.0,
            median_distance_m=0.0,
            std_distance_m=0.0,
            min_distance_m=0.0,
            max_distance_m=0.0,
            worst_seed_name=None,
            best_seed_name=None,
            median_seed_name=None,
            structural_failure_rate=0.0,
            mean_flight_time_s=0.0,
            mean_effective_glide_ratio=0.0,
            mean_steady_glide_ratio=0.0,
            calm_steady_glide_ratio=0.0,
            rms_lateral_drift_m=0.0,
            regime_breakdown={},
            seed_results=[],
            **provenance,
        )
        return (card, {}) if return_sim_results else card

    runner = sim_fn or _default_simulate
    seed_results: list[SeedRunResult] = []
    sim_artifacts: dict[int, tuple[WindSeed, Any]] = {}

    for s in eval_seeds:
        wf = s.to_wind_field()
        sim_res = runner(design, val_res, aero_model, wf)
        m = _extract_sim_metrics(sim_res, design.launch.speed_mps)
        sr = SeedRunResult(
            seed_id=s.seed_id,
            name=s.name,
            regime=s.regime,
            seed=s.seed,
            mean_speed_mps=s.mean_speed_mps,
            heading_deg=s.heading_deg,
            turbulence_intensity=s.turbulence_intensity,
            **m,
        )
        seed_results.append(sr)
        if return_sim_results:
            sim_artifacts[s.seed_id] = (s, sim_res)

    scores = [r.score_m for r in seed_results]
    n = len(seed_results)
    mean_score = statistics.fmean(scores) if n else 0.0
    med_score = statistics.median(scores) if n else 0.0
    std_score = statistics.pstdev(scores) if n > 1 else 0.0

    best_r = max(seed_results, key=lambda r: (r.score_m, -r.seed_id))
    worst_r = min(seed_results, key=lambda r: (r.score_m, r.seed_id))
    sorted_by_score = sorted(seed_results, key=lambda r: (r.score_m, r.seed_id))
    med_r = sorted_by_score[n // 2]

    break_rate = sum(1 for r in seed_results if r.structural_failure) / n if n else 0.0
    intact_score = statistics.fmean(0.0 if r.structural_failure else r.score_m for r in seed_results) if n else 0.0
    termination_counts: dict[str, int] = {}
    for r in seed_results:
        termination_counts[r.termination] = termination_counts.get(r.termination, 0) + 1
    mean_time = statistics.fmean(r.flight_time_s for r in seed_results) if n else 0.0
    mean_glide = statistics.fmean(r.effective_glide_ratio for r in seed_results) if n else 0.0
    mean_steady = statistics.fmean(r.steady_glide_ratio for r in seed_results) if n else 0.0
    calm_runs = [r.steady_glide_ratio for r in seed_results if r.regime == "calm"]
    calm_steady = statistics.fmean(calm_runs) if calm_runs else mean_steady
    rms_y = math.sqrt(statistics.fmean(r.y_land_m ** 2 for r in seed_results)) if n else 0.0

    regime_breakdown: dict[str, dict[str, float]] = {}
    for regime_name in sorted({r.regime for r in seed_results}):
        sub = [r for r in seed_results if r.regime == regime_name]
        sub_scores = [r.score_m for r in sub]
        regime_breakdown[regime_name] = {
            "count": float(len(sub)),
            "mean_distance_m": round(statistics.fmean(sub_scores), 3),
            "min_distance_m": round(min(sub_scores), 3),
            "max_distance_m": round(max(sub_scores), 3),
            "failure_rate": round(sum(1 for r in sub if r.structural_failure) / len(sub), 3),
        }

    card = EvalScorecard(
        design_name=design.name,
        design_path=design_path_str,
        valid=True,
        validation_errors=[],
        mass_kg=round(mass_kg, 6),
        cg_m=[round(c, 5) for c in cg_m],
        v_max_mps=round(v_max, 4),
        launch_speed_mps=design.launch.speed_mps,
        launch_elevation_deg=design.launch.elevation_deg,
        n_seeds=n,
        primary_score_m=round(mean_score, 4),
        median_distance_m=round(med_score, 4),
        std_distance_m=round(std_score, 4),
        min_distance_m=round(worst_r.score_m, 4),
        max_distance_m=round(best_r.score_m, 4),
        worst_seed_name=worst_r.name,
        best_seed_name=best_r.name,
        median_seed_name=med_r.name,
        structural_failure_rate=round(break_rate, 4),
        mean_flight_time_s=round(mean_time, 4),
        mean_effective_glide_ratio=round(mean_glide, 4),
        mean_steady_glide_ratio=round(mean_steady, 4),
        calm_steady_glide_ratio=round(calm_steady, 4),
        rms_lateral_drift_m=round(rms_y, 4),
        regime_breakdown=regime_breakdown,
        seed_results=seed_results,
        intact_score_m=round(intact_score, 4),
        termination_counts=dict(sorted(termination_counts.items())),
        **provenance,
    )

    if return_sim_results:
        return card, sim_artifacts
    return card


def scorecard_to_json(card: EvalScorecard) -> str:
    """Serialize an ``EvalScorecard`` to formatted JSON."""
    return json.dumps(card.to_dict(), indent=2)


def save_scorecard_json(card: EvalScorecard, path: str | Path) -> Path:
    """Write ``EvalScorecard`` JSON to disk."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(scorecard_to_json(card), encoding="utf-8")
    return out


def _starter_md_rows(card: EvalScorecard) -> list[str]:
    vs = card.vs_starter
    if not vs:
        return []
    return [
        f"| Improvement Over Starter (paired, same seeds) | {vs['mean_delta_m']:+.2f} m "
        f"(95% CI {vs['ci95_low_m']:+.2f} to {vs['ci95_high_m']:+.2f}) |",
        f"| Seeds Better / Worse Than Starter | {vs['wins']} / {vs['losses']} of {vs['n_seeds']} |",
    ]


def _termination_md_rows(card: EvalScorecard) -> list[str]:
    odd = {k: v for k, v in card.termination_counts.items() if k != "ground_contact"}
    if not odd:
        return []
    detail = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in odd.items())
    return [f"| Flights That Did Not End In A Landing | {detail} |"]


def scorecard_to_markdown(card: EvalScorecard) -> str:
    """Render a human-readable Markdown scorecard report."""
    lines: list[str] = [
        f"# GliderBench Evaluation Scorecard — `{card.design_name}`",
        "",
        f"- **Valid:** `{card.valid}`",
        f"- **Mass:** `{card.mass_kg * 1000:.1f} g` (`v_max = {card.v_max_mps:.2f} m/s`)",
        f"- **CG (FRD body):** `[{card.cg_m[0]:.4f}, {card.cg_m[1]:.4f}, {card.cg_m[2]:.4f}] m`",
        f"- **Launch:** `{card.launch_speed_mps:.2f} m/s` at `{card.launch_elevation_deg:.1f} deg`",
        "",
    ]

    if not card.valid:
        lines.append("## Validation Errors")
        for err in card.validation_errors:
            lines.append(f"- {err}")
        return "\n".join(lines) + "\n"

    lines.extend(
        [
            f"## Summary Metrics ({card.n_seeds} Held-Out Seeds)",
            "",
            "| Metric | Value |",
            "| :--- | ---: |",
            f"| **Primary Score: Mean max(0, x_land)** | **{card.primary_score_m:.2f} m** |",
            f"| Median Distance | {card.median_distance_m:.2f} m |",
            f"| Std Dev | {card.std_distance_m:.2f} m |",
            f"| Best Seed (`{card.best_seed_name}`) | {card.max_distance_m:.2f} m |",
            f"| Worst Seed (`{card.worst_seed_name}`) | {card.min_distance_m:.2f} m |",
            f"| Structural Failure Rate | {card.structural_failure_rate * 100:.1f}% |",
            f"| Intact Landing Distance (broken flights count as 0) | {card.intact_score_m:.2f} m |",
            *_starter_md_rows(card),
            *_termination_md_rows(card),
            f"| Mean Flight Time | {card.mean_flight_time_s:.2f} s |",
            f"| Mean Energy-Normalized Range (L/D_eff) | {card.mean_effective_glide_ratio:.2f} |",
            f"| Mean Steady Glide Ratio (L/D_steady) | {card.mean_steady_glide_ratio:.2f} (calm: {card.calm_steady_glide_ratio:.2f}) |",
            f"| RMS Lateral Drift \\|y\\| | {card.rms_lateral_drift_m:.2f} m |",
            "",
            "## Regime Breakdown",
            "",
            "| Regime | Seeds | Mean (m) | Min (m) | Max (m) | Break Rate |",
            "| :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )

    for reg, stats in card.regime_breakdown.items():
        lines.append(
            f"| `{reg}` | {int(stats['count'])} | {stats['mean_distance_m']:.2f} | "
            f"{stats['min_distance_m']:.2f} | {stats['max_distance_m']:.2f} | "
            f"{stats['failure_rate'] * 100:.0f}% |"
        )

    lines.extend(
        [
            "",
            "## Per-Seed Results",
            "",
            "| # | Seed Name | Regime | Wind (m/s @ deg) | Turb | x_land (m) | y_land (m) | t (s) | Stress | Break | Ended |",
            "| ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |",
        ]
    )
    for r in card.seed_results:
        brk = r.break_component or "—"
        lines.append(
            f"| {r.seed_id} | `{r.name}` | `{r.regime}` | {r.mean_speed_mps:.1f} @ {r.heading_deg:.0f}° | "
            f"{r.turbulence_intensity:.2f} | {r.x_land_m:.2f} | {r.y_land_m:.2f} | "
            f"{r.flight_time_s:.2f} | {r.peak_stress_ratio:.2f} | {brk} | {r.termination.replace('_', ' ')} |"
        )

    return "\n".join(lines) + "\n"


def save_scorecard_markdown(card: EvalScorecard, path: str | Path) -> Path:
    """Write ``EvalScorecard`` Markdown report to disk."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(scorecard_to_markdown(card), encoding="utf-8")
    return out
