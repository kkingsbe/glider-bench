"""Per-surface build methods, the `plate` method and the plate polar (design v2 only)."""
from pathlib import Path

import numpy as np
import pytest
import yaml
from pydantic import ValidationError

from gliderbench.workspace import starter_for
from soarsim import materials as mat
from soarsim.aero import AeroModel, _estimate_zero_lift_alpha
from soarsim.airfoils import (
    _FULL_ALPHA_DEG, _RE_GRID, balla_vad_plate, plate_polar, plate_zero_lift_alpha_deg,
)
from soarsim.schema import design_from_yaml, load_design
from soarsim.sim import simulate_flight
from soarsim.stability import stability_report
from soarsim.structure import validate_design
from soarsim.wind import get_wind_profile

ROOT = Path(__file__).resolve().parents[1]
CHUCK = ROOT / "examples" / "chuck_glider_v2.yaml"
FOAM = ROOT / "examples" / "foam_plate_v2.yaml"


def chuck():
    return yaml.safe_load(CHUCK.read_text())


def build(data, **kwargs):
    design = design_from_yaml(yaml.safe_dump(data))
    result = validate_design(design, **kwargs)
    return design, result


def component_mass(result, prefix):
    return sum(m for key, m in result.component_masses.items() if key.startswith(prefix))


# --- Additivity: designs that do not use the new fields keep their numbers ----------------------

# Mass (kg), calm distance (m), calm peak stress ratio. Re-captured when the lift solve became Weissinger's method with at least
# 8 strips per panel (distances before: 25.40, 12.24, 9.36, 9.06 m).
BEFORE = {
    "v2_balsa": (0.08891418904604378, 25.090494351696893, 0.12903483087510667),
    "v2_foamboard": (0.15002900851695267, 11.382321060677501, 0.057028994883206854),
    "v2_printed_pla": (0.26677030150975944, 8.87226168215992, 0.04068424784470545),
    "box_wing": (0.09922876187162373, 8.549743901680916, 0.029925240884406148),
}


@pytest.mark.parametrize("case", list(BEFORE))
def test_existing_v2_designs_keep_their_numbers(case):
    if case == "box_wing":
        design = load_design(ROOT / "docs" / "design-v2" / "design.yaml")
    else:
        design = design_from_yaml(starter_for(2, {"v2_balsa": None}.get(case, case.removeprefix("v2_"))))
    val = validate_design(design)
    assert val.valid, val.errors
    mass, distance, stress = BEFORE[case]
    assert val.mass_kg == pytest.approx(mass, rel=1e-9)
    result = simulate_flight(design, get_wind_profile("calm"), validation=val,
                             aero_model=AeroModel.from_design(design, val))
    assert result.x_land_m == pytest.approx(distance, rel=1e-9)
    assert result.peak_stress_ratio == pytest.approx(stress, rel=1e-9)


# --- Per-surface build method --------------------------------------------------------------------

def mixed(construction="balsa_rib", wing="foamboard", tail=None):
    data = yaml.safe_load(starter_for(2, construction))
    data["surfaces"]["main_wing"]["structure"]["method"] = wing
    if tail:
        data["surfaces"]["h_stab"]["structure"]["method"] = tail
    return data


def test_mixed_methods_sum_the_mass_of_each_method():
    design, val = build(mixed())
    assert val.valid, val.errors
    _, balsa = build(yaml.safe_load(starter_for(2)))
    _, foam = build(yaml.safe_load(starter_for(2, "foamboard")))
    assert component_mass(val, "segment:wing:") == pytest.approx(component_mass(foam, "segment:wing:"), rel=1e-12)
    assert component_mass(val, "segment:tailplane:") == pytest.approx(component_mass(balsa, "segment:tailplane:"), rel=1e-12)
    assert component_mass(val, "segment:fin:") == pytest.approx(component_mass(balsa, "segment:fin:"), rel=1e-12)
    assert design.surface_method("main_wing") == "foamboard" and design.surface_method("h_stab") == "balsa_rib"


def test_each_strip_gets_its_own_roughness_factor():
    design, val = build(mixed())
    aero = AeroModel.from_design(design, val)
    factors = {}
    for batch in aero._batches:
        factors.setdefault(batch.surface_name, set()).update(np.unique(batch.roughness))
    assert factors["main_wing"] == {mat.CONSTRUCTION_PROFILES["foamboard"].roughness_cd_factor}
    assert factors["h_stab"] == factors["v_fin"] == {mat.CONSTRUCTION_PROFILES["balsa_rib"].roughness_cd_factor}
    assert mat.CONSTRUCTION_PROFILES["plate"].roughness_cd_factor == 1.0
    assert len(aero._flat_rough) == aero._n_strips


def test_the_class_restriction_rejects_and_names_an_overriding_surface():
    _, val = build(mixed(), allowed_construction="balsa_rib")
    assert not val.valid
    assert any("'main_wing'" in e and "foamboard" in e and "balsa_rib" in e for e in val.errors)
    assert not any("'h_stab'" in e for e in val.errors)
    _, ok = build(yaml.safe_load(starter_for(2)), allowed_construction="balsa_rib")
    assert ok.valid


def test_covering_and_grade_follow_the_surface_method():
    data = mixed(wing="balsa_rib", construction="foamboard")
    data["surfaces"]["main_wing"]["structure"]["covering"] = "tissue"
    _, val = build(data)
    assert val.valid  # a balsa_rib wing on a foamboard design may be covered
    data = mixed()
    data["surfaces"]["main_wing"]["structure"]["covering"] = "tissue"
    with pytest.raises(ValidationError, match="main_wing.*`covering`.*balsa_rib or foam_core surface, not foamboard"):
        design_from_yaml(yaml.safe_dump(data))


# --- Plate schema errors -------------------------------------------------------------------------

def edit_plate(**fields):
    data = chuck()
    data["surfaces"]["main_wing"]["structure"].update(fields)
    return data


@pytest.mark.parametrize("data, message", [
    (edit_plate(plate_material=None), "needs `plate_material` and `plate_thickness_m`"),
    (edit_plate(plate_thickness_m=None), "needs `plate_material` and `plate_thickness_m`"),
    (edit_plate(plate_material="foamboard", plate_thickness_m=0.004), "`plate_thickness_m` must be 0.005"),
    (edit_plate(plate_thickness_m=0.0007), "plate_thickness_m"),
    (edit_plate(plate_thickness_m=0.013), "plate_thickness_m"),
    (edit_plate(plate_thickness_m=0.012), "section 'wing' has thickness over chord 0.1600.*0.01 to 0.1"),
    (edit_plate(plate_camber_frac=0.09), "plate_camber_frac"),
    (edit_plate(covering="tissue"), "cannot have a `covering`"),
    (edit_plate(plate_material="carbon"), "plate_material"),
])
def test_plate_schema_errors(data, message):
    with pytest.raises(ValidationError, match=message):
        design_from_yaml(yaml.safe_dump(data))


def test_thin_ratio_is_reported_at_a_station_of_a_longer_chord():
    data = edit_plate(plate_thickness_m=0.0008)
    data["sections"]["wing"]["chord_m"] = 0.09
    with pytest.raises(ValidationError, match="section 'wing' has thickness over chord 0.0089"):
        design_from_yaml(yaml.safe_dump(data))


def test_the_plate_airfoil_belongs_to_plate_surfaces_only():
    data = chuck()
    data["sections"]["wing"]["airfoil"] = {"naca4": "2412"}
    with pytest.raises(ValidationError, match="must use the airfoil `name: plate`"):
        design_from_yaml(yaml.safe_dump(data))
    data = yaml.safe_load(starter_for(2))
    data["sections"]["wing_root"]["airfoil"] = {"name": "plate"}
    with pytest.raises(ValidationError, match="uses the `plate` airfoil"):
        design_from_yaml(yaml.safe_dump(data))


def test_plate_fields_are_rejected_on_a_surface_that_is_not_a_plate():
    data = yaml.safe_load(starter_for(2))
    data["surfaces"]["main_wing"]["structure"]["plate_camber_frac"] = 0.02
    with pytest.raises(ValidationError, match="`plate_camber_frac` apply only to a surface whose method is `plate`"):
        design_from_yaml(yaml.safe_dump(data))
    data = yaml.safe_load(starter_for(2))
    data["surfaces"]["main_wing"]["structure"]["plate_material"] = "balsa"
    with pytest.raises(ValidationError, match="apply only to a surface whose method is `plate`"):
        design_from_yaml(yaml.safe_dump(data))


# --- Plate mass, stiffness and failure -----------------------------------------------------------

def test_plate_mass_is_density_thickness_and_arc_length_times_area():
    data = chuck()  # a flat planform, so that the area is chord times span
    data["points_m"]["wing_left"][2] = data["points_m"]["wing_right"][2] = 0.0
    design, val = build(data)
    assert val.valid, val.errors
    area = 0.075 * 2 * 0.225
    rho = mat.stock_material("balsa_light").density_kg_m3
    assert component_mass(val, "segment:main_wing:") == pytest.approx(rho * 0.0025 * (1 + 8 / 3 * 0.03**2) * area, rel=1e-9)
    area_tail = 0.050 * 2 * np.hypot(0.080, 0.0)
    assert component_mass(val, "segment:h_stab:") == pytest.approx(rho * 0.0016 * area_tail, rel=1e-9)
    # No ribs, strips or covering, and no spar in a spar-less surface: the sheet is the whole surface.
    assert len(val.structural_model.surface_sides["main_wing", "0"].elements) == 4


def test_a_plate_with_a_spar_adds_the_rod_to_the_sheet():
    data = yaml.safe_load(FOAM.read_text())
    data["points_m"]["wing_left"][2] = data["points_m"]["wing_right"][2] = 0.0
    design, val = build(data)
    assert val.valid, val.errors
    sheet = mat.stock_material("foamboard").density_kg_m3 * 0.005 * (1 + 8 / 3 * 0.03**2) * 0.14 * 2 * 0.3
    rod = mat.stock_material("carbon").density_kg_m3 * np.pi * 0.0015**2 * 2 * 0.3
    assert component_mass(val, "segment:wing_rod:") == pytest.approx(sheet + rod, rel=1e-9)


def test_plate_layer_stiffness_ignores_camber():
    for camber in (0.0, 0.06):
        data = edit_plate(plate_camber_frac=camber)
        design, val = build(data)
        beam = val.structural_model.frame.beams["segment:main_wing:0"]
        e = mat.stock_material("balsa_light").elastic_modulus_pa
        assert [layer.name for layer in beam.layers] == ["sheet"]
        assert beam.eif == pytest.approx(e * 0.075 * 0.0025**3 / 12)
        assert beam.eic == pytest.approx(e * 0.0025 * 0.075**3 / 12)
        assert beam.mass_per_length == pytest.approx(
            mat.stock_material("balsa_light").density_kg_m3 * 0.075 * 0.0025)


def test_a_plate_that_is_too_thin_breaks_in_flight_at_the_sheet():
    data = edit_plate(plate_thickness_m=0.0008)
    data["launch"]["speed_mps"] = 15
    design, val = build(data)
    assert val.valid, val.errors
    result = simulate_flight(design, validation=val, max_time=0.3)
    event = next(e for e in result.events if e["type"] == "structural_failure")
    assert event["layer"] == "sheet" and event["surface"] == "main_wing"


def test_spar_checks_on_a_plate():
    data = yaml.safe_load(FOAM.read_text())
    data["stock"]["rod"]["width_m"] = 0.001
    _, val = build(data)
    assert not val.valid and any("below minimum" in e for e in val.errors)
    data = yaml.safe_load(FOAM.read_text())
    data["stock"]["rod"]["width_m"] = 0.07  # a rod wider than 40 % of the chord is refused, one that is thicker than the sheet is not
    _, val = build(data)
    assert not val.valid and any("exceeds 40% of local chord" in e for e in val.errors)
    data = yaml.safe_load(FOAM.read_text())
    data["stock"]["rod"]["width_m"] = 0.008  # thicker than the 5 mm sheet: no internal-fit check on a plate
    _, val = build(data)
    assert val.valid, val.errors


# --- The plate polar -----------------------------------------------------------------------------

# Balla and Vad evaluated at Re = 1e5, as listed in the research file: h -> alpha 0, 2, 4, 6, 8.
TABLE_CL = {0: (0.01, 0.27, 0.50, 0.67, 0.80), 2: (0.15, 0.36, 0.54, 0.71, 0.85),
            4: (0.30, 0.50, 0.67, 0.83, 0.96), 6: (0.46, 0.69, 0.88, 1.03, 1.14)}
TABLE_CD = {0: (0.018, 0.033, 0.056, 0.088, 0.128), 2: (0.017, 0.034, 0.065, 0.109, 0.165),
            4: (0.023, 0.043, 0.079, 0.129, 0.193), 6: (0.035, 0.060, 0.097, 0.147, 0.211)}


def test_balla_and_vad_fit_reproduces_the_listed_table():
    for h in TABLE_CL:
        cl, cd = balla_vad_plate(np.array([0.0, 2.0, 4.0, 6.0, 8.0]), h, 1.0e5)
        assert cl == pytest.approx(TABLE_CL[h], abs=0.005 + 1e-9)
        assert cd == pytest.approx(TABLE_CD[h], abs=0.0005 + 1e-9)
    cl, cd = balla_vad_plate(0.0, 6, 4.0e4)
    assert cl == pytest.approx(0.40, abs=0.005) and cd == pytest.approx(0.040, abs=0.0005)
    cl, cd = balla_vad_plate(4.0, 6, 4.0e4)
    assert cl == pytest.approx(0.80, abs=0.005) and cd == pytest.approx(0.105, abs=0.0005)


@pytest.mark.parametrize("camber", [0.0, 0.02, 0.04, 0.06, 0.08])
def test_plate_polar_is_continuous_positive_and_monotone_in_the_attached_range(camber):
    polar = plate_polar(camber, 0.03)
    assert polar.cl_table.shape == polar.cd_table.shape == polar.cm_table.shape == (361, len(_RE_GRID)) == (361, 8)
    assert np.all(np.isfinite(polar.cl_table)) and np.all(polar.cd_table > 0)
    assert np.max(np.abs(np.diff(polar.cl_table, axis=0))) < 0.25  # no jump on the 1 degree grid
    a0 = plate_zero_lift_alpha_deg(camber)
    lo = int(np.ceil(a0 - 6.0)) + 180
    for j in range(len(_RE_GRID)):
        attached = polar.cl_table[lo:8 + 180 + 1, j]
        assert np.all(np.diff(attached) >= -1e-12), (camber, j)


def test_plate_polar_cross_checks_and_zero_lift_angle():
    polar = plate_polar(0.06, 0.03)
    cl, cd, cm = polar.lookup(0.0, 4.0e4)
    assert cl == pytest.approx(0.40, abs=0.02)  # Schmitz: 0.4 at zero angle for a 6 % plate
    assert cm == pytest.approx(-np.pi * 0.6 * 0.06)
    for camber in (0.0, 0.02, 0.04, 0.06, 0.08):
        a0 = plate_zero_lift_alpha_deg(camber)
        assert -10.0 <= a0 <= 0.0
        assert np.rad2deg(_estimate_zero_lift_alpha(plate_polar(camber, 0.03))) == pytest.approx(a0, abs=0.3)
    assert plate_zero_lift_alpha_deg(0.0) == 0.0
    assert plate_zero_lift_alpha_deg(0.06) < plate_zero_lift_alpha_deg(0.02) < 0.0


def test_flat_plate_polar_is_antisymmetric_in_lift_and_symmetric_in_drag():
    polar = plate_polar(0.0, 0.03)
    n = len(_FULL_ALPHA_DEG)
    i = np.arange(1, 180)
    for table, sign in ((polar.cl_table, -1.0), (polar.cd_table, 1.0)):
        assert np.allclose(table[180 + i], sign * table[180 - i], atol=1e-12)
    assert np.allclose(polar.cl_table[180], 0.0) and n == 361


def test_plate_polar_cache_and_thickness_drag_factor():
    assert plate_polar(0.0601, 0.0302) is plate_polar(0.06, 0.03)
    assert plate_polar(0.06, 0.03) is not plate_polar(0.05, 0.03)
    thin, ref, thick = (plate_polar(0.04, t) for t in (0.01, 0.03, 0.06))
    row = 180 + 4
    j = 4
    assert thick.cd_table[row, j] / ref.cd_table[row, j] == pytest.approx(1.12)
    assert thin.cd_table[row, j] / ref.cd_table[row, j] == pytest.approx(0.92)  # 1 + 4 (0.01 - 0.03)
    assert np.allclose(thick.cl_table[:, j], ref.cl_table[:, j])
    assert plate_polar(0.04, 0.0).cd_table[row, j] / ref.cd_table[row, j] == pytest.approx(0.9)  # floored at 0.9


def test_deep_stall_uses_the_same_plateau_as_airfoils():
    polar = plate_polar(0.04, 0.03)
    assert polar.cd_table[180 + 90, 4] == pytest.approx(1.32)


# --- The two examples ----------------------------------------------------------------------------

@pytest.mark.parametrize("path", [CHUCK, FOAM], ids=lambda p: p.stem)
def test_plate_examples_validate_are_stable_and_fly_without_breaking(path):
    design = load_design(path)
    val = validate_design(design)
    assert val.valid, val.errors
    assert all(design.surface_method(name) == "plate" for name in ("main_wing", "h_stab", "v_fin"))
    stab = stability_report(design, val)
    assert stab.static_margin_frac_mac > 0 and stab.pitch_stable and stab.yaw_stable
    aero = AeroModel.from_design(design, val)
    for wind in ("calm", "light_breeze"):
        result = simulate_flight(design, get_wind_profile(wind), validation=val, aero_model=aero)
        assert not result.structural_failure and result.termination == "ground_contact", (wind, result.events)
        assert result.x_land_m > 0
