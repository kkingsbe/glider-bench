"""The station design frame: loader conversion, the `frame` key, and the layout/stability readout."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from gliderbench.scoring import evaluate_design
from gliderbench.seeds import get_eval_seeds
from gliderbench.workspace import STARTER_DESIGN_YAML, provision_workspace, starter_for
from soarsim.cli import app as soarsim_app
from soarsim.schema import (
    BODY_FRAME,
    STATION_FRAME,
    design_from_yaml,
    design_to_yaml,
    flip_frame_point,
    load_design,
)
from soarsim.schema_docs import schema_markdown
from soarsim.sim import simulate_flight
from soarsim.stability import layout_report, stability_report
from soarsim.structure import validate_design
from soarsim.wind import get_wind_profile

_SURFACE_STRUCTURE = """
    structure:
      spar_material: spruce
      spar_shape: solid_rect
      spar_x_frac: 0.30
      spar_width_m: 0.004
      spar_height_m: 0.0035
"""


def _glider_yaml(frame_line: str, ballast_line: str = "position_frac: 0.02", ballast_kg: float = 0.04) -> str:
    """A plain tail-aft glider whose numbers read nose-to-tail with x increasing.

    That is correct in the station frame. Declared in the legacy body frame, the same numbers
    describe a glider that flies tail first.
    """
    return f"""{frame_line}
name: frame_probe
booms:
  - name: fuselage
    start: [0.0, 0.0, 0.0]
    end: [1.0, 0.0, 0.0]
    shape: hollow_circle
    material: carbon
    width_m: 0.008
    wall_thickness_m: 0.0006
    is_primary: true
surfaces:
  - name: wing
    parent: fuselage
    root_le: [0.25, 0.0, 0.0]
    incidence_deg: 2.0
    sections:
      - {{length_m: 0.0, chord_m: 0.14, airfoil: {{naca4: "2410"}}}}
      - {{length_m: 0.50, dihedral_deg: 5.0, chord_m: 0.11, airfoil: {{naca4: "2410"}}}}{_SURFACE_STRUCTURE}
  - name: hstab
    parent: fuselage
    root_le: [0.90, 0.0, 0.0]
    sections:
      - {{length_m: 0.0, chord_m: 0.08, airfoil: {{naca4: "0009"}}}}
      - {{length_m: 0.18, chord_m: 0.06, airfoil: {{naca4: "0009"}}}}{_SURFACE_STRUCTURE}
  - name: fin
    parent: fuselage
    root_le: [0.90, 0.0, 0.0]
    symmetry: single
    sections:
      - {{length_m: 0.0, dihedral_deg: 90.0, chord_m: 0.09, airfoil: {{naca4: "0009"}}}}
      - {{length_m: 0.12, dihedral_deg: 90.0, chord_m: 0.06, airfoil: {{naca4: "0009"}}}}{_SURFACE_STRUCTURE}
ballast:
  - name: nose_weight
    mass_kg: {ballast_kg}
    parent: fuselage
    {ballast_line}
launch:
  elevation_deg: 5.0
  speed_mps: 9.0
"""


STATION_GLIDER = _glider_yaml("frame: station")


def _legacy_twin(station_yaml: str) -> str:
    """The same glider written the old way: no `frame` key, body-frame coordinates."""
    raw = yaml.safe_load(station_yaml)
    raw.pop("frame")
    for boom in raw["booms"]:
        boom["start"] = list(flip_frame_point(boom["start"]))
        boom["end"] = list(flip_frame_point(boom["end"]))
    for surface in raw["surfaces"]:
        if "root_le" in surface:
            surface["root_le"] = list(flip_frame_point(surface["root_le"]))
    for ballast in raw.get("ballast", []):
        if "x_m" in ballast:
            ballast["x_m"] = -ballast["x_m"]
    return yaml.safe_dump(raw, sort_keys=False)


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------


def test_station_file_converts_to_body_frame() -> None:
    design = design_from_yaml(STATION_GLIDER)
    assert design.frame == STATION_FRAME
    # x aft in the file becomes -x forward in the model; z up becomes -z down.
    assert design.booms[0].start == (0.0, 0.0, 0.0)
    assert design.booms[0].end == (-1.0, 0.0, 0.0)
    assert design.surfaces[0].root_le == (-0.25, 0.0, 0.0)


def test_flip_negates_x_and_z_and_is_its_own_inverse() -> None:
    assert flip_frame_point((0.3, 0.2, 0.1)) == (-0.3, 0.2, -0.1)
    assert flip_frame_point(flip_frame_point((0.3, 0.2, 0.1))) == (0.3, 0.2, 0.1)
    # A zero stays a plain zero, so dumped files never show -0.0.
    assert str(flip_frame_point((0.0, 0.0, 0.0))[0]) == "0.0"


def test_ballast_x_m_is_converted() -> None:
    station = design_from_yaml(_glider_yaml("frame: station", ballast_line="x_m: 0.05"))
    assert station.ballast[0].x_m == pytest.approx(-0.05)
    model = validate_design(station).structural_model
    assert model is not None
    # 0.05 m aft of the nose datum, on a boom that runs to body x = -1.0.
    assert model.ballasts[0].position_m[0] == pytest.approx(-0.05)


def test_ballast_range_error_is_quoted_in_the_file_frame() -> None:
    design = design_from_yaml(_glider_yaml("frame: station", ballast_line="x_m: 1.4"))
    errors = validate_design(design).errors
    assert any("x_m=1.4000" in e and "[0.0000, 1.0000]" in e for e in errors), errors


def test_file_without_frame_is_legacy_body_frame() -> None:
    design = design_from_yaml(_legacy_twin(STATION_GLIDER))
    assert design.frame == BODY_FRAME
    assert design.booms[0].end == (-1.0, 0.0, 0.0)


def test_require_frame_refuses_a_file_without_the_key() -> None:
    with pytest.raises(ValueError, match="frame: station"):
        design_from_yaml(_legacy_twin(STATION_GLIDER), require_frame=True)
    # An explicit legacy declaration is still accepted.
    explicit = "frame: body_frd\n" + _legacy_twin(STATION_GLIDER)
    assert design_from_yaml(explicit, require_frame=True).frame == BODY_FRAME


def test_unknown_frame_is_refused() -> None:
    with pytest.raises(ValueError, match="Unknown design frame"):
        design_from_yaml(STATION_GLIDER.replace("frame: station", "frame: sideways"))


def test_station_and_legacy_twins_are_the_same_glider() -> None:
    station = design_from_yaml(STATION_GLIDER)
    legacy = design_from_yaml(_legacy_twin(STATION_GLIDER))
    assert station.booms == legacy.booms
    assert station.surfaces == legacy.surfaces
    assert station.ballast == legacy.ballast

    res_s, res_l = validate_design(station), validate_design(legacy)
    assert res_s.valid and res_l.valid, (res_s.errors, res_l.errors)
    assert res_s.mass_kg == res_l.mass_kg
    assert res_s.cg_m == res_l.cg_m
    assert res_s.inertia_kg_m2 == res_l.inertia_kg_m2

    wind = get_wind_profile("calm")
    last_s = simulate_flight(station, wind, validation=res_s).telemetry[-1]
    last_l = simulate_flight(legacy, get_wind_profile("calm"), validation=res_l).telemetry[-1]
    assert last_s == last_l


def test_design_round_trips_through_yaml_in_its_own_frame() -> None:
    station = design_from_yaml(STATION_GLIDER)
    text = design_to_yaml(station)
    dumped = yaml.safe_load(text)
    assert dumped["frame"] == "station"
    assert dumped["booms"][0]["end"] == [1.0, 0.0, 0.0]
    assert dumped["surfaces"][0]["root_le"] == [0.25, 0.0, 0.0]
    assert design_from_yaml(text) == station

    legacy = design_from_yaml(_legacy_twin(STATION_GLIDER))
    assert yaml.safe_load(design_to_yaml(legacy))["booms"][0]["end"] == [-1.0, 0.0, 0.0]
    assert design_from_yaml(design_to_yaml(legacy)) == legacy


@pytest.mark.parametrize(
    "name", ["canard", "classic_balsa", "flying_wing", "foamboard_glider", "optimized_ceiling", "printed_lwpla_glider"]
)
def test_example_designs_declare_the_station_frame(name: str) -> None:
    design = load_design(Path("examples") / f"{name}.yaml", require_frame=True)
    assert design.frame == STATION_FRAME
    # Nose at the datum, fuselage running aft: forward of nothing in the body frame.
    assert design.booms[0].start[0] == 0.0
    assert design.booms[0].end[0] < 0.0


@pytest.mark.parametrize("starter", [STARTER_DESIGN_YAML, starter_for(1), starter_for(2)])
def test_starter_design_is_in_the_station_frame_and_valid(starter: str) -> None:
    design = design_from_yaml(starter, require_frame=True)
    assert design.frame == STATION_FRAME
    assert validate_design(design).valid


# ---------------------------------------------------------------------------
# Layout and stability
# ---------------------------------------------------------------------------


def test_layout_reports_positions_and_cg_on_the_mac() -> None:
    res = validate_design(design_from_yaml(STATION_GLIDER))
    layout = layout_report(res)
    assert layout is not None
    assert layout.main_surface == "wing"
    # Body frame: the nose is the most forward point, the tail the most aft.
    assert layout.nose_x_m > layout.tail_x_m
    wing = next(s for s in layout.surfaces if s.name == "wing")
    assert wing.is_main
    assert wing.root_le_m[0] == pytest.approx(-0.25)
    # The chord runs aft from the leading edge: 0.14 m at 2 deg incidence.
    assert wing.root_te_m[0] == pytest.approx(-0.25 - 0.14, abs=1e-3)
    # Linear taper 0.14 -> 0.11: MAC = (2/3) * (c0^2 + c0*c1 + c1^2) / (c0 + c1).
    assert layout.mac_m == pytest.approx((2.0 / 3.0) * (0.14**2 + 0.14 * 0.11 + 0.11**2) / 0.25, rel=1e-6)
    assert layout.mac_le_x_m == pytest.approx(-0.25)
    assert layout.cg_frac_mac == pytest.approx((layout.mac_le_x_m - res.cg_m[0]) / layout.mac_m)


def test_conventional_glider_is_stable_in_pitch_and_yaw() -> None:
    design = design_from_yaml(STATION_GLIDER)
    res = validate_design(design)
    stab = stability_report(design, res)
    assert stab is not None
    assert stab.pitch_stable and stab.static_margin_frac_mac > 0.05
    assert stab.yaw_stable
    # The neutral point lies aft of the CG, which is forward in the body frame.
    assert stab.neutral_point_x_m < res.cg_m[0]


def test_moving_ballast_moves_the_cg_not_the_neutral_point() -> None:
    forward = design_from_yaml(_glider_yaml("frame: station", ballast_line="position_frac: 0.02"))
    aft = design_from_yaml(_glider_yaml("frame: station", ballast_line="position_frac: 0.60"))
    res_f, res_a = validate_design(forward), validate_design(aft)
    stab_f, stab_a = stability_report(forward, res_f), stability_report(aft, res_a)
    assert stab_f is not None and stab_a is not None
    assert res_a.cg_m[0] < res_f.cg_m[0]  # ballast further aft, CG further aft
    assert stab_a.static_margin_frac_mac < stab_f.static_margin_frac_mac
    mac = layout_report(res_f).mac_m  # type: ignore[union-attr]
    assert abs(stab_a.neutral_point_x_m - stab_f.neutral_point_x_m) < 0.05 * mac
    # The static margin changes by the distance the CG moved, in MACs.
    cg_shift_mac = (res_f.cg_m[0] - res_a.cg_m[0]) / mac
    assert stab_f.static_margin_frac_mac - stab_a.static_margin_frac_mac == pytest.approx(cg_shift_mac, abs=0.05)


def test_tail_first_glider_is_flagged_unstable_in_yaw() -> None:
    """The blank-slate failure: nose-to-tail numbers read in the legacy frame fly tail first."""
    backwards = design_from_yaml(_glider_yaml("frame: body_frd"))
    res = validate_design(backwards)
    assert res.valid, res.errors
    stab = stability_report(backwards, res)
    assert stab is not None
    assert not stab.yaw_stable  # the fin leads the CG


# ---------------------------------------------------------------------------
# CLI and agent-facing documents
# ---------------------------------------------------------------------------


def test_cli_validate_reports_layout_and_stability_in_the_station_frame(tmp_path: Path) -> None:
    path = tmp_path / "design.yaml"
    path.write_text(STATION_GLIDER, encoding="utf-8")
    result = CliRunner().invoke(soarsim_app, ["validate", str(path)])
    assert result.exit_code == 0, result.output
    out = result.output
    assert "Frame    : station (x aft of the datum, y right, z up)" in out
    assert "nose at x=+0.0000 m, tail at x=+1.0000 m" in out
    assert "root LE x=+0.2500, root TE x=+0.3899 m" in out
    assert "(main wing)" in out
    assert "% MAC of 'wing'" in out
    assert "static margin +" in out and "(stable)" in out
    assert "Cn_beta +" in out
    # The CG is aft of the nose datum, so its x is positive in the station frame.
    cg_line = next(line for line in out.splitlines() if "CG=(" in line)
    assert "CG=(+0." in cg_line


def test_cli_refuses_a_design_without_a_frame_key(tmp_path: Path) -> None:
    path = tmp_path / "design.yaml"
    path.write_text(_legacy_twin(STATION_GLIDER), encoding="utf-8")
    runner = CliRunner()
    for command in (["validate", str(path)], ["submit", str(path), "--out", str(tmp_path / "s.json")]):
        result = runner.invoke(soarsim_app, command)
        assert result.exit_code == 1, result.output
        assert "frame: station" in result.output


def test_cli_flags_the_tail_first_glider(tmp_path: Path) -> None:
    path = tmp_path / "design.yaml"
    path.write_text(_glider_yaml("frame: body_frd"), encoding="utf-8")
    result = CliRunner().invoke(soarsim_app, ["validate", str(path)])
    assert "UNSTABLE: the side area acts ahead of the CG" in result.output


def test_schema_reference_asks_for_the_station_frame() -> None:
    doc = schema_markdown(1)
    assert "| `frame` | `station` | yes | required |" in doc
    assert "starts with `frame: station`" in doc
    assert "x is measured\n  **aft** from a datum you choose" in doc
    assert "`root_le` x + `chord_m`" in doc
    assert "+x forward" not in doc
    assert "body_frd" not in doc

    doc2 = schema_markdown(2)
    assert "| `frame` | `station` | no |" in doc2
    assert "`points_m` holds [x, y, z] in the station frame" in doc2
    assert "The local upper normal\n  is +x cross span" in doc2
    assert "+x forward" not in doc2 and "+z down" not in doc2 and "body axes" not in doc2


def test_workspace_asks_for_the_station_frame(tmp_path: Path) -> None:
    for version in (1, 2):
        ws = provision_workspace(
            tmp_path / f"ws{version}", ledger_dir=tmp_path / "ledgers", starting_design="blank",
            design_version=version,
        )
        readme = ws.readme_path.read_text(encoding="utf-8")
        assert "frame: station" in readme
        assert "the nose is at the smallest `x` and the tail at the largest" in readme
        assert "FRD" not in readme
        assert "+x forward" not in ws.prompt_text and "+z down" not in ws.prompt_text
        assert ("frame: station" in ws.prompt_text) if version == 1 else ("station frame" in ws.prompt_text)
        ledger = json.loads(ws.ledger_path.read_text(encoding="utf-8"))
        assert ledger["design_frame"] == "station" and ledger["design_version"] == version

        seeded = provision_workspace(
            tmp_path / f"seeded{version}", ledger_dir=tmp_path / "ledgers", design_version=version
        )
        text = seeded.design_path.read_text(encoding="utf-8")
        assert text.startswith("frame: station\n" if version == 1 else "schema_version: 2\nframe: station\n")


def test_scoring_records_the_frame_and_can_require_it(tmp_path: Path) -> None:
    seeds = get_eval_seeds(track="standard", split="val")[:1]
    station_path = tmp_path / "station.yaml"
    station_path.write_text(STATION_GLIDER, encoding="utf-8")
    legacy_path = tmp_path / "legacy.yaml"
    legacy_path.write_text(_legacy_twin(STATION_GLIDER), encoding="utf-8")

    card_s = evaluate_design(station_path, seeds=seeds, require_frame=True)
    card_l = evaluate_design(legacy_path, seeds=seeds)
    assert card_s.valid and card_l.valid
    assert card_s.design_frame == "station"
    assert card_l.design_frame == "body_frd"
    assert card_s.primary_score_m == card_l.primary_score_m

    refused = evaluate_design(legacy_path, seeds=seeds, require_frame=True)
    assert not refused.valid
    assert any("frame: station" in e for e in refused.validation_errors)


# ---------------------------------------------------------------------------
# Design v2 (member graph) in the station frame
# ---------------------------------------------------------------------------

BOX_WING = Path(__file__).resolve().parents[1] / "docs" / "design-v2" / "design.yaml"


def test_v2_file_is_read_in_the_station_frame() -> None:
    raw = yaml.safe_load(BOX_WING.read_text(encoding="utf-8"))
    design = load_design(BOX_WING, require_frame=True)
    assert design.frame == STATION_FRAME
    # The file puts the nose at x = 0 with the mast foot 0.42 m aft and the upper spar 0.18 m up.
    assert raw["points_m"]["upper_mid"] == [0.42, 0.0, 0.18]
    # The model holds FRD body-frame points: aft is -x and up is -z.
    assert design.points_m["upper_mid"] == pytest.approx((-0.42, 0.0, -0.18))
    assert design.points_m["nose"] == (0.0, 0.0, 0.0)


def test_v2_round_trips_in_the_station_frame() -> None:
    design = load_design(BOX_WING)
    dumped = yaml.safe_load(design_to_yaml(design))
    assert dumped["frame"] == "station"
    assert dumped["points_m"] == yaml.safe_load(BOX_WING.read_text(encoding="utf-8"))["points_m"]
    assert design_from_yaml(design_to_yaml(design)) == design


def test_v2_accepts_no_frame_key_and_refuses_another_frame() -> None:
    text = starter_for(2)
    without = text.replace("frame: station\n", "", 1)
    assert "frame:" not in without
    assert design_from_yaml(without, require_frame=True) == design_from_yaml(text)
    with pytest.raises(ValueError, match="frame"):
        design_from_yaml(text.replace("frame: station", "frame: body_frd", 1))


def test_v2_starter_flies_nose_first_with_upper_faces_up() -> None:
    design = design_from_yaml(starter_for(2))
    validation = validate_design(design)
    assert validation.valid, validation.errors
    layout = layout_report(validation)
    # Body frame: the nose is forward (+x) of the tail and the wing is ahead of the tailplane.
    assert layout.nose_x_m == pytest.approx(0.0) and layout.tail_x_m < -1.0
    by_name = {sf.name: sf for sf in layout.surfaces}
    assert by_name["main_wing"].le_front_x_m > by_name["h_stab"].le_front_x_m
    # The wing spar runs left to right, so its upper face points up (-z in the body frame).
    side = validation.structural_model.surface_sides["main_wing", "0"]
    assert side.spar_stations[0].normal_up[2] < -0.9
    stab = stability_report(design, validation, layout)
    assert stab.pitch_stable and stab.yaw_stable

    result = simulate_flight(design, get_wind_profile("calm"), validation=validation)
    assert result.x_land_m > 15.0


def test_v2_tail_first_glider_is_flagged() -> None:
    # The mistake the station frame exists to prevent: the same numbers read with x forward.
    raw = yaml.safe_load(starter_for(2))
    raw["points_m"] = {key: [-p[0], p[1], p[2]] for key, p in raw["points_m"].items()}
    design = design_from_yaml(yaml.safe_dump(raw))
    validation = validate_design(design)
    stab = stability_report(design, validation)
    assert stab is None or not (stab.pitch_stable and stab.yaw_stable)


def test_cli_validate_reports_a_v2_design_in_the_station_frame(tmp_path: Path) -> None:
    path = tmp_path / "design.yaml"
    path.write_text(starter_for(2), encoding="utf-8")
    result = CliRunner().invoke(soarsim_app, ["validate", str(path)])
    assert result.exit_code == 0, result.output
    out = result.output
    assert "Frame    : station (x aft of the datum, y right, z up)" in out
    assert "Layout   : nose at x=+0.0000 m, tail at x=+1.1020 m" in out
    assert "foremost LE x=" in out and "root LE" not in out
    assert "CG=(+0.39" in next(line for line in out.splitlines() if "CG=(" in line)
    assert "static margin" in out and "Cn_beta" in out
