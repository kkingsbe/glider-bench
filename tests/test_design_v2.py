"""Versioned graph, physical model and benchmark boundaries."""
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from gliderbench.config import ConfigError, resolve_run_config
from gliderbench.scoring import evaluate_design
from gliderbench.seeds import HELD_OUT_SEEDS
from gliderbench.workspace import provision_workspace, starter_for
from soarsim.aero import AeroModel
from soarsim.cli import app
from soarsim.frame import Beam, Frame, Layer, element_stiffness, PAD_COMPLIANCE_FACTOR
from soarsim.materials import BALSA, FOAMBOARD, LW_PLA, SPRUCE, STOCK_MATERIALS, stock_material
from soarsim.schema import (
    GliderDesign, GliderDesignV2, design_from_yaml, design_to_yaml, flip_frame_point, load_design,
)
from soarsim.sim import _collect_cascade_detachments, simulate_flight
from soarsim.structure import (
    MassElement, _orthonormal_basis_from_x, compute_active_mass_properties, compute_cross_section, evaluate_structural_loads, validate_design,
)
from soarsim.viewer import _extract_mesh_from_sim_or_design

ROOT = Path(__file__).resolve().parents[1]
BOX = ROOT / "docs/design-v2/design.yaml"


def fixture():
    """The box wing as a raw mapping in body axes (+x forward, +z down), which is what the
    model holds. The file itself is in the station frame, with the nose at x = 0."""
    data = yaml.safe_load(BOX.read_text(encoding="utf-8"))
    data["points_m"] = {key: list(flip_frame_point(p)) for key, p in data["points_m"].items()}
    return data


def checked(data):
    design = GliderDesignV2.model_validate(data)
    result = validate_design(design)
    assert result.valid, result.errors
    return design, result


def test_dispatch_roundtrip_and_strict_nested_keys():
    v1 = load_design(ROOT / "examples/classic_balsa.yaml")
    v2 = load_design(BOX)
    assert isinstance(v1, GliderDesign)
    assert isinstance(v2, GliderDesignV2)
    for d in [v1, v2]:
        assert design_from_yaml(design_to_yaml(d)) == d
    for bad in ["3", "2.0", "true", "null", "'2'"]:
        with pytest.raises(ValueError, match="schema_version"):
            design_from_yaml("schema_version: " + bad)
    with pytest.raises(ValueError, match="Duplicate YAML key"):
        design_from_yaml(BOX.read_text(encoding="utf-8").replace("kind: bonded", "kind: bonded, kind: bonded"))
    for bad in ["name: x\n", "unrecognized: 1\n"]:
        with pytest.raises(ValueError):
            design_from_yaml(BOX.read_text(encoding="utf-8") + bad)


@pytest.mark.parametrize("path,value", [
    ("construction", "paper"), ("points_m.trim", [0.1, np.nan, 0]),
    ("sections.corner.airfoil.nac4", "0012"), ("sections.corner.incidence_deg", np.inf),
    ("members.keel.stock", "unknown"), ("members.keel.path", ["nose", "lost"]),
    ("surfaces.lower_wing.stations", {"lower_left": "corner", "lower_right": "corner"}),
    ("surfaces.lower_wing.stations.lower_left", "lost"),
    ("surfaces.lower_wing.structure.spar_material", "balsa"),
    ("joints.upper_left.seam", ["lower_wing", "left_panel"]),
    ("joints.upper_left.seam", ["left_panel", "left_panel"]),
    ("stock.main.wall_thickness_m", 0.003), ("bodies.nose_pod.center", "upper_mid"),
    ("masses.nose_ballast.at", "missing"), ("launch.extra", 4),
    ("launch.speed_mps", np.nan),
])
def test_reject_bad_field_or_reference(path, value):
    data = fixture()
    keys = path.split(".")
    obj = data
    for key in keys[:-1]:
        obj = obj[key]
    obj[keys[-1]] = value
    with pytest.raises(ValueError):
        GliderDesignV2.model_validate(data)


@pytest.mark.parametrize("case,expected", [
    ("joint", "bonded"), ("bend", "bonded"), ("seam", "chord endpoints"),
    ("duplicate", "Duplicate"), ("disconnected", "Disconnected"),
    ("speed", "throw limit"), ("spar", "internal airfoil"), ("zero", "short segment"),
    ("span", "envelope"), ("spacing", "spacing"), ("projected", "projected span"),
])
def test_invalid_assemblies(case, expected):
    d = fixture()
    if case == "joint":
        del d["joints"]["lower_left"]
    if case == "bend":
        d["bodies"] = {}
        d["points_m"]["trim"][1] += .01
    if case == "seam":
        d["sections"]["mismatch"] = {**d["sections"]["corner"], "incidence_deg": 1}
        d["surfaces"]["right_panel"]["stations"]["upper_right"] = "mismatch"
    if case == "duplicate":
        d["members"]["extra"] = {"stock": "spine", "path": ["upper_mid", "foot"]}
    if case == "disconnected":
        d["points_m"].update(start=[-.3, 0, 0], end=[-.15, 0, 0])
        d["members"]["extra"] = {"stock": "spine", "path": ["start", "end"]}
    if case == "speed":
        d["launch"]["speed_mps"] = 50
    if case == "spar":
        d["stock"]["main"]["width_m"] = .015
    if case == "zero":
        d["points_m"]["nose"] = d["points_m"]["trim"]
    if case == "span":
        d["points_m"]["upper_right"][1] = d["points_m"]["lower_right"][1] = 1.2
    if case == "spacing":
        d["surfaces"]["lower_wing"]["structure"]["rib_spacing_m"] = .009
    if case == "projected":
        d["points_m"]["upper_left"] = [-.4, -.6, 0]
    # With no class a design gets the Open envelope (10 m), so the span case is checked under the legacy
    # class name, which keeps the 1.5 m envelope.
    result = validate_design(GliderDesignV2.model_validate(d), allowed_construction="balsa_rib" if case == "span" else None)
    assert not result.valid and expected in str(result.errors), result.errors


def test_frame_assembly_station_order_seams_and_mass_once():
    d, v = checked(fixture())
    model = v.structural_model
    assert len(model.frame.beams) == 10
    assert len(model.surface_sides) == 6 and len(model.booms) == 4
    assert v.span_m == pytest.approx(1.2)
    assert sum(v.component_masses.values()) == pytest.approx(v.mass_kg)
    tip = model.surface_sides["lower_wing", "1"]
    assert np.allclose(tip.station_le_m[-1], [-.273, .6, 0])
    assert np.allclose(tip.station_te_m[-1], [-.363, .6, 0])
    assert np.allclose(
        tip.spar_stations[0].station_pos_m, d.points_m["lower_mid"])
    mesh = _extract_mesh_from_sim_or_design(d, None)
    assert len(mesh["panels"]) == 6 and len(mesh["joints"]) == 7 and len(mesh["pods"]) == 1
    assert model.surface_sides["right_panel", "0"].spar_stations[0].normal_up[1] > .99
    assert model.surface_sides["left_panel", "0"].spar_stations[0].normal_up[1] < -.99
    data = fixture()
    del data["surfaces"]["right_panel"]
    for p in ("upper_right", "lower_right"):
        del data["joints"][p]["seam"]
    _, bare = checked(data)
    cid = "segment:right_post:0"
    assert bare.component_masses[cid] == pytest.approx(.18 * .004**2 * stock_material("spruce").density_kg_m3)
    assert bare.mass_kg < v.mass_kg and cid in bare.structural_model.booms
    assert sum(e.mass_kg for e in model.surface_sides["right_panel", "0"].elements[:4]) == pytest.approx(
        bare.component_masses[cid])


def test_beam_coupon_bending_axial_and_bond_compliance():
    cs = compute_cross_section("solid_rect", .004, .006)
    beam = Beam("bar", "a", "b", .25, np.eye(3), cs, SPRUCE, False)
    e, length = SPRUCE.elastic_modulus_pa, beam.length
    k = element_stiffness(beam, length, False, False)
    assert np.allclose(k, k.T)
    assert np.linalg.matrix_rank(k) == 6
    flex = np.linalg.inv(k[6:, 6:])
    assert flex[0, 0] == pytest.approx(length / (e * cs.area_m2))
    assert flex[2, 2] == pytest.approx(length**3 / (3 * e * cs.iyy_area_m4))
    assert flex[1, 1] == pytest.approx(length**3 / (3 * e * cs.izz_area_m4))
    bonded = np.linalg.inv(element_stiffness(beam, length, True, True)[6:, 6:])
    assert bonded[0, 0] == pytest.approx((length + 2*PAD_COMPLIANCE_FACTOR*beam.gauge)/(e*cs.area_m2))
    assert bonded[2, 2] > flex[2, 2]


def test_cycle_redistribution_and_reference_independence():
    d, v = checked(fixture())
    model = v.structural_model
    key = "segment:right_post:0"
    lost = set(_collect_cascade_detachments(d, model, key, set()))
    assert lost == {key}
    assert compute_active_mass_properties(model, lost)[0] == pytest.approx(v.mass_kg - v.component_masses[key])
    loads = {("lower_wing", "1"): (np.array([[-.3, .52, 0.]]), np.array([[0., 0., -1.]]))}
    def stress(m, removed=None):
        return evaluate_structural_loads(m, loads, [0, 0, -1/v.mass_kg], detached_components=removed)
    full = stress(model)
    partial = stress(model, lost)
    assert key in full.loads and key not in partial.loads
    assert full.loads[key].stress_ratio > 0
    check = "segment:lower_spar:1"
    assert partial.loads[check].stress_ratio != pytest.approx(full.loads[check].stress_ratio)
    data = fixture()
    data["reference_member"] = "mast"
    data["members"] = dict(reversed(list(data["members"].items())))
    _, new = checked(data)
    assert stress(new.structural_model).peak_stress_ratio == pytest.approx(full.peak_stress_ratio)
    assert stress(model).peak_stress_ratio == pytest.approx(full.peak_stress_ratio)
    broken = _collect_cascade_detachments(d, model, "joint:upper_right", set())
    assert broken == ["joint:upper_right"]
    assert np.isfinite(stress(model, set(broken)).peak_stress_ratio)
    severed = _collect_cascade_detachments(d, model, "joint:lower_right", set(broken))
    assert key in severed


def test_aero_responds_to_failure_and_resets_between_flights():
    design, val = checked(fixture())
    aero = AeroModel.from_design(design, val)
    def eval_forces(lost):
        return aero.evaluate_forces_and_moments(np.array([10., 0., .5]), np.zeros(3), np.eye(3),
                                                np.array([0., 0., -3.]), np.array(val.cg_m),
                                                detached_components=lost)
    whole = eval_forces(set())
    assert abs(whole.force_body[1]) < 1e-5 and whole.force_body[2] < 0
    missing = eval_forces({"segment:upper_spar:0"})
    assert ("upper_wing", "0") not in missing.surface_strip_forces
    assert not np.allclose(missing.force_body, whole.force_body)
    assert np.allclose(whole.force_body, eval_forces(set()).force_body)
    flight = simulate_flight(design, validation=val, aero_model=aero, max_time=6)
    assert flight.termination == "ground_contact" and flight.x_land_m > 0
    assert flight.peak_stress_ratio > 0 and len(flight.geometry_mesh["panels"]) == 6


def test_version_pinned_through_cli_and_recovery(tmp_path):
    ws = provision_workspace(tmp_path / "blank", starting_design="blank")
    assert ws.design_version == 2 and not ws.design_path.exists()
    ws.design_path.write_text(starter_for(1), encoding="utf-8")
    for command in ["validate", "fly", "submit"]:
        result = CliRunner().invoke(app, [command, str(ws.design_path)], env=ws.env_vars())
        assert result.exit_code != 0 and "requires design v2" in result.output
    ledger = json.loads(ws.ledger_path.read_text(encoding="utf-8"))
    assert not ledger["submitted"] and ledger["flights_used"] == 0
    card = evaluate_design(ws.design_path, expected_version=2, seeds=HELD_OUT_SEEDS[:1])
    assert not card.valid and card.primary_score_m == 0 and "v2" in str(card.validation_errors)
    with pytest.raises(ConfigError, match="v2"):
        provision_workspace(tmp_path / "bad", starter_yaml=starter_for(1))
    assert resolve_run_config().condition_key() != resolve_run_config(design_version=1).condition_key()


def test_in_flight_bond_failure_releases_disconnected_parts():
    d = design_from_yaml(starter_for(2))
    d.stock["main"].material = "balsa"
    d.stock["main"].height_m = d.stock["main"].width_m = .002
    val = validate_design(d)
    assert val.valid
    result = simulate_flight(d, validation=val, max_time=.08)
    event = next(e for e in result.events if e["type"] == "structural_failure")
    assert event["component"] == "joint:center" and event["failure_mode"] == "bond"
    assert event["layer"] == "le_strip"  # the balsa strips, far from the spar, carry the chordwise load
    assert {"segment:wing:0", "segment:wing:1", "mass:nose_trim"} <= set(event["detached"])
    assert "segment:tailplane:0" not in result.detached_components
    assert result.termination == "time_limit" and result.flight_time_s > event["t"]


@pytest.mark.parametrize("dt", [.005, .001])
def test_over_limit_at_release_breaks_at_release(dt):
    d = design_from_yaml(starter_for(2))
    d.stock["main"].material = "balsa"
    d.stock["main"].height_m = d.stock["main"].width_m = .002
    val = validate_design(d)
    assert val.valid
    result = simulate_flight(d, validation=val, dt=dt, telemetry_hz=1 / dt, max_time=.02)
    # The first telemetry row is the release instant, before any integration step.
    first = result.telemetry[0]
    assert first["t"] == 0 and first["peak_stress_ratio"] > 1
    event = next(e for e in result.events if e["type"] == "structural_failure")
    assert event["t"] == 0 and event["stress_ratio"] == pytest.approx(first["peak_stress_ratio"], abs=1e-4)
    assert result.structural_failure and event["component"] in result.detached_components
    assert result.peak_stress_ratio >= first["peak_stress_ratio"]


@pytest.mark.parametrize("construction", ["balsa_rib", "foamboard", "printed_pla"])
def test_starter_in_required_class(construction):
    d = design_from_yaml(starter_for(2, construction))
    assert d.construction == construction
    result = validate_design(d, allowed_construction=construction)
    assert result.valid, result.errors


# --- Composite sections and spar-less surfaces -------------------------------------------------

def cantilever(layers, force, offset=0., cs=None, material=None, along=2, length=.2):
    """Free-free bar. A massless tip takes a force along local axis `along`, and a heavy root with
    a large rotational inertia absorbs it, so the root end of the bar sees M = force * length."""
    basis = _orthonormal_basis_from_x(np.array([0., 1., 0.]), np.array([0., 0., 1.]))
    beam = Beam("bar", "a", "b", length, basis, cs, material, False, layers=layers)
    tip = np.array([0., length, 0.])
    frame = Frame("bar", {"a": np.zeros(3), "b": tip}, set(), {"segment:bar:0": beam},
                  {"mass:root": "a", "mass:tip": "b"})
    elements = [MassElement("mass:root", 1., np.zeros(3), 1e3 * np.eye(3)),
                MassElement("mass:tip", 1e-9, tip, np.zeros((3, 3)))]
    push = force * basis[:, along]
    # An offset along local y puts the force off the member line, which twists the bar.
    where = tip + offset * basis[:, 1]
    solver = frame.solver(elements, set())
    alpha = np.cross(where - solver.cg, push) / 1e3
    result = solver.loads({}, push, np.zeros(3), alpha, {"mass:tip": (where[None], push[None])})
    return beam, result.loads["segment:bar:0"]


def test_sheet_coupon_stiffness_and_stress_match_hand_formulas():
    b, t, length, force = .1, .005, .2, .4
    sheet = Layer.plate("sheet", FOAMBOARD, b, t, 0.)
    e, g = FOAMBOARD.elastic_modulus_pa, FOAMBOARD.elastic_modulus_pa / 2.6
    beam, load = cantilever([sheet], force)
    assert beam.eif == pytest.approx(e * b * t**3 / 12)
    assert beam.eic == pytest.approx(e * t * b**3 / 12)
    assert beam.gj == pytest.approx(g * b * t**3 / 3)
    assert beam.ea == pytest.approx(e * b * t)
    assert beam.mass_per_length == pytest.approx(FOAMBOARD.density_kg_m3 * b * t)
    flex = np.linalg.inv(element_stiffness(beam, length, False, False)[6:, 6:])
    assert flex[3, 3] == pytest.approx(length / beam.gj)
    assert flex[2, 2] == pytest.approx(length**3 / (3 * beam.eif))
    assert flex[1, 1] == pytest.approx(length**3 / (3 * beam.eic))
    # Bending in the flap direction: sigma = M c / I at the root, M = F L.
    assert load.layer == "sheet" and load.span_station_m == 0
    assert load.bending_stress_pa == pytest.approx(force * length * (t / 2) / (b * t**3 / 12), rel=1e-4)
    # Bending in the chord direction uses the chordwise inertia and the sheet edge.
    _, chordwise = cantilever([sheet], force, along=1)
    assert chordwise.bending_stress_pa == pytest.approx(force * length * (b / 2) / (t * b**3 / 12), rel=1e-4)
    # An off-axis flap force twists the open section: tau = T t / J plus the 1.5 V / A shear.
    d = .02
    _, twisted = cantilever([sheet], force, offset=d)
    assert twisted.shear_stress_pa == pytest.approx(1.5 * force / (b * t) + force * d * t / (b * t**3 / 3), rel=1e-3)


def test_closed_shell_uses_bredt_torsion():
    shell = Layer.shell(LW_PLA, .0006, .12, .014, 0.)
    beam = Beam("shell", "a", "b", .2, np.eye(3), layers=[shell])
    enclosed, perimeter = .68 * .12 * .014, 2.1 * .12
    g = LW_PLA.elastic_modulus_pa / 2.6
    assert beam.gj == pytest.approx(4 * enclosed**2 * g * .0006 / perimeter)
    assert beam.eif == pytest.approx(LW_PLA.elastic_modulus_pa * .045 * .0006 * .12 * .014**2)
    assert beam.mass_per_length == pytest.approx(LW_PLA.density_kg_m3 * 2.1 * .12 * .0006)
    assert beam.gauge == pytest.approx(4 * .007)
    force, d = .3, .02
    _, load = cantilever([shell], force, offset=d)
    assert load.shear_stress_pa == pytest.approx(
        2 * force / shell.area + force * d / (2 * enclosed * .0006), rel=1e-3)


def test_chord_bending_is_about_the_stiffness_weighted_centroid():
    # Two equal balsa strips, 20 mm ahead of and 80 mm behind the member line. The section bends
    # about the point midway between them, not about the member line.
    w, h, ahead, behind, length, force = .006, .004, .02, .08, .2, .4
    strips = [Layer.plate("le_strip", BALSA, w, h, -ahead), Layer.plate("te_strip", BALSA, w, h, behind)]
    beam, load = cantilever(strips, force, along=1)
    e, area, half = BALSA.elastic_modulus_pa, w * h, (ahead + behind) / 2
    inertia = 2 * (h * w**3 / 12 + area * half**2)
    assert beam.chord_axis == pytest.approx((behind - ahead) / 2)
    assert beam.eic == pytest.approx(e * inertia)
    assert load.bending_stress_pa == pytest.approx(force * length * (half + w / 2) / inertia, rel=1e-4)
    # A stiffer strip pulls the centroid toward itself.
    stiff = Beam("bar", "a", "b", length, np.eye(3), layers=[
        Layer.plate("le_strip", SPRUCE, w, h, -ahead), Layer.plate("te_strip", BALSA, w, h, behind)])
    es = SPRUCE.elastic_modulus_pa
    assert stiff.chord_axis == pytest.approx((e * behind - es * ahead) / (e + es))


@pytest.mark.parametrize("weak_sheet", [False, True])
def test_layers_share_strain_and_the_most_strained_governs(weak_sheet):
    cs = compute_cross_section("solid_rect", .004, .006)
    foam = replace(FOAMBOARD, yield_strength_pa=1e6) if weak_sheet else FOAMBOARD
    sheet = Layer.plate("sheet", foam, .1, .005, 0.)
    beam = Beam("bar", "a", "b", .2, np.eye(3), cs, SPRUCE, False, layers=[sheet])
    assert [layer.name for layer in beam.layers] == ["spar", "sheet"]
    es, ef = SPRUCE.elastic_modulus_pa, foam.elastic_modulus_pa
    stiffness = es * cs.iyy_area_m4 + ef * .1 * .005**3 / 12
    assert beam.eif == pytest.approx(stiffness)
    curvature = 1.5  # 1/m, the same in both layers
    force = curvature * stiffness / .2
    _, load = cantilever([sheet], force, cs=cs, material=SPRUCE)
    spar_stress, sheet_stress = es * curvature * .003, ef * curvature * .0025
    spar_ratio, sheet_ratio = spar_stress / SPRUCE.yield_strength_pa, sheet_stress / foam.yield_strength_pa
    # The stiffer layer carries far more stress, but the weaker material is the more highly
    # stressed relative to its strength only when its yield is low enough.
    assert spar_stress > 10 * sheet_stress
    assert (sheet_ratio > spar_ratio) == weak_sheet
    name, stress, ratio = ("sheet", sheet_stress, sheet_ratio) if weak_sheet else ("spar", spar_stress, spar_ratio)
    assert load.layer == name
    assert load.bending_stress_pa == pytest.approx(stress, rel=2e-3)
    assert load.stress_ratio == pytest.approx(ratio, rel=2e-3)
    assert (load.failure_mode == "bending") == (ratio >= 1)


def test_sheet_fails_before_the_spar_and_the_event_names_it(monkeypatch):
    d = design_from_yaml(starter_for(2, "foamboard"))
    base = simulate_flight(d, validation=validate_design(d), max_time=.05)
    assert base.peak_stress_ratio < 1 and not base.structural_failure
    monkeypatch.setitem(STOCK_MATERIALS, "foamboard", replace(STOCK_MATERIALS["foamboard"], yield_strength_pa=1e5))
    val = validate_design(d)
    assert val.valid
    result = simulate_flight(d, validation=val, max_time=.05)
    event = next(e for e in result.events if e["type"] == "structural_failure")
    assert event["layer"] == "sheet" and event["failure_mode"] in ("bending", "bond")


def sparless(wing=False):
    """The starter as a raw file mapping with its tailplane spar-less, or with the wing, tailplane
    and fin all bare foamboard sheets and only the fuselage left as a member."""
    raw = yaml.safe_load(starter_for(2, "foamboard" if wing else None))
    paths = {"tailplane": ["tail_left", "rear", "tail_right"], "wing": ["main_left", "center", "main_right"],
             "fin": ["rear", "fin_top"]}
    for name in (paths if wing else ["tailplane"]):
        del raw["members"][name]
        surface = next(s for s in raw["surfaces"].values() if s.get("spar") == name)
        del surface["spar"]
        surface["path"] = paths[name]
    if wing:
        raw["stock"] = {"spine": raw["stock"]["spine"]}
    return raw


@pytest.mark.parametrize("wing", [False, True])
def test_sparless_design_loads_validates_flies_and_meshes(wing):
    d = design_from_yaml(yaml.safe_dump(sparless(wing)))
    # The file is in the station frame: x aft, z up. The model holds body axes.
    assert d.points_m["rear"][0] == pytest.approx(-1.032) and d.points_m["main_left"][2] == pytest.approx(-.031)
    val = validate_design(d)
    assert val.valid, val.errors
    frame = val.structural_model.frame
    beam = frame.beams["segment:h_stab:0"]
    assert beam.member == "h_stab" and beam.surface == "h_stab" and beam.cs is None
    assert [layer.name for layer in beam.layers] == (["sheet"] if wing else ["le_strip", "te_strip"])
    assert not any(key.startswith("segment:tailplane") for key in frame.beams)
    assert set(d.members) == ({"fuselage"} if wing else {"fuselage", "wing", "fin"})
    flight = simulate_flight(d, validation=val, max_time=15)
    assert flight.termination == "ground_contact" and flight.x_land_m > 5
    mesh = _extract_mesh_from_sim_or_design(d, None)
    assert len(mesh["panels"]) == 5 and len(flight.geometry_mesh["panels"]) == 5
    assert len(mesh["booms"]) == len(val.structural_model.booms) == 3


def test_sparless_surface_adds_no_spar_mass_and_skips_the_spar_checks():
    with_spar = validate_design(design_from_yaml(starter_for(2)))
    raw = sparless()
    bare = validate_design(design_from_yaml(yaml.safe_dump(raw)))
    spar_mass = stock_material("balsa").density_kg_m3 * .003 * .0022 * .16
    assert with_spar.component_masses["segment:tailplane:0"] - bare.component_masses["segment:h_stab:0"] == (
        pytest.approx(spar_mass, rel=.02))
    # No spar means no spar_height check: a surface thinner than any spar still validates.
    raw["sections"]["tail_root"]["chord_m"] = raw["sections"]["tail_tip"]["chord_m"] = .03
    assert validate_design(design_from_yaml(yaml.safe_dump(raw))).valid


@pytest.mark.parametrize("case,expected", [
    ("both", "exactly one"), ("neither", "exactly one"), ("collision", "shares its name"),
    ("uncovered", "stations must exactly cover"), ("shortpath", "at least 2"),
    ("nothing", "at least one member"), ("point", "unknown point"),
])
def test_sparless_schema_errors(case, expected):
    d = fixture()
    panel = d["surfaces"]["right_panel"]
    if case == "both":
        panel["path"] = ["upper_right", "lower_right"]
    if case == "neither":
        del panel["spar"]
    if case == "collision":
        del d["surfaces"]["right_panel"]
        d["surfaces"]["right_post"] = {k: v for k, v in panel.items() if k != "spar"} | {
            "path": ["upper_right", "lower_right"]}
    if case == "uncovered":
        del panel["spar"]
        panel["path"] = ["upper_right", "lower_right", "foot"]
    if case == "shortpath":
        del panel["spar"]
        panel["path"] = ["upper_right"]
    if case == "nothing":
        d["members"] = {}
    if case == "point":
        del panel["spar"]
        panel["path"] = ["upper_right", "nowhere"]
        panel["stations"] = {"upper_right": "corner", "nowhere": "corner"}
    with pytest.raises(ValueError, match=expected):
        GliderDesignV2.model_validate(d)


def test_reference_member_may_name_a_sparless_surface():
    raw = sparless()
    raw["reference_member"] = "h_stab"
    val = validate_design(design_from_yaml(yaml.safe_dump(raw)))
    assert val.valid, val.errors
    assert val.structural_model.frame.reference == "h_stab"
    # A design with no members at all is accepted while a spar-less surface exists.
    only = fixture()
    panel = only["surfaces"]["right_panel"]
    only.update(members={}, stock={}, bodies={}, masses={}, joints={}, reference_member="right_panel")
    only["surfaces"] = {"right_panel": {"path": ["upper_right", "lower_right"], "stations": panel["stations"],
                                        "structure": panel["structure"]}}
    assert GliderDesignV2.model_validate(only).paths() == {"right_panel": ["upper_right", "lower_right"]}


def test_seam_and_bond_join_a_sparless_surface_to_members_and_breaking_it_detaches_it():
    data = fixture()
    del data["members"]["right_post"]
    panel = data["surfaces"]["right_panel"]
    data["surfaces"]["right_panel"] = {"path": ["upper_right", "lower_right"], "stations": panel["stations"],
                                       "structure": panel["structure"]}
    d, v = checked(data)
    model = v.structural_model
    key = "segment:right_panel:0"
    assert model.frame.beams[key].member == "right_panel" and ("right_panel", "0") in model.surface_sides
    assert d.joints["upper_right"].seam == ("upper_wing", "right_panel")
    first = _collect_cascade_detachments(d, model, "joint:upper_right", set())
    assert first == ["joint:upper_right"]
    assert key in _collect_cascade_detachments(d, model, "joint:lower_right", set(first))
    loads = evaluate_structural_loads(
        model, {("lower_wing", "1"): (np.array([[-.3, .52, 0.]]), np.array([[0., 0., -1.]]))},
        [0, 0, -1 / v.mass_kg])
    assert loads.loads[key].layer in ("le_strip", "te_strip")
    # A seam whose chord ends no longer match still fails when the surface is spar-less.
    data["sections"]["mismatch"] = {**data["sections"]["corner"], "incidence_deg": 1}
    data["surfaces"]["right_panel"]["stations"]["upper_right"] = "mismatch"
    assert "chord endpoints" in str(validate_design(GliderDesignV2.model_validate(data)).errors)

def test_two_foamboard_layers_are_a_full_double_laminate():
    """Two layers are two full 5 mm sheets: twice the sheet mass and thickness, so eight times the
    sheet's flap stiffness. Every section must be thick enough to hold the laminate."""
    def wing(layers, surface="main_wing"):
        raw = yaml.safe_load(starter_for(2, "foamboard"))
        raw["surfaces"][surface]["structure"]["foam_layers"] = layers
        d = design_from_yaml(yaml.safe_dump(raw))
        return d, validate_design(d)

    (d, one), (_, two) = wing(1), wing(2)
    assert one.valid and two.valid, two.errors
    key = "segment:wing:0"
    a = next(l for l in one.structural_model.frame.beams[key].layers if l.name == "sheet")
    b = next(l for l in two.structural_model.frame.beams[key].layers if l.name == "sheet")
    assert b.area == pytest.approx(2 * a.area)
    assert b.i_flap == pytest.approx(8 * a.i_flap)
    assert b.c_flap == pytest.approx(2 * a.c_flap)
    # One more 5 mm layer of 115 kg/m3 board over the wing: two panels, tip chord 0.11 m, root 0.14 m.
    half_span = float(np.linalg.norm(np.array(d.points_m["main_right"]) - np.array(d.points_m["center"])))
    sheet_kg = 115 * 0.005 * 2 * half_span * (0.11 + 0.14) / 2
    assert two.mass_kg - one.mass_kg == pytest.approx(sheet_kg, rel=5e-3)
    # The tailplane's NACA 0009 is 7.2 mm at the root, too thin for 10 mm of board.
    _, thin = wing(2, "h_stab")
    assert not thin.valid
    assert any("thinner than the 10.0 mm of 2 foamboard layers" in e for e in thin.errors)
