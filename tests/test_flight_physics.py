"""Verification tests for 6-DoF flight dynamics, stability, and in-flight structural failure."""

from __future__ import annotations

import copy
import math
from pathlib import Path

import numpy as np
import pytest

from soarsim.aero import AeroModel
from soarsim.airfoils import validate_airfoil
from soarsim.materials import GRAVITY_MPS2, RELEASE_HEIGHT_M, max_launch_speed
from soarsim.schema import BallastSpec, GliderDesign, load_design
from soarsim.sim import simulate_flight
from soarsim.structure import validate_design
from soarsim.wind import WindField, get_wind_profile


def test_zero_drag_ballistic_energy_conservation() -> None:
    """With zero aerodynamic forces, 6-DoF RK4 follows exact parabolic trajectory and conserves energy."""
    design = load_design(Path("examples/classic_balsa.yaml"))
    design = design.model_copy(
        update={"launch": design.launch.model_copy(update={"elevation_deg": 35.0, "speed_mps": 10.0})}
    )
    val = validate_design(design, airfoil_validator=validate_airfoil)
    assert val.valid

    sim = simulate_flight(design, wind_field=None, validation=val, zero_aero=True)
    assert len(sim.telemetry) > 10

    v0 = 10.0
    gamma0 = math.radians(35.0)
    vx0 = v0 * math.cos(gamma0)
    vz0 = v0 * math.sin(gamma0)
    e0 = GRAVITY_MPS2 * RELEASE_HEIGHT_M + 0.5 * v0**2

    for row in sim.telemetry:
        t = row["t"]
        x_exact = vx0 * t
        z_exact = RELEASE_HEIGHT_M + vz0 * t - 0.5 * GRAVITY_MPS2 * t**2
        assert row["x"] == pytest.approx(x_exact, abs=1e-3)
        assert row["y"] == pytest.approx(0.0, abs=1e-5)
        assert row["z"] == pytest.approx(z_exact, abs=1e-3)

        speed_sq = row["vx"] ** 2 + row["vy"] ** 2 + row["vz"] ** 2
        e_cur = GRAVITY_MPS2 * row["z"] + 0.5 * speed_sq
        assert e_cur == pytest.approx(e0, rel=1e-4)


def test_classic_balsa_realistic_glide_performance() -> None:
    """examples/classic_balsa.yaml achieves > 20 m downrange glide and realistic L/D in calm air."""
    design = load_design(Path("examples/classic_balsa.yaml"))
    val = validate_design(design, airfoil_validator=validate_airfoil)
    assert val.valid, val.errors

    aero = AeroModel.from_design(design, val)
    sim = simulate_flight(design, get_wind_profile("calm"), validation=val, aero_model=aero)

    assert not sim.structural_failure
    assert sim.x_land_m > 20.0
    assert abs(sim.y_land_m) < 2.0
    assert sim.flight_time_s > 2.5

    # Energy-height effective glide ratio should be substantial for a built-up thermal glider
    e_height = RELEASE_HEIGHT_M + (design.launch.speed_mps**2) / (2.0 * GRAVITY_MPS2)
    eff_ld = sim.x_land_m / e_height
    assert eff_ld > 2.5


def test_cg_trim_tail_heavy_and_nose_heavy_degrade_glide() -> None:
    """Tail-heavy CG causes pitch-up/stall/worse glide; nose-heavy CG dives early."""
    base = load_design(Path("examples/classic_balsa.yaml"))
    val_base = validate_design(base, airfoil_validator=validate_airfoil)
    aero_base = AeroModel.from_design(base, val_base)
    sim_base = simulate_flight(base, get_wind_profile("calm"), validation=val_base, aero_model=aero_base)

    # Tail-heavy: move ballast aft to tail (position_frac=0.96) and increase slightly
    tail_heavy = copy.deepcopy(base)
    tail_heavy.ballast = [
        BallastSpec(name="tail_weight", mass_kg=0.045, parent="fuselage", position_frac=0.96)
    ]
    val_tail = validate_design(tail_heavy, airfoil_validator=validate_airfoil)
    assert val_tail.valid
    aero_tail = AeroModel.from_design(tail_heavy, val_tail)
    sim_tail = simulate_flight(tail_heavy, get_wind_profile("calm"), validation=val_tail, aero_model=aero_tail)

    # Nose-heavy: heavy nose ballast dives early
    nose_heavy = copy.deepcopy(base)
    nose_heavy.ballast = [
        BallastSpec(name="heavy_nose", mass_kg=0.095, parent="fuselage", position_frac=0.02)
    ]
    val_nose = validate_design(nose_heavy, airfoil_validator=validate_airfoil)
    assert val_nose.valid, val_nose.errors
    aero_nose = AeroModel.from_design(nose_heavy, val_nose)
    sim_nose = simulate_flight(nose_heavy, get_wind_profile("calm"), validation=val_nose, aero_model=aero_nose)

    max_alpha_base = max(r["alpha_deg"] for r in sim_base.telemetry)
    max_alpha_tail = max(r["alpha_deg"] for r in sim_tail.telemetry)

    assert sim_tail.x_land_m < sim_base.x_land_m * 0.75
    assert max_alpha_tail > max_alpha_base + 5.0
    assert sim_nose.x_land_m < sim_base.x_land_m * 0.75
    assert sim_nose.flight_time_s < sim_base.flight_time_s


def test_dihedral_resists_crosswind_roll_upset() -> None:
    """Polyhedral glider resists crosswind roll upset better than an identical zero-dihedral variant."""
    poly = load_design(Path("examples/classic_balsa.yaml"))
    flat = copy.deepcopy(poly)
    for sec in flat.surfaces[0].sections:
        sec.dihedral_deg = 0.0

    # Full-strength vertical gusts right down to the ground: the roll upset here comes from
    # gusts that differ across the span, which the default field keeps weak at flight height.
    wf = WindField(
        seed=303, mean_speed_mps=4.5, heading_deg=90.0, turbulence_intensity=0.22,
        vertical_gust_ratio=1.0, ground_blocking_height_m=0.5,
    )

    val_poly = validate_design(poly, airfoil_validator=validate_airfoil)
    val_flat = validate_design(flat, airfoil_validator=validate_airfoil)
    assert val_poly.valid and val_flat.valid

    sim_poly = simulate_flight(poly, wf, validation=val_poly, aero_model=AeroModel.from_design(poly, val_poly))
    sim_flat = simulate_flight(flat, wf, validation=val_flat, aero_model=AeroModel.from_design(flat, val_flat))

    max_roll_poly = max(abs(r["roll_deg"]) for r in sim_poly.telemetry)
    max_roll_flat = max(abs(r["roll_deg"]) for r in sim_flat.telemetry)

    assert max_roll_poly < max_roll_flat
    assert sim_poly.x_land_m > sim_flat.x_land_m


def test_weak_balsa_spar_snaps_vs_carbon_twin() -> None:
    """Intentionally thin balsa spar snaps mid-flight on high-speed launch and crashes much shorter."""
    base = load_design(Path("examples/classic_balsa.yaml"))

    weak = copy.deepcopy(base)
    weak.name = "weak_spar_balsa"
    weak.surfaces[0].structure.spar_material = "balsa"
    weak.surfaces[0].structure.spar_width_m = 0.0025
    weak.surfaces[0].structure.spar_height_m = 0.0032

    strong = copy.deepcopy(weak)
    strong.name = "strong_spar_carbon"
    strong.surfaces[0].structure.spar_material = "carbon"

    # Set launch speed near shared v_max so both launch fast
    vw0 = validate_design(weak, airfoil_validator=validate_airfoil)
    vs0 = validate_design(strong, airfoil_validator=validate_airfoil)
    v_test = min(vw0.max_launch_speed_mps, vs0.max_launch_speed_mps) - 0.1
    weak.launch.speed_mps = v_test
    strong.launch.speed_mps = v_test

    val_weak = validate_design(weak, airfoil_validator=validate_airfoil)
    val_strong = validate_design(strong, airfoil_validator=validate_airfoil)
    assert val_weak.valid and val_strong.valid

    wf = get_wind_profile("calm")
    sim_weak = simulate_flight(weak, wf, validation=val_weak, aero_model=AeroModel.from_design(weak, val_weak))
    sim_strong = simulate_flight(strong, wf, validation=val_strong, aero_model=AeroModel.from_design(strong, val_strong))

    assert sim_weak.structural_failure
    assert sim_weak.peak_stress_ratio >= 1.0
    break_events = [e for e in sim_weak.events if e.get("type") == "structural_failure"]
    assert len(break_events) >= 1
    assert "main_wing" in str(break_events[0].get("component", ""))

    assert not sim_strong.structural_failure
    assert sim_weak.x_land_m < 0.75 * sim_strong.x_land_m


@pytest.mark.parametrize(
    "yaml_path",
    [
        "examples/flying_wing.yaml",
        "examples/canard.yaml",
    ],
)
def test_flying_wing_and_canard_validate_and_fly_stably(yaml_path: str) -> None:
    """examples/flying_wing.yaml and examples/canard.yaml validate and complete stable flights."""
    design = load_design(Path(yaml_path))
    val = validate_design(design, airfoil_validator=validate_airfoil)
    assert val.valid, f"{yaml_path} failed validation: {val.errors}"

    aero = AeroModel.from_design(design, val)
    sim = simulate_flight(design, get_wind_profile("calm"), validation=val, aero_model=aero)
    assert not sim.structural_failure
    assert sim.x_land_m > 15.0
    assert abs(sim.y_land_m) < 3.0
    assert sim.flight_time_s > 2.0


def test_ground_effect_reduces_drag_and_increases_ld_near_ground() -> None:
    """At low altitude (h < b/2), McCormick ground effect reduces induced drag and boosts L/D."""
    design = load_design(Path("examples/classic_balsa.yaml"))
    val = validate_design(design, airfoil_validator=validate_airfoil)
    assert val.valid
    aero = AeroModel.from_design(design, val)

    vel = np.array([10.0 * np.cos(np.radians(4.0)), 0.0, 10.0 * np.sin(np.radians(4.0))], dtype=float)
    omega = np.zeros(3, dtype=float)
    rot = np.eye(3, dtype=float)
    cg = np.asarray(val.cg_m, dtype=float)

    ev_high = aero.evaluate_forces_and_moments(vel, omega, rot, np.array([0.0, 0.0, -10.0]), cg)
    ev_low = aero.evaluate_forces_and_moments(vel, omega, rot, np.array([0.0, 0.0, -0.15]), cg)

    assert ev_low.cl_total > ev_high.cl_total
    assert ev_low.cd_total < ev_high.cd_total
    assert (ev_low.cl_total / ev_low.cd_total) > (ev_high.cl_total / ev_high.cd_total)


def test_static_wet_noodle_spar_rejected() -> None:
    """An ultra-flexible long balsa wing that droops >15% under 1g self-weight is rejected in Stage 1."""
    design = load_design(Path("examples/classic_balsa.yaml"))
    design.surfaces[0].sections[1].length_m = 0.45
    design.surfaces[0].sections[2].length_m = 0.29  # 1.48 m total span
    design.surfaces[0].structure.spar_material = "balsa"
    design.surfaces[0].structure.spar_width_m = 0.002
    design.surfaces[0].structure.spar_height_m = 0.002

    val = validate_design(design, airfoil_validator=validate_airfoil)
    assert not val.valid
    assert any("too flexible" in e.lower() or "droop" in e.lower() for e in val.errors)


def test_steady_glide_ratio_separated_from_energy_glide() -> None:
    """Scorecard computes realistic steady descending L/D separate from energy-normalized range."""
    from gliderbench.scoring import _extract_sim_metrics

    design = load_design(Path("examples/classic_balsa.yaml"))
    val = validate_design(design, airfoil_validator=validate_airfoil)
    aero = AeroModel.from_design(design, val)
    sim = simulate_flight(design, get_wind_profile("calm"), validation=val, aero_model=aero)
    m = _extract_sim_metrics(sim, design.launch.speed_mps)

    assert m["steady_glide_ratio"] > 2.5
    assert m["effective_glide_ratio"] > 2.5
    c4 = aero.evaluate_uniform(10.0, 4.0)
    assert 8.0 < (c4.CL / c4.CD) < 35.0


@pytest.mark.parametrize(
    "yaml_path,expected_class",
    [
        ("examples/foamboard_glider.yaml", "foamboard"),
        ("examples/printed_lwpla_glider.yaml", "printed_pla"),
    ],
)
def test_phase2_foamboard_and_printed_lwpla_constructions(yaml_path: str, expected_class: str) -> None:
    """Foamboard and 3D-printed LW-PLA (+ streamlined pod) gliders validate, fly stably, and enforce class rules."""
    design = load_design(Path(yaml_path))
    assert design.construction == expected_class

    val = validate_design(design, airfoil_validator=validate_airfoil, allowed_construction=expected_class)
    assert val.valid, f"{yaml_path} failed validation: {val.errors}"

    # Wrong construction class must be rejected
    wrong_cls = "balsa_rib"
    val_wrong = validate_design(design, airfoil_validator=validate_airfoil, allowed_construction=wrong_cls)
    assert not val_wrong.valid

    aero = AeroModel.from_design(design, val)
    sim = simulate_flight(design, get_wind_profile("calm"), validation=val, aero_model=aero)
    assert not sim.structural_failure
    assert sim.x_land_m > 15.0
    assert sim.flight_time_s > 2.0


def test_phase2_construction_rules_and_pod_drag() -> None:
    """Foamboard rejects <5mm airfoils, printed_pla rejects <0.4mm walls, and pods add mass + realistic drag."""
    fb = load_design(Path("examples/foamboard_glider.yaml"))
    fb.surfaces[1].sections[1].chord_m = 0.04  # 9% of 40mm = 3.6mm < 5mm foamboard!
    val_fb = validate_design(fb, airfoil_validator=validate_airfoil)
    assert not val_fb.valid
    assert any("foamboard" in e.lower() for e in val_fb.errors)

    lw = load_design(Path("examples/printed_lwpla_glider.yaml"))
    lw_nopod = copy.deepcopy(lw)
    lw_nopod.pods = []
    v_pod = validate_design(lw, airfoil_validator=validate_airfoil)
    v_no = validate_design(lw_nopod, airfoil_validator=validate_airfoil)
    assert v_pod.valid and v_no.valid
    assert v_pod.mass_kg > v_no.mass_kg
    c_pod = AeroModel.from_design(lw, v_pod).evaluate_uniform(10.0, 2.0)
    c_no = AeroModel.from_design(lw_nopod, v_no).evaluate_uniform(10.0, 2.0)
    assert c_pod.CD > c_no.CD

    lw_thin = copy.deepcopy(lw)
    lw_thin.surfaces[0].structure.shell_wall_thickness_m = 0.0002  # below 0.4 mm nozzle min
    assert not validate_design(lw_thin, airfoil_validator=validate_airfoil).valid


@pytest.mark.parametrize("wind", ["calm", "gusty"])
def test_launch_is_from_cg_wherever_airframe_sits_in_body_frame(wind: str) -> None:
    """The CG is what leaves the hand at the release height, not the body-frame origin.

    An airframe drawn 1.8 m "down" its own body frame (a design that mistakes the release height
    for a boom coordinate) must fly exactly like the same airframe drawn at the origin, and the
    mesh snapshot must say where the CG is so a viewer can hang the mesh on the flight path.
    """
    base = load_design(Path("examples/classic_balsa.yaml"))
    offset = np.array([0.4, 0.0, 1.8])
    moved = base.model_copy(
        update={
            "booms": [
                b.model_copy(
                    update={
                        "start": tuple(float(v) for v in np.asarray(b.start) + offset),
                        "end": tuple(float(v) for v in np.asarray(b.end) + offset),
                    }
                )
                for b in base.booms
            ]
        }
    )

    results = []
    for design in (base, moved):
        val = validate_design(design, airfoil_validator=validate_airfoil)
        assert val.valid, val.errors
        sim = simulate_flight(design, get_wind_profile(wind), validation=val)
        results.append((val, sim))
    (val_a, sim_a), (val_b, sim_b) = results

    np.testing.assert_allclose(np.asarray(val_b.cg_m), np.asarray(val_a.cg_m) + offset, atol=1e-9)
    assert sim_b.geometry_mesh["cg_m"] == pytest.approx(list(val_b.cg_m))
    for sim in (sim_a, sim_b):
        first = sim.telemetry[0]
        assert (first["x"], first["y"], first["z"]) == pytest.approx((0.0, 0.0, RELEASE_HEIGHT_M))
    assert sim_b.termination == sim_a.termination
    assert sim_b.flight_time_s == pytest.approx(sim_a.flight_time_s, abs=1e-3)
    assert sim_b.x_land_m == pytest.approx(sim_a.x_land_m, abs=1e-3)
    assert sim_b.y_land_m == pytest.approx(sim_a.y_land_m, abs=1e-3)
