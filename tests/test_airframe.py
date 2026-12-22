"""The airframe as parts, for Mission Control's 3D view (`mission_control/airframe.py`)."""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import pytest
import yaml

from gliderbench.mission_control.airframe import KINDS, MAX_MITRE, describe_airframe
from soarsim.materials import BALLAST_DENSITY_KG_M3, COVERINGS, STOCK_MATERIALS
from soarsim.schema import load_design
from soarsim.structure import validate_design

ROOT = Path(__file__).resolve().parents[1]
DESIGNS = sorted(p for p in (ROOT / "examples").glob("*.yaml") if p.name != "sweep_roster.yaml")
DESIGNS.append(ROOT / "docs/design-v2/design.yaml")


def _describe(path: Path):
    design = load_design(path)
    validation = validate_design(design)
    assert validation.structural_model is not None, validation.errors
    return design, validation, describe_airframe(design, validation)


def _edited(tmp_path: Path, name: str, edit):
    raw = yaml.safe_load((ROOT / "examples" / name).read_text(encoding="utf-8"))
    edit(raw)
    path = tmp_path / "design.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return _describe(path)


def _lofts(airframe, role=None):
    return [p for p in airframe["parts"] if p["geometry"]["shape"] == "loft" and role in (None, p["role"])]


def _stations(part):
    return part["geometry"]["a"], part["geometry"]["b"]


def _thickness(outline):
    return max(u - lo for u, lo in zip(outline["upper"], outline["lower"]))


def _camber(outline):
    return max((u + lo) / 2 for u, lo in zip(outline["upper"], outline["lower"]))


@pytest.mark.parametrize("path", DESIGNS, ids=lambda p: p.stem if p.parent.name == "examples" else "box_wing")
def test_every_outside_component_has_a_part(path):
    _, validation, airframe = _describe(path)
    drawn = {p["component"] for p in airframe["parts"] if p["layer"] == "outside"}
    outside = {c for c in validation.component_masses if c.split(":")[0] in ("segment", "surface", "boom", "body", "pod")}
    assert drawn == outside
    assert len({p["id"] for p in airframe["parts"]}) == len(airframe["parts"])

    model = validation.structural_model
    edges = np.vstack([np.vstack([s.station_le_m, s.station_te_m]) for s in model.surface_sides.values()])
    for part in _lofts(airframe):
        for station in _stations(part):
            outline = airframe["outlines"][station["outline"]]
            assert len(outline["x"]) == len(outline["upper"]) == len(outline["lower"]) <= 41
            for end in ("le", "te"):
                assert np.min(np.linalg.norm(edges - station[end], axis=1)) < 2e-5
            up, chord = np.array(station["up"]), np.subtract(station["te"], station["le"])
            assert 1 - 1e-4 <= np.linalg.norm(up) <= MAX_MITRE + 1e-4
            assert abs(up @ chord) / np.linalg.norm(chord) < 1e-3


@pytest.mark.parametrize("path", DESIGNS, ids=lambda p: p.stem if p.parent.name == "examples" else "box_wing")
def test_ballast_joints_ribs_and_spars_follow_the_simulator(path):
    design, validation, airframe = _describe(path)
    model, parts = validation.structural_model, airframe["parts"]

    points = {b.component_id: b.position_m for b in model.ballasts}
    balls = [p["geometry"] for p in parts if p["role"] == "ballast"]
    for position in points.values():
        assert min(math.dist(b["center"], position) for b in balls) < 2e-5
    volume = sum(4 / 3 * math.pi * b["radius_m"] ** 3 for b in balls)
    assert volume * BALLAST_DENSITY_KG_M3 == pytest.approx(sum(b.mass_kg for b in model.ballasts), rel=0.01)
    joints = {p["component"] for p in parts if p["role"] == "joint"}
    assert joints == {c for c in validation.component_masses if c.startswith("joint:")}

    v2 = model.frame is not None
    for side in model.surface_sides.values():
        method = side.build_method or model.construction
        spec = design.surfaces[side.surface_name] if v2 else next(s for s in design.surfaces if s.name == side.surface_name)
        mine = [p for p in parts if p["component"] == side.component_id]
        drawn = sum(len(p["geometry"]["at"]) for p in mine if p["role"] == "rib")
        if method in ("balsa_rib", "printed_pla"):
            panels = len(side.station_le_m) - 1
            # Per panel the simulator also makes 4 spar pieces, 4 skin pieces, 2 edge strips and a D-box.
            others = 4 + (4 if not v2 or spec.spar else 0)
            if method == "balsa_rib":
                others += 2 + (1 if getattr(spec.structure, "dbox_sheet_thickness_m", None) is not None else 0)
            assert drawn == len(side.elements) - others * panels
        else:
            assert drawn == 0
        spars = [p for p in mine if p["role"] == "spar"]
        assert len(spars) == (len(side.station_le_m) - 1 if not v2 or spec.spar else 0)


@pytest.mark.parametrize("name", ["reference_printed_v2.yaml", "classic_balsa.yaml"])
def test_neighbouring_panels_share_a_mitred_station(name):
    _, _, airframe = _describe(ROOT / "examples" / name)
    stations = [s for p in _lofts(airframe, "covering") + _lofts(airframe, "shell") if "wing" in p["id"] for s in _stations(p)]
    roots = [s for s in stations if abs(s["le"][1]) < 1e-6]
    assert len(roots) == 2 and all(s["joined"] for s in roots)
    assert roots[0]["up"] == pytest.approx(roots[1]["up"], abs=3e-3)
    assert roots[0]["up"][2] < -0.99  # the body frame's z points down
    assert np.linalg.norm(roots[0]["up"]) > 1.0  # dihedral stretches the mitre a little
    tip = max(abs(s["le"][1]) for s in stations)
    assert not any("joined" in s for s in stations if abs(s["le"][1]) == tip)


def test_vertical_panel_has_a_sideways_section():
    _, _, airframe = _describe(ROOT / "examples/reference_printed_v2.yaml")
    fin = next(p for p in _lofts(airframe) if p["component"] == "segment:fin:0")
    assert abs(fin["geometry"]["a"]["up"][1]) > 0.99


def test_printed_wing_is_its_airfoil_in_its_plastic():
    _, _, airframe = _describe(ROOT / "examples/reference_printed_v2.yaml")
    wing = next(p for p in _lofts(airframe) if p["component"] == "segment:wing:0")
    outline = airframe["outlines"][wing["geometry"]["a"]["outline"]]
    assert (wing["role"], wing["material"]) == ("shell", "lw_pla")
    assert _thickness(outline) == pytest.approx(0.10, abs=0.002)  # NACA 2410
    assert _camber(outline) == pytest.approx(0.02, abs=0.001)


@pytest.mark.parametrize("fields,expected", [
    ({}, ("core", "xps")),
    ({"core_sheeting_thickness_m": 0.0008, "balsa_grade": "balsa_light"}, ("sheeting", "balsa_light")),
    ({"covering": "packing_tape"}, ("covering", "packing_tape")),
])
def test_foam_core_shows_its_outermost_layer(tmp_path, fields, expected):
    def edit(raw):
        for surface in raw["surfaces"].values():
            structure = surface["structure"]
            if structure.get("method") == "foam_core":
                for key in ("covering", "core_sheeting_thickness_m", "balsa_grade"):
                    structure.pop(key, None)
                structure.update(fields)

    design, _, airframe = _edited(tmp_path, "foam_core_v2.yaml", edit)
    cores = [n for n in design.surfaces if design.surface_method(n) == "foam_core"]
    assert cores
    looks = {(p["role"], p["material"]) for p in _lofts(airframe) for n in cores
             if f"/{n}:" in p["id"] and p["layer"] == "outside"}
    assert looks == {expected}


@pytest.mark.parametrize("path", DESIGNS, ids=lambda p: p.stem if p.parent.name == "examples" else "box_wing")
def test_rows_add_up_to_the_design(path):
    _, validation, airframe = _describe(path)
    rows = airframe["rows"]
    assert sum(r["mass_kg"] for r in rows) == pytest.approx(validation.mass_kg, abs=1e-6)
    components = [c for r in rows for c in r["components"]]
    assert sorted(components) == sorted(validation.component_masses)
    order = [(KINDS.index(r["kind"]), -r["mass_kg"]) for r in rows]
    assert order == sorted(order)
    assert len({r["id"] for r in rows}) == len(rows)
    drawn = {p["component"] for p in airframe["parts"]}
    for row in rows:
        assert row["materials"] and drawn & set(row["components"])
        assert row["label"][0].isupper() and "_" not in row["label"] + row["detail"]


def _rows(airframe):
    return {r["label"]: r for r in airframe["rows"]}


@pytest.mark.parametrize("name, label, detail", [
    ("reference_printed_v2.yaml", "Main wing", "LW-PLA shell 0.4 mm, 9 ribs, LW-PLA tube spar 8 mm, 0.8 mm wall"),
    ("reference_built_up_v2.yaml", "Main wing", "12 µm Mylar over medium balsa, 17 ribs, 1 mm D-box, spruce spar 4 × 6 mm"),
    ("reference_chuck_v2.yaml", "Main wing", "Light balsa sheet 2.5 mm, 3% camber"),
    ("reference_foamie_v2.yaml", "Main wing", "XPS foam sheet 3 mm, 2% camber, carbon tube spar 3 mm, 0.4 mm wall"),
    ("foam_core_v2.yaml", "Main wing", "XPS foam core, packing tape, carbon rod spar 3 mm"),
    ("foamboard_glider.yaml", "Main wing", "Foamboard sheet 5 mm, carbon spar 3 × 4 mm"),
    ("classic_balsa.yaml", "Fuselage", "Carbon tube 10 mm, 1 mm wall"),
    ("classic_balsa.yaml", "Nose trim", "Lead, 17.2 mm across"),
    ("printed_lwpla_glider.yaml", "Nose pod", "LW-PLA shell 1 mm, 280 × 38 mm"),
    ("reference_built_up_v2.yaml", "Glue joints", "2 glued points"),
])
def test_row_details(name, label, detail):
    assert _rows(_describe(ROOT / "examples" / name)[2])[label]["detail"] == detail


def test_a_wing_row_covers_every_segment_and_its_spar():
    row = _rows(_describe(ROOT / "examples/reference_built_up_v2.yaml")[2])["Main wing"]
    assert row["components"] == ["segment:wing:0", "segment:wing:1"]
    assert row["materials"][0] == "mylar_12" and "spruce" in row["materials"]


def _foam_core(tmp_path, **fields):
    def edit(raw):
        structure = raw["surfaces"]["main_wing"]["structure"]
        for key in ("covering", "core_sheeting_thickness_m", "balsa_grade"):
            structure.pop(key, None)
        structure.update(fields)

    _, _, airframe = _edited(tmp_path, "foam_core_v2.yaml", edit)
    first = [p for p in _lofts(airframe) if "/main_wing:0" in p["id"]]
    return [(p["role"], p["layer"], p["geometry"].get("inset_m", 0)) for p in first]


def test_foam_core_layers_lie_inside_each_other(tmp_path):
    assert _foam_core(tmp_path) == [("core", "outside", 0)]
    assert _foam_core(tmp_path, covering="packing_tape") == [("covering", "outside", 0), ("core", "inside", 0.0003)]
    assert _foam_core(tmp_path, covering="packing_tape", core_sheeting_thickness_m=0.0008) == [
        ("covering", "outside", 0), ("sheeting", "inside", 0.0003), ("core", "inside", 0.0011)]


def test_dbox_ends_at_the_spar_line(tmp_path):
    # a wing that changes in chord, with its spar further back at the tip
    raw = yaml.safe_load((ROOT / "examples/reference_built_up_v2.yaml").read_text(encoding="utf-8"))
    points = list(raw["surfaces"]["main_wing"]["stations"])

    def edit(raw):
        stations = raw["surfaces"]["main_wing"]["stations"]
        tip = dict(raw["sections"][stations[points[0]]])
        tip.update(chord_m=1.2 * tip["chord_m"], spar_x_frac=0.36)
        raw["sections"]["wide_tip"] = tip
        stations[points[0]] = "wide_tip"

    _, _, airframe = _edited(tmp_path, "reference_built_up_v2.yaml", edit)
    box = next(p for p in _lofts(airframe, "dbox") if p["geometry"]["a"]["x1"] == 0.36 or p["geometry"]["b"]["x1"] == 0.36)
    spar = next(p["geometry"] for p in airframe["parts"] if p["role"] == "spar" and p["component"] == box["component"])
    assert box["geometry"]["a"]["x1"] != box["geometry"]["b"]["x1"]
    for station, on_spar in zip(_stations(box), (spar["start"], spar["end"])):
        rear = np.array(station["le"]) + station["x1"] * np.subtract(station["te"], station["le"])
        assert math.dist(rear, on_spar) < 5e-5


def test_rod_lies_on_the_sheet():
    _, _, airframe = _describe(ROOT / "examples/reference_foamie_v2.yaml")
    rod = next(p for p in airframe["parts"] if p["role"] == "spar" and p["component"] == "segment:wing_rod:0")
    sheet = next(p for p in _lofts(airframe, "sheet") if p["component"] == rod["component"])
    assert rod["layer"] == "outside"
    station, outline = sheet["geometry"]["a"], airframe["outlines"][sheet["geometry"]["a"]["outline"]]
    chord = np.subtract(station["te"], station["le"])
    offset = np.subtract(rod["geometry"]["start"], station["le"])
    x = float(offset @ chord) / float(chord @ chord)
    height = float(offset @ np.array(rod["geometry"]["up"]))
    lower = float(np.interp(x, outline["x"], outline["lower"])) * float(np.linalg.norm(chord))
    assert height + rod["geometry"]["height_m"] / 2 == pytest.approx(lower, abs=2e-4)


def test_two_masses_at_one_point_are_one_sphere(tmp_path):
    def edit(raw):
        raw["masses"]["more"] = {**raw["masses"]["nose_weight"], "mass_kg": 0.004}

    design, _, airframe = _edited(tmp_path, "reference_printed_v2.yaml", edit)
    balls = [p["geometry"]["radius_m"] for p in airframe["parts"] if p["role"] == "ballast"]
    assert len(balls) == 2
    together = design.masses["nose_weight"].mass_kg + 0.004
    row = _rows(airframe)["More + nose weight"]
    assert row["mass_kg"] == pytest.approx(together) and len(row["components"]) == 2
    assert max(balls) == pytest.approx((3 * together / BALLAST_DENSITY_KG_M3 / 4 / math.pi) ** (1 / 3), abs=1e-5)


def test_plate_outline_has_its_thickness_and_camber(tmp_path):
    def edit(raw):
        for surface in raw["surfaces"].values():
            surface["structure"]["plate_camber_frac"] = 0.04

    design, _, airframe = _edited(tmp_path, "reference_chuck_v2.yaml", edit)
    sheets = _lofts(airframe, "sheet")
    assert sheets
    for part in sheets:
        surface = design.surfaces[part["id"].split("/")[1].split(":")[0]]
        for station in _stations(part):
            outline = airframe["outlines"][station["outline"]]
            chord = math.dist(station["le"], station["te"])
            assert _thickness(outline) * chord == pytest.approx(surface.structure.plate_thickness_m, rel=3e-3)
            assert _camber(outline) == pytest.approx(0.04, abs=1e-4)


@pytest.mark.parametrize("deflection", [8.0, -5.0])
def test_tab_covers_the_rest_of_the_chord(tmp_path, deflection):
    def edit(raw):
        raw["surfaces"]["main_wing"]["tabs"] = [
            {"between": ["main_left", "center"], "chord_frac": 0.2, "deflection_deg": deflection}]

    _, _, airframe = _edited(tmp_path, "reference_printed_v2.yaml", edit)
    (tab,) = _lofts(airframe, "tab")
    assert tab["component"] == "segment:wing:0"
    skin = next(p for p in _lofts(airframe, "shell") if p["component"] == tab["component"])
    assert tab["geometry"]["hinge"] == {"x": 0.8, "deflection_deg": deflection}
    for skin_end, tab_end in zip(_stations(skin), _stations(tab)):
        assert skin_end["x1"] == tab_end["x0"] == 0.8
        # The other half of the wing has no tab, so both pieces need their own end face.
        assert "joined" not in skin_end and "joined" not in tab_end


def test_member_keeps_its_cross_section():
    _, _, airframe = _describe(ROOT / "examples/reference_built_up_v2.yaml")
    bar = next(p["geometry"] for p in airframe["parts"] if p["component"] == "segment:fuselage:0")
    assert (bar["section"], bar["width_m"], bar["height_m"], bar["wall_thickness_m"]) == ("rect", 0.012, 0.018, None)
    assert bar["up"] == pytest.approx([0, 0, -1], abs=1e-6)
    _, _, airframe = _describe(ROOT / "examples/reference_printed_v2.yaml")
    tube = next(p["geometry"] for p in airframe["parts"] if p["component"] == "segment:fuselage:0")
    assert (tube["section"], tube["width_m"], tube["wall_thickness_m"]) == ("round", 0.006, 0.0005)


def test_every_material_has_a_look_in_the_viewer():
    source = (ROOT / "frontend/src/plate/materials.ts").read_text(encoding="utf-8")
    table = source[source.index("MATERIAL_LOOKS"):]
    names = set(re.findall(r"^  (\w+): \{", table, flags=re.M))
    assert {*STOCK_MATERIALS, *COVERINGS, "lead", "glue"} <= names
