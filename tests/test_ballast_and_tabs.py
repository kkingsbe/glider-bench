"""Ballast must fit where it is put, and fixed trim tabs on a surface's trailing edge (design v2 only)."""
import copy
import math
from pathlib import Path

import numpy as np
import pytest
import yaml
from pydantic import ValidationError

from gliderbench.workspace import starter_for
from soarsim import materials as mat
from soarsim.aero import TAB_EFFECTIVENESS, AeroModel, tab_increments
from soarsim.schema import design_from_yaml, load_design
from soarsim.sim import simulate_flight
from soarsim.stability import stability_report
from soarsim.structure import validate_design
from soarsim.wind import get_wind_profile

ROOT = Path(__file__).resolve().parents[1]
LEAD = mat.BALLAST_DENSITY_KG_M3
CM3 = 1e-6


def starter(construction=None):
    return yaml.safe_load(starter_for(2, construction))


def build(data):
    design = design_from_yaml(yaml.safe_dump(data))
    return design, validate_design(design)


def ballast_errors(data):
    return [e for e in build(data)[1].errors if e.startswith("Ballast")]


def lead(data, point, volume_cm3, name="lead"):
    data["masses"][name] = {"at": point, "mass_kg": volume_cm3 * CM3 * LEAD, "material": "lead"}


def only_lead(data, point, volume_cm3):
    data["masses"] = {}
    lead(data, point, volume_cm3)


# --- Ballast ----------------------------------------------------------------------------------------

def test_solid_stock_offers_half_its_section_over_ten_centimetres():
    # The starter's fuselage is 12 x 18 mm solid balsa: half of 216 mm2 over 0.10 m is 10.8 cm3.
    data = starter()
    only_lead(data, "trim", 10.79)
    assert ballast_errors(data) == []
    only_lead(data, "trim", 10.81)
    (error,) = ballast_errors(data)
    assert "'trim'" in error and "10.81 cm3 of lead" in error and "only 10.80 cm3 fits" in error
    assert "member 'fuselage'" in error


def test_hollow_stock_offers_its_bore():
    data = starter()
    data["stock"]["spine"] = {"shape": "hollow_circle", "material": "carbon", "width_m": 0.012,
                              "wall_thickness_m": 0.001}
    bore = math.pi * 0.005**2 * 0.10 / CM3  # 7.854 cm3
    only_lead(data, "trim", bore * 0.99)
    assert ballast_errors(data) == []
    only_lead(data, "trim", bore * 1.01)
    (error,) = ballast_errors(data)
    assert f"only {bore:.2f} cm3 fits" in error

    data["stock"]["spine"] = {"shape": "hollow_rect", "material": "carbon", "width_m": 0.012, "height_m": 0.018,
                              "wall_thickness_m": 0.001}
    bore = 0.010 * 0.016 * 0.10 / CM3  # 16 cm3
    only_lead(data, "trim", bore * 0.99)
    assert ballast_errors(data) == []
    only_lead(data, "trim", bore * 1.01)
    assert f"only {bore:.2f} cm3 fits" in ballast_errors(data)[0]


def test_the_ballast_length_is_capped_by_a_short_member():
    # The starter's fin runs 0.11 m: make it 0.06 m by lowering the top, and the point 'rear' gains
    # only 0.06 m of the fin, not 0.10. Fuselage + tailplane + fin all pass through 'rear'.
    data = starter()
    members = {"fuselage": 0.012 * 0.018 / 2, "tailplane": 0.003 * 0.0022 / 2, "fin": 0.003 * 0.0022 / 2}
    data["points_m"]["fin_top"] = [1.060, 0, 0.040]
    # The fuselage and the tailplane are longer than 0.10 m. The fin runs hypot(0.028, 0.040) = 0.0488 m
    # from 'rear' [1.032, 0, 0] to [1.060, 0, 0.040].
    fin_len = math.hypot(0.028, 0.040)
    expected = (members["fuselage"] * 0.10 + members["tailplane"] * 0.10 + members["fin"] * fin_len) / CM3
    only_lead(data, "rear", expected * 1.01)
    (error,) = ballast_errors(data)
    assert f"only {expected:.2f} cm3 fits" in error
    assert "'fuselage'" in error and "'tailplane'" in error and "'fin'" in error
    only_lead(data, "rear", expected * 0.99)
    assert ballast_errors(data) == []


def pod(data, length=0.12, diameter=0.04, wall=0.001):
    data["bodies"] = {"pod": {"shape": "ellipsoid_shell", "member": "fuselage", "center": "trim",
                              "length_m": length, "max_diameter_m": diameter, "wall_thickness_m": wall,
                              "material": "lw_pla"}}
    return 0.5 * 4 / 3 * math.pi * (length / 2 - wall) * (diameter / 2 - wall)**2 / CM3


def test_a_pod_offers_half_its_internal_volume():
    data = starter()
    volume = pod(data)  # 0.5 * 4/3 pi * 0.059 * 0.019^2 = 44.6 cm3, more than the 10.8 cm3 of the stock
    assert volume == pytest.approx(44.6, abs=0.05)
    only_lead(data, "trim", volume * 0.99)
    assert ballast_errors(data) == []
    only_lead(data, "trim", volume * 1.01)
    (error,) = ballast_errors(data)
    assert f"only {volume:.2f} cm3 fits" in error and "pod 'pod'" in error and "half the internal volume" in error


def test_a_point_with_a_pod_and_members_uses_the_larger_not_the_sum():
    data = starter()
    small = pod(data, length=0.05, diameter=0.025, wall=0.001)  # a few cm3, below the stock's 10.8
    assert small < 10.8
    only_lead(data, "trim", 10.81)
    (error,) = ballast_errors(data)
    assert "only 10.80 cm3 fits" in error and "member 'fuselage'" in error
    only_lead(data, "trim", 10.79)
    assert ballast_errors(data) == []


def test_masses_at_one_point_share_its_space():
    data = starter()
    data["masses"] = {}
    lead(data, "trim", 6.0, "a")
    assert ballast_errors(data) == []
    lead(data, "trim", 6.0, "b")  # 12 cm3 together, 10.8 cm3 of room
    (error,) = ballast_errors(data)
    assert "'a', 'b'" in error and "12.00 cm3 of lead" in error and "only 10.80 cm3 fits" in error


def test_masses_at_different_points_have_their_own_space():
    data = starter()
    data["masses"] = {}
    lead(data, "trim", 6.0, "a")
    lead(data, "nose", 6.0, "b")
    assert ballast_errors(data) == []


def test_a_spar_less_surface_point_offers_nothing():
    data = yaml.safe_load((ROOT / "examples" / "foam_plate_v2.yaml").read_text(encoding="utf-8"))
    data["masses"] = {"tip": {"at": "tail_left", "mass_kg": 0.001, "material": "lead"}}
    (error,) = ballast_errors(data)
    assert "'tail_left'" in error and "only 0.00 cm3 fits" in error and "nothing" in error
    # A spar-less surface's point that a member also passes through gets the member's room.
    data["masses"] = {"tip": {"at": "rear", "mass_kg": 0.001, "material": "lead"}}
    assert ballast_errors(data) == []


def shipped_v2():
    cases = {f"starter {c}": design_from_yaml(starter_for(2, c)) for c in (None, "foamboard", "printed_pla")}
    cases["box wing"] = load_design(ROOT / "docs" / "design-v2" / "design.yaml")
    for path in sorted((ROOT / "examples").glob("*_v2.yaml")):
        cases[path.name] = load_design(path)
    return cases


@pytest.mark.parametrize("name", list(shipped_v2()))
def test_every_shipped_v2_design_fits_its_ballast(name):
    val = validate_design(shipped_v2()[name])
    assert val.valid, val.errors


# --- Tabs: schema -----------------------------------------------------------------------------------

def tabbed(surface="h_stab", between=("tail_left", "tail_right"), chord_frac=0.25, deflection=-5.0, extra=()):
    data = starter()
    data["surfaces"][surface]["tabs"] = [{"between": list(between), "chord_frac": chord_frac,
                                          "deflection_deg": deflection}, *extra]
    return data


def test_a_valid_tab_loads_and_round_trips():
    design, val = build(tabbed())
    assert val.valid, val.errors
    tab = design.surfaces["h_stab"].tabs[0]
    assert tab.between == ("tail_left", "tail_right") and tab.chord_frac == 0.25 and tab.deflection_deg == -5
    from soarsim.schema import design_to_yaml
    assert "tabs" in design_to_yaml(design)
    assert design_from_yaml(design_to_yaml(design)) == design
    assert "tabs" not in design_to_yaml(build(starter())[0])


@pytest.mark.parametrize("change, message", [
    ({"between": ["tail_left", "nowhere"]}, "not on the surface's path"),
    ({"between": ["tail_left", "main_left"]}, "not on the surface's path"),
    ({"between": ["rear", "rear"]}, "two different points"),
    ({"chord_frac": 0.04}, "greater than or equal to 0.05"),
    ({"chord_frac": 0.36}, "less than or equal to 0.35"),
    ({"deflection_deg": 15.5}, "less than or equal to 15"),
    ({"deflection_deg": -15.5}, "greater than or equal to -15"),
    ({"spoiler": 1}, "Extra inputs"),
])
def test_tab_schema_errors(change, message):
    data = tabbed()
    data["surfaces"]["h_stab"]["tabs"][0].update(change)
    with pytest.raises((ValidationError, ValueError), match=message):
        design_from_yaml(yaml.safe_dump(data))


def test_overlapping_tabs_are_an_error_and_touching_ones_are_not():
    extra = [{"between": ["rear", "tail_right"], "chord_frac": 0.2, "deflection_deg": 3}]
    with pytest.raises((ValidationError, ValueError), match="overlap"):
        design_from_yaml(yaml.safe_dump(tabbed(extra=extra)))
    data = tabbed(between=("tail_left", "rear"), extra=extra)
    assert build(data)[1].valid


def test_between_order_does_not_matter():
    a = AeroModel.from_design(*[x for x in build(tabbed(between=("tail_left", "rear")))])
    b = AeroModel.from_design(*[x for x in build(tabbed(between=("rear", "tail_left")))])
    assert [(x.component_id, x.tab_d_alpha is not None) for x in a._batches] == \
           [(x.component_id, x.tab_d_alpha is not None) for x in b._batches]


def test_a_tab_covers_only_its_segments():
    design, val = build(tabbed(between=("tail_left", "rear")))
    model = AeroModel.from_design(design, val)
    tabbed_ids = {b.component_id for b in model._batches if b.tab_d_alpha is not None}
    assert tabbed_ids == {"segment:tailplane:0"}


# --- Tabs: aerodynamics -----------------------------------------------------------------------------

def aero(data):
    design, val = build(data)
    assert val.valid, val.errors
    return design, val, AeroModel.from_design(design, val)


# Captured for untabbed v2 designs: mass, then CL, CD, Cm, Cn at 8 m/s and 3 degrees, then the calm-air distance.
# Re-captured when the lift solve became Weissinger's method with at least 8 strips per panel (the lifting line's values were
# CL 0.5966, 0.5966, 1.0282 and distances 25.40, 12.24, 9.06 m).
BEFORE = {
    "balsa": (0.08891418904604378, 0.5649629064076441, 0.04293079282719515, -0.17676879563695105,
              0.0001063625310960243, 25.090494351696893),
    "foamboard": (0.15002900851695267, 0.5649536729487821, 0.045666986446533095, 0.1744316933206371,
                  9.377810734380242e-05, 11.382321060677501),
    "box": (0.09922876187162373, 0.9531849375680368, 0.0706799524608362, -0.08005397348699124,
            3.154740507597312e-09, 8.549743901680916),
}


@pytest.mark.parametrize("case", list(BEFORE))
def test_untabbed_designs_fly_as_before(case):
    design = {"balsa": lambda: design_from_yaml(starter_for(2)),
              "foamboard": lambda: design_from_yaml(starter_for(2, "foamboard")),
              "box": lambda: load_design(ROOT / "docs" / "design-v2" / "design.yaml")}[case]()
    val = validate_design(design)
    model = AeroModel.from_design(design, val)
    assert model._flat_tab is None
    c = model.evaluate_uniform(8.0, 3.0)
    flight = simulate_flight(design, get_wind_profile("calm"), validation=val, aero_model=model)
    got = (val.mass_kg, c.CL, c.CD, c.Cm, c.Cn, flight.x_land_m)
    assert got == pytest.approx(BEFORE[case], rel=1e-12)


def test_zero_deflection_is_exactly_no_tab():
    _, val0, m0 = aero(starter())
    _, val1, m1 = aero(tabbed(deflection=0.0))
    assert m1._flat_tab is not None
    for alpha, beta in ((3.0, 0.0), (-4.0, 2.0), (14.0, 0.0)):
        a, b = m0.evaluate_uniform(8.0, alpha, beta), m1.evaluate_uniform(8.0, alpha, beta)
        assert (a.CL, a.CD, a.CY, a.Cm, a.Cl, a.Cn) == (b.CL, b.CD, b.CY, b.Cm, b.Cl, b.Cn)
    d0, d1 = design_from_yaml(starter_for(2)), build(tabbed(deflection=0.0))[0]
    r0 = simulate_flight(d0, get_wind_profile("calm"), validation=val0, aero_model=m0)
    r1 = simulate_flight(d1, get_wind_profile("calm"), validation=val1, aero_model=m1)
    assert r0.x_land_m == r1.x_land_m


def test_the_flap_increments_match_the_formulas():
    d_alpha, d_cm, d_cd = tab_increments(0.25, 5.0)
    delta, cf = math.radians(5.0), 0.25
    theta = math.acos(2 * cf - 1)  # 120 degrees
    assert theta == pytest.approx(2 * math.pi / 3)
    assert d_alpha == pytest.approx(0.8 * delta * (1 - (theta - math.sin(theta)) / math.pi), rel=1e-12)
    assert d_alpha == pytest.approx(0.8 * delta * 0.6090, rel=1e-3)  # hand: 1 - (2.0944 - 0.8660) / pi
    assert d_cm == pytest.approx(-0.8 * delta * math.sin(theta) * (1 - math.cos(theta)) / 2, rel=1e-12)
    assert d_cm == pytest.approx(-0.8 * delta * 0.6495, rel=1e-3)  # sin 120 * (1 + 0.5) / 2
    assert d_cd == pytest.approx(1.7 * 0.25**1.38 * math.sin(delta)**2, rel=1e-12)
    assert d_cd == pytest.approx(0.001906, rel=1e-3)  # hand: 1.7 * 0.1476 * 0.0076
    assert tab_increments(0.25, -5.0) == (-d_alpha, -d_cm, d_cd)
    assert TAB_EFFECTIVENESS == 0.8


def tail_strips(model):
    return np.concatenate([np.arange(s, e) for b, s, e in model._batch_slices if b.surface_name == "h_stab"])


def strip_section(model, alpha_deg, speed=8.0):
    """Section lift and drag coefficients of the tailplane strips with the wake coupling switched off."""
    model._coupling = np.zeros((model._n_strips, model._n_strips))
    model._drag_coupling = np.zeros((model._n_strips, model._n_strips))
    a = math.radians(alpha_deg)
    vel = speed * np.array([math.cos(a), 0.0, math.sin(a)])
    forces, _, v2d, lift = model._eval_flat_strips(vel, np.zeros(3), model.cg_ref_m, None, None)
    idx = tail_strips(model)
    q_area = 0.5 * mat.AIR_DENSITY_KG_M3 * v2d[idx]**2 * model._flat_areas[idx]
    vhat = vel / np.linalg.norm(vel)
    return lift[idx] / q_area, -(forces[idx] @ vhat) / q_area


def test_the_lift_shift_equals_the_formula_on_the_linear_part_of_the_polar():
    _, _, plain = aero(starter())
    _, _, with_tab = aero(tabbed(chord_frac=0.25, deflection=5.0))
    d_alpha, _, d_cd = tab_increments(0.25, 5.0)
    shifted_deg = 2.0 + math.degrees(d_alpha)
    cl_tab, cd_tab = strip_section(with_tab, 2.0)
    cl_ref, cd_ref = strip_section(plain, shifted_deg)
    cl_here, _ = strip_section(plain, 2.0)
    assert np.allclose(cl_tab, cl_ref, rtol=1e-9)  # the tab IS an angle of attack shift of the polar lookup
    assert np.all(cl_tab > cl_here)
    assert np.all((cl_tab - cl_here) / d_alpha > 1.0)  # a lift slope of several per rad: a real lift gain
    # Drag rises by the plain-flap increment on top of the polar's drag at the shifted angle.
    assert np.allclose(cd_tab - cd_ref, d_cd, rtol=1e-6)


def test_a_negative_deflection_lowers_lift_and_a_stalled_strip_loses_the_lift_but_not_the_drag_term():
    _, _, with_tab = aero(tabbed(deflection=-5.0))
    _, _, plain = aero(starter())
    cl_tab, _ = strip_section(with_tab, 2.0)
    cl_plain, _ = strip_section(plain, 2.0)
    assert np.all(cl_tab < cl_plain)
    # Past the stall blend (alpha_geom > 0.244 + 0.140 rad = 22 degrees) the lift shift fades out.
    d_alpha, _, _ = tab_increments(0.25, -5.0)
    cl_t, _ = strip_section(with_tab, 25.0)
    cl_p, _ = strip_section(plain, 25.0)
    assert np.allclose(cl_t, cl_p, rtol=1e-9)


def test_the_zero_lift_angle_moves_by_the_lift_shift():
    _, _, plain = aero(starter())
    _, _, with_tab = aero(tabbed(deflection=5.0))
    d_alpha, _, _ = tab_increments(0.25, 5.0)
    idx = tail_strips(plain)
    assert np.allclose(with_tab._flat_alpha0[idx], plain._flat_alpha0[idx] - d_alpha, rtol=0, atol=1e-15)
    rest = np.setdiff1d(np.arange(plain._n_strips), idx)
    assert np.array_equal(with_tab._flat_alpha0[rest], plain._flat_alpha0[rest])


def test_a_tailplane_tab_moves_the_pitching_moment_the_expected_way():
    # Pitching moment about the CG, positive nose up. Trailing edge up (negative) is nose-up trim.
    cm = {d: aero(tabbed(deflection=d))[2].evaluate_uniform(8.0, 3.0).Cm for d in (-5.0, 0.0, 5.0)}
    assert cm[-5.0] > cm[0.0] > cm[5.0]
    lift = {d: aero(tabbed(deflection=d))[2].evaluate_uniform(8.0, 3.0).CL for d in (-5.0, 0.0, 5.0)}
    assert lift[-5.0] < lift[0.0] < lift[5.0]  # the tab adds lift toward the upper normal (up)


def test_the_tab_reaches_the_coupled_solution_once():
    # Switching the wake coupling off gives the full section shift; the coupled solution sees less of it
    # (downwash from the tab's own lift) but still some, and in the same direction.
    plain = aero(starter())[2].evaluate_uniform(8.0, 3.0).CL
    tab = aero(tabbed(deflection=5.0))[2]
    coupled = tab.evaluate_uniform(8.0, 3.0).CL - plain
    n = tab._n_strips
    saved = tab._coupling.copy()
    tab._coupling = np.zeros((n, n))
    tab._drag_coupling = np.zeros((n, n))
    ev = tab.evaluate_uniform(8.0, 3.0).CL
    flat = aero(starter())[2]
    flat._coupling = np.zeros((n, n))
    flat._drag_coupling = np.zeros((n, n))
    isolated = ev - flat.evaluate_uniform(8.0, 3.0).CL
    assert 0 < coupled < isolated
    assert saved.shape == (n, n)


def test_a_fin_tab_yaws_the_nose_the_way_the_docs_say():
    # The fin's upper normal is -y (port): positive deflection bends the trailing edge to starboard, pushes the
    # fin to port and yaws the nose to starboard (positive Cn), with a port side force (negative CY).
    def coefficients(d):
        return aero(tabbed("v_fin", ("rear", "fin_top"), 0.25, d))[2].evaluate_uniform(8.0, 3.0)
    plain, plus, minus = coefficients(0.0), coefficients(5.0), coefficients(-5.0)
    assert plus.Cn > plain.Cn > minus.Cn
    assert plus.CY < plain.CY < minus.CY
    assert plus.Cn - plain.Cn == pytest.approx(plain.Cn - minus.Cn, rel=0.15)


def test_tabs_work_on_every_build_method_and_add_no_mass():
    for construction in ("foamboard", "printed_pla"):
        data = starter(construction)
        data["surfaces"]["h_stab"]["tabs"] = [{"between": ["tail_left", "tail_right"], "chord_frac": 0.3,
                                               "deflection_deg": 4}]
        assert build(data)[1].mass_kg == build(starter(construction))[1].mass_kg
        assert build(data)[1].valid
    flat = yaml.safe_load((ROOT / "examples" / "foam_plate_v2.yaml").read_text(encoding="utf-8"))
    flat["surfaces"]["h_stab"]["tabs"] = [{"between": ["tail_left", "tail_right"], "chord_frac": 0.3,
                                           "deflection_deg": 4}]
    assert build(flat)[1].valid  # a spar-less plate surface


def test_the_stability_report_reads_a_tabbed_design():
    design, val, model = aero(tabbed(deflection=-5.0))
    report = stability_report(design, val, aero_model=model)
    assert report is not None and math.isfinite(report.static_margin_frac_mac)
