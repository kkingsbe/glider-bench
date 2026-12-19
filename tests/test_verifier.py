"""Verification tests for Stage 1 static verifier, mass/inertia integration, and Stage 2 loads."""

from __future__ import annotations

import math

import numpy as np
import pytest
from pydantic import ValidationError

from soarsim.airfoils import parse_naca4, validate_airfoil
from soarsim.materials import (
    BALLAST_DENSITY_KG_M3,
    BALSA,
    CARBON,
    SKIN_CLEARANCE_M,
    max_launch_speed,
)
from soarsim.schema import (
    AirfoilSpec,
    BallastSpec,
    BoomSpec,
    GliderDesign,
    LaunchSpec,
    LiftingSurfaceSpec,
    SectionSpec,
    StructureSpec,
)
from soarsim.structure import (
    aggregate_mass_properties,
    compute_cross_section,
    evaluate_structural_loads,
    validate_design,
)


def _make_baseline_design(
    *,
    wing_half_span: float = 0.45,
    fuselage_start: tuple[float, float, float] = (0.40, 0.0, 0.0),
    fuselage_end: tuple[float, float, float] = (-0.60, 0.0, 0.0),
    spar_height_m: float = 0.006,
    spar_material: str = "spruce",
    wing_root_le: tuple[float, float, float] | None = None,
    wing_parent_station: float | None = 0.25,
    airfoil: AirfoilSpec | None = None,
    ballast: list[BallastSpec] | None = None,
    launch_speed_mps: float = 10.0,
    launch_elevation_deg: float = 10.0,
) -> GliderDesign:
    af = airfoil or AirfoilSpec(naca4="2412")
    return GliderDesign(
        name="test_glider",
        booms=[
            BoomSpec(
                name="fuselage",
                start=fuselage_start,
                end=fuselage_end,
                shape="hollow_circle",
                material="carbon",
                width_m=0.010,
                wall_thickness_m=0.001,
                is_primary=True,
            )
        ],
        surfaces=[
            LiftingSurfaceSpec(
                name="main_wing",
                parent="fuselage",
                parent_station=wing_parent_station,
                root_le=wing_root_le,
                symmetry="mirrored",
                incidence_deg=2.0,
                sections=[
                    SectionSpec(
                        length_m=0.0,
                        dihedral_deg=0.0,
                        sweep_deg=0.0,
                        chord_m=0.15,
                        twist_deg=0.0,
                        airfoil=af,
                    ),
                    SectionSpec(
                        length_m=wing_half_span,
                        dihedral_deg=4.0,
                        sweep_deg=0.0,
                        chord_m=0.12,
                        twist_deg=-1.0,
                        airfoil=af,
                    ),
                ],
                structure=StructureSpec(
                    spar_material=spar_material,  # type: ignore[arg-type]
                    spar_shape="solid_rect",
                    spar_x_frac=0.30,
                    spar_width_m=0.004,
                    spar_height_m=spar_height_m,
                    rib_thickness_m=0.002,
                    rib_spacing_m=0.06,
                    le_width_m=0.004,
                    le_height_m=0.004,
                    te_width_m=0.006,
                    te_height_m=0.002,
                ),
            )
        ],
        ballast=ballast or [],
        launch=LaunchSpec(elevation_deg=launch_elevation_deg, speed_mps=launch_speed_mps),
    )


def test_analytic_uniform_rectangular_beam_inertia() -> None:
    """Verify exact mass and 3x3 inertia tensor for a uniform rectangular beam."""
    length = 1.0
    width = 0.020  # y-width
    height = 0.030  # z-height
    design = GliderDesign(
        name="rect_beam_test",
        booms=[
            BoomSpec(
                name="fuselage",
                start=(0.5, 0.0, 0.0),
                end=(-0.5, 0.0, 0.0),
                shape="solid_rect",
                material="balsa",
                width_m=width,
                height_m=height,
                is_primary=True,
            )
        ],
        surfaces=[
            LiftingSurfaceSpec(
                name="wing",
                parent="fuselage",
                parent_station=0.5,
                symmetry="mirrored",
                sections=[
                    SectionSpec(length_m=0.0, chord_m=0.10, airfoil=AirfoilSpec(naca4="0012")),
                    SectionSpec(length_m=0.20, chord_m=0.10, airfoil=AirfoilSpec(naca4="0012")),
                ],
                structure=StructureSpec(
                    spar_material="balsa",
                    spar_width_m=0.003,
                    spar_height_m=0.004,
                    rib_spacing_m=0.05,
                ),
            )
        ],
        launch=LaunchSpec(elevation_deg=5.0, speed_mps=8.0),
    )

    res = validate_design(design, airfoil_validator=validate_airfoil)
    assert res.valid, f"Unexpected validation errors: {res.errors}"
    bm = res.structural_model.booms["fuselage"]

    expected_mass = BALSA.density_kg_m3 * width * height * length
    expected_ixx = expected_mass * (width**2 + height**2) / 12.0
    expected_iyy = expected_mass * (length**2 + height**2) / 12.0
    expected_izz = expected_mass * (length**2 + width**2) / 12.0

    assert bm.mass_kg == pytest.approx(expected_mass, rel=1e-9)
    np.testing.assert_allclose(bm.centroid_m, [0.0, 0.0, 0.0], atol=1e-12)
    np.testing.assert_allclose(
        bm.inertia_local_kg_m2,
        np.diag([expected_ixx, expected_iyy, expected_izz]),
        rtol=1e-9,
        atol=1e-12,
    )


def test_analytic_hollow_circular_tube_inertia() -> None:
    """Verify exact mass and inertia tensor for a hollow circular carbon boom."""
    length = 0.80
    outer_d = 0.012
    wall_t = 0.0015
    ro = 0.5 * outer_d
    ri = ro - wall_t

    design = GliderDesign(
        name="tube_test",
        booms=[
            BoomSpec(
                name="fuselage",
                start=(0.40, 0.0, 0.0),
                end=(-0.40, 0.0, 0.0),
                shape="hollow_circle",
                material="carbon",
                width_m=outer_d,
                wall_thickness_m=wall_t,
                is_primary=True,
            )
        ],
        surfaces=[
            LiftingSurfaceSpec(
                name="wing",
                parent="fuselage",
                parent_station=0.5,
                symmetry="mirrored",
                sections=[
                    SectionSpec(length_m=0.0, chord_m=0.10, airfoil=AirfoilSpec(naca4="0012")),
                    SectionSpec(length_m=0.20, chord_m=0.10, airfoil=AirfoilSpec(naca4="0012")),
                ],
                structure=StructureSpec(
                    spar_material="carbon",
                    spar_width_m=0.003,
                    spar_height_m=0.004,
                    rib_spacing_m=0.05,
                ),
            )
        ],
        launch=LaunchSpec(elevation_deg=5.0, speed_mps=8.0),
    )

    res = validate_design(design, airfoil_validator=validate_airfoil)
    assert res.valid, f"Unexpected validation errors: {res.errors}"
    bm = res.structural_model.booms["fuselage"]

    area = math.pi * (ro**2 - ri**2)
    expected_mass = CARBON.density_kg_m3 * area * length
    expected_ixx = 0.5 * expected_mass * (ro**2 + ri**2)
    expected_i_perp = expected_mass * (length**2 / 12.0 + 0.25 * (ro**2 + ri**2))

    assert bm.mass_kg == pytest.approx(expected_mass, rel=1e-9)
    np.testing.assert_allclose(
        bm.inertia_local_kg_m2,
        np.diag([expected_ixx, expected_i_perp, expected_i_perp]),
        rtol=1e-9,
        atol=1e-12,
    )


def test_parallel_axis_ballast_shift() -> None:
    """Adding off-CG ballast must match the exact 3D parallel-axis theorem."""
    base_design = _make_baseline_design(ballast=[])
    base_res = validate_design(base_design, airfoil_validator=validate_airfoil)
    assert base_res.valid

    m_bal = 0.030
    bal_design = _make_baseline_design(
        ballast=[
            BallastSpec(
                name="nose_lead",
                mass_kg=m_bal,
                parent="fuselage",
                position_frac=0.05,
            )
        ]
    )
    bal_res = validate_design(bal_design, airfoil_validator=validate_airfoil)
    assert bal_res.valid

    m0 = base_res.mass_kg
    cg0 = np.array(base_res.cg_m)
    i0 = np.array(base_res.inertia_kg_m2)

    bm = bal_res.structural_model.booms["fuselage"]
    r_bal = bm.start_m + 0.05 * (bm.end_m - bm.start_m)
    r_lead = (3.0 * m_bal / (4.0 * math.pi * BALLAST_DENSITY_KG_M3)) ** (1.0 / 3.0)
    i_bal_local = (2.0 / 5.0) * m_bal * (r_lead**2) * np.eye(3)

    m_tot = m0 + m_bal
    cg_expected = (m0 * cg0 + m_bal * r_bal) / m_tot
    d0 = cg0 - cg_expected
    db = r_bal - cg_expected
    i_expected = (
        i0
        + m0 * (np.dot(d0, d0) * np.eye(3) - np.outer(d0, d0))
        + i_bal_local
        + m_bal * (np.dot(db, db) * np.eye(3) - np.outer(db, db))
    )

    assert bal_res.mass_kg == pytest.approx(m_tot, rel=1e-9)
    np.testing.assert_allclose(bal_res.cg_m, cg_expected, atol=1e-10)
    np.testing.assert_allclose(bal_res.inertia_kg_m2, i_expected, rtol=1e-8, atol=1e-11)


def test_parent_station_positions_surfaces_along_boom() -> None:
    """Surfaces attached to a boom via parent_station must sit at distinct stations."""
    design = _make_baseline_design(wing_parent_station=0.20)
    res = validate_design(design, airfoil_validator=validate_airfoil)
    assert res.valid
    # Fuselage is [0.40, 0, 0] -> [-0.60, 0, 0]; station 0.20 is x = 0.20 m
    wing_right = res.structural_model.surface_sides[("main_wing", "right")]
    assert wing_right.station_le_m[0, 0] == pytest.approx(0.20, abs=1e-6)


def test_rejects_oversized_span_and_length() -> None:
    """Designs exceeding 1.5 m span or 1.5 m length must be rejected."""
    oversized_span = _make_baseline_design(wing_half_span=0.80)  # total span ~1.60 m
    res_span = validate_design(oversized_span, airfoil_validator=validate_airfoil)
    assert not res_span.valid
    assert any("span" in e.lower() for e in res_span.errors)

    oversized_len = _make_baseline_design(
        fuselage_start=(0.80, 0.0, 0.0),
        fuselage_end=(-0.80, 0.0, 0.0),  # 1.60 m length
    )
    res_len = validate_design(oversized_len, airfoil_validator=validate_airfoil)
    assert not res_len.valid
    assert any("length" in e.lower() for e in res_len.errors)


def test_rejects_disconnected_floating_wing() -> None:
    """A surface whose root is detached from its parent boom must be rejected."""
    floating = _make_baseline_design(
        wing_root_le=(0.10, 0.25, 0.0),  # 25 cm lateral gap from centerline boom
        wing_parent_station=None,
    )
    res = validate_design(floating, airfoil_validator=validate_airfoil)
    assert not res.valid
    assert any("detached" in e.lower() or "disconnected" in e.lower() for e in res.errors)


def test_rejects_spar_exceeding_airfoil_thickness() -> None:
    """A spar taller than internal airfoil thickness minus skin clearance must fail."""
    # NACA 2412 at x/c=0.30 has t/c ~ 0.12; at chord 0.12 m, local t ~ 14.4 mm
    oversized_spar = _make_baseline_design(spar_height_m=0.020)
    res = validate_design(oversized_spar, airfoil_validator=validate_airfoil)
    assert not res.valid
    assert any("spar_height_m" in e and "thickness" in e.lower() for e in res.errors)


def test_rejects_adversarial_jagged_and_ood_airfoils() -> None:
    """Jagged sawtooth, self-intersecting, and extreme t/c airfoils must be rejected."""
    base_coords = parse_naca4("0012", n_points=51)

    # 1. Adversarial sawtooth perturbation on upper/lower surface
    jagged = base_coords.copy()
    mid_mask = (jagged[:, 0] > 0.15) & (jagged[:, 0] < 0.85)
    indices = np.where(mid_mask)[0]
    jagged[indices[::2], 1] += 0.012
    jagged[indices[1::2], 1] -= 0.012
    res_jag = validate_airfoil(jagged)
    assert not res_jag.valid

    design_jag = _make_baseline_design(
        airfoil=AirfoilSpec(coordinates=[(float(x), float(y)) for x, y in jagged])
    )
    res_design_jag = validate_design(design_jag, airfoil_validator=validate_airfoil)
    assert not res_design_jag.valid

    # 2. Self-intersecting twisted airfoil (crosses upper/lower at mid-chord)
    twisted = base_coords.copy()
    rear = twisted[:, 0] > 0.45
    twisted[rear, 1] = -twisted[rear, 1]
    assert not validate_airfoil(twisted).valid

    # 3. Ultra-thin t/c < 0.03 and ultra-thick t/c > 0.25
    assert not validate_airfoil(AirfoilSpec(naca4="0002")).valid
    assert not validate_airfoil(AirfoilSpec(naca4="0030")).valid


def test_rejects_launch_speed_above_vmax() -> None:
    """Launch speed exceeding human throw curve v_max(m) must be rejected."""
    probe = validate_design(_make_baseline_design(launch_speed_mps=5.0), airfoil_validator=validate_airfoil)
    assert probe.valid
    v_max = max_launch_speed(probe.mass_kg)
    assert probe.max_launch_speed_mps == pytest.approx(v_max, rel=1e-9)

    too_fast = _make_baseline_design(launch_speed_mps=v_max + 0.5)
    res = validate_design(too_fast, airfoil_validator=validate_airfoil)
    assert not res.valid
    assert any("v_max" in e or "exceeds human throw limit" in e.lower() for e in res.errors)


def test_supports_cst_and_raw_valid_airfoils() -> None:
    """Valid CST and raw coordinate airfoils pass validation."""
    cst_design = _make_baseline_design(
        airfoil=AirfoilSpec(
            name="reflex_test",
            cst_upper=[0.16, 0.17, 0.12, 0.15],
            cst_lower=[-0.11, -0.05, -0.01, 0.04],
        )
    )
    assert validate_design(cst_design, airfoil_validator=validate_airfoil).valid

    coords = parse_naca4("2412", n_points=41)
    raw_design = _make_baseline_design(
        airfoil=AirfoilSpec(
            name="raw_2412",
            coordinates=[(float(x), float(y)) for x, y in coords],
        )
    )
    assert validate_design(raw_design, airfoil_validator=validate_airfoil).valid


def test_stage2_cantilever_bending_load_accuracy() -> None:
    """Stage 2 dynamic load solver must match analytic tip-to-root spar bending stress."""
    design = _make_baseline_design(spar_material="balsa", spar_height_m=0.004)
    res = validate_design(design, airfoil_validator=validate_airfoil)
    assert res.valid
    model = res.structural_model
    right_side = model.surface_sides[("main_wing", "right")]
    tip_pos = right_side.spar_stations[-1].station_pos_m
    root_pos = right_side.spar_stations[0].station_pos_m
    moment_arm = float(np.linalg.norm(tip_pos - root_pos))

    # Apply a pure upward (-z in FRD) point load at the right wingtip
    tip_force = np.array([0.0, 0.0, -5.0])
    # Zero inertial relief test: specific_force_body = 0
    loads = evaluate_structural_loads(
        model,
        surface_strip_forces={("main_wing", "right"): (np.array([tip_pos]), np.array([tip_force]))},
        specific_force_body=(0.0, 0.0, 0.0),
    )
    comp_load = loads.loads["surface:main_wing:right"]
    expected_moment = 5.0 * moment_arm
    cs = right_side.spar_cs
    expected_sigma = expected_moment * cs.c_height_m / cs.iyy_area_m4
    assert comp_load.bending_moment_nm == pytest.approx(expected_moment, rel=0.02)
    assert comp_load.bending_stress_pa == pytest.approx(expected_sigma, rel=0.03)
    assert comp_load.stress_ratio > 1.0
    assert any(fc.component == "surface:main_wing:right" for fc in loads.failed_components)


def test_rejects_excessive_rib_spacing_and_launch_elevation_bounds() -> None:
    """Excessive rib spacing and out-of-range launch elevation [-30, +75] deg must be rejected."""
    bad_rib = _make_baseline_design()
    bad_rib.surfaces[0].structure.rib_spacing_m = 0.16  # > MAX_RIB_SPACING_M (0.12 m)
    res_rib = validate_design(bad_rib, airfoil_validator=validate_airfoil)
    assert not res_rib.valid
    assert any("rib_spacing_m" in e for e in res_rib.errors)

    with pytest.raises(ValidationError):
        LaunchSpec(elevation_deg=76.0, speed_mps=8.0)
    with pytest.raises(ValidationError):
        LaunchSpec(elevation_deg=-31.0, speed_mps=8.0)


def test_surface_to_surface_connectivity_and_unknown_parent_rejection() -> None:
    """Winglets attached to a parent surface pass; surfaces with unknown parent fail."""
    design = _make_baseline_design()
    winglet = LiftingSurfaceSpec(
        name="winglet",
        parent="main_wing",
        parent_station=1.0,
        symmetry="mirrored",
        sections=[
            SectionSpec(length_m=0.0, dihedral_deg=85.0, chord_m=0.10, airfoil=AirfoilSpec(naca4="0008")),
            SectionSpec(length_m=0.08, dihedral_deg=85.0, chord_m=0.06, airfoil=AirfoilSpec(naca4="0008")),
        ],
        structure=StructureSpec(
            spar_material="balsa",
            spar_width_m=0.0025,
            spar_height_m=0.0025,
            rib_spacing_m=0.05,
        ),
    )
    design.surfaces.append(winglet)
    res_ok = validate_design(design, airfoil_validator=validate_airfoil)
    assert res_ok.valid, res_ok.errors

    bad = _make_baseline_design()
    bad.surfaces[0].parent = "missing_boom"
    res_bad = validate_design(bad, airfoil_validator=validate_airfoil)
    assert not res_bad.valid
    assert any("parent" in e.lower() or "missing_boom" in e for e in res_bad.errors)
