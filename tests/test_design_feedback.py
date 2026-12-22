"""What an agent is told about its v2 design: the schema document, the error messages and the warnings."""

from __future__ import annotations

import copy
import re
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from gliderbench.config import resolve_run_config
from gliderbench.workspace import CLASS_STARTERS, STARTER_DESIGN_YAML, _build_readme, generate_task_prompt, provision_workspace
from soarsim.airfoils import validate_airfoil
from soarsim.assembly import design_warnings
from soarsim.cli import app
from soarsim.schema import (
    METHOD_FIELDS, AirfoilSpec, DesignErrors, GliderDesignV2, PanelStructure, design_error_lines, design_from_yaml,
    design_to_yaml,
)
from soarsim.schema_docs import EXAMPLE_V2, schema_markdown
from soarsim.sim import simulate_flight
from soarsim.stability import layout_report, stability_report
from soarsim.structure import validate_design


def raw() -> dict:
    return yaml.safe_load(STARTER_DESIGN_YAML)


def load(data: dict):
    return design_from_yaml(yaml.safe_dump(data, sort_keys=False))


def refused(data: dict) -> list[str]:
    """The lines an agent sees for a file that does not load."""
    with pytest.raises(ValueError) as info:
        load(data)
    return design_error_lines(info.value)


def one(lines: list[str], *parts: str) -> str:
    """The only line that holds every part."""
    found = [line for line in lines if all(part in line for part in parts)]
    assert len(found) == 1, (parts, lines)
    return found[0]


def halves(left: list[str], right: list[str]) -> dict:
    """The starter with its wing drawn as two surfaces along the given paths."""
    data = raw()
    del data["members"]["wing"]
    wing = data["surfaces"].pop("main_wing")
    for name, path in (("left", left), ("right", right)):
        data["members"][f"{name}_spar"] = {"stock": "main", "path": path}
        data["surfaces"][f"{name}_wing"] = {
            "spar": f"{name}_spar", "structure": copy.deepcopy(wing["structure"]),
            "stations": {p: "wing_root" if p == "center" else "wing_tip" for p in path}}
    return data


# --- Reference errors ------------------------------------------------------------------------------------

def test_stations_keyed_by_section_say_so():
    """The mistake that cost one agent all of its 42 simulator calls."""
    data = raw()
    data["surfaces"]["main_wing"]["stations"] = {"wing_root": "wing_root", "wing_tip": "wing_tip"}
    line = one(refused(data), "main_wing", "stations must exactly cover")
    assert "`point ID: section ID`" in line
    assert "Missing: 'main_left', 'center', 'main_right'" in line
    assert "'wing_root' (a section ID)" in line and "'wing_tip' (a section ID)" in line


def test_stations_written_backwards_say_so():
    data = raw()
    data["surfaces"]["v_fin"]["stations"] = {"fin_root": "rear", "fin_tip": "fin_top"}
    assert "wrong way round" in one(refused(data), "v_fin", "stations must exactly cover")


@pytest.mark.parametrize("path,value,parts", [
    ("reference_member", "nose", ("reference_member 'nose' (a point ID)", "'fuselage'")),
    ("members.wing.stock", "spruce", ("Member 'wing'", "unknown stock 'spruce'", "'spine', 'main', 'tail'")),
    ("members.wing.path", ["main_left", "wing_root", "main_right"], ("unknown point 'wing_root' (a section ID)", "'nose'")),
    ("surfaces.main_wing.spar", "main", ("unknown spar member 'main' (a stock ID)", "'tailplane'")),
    ("surfaces.main_wing.spar", "fin", ("member 'fin' is already the spar of surface 'main_wing'",)),
    ("surfaces.v_fin.stations.rear", "rear", ("unknown section 'rear' (a point ID)", "'fin_root'")),
    ("joints.center.seam", ["wing", "h_stab"], ("unknown surface 'wing' (a member ID)", "'main_wing'")),
    ("masses.nose_trim.at", "fuselage", ("Mass 'nose_trim'", "'fuselage' (a member ID)", "'trim'")),
])
def test_a_broken_reference_names_the_value_its_kind_and_the_choices(path, value, parts):
    data = raw()
    *keys, last = path.split(".")
    node = data
    for key in keys:
        node = node[key]
    node[last] = value
    one(refused(data), *parts)


def test_a_joint_that_is_not_keyed_by_a_point():
    data = raw()
    data["joints"]["wing_joint"] = {"kind": "bonded"}
    line = one(refused(data), "Joint 'wing_joint'")
    assert "the ID of the point where the parts meet" in line and "'center'" in line


def test_every_reference_error_is_reported_at_once():
    data = raw()
    data["reference_member"] = "x"
    data["members"]["wing"]["stock"] = "spruce"
    data["joints"]["j1"] = {"kind": "bonded"}
    data["masses"]["nose_trim"]["at"] = "zz"
    data["surfaces"]["h_stab"]["structure"].update(method="foamboard", covering="tissue", core_material="xps")
    lines = refused(data)
    assert len(lines) == 6
    for part in ("reference_member 'x'", "'spruce'", "Joint 'j1'", "'zz'", "`covering`", "`core_material`"):
        one(lines, part)


def test_a_closed_loop_surface_says_how_to_split_it():
    data = raw()
    data["surfaces"]["ring"] = {"path": ["nose", "main_left", "fin_top", "main_right", "nose"], "structure": {},
                                "stations": {p: "tail_tip" for p in ("nose", "main_left", "fin_top", "main_right")}}
    lines = refused(data)
    assert len(lines) == 1  # the stations do cover the path, so only the loop is wrong
    one(lines, "'ring'", "passes 'nose' more than once", "closed loop", "two or more surfaces")


# --- Field errors ----------------------------------------------------------------------------------------

def test_a_bad_airfoil_is_not_checked_against_the_plate_airfoil():
    data = raw()
    data["sections"]["wing_root"]["airfoil"] = {"naca4": "23012"}
    lines = refused(data)
    assert len(lines) == 1 and "4-digit" in lines[0] and lines[0].startswith("sections.wing_root.airfoil.naca4:")
    data["sections"]["wing_root"]["airfoil"] = {"naca4": 2412}
    assert 'naca4: "2412"' in one(refused(data), "quoted")
    data["sections"]["wing_root"]["airfoil"] = {"name": "plate", "thickness": 0.1}
    lines = refused(data)
    assert lines == ["sections.wing_root.airfoil.thickness: unknown field. The fields here are name"]


def test_the_airfoil_choice_keeps_what_was_valid():
    data = raw()
    data["sections"]["wing_root"]["airfoil"] = {"name": "plate", "naca4": "2410"}  # an odd label, but a NACA section
    assert load(data).sections["wing_root"].airfoil.naca4 == "2410"
    design = design_from_yaml(CLASS_STARTERS["chuck"])
    assert design_from_yaml(design_to_yaml(design)) == design


def test_field_errors_are_plain_lines():
    data = raw()
    data["surfaces"]["main_wing"]["mirror"] = True
    data["surfaces"]["v_fin"]["stations"]["rear"] = {"chord_m": 0.1}
    data["stock"]["main"]["shape"] = "hollow_rect"
    del data["sections"]["fin_tip"]["chord_m"]
    lines = refused(data)
    assert "spar, path, stations, structure, tabs" in one(lines, "surfaces.main_wing.mirror", "unknown field")
    one(lines, "surfaces.v_fin.stations.rear", "must be text, not a mapping")
    one(lines, "stock.main", "needs a `wall_thickness_m`")
    one(lines, "sections.fin_tip.chord_m", "required field is missing")
    assert len(lines) == 4
    assert not any("pydantic" in line or "input_value" in line or "validation error" in line for line in lines)


@pytest.mark.parametrize("text,expected,parts", [
    ("schema_version: '2'\n", None, ("text '2'", "without quotes")),
    ("schema_version: 3\n", None, ("Unsupported schema_version 3", "`schema_version: 2`")),
    ("name: x\n", 2, ("requires design v2", "Add `schema_version: 2`")),
    ("schema_version: 1\n", 2, ("requires design v2", "not 1")),
    ("schema_version: 2\n", 1, ("requires design v1", "Remove `schema_version`")),
])
def test_schema_version_errors_speak_for_the_workspace(text, expected, parts):
    with pytest.raises(ValueError) as info:
        design_from_yaml(text, expected_version=expected)
    assert all(part in str(info.value) for part in parts), str(info.value)
    if expected != 1:
        assert "v1" not in str(info.value)


# --- Assembly errors ---------------------------------------------------------------------------------------

def long_fuselage(rear_x: float) -> dict:
    data = raw()
    data["stock"]["spine"] = {"shape": "hollow_circle", "material": "carbon", "width_m": 0.03, "wall_thickness_m": 0.002}
    for point, offset in (("rear", 0), ("tail_left", 0.008), ("tail_right", 0.008), ("fin_top", 0.028)):
        data["points_m"][point][0] = rear_x + offset
    data["launch"]["speed_mps"] = 3
    return data


def test_a_segment_over_3_m_says_which_one_and_what_to_do():
    assert validate_design(load(long_fuselage(3.3))).valid
    data = long_fuselage(3.75)
    errors = validate_design(load(data)).errors
    one(errors, "'fuselage'", "'center' to 'rear'", "3.330 m", "3 m limit", "Add a point")
    data["points_m"]["half"] = [2.0, 0, 0]
    data["members"]["fuselage"]["path"].insert(3, "half")
    assert validate_design(load(data)).valid  # the split needs no joint


def test_a_spar_that_does_not_fit_is_named_as_the_file_names_it():
    data = raw()
    data["stock"]["main"]["height_m"] = data["stock"]["tail"]["height_m"] = 0.02
    errors = validate_design(load(data)).errors
    one(errors, "'main_wing' section 'wing_tip' (at 'main_left', 'main_right')", "stock 'main' height_m=0.0200 m")
    one(errors, "'main_wing' section 'wing_root' (at 'center')")
    # Every surface is reported, each section once, with no v1 field names.
    assert {name for name in ("main_wing", "h_stab", "v_fin") for e in errors if f"'{name}'" in e} == {"main_wing", "h_stab", "v_fin"}
    assert len(errors) == 6
    assert not any(word in e for e in errors for word in ("spar_height_m", "spar_width_m", "Cannot assemble", "section 0"))


def test_surface_joint_mass_and_class_errors_show_together():
    data = raw()
    data["stock"]["main"]["height_m"] = 0.02
    del data["joints"]["center"]
    data["masses"]["nose_trim"]["mass_kg"] = 0.9
    errors = validate_design(load(data), allowed_construction="printed").errors
    one(errors, "'wing_root'", "does not fit")
    assert "`center: {kind: bonded}`" in one(errors, "requires a bonded joint", "'center' (fuselage and wing meet)")
    one(errors, "Ballast at point 'trim'")
    one(errors, "Construction 'balsa_rib' is not allowed in class 'printed'")


def test_a_class_error_does_not_hide_the_numbers():
    result = validate_design(load(raw()), allowed_construction="foamie")
    assert not result.valid and result.structural_model is not None and result.mass_kg > 0.05


# --- Warnings ----------------------------------------------------------------------------------------------

def test_starters_and_the_example_have_no_warnings():
    for text in (STARTER_DESIGN_YAML, *CLASS_STARTERS.values(), EXAMPLE_V2):
        design = design_from_yaml(text)
        assert validate_design(design).warnings == [], design.name
        assert design_warnings(design_from_yaml(design_to_yaml(design))) == []  # a dump states every default


def test_a_wing_drawn_from_right_to_left_is_a_warning_and_not_an_error():
    data = raw()
    data["members"]["wing"]["path"].reverse()
    design = load(data)
    result = validate_design(design)
    assert result.valid
    one(result.warnings, "'main_wing'", "from right to left", "upper face points down", "its spar 'wing'")
    up, down = (simulate_flight(d, validation=validate_design(d)).x_land_m for d in (load(raw()), design))
    assert down < up / 2  # it matters: the camber and the incidence pull it into the ground


def test_only_the_reversed_half_is_named():
    good = halves(["main_left", "center"], ["center", "main_right"])
    assert validate_design(load(good)).warnings == []
    bad = halves(["center", "main_left"], ["center", "main_right"])
    result = validate_design(load(bad))
    assert result.valid and len(result.warnings) == 1
    one(result.warnings, "'left_wing'")


def test_a_surface_that_doubles_back_names_the_reversed_part():
    data = yaml.safe_load(EXAMPLE_V2)
    data["points_m"].update(tip_top=[0.15, 0.15, 0.1], top=[0.15, 0.05, 0.1])
    data["members"]["wing_spar"]["path"] += ["tip_top", "top"]
    data["surfaces"]["wing"]["stations"].update(tip_top="wing_section", top="wing_section")
    one(design_warnings(load(data)), "'wing'", "between 'tip_top' and 'top'")


@pytest.mark.parametrize("method,changes,ignored", [
    ("balsa_rib", {"foam_layers": 2, "shell_material": "pla"}, ("foam_layers", "shell_material")),
    ("foamboard", {"rib_spacing_m": 0.05}, ("rib_spacing_m",)),
    ("printed_pla", {"te_width_m": 0.01, "rib_spacing_m": 0.05}, ("te_width_m",)),
])
def test_fields_the_method_ignores_are_warned_about(method, changes, ignored):
    data = raw()
    data["surfaces"]["main_wing"]["structure"] = {"method": method, **changes}
    line = one(design_warnings(load(data)), "'main_wing'", "no effect")
    assert set(re.findall(r"`(\w+)`", line)) == {*ignored, method}


def test_every_defaulted_construction_field_is_ignored_or_refused_off_its_method():
    fields = {f for f, info in PanelStructure.model_fields.items() if info.default is not None}
    # These two are errors on a method that does not take them.
    assert fields - {"balsa_grade", "plate_camber_frac"} == {f for names in METHOD_FIELDS.values() for f in names}


def test_ignored_airfoil_inputs_are_warned_about():
    data = raw()
    data["sections"]["wing_root"]["airfoil"] = {"naca4": "4012", "te_thickness_frac": 0.01}
    data["sections"]["wing_tip"]["airfoil"] = {"naca4": "0412"}  # no camber asked for, so nothing is lost
    warnings = design_warnings(load(data))
    one(warnings, "'wing_root'", "te_thickness_frac")
    one(warnings, "'wing_root'", "NACA 4012", "4412")
    assert len(warnings) == 2


# --- Stability figures ---------------------------------------------------------------------------------------

def test_a_wing_in_two_halves_reports_what_the_whole_wing_does():
    reports = []
    for data in (raw(), halves(["main_left", "center"], ["center", "main_right"])):
        design = load(data)
        result = validate_design(design)
        layout = layout_report(result)
        reports.append((layout, stability_report(design, result, layout)))
    (whole_layout, whole), (split_layout, split) = reports
    assert whole_layout.main_surfaces == ("main_wing",)
    assert set(split_layout.main_surfaces) == {"left_wing", "right_wing"}
    assert sum(s.is_main for s in split_layout.surfaces) == 2
    assert split_layout.mac_m == pytest.approx(whole_layout.mac_m)
    # Each half brings its own root rib, so the split wing is 0.4 g heavier and its CG 0.2 mm further aft.
    assert split_layout.cg_frac_mac == pytest.approx(whole_layout.cg_frac_mac, abs=0.005)
    for field in ("airspeed_mps", "cl_alpha_per_rad", "cm_alpha_per_rad", "static_margin_frac_mac", "cn_beta_per_rad"):
        assert getattr(split, field) == pytest.approx(getattr(whole, field), rel=0.02), field


def test_a_tail_or_a_folded_back_wing_is_not_part_of_the_main_wing():
    data = yaml.safe_load(EXAMPLE_V2)
    assert layout_report(validate_design(load(data))).main_surfaces == ("wing",)
    # A second surface from the right tip back toward the centre line: joined to the wing, but another wing.
    data["points_m"]["behind"] = [0.35, 0.02, 0.05]
    data["surfaces"]["joined"] = {"path": ["behind", "wing_right"], "structure": {},
                                  "stations": {"behind": "wing_section", "wing_right": "wing_section"}}
    data["joints"]["wing_right"] = {"kind": "bonded"}
    result = validate_design(load(data))
    assert result.valid, result.errors
    assert layout_report(result).main_surfaces == ("wing",)


# --- The schema document -------------------------------------------------------------------------------------

def rows(model: str) -> dict[str, list[str]]:
    section = schema_markdown(2).split(f"## `{model}`", 1)[1].split("\n## ", 1)[0]
    cells = [re.split(r"(?<!\\)\|", line)[1:-1] for line in section.splitlines() if line.startswith("| `")]
    return {row[0].strip(" `"): [cell.strip() for cell in row[1:]] for row in cells}


def test_the_document_example_loads_validates_and_is_a_poor_glider():
    text = schema_markdown(2)
    block = text.split("```yaml\n", 1)[1].split("```", 1)[0]
    assert block == EXAMPLE_V2
    design = design_from_yaml(block, expected_version=2)
    result = validate_design(design, airfoil_validator=validate_airfoil, allowed_construction="open")
    assert result.valid, result.errors
    assert 2.0 < simulate_flight(design, validation=result).x_land_m < 6.0
    assert "lands after about 4 m" in " ".join(text.split())


def test_every_id_field_says_which_kind_of_id_it_takes():
    assert rows("SurfaceSpec")["stations"][0] == "map from point ID to section ID"
    assert rows("SurfaceSpec")["spar"][0] == "member ID"
    assert rows("MemberSpec")["stock"][0] == "stock ID" and rows("MemberSpec")["path"][0] == "list of point IDs"
    assert rows("GliderDesignV2")["joints"][0] == "map from point ID to JointSpec"
    assert rows("JointSpec")["seam"][0] == "[surface ID, surface ID]"
    assert rows("TabSpec")["between"][0] == "[point ID, point ID]"
    assert rows("PointMassSpec")["at"][0] == rows("BodySpec")["center"][0] == "point ID"
    # No ID is left as a plain string: what still says so is a label or a material.
    strings = {(model, field) for model in GliderDesignV2.model_json_schema()["$defs"] for field, row in rows(model).items()
               if "string" in row[0]}
    assert strings == {("GraphAirfoil", "name"), ("GraphAirfoil", "naca4"), ("PanelStructure", "core_material")}


def test_conditional_fields_defaults_and_real_limits_are_in_the_tables():
    assert rows("SurfaceSpec")["spar"][1] == rows("SurfaceSpec")["path"][1] == "`spar` or `path`"
    assert rows("GraphAirfoil")["naca4"][1] == "one source"
    assert rows("StockSpec")["wall_thickness_m"][1] == "for hollow shapes"
    assert rows("PanelStructure")["plate_thickness_m"][1] == "for `plate`"
    assert rows("PanelStructure")["core_material"][1] == "for `foam_core`"
    assert rows("GliderDesignV2")["frame"][2] == "`station`" and rows("SurfaceSpec")["tabs"][2] == "`[]`"
    limits = {field: row[3] for field, row in rows("PanelStructure").items()}
    assert "0.01 to 0.12" in limits["rib_spacing_m"] and "0.001" in limits["rib_thickness_m"]
    assert "0.0015" in limits["le_width_m"] and "0.0004 to 0.003" in limits["shell_wall_thickness_m"]
    assert "0.003" in rows("StockSpec")["width_m"][3] and "0.0015" in rows("StockSpec")["width_m"][3]


def test_the_rules_that_used_to_be_missing_are_stated():
    text = " ".join(schema_markdown(2).split())
    assert "Draw every wing and tailplane from left to right" in text
    assert "at most 3 m long" in text
    assert "one surface cannot be a closed loop" in text
    assert "lower weights are **negative**" in text
    assert "a wing drawn as two surfaces counts whole" in text


def test_the_stated_airfoil_limits_are_the_real_ones():
    def passes(**spec):
        return validate_airfoil(AirfoilSpec(**spec)).valid

    text = " ".join(schema_markdown(2).split())
    assert "`0005` to `0025` pass and `0003` and `0004` fail" in text
    assert "4 to 25% at 2% camber, 5 to 25% at 4%, 7 to 25% at 6% and 13 to 24% at 9%" in text
    for camber, low, high in (("00", 5, 25), ("24", 4, 25), ("44", 5, 25), ("64", 7, 25), ("94", 13, 24)):
        assert passes(naca4=f"{camber}{low:02d}") and passes(naca4=f"{camber}{high:02d}"), camber
        assert not passes(naca4=f"{camber}{low - 1:02d}") and not passes(naca4=f"{camber}{high + 1:02d}"), camber
    assert "`cst_upper: [0.156, 0.156]` with `cst_lower: [-0.156, -0.156]`" in text
    symmetric = validate_airfoil(AirfoilSpec(cst_upper=[0.156, 0.156], cst_lower=[-0.156, -0.156]))
    assert symmetric.valid and symmetric.thickness_to_chord == pytest.approx(0.12, abs=0.001)
    assert not passes(cst_upper=[0.156, 0.156], cst_lower=[0.156, 0.156])


# --- Workspace text and the CLI ------------------------------------------------------------------------------

@pytest.mark.parametrize("track,extra", [("standard", None), ("thermal", "thermal"), ("storm", "storm")])
def test_the_readme_and_the_prompt_offer_the_same_wind_profiles(track, extra):
    readme = _build_readme(20, track=track)
    prompt = generate_task_prompt("/w", track=track)
    profiles = "`calm`, `light_breeze`, `crosswind`, `gusty`" + (f", `{extra}`" if extra else "")
    assert f"wind conditions ({profiles}):" in readme and f"(available profiles: {profiles})" in prompt
    for other in {"thermal", "storm"} - {extra}:
        assert f"`{other}`" not in readme


def test_build_methods_are_not_called_classes_in_a_v2_readme():
    readme = _build_readme(20)
    assert "**Build methods (`construction`" in readme and "Construction Classes" not in readme


def test_validate_reports_a_failed_design_without_made_up_numbers(tmp_path: Path):
    data = raw()
    data["stock"]["main"]["height_m"] = 0.02
    path = tmp_path / "design.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    out = CliRunner().invoke(app, ["validate", str(path)]).output
    assert "Validation: FAIL" in out and "does not fit" in out
    assert "mass=" not in out and "v_max" not in out and "not known until the errors below are fixed" in out


def test_cli_lists_load_errors_plainly_and_warns_before_a_flight(tmp_path: Path):
    ws = provision_workspace(tmp_path / "ws", config=resolve_run_config(design_version=2), ledger_dir=tmp_path / "led")
    data = raw()
    data["reference_member"] = "x"
    data["masses"]["nose_trim"]["at"] = "zz"
    runner = CliRunner()

    def run(command, *args):
        ws.design_path.write_text(yaml.safe_dump(data), encoding="utf-8")
        return runner.invoke(app, [command, str(ws.design_path), *args], env=ws.env_vars())

    for command, headline in (("validate", "Validation: FAIL"), ("fly", "Pre-flight check failed"),
                              ("submit", "Submission rejected")):
        result = run(command)
        assert result.exit_code == 1 and headline in result.output
        assert "reference_member 'x'" in result.output and "'zz'" in result.output
        assert "pydantic" not in result.output and "input_value" not in result.output
    data = raw()
    data["members"]["wing"]["path"].reverse()
    result = run("fly", "--out", str(ws.workspace_dir / "runs" / "r1"))
    assert result.exit_code == 0, result.output
    assert "Warning: Surface 'main_wing' is drawn from right to left" in result.output and "Flight complete" in result.output
    del data["schema_version"]
    assert "requires design v2. Add `schema_version: 2`" in run("validate").output


def test_design_errors_carry_the_list_and_read_as_text():
    exc = DesignErrors(["a", "b"])
    assert exc.errors == ["a", "b"] and str(exc) == "a\nb" and design_error_lines(exc) == ["a", "b"]
    assert design_error_lines(ValueError("plain")) == ["plain"]
