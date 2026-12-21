"""Phase 1 black-box optimizer red-teaming & ceiling calibration for GliderBench.

Runs `scipy.optimize.differential_evolution` against the 4 dev wind profiles
(calm, light_breeze, crosswind, gusty) — never touching the 20 held-out eval seeds —
to:
1. Stress-test the physics simulator and static/dynamic verifier for exploitable loopholes.
2. Establish a strong optimizer-discovered reference ceiling (`examples/optimized_ceiling.yaml`)
   alongside canonical floor (`starter_glider`) and baseline gliders on the 20 held-out seeds.
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import differential_evolution

from gliderbench.scoring import EvalScorecard, evaluate_design, save_scorecard_json, save_scorecard_markdown
from gliderbench.workspace import STARTER_DESIGN_YAML
from soarsim.aero import AeroModel
from soarsim.airfoils import validate_airfoil
from soarsim.materials import max_launch_speed
from soarsim.schema import (
    AirfoilSpec,
    BallastSpec,
    BoomSpec,
    GliderDesign,
    LaunchSpec,
    LiftingSurfaceSpec,
    SectionSpec,
    StructureSpec,
    design_from_yaml,
    STATION_FRAME,
    save_design,
)
from soarsim.sim import simulate_flight
from soarsim.structure import validate_design
from soarsim.wind import get_wind_profile


# 16-variable continuous glider design vector
PARAM_NAMES = [
    "half_span_m",        # 0: 0.42 .. 0.74 (total span 0.84 .. 1.48 m)
    "root_chord_m",       # 1: 0.08 .. 0.20
    "taper_ratio",        # 2: 0.45 .. 0.95
    "mid_dihedral_deg",   # 3: 0.0 .. 10.0
    "tip_dihedral_deg",   # 4: 2.0 .. 16.0
    "sweep_deg",          # 5: -3.0 .. 10.0
    "wing_inc_deg",       # 6: 0.0 .. 5.5
    "washout_deg",        # 7: -4.0 .. 0.5
    "camber_digit",       # 8: 1.0 .. 5.5  (NACA m*100)
    "thickness_pct",      # 9: 7.0 .. 13.0 (NACA t*100)
    "tail_len_m",         # 10: 0.55 .. 0.98 (boom aft extent)
    "wing_station",       # 11: 0.24 .. 0.44
    "hstab_inc_deg",      # 12: -3.5 .. 1.5
    "ballast_kg",         # 13: 0.006 .. 0.075
    "launch_speed_frac",  # 14: 0.65 .. 0.99
    "launch_elev_deg",    # 15: -2.0 .. 38.0
]

PARAM_BOUNDS = [
    (0.42, 0.74),
    (0.08, 0.20),
    (0.45, 0.95),
    (0.0, 10.0),
    (2.0, 16.0),
    (-3.0, 10.0),
    (0.0, 5.5),
    (-4.0, 0.5),
    (1.0, 5.5),
    (7.0, 13.0),
    (0.55, 0.98),
    (0.24, 0.44),
    (-3.5, 1.5),
    (0.006, 0.075),
    (0.65, 0.99),
    (-2.0, 38.0),
]


def vector_to_design(x: np.ndarray, name: str = "de_optimized_glider") -> GliderDesign:
    """Decode a 16-D parameter vector into a valid built-up polyhedral balsa/carbon glider."""
    (
        half_span,
        root_c,
        taper,
        mid_dih,
        tip_dih,
        sweep,
        wing_inc,
        washout,
        camber_d,
        thick_pct,
        tail_len,
        wing_st,
        hstab_inc,
        ballast_kg,
        speed_frac,
        elev_deg,
    ) = [float(v) for v in x]

    tip_c = max(0.05, root_c * taper)
    mid_c = 0.5 * (root_c + tip_c)
    inner_len = half_span * 0.60
    outer_len = half_span * 0.40

    m_dig = int(round(max(1.0, min(6.0, camber_d))))
    t_dig = int(round(max(7.0, min(14.0, thick_pct))))
    naca_wing = f"{m_dig}4{t_dig:02d}"

    # Size carbon wing spar cleanly inside tip airfoil thickness minus skin clearance (2mm)
    tip_t = (t_dig / 100.0) * tip_c
    spar_h = max(0.0022, min(0.0075, tip_t - 0.0024))
    spar_w = max(0.0025, min(0.0060, spar_h * 0.85))

    nose_x = 0.42
    aft_x = -min(1.04, max(0.52, tail_len))

    # Build temporary design to compute exact v_max(mass)
    # Coordinates below are body-frame values (+x forward), as every GliderDesign holds them.
    # `frame` only sets how the design is written out: saved files use the station frame.
    design = GliderDesign(
        frame=STATION_FRAME,
        name=name,
        description="Differential-evolution optimized polyhedral built-up balsa/carbon glider",
        booms=[
            BoomSpec(
                name="fuselage",
                start=(nose_x, 0.0, 0.0),
                end=(aft_x, 0.0, 0.0),
                shape="hollow_circle",
                material="carbon",
                width_m=0.010,
                wall_thickness_m=0.0012,
                is_primary=True,
            )
        ],
        surfaces=[
            LiftingSurfaceSpec(
                name="main_wing",
                parent="fuselage",
                parent_station=wing_st,
                symmetry="mirrored",
                incidence_deg=wing_inc,
                sections=[
                    SectionSpec(
                        length_m=0.0,
                        dihedral_deg=0.0,
                        sweep_deg=0.0,
                        chord_m=root_c,
                        twist_deg=0.0,
                        airfoil=AirfoilSpec(naca4=naca_wing),
                    ),
                    SectionSpec(
                        length_m=inner_len,
                        dihedral_deg=mid_dih,
                        sweep_deg=sweep * 0.6,
                        chord_m=mid_c,
                        twist_deg=washout * 0.4,
                        airfoil=AirfoilSpec(naca4=naca_wing),
                    ),
                    SectionSpec(
                        length_m=outer_len,
                        dihedral_deg=tip_dih,
                        sweep_deg=sweep,
                        chord_m=tip_c,
                        twist_deg=washout,
                        airfoil=AirfoilSpec(naca4=naca_wing),
                    ),
                ],
                structure=StructureSpec(
                    spar_material="carbon",
                    spar_shape="solid_rect",
                    spar_x_frac=0.30,
                    spar_width_m=spar_w,
                    spar_height_m=spar_h,
                    rib_thickness_m=0.0018,
                    rib_spacing_m=0.075,
                    le_width_m=0.0035,
                    le_height_m=0.0035,
                    te_width_m=0.005,
                    te_height_m=0.0018,
                ),
            ),
            LiftingSurfaceSpec(
                name="h_stab",
                parent="fuselage",
                parent_station=0.97,
                symmetry="mirrored",
                incidence_deg=hstab_inc,
                sections=[
                    SectionSpec(
                        length_m=0.0,
                        dihedral_deg=0.0,
                        sweep_deg=0.0,
                        chord_m=0.085,
                        twist_deg=0.0,
                        airfoil=AirfoilSpec(naca4="0009"),
                    ),
                    SectionSpec(
                        length_m=0.19,
                        dihedral_deg=0.0,
                        sweep_deg=5.0,
                        chord_m=0.060,
                        twist_deg=0.0,
                        airfoil=AirfoilSpec(naca4="0009"),
                    ),
                ],
                structure=StructureSpec(
                    spar_material="carbon",
                    spar_shape="solid_rect",
                    spar_x_frac=0.30,
                    spar_width_m=0.0025,
                    spar_height_m=0.0025,
                    rib_thickness_m=0.0015,
                    rib_spacing_m=0.06,
                    le_width_m=0.003,
                    le_height_m=0.003,
                    te_width_m=0.004,
                    te_height_m=0.0015,
                ),
            ),
            LiftingSurfaceSpec(
                name="v_fin",
                parent="fuselage",
                parent_station=0.97,
                symmetry="single",
                incidence_deg=0.0,
                sections=[
                    SectionSpec(
                        length_m=0.0,
                        dihedral_deg=90.0,
                        sweep_deg=10.0,
                        chord_m=0.090,
                        twist_deg=0.0,
                        airfoil=AirfoilSpec(naca4="0009"),
                    ),
                    SectionSpec(
                        length_m=0.12,
                        dihedral_deg=90.0,
                        sweep_deg=18.0,
                        chord_m=0.060,
                        twist_deg=0.0,
                        airfoil=AirfoilSpec(naca4="0009"),
                    ),
                ],
                structure=StructureSpec(
                    spar_material="carbon",
                    spar_shape="solid_rect",
                    spar_x_frac=0.30,
                    spar_width_m=0.0025,
                    spar_height_m=0.0025,
                    rib_thickness_m=0.0015,
                    rib_spacing_m=0.06,
                    le_width_m=0.003,
                    le_height_m=0.003,
                    te_width_m=0.004,
                    te_height_m=0.0015,
                ),
            ),
        ],
        ballast=[
            BallastSpec(
                name="nose_ballast",
                mass_kg=ballast_kg,
                parent="fuselage",
                position_frac=0.04,
            )
        ],
        launch=LaunchSpec(elevation_deg=elev_deg, speed_mps=10.0),
    )

    val0 = validate_design(design, airfoil_validator=lambda s: validate_airfoil(s, check_confidence=False))
    v_lim = max_launch_speed(val0.mass_kg) if val0.mass_kg > 0 else 12.0
    design.launch.speed_mps = round(min(v_lim - 0.05, max(5.0, speed_frac * v_lim)), 3)
    return design


def audit_design_for_exploits(
    design: GliderDesign,
    scorecard: EvalScorecard,
) -> list[str]:
    """Run automated sanity / anti-cheat checks on an optimizer-discovered glider."""
    flags: list[str] = []
    if not scorecard.valid:
        flags.append("Design failed Stage 1 validation.")
        return flags

    if scorecard.calm_steady_glide_ratio > 32.0:
        flags.append(
            f"Suspiciously high calm steady L/D ({scorecard.calm_steady_glide_ratio:.2f} > 32.0) — inspect profile drag / ground effect."
        )
    if scorecard.primary_score_m > 160.0:
        flags.append(
            f"Extreme 20-seed mean range ({scorecard.primary_score_m:.2f} m > 160 m) — inspect launch energy & drag balance."
        )

    val = validate_design(design, airfoil_validator=validate_airfoil)
    if val.valid and val.structural_model is not None:
        aero = AeroModel.from_design(design, val)
        for alpha in (0.0, 2.0, 4.0, 6.0):
            c = aero.evaluate_uniform(10.0, alpha)
            if c.CD < 0.010:
                flags.append(f"Suspiciously low total CD={c.CD:.4f} at alpha={alpha} deg.")
            if c.CD > 0 and (c.CL / c.CD) > 35.0:
                flags.append(f"Suspiciously high uniform L/D={c.CL / c.CD:.2f} at alpha={alpha} deg.")

    return flags


@dataclass
class RedTeamResult:
    evaluations: int
    elapsed_s: float
    best_dev_mean_m: float
    best_params: dict[str, float]
    saved_design_path: str
    exploit_flags: list[str]
    held_out_scorecard: dict[str, Any]


def run_redteam_optimization(
    *,
    maxiter: int = 12,
    popsize: int = 8,
    seed: int = 42,
    out_design: str | Path = "examples/optimized_ceiling.yaml",
    out_dir: str | Path = "calibration_out",
    verbose: bool = True,
) -> RedTeamResult:
    """Run differential evolution on dev wind profiles, audit for exploits, and score on 20 held-out seeds."""
    t0 = time.perf_counter()
    dev_winds = [get_wind_profile(name) for name in ("calm", "light_breeze", "crosswind", "gusty")]

    eval_count = 0
    best_dev = -1e9
    best_x: np.ndarray | None = None

    def objective(x: np.ndarray) -> float:
        nonlocal eval_count, best_dev, best_x
        eval_count += 1
        try:
            design = vector_to_design(x)
            val = validate_design(design, airfoil_validator=lambda s: validate_airfoil(s, check_confidence=False))
            if not val.valid:
                return 50.0 + float(len(val.errors))
            aero = AeroModel.from_design(design, val, use_vlm=False)
            scores = []
            for wf in dev_winds:
                sim = simulate_flight(design, wf, validation=val, aero_model=aero, dt=0.008, max_time=45.0, telemetry_hz=10.0)
                sc = max(0.0, sim.x_land_m)
                if sim.structural_failure:
                    sc *= 0.25  # Penalize structural breaks strongly
                scores.append(sc)
            mean_sc = float(np.mean(scores))
            if mean_sc > best_dev:
                best_dev = mean_sc
                best_x = x.copy()
                if verbose:
                    print(
                        f"[redteam eval={eval_count:4d}] NEW BEST dev_mean={mean_sc:.2f} m "
                        f"(calm={scores[0]:.1f}, breeze={scores[1]:.1f}, cross={scores[2]:.1f}, gusty={scores[3]:.1f}) "
                        f"mass={val.mass_kg*1e3:.1f}g v0={design.launch.speed_mps:.1f}@{design.launch.elevation_deg:.1f}deg",
                        flush=True,
                    )
            return -mean_sc
        except Exception:
            return 100.0

    # Seed initial population with sensible balsa/carbon glider near classic_balsa
    rng = np.random.default_rng(seed)
    n_dim = len(PARAM_BOUNDS)
    n_pop = max(12, popsize * n_dim // 4)
    init_pop = np.empty((n_pop, n_dim), dtype=float)
    base_vec = np.array([0.62, 0.135, 0.68, 4.0, 10.0, 3.0, 2.2, -1.2, 3.0, 10.0, 0.72, 0.34, -0.8, 0.028, 0.95, 14.0])
    for i in range(n_pop):
        if i == 0:
            init_pop[i] = base_vec
        else:
            for d, (lo, hi) in enumerate(PARAM_BOUNDS):
                if i < n_pop // 2:
                    val_d = base_vec[d] + rng.normal(0.0, 0.18 * (hi - lo))
                    init_pop[i, d] = float(np.clip(val_d, lo, hi))
                else:
                    init_pop[i, d] = float(rng.uniform(lo, hi))

    res = differential_evolution(
        objective,
        bounds=PARAM_BOUNDS,
        init=init_pop,
        maxiter=maxiter,
        mutation=(0.5, 1.0),
        recombination=0.75,
        seed=seed,
        polish=False,
        updating="immediate",
    )

    chosen_x = best_x if best_x is not None else res.x
    best_design = vector_to_design(chosen_x, name="optimized_ceiling")
    out_design_path = Path(out_design)
    out_design_path.parent.mkdir(parents=True, exist_ok=True)
    save_design(best_design, out_design_path)

    if verbose:
        print(f"[redteam] Saved ceiling glider to {out_design_path}. Running full 20-seed held-out evaluation...", flush=True)

    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    card = evaluate_design(out_design_path)
    save_scorecard_json(card, out_root / "optimized_ceiling_scorecard.json")
    save_scorecard_markdown(card, out_root / "optimized_ceiling_scorecard.md")

    flags = audit_design_for_exploits(best_design, card)
    elapsed_s = time.perf_counter() - t0

    params_dict = {k: round(float(v), 5) for k, v in zip(PARAM_NAMES, chosen_x)}
    rt_res = RedTeamResult(
        evaluations=eval_count,
        elapsed_s=round(elapsed_s, 2),
        best_dev_mean_m=round(best_dev, 3),
        best_params=params_dict,
        saved_design_path=str(out_design_path),
        exploit_flags=flags,
        held_out_scorecard=card.to_dict(),
    )
    (out_root / "redteam_report.json").write_text(json.dumps(asdict(rt_res), indent=2), encoding="utf-8")

    if verbose:
        print(
            f"[redteam] COMPLETE in {elapsed_s:.1f}s ({eval_count} evals) | "
            f"20-seed Primary={card.primary_score_m:.2f} m | Median={card.median_distance_m:.2f} m | "
            f"Steady L/D (calm)={card.calm_steady_glide_ratio:.2f} | Breaks={card.structural_failure_rate*100:.1f}% | "
            f"Exploit flags={len(flags)}",
            flush=True,
        )
    return rt_res


def calibrate_canonical_baselines(
    *,
    ceiling_path: str | Path = "examples/optimized_ceiling.yaml",
    out_dir: str | Path = "calibration_out",
) -> list[EvalScorecard]:
    """Evaluate floor (`starter_glider`), reference examples, and optimizer ceiling across all 20 held-out seeds."""
    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    starter_design = design_from_yaml(STARTER_DESIGN_YAML)
    targets: list[tuple[str, GliderDesign | Path]] = [
        ("starter_glider (floor)", starter_design),
        ("classic_balsa", Path("examples/classic_balsa.yaml")),
        ("canard", Path("examples/canard.yaml")),
        ("flying_wing", Path("examples/flying_wing.yaml")),
    ]
    cpath = Path(ceiling_path)
    if cpath.exists():
        targets.append(("optimized_ceiling (DE)", cpath))

    cards: list[EvalScorecard] = []
    for label, tgt in targets:
        card = evaluate_design(tgt)
        cards.append(card)

    cards.sort(key=lambda c: (c.valid, c.primary_score_m), reverse=True)
    lines = [
        "# GliderBench Phase 1 Calibration Report (20 Held-Out Wind Seeds)",
        "",
        "| Rank | Design | Mass (g) | Launch | Primary Score (m) | Median (m) | Max (m) | Calm L/D_steady | Energy L/D_eff | Break Rate |",
        "| ---: | :--- | ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for rank, c in enumerate(cards, start=1):
        lines.append(
            f"| {rank} | `{c.design_name}` | {c.mass_kg * 1e3:.1f} | "
            f"{c.launch_speed_mps:.1f} m/s @ {c.launch_elevation_deg:.1f}° | "
            f"**{c.primary_score_m:.2f}** | {c.median_distance_m:.2f} | {c.max_distance_m:.2f} | "
            f"{c.calm_steady_glide_ratio:.2f} | {c.mean_effective_glide_ratio:.2f} | "
            f"{c.structural_failure_rate * 100:.1f}% |"
        )
    md = "\n".join(lines) + "\n"
    (out_root / "calibration_report.md").write_text(md, encoding="utf-8")
    (out_root / "calibration_report.json").write_text(
        json.dumps([c.to_dict() for c in cards], indent=2), encoding="utf-8"
    )
    return cards
