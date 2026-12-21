"""Tests of the design v2 aerodynamics cross-validation (`gliderbench.cross_validate_v2`).

One plate design (`reference_chuck_v2`) and one NACA design (`reference_built_up_v2`) go through the whole analysis. The bands
below are loose on purpose and come from the measured results in `docs/PHYSICS_VALIDATION_V2.md`:

* Whole-aircraft `CL_alpha`, simulator over VLM, measured -14 % to +29 % for these two (the simulator's polars are viscous, the
  VLM's section slope is 2 pi), so the band is 0.65 to 1.45.
* The same after scaling the VLM by the operating section slope over 2 pi, measured +2 % to +18 %, so the band is 0.80 to 1.30.
* Main wing alone against its scaled VLM, measured +5 % to +10 %, so the band is 0.85 to 1.15.
* Neutral point difference, measured up to 0.25 mean chords, so the band is 0.40.
* The simulator's reduction factor (Weissinger lifting surface, at least 8 strips per panel) against the VLM's, measured +1.4 % to +2.2 % for
  main wings and tailplanes and +6.7 % to +7.9 % for fins, so the bands are 6 % and 10 %. It is below Prandtl's `1 / (1 + 2 / AR)` everywhere,
  measured -4.7 % to -21 %.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from gliderbench import cross_validate_v2 as cv

ROOT = Path(__file__).resolve().parents[1]
PLATE = ("reference_chuck_v2", "examples/reference_chuck_v2.yaml", "chuck")
NACA = ("reference_built_up_v2", "examples/reference_built_up_v2.yaml", "built_up")
MISSING = ("no_such_design_v2", "examples/no_such_design_v2.yaml", "chuck")


@pytest.fixture(scope="module")
def results(tmp_path_factory: pytest.TempPathFactory) -> dict:
    out = tmp_path_factory.mktemp("xval") / "report.md"
    res = cv.run_cross_validation_v2(out, root=ROOT, designs=[PLATE, NACA, MISSING], include_integrator=False)
    assert out.read_text(encoding="utf-8") == res["markdown"]
    return res


def test_both_designs_analysed_and_missing_file_skipped(results: dict) -> None:
    assert set(results["designs"]) == {PLATE[0], NACA[0]}
    assert [p for p, _ in results["skipped"]] == [MISSING[1]]


def test_report_has_no_row_for_a_missing_file(results: dict) -> None:
    md = results["markdown"]
    for line in md.splitlines():
        if line.startswith("|"):
            assert MISSING[0] not in line and "no_such_design" not in line
    assert MISSING[1] in md  # named once, in the list of what was not tabulated
    assert md.count("no_such_design") == 1


def test_report_prints_its_thresholds(results: dict) -> None:
    md = results["markdown"]
    assert f"{cv.CL_ALPHA_TOL * 100:.0f} %" in md
    assert f"{cv.NEUTRAL_POINT_TOL_MAC:g} mean chords" in md
    assert f"{cv.GEOMETRY_TOL_MM:g} mm" in md
    assert "\r" not in md


def test_every_threshold_table_ends_in_a_generated_sentence(results: dict) -> None:
    md = results["markdown"]
    for key, rows in results["exceedances"].items():
        assert isinstance(rows, list)
    assert md.count("No row exceeds") + md.count("Rows over") >= 9


@pytest.mark.parametrize("label", [PLATE[0], NACA[0]])
def test_geometry_agrees_with_structural_model(results: dict, label: str) -> None:
    g = results["designs"][label]["geometry"]
    assert g["panels"] >= 5 and not g["missing_surfaces"]
    assert g["max_mm"] < cv.GEOMETRY_TOL_MM
    assert g["chord_mm"] < cv.GEOMETRY_TOL_MM
    # AeroSandbox's own reconstruction of the edges, which tests the incidence sign and the twist axis.
    assert g["asb_le_mm"] < cv.GEOMETRY_TOL_MM and g["asb_te_mm"] < cv.GEOMETRY_TOL_MM
    assert g["asb_up_deg"] < 1.0


@pytest.mark.parametrize("label", [PLATE[0], NACA[0]])
def test_vlm_is_converged(results: dict, label: str) -> None:
    assert results["designs"][label]["vlm"]["convergence_CL_alpha"] < cv.VLM_CONVERGENCE_TOL


@pytest.mark.parametrize("label", [PLATE[0], NACA[0]])
def test_signs_agree(results: dict, label: str) -> None:
    r = results["designs"][label]
    for e in r["speeds"]:
        s, v = e["sim"], r["vlm"]["all"]
        assert s["CL_alpha"] > 0 and v["CL_alpha"] > 0
        assert s["Cm_alpha"] < 0 and v["Cm_alpha"] < 0
        assert cv.sign_agrees(s["Cl_beta"], v["Cl_beta"]) and s["Cl_beta"] < 0
        assert cv.sign_agrees(s["Cn_beta"], v["Cn_beta"]) and s["Cn_beta"] > 0
        assert cv.sign_agrees(s["CY_beta"], v["CY_beta"]) and s["CY_beta"] < 0
    ss = r["single_surface"]
    assert ss["tail"]["aft_of_cg_m"] > 0
    assert ss["tail"]["sim"]["Cm_alpha"] < 0 and ss["tail"]["vlm"]["Cm_alpha"] < 0
    assert ss["fin"]["sim"]["Cn_beta"] > 0 and ss["fin"]["vlm"]["Cn_beta"] > 0
    assert ss["fin"]["sim"]["CY_beta"] < 0 and ss["fin"]["vlm"]["CY_beta"] < 0


@pytest.mark.parametrize("label", [PLATE[0], NACA[0]])
def test_slopes_agree_within_loose_bands(results: dict, label: str) -> None:
    r = results["designs"][label]
    for e in r["speeds"]:
        raw = e["sim"]["CL_alpha"] / r["vlm"]["all"]["CL_alpha"]
        assert 0.65 < raw < 1.45
        assert 0.80 < 1.0 + e["cl_alpha_ratio_scaled"] < 1.30
        assert 0.85 < 1.0 + e["wing_alone"]["sim_vs_scaled"] < 1.15
        assert abs(e["np_diff_mac"]) < 0.40
        # Fuselage and pod forces are a small part of the simulator's slopes.
        assert abs(e["sim"]["CL_alpha"] / e["sim_surfaces"]["CL_alpha"] - 1.0) < 0.02


@pytest.mark.parametrize("label", [PLATE[0], NACA[0]])
def test_lifting_surface_follows_the_vlm_and_is_below_prandtl(results: dict, label: str) -> None:
    for role, s in results["designs"][label]["single_surface"].items():
        assert abs(s["ll_sim"] / s["ll_vlm"] - 1.0) < (0.10 if role == "fin" else 0.06)
        assert s["ll_sim"] < s["ll_prandtl"]
        # The slope is about the operating section slope times the reduction factor.
        assert abs(s["section_slope"] * s["ll_sim"] / s["sim_local"] - 1.0) < 0.08


def test_validator_margin_matches_the_simulators_own_slopes(results: dict) -> None:
    for r in results["designs"].values():
        e = next(x for x in r["speeds"] if x["validator_speed"])
        assert abs(e["margin_sim"] - r["validator"]["static_margin_mac"]) < 0.02


def test_induced_drag_efficiencies_are_sane(results: dict) -> None:
    for r in results["designs"].values():
        for e in r["speeds"]:
            i = e["induced"]
            assert 0.6 < i["e_vlm"] < 1.4
            assert 0.5 < i["e_sim_induced"] < 1.5


def test_conventions_are_consistent(results: dict) -> None:
    for r in results["designs"].values():
        c = r["conventions"]
        assert c["sim_replication_max_abs_diff"] < 1e-9
        assert c["vlm_moment_recompute"]["max_rel_diff"] < 1e-6
        assert c["cg_difference_mm"] < 1e-3


def test_integrator_on_the_plate_design() -> None:
    from soarsim.aero import AeroModel
    from soarsim.airfoils import validate_airfoil
    from soarsim.schema import design_from_yaml
    from soarsim.structure import validate_design

    text = (ROOT / PLATE[1]).read_text(encoding="utf-8")
    design = design_from_yaml(text, require_frame=True)
    val = validate_design(design, airfoil_validator=validate_airfoil, allowed_construction=PLATE[2])
    ig = cv.integrator_checks(design, val, AeroModel.from_design(design, val), dt_values=(0.005, 0.0025))
    assert ig["wind_is_zero"] and ig["calm_profile_is_zero"]
    assert ig["energy_drift"] < cv.ENERGY_DRIFT_TOL
    assert ig["landing_change"] < cv.LANDING_DT_TOL
    assert all(f["termination"] == "ground_contact" and not f["structural_failure"] for f in ig["flights"])


def test_analytic_helpers() -> None:
    assert cv.prandtl(1e9) == pytest.approx(2.0 * math.pi, rel=1e-6)
    assert cv.helmbold(1e9, 5.0) == pytest.approx(5.0, rel=1e-6)
    assert cv.helmbold(6.0, 2.0 * math.pi) < cv.prandtl(6.0)  # the elliptic-wing formula is below Prandtl's at moderate AR
    assert cv.sign_agrees(0.3, 0.1) and not cv.sign_agrees(0.3, -0.1) and cv.sign_agrees(1e-6, -1e-6)


def test_raw_surface_geometry_follows_the_readme_rule() -> None:
    import yaml

    raw = yaml.safe_load((ROOT / PLATE[1]).read_text(encoding="utf-8"))
    wing = next(s for s in cv.raw_surfaces(raw) if s.name == "main_wing")
    i = math.radians(-1.5)
    # The centre station: spar point (0.065, 0, 0), chord 0.075, spar at 30 %, incidence -1.5 deg, upper face up.
    assert wing.le[1][0] == pytest.approx(0.065 - 0.3 * 0.075 * math.cos(i), abs=1e-9)
    assert wing.te[1][0] == pytest.approx(0.065 + 0.7 * 0.075 * math.cos(i), abs=1e-9)
    assert wing.le[1][2] == pytest.approx(0.3 * 0.075 * math.sin(i), abs=1e-9)
    assert wing.up[1][2] > 0.99
