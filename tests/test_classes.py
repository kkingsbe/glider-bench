"""Class rules: what each class allows, and where the agent and the operator see them."""
import copy
import math
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from gliderbench.config import CLASSES_BY_VERSION, ConfigError, resolve_run_config
from gliderbench.workspace import CLASS_STARTERS, _build_readme, generate_task_prompt, provision_workspace, starter_for
from soarsim import materials as mat
from soarsim.assembly import body_shell_mass_kg
from soarsim.classes import (
    CLASS_RULES, LEGACY_CLASSES, V2_CLASSES, carbon_stock_mass_kg, class_rules, class_rules_markdown,
    class_table_markdown,
)
from soarsim.cli import app as soarsim_app
from soarsim.schema import design_from_yaml
from soarsim.schema_docs import schema_markdown
from soarsim.stability import layout_report, stability_report
from soarsim.structure import validate_design

ROOT = Path(__file__).resolve().parents[1]
NEW_CLASSES = ("chuck", "built_up", "foamie", "printed")


def build(data, cls=None):
    design = design_from_yaml(yaml.safe_dump(data))
    return design, validate_design(design, allowed_construction=cls)


def starter(cls):
    return yaml.safe_load(starter_for(2, cls))


def errors_of(data, cls):
    return build(data, cls)[1].errors


def mentions(errors, *words):
    """True when one error names every word: the offender, what it uses and the class."""
    return any(all(w in e for w in words) for e in errors)


# --- The table -----------------------------------------------------------------------------------

def test_class_rules_hold_the_agreed_values():
    r = CLASS_RULES
    assert tuple(r) == V2_CLASSES == ("open", "chuck", "built_up", "foamie", "printed")
    assert {n: (c.max_span_m, c.max_height_m, c.max_length_m, c.carbon_limit_g) for n, c in r.items()} == {
        "open": (10.0, 10.0, 10.0, None), "chuck": (0.6, 0.6, 0.6, 0.0), "built_up": (1.5, 1.5, 1.5, 20.0),
        "foamie": (0.8, 0.8, 0.8, 10.0), "printed": (1.0, 1.0, 1.0, 15.0)}
    assert r["chuck"].methods == ("plate",) and r["built_up"].methods == ("balsa_rib",)
    assert r["foamie"].methods == ("foamboard", "plate", "foam_core") and r["printed"].methods == ("printed_pla",)
    woods = ("balsa_light", "balsa", "balsa_hard", "basswood", "spruce")
    assert r["chuck"].member_materials == woods
    assert r["built_up"].member_materials == (*woods, "bamboo", "carbon")
    assert r["foamie"].member_materials == (*woods, "bamboo", "carbon", "xps", "foamboard")
    assert r["printed"].member_materials == ("pla", "lw_pla", "carbon")
    assert r["chuck"].plate_materials == woods[:3] and r["foamie"].plate_materials == ("xps", "foamboard")
    assert r["chuck"].coverings == () and r["printed"].coverings == ()
    assert r["foamie"].coverings == ("packing_tape", "mylar_12", "mylar_23", "film_light", "film_standard",
                                     "paper", "card")
    assert not r["foamie"].core_sheeting and r["built_up"].core_sheeting
    assert set(r["open"].methods) == {"balsa_rib", "foamboard", "printed_pla", "plate", "foam_core"}
    assert set(r["open"].member_materials) == set(mat.STOCK_MATERIALS)


def test_class_rules_lookup():
    assert class_rules(None) is CLASS_RULES["open"] and class_rules("chuck").name == "chuck"
    with pytest.raises(KeyError):
        class_rules("balsa_rib")


def test_design_doc_table_is_generated_from_the_rules():
    text = (ROOT / "docs" / "design-v2" / "README.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert class_table_markdown() in text
    for name in V2_CLASSES:
        assert f"| `{name}` |" in text


# --- Starters --------------------------------------------------------------------------------------

@pytest.mark.parametrize("cls", V2_CLASSES)
def test_each_class_accepts_its_starter(cls):
    design, result = build(starter(cls), cls)
    assert result.valid, result.errors
    stab = stability_report(design, result, layout_report(result))
    assert stab.pitch_stable and stab.yaw_stable
    limit = class_rules(cls).carbon_limit_kg
    assert limit is None or carbon_stock_mass_kg(design) <= limit + 1e-6
    for dim in (result.span_m, result.height_m, result.length_m):
        assert dim <= class_rules(cls).max_span_m + 1e-6


@pytest.mark.parametrize("cls", sorted(CLASS_STARTERS))
def test_starter_file_and_starter_for_agree(cls):
    saved = (ROOT / "examples" / f"starter_{cls}_v2.yaml").read_text(encoding="utf-8")
    packaged = (ROOT / "src" / "gliderbench" / f"starter_{cls}_v2.yaml").read_text(encoding="utf-8")
    assert saved == packaged == starter_for(2, cls)


def test_open_and_built_up_use_the_default_starter_and_legacy_starters_are_unchanged():
    assert starter_for(2, "open") == starter_for(2) == starter_for(2, "built_up") == starter_for(2, "balsa_rib")
    for legacy in ("foamboard", "printed_pla"):
        assert starter_for(2, legacy) == starter_for(2).replace("construction: balsa_rib", f"construction: {legacy}", 1)


@pytest.mark.parametrize("cls", sorted(CLASS_STARTERS))
def test_new_starters_fly_the_standard_track_without_a_break(cls):
    from gliderbench.scoring import evaluate_design

    card = evaluate_design(ROOT / "examples" / f"starter_{cls}_v2.yaml", track="standard", split="val",
                           allowed_construction=cls, require_frame=True)
    assert card.valid and card.n_seeds == 20, card.validation_errors
    assert card.structural_failure_rate == 0


# --- Each rule rejects a minimal violation, and names the offender --------------------------------

def test_wrong_method_and_mixed_surface():
    data = starter("built_up")
    data["surfaces"]["h_stab"]["structure"]["method"] = "printed_pla"
    errors = errors_of(data, "built_up")
    assert mentions(errors, "h_stab", "printed_pla", "built_up")
    assert not mentions(errors, "main_wing")
    # A printed glider that gives one surface another method is a mix.
    data = starter("printed")
    data["surfaces"]["v_fin"]["structure"]["method"] = "balsa_rib"
    assert mentions(errors_of(data, "printed"), "v_fin", "balsa_rib", "printed")
    # A chuck glider is plate surfaces only.
    assert mentions(errors_of(starter("built_up"), "chuck"), "main_wing", "balsa_rib", "chuck")


def test_construction_must_be_in_the_class_methods_except_where_it_cannot_name_one():
    data = starter("built_up")
    data["construction"] = "foamboard"
    assert mentions(errors_of(data, "built_up"), "Construction", "foamboard", "built_up")
    # `construction` cannot name `plate`, so a chuck design keeps the value the schema requires.
    assert starter("chuck")["construction"] == "balsa_rib"
    assert errors_of(starter("chuck"), "chuck") == []


def test_forbidden_member_material():
    for cls, stock, material in (("built_up", "main", "pla"), ("chuck", "stick", "bamboo"), ("foamie", "rod", "pla"),
                                 ("printed", "main", "balsa")):
        data = starter(cls)
        data["stock"][stock]["material"] = material
        assert mentions(errors_of(data, cls), f"{stock!r}", material, cls), (cls, errors_of(data, cls))


def test_allowed_member_materials_are_not_flagged():
    for cls, stock, material in (("built_up", "main", "bamboo"), ("chuck", "stick", "basswood"),
                                 ("foamie", "rod", "xps"), ("printed", "main", "pla")):
        data = starter(cls)
        data["stock"][stock]["material"] = material
        assert not mentions(errors_of(data, cls), "not allowed"), (cls, material)


def test_forbidden_body_material():
    data = starter("built_up")
    data["bodies"] = {"pod": {"shape": "ellipsoid_shell", "member": "fuselage", "center": "center",
                              "length_m": 0.2, "max_diameter_m": 0.05, "wall_thickness_m": 0.001,
                              "material": "lw_pla"}}
    errors = errors_of(data, "built_up")
    assert mentions(errors, "Body", "pod", "lw_pla", "built_up")
    data["bodies"]["pod"]["material"] = "balsa"
    assert not mentions(errors_of(data, "built_up"), "Body")


def test_forbidden_plate_material():
    data = starter("chuck")
    data["surfaces"]["h_stab"]["structure"]["plate_material"] = "basswood"
    assert mentions(errors_of(data, "chuck"), "h_stab", "plate material", "basswood", "chuck")
    data = starter("foamie")
    data["surfaces"]["h_stab"]["structure"]["plate_material"] = "basswood"
    assert mentions(errors_of(data, "foamie"), "h_stab", "plate material", "basswood", "foamie")
    for ok in ("xps", "foamboard"):
        data["surfaces"]["h_stab"]["structure"]["plate_material"] = ok
        data["surfaces"]["h_stab"]["structure"]["plate_thickness_m"] = 0.005
        assert errors_of(data, "foamie") == []


def foam_core_design():
    data = yaml.safe_load((ROOT / "examples" / "foam_core_v2.yaml").read_text(encoding="utf-8"))
    data["stock"]["rod"]["material"] = "spruce"  # 8.29 g of carbon is under the Foamie limit
    return data


def test_forbidden_covering():
    data = foam_core_design()
    assert errors_of(data, "foamie") == []
    data["surfaces"]["main_wing"]["structure"]["covering"] = "tissue"
    assert mentions(errors_of(data, "foamie"), "main_wing", "covering", "tissue", "foamie")
    data["surfaces"]["main_wing"]["structure"]["covering"] = "mylar_12"
    assert errors_of(data, "foamie") == []


def test_core_sheeting_is_an_error_in_foamie_only():
    data = foam_core_design()
    data["surfaces"]["main_wing"]["structure"]["core_sheeting_thickness_m"] = 0.001
    assert mentions(errors_of(data, "foamie"), "main_wing", "core_sheeting_thickness_m", "foamie")
    assert errors_of(data, "open") == [] and errors_of(data, None) == []


def test_chuck_and_printed_take_no_covering_at_all():
    assert class_rules("chuck").coverings == () and class_rules("printed").coverings == ()
    # A surface that names a covering is refused by the schema on a plate or printed surface, and by the
    # class on a balsa_rib one.
    data = starter("printed")
    data["surfaces"]["v_fin"]["structure"] = {"method": "balsa_rib", "covering": "film_light"}
    assert mentions(errors_of(data, "printed"), "v_fin", "covering", "film_light", "printed")


def test_dbox_is_allowed_in_built_up():
    data = starter("built_up")
    data["surfaces"]["main_wing"]["structure"]["dbox_sheet_thickness_m"] = 0.001
    assert errors_of(data, "built_up") == []


# --- Size ------------------------------------------------------------------------------------------

def test_size_errors_name_value_limit_and_class():
    data = starter("chuck")
    data["points_m"]["wing_left"][1] = -0.33
    data["points_m"]["wing_right"][1] = 0.33
    assert mentions(errors_of(data, "chuck"), "span", "0.660 m", "0.6 m", "'chuck'")
    data = starter("chuck")
    data["points_m"]["fin_top"][2] = 0.7
    assert mentions(errors_of(data, "chuck"), "height", "0.6 m", "'chuck'")
    data = starter("chuck")
    for p in ("rear", "tail_left", "tail_right", "fin_top"):
        data["points_m"][p][0] += 0.4
    assert mentions(errors_of(data, "chuck"), "length", "0.6 m", "'chuck'")


@pytest.mark.parametrize("cls,limit", [("built_up", 1.5), ("foamie", 0.8), ("printed", 1.0)])
def test_each_class_has_its_own_span_limit(cls, limit):
    data = starter(cls)
    half = limit / 2 + 0.01
    for p in ("main_left", "wing_left"):
        if p in data["points_m"]:
            data["points_m"][p][1] = -half
    for p in ("main_right", "wing_right"):
        if p in data["points_m"]:
            data["points_m"][p][1] = half
    assert mentions(errors_of(data, cls), "span", f"{limit:g} m", f"'{cls}'")
    assert not mentions(errors_of(data, "open"), "envelope")


def long_wing(span):
    """The built-up starter with a straight wing of the given span on the fuselage line, in segments under 3 m."""
    data = starter("built_up")
    n = 2 * math.ceil(span / 5)
    names = [f"w{i}" for i in range(n + 1)]
    names[n // 2] = "center"
    for p in ("main_left", "main_right"):
        del data["points_m"][p]
    for i, name in enumerate(names):
        if name != "center":
            data["points_m"][name] = [0.420, -span / 2 + span * i / n, 0.0]
    data["members"]["wing"]["path"] = names
    data["surfaces"]["main_wing"]["stations"] = {p: "wing_root" if p == "center" else "wing_tip" for p in names}
    return data


def test_open_accepts_between_1_5_and_10_m_and_rejects_over_10_m():
    for span in (1.8, 3.0, 4.0):
        assert errors_of(long_wing(span), None) == []
        assert errors_of(long_wing(span), "open") == []
    # Between the legacy limit and Open's: legacy classes and built_up still refuse it.
    assert mentions(errors_of(long_wing(3.0), "built_up"), "span", "1.5 m", "built_up")
    assert mentions(errors_of(long_wing(3.0), "balsa_rib"), "span", "1.5 m", "balsa_rib")
    for cls in (None, "open"):
        assert mentions(errors_of(long_wing(10.5), cls), "span", "10 m", "'open'")


# --- Carbon ----------------------------------------------------------------------------------------

def tube_g(width, wall, length):
    r = width / 2
    return math.pi * (r * r - (r - wall)**2) * length * 1500 * 1000


def test_carbon_stock_equals_a_hand_calculation():
    design, _ = build(starter("foamie"), "foamie")
    # The boom is 6 mm outside diameter, 0.5 mm wall, 0.64 m from nose to rear. The rod is spruce.
    assert carbon_stock_mass_kg(design) * 1000 == pytest.approx(tube_g(0.006, 0.0005, 0.64), rel=1e-9)
    assert tube_g(0.006, 0.0005, 0.64) == pytest.approx(8.29, abs=0.005)
    data = starter("foamie")
    data["stock"]["rod"]["material"] = "carbon"  # 3 mm solid rod, two segments of sqrt(0.3^2 + 0.025^2)
    design, _ = build(data, "open")
    assert carbon_stock_mass_kg(design) * 1000 == pytest.approx(
        tube_g(0.006, 0.0005, 0.64) + math.pi * 0.0015**2 * 2 * math.hypot(0.3, 0.025) * 1.5e6, rel=1e-9)


def test_carbon_body_counts():
    data = starter("built_up")
    design, _ = build(data, "built_up")
    assert carbon_stock_mass_kg(design) == 0
    data["bodies"] = {"pod": {"shape": "ellipsoid_shell", "member": "fuselage", "center": "center",
                              "length_m": 0.1, "max_diameter_m": 0.03, "wall_thickness_m": 0.0006,
                              "material": "carbon"}}
    design, result = build(data, "built_up")
    assert carbon_stock_mass_kg(design) == pytest.approx(body_shell_mass_kg(design.bodies["pod"]))
    assert carbon_stock_mass_kg(design) > 0.005
    assert result.valid, result.errors


def with_carbon_fuselage(cls, grams):
    """The class's starter with its reference member made of carbon tube (0.5 mm wall), the outside
    diameter chosen so the carbon stock is `grams`. Every other member is a wood or plastic."""
    data = starter(cls)
    member = data["members"][data["reference_member"]]
    points = [data["points_m"][name] for name in member["path"]]
    length = sum(math.dist(p, q) for p, q in zip(points, points[1:]))
    wall = 0.0005
    area = grams / 1000 / (1500 * length)
    data["stock"][member["stock"]] = {"shape": "hollow_circle", "material": "carbon",
                                      "width_m": (area / math.pi + wall * wall) / wall, "wall_thickness_m": wall}
    return data


@pytest.mark.parametrize("cls,limit", [("foamie", 10.0), ("built_up", 20.0), ("printed", 15.0)])
def test_carbon_limit_just_over_just_under_and_exactly_at(cls, limit):
    for grams, passes in ((limit - 0.05, True), (limit, True), (limit + 0.05, False)):
        design, result = build(with_carbon_fuselage(cls, grams), cls)
        assert carbon_stock_mass_kg(design) * 1000 == pytest.approx(grams, abs=1e-6)
        if passes:
            assert result.valid, (grams, result.errors)
        else:
            assert mentions(result.errors, "Carbon stock", f"{limit:g} g", f"'{cls}'"), result.errors


def test_carbon_at_the_limit_passes_and_chuck_allows_none():
    data = starter("chuck")
    data["stock"]["stick"]["material"] = "carbon"
    errors = errors_of(data, "chuck")
    assert mentions(errors, "Carbon stock", "0 g", "'chuck'") and mentions(errors, "stick", "carbon", "chuck")


def test_open_has_no_carbon_limit():
    data = starter("foamie")
    data["stock"]["rod"]["material"] = "carbon"
    data["stock"]["boom"]["width_m"] = 0.01
    assert errors_of(data, None) == [] and errors_of(data, "open") == []


# --- Legacy behaviour --------------------------------------------------------------------------------

def test_v2_designs_under_legacy_names_keep_todays_check_and_the_1_5_m_envelope():
    for legacy in LEGACY_CLASSES:
        design, result = build(starter(legacy), legacy)
        assert result.valid, result.errors
    data = starter("foamboard")
    errors = errors_of(data, "balsa_rib")
    assert "Construction 'foamboard' is not allowed in class 'balsa_rib'" in errors
    data = starter(None)
    data["surfaces"]["h_stab"]["structure"]["method"] = "printed_pla"
    assert [e for e in errors_of(data, "balsa_rib") if "Cannot assemble" not in e] == [
        "Surface 'h_stab' uses build method 'printed_pla', which is not allowed in class 'balsa_rib'"]
    # The envelope stays 1.5 m, and a legacy class does not apply the new materials or carbon rules.
    assert mentions(errors_of(long_wing(1.6), "balsa_rib"), "span", "1.5 m", "'balsa_rib'")
    carbon = with_carbon_fuselage("built_up", 25.0)
    assert errors_of(carbon, "balsa_rib") == [] and errors_of(carbon, None) == []
    assert mentions(errors_of(carbon, "built_up"), "Carbon stock")


def test_v1_designs_keep_their_checks():
    v1 = yaml.safe_load(starter_for(1))
    for legacy in ("balsa_rib", "open", None):
        assert validate_design(design_from_yaml(yaml.safe_dump(v1)), allowed_construction=legacy).valid
    result = validate_design(design_from_yaml(yaml.safe_dump(v1)), allowed_construction="foamboard")
    assert result.errors == ["Construction 'balsa_rib' is not allowed in class 'foamboard'"]
    wide = copy.deepcopy(v1)
    wide["booms"][0]["end"] = [1.6, 0.0, 0.0]
    errors = validate_design(design_from_yaml(yaml.safe_dump(wide))).errors
    assert any("Total airframe length" in e and "1.50 m" in e for e in errors)


def test_an_unknown_class_is_an_error_not_a_crash():
    _, val = build(starter("built_up"), "titanium")
    assert not val.valid and mentions(val.errors, "Unknown class", "titanium", "built_up")


@pytest.mark.parametrize("cls", NEW_CLASSES)
def test_a_v1_design_in_a_v2_class_is_an_error(cls):
    result = validate_design(design_from_yaml(starter_for(1)), allowed_construction=cls)
    assert not result.valid
    assert any("schema_version: 2" in e and repr(cls) in e for e in result.errors), result.errors


# --- Config --------------------------------------------------------------------------------------------

def test_config_pairs_the_class_with_the_design_version():
    assert CLASSES_BY_VERSION[2] == V2_CLASSES and CLASSES_BY_VERSION[1] == ("open", *LEGACY_CLASSES)
    for cls in V2_CLASSES:
        assert resolve_run_config(construction_class=cls, design_version=2).construction_class == cls
    for cls in ("open", *LEGACY_CLASSES):
        assert resolve_run_config(construction_class=cls, design_version=1).construction_class == cls
    for cls in NEW_CLASSES:
        with pytest.raises(ConfigError) as exc:
            resolve_run_config(construction_class=cls, design_version=1)
        assert "open, balsa_rib, foamboard, printed_pla" in str(exc.value) and "v1" in str(exc.value)
    for cls in LEGACY_CLASSES:
        with pytest.raises(ConfigError) as exc:
            resolve_run_config(construction_class=cls, design_version=2)
        assert "open, chuck, built_up, foamie, printed" in str(exc.value) and "v2" in str(exc.value)
    assert resolve_run_config().construction_class == "open"
    assert resolve_run_config(construction_class="chuck").allowed_construction == "chuck"
    assert resolve_run_config(construction_class="open").allowed_construction is None


# --- What the agent reads ------------------------------------------------------------------------------

@pytest.mark.parametrize("cls", V2_CLASSES)
def test_workspace_text_states_the_class_rules(tmp_path, cls):
    cfg = resolve_run_config(construction_class=cls, design_version=2)
    ws = provision_workspace(tmp_path / "ws", config=cfg, ledger_dir=tmp_path / "led")
    readme = ws.readme_path.read_text(encoding="utf-8")
    rules = class_rules(cls)
    for text in (ws.prompt_text, readme):
        assert f"`{cls}`" in text
        for line in class_rules_markdown(cls).splitlines():
            assert line in text
        if cls != "open":
            for value in (*rules.methods, *rules.member_materials, *rules.plate_materials, *rules.coverings):
                assert f"`{value}`" in text
        assert f"{rules.max_span_m:g} m" in text
        if rules.carbon_limit_g:
            assert f"at most {rules.carbon_limit_g:g} g" in text
    assert "<= 1.5 m" not in readme
    assert ws.design_path.read_text(encoding="utf-8") == starter_for(2, cls)


def test_text_does_not_leak_and_v1_text_is_unchanged():
    for cls in V2_CLASSES:
        blob = (generate_task_prompt("/w", construction_class=cls, design_version=2)
                + _build_readme(20, design_version=2, construction_class=cls)
                + class_table_markdown()).lower()
        for term in ("gliderbench", "held-out", "held_out", "benchmark", "eval seed", "eval_seed"):
            assert term not in blob
    v1 = _build_readme(20, design_version=1)
    assert "- **Bounding envelope:** Span, length and height must each be `<= 1.5 m`." in v1
    assert "Class rules" not in v1
    assert "Your design must use `construction: foamboard`. You may use" in generate_task_prompt(
        "/w", construction_class="foamboard", design_version=1)
    assert "You may use any construction class in the schema. You may use" in generate_task_prompt(
        "/w", design_version=1)


def test_the_v2_schema_text_is_correct_for_every_class():
    text = " ".join(schema_markdown(2).split())
    assert "Span and height each <= 1.5 m" not in text
    assert "limited by the run's class, 0.6 m to 1.5 m for the four classes other than Open and 10 m for Open" in text
    assert "exceeds the 1.5 m envelope" not in text and "run restricts the construction class" not in text
    assert "1.5 m" not in " ".join(schema_markdown(2).split()).split("limited by the run's class")[1][:400].replace(
        "0.6 m to 1.5 m", "")


# --- validate output -----------------------------------------------------------------------------------

def test_validate_prints_the_carbon_stock_and_the_class_limit(tmp_path):
    runner = CliRunner()
    for cls, line in (("foamie", "Carbon   : 8.29 g of carbon stock (limit 10 g in class foamie)"),
                      ("open", "Carbon   : 0.00 g of carbon stock"),
                      ("built_up", "Carbon   : 0.00 g of carbon stock (limit 20 g in class built_up)")):
        cfg = resolve_run_config(construction_class=cls, design_version=2)
        ws = provision_workspace(tmp_path / cls / "ws", config=cfg, ledger_dir=tmp_path / cls / "led")
        if cls == "open":
            ws.design_path.write_text(starter_for(2, "foamie"), encoding="utf-8")
            line = "Carbon   : 8.29 g of carbon stock"
        res = runner.invoke(soarsim_app, ["validate", str(ws.design_path)], env=ws.env_vars())
        assert res.exit_code == 0, res.output
        assert line in res.output
    # A design over the limit fails validation and says so.
    cfg = resolve_run_config(construction_class="chuck", design_version=2)
    ws = provision_workspace(tmp_path / "chuck" / "ws", config=cfg, ledger_dir=tmp_path / "chuck" / "led")
    ws.design_path.write_text(starter_for(2, "foamie"), encoding="utf-8")
    res = runner.invoke(soarsim_app, ["validate", str(ws.design_path)], env=ws.env_vars())
    assert "Validation: FAIL" in res.output and "over the 0 g limit of class 'chuck'" in res.output
