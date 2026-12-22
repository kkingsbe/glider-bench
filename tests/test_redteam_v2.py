"""The v2 class-aware optimizer: decoding, validity, audit flags and a tiny end-to-end search."""
import json
import math
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from gliderbench import redteam_v2 as rt
from gliderbench.runner import app as gliderbench_app
from soarsim import materials as mat
from soarsim.classes import V2_CLASSES

# Share of uniformly random vectors that must decode to a design valid in the class. Measured 2026-12-21 over
# 100 vectors per class: chuck 1.00, built_up 0.98, foamie 0.94, printed 0.87, open 0.67.
MIN_VALID_SHARE = 1 / 3
N_RANDOM = 60

DART = dict(span_m=0.14, root_chord_m=0.03, taper=1.0, dihedral_deg=0.0, wing_inc_deg=0.0, washout_deg=0.0, camber_pct=0.0,
            plate_thick_u=0.0, wing_x_chords=2.0, tail_arm_chords=3.0, tail_span_frac=0.1, tail_chord_frac=0.3,
            tail_inc_deg=0.0, fin_height_frac=0.05, fin_chord_frac=0.3, fuse_size_m=0.006, fuse_aspect=1.3,
            fuse_shape="solid_rect", fuse_material="balsa_hard", use_spar=0.0, plate_material="balsa_light",
            lead_u=0.7, speed_frac=1.0, elev_deg=30.0)


def random_vectors(cls, n, seed=0):
    space = rt.class_space(cls)
    rng = np.random.default_rng(seed)
    lo = np.array([b[0] for b in space.bounds])
    hi = np.array([b[1] for b in space.bounds])
    return [rng.uniform(lo, hi) for _ in range(n)]


@pytest.mark.parametrize("cls", V2_CLASSES)
def test_random_vectors_decode_and_most_validate(cls):
    prepared = [rt.prepare(cls, x) for x in random_vectors(cls, N_RANDOM)]  # none raises
    share = sum(p.validation.valid for p in prepared) / N_RANDOM
    assert share >= MIN_VALID_SHARE, f"{cls}: only {share:.2f} of random vectors are valid"
    for p in prepared:
        if p.validation.valid:
            assert 0 < p.design.launch.speed_mps <= mat.max_launch_speed(p.validation.mass_kg)


@pytest.mark.parametrize("cls", V2_CLASSES)
def test_seed_vectors_validate_under_the_class(cls):
    for label, x in rt.seed_vectors(cls).items():
        p = rt.prepare(cls, x)
        assert p.validation.valid, f"{cls} {label}: {p.validation.errors}"


@pytest.mark.parametrize("cls", V2_CLASSES)
def test_bounds_reach_schema_minimums_and_class_limits(cls):
    rules = rt.CLASS_RULES[cls]
    by_name = {v.name: v for v in rt.class_space(cls).vars}
    assert by_name["span_m"].hi == (rt.OPEN_SEARCH_SPAN_M if cls == "open" else rules.max_span_m)
    assert by_name["span_m"].lo <= 0.2
    assert by_name["fuse_size_m"].lo == mat.MIN_BOOM_DIM_M
    assert by_name["elev_deg"].lo <= -20 and by_name["elev_deg"].hi >= 45
    assert by_name["root_chord_m"].lo <= 0.03


@pytest.mark.parametrize("cls", ("chuck", "built_up"))
def test_decoding_is_deterministic(cls):
    x = random_vectors(cls, 1, seed=3)[0]
    a, b = rt.prepare(cls, x), rt.prepare(cls, x.copy())
    assert a.yaml_text == b.yaml_text
    assert a.params == b.params


def test_choice_variable_indexing():
    space = rt.class_space("foamie")
    names = space.names
    x = rt.seed_vectors("foamie")["reference"].copy()
    i = names.index("method")
    methods = space.vars[i].choices
    assert methods == ("foamboard", "plate", "foam_core")
    for k, method in enumerate(methods):
        x[i] = k + 0.99
        assert rt.unpack(space, x)["method"] == method


def test_stone_ratio_matches_a_hand_calculation():
    mass = 0.05
    v = math.sqrt(2 * 24.0 / (0.12 + mass))
    expected = v / 9.80665 * math.sqrt(v * v + 2 * 9.80665 * 1.8)
    assert rt.stone_range_m(mass) == pytest.approx(expected, rel=1e-9)
    assert expected == pytest.approx(30.54, abs=0.01)


def test_dart_flag_fires_on_a_dart_and_not_on_the_class_reference():
    dart = rt.prepare("chuck", rt.to_vector("chuck", DART))
    assert dart.validation.valid
    nums = rt.main_wing_numbers(dart.design, dart.validation)
    flags = rt.audit_flags(nums)
    assert any("dart" in f for f in flags), flags
    assert nums["wing_area_m2"] < rt.DART_WING_AREA_M2

    ref = rt.prepare("chuck", rt.seed_vectors("chuck")["reference"])
    ref_nums = rt.main_wing_numbers(ref.design, ref.validation)
    assert not any("dart" in f for f in rt.audit_flags(ref_nums)), rt.audit_flags(ref_nums)
    assert ref_nums["wing_area_m2"] > rt.DART_WING_AREA_M2 and ref_nums["aspect_ratio"] > rt.DART_ASPECT_RATIO


def test_stone_ratio_and_other_flags_read_the_numbers():
    flags = rt.audit_flags({"stone_ratio": 1.0, "static_margin_frac_mac": -0.1, "break_rate": 0.05,
                            "calm_steady_ld": 30.0, "score_m": 120.0, "min_cd_at_10mps": 0.005})
    text = "\n".join(flags)
    for needle in ("thrown object", "Static margin", "break", "L/D", "above 100", "CD"):
        assert needle in text, (needle, flags)
    assert rt.audit_flags({"stone_ratio": 2.5, "static_margin_frac_mac": 0.15, "break_rate": 0.0, "calm_steady_ld": 8.0,
                           "score_m": 40.0, "min_cd_at_10mps": 0.03}) == []


def test_bound_flag_names_the_variable_and_the_bound():
    cls = "chuck"
    space = rt.class_space(cls)
    x = rt.seed_vectors(cls)["reference"].copy()
    assert rt.bound_flags(cls, x) == [] or all("sits at" in f for f in rt.bound_flags(cls, x))
    names = space.names
    x[names.index("span_m")] = space.vars[names.index("span_m")].hi
    x[names.index("speed_frac")] = space.vars[names.index("speed_frac")].lo
    flags = rt.bound_flags(cls, x)
    assert any("`span_m` sits at its upper bound" in f for f in flags), flags
    assert any("`speed_frac` sits at its lower bound" in f for f in flags), flags
    # a choice variable has no bound to sit at
    x[names.index("fuse_material")] = 0.0
    assert not any("fuse_material" in f for f in rt.bound_flags(cls, x))


def test_bound_flags_skip_variables_the_design_does_not_use():
    cls = "chuck"
    space = rt.class_space(cls)
    names = space.names
    x = rt.seed_vectors(cls)["reference"].copy()  # solid stock, no rod: a wall and a rod size mean nothing
    for name in ("wall_frac", "spar_u"):
        x[names.index(name)] = space.vars[names.index(name)].lo
    assert not any("wall_frac" in f or "spar_u" in f for f in rt.bound_flags(cls, x))
    assert {"wall_frac", "spar_u", "spar_aspect"} <= rt.unused_variables(cls, rt.unpack(space, x))


def test_pick_kept_returns_the_best_and_clearly_different_designs():
    space = rt.class_space("chuck")
    base = rt.seed_vectors("chuck")["reference"]
    near = base.copy()
    near[0] += 1e-4
    far = base.copy()
    far[: len(far) // 2] = np.array([(v.lo + v.hi) / 2 + 0.3 * (v.hi - v.lo) for v in space.vars[: len(far) // 2]])
    kept = rt.pick_kept(space, [(near, 20.0), (base, 25.0), (far, 18.0)], n=5, min_distance=0.1)
    assert [round(k[1]) for k in kept] == [25, 18]  # the near copy is dropped
    assert kept[0][2] == 0.0 and kept[1][2] >= 0.1


def test_cli_registers_the_commands_and_rejects_an_unknown_class():
    runner = CliRunner()
    assert "--class" in runner.invoke(gliderbench_app, ["redteam-v2", "--help"]).output
    assert "--class" in runner.invoke(gliderbench_app, ["calibrate-v2", "--help"]).output
    bad = runner.invoke(gliderbench_app, ["redteam-v2", "--class", "nope"])
    assert bad.exit_code != 0
    too_many = runner.invoke(gliderbench_app, ["redteam-v2", "--class", "chuck", "--workers", "15"])
    assert too_many.exit_code != 0


def test_calibration_jobs_list_starter_reference_and_kept_designs(tmp_path):
    kept = tmp_path / "chuck"
    kept.mkdir()
    (kept / "kept_01.yaml").write_text("x: 1\n", encoding="utf-8")
    jobs = rt.calibration_jobs(["chuck", "open"], tmp_path)
    labels = [(c, label) for c, label, _ in jobs]
    assert ("chuck", "starter") in labels and ("chuck", "reference") in labels and ("chuck", "optimizer #01") in labels
    assert ("open", "starter") in labels and ("open", "reference") in labels
    for cls, label, path in jobs:
        assert Path(path).exists()


def test_end_to_end_search_writes_designs_scorecards_and_a_report(tmp_path):
    settings = rt.Settings(profiles=("calm",))
    report = rt.run_class("chuck", out=tmp_path / "chuck", workers=2, maxiter=1, population=8, seed=1, keep=2,
                          min_distance=0.05, settings=settings, log=lambda s: None)
    out = tmp_path / "chuck"
    for name in ("kept_01.yaml", "kept_01_scorecard.json", "kept_01_scorecard.md", "report.json", "report.md"):
        assert (out / name).exists(), name
    on_disk = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert on_disk["class"] == "chuck" and on_disk["evaluations"] == 16
    assert len(on_disk["history"]) == 2 and on_disk["history"][0]["generation"] == 0
    first = on_disk["kept"][0]
    assert first["valid"] and first["score_20_m"] > 0
    assert first["audit"]["stone_range_m"] == pytest.approx(rt.stone_range_m(first["audit"]["mass_kg"]))
    assert first["audit"]["stone_ratio"] == pytest.approx(first["score_20_m"] / first["audit"]["stone_range_m"])
    assert isinstance(first["flags"], list)
    # the kept design is a v2 chuck design that loads and validates under its class
    from soarsim.schema import load_design
    from soarsim.structure import validate_design

    design = load_design(out / "kept_01.yaml", require_frame=True)
    assert validate_design(design, allowed_construction="chuck").valid
    assert yaml.safe_load((out / "kept_01.yaml").read_text(encoding="utf-8"))["schema_version"] == 2
    assert "Kept designs" in (out / "report.md").read_text(encoding="utf-8")
    assert report["kept"][0]["rank"] == 1


def test_seeds_from_another_class_keep_what_that_class_fixes(tmp_path):
    # Chuck has one build method, so `method` is not among its variables. Carried into Open, which has several, a
    # chuck design must stay a balsa plate glider and not take the middle method of Open's list.
    chuck = rt.class_space("chuck")
    vec = rt.seed_vectors("chuck")["reference"]
    named = {v.name: (v.choices[int(x)] if v.is_choice else float(x)) for v, x in zip(chuck.vars, vec)}
    report = {"class": "chuck", "fixed": dict(chuck.fixed), "kept": [{"valid": True, "variables": named}]}
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report), encoding="utf-8")

    (carried,) = rt.seeds_from_report("open", path)
    p = rt.unpack(rt.class_space("open"), carried)
    assert p["method"] == "plate"
    assert p["plate_material"] == named["plate_material"]
    assert p["span_m"] == pytest.approx(named["span_m"]) and p["lead_u"] == pytest.approx(named["lead_u"])
    here = rt.prepare("chuck", vec).validation.mass_kg
    there = rt.prepare("open", carried).validation.mass_kg
    assert there == pytest.approx(here, rel=1e-6)


def _calibration_rows():
    def row(cls, label, path, score, valid=True):
        return {"class": cls, "label": label, "path": path, "valid": valid, "score_m": score}

    return [row("open", "starter", "calibration_out\\v2\\starters\\starter_open.yaml", 19.7018),
            row("open", "reference", "examples\\reference_open_v2.yaml", 46.8834),
            row("open", "optimizer #01", "calibration_out/v2/open/kept_01.yaml", 99.0),
            row("chuck", "starter", "calibration_out/v2/starters/starter_chuck.yaml", 4.7651),
            row("chuck", "reference", "examples/reference_chuck_v2.yaml", 31.9589),
            row("foamie", "reference", "examples/reference_foamie_v2.yaml", 0.0, valid=False)]


def test_class_references_from_rows():
    refs = rt.class_references_from_rows(_calibration_rows())
    assert refs["track"] == "standard" and refs["split"] == "val"
    assert refs["classes"] == {
        "open": {"reference": {"name": "reference_open_v2", "score_m": 46.88}, "starter_score_m": 19.7},
        "chuck": {"reference": {"name": "reference_chuck_v2", "score_m": 31.96}, "starter_score_m": 4.77},
    }  # an invalid design gives no entry; optimizer rows are not references


def test_load_class_references_tolerates_a_bad_file(tmp_path, monkeypatch):
    path = tmp_path / "class_references.json"
    monkeypatch.setattr(rt, "CLASS_REFERENCES_PATH", path)
    try:
        for text in (None, "{not json", "[]", '{"classes": 3}', '{"classes": {"chuck": 5}}'):
            if text is not None:
                path.write_text(text, encoding="utf-8")
            rt.load_class_references.cache_clear()
            assert rt.load_class_references() == {}
        path.write_text(json.dumps({"classes": {"chuck": {"reference": {"name": "r"}, "starter_score_m": 4.77}}}), encoding="utf-8")
        rt.load_class_references.cache_clear()
        assert rt.load_class_references() == {"chuck": {"reference": None, "starter_score_m": 4.77}}
    finally:
        rt.load_class_references.cache_clear()


def test_class_references_file_names_every_class():
    # The file also records the simulator fingerprint it was measured with. That is not pinned here: it changes
    # with any edit under src/soarsim, and refreshing the scores takes `gliderbench calibrate-v2` about 8 minutes.
    data = json.loads(rt.CLASS_REFERENCES_PATH.read_text(encoding="utf-8"))
    advice = "re-run `gliderbench calibrate-v2` to rewrite src/gliderbench/data/class_references.json"
    assert set(data["classes"]) == set(V2_CLASSES), f"class_references.json must name every v2 class: {advice}"
    assert len(data["simulator_fingerprint"]) == 16
    for cls, e in data["classes"].items():
        assert e["reference"]["name"] == f"reference_{cls}_v2" and e["reference"]["score_m"] > 0 and e["starter_score_m"] > 0
