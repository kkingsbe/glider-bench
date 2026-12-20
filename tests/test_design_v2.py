"""Versioned graph, physical model and benchmark boundaries."""
import json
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
from soarsim.frame import Beam, element_stiffness, PAD_COMPLIANCE_FACTOR
from soarsim.materials import SPRUCE
from soarsim.schema import (
    GliderDesign, GliderDesignV2, design_from_yaml, design_to_yaml, flip_frame_point, load_design,
)
from soarsim.sim import _collect_cascade_detachments, simulate_flight
from soarsim.structure import (
    compute_active_mass_properties, compute_cross_section, evaluate_structural_loads, validate_design,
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
    result = validate_design(GliderDesignV2.model_validate(d))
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
    assert bare.component_masses[cid] == pytest.approx(.18 * .004**2 * SPRUCE.density_kg_m3)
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
    d.stock["main"].height_m = d.stock["main"].width_m = .0025
    val = validate_design(d)
    assert val.valid
    result = simulate_flight(d, validation=val, max_time=.08)
    event = next(e for e in result.events if e["type"] == "structural_failure")
    assert event["component"] == "joint:center" and event["failure_mode"] == "bond"
    assert {"segment:wing:0", "segment:wing:1", "mass:nose_trim"} <= set(event["detached"])
    assert "segment:tailplane:0" not in result.detached_components
    assert result.termination == "time_limit" and result.flight_time_s > event["t"]


@pytest.mark.parametrize("dt", [.005, .001])
def test_over_limit_at_release_breaks_at_release(dt):
    d = design_from_yaml(starter_for(2))
    d.stock["main"].material = "balsa"
    d.stock["main"].height_m = d.stock["main"].width_m = .0025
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
