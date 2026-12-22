"""The airframe as parts, for Mission Control's 3D view (`mission_control/airframe.py`)."""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import pytest
import yaml

from gliderbench.mission_control.airframe import MAX_MITRE, describe_airframe
from soarsim.materials import COVERINGS, STOCK_MATERIALS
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
    drawn = {p["component"] for p in airframe["parts"]}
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


@pytest.mark.parametrize("name", ["reference_printed_v2.yaml", "classic_balsa.yaml"])
def test_neighbouring_panels_share_a_mitred_station(name):
    _, _, airframe = _describe(ROOT / "examples" / name)
    stations = [s for p in _lofts(airframe) if "wing" in p["id"] for s in _stations(p)]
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
    looks = {(p["role"], p["material"]) for p in _lofts(airframe) for n in cores if f"/{n}:" in p["id"]}
    assert looks == {expected}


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
    assert {*STOCK_MATERIALS, *COVERINGS, "lead"} <= names
