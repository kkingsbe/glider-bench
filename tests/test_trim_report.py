"""The launch trim `soarsim validate` reports for design v2."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from gliderbench.workspace import starter_for
from soarsim.aero import AeroModel
from soarsim.cli import app
from soarsim.materials import AIR_DENSITY_KG_M3
from soarsim.schema import design_from_yaml
from soarsim.stability import GRAVITY_MPS2, trim_report
from soarsim.structure import validate_design

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "examples" / "reference_built_up_v2.yaml"


def _trim(raw: dict):
    design = design_from_yaml(yaml.safe_dump(raw))
    validation = validate_design(design)
    assert validation.valid, validation.errors
    model = AeroModel.from_design(design, validation)
    return trim_report(design, validation, model), model, validation


def test_trim_is_a_stable_zero_of_the_flight_models_pitching_moment() -> None:
    trim, model, validation = _trim(yaml.safe_load(REFERENCE.read_text(encoding="utf-8")))
    at = lambda alpha: model.evaluate_uniform(trim.airspeed_mps, alpha)
    assert abs(at(trim.alpha_deg).Cm) < 0.01
    assert at(trim.alpha_deg - 1.0).Cm > 0.0 > at(trim.alpha_deg + 1.0).Cm
    q_s = 0.5 * AIR_DENSITY_KG_M3 * trim.airspeed_mps**2 * model.ref_area_m2
    expected = q_s * at(trim.alpha_deg).CL / (validation.mass_kg * GRAVITY_MPS2)
    assert trim.lift_over_weight == pytest.approx(expected, rel=0.05)


def test_lowering_the_tailplane_raises_the_trim_lift() -> None:
    raw = yaml.safe_load(REFERENCE.read_text(encoding="utf-8"))
    before = _trim(raw)[0].lift_over_weight
    for section in ("tail_root", "tail_tip"):
        raw["sections"][section]["incidence_deg"] -= 0.5
    assert _trim(raw)[0].lift_over_weight > before + 0.3


@pytest.mark.parametrize("version", [1, 2])
def test_validate_prints_trim_for_v2_only(tmp_path: Path, version: int) -> None:
    path = tmp_path / "design.yaml"
    path.write_text(starter_for(version), encoding="utf-8")
    result = CliRunner().invoke(app, ["validate", str(path)])
    assert result.exit_code == 0, result.output
    assert ("Trim     : at launch speed" in result.output) == (version == 2)
    assert "static margin" in result.output
