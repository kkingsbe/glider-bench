"""Section geometry from the airfoil outline, the `foam_core` method and the sheeted D-box (design v2 only)."""
import copy
from pathlib import Path

import numpy as np
import pytest
import yaml
from pydantic import ValidationError

from gliderbench.workspace import starter_for
from soarsim import materials as mat
from soarsim.aero import AeroModel
from soarsim.schema import AirfoilSpec, design_from_yaml, load_design
from soarsim.airfoils import validate_airfoil
from soarsim.sim import simulate_flight
from soarsim.stability import stability_report
from soarsim.structure import (
    AirfoilGeometrySummary, PartGeometry, SectionProps, _airfoil_checker, section_geometry, validate_design,
)
from soarsim.wind import get_wind_profile

ROOT = Path(__file__).resolve().parents[1]
FOAM_CORE = ROOT / "examples" / "foam_core_v2.yaml"
DBOX = ROOT / "examples" / "dbox_v2.yaml"
E_BALSA = mat.stock_material("balsa").elastic_modulus_pa
G = lambda material: mat.stock_material(material).elastic_modulus_pa / 2.6  # the solver's shear modulus


def build(data):
    design = design_from_yaml(yaml.safe_dump(data))
    return design, validate_design(design)


def component_mass(result, prefix):
    return sum(m for key, m in result.component_masses.items() if key.startswith(prefix))


def naca(code="2412"):
    """The summary the structure sees: the airfoil checker with the default NeuralFoil validator."""
    return _airfoil_checker(validate_airfoil)(AirfoilSpec(naca4=code))


def beam(val, member, i=0):
    return val.structural_model.frame.beams[f"segment:{member}:{i}"]


def layer(b, name):
    return next(l for l in b.layers if l.name == name)


# --- Additivity: designs that do not use the new fields keep their numbers ----------------------

# Mass (kg), peak stress ratio and distance (m) in calm air. Re-captured when the lift solve became Weissinger's method with at
# least 8 strips per panel (distances before: 25.40, 12.24, 9.36, 9.06, 11.95, 8.92 m).
BEFORE = {
    "starter_balsa": (0.08891418904604378, 0.12903483087510667, 25.090494351696893),
    "starter_foamboard": (0.15002900851695267, 0.057028994883206854, 11.382321060677501),
    "starter_printed": (0.26677030150975944, 0.04068424784470545, 8.87226168215992),
    "box_wing": (0.09922876187162373, 0.029925240884406148, 8.549743901680916),
    "foam_plate": (0.0781053753409679, 0.21604588101508998, 12.194542944193568),
    "chuck": (0.022095646764295027, 0.030587178638642104, 8.88106496773468),
}


@pytest.mark.parametrize("case", list(BEFORE))
def test_existing_designs_keep_their_numbers(case):
    if case == "box_wing":
        design = load_design(ROOT / "docs" / "design-v2" / "design.yaml")
    elif case == "foam_plate":
        design = load_design(ROOT / "examples" / "foam_plate_v2.yaml")
    elif case == "chuck":
        design = load_design(ROOT / "examples" / "chuck_glider_v2.yaml")
    else:
        design = design_from_yaml(starter_for(2, {"starter_balsa": None, "starter_foamboard": "foamboard",
                                                  "starter_printed": "printed_pla"}[case]))
    val = validate_design(design)
    assert val.valid, val.errors
    mass, stress, distance = BEFORE[case]
    assert val.mass_kg == pytest.approx(mass, rel=1e-9)
    result = simulate_flight(design, get_wind_profile("calm"), validation=val,
                             aero_model=AeroModel.from_design(design, val))
    assert result.peak_stress_ratio == pytest.approx(stress, rel=1e-9)
    assert result.x_land_m == pytest.approx(distance, rel=1e-9)


# --- Section geometry ----------------------------------------------------------------------------

def ellipse(a=0.5, b=0.06, n=401):
    beta = np.linspace(0, np.pi, n)
    x = 2 * a * 0.5 * (1 - np.cos(beta))
    y = b * np.sqrt(np.maximum(0.0, 1 - ((x - a) / a) ** 2))
    return AirfoilGeometrySummary(True, [], x, y, -y, 0.0, 2 * b)


def test_an_ellipse_outline_gives_the_closed_form_section_properties():
    a, b = 0.5, 0.06
    geometry = section_geometry(ellipse(a, b))
    p = geometry.props
    assert p.area == pytest.approx(np.pi * a * b, rel=1e-4)
    assert p.i_flap == pytest.approx(np.pi * a * b**3 / 4, rel=2e-4)
    assert p.i_chord == pytest.approx(np.pi * a**3 * b / 4, rel=2e-4)
    assert p.centroid_x == pytest.approx(a, rel=1e-9) and p.centroid_y == pytest.approx(0, abs=1e-12)
    assert p.max_thickness == pytest.approx(2 * b, rel=1e-6)
    h = ((a - b) / (a + b)) ** 2
    ramanujan = np.pi * (a + b) * (1 + 3 * h / (10 + np.sqrt(4 - 3 * h)))
    whole = geometry.ahead(1.0)
    assert whole.arc == pytest.approx(ramanujan, rel=1e-3)
    assert whole.arc_upper == pytest.approx(whole.arc_lower)
    assert whole.area == pytest.approx(p.area)


def test_the_outline_ahead_of_a_chord_fraction_matches_the_ellipse():
    a, b, x_f = 0.5, 0.06, 0.4
    part = section_geometry(ellipse(a, b, n=1601)).ahead(x_f)
    # Area of the ellipse from the nose to x_f, closed by the vertical chord there.
    u = (x_f - a) / a
    area = 2 * a * b * (0.5 * (u * np.sqrt(1 - u**2) + np.arcsin(u)) + np.pi / 4)
    assert part.area == pytest.approx(area, rel=1e-4)
    assert part.thickness == pytest.approx(2 * b * np.sqrt(1 - u**2), rel=1e-6)
    assert part.max_thickness == pytest.approx(part.thickness, rel=1e-9)  # still growing at 0.4 of the chord
    assert part.y1 == pytest.approx(0, abs=1e-12)  # symmetric about the chord line
    assert part.x1 > 0 and part.x2 > part.x1**2 / part.arc  # the second moment is positive about the mean
    assert section_geometry(ellipse(a, b, n=1601)).ahead(x_f) is part  # cached


def test_section_properties_scale_with_chord_and_the_geometry_is_cached():
    summary = naca()
    geometry = section_geometry(summary)
    assert section_geometry(naca()) is geometry
    p, big = geometry.props, geometry.props.scaled(0.2)
    assert (big.area, big.i_flap, big.i_chord, big.centroid_x, big.max_thickness) == pytest.approx(
        (p.area * 0.04, p.i_flap * 0.2**4, p.i_chord * 0.2**4, p.centroid_x * 0.2, p.max_thickness * 0.2))
    part, bigger = geometry.ahead(0.3), geometry.ahead(0.3).scaled(0.2)
    assert (bigger.arc, bigger.area, bigger.y2, bigger.x2, bigger.y1, bigger.x1) == pytest.approx(
        (part.arc * 0.2, part.area * 0.04, part.y2 * 0.008, part.x2 * 0.008, part.y1 * 0.04, part.x1 * 0.04))
    # Mean of two stations averages every field.
    assert SectionProps.mean([p, p.scaled(2)]).area == pytest.approx(2.5 * p.area)
    assert PartGeometry.mean([part, part.scaled(2)]).arc == pytest.approx(1.5 * part.arc)


def test_a_cambered_section_has_its_centroid_above_the_chord_line():
    p = section_geometry(naca("2412")).props
    assert p.centroid_y > 0 and 0.38 < p.centroid_x < 0.46
    assert section_geometry(naca("0012")).props.centroid_y == pytest.approx(0, abs=1e-9)


# --- Foam core ------------------------------------------------------------------------------------

def foam_data(path=False):
    data = yaml.safe_load(FOAM_CORE.read_text())
    if path:  # make the wing spar-less
        del data["members"]["wing_rod"], data["stock"]["rod"]
        wing = data["surfaces"]["main_wing"]
        del wing["spar"]
        wing["path"] = ["wing_left", "center", "wing_right"]
    return data


def wing_structure(data):
    return data["surfaces"]["main_wing"]["structure"]


def segment_geometry(i):
    """Chords and span length of wing segment i of the example (tip 0.11, root 0.14, 2 mm dihedral height)."""
    chords = (0.11, 0.14) if i == 0 else (0.14, 0.11)
    return chords, float(np.hypot(0.3, 0.025))


def foam_mass_terms(i, t_sheet=0.0, grade="balsa"):
    chords, span = segment_geometry(i)
    geometry = section_geometry(naca())
    solid = np.mean([geometry.props.scaled(c).area for c in chords])
    arc = np.mean([geometry.ahead(1.0).scaled(c).arc for c in chords])
    return (mat.stock_material("xps").density_kg_m3 * solid * span,
            mat.stock_material(grade).density_kg_m3 * t_sheet * arc * span)


def test_foam_core_mass_is_the_core_area_the_sheeting_arc_and_the_covering():
    data = foam_data(path=True)
    structure = wing_structure(data)
    structure.pop("covering")
    design, bare = build(data)
    assert bare.valid, bare.errors
    for i in (0, 1):
        core, _ = foam_mass_terms(i)
        assert component_mass(bare, f"segment:main_wing:{i}") == pytest.approx(core, rel=1e-9)
    planform = {i: bare.structural_model.surface_sides["main_wing", str(i)].planform_area_m2 for i in (0, 1)}

    structure["covering"] = "packing_tape"
    _, taped = build(data)
    structure["covering"] = "packing_tape"
    structure.update(core_sheeting_thickness_m=0.001, balsa_grade="balsa_hard")
    _, sheeted = build(data)
    for i in (0, 1):
        name = f"segment:main_wing:{i}"
        tape = 2 * mat.COVERINGS["packing_tape"].areal_density_kg_m2 * planform[i]
        _, sheet = foam_mass_terms(i, 0.001, "balsa_hard")
        # The covering is summed over four sub-quads of a slightly non-planar planform, hence 1e-4.
        assert component_mass(taped, name) - component_mass(bare, name) == pytest.approx(tape, rel=1e-4)
        assert component_mass(sheeted, name) - component_mass(taped, name) == pytest.approx(sheet, rel=1e-9)


def test_a_foam_core_with_no_covering_has_no_covering_mass_unlike_balsa_rib():
    data = foam_data()
    wing_structure(data).pop("covering")
    _, bare = build(data)
    _, taped = build(foam_data())
    assert component_mass(taped, "segment:wing_rod:") > component_mass(bare, "segment:wing_rod:")
    # The same default on a balsa_rib surface is film.
    ribs = yaml.safe_load(starter_for(2))
    assert "covering" not in ribs["surfaces"]["main_wing"]["structure"]


def test_foam_core_layers_take_their_stiffness_from_the_outline():
    data = foam_data(path=True)
    wing_structure(data).update(core_sheeting_thickness_m=0.0012)
    _, val = build(data)
    assert val.valid, val.errors
    b = beam(val, "main_wing")
    assert [l.name for l in b.layers] == ["core", "sheeting"]
    geometry = section_geometry(naca())
    chord = 0.125  # mean chord of a segment
    e_core, e_balsa = (mat.stock_material(m).elastic_modulus_pa for m in ("xps", "balsa"))
    solid = geometry.props.scaled(chord)
    core = layer(b, "core")
    assert core.material.name == "xps"
    assert e_core * core.i_flap == pytest.approx(e_core * solid.i_flap, rel=1e-9)
    assert e_core * core.i_chord == pytest.approx(e_core * solid.i_chord, rel=1e-9)
    assert core.area == pytest.approx(solid.area, rel=1e-9)
    assert core.c_flap == pytest.approx(solid.max_thickness / 2) and core.c_chord == pytest.approx(chord / 2)
    assert core.j == pytest.approx(4 * solid.i_flap * solid.i_chord / (solid.i_flap + solid.i_chord))
    assert core.tor == pytest.approx(2 / (solid.area * core.c_flap)) and core.shear == 1.5
    assert core.offset == pytest.approx(solid.centroid_x - 0.30 * chord)
    # Sheeting: a thin closed shell of the whole outline.
    t = 0.0012
    whole = geometry.ahead(1.0).scaled(chord)
    sheet = layer(b, "sheeting")
    assert sheet.material.name == "balsa"
    assert sheet.area == pytest.approx(t * whole.arc, rel=1e-9)
    assert sheet.i_flap == pytest.approx(t * whole.y2, rel=1e-9)
    assert sheet.i_chord == pytest.approx(t * (whole.x2 - whole.x1**2 / whole.arc), rel=1e-9)
    assert sheet.j == pytest.approx(4 * whole.area**2 * t / whole.arc, rel=1e-9)
    assert sheet.tor == pytest.approx(1 / (2 * whole.area * t), rel=1e-9) and sheet.shear == 2.0
    assert b.eif == pytest.approx(e_core * solid.i_flap + e_balsa * t * whole.y2, rel=1e-9)
    assert b.ea == pytest.approx(e_core * solid.area + e_balsa * t * whole.arc, rel=1e-9)


def test_a_sheeted_core_is_stiffer_in_torsion_by_the_bredt_term():
    data = foam_data(path=True)
    _, bare = build(data)
    wing_structure(data).update(core_sheeting_thickness_m=0.001)
    _, sheeted = build(data)
    t, chord = 0.001, 0.125
    whole = section_geometry(naca()).ahead(1.0).scaled(chord)
    bredt = G("balsa") * 4 * whole.area**2 * t / whole.arc
    assert beam(sheeted, "main_wing").gj - beam(bare, "main_wing").gj == pytest.approx(bredt, rel=1e-9)
    assert beam(sheeted, "main_wing").gj > 5 * beam(bare, "main_wing").gj


def test_a_covering_adds_mass_and_no_layer_on_any_method():
    taped = foam_data(path=True)
    _, with_tape = build(taped)
    wing_structure(taped).pop("covering")
    _, bare = build(taped)
    for name in ("eif", "eic", "gj", "ea"):
        assert getattr(beam(with_tape, "main_wing"), name) == getattr(beam(bare, "main_wing"), name)
    ribs = yaml.safe_load(starter_for(2))
    _, film = build(ribs)
    ribs["surfaces"]["main_wing"]["structure"]["covering"] = "paper"
    _, paper = build(ribs)
    assert beam(film, "wing").gj == beam(paper, "wing").gj and beam(film, "wing").eif == beam(paper, "wing").eif


def test_a_foam_core_may_carry_a_spar_or_be_spar_less():
    _, with_rod = build(foam_data())
    assert [l.name for l in beam(with_rod, "wing_rod").layers] == ["spar", "core"]
    _, without = build(foam_data(path=True))
    assert [l.name for l in beam(without, "main_wing").layers] == ["core"]
    assert with_rod.valid and without.valid


def test_a_foam_core_spar_must_fit_inside_the_section():
    data = foam_data()
    data["stock"]["rod"]["width_m"] = 0.02
    _, val = build(data)
    assert not val.valid and any("spar_height_m" in e or "exceeds" in e for e in val.errors)


def test_a_foam_core_station_thinner_than_4_mm_is_refused():
    data = foam_data(path=True)
    data["sections"]["wing_tip"]["chord_m"] = 0.032  # 12 % of 32 mm is 3.8 mm
    _, val = build(data)
    assert not val.valid
    assert any("thinner than the 4.0 mm minimum a hot wire can cut" in e for e in val.errors), val.errors
    data["sections"]["wing_tip"]["chord_m"] = 0.040  # 4.8 mm
    data["points_m"]["wing_left"][2] = 0.0
    _, val = build(data)
    assert not any("hot wire" in e for e in val.errors)


def edit_core(**fields):
    data = foam_data()
    structure = wing_structure(data)
    for key, value in fields.items():
        if value is None:
            structure.pop(key, None)
        else:
            structure[key] = value
    return data


@pytest.mark.parametrize("data, message", [
    (edit_core(core_material=None), "needs `core_material`"),
    (edit_core(core_material="eps"), "'eps' is not accepted.*other foams.*no sourced"),
    (edit_core(core_material="depron"), "other foams"),
    (edit_core(core_sheeting_thickness_m=0.0003), "core_sheeting_thickness_m"),
    (edit_core(core_sheeting_thickness_m=0.0025), "core_sheeting_thickness_m"),
    (edit_core(balsa_grade="balsa_hard"), "`balsa_grade` on a `foam_core` surface needs `core_sheeting_thickness_m`"),
    (edit_core(covering="nylon"), "covering"),
])
def test_foam_core_schema_errors(data, message):
    with pytest.raises(ValidationError, match=message):
        design_from_yaml(yaml.safe_dump(data))


def test_a_grade_is_allowed_with_sheeting():
    design = design_from_yaml(yaml.safe_dump(edit_core(core_sheeting_thickness_m=0.0008, balsa_grade="balsa_light")))
    assert design.surfaces["main_wing"].structure.balsa_grade == "balsa_light"


@pytest.mark.parametrize("method", ["balsa_rib", "foamboard", "printed_pla"])
def test_core_fields_are_rejected_on_another_method(method):
    data = yaml.safe_load(starter_for(2))
    structure = data["surfaces"]["main_wing"]["structure"]
    structure["method"] = method
    structure["core_material"] = "xps"
    with pytest.raises(ValidationError, match="`core_material` apply only to a surface whose method is `foam_core`"):
        design_from_yaml(yaml.safe_dump(data))
    del structure["core_material"]
    structure["core_sheeting_thickness_m"] = 0.001
    with pytest.raises(ValidationError, match="`core_sheeting_thickness_m` apply only to a surface whose method"):
        design_from_yaml(yaml.safe_dump(data))


def test_foam_core_has_the_foamboard_roughness_factor_and_covering_names_still_apply():
    design, val = build(foam_data())
    assert val.structural_model.surface_sides["main_wing", "0"].build_method == "foam_core"
    assert mat.get_construction_profile("foam_core").roughness_cd_factor == mat.get_construction_profile("foamboard").roughness_cd_factor == 1.12
    aero = AeroModel.from_design(design, val)
    assert aero is not None


# --- Sheeted D-box -------------------------------------------------------------------------------

def dbox_data(thickness=0.001):
    data = yaml.safe_load(DBOX.read_text())
    data["surfaces"]["main_wing"]["structure"]["dbox_sheet_thickness_m"] = thickness
    return data


def plain_data():
    data = dbox_data()
    del data["surfaces"]["main_wing"]["structure"]["dbox_sheet_thickness_m"]
    return data


def dbox_geometry(i, grade="balsa"):
    """The mean chord and part geometry of wing segment i of the example, tip 0.11 and root 0.14."""
    chords = (0.11, 0.14) if i == 0 else (0.14, 0.11)
    geometry = section_geometry(naca("2410"))
    return chords, geometry


def test_dbox_mass_is_sheeting_plus_web():
    _, with_box = build(dbox_data(0.0012))
    _, without = build(plain_data())
    assert with_box.valid, with_box.errors
    rho = mat.stock_material("balsa").density_kg_m3
    for i in (0, 1):
        chords, geometry = dbox_geometry(i)
        span = float(np.linalg.norm([0.007, 0.449, 0.031]))  # the spar from main_left to center
        lengths = [geometry.ahead(0.30).scaled(c).arc + geometry.ahead(0.30).scaled(c).thickness for c in chords]
        expected = rho * 0.0012 * np.mean(lengths) * span
        got = component_mass(with_box, f"segment:wing:{i}") - component_mass(without, f"segment:wing:{i}")
        assert got == pytest.approx(expected, rel=1e-9)


def test_dbox_stiffness_adds_the_sheeting_and_bredt_terms():
    _, with_box = build(dbox_data(0.0012))
    _, without = build(plain_data())
    t, chord = 0.0012, 0.125
    geometry = section_geometry(naca("2410"))
    part = PartGeometry.mean([geometry.ahead(0.30)] * 2).scaled(chord)
    web = part.thickness
    perimeter = part.arc + web
    b, b0 = beam(with_box, "wing"), beam(without, "wing")
    assert [l.name for l in b.layers] == ["spar", "le_strip", "te_strip", "dbox"]
    box = layer(b, "dbox")
    assert b.gj - b0.gj == pytest.approx(G("balsa") * 4 * part.area**2 * t / perimeter, rel=1e-9)
    assert b.eif - b0.eif == pytest.approx(E_BALSA * t * (part.y2 + web**3 / 12), rel=1e-9)
    assert b.ea - b0.ea == pytest.approx(E_BALSA * t * perimeter, rel=1e-9)
    assert box.tor == pytest.approx(1 / (2 * part.area * t), rel=1e-9) and box.shear == 2.0
    assert box.c_flap == pytest.approx(part.max_thickness / 2) and box.c_chord == pytest.approx(0.30 * chord / 2)
    x1 = part.x1 + web * 0.30 * chord
    assert box.offset == pytest.approx(x1 / perimeter - 0.30 * chord, rel=1e-9)
    assert b.mass_per_length - b0.mass_per_length == pytest.approx(
        mat.stock_material("balsa").density_kg_m3 * t * perimeter, rel=1e-9)
    assert b.eic > b0.eic


def test_a_dbox_wing_twists_less_than_the_same_wing_without_it():
    _, with_box = build(dbox_data())
    _, without = build(plain_data())
    ratio = beam(with_box, "wing").gj / beam(without, "wing").gj
    assert ratio > 1.5, ratio
    # The same torque produces proportionally less twist, and the box carries most of the shear.
    box = layer(beam(with_box, "wing"), "dbox")
    assert G("balsa") * box.j > 0.4 * beam(with_box, "wing").gj


@pytest.mark.parametrize("edit, message", [
    (lambda d: d["surfaces"]["main_wing"]["structure"].update(dbox_sheet_thickness_m=0.0005), "dbox_sheet_thickness_m"),
    (lambda d: d["surfaces"]["main_wing"]["structure"].update(dbox_sheet_thickness_m=0.0035), "dbox_sheet_thickness_m"),
    (lambda d: d["surfaces"]["main_wing"]["structure"].update(method="foamboard"),
     "`dbox_sheet_thickness_m` applies only to a surface whose method is `balsa_rib`, not foamboard"),
    (lambda d: d["surfaces"]["main_wing"]["structure"].update(method="printed_pla"), "not printed_pla"),
])
def test_dbox_schema_errors(edit, message):
    data = dbox_data()
    edit(data)
    with pytest.raises(ValidationError, match=message):
        design_from_yaml(yaml.safe_dump(data))


def test_a_dbox_needs_a_spar():
    data = dbox_data()
    wing = data["surfaces"]["main_wing"]
    del data["members"]["wing"], wing["spar"]
    wing["path"] = ["main_left", "center", "main_right"]
    with pytest.raises(ValidationError, match="needs a `spar` member"):
        design_from_yaml(yaml.safe_dump(data))


def test_a_dbox_on_a_foam_core_is_refused():
    data = foam_data()
    wing_structure(data)["dbox_sheet_thickness_m"] = 0.001
    with pytest.raises(ValidationError, match="applies only to a surface whose method is `balsa_rib`, not foam_core"):
        design_from_yaml(yaml.safe_dump(data))


def test_dbox_grade_changes_the_sheeting_wood():
    data = dbox_data()
    data["surfaces"]["main_wing"]["structure"]["balsa_grade"] = "balsa_hard"
    _, hard = build(data)
    _, normal = build(dbox_data())
    assert layer(beam(hard, "wing"), "dbox").material.name == "balsa_hard"
    assert component_mass(hard, "segment:wing:") > component_mass(normal, "segment:wing:")


# --- The two examples ----------------------------------------------------------------------------

@pytest.mark.parametrize("path, method", [(FOAM_CORE, "foam_core"), (DBOX, "balsa_rib")], ids=lambda p: getattr(p, "stem", p))
def test_new_examples_validate_are_stable_and_fly_without_breaking(path, method):
    design = load_design(path)
    val = validate_design(design)
    assert val.valid, val.errors
    assert design.surface_method("main_wing") == method
    stab = stability_report(design, val)
    assert stab.static_margin_frac_mac > 0 and stab.pitch_stable and stab.yaw_stable
    aero = AeroModel.from_design(design, val)
    for wind in ("calm", "light_breeze"):
        result = simulate_flight(design, get_wind_profile(wind), validation=val, aero_model=aero)
        assert not result.structural_failure and result.termination == "ground_contact", (wind, result.events)
        assert result.x_land_m > 0


def test_the_dbox_example_uses_a_dbox_and_the_foam_example_a_core():
    assert design_from_yaml(DBOX.read_text()).surfaces["main_wing"].structure.dbox_sheet_thickness_m == 0.001
    assert design_from_yaml(FOAM_CORE.read_text()).surfaces["main_wing"].structure.core_material == "xps"
