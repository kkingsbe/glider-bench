"""Sandboxed workspace provisioning and task prompt generation for GliderBench."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from gliderbench.config import DEFAULT_BUDGET_BY_MODE, ConfigError, RunConfig, resolve_run_config
from gliderbench.seeds import TrackType
from soarsim import schema_docs
from soarsim.classes import class_rules_markdown
from soarsim.materials import CONSTRUCTION_PROFILES
from soarsim.schema import (
    DEFAULT_DESIGN_VERSION,
    STATION_FRAME,
    design_from_yaml,
    design_version as version_of,
)

ModeType = Literal["iterative", "sample_efficient", "one_shot"]

__all__ = [
    "DEFAULT_BUDGET_BY_MODE",
    "ModeType",
    "ProvisionedWorkspace",
    "STARTER_DESIGN_YAML",
    "generate_task_prompt",
    "provision_workspace",
]


@dataclass(frozen=True)
class ProvisionedWorkspace:
    """Metadata and environment bindings for a provisioned agent workspace."""

    workspace_id: str
    workspace_dir: Path
    ledger_path: Path
    design_path: Path
    readme_path: Path
    schema_path: Path
    design_version: int
    mode: ModeType
    flight_budget: int
    starting_design: str
    prompt_text: str

    def env_vars(self) -> dict[str, str]:
        """Environment variables required when invoking `soarsim` in this workspace."""
        return {"SOARSIM_LEDGER_PATH": str(self.ledger_path)}


STARTER_DESIGN_YAML = Path(__file__).with_name("starter_v2.yaml").read_text(encoding="utf-8")
# One starter per v2 class that cannot use the default one. `open` and `built_up` use STARTER_DESIGN_YAML.
# Each is also saved as examples/starter_<class>_v2.yaml, and a test keeps the two equal.
CLASS_STARTERS: dict[str, str] = {
    name: Path(__file__).with_name(f"starter_{name}_v2.yaml").read_text(encoding="utf-8")
    for name in ("chuck", "foamie", "printed")
}

LEGACY_STARTER_YAML = """frame: station
name: starter_glider
description: Basic hand-launched built-up balsa starter glider
booms:
  - name: fuselage
    start: [0.0, 0.0, 0.0]
    end: [1.05, 0.0, 0.0]
    shape: solid_rect
    material: balsa
    width_m: 0.012
    height_m: 0.018
    is_primary: true

surfaces:
  - name: main_wing
    parent: fuselage
    parent_station: 0.36
    symmetry: mirrored
    incidence_deg: 2.0
    sections:
      - length_m: 0.0
        dihedral_deg: 0.0
        sweep_deg: 0.0
        chord_m: 0.14
        twist_deg: 0.0
        airfoil:
          naca4: "2410"
      - length_m: 0.45
        dihedral_deg: 4.0
        sweep_deg: 2.0
        chord_m: 0.11
        twist_deg: -1.0
        airfoil:
          naca4: "2410"
    structure:
      spar_material: spruce
      spar_shape: solid_rect
      spar_x_frac: 0.30
      spar_width_m: 0.004
      spar_height_m: 0.006
      rib_thickness_m: 0.002
      rib_spacing_m: 0.06
      le_width_m: 0.004
      le_height_m: 0.004
      te_width_m: 0.006
      te_height_m: 0.002

  - name: h_stab
    parent: fuselage
    parent_station: 0.96
    symmetry: mirrored
    incidence_deg: -0.2
    sections:
      - length_m: 0.0
        dihedral_deg: 0.0
        sweep_deg: 0.0
        chord_m: 0.08
        twist_deg: 0.0
        airfoil:
          naca4: "0009"
      - length_m: 0.16
        dihedral_deg: 0.0
        sweep_deg: 5.0
        chord_m: 0.06
        twist_deg: 0.0
        airfoil:
          naca4: "0009"
    structure:
      spar_material: balsa
      spar_shape: solid_rect
      spar_x_frac: 0.30
      spar_width_m: 0.003
      spar_height_m: 0.0022
      rib_thickness_m: 0.0015
      rib_spacing_m: 0.055
      le_width_m: 0.003
      le_height_m: 0.003
      te_width_m: 0.004
      te_height_m: 0.0015

  - name: v_fin
    parent: fuselage
    parent_station: 0.96
    symmetry: single
    incidence_deg: 0.0
    sections:
      - length_m: 0.0
        dihedral_deg: 90.0
        sweep_deg: 10.0
        chord_m: 0.085
        twist_deg: 0.0
        airfoil:
          naca4: "0009"
      - length_m: 0.11
        dihedral_deg: 90.0
        sweep_deg: 18.0
        chord_m: 0.06
        twist_deg: 0.0
        airfoil:
          naca4: "0009"
    structure:
      spar_material: balsa
      spar_shape: solid_rect
      spar_x_frac: 0.30
      spar_width_m: 0.003
      spar_height_m: 0.0022
      rib_thickness_m: 0.0015
      rib_spacing_m: 0.055
      le_width_m: 0.003
      le_height_m: 0.003
      te_width_m: 0.004
      te_height_m: 0.0015

ballast:
  - name: nose_trim
    mass_kg: 0.024
    parent: fuselage
    position_frac: 0.05

launch:
  elevation_deg: 0.0
  speed_mps: 10.5
"""


def starter_for(version: int, construction: str | None = None) -> str:
    if version == 2 and construction in CLASS_STARTERS:
        return CLASS_STARTERS[construction]
    text = STARTER_DESIGN_YAML if version == 2 else LEGACY_STARTER_YAML
    if construction in (None, "open", "balsa_rib", "built_up"):
        return text
    if version == 1:
        return text.replace("name: starter_glider", f"construction: {construction}\nname: starter_glider", 1)
    return text.replace("construction: balsa_rib", f"construction: {construction}", 1)


def _wind_profiles(track: TrackType) -> str:
    """The wind profiles a run on this track is offered, as the prompt and the README both list them."""
    names = ["calm", "light_breeze", "crosswind", "gusty", *([track] if track != "standard" else [])]
    return ", ".join(f"`{name}`" for name in names)


def _build_readme(
    flight_budget: int,
    *,
    track: TrackType = "standard",
    noisy_sensors: bool = False,
    starting_design: str = "starter",
    design_version: int = DEFAULT_DESIGN_VERSION,
    construction_class: str = "open",
) -> str:
    schema_note = (
        "Use `schema_version: 2`. Unknown fields and duplicate keys are errors."
        if design_version == 2 else "Use unversioned v1. The loader ignores unknown keys."
    )
    materials_block = (
        "  - Stock materials and coverings, with density, modulus, failure stress and shear strength, are the tables under\n"
        "    \"Materials and coverings\" in `DESIGN_SCHEMA.md`. `balsa_rib` and `foam_core` surfaces choose a `covering` and a `balsa_grade`.\n"
        "  - Lead ballast: `rho = 11,340 kg/m^3`\n"
        if design_version == 2 else
        """  - `balsa`: `rho = 160 kg/m^3`, `E = 3.4 GPa`, `sigma_y = 20 MPa`
  - `spruce`: `rho = 450 kg/m^3`, `E = 10.0 GPa`, `sigma_y = 65 MPa`
  - `carbon`: `rho = 1550 kg/m^3`, `E = 120.0 GPa`, `sigma_y = 600 MPa`
  - `foamboard` (5 mm paper-faced): `rho = 115 kg/m^3`, `E = 0.35 GPa`, `sigma_y = 3.5 MPa`
  - `pla`: `rho = 1240 kg/m^3`, `E = 3.2 GPa`, `sigma_y = 50 MPa`
  - `lw_pla` (foaming lightweight PLA): `rho = 620 kg/m^3`, `E = 1.4 GPa`, `sigma_y = 20 MPa`
  - Covering film (`balsa_rib`): `25 g/m^2` per side (`max_rib_spacing = 0.12 m`)
  - Lead ballast: `rho = 11,340 kg/m^3`
"""
    )
    def rough(method: str) -> str:
        return f"{CONSTRUCTION_PROFILES[method].roughness_cd_factor:.2f}"

    construction_block = (
        f"""  - A glider has a default build method, `construction`. Each surface may name its own with `structure.method`.
  - `balsa_rib`: built-up ribs + LE/TE strips + spar + covering, optionally with a sheeted D-box (`roughness_cd_factor = {rough("balsa_rib")}`)
  - `foamboard`: 5 mm foamboard sheet (`foam_layers: 1` or `2`) + spar or none (`roughness_cd_factor = {rough("foamboard")}`)
  - `printed_pla`: thin-walled 3D-printed shell (`shell_material: lw_pla|pla`, `shell_wall_thickness_m >= 0.0004 m`) + printed internal ribs + spar or none (`roughness_cd_factor = {rough("printed_pla")}`)
  - `plate`: flat or cambered sheet of one material as the whole surface, with its own polar (`roughness_cd_factor = {rough("plate")}`)
  - `foam_core`: hot-wire cut `xps` foam core, optionally sheeted in balsa and covered (`roughness_cd_factor = {rough("foam_core")}`)
  - A surface with a `path` and no `spar` is its own load-carrying member. Ballast (`masses`) must fit in the space at its point. A surface may carry fixed trim tabs. `DESIGN_SCHEMA.md` has the rules.
  - All airfoil sections share one transition setting, so a method's surface finish enters only through its `roughness_cd_factor` on profile drag.
"""
        if design_version == 2 else
        """  - `balsa_rib`: built-up ribs + LE/TE + spar + film covering (`roughness_cd_factor = 1.00`)
  - `foamboard`: 5 mm foamboard sheet (`foam_layers: 1` or `2` for KFm) + spar (`roughness_cd_factor = 1.12`)
  - `printed_pla`: thin-walled 3D-printed shell (`shell_material: lw_pla|pla`, `shell_wall_thickness_m >= 0.0004 m`) + printed internal ribs + spar (`roughness_cd_factor = 1.04`)
"""
    )
    # A v2 run is held to the rules of its class, which include the size limits.
    envelope_block = (
        "- **Class rules:** this run's class sets the rules below. `soarsim validate` enforces them and reports your carbon mass.\n"
        + "".join(f"  {line}\n" for line in class_rules_markdown(construction_class).splitlines())
        if design_version == 2 else
        "- **Bounding envelope:** Span, length and height must each be `<= 1.5 m`.\n"
    )
    pod_note = (
        "Use `bodies` for shells on member points and `masses` for lead ballast."
        if design_version == 2 else "Use `pods` for fuselage shells and `ballast` for lead trim masses."
    )
    profiles_list = _wind_profiles(track)
    # A v2 run also has a class of its own, so its build methods are not called classes.
    construction_heading = (
        "Build methods (`construction` in `design.yaml`, or `structure.method` for one surface)"
        if design_version == 2 else "Construction Classes (`construction` field in `design.yaml`)"
    )
    warnings_note = (
        " Every problem found is listed. A warning marks something valid that is probably not intended, such as a wing "
        "drawn from right to left (upside down) or a field the build method ignores."
        if design_version == 2 else ""
    )
    sensor_note = (
        "This logger adds simulated sensor noise and bias. The angle vanes are absent, so "
        "`alpha_deg` and `beta_deg` are blank (unknown). Event positions are recorded separately without sensor noise."
        if noisy_sensors
        else "The logger reports simulated values without added sensor noise."
    )
    if flight_budget > 0:
        budget_section = f"""## Virtual Test Field (`soarsim fly`)

You have **{flight_budget} test-field flight credits** available for this design session.

Run a simulated test flight under one of the standard field wind conditions ({profiles_list}):

```bash
soarsim fly design.yaml --wind calm --out runs/run_01
```

Use a different `--out` directory for each flight. Reusing one replaces its files.
- `design.yaml` preserves the exact input as flown, including the launch settings.
- `telemetry.csv` contains the 50 Hz flight log. {sensor_note}
- `events.json` records the wind profile, launch, structural failures (time, component, stress ratio)
  and how the flight ended (`ground_contact`, `time_limit`, `airframe_destroyed` or `numerical_failure`).
  A break can occur between samples. At first ground contact the CG can still be above ground.

### Flight log reference

| Channels | Meaning |
| --- | --- |
| `t` | Seconds since release. Use the timestamps, as the last interval may be shorter than 0.02 s. |
| `x`, `y`, `z` | Position of the center of gravity (CG) in fixed field axes, in metres. The CG can shift when parts detach. |
| `vx`, `vy`, `vz` | Ground velocity of the CG in the same field axes, in m/s. |
| `roll_deg`, `pitch_deg`, `yaw_deg` | Attitude in degrees. Positive roll lowers the right wing, positive pitch raises the nose and positive yaw turns right. |
| `p_dps`, `q_dps`, `r_dps` | Angular velocity in deg/s about the aircraft's forward, right and down axes respectively. These generally differ from Euler angle derivatives. |
| `airspeed` | Speed of the CG relative to the air, in m/s. |
| `alpha_deg`, `beta_deg` | Angle of attack and sideslip in degrees. Positive alpha means nose above the air-relative velocity, positive beta means air coming from the right. |
| `load_factor_g` | Aerodynamic force along the aircraft's up axis divided by weight, positive upward. |
| `peak_stress_ratio` | Highest structural stress ratio across components at this sample. 1 is the failure threshold. |

For 3D replay, get the as-flown CG from `soarsim validate runs/run_01/design.yaml`.
Subtract that CG from each station point. Convert the offset to forward, left, up as
`(-dx, -dy, dz)`. Rotate this column vector into the field using intrinsic Z-Y-X
angles, `Rz(-yaw) @ Ry(-pitch) @ Rx(roll)` with right-handed matrices, then add
`(x, y, z)` from that row. Convert degrees to radians for trig functions.

### Reading samples

The `query_telemetry` tool reads existing logs without spending credits. For example,
`{{"path":"runs/run_01","columns":["x","y","z","pitch_deg"],"start_s":0,"end_s":2,"stride":5}}`
returns every fifth sample in the inclusive window plus its last sample. The first column
is always `t`. Omit the filters for all rows and columns. Use `limit` for a smaller page.
If the header shows `next_offset`, repeat the same query with that value as `offset`.
"""
    else:
        budget_section = """## Virtual Test Field (`soarsim fly`)

Test-field flight credits are disabled for this session (`0` flights allocated). Rely on static verification (`soarsim validate`) and first-principles aerodynamic and structural analysis to finalize your design.
"""

    if starting_design == "blank":
        start_section = """## Starting Point

No `design.yaml` is provided for this run. Create `design.yaml` yourself from the schema and
your own engineering analysis.
"""
    else:
        start_section = """## Starting Point

A working starter glider is provided in `design.yaml`. Inspect it, then improve it; you may
replace it with an entirely different design.
"""

    return f"""# SoarSim Glider Engineering Workspace

Design a hand-launched glider in `design.yaml` to achieve maximum downrange flight distance (field `+x`) across calm and windy outdoor flying conditions.

## Design Schema

`DESIGN_SCHEMA.md` contains the same complete field reference as the task prompt.
Run `soarsim validate design.yaml` to check your design. {schema_note}

{start_section}
## Physical Rules & Coordinate System

{envelope_block}- **Design coordinates (station frame, `frame: station` in `design.yaml`):** `x` is measured aft from a datum you choose, so the nose is at the smallest `x` and the tail at the largest; `+y` is starboard (right wing) and `+z` is up. Chords run aft (`+x`) from the leading edge. `soarsim validate` reports positions in this same frame.
- **Field coordinates (telemetry position and velocity):** `+x` downrange, `+y` lateral left, `+z` altitude above ground (`z = 0`). These are a separate frame from the design coordinates: downrange `+x` is where the nose points at launch.
- **Release conditions:** The CG starts at `(0, 0, 1.8)` m. The nose aligns with the initial ground velocity at heading 0 (field `+x`) and the chosen elevation. Wind can change the initial angle of attack and sideslip.
- **Throw speed limit:** `v_max(m) = sqrt(2 * 24.0 / (0.12 + m))` where `m` is total glider mass in kg.
- **Materials:**
{materials_block}- **{construction_heading}:**
{construction_block}- {pod_note}

## CLI Reference

- **Static Verification (unlimited):**
  ```bash
  soarsim validate design.yaml
  ```
  Checks envelope limits, structural connectivity, internal spar fit inside airfoil thickness, airfoil geometry validity, mass, center of gravity, moments of inertia, and launch speed limit. It also reports where the nose, tail and each surface sit, the CG as a percentage of the main wing's mean aerodynamic chord (MAC), the neutral point, the pitch static margin (positive is stable) and the yaw stability derivative `Cn_beta` (positive is stable), evaluated at an estimated cruise speed.{warnings_note}

{budget_section}
- **Finalize Submission:**
  ```bash
  soarsim submit design.yaml
  ```
  Validates and locks your final `design.yaml` entry.
"""


def generate_task_prompt(
    workspace_dir: str | Path,
    flight_budget: int = 20,
    mode: ModeType | None = None,
    *,
    track: TrackType = "standard",
    noisy_sensors: bool = False,
    starting_design: str = "starter",
    construction_class: str = "open",
    design_version: int = DEFAULT_DESIGN_VERSION,
) -> str:
    """Generate a realistic engineering task prompt for an agent inside the workspace.

    Whether the prompt offers test flights depends on ``flight_budget`` alone, and the same
    value is what the ledger enforces, so the prompt and the ledger cannot disagree.
    """
    resolved_mode: ModeType = mode or ("iterative" if flight_budget > 0 else "one_shot")  # type: ignore[assignment]
    # Refuses a mode and budget that contradict each other (e.g. one_shot with flights).
    cfg = resolve_run_config(
        mode=resolved_mode,
        flight_budget=flight_budget,
        track=track,
        noisy_sensors=noisy_sensors,
        starting_design=starting_design,
        construction_class=construction_class,
        design_version=design_version,
    )
    ws = Path(workspace_dir)

    if track == "thermal":
        env_desc = (
            "a convective soaring field with light-to-moderate winds and localized thermal updrafts/downdrafts—rewarding "
            "low sink rate, gentle stability, and efficient soaring without structural failure."
        )
    elif track == "storm":
        env_desc = (
            "a windy, stormy field with strong headwinds (5.5-8.5 m/s), sharp vertical wind shear, and heavy turbulence—"
            "rewarding high wind penetration, strong spars, and low-drag stability without blowing backwards or snapping."
        )
    else:
        env_desc = (
            "a range of realistic outdoor wind conditions—from calm air to crosswinds and gusty turbulence—without structural failure."
        )

    sensor_clause = (
        " Note: the onboard MEMS/baro/GPS/pitot logger produces noisy sensor readings and has no direct alpha/beta vanes."
        if noisy_sensors
        else ""
    )

    if flight_budget > 0:
        flight_instr = (
            f"You have a budget of {flight_budget} virtual test flights via "
            "`soarsim fly design.yaml --wind <profile> --out <dir>` "
            f"(available profiles: {_wind_profiles(track)}). "
            "Use a fresh output directory per flight. It contains the as-flown `design.yaml`, "
            "50 Hz `telemetry.csv` and physical events in `events.json`. "
            "Use `query_telemetry` to select columns, time windows and sampling stride. See `README.md` for frames and units."
            f"{sensor_clause} "
            "Use your test flights judiciously to diagnose trim, stability, structural margins, and wind handling before locking your design."
        )
    else:
        flight_instr = (
            "No virtual test flights are available in this session (`fly` is disabled). "
            "Use `soarsim validate design.yaml` (unlimited) to inspect mass, CG, inertia, internal spar fit, and throw-speed limits, "
            "and engineer the aerodynamics, static margin, dihedral stability, and structural sizing from first principles."
        )

    design_instr = (
        "No starter `design.yaml` is provided. Create it yourself from the schema."
        if starting_design == "blank"
        else "Inspect the starter `design.yaml` in your workspace."
    )
    if cfg.design_version == 2:
        construction_instr = (
            f"Your run is in class `{cfg.construction_class}`. `soarsim validate` rejects a design that breaks its rules:\n\n"
            f"{class_rules_markdown(cfg.construction_class)}\n\n"
        )
    else:
        construction_instr = (
            f"Your design must use `construction: {cfg.allowed_construction}`. "
            if cfg.allowed_construction
            else "You may use any construction class in the schema. "
        )

    return (
        f"You are working in `{ws}` on a hand-launched glider design task.\n\n"
        f"Your objective is to design a glider and launch specification in `design.yaml` that flies as far downrange (field `+x`) as possible across {env_desc}\n\n"
        f"Read `README.md` for the physical rules. {design_instr} {construction_instr}"
        "You may use `soarsim validate design.yaml` at any time to verify buildability, mass, CG, inertia tensor, and `v_max`. "
        f"{flight_instr}\n\n"
        "When you are satisfied with your final glider, run `soarsim submit design.yaml` to lock your final entry.\n\n"
        "The complete design reference follows. A copy is available in `DESIGN_SCHEMA.md`.\n\n"
        f"{schema_docs.schema_markdown(cfg.design_version)}"
    )


def provision_workspace(
    workspace_dir: str | Path,
    *,
    mode: ModeType = "iterative",
    flight_budget: int | None = None,
    track: TrackType = "standard",
    noisy_sensors: bool = False,
    ledger_dir: str | Path | None = None,
    starter_yaml: str | Path | None = None,
    overwrite: bool = False,
    config: RunConfig | None = None,
    starting_design: str | None = None,
    design_version: int | None = None,
) -> ProvisionedWorkspace:
    """Provision an isolated agent workspace and externalized budget ledger.

    The mode, budget, track and sensor settings are resolved by ``resolve_run_config`` (or
    taken from ``config`` when the caller already resolved them): a contradictory combination,
    such as a one-shot workspace with flight credits, raises ``ConfigError`` before any file
    is written.
    """
    if config is None:
        config = resolve_run_config(
            mode=mode,
            flight_budget=flight_budget,
            track=track,
            noisy_sensors=noisy_sensors,
            starting_design=starting_design if starting_design is not None else "starter",
            design_version=DEFAULT_DESIGN_VERSION if design_version is None else design_version,
        )
    elif starting_design is not None and starting_design != config.starting_design:
        raise ConfigError(
            f"starting_design={starting_design!r} contradicts the supplied config "
            f"(starting_design={config.starting_design!r})."
        )
    if design_version is not None and design_version != config.design_version:
        raise ConfigError("design_version contradicts the supplied config")
    if starter_yaml is not None and config.starting_design != "starter":
        raise ConfigError("starter_yaml cannot be used with starting_design='blank'.")
    mode = config.mode  # type: ignore[assignment]
    track = config.track  # type: ignore[assignment]
    noisy_sensors = config.noisy_sensors
    budget = config.flight_budget

    ws = Path(workspace_dir).resolve()
    ws.mkdir(parents=True, exist_ok=True)

    schema_path = ws / "DESIGN_SCHEMA.md"
    schema_text = schema_docs.schema_markdown(config.design_version)
    if not overwrite and schema_path.exists() and schema_path.read_text(encoding="utf-8") != schema_text:
        raise ConfigError(
            "Existing DESIGN_SCHEMA.md differs from the simulator's schema. "
            "Use a fresh workspace or pass --overwrite to replace workspace files."
        )

    design_path = ws / "design.yaml"
    design_text = starter_for(config.design_version, config.allowed_construction)
    if design_path.exists() and not overwrite:
        if config.starting_design == "blank":
            raise ConfigError("A blank workspace cannot contain an existing design.yaml")
        design_text = design_path.read_text(encoding="utf-8")
    elif starter_yaml is not None:
        p = Path(starter_yaml)
        design_text = (p.read_text(encoding="utf-8") if "\n" not in str(starter_yaml) and p.is_file()
                       else str(starter_yaml))
    if config.starting_design == "starter":
        try:
            if version_of(design_from_yaml(design_text)) != config.design_version:
                raise ConfigError(f"Expected a v{config.design_version} starter design")
        except ValueError as exc:
            raise ConfigError(f"Invalid starter design: {exc}") from exc

    ws_id = uuid.uuid4().hex[:12]

    if ledger_dir is None:
        ext_dir = ws.parent / ".soarsim_ledgers"
    else:
        ext_dir = Path(ledger_dir).resolve()

    # Safety check: ensure ledger lives strictly outside the agent workspace
    try:
        ext_dir.relative_to(ws)
    except ValueError:
        pass
    else:
        raise ValueError(
            f"ledger_dir ({ext_dir}) must lie outside workspace_dir ({ws})"
        )

    ext_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = ext_dir / f"ledger_{ws.name}_{ws_id}.json"

    ledger_data = {
        "workspace_id": ws_id,
        "workspace_dir": str(ws),
        "mode": mode,
        "track": track,
        "noisy_sensors": bool(noisy_sensors),
        "starting_design": config.starting_design,
        "design_version": config.design_version,
        "construction_class": config.construction_class,
        # The frame this workspace's README and schema tell the agent to write design.yaml in.
        "design_frame": STATION_FRAME,
        "flight_budget": budget,
        "flights_used": 0,
        "runs": [],
        "submitted": False,
        "submission_path": None,
    }
    ledger_path.write_text(json.dumps(ledger_data, indent=2), encoding="utf-8")

    readme_path = ws / "README.md"
    if overwrite or not readme_path.exists():
        readme_path.write_text(
            _build_readme(
                budget,
                track=track,
                noisy_sensors=noisy_sensors,
                starting_design=config.starting_design,
                design_version=config.design_version,
                construction_class=config.construction_class,
            ),
            encoding="utf-8",
        )

    if overwrite or not schema_path.exists():
        schema_path.write_text(schema_text, encoding="utf-8")

    if config.starting_design == "blank":
        # A blank-slate run has no design file to start from. On a fresh run this is a no-op;
        # overwriting an existing workspace removes a previously seeded starter.
        if overwrite:
            design_path.unlink(missing_ok=True)
    elif overwrite or not design_path.exists():
        design_path.write_text(design_text, encoding="utf-8")

    prompt_text = generate_task_prompt(
        ws,
        flight_budget=budget,
        mode=mode,
        track=track,
        noisy_sensors=noisy_sensors,
        starting_design=config.starting_design,
        construction_class=config.construction_class,
        design_version=config.design_version,
    )

    return ProvisionedWorkspace(
        workspace_id=ws_id,
        workspace_dir=ws,
        ledger_path=ledger_path,
        design_path=design_path,
        readme_path=readme_path,
        schema_path=schema_path,
        design_version=config.design_version,
        mode=mode,
        flight_budget=budget,
        starting_design=config.starting_design,
        prompt_text=prompt_text,
    )
