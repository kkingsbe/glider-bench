"""Verification tests for airfoils (NeuralFoil+Viterna), 3D VLM aero, and 3D wind field."""

from __future__ import annotations

import math

import numpy as np
import pytest

from soarsim.aero import AeroModel
from soarsim.airfoils import parse_airfoil, validate_airfoil
from soarsim.schema import (
    AirfoilSpec,
    BoomSpec,
    GliderDesign,
    LaunchSpec,
    LiftingSurfaceSpec,
    SectionSpec,
    StructureSpec,
)
from soarsim.structure import validate_design
from soarsim.wind import DEV_WIND_PROFILES, WindField


def _make_wing_only_design(
    *,
    half_span_m: float = 0.50,
    chord_m: float = 0.14,
    dihedral_deg: float = 0.0,
    airfoil_naca: str = "2412",
    with_tail: bool = False,
) -> GliderDesign:
    surfaces = [
        LiftingSurfaceSpec(
            name="main_wing",
            parent="fuselage",
            parent_station=0.35,
            symmetry="mirrored",
            incidence_deg=0.0,
            sections=[
                SectionSpec(length_m=0.0, chord_m=chord_m, airfoil=AirfoilSpec(naca4=airfoil_naca)),
                SectionSpec(
                    length_m=half_span_m,
                    dihedral_deg=dihedral_deg,
                    chord_m=chord_m,
                    airfoil=AirfoilSpec(naca4=airfoil_naca),
                ),
            ],
            structure=StructureSpec(
                spar_material="carbon",
                spar_width_m=0.004,
                spar_height_m=0.006,
                rib_spacing_m=0.06,
            ),
        )
    ]
    if with_tail:
        surfaces.append(
            LiftingSurfaceSpec(
                name="h_stab",
                parent="fuselage",
                parent_station=0.95,
                symmetry="mirrored",
                incidence_deg=0.0,
                sections=[
                    SectionSpec(length_m=0.0, chord_m=0.08, airfoil=AirfoilSpec(naca4="0008")),
                    SectionSpec(length_m=0.18, chord_m=0.06, airfoil=AirfoilSpec(naca4="0008")),
                ],
                structure=StructureSpec(
                    spar_material="spruce",
                    spar_width_m=0.0025,
                    spar_height_m=0.0025,
                    rib_spacing_m=0.06,
                ),
            )
        )
        surfaces.append(
            LiftingSurfaceSpec(
                name="v_fin",
                parent="fuselage",
                parent_station=0.95,
                symmetry="single",
                incidence_deg=0.0,
                sections=[
                    SectionSpec(length_m=0.0, dihedral_deg=90.0, chord_m=0.08, airfoil=AirfoilSpec(naca4="0008")),
                    SectionSpec(length_m=0.12, dihedral_deg=90.0, chord_m=0.05, airfoil=AirfoilSpec(naca4="0008")),
                ],
                structure=StructureSpec(
                    spar_material="spruce",
                    spar_width_m=0.0025,
                    spar_height_m=0.0025,
                    rib_spacing_m=0.06,
                ),
            )
        )

    return GliderDesign(
        name="aero_test",
        booms=[
            BoomSpec(
                name="fuselage",
                start=(0.40, 0.0, 0.0),
                end=(-0.60, 0.0, 0.0),
                shape="hollow_circle",
                material="carbon",
                width_m=0.010,
                wall_thickness_m=0.001,
                is_primary=True,
            )
        ],
        surfaces=surfaces,
        launch=LaunchSpec(elevation_deg=5.0, speed_mps=10.0),
    )


def test_airfoil_polar_smoothness_and_continuity_360() -> None:
    """Airfoil 360-deg polar must be finite, positive-CD, smooth, and periodic at +/-180 deg."""
    af = parse_airfoil(AirfoilSpec(naca4="2412"))
    polar = af.polar()

    alphas_deg = np.linspace(-180.0, 180.0, 721)
    alphas_rad = np.deg2rad(alphas_deg)
    re = np.full_like(alphas_rad, 8.0e4)
    cl, cd, cm = polar.lookup(alphas_rad, re)

    assert np.all(np.isfinite(cl))
    assert np.all(np.isfinite(cd))
    assert np.all(np.isfinite(cm))
    assert np.all(cd >= 0.002)

    # Check step-to-step smoothness (no abrupt jumps across NF-to-Viterna blend or +/-90 deg)
    assert float(np.max(np.abs(np.diff(cl)))) < 0.25
    assert float(np.max(np.abs(np.diff(cd)))) < 0.15
    assert float(np.max(np.abs(np.diff(cm)))) < 0.15

    # Check periodicity at -180 deg vs +180 deg
    assert cl[0] == pytest.approx(cl[-1], abs=1e-4)
    assert cd[0] == pytest.approx(cd[-1], abs=1e-4)
    assert cm[0] == pytest.approx(cm[-1], abs=1e-4)


def test_neuralfoil_low_re_cambered_vs_symmetric() -> None:
    """At low Re, cambered NACA 3410 has Cl0 > 0 & Cm0 < 0, while symmetric NACA 0012 has Cl0 ~ 0."""
    cambered = parse_airfoil(AirfoilSpec(naca4="3410")).polar()
    symm = parse_airfoil(AirfoilSpec(naca4="0012")).polar()

    cl_c0, cd_c0, cm_c0 = cambered.lookup(0.0, 6.0e4)
    cl_s0, cd_s0, cm_s0 = symm.lookup(0.0, 6.0e4)

    assert cl_c0 > 0.15
    assert cm_c0 < -0.02
    assert abs(cl_s0) < 0.03
    assert abs(cm_s0) < 0.02
    assert cd_c0 > 0.005 and cd_s0 > 0.005

    # Attached lift increases with alpha
    cl_s_pos, _, _ = symm.lookup(math.radians(5.0), 6.0e4)
    cl_s_neg, _, _ = symm.lookup(math.radians(-5.0), 6.0e4)
    assert cl_s_pos > 0.35
    assert cl_s_neg < -0.35


def test_3d_vlm_finite_aspect_ratio_lift_slope_and_downwash() -> None:
    """3D VLM calibration yields finite-AR lift slope < 2*pi, higher AR -> steeper slope, and wake downwash."""
    low_ar_design = _make_wing_only_design(half_span_m=0.25, chord_m=0.16, airfoil_naca="2412")
    high_ar_design = _make_wing_only_design(half_span_m=0.65, chord_m=0.10, airfoil_naca="2412")

    v_low = validate_design(low_ar_design, airfoil_validator=validate_airfoil)
    v_high = validate_design(high_ar_design, airfoil_validator=validate_airfoil)
    assert v_low.valid and v_high.valid

    aero_low = AeroModel.from_design(low_ar_design, v_low, use_vlm=True)
    aero_high = AeroModel.from_design(high_ar_design, v_high, use_vlm=True)

    c_low_0 = aero_low.evaluate_uniform(12.0, alpha_deg=0.0)
    c_low_5 = aero_low.evaluate_uniform(12.0, alpha_deg=5.0)
    slope_low = (c_low_5.CL - c_low_0.CL) / math.radians(5.0)

    c_high_0 = aero_high.evaluate_uniform(12.0, alpha_deg=0.0)
    c_high_5 = aero_high.evaluate_uniform(12.0, alpha_deg=5.0)
    slope_high = (c_high_5.CL - c_high_0.CL) / math.radians(5.0)

    assert 1.5 < slope_low < 2.0 * math.pi
    assert 2.5 < slope_high < 2.0 * math.pi
    assert slope_high > slope_low

    # Check dihedral roll-from-sideslip sign (Cl_beta < 0) and tail weathercock yaw sign (Cn_beta > 0)
    dihedral_tail = _make_wing_only_design(
        half_span_m=0.50, chord_m=0.14, dihedral_deg=8.0, airfoil_naca="2412", with_tail=True
    )
    v_dt = validate_design(dihedral_tail, airfoil_validator=validate_airfoil)
    assert v_dt.valid
    aero_dt = AeroModel.from_design(dihedral_tail, v_dt, use_vlm=True)

    # Check main_wing wake downwash influence onto h_stab exists and points downward (+z in FRD)
    h_batches = [b for b in aero_dt._batches if b.surface_name == "h_stab"]
    assert h_batches and "main_wing" in h_batches[0].wake_from_surface
    mean_downwash_z = float(np.mean(h_batches[0].wake_from_surface["main_wing"][:, 2]))
    assert mean_downwash_z > 0.0

    # Positive beta (wind from right) -> negative roll moment Cl < 0, positive yaw moment Cn > 0
    c_beta = aero_dt.evaluate_uniform(10.0, alpha_deg=3.0, beta_deg=6.0)
    assert c_beta.Cl < -1e-4
    assert c_beta.Cn > 1e-4
    assert c_beta.CY < -1e-4


def test_wind_determinism_and_presets() -> None:
    """WindField is strictly deterministic per seed and provides required dev presets."""
    for name in ("calm", "light_breeze", "crosswind", "gusty"):
        assert name in DEV_WIND_PROFILES

    pts = np.array([[0.0, 0.0, 1.8], [5.0, -0.5, 3.0], [10.0, 0.5, 4.5]])
    wf1 = WindField(seed=42, mean_speed_mps=4.5, heading_deg=120.0, turbulence_intensity=0.20)
    wf2 = WindField(seed=42, mean_speed_mps=4.5, heading_deg=120.0, turbulence_intensity=0.20)
    wf3 = WindField(seed=99, mean_speed_mps=4.5, heading_deg=120.0, turbulence_intensity=0.20)

    w1 = wf1.sample(pts, t=2.5)
    w2 = wf2.sample(pts, t=2.5)
    w3 = wf3.sample(pts, t=2.5)
    np.testing.assert_array_equal(w1, w2)
    assert not np.allclose(w1, w3)


def test_wind_boundary_layer_shear_and_spanwise_correlation() -> None:
    """Wind speed increases with altitude via power-law shear, and turbulence is spatially correlated."""
    wf_shear = WindField(seed=7, mean_speed_mps=5.0, heading_deg=0.0, turbulence_intensity=0.0)
    pts_z = np.array([[0.0, 0.0, 0.5], [0.0, 0.0, 2.0], [0.0, 0.0, 10.0]])
    w_z = wf_shear.sample(pts_z, t=0.0)
    assert w_z[0, 0] < w_z[1, 0] < w_z[2, 0]
    assert w_z[2, 0] == pytest.approx(5.0, rel=1e-6)
    assert w_z[1, 0] == pytest.approx(5.0 * (2.0 / 10.0) ** 0.16, rel=1e-6)

    # Spatial correlation across wingspan vs far apart
    wf_turb = WindField(seed=123, mean_speed_mps=4.0, heading_deg=90.0, turbulence_intensity=0.25)
    ts = np.linspace(0.0, 40.0, 400)
    p_left = np.array([0.0, -0.5, 3.0])
    p_right = np.array([0.0, 0.5, 3.0])
    p_far = np.array([0.0, 60.0, 3.0])

    u_l = np.array([wf_turb.sample(p_left, float(t))[2] for t in ts])
    u_r = np.array([wf_turb.sample(p_right, float(t))[2] for t in ts])
    u_f = np.array([wf_turb.sample(p_far, float(t))[2] for t in ts])

    corr_span = float(np.corrcoef(u_l, u_r)[0, 1])
    corr_far = float(np.corrcoef(u_l, u_f)[0, 1])
    assert corr_span > 0.80
    assert abs(corr_far) < 0.35
    assert corr_span > abs(corr_far) + 0.35
