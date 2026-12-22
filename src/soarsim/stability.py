"""Layout and static-stability summary of a validated design.

Everything here is computed in the FRD body frame the simulator works in (+x forward) and
converted for display by the caller. Distances "aft" are therefore differences in -x.

- `layout_report` is geometry only: where each surface sits, the main wing's mean aerodynamic
  chord (MAC), and the CG as a fraction of it. The main wing is the largest mostly horizontal
  surface together with any that continue its span from an end, so a wing drawn as two halves
  reports the same numbers as one drawn in one piece.
- `stability_report` asks the flight aerodynamic model for lift and pitching moment at a few
  angles of attack and reads the neutral point and static margin off their slope. It reads yaw
  ("weathercock") stability the same way, from the yawing moment at a small sideslip each way.
- `trim_report` finds the angle of attack at which the pitching moment vanishes at the launch
  speed, and the lift there as a multiple of the weight.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np

from soarsim.materials import AIR_DENSITY_KG_M3
from soarsim.schema import Design
from soarsim.structure import StructuralModel, ValidationResult

GRAVITY_MPS2 = 9.80665
# Lift coefficient assumed for the cruise the stability numbers are quoted at.
REFERENCE_CRUISE_CL = 0.6
MIN_REFERENCE_SPEED_MPS = 3.0
# Angles of attack (deg) spanning the attached-flow range the slope is fitted over.
STABILITY_ALPHAS_DEG = (0.0, 2.0, 4.0)
# Sideslip (deg) either side of zero, and the angle of attack it is applied at, for yaw stability.
YAW_SIDESLIP_DEG = 2.0
YAW_ALPHA_DEG = 2.0
# Angles of attack (deg) searched for the launch trim, inside the attached-flow range.
TRIM_ALPHAS_DEG = tuple(0.5 * k for k in range(-20, 25))


@dataclass(frozen=True)
class SurfaceLayout:
    """Where one lifting surface sits, in body-frame metres."""

    name: str
    root_le_m: tuple[float, float, float]
    root_te_m: tuple[float, float, float]
    # Fore-aft extent over every station: the most forward leading edge and most aft trailing
    # edge (body x). A v2 surface has no root, so these are what its report quotes.
    le_front_x_m: float
    te_aft_x_m: float
    area_m2: float
    is_main: bool


@dataclass(frozen=True)
class LayoutReport:
    """Geometry summary: fore-aft extent, surface positions, and the CG on the main wing's MAC."""

    nose_x_m: float  # most forward body x of the airframe
    tail_x_m: float  # most aft body x of the airframe
    surfaces: list[SurfaceLayout]
    main_surface: Optional[str]  # the largest surface of the main wing
    main_surfaces: tuple[str, ...]  # every surface of the main wing, the largest first
    mac_m: float
    mac_le_x_m: float  # body x of the MAC's leading edge
    cg_x_m: float
    cg_frac_mac: Optional[float]  # CG distance aft of the MAC leading edge, as a fraction of MAC


@dataclass(frozen=True)
class StabilityReport:
    """Pitch and yaw static stability from the flight aerodynamic model."""

    airspeed_mps: float
    cl_alpha_per_rad: float
    cm_alpha_per_rad: float
    static_margin_frac_mac: float  # positive: neutral point aft of the CG (stable)
    neutral_point_x_m: float  # body x
    neutral_point_frac_mac: Optional[float]
    # Yawing-moment slope with sideslip. Positive: the nose turns into the relative wind (stable).
    cn_beta_per_rad: float

    @property
    def pitch_stable(self) -> bool:
        return self.static_margin_frac_mac > 0.0

    @property
    def yaw_stable(self) -> bool:
        return self.cn_beta_per_rad > 0.0


@dataclass(frozen=True)
class TrimReport:
    """Pitch trim at the launch speed, from the flight aerodynamic model."""

    airspeed_mps: float
    # Angle of attack the glider settles toward at this speed, None if there is no stable one in range.
    alpha_deg: Optional[float]
    lift_over_weight: Optional[float]


def _is_mostly_horizontal(le_pts: np.ndarray) -> bool:
    span_vec = le_pts[-1] - le_pts[0]
    return abs(float(span_vec[1])) >= abs(float(span_vec[2]))


def _panel_integrals(le_pts: np.ndarray, chords: np.ndarray) -> tuple[float, float, float]:
    """Return (area, integral of chord^2, integral of chord * LE x) over one surface side.

    Chord and leading-edge x vary linearly along each panel, so the integrals are exact.
    """
    area = c_sq = c_x = 0.0
    for k in range(len(chords) - 1):
        length = float(np.linalg.norm((le_pts[k + 1] - le_pts[k])[1:3]))
        c0, c1 = float(chords[k]), float(chords[k + 1])
        x0, x1 = float(le_pts[k][0]), float(le_pts[k + 1][0])
        area += length * 0.5 * (c0 + c1)
        c_sq += length * (c0 * c0 + c0 * c1 + c1 * c1) / 3.0
        c_x += length * (2.0 * c0 * x0 + c0 * x1 + c1 * x0 + 2.0 * c1 * x1) / 6.0
    return area, c_sq, c_x


def _wing_surfaces(model: StructuralModel, main: str, horizontal: dict[str, bool]) -> tuple[str, ...]:
    """The main surface and every mostly horizontal surface that continues its span from a shared end point.

    Only design v2 can draw one wing as several surfaces. A surface that starts at the same point but folds back
    over the wing (a joined wing, the top of a C-wing) is a different wing."""
    if model.frame is None:
        return (main,)
    paths: dict[str, list[tuple[str, str]]] = {}
    for beam in model.frame.beams.values():
        if beam.surface is not None:
            paths.setdefault(beam.surface, []).append((beam.start, beam.end))

    def outward(name: str) -> dict[str, float]:
        """Which way (sign of y) the surface leaves each of its two end points."""
        y = {point: float(model.frame.points[point][1]) for edge in paths[name] for point in edge}
        first, last = paths[name][0], paths[name][-1]
        return {first[0]: np.sign(y[first[1]] - y[first[0]]), last[1]: np.sign(y[last[0]] - y[last[1]])}

    wing = [main]
    for name in wing:  # grows while it is walked
        ends = outward(name)
        for other in sorted(paths):
            if other not in wing and horizontal.get(other) and any(
                    ends[p] * way < 0 for p, way in outward(other).items() if p in ends):
                wing.append(other)
    return tuple(wing)


def layout_report(validation: ValidationResult) -> Optional[LayoutReport]:
    """Summarize where the surfaces and the CG sit. Returns None if the design did not assemble."""
    model: Optional[StructuralModel] = validation.structural_model
    if model is None or not model.surface_sides:
        return None

    by_surface: dict[str, list] = {}
    for (name, _side), side_model in model.surface_sides.items():
        by_surface.setdefault(name, []).append(side_model)

    totals: dict[str, tuple[float, float, float]] = {}
    horizontal: dict[str, bool] = {}
    for name, sides in by_surface.items():
        area = c_sq = c_x = 0.0
        for side_model in sides:
            a, sq, cx = _panel_integrals(side_model.station_le_m, side_model.station_chords_m)
            area, c_sq, c_x = area + a, c_sq + sq, c_x + cx
        totals[name] = (area, c_sq, c_x)
        horizontal[name] = _is_mostly_horizontal(sides[0].station_le_m)

    # The main wing is the largest mostly-horizontal surface: the same choice the aerodynamic
    # model makes for its reference area. A design with none falls back to the largest surface.
    candidates = [n for n in totals if horizontal[n]] or list(totals)
    main = max(candidates, key=lambda n: totals[n][0]) if candidates else None
    wing: tuple[str, ...] = () if main is None else (main,)
    if main is not None and horizontal[main]:
        wing = _wing_surfaces(model, main, horizontal)

    mac = mac_le_x = 0.0
    cg_frac: Optional[float] = None
    cg_x = float(validation.cg_m[0])
    if main is not None and totals[main][0] > 1e-9:
        area, c_sq, c_x = (sum(totals[name][k] for name in wing) for k in range(3))
        mac = c_sq / area
        mac_le_x = c_x / area
        if mac > 1e-9:
            cg_frac = (mac_le_x - cg_x) / mac

    surfaces = []
    for name, sides in by_surface.items():
        first = sides[0]
        surfaces.append(
            SurfaceLayout(
                name=name,
                root_le_m=tuple(float(v) for v in first.station_le_m[0]),  # type: ignore[arg-type]
                root_te_m=tuple(float(v) for v in first.station_te_m[0]),  # type: ignore[arg-type]
                le_front_x_m=max(float(np.max(np.asarray(side.station_le_m)[:, 0])) for side in sides),
                te_aft_x_m=min(float(np.min(np.asarray(side.station_te_m)[:, 0])) for side in sides),
                area_m2=totals[name][0],
                is_main=name in wing,
            )
        )

    xs = [float(v[0]) for v in validation.bounding_vertices] or [cg_x]
    return LayoutReport(
        nose_x_m=max(xs),
        tail_x_m=min(xs),
        surfaces=surfaces,
        main_surface=main,
        main_surfaces=wing,
        mac_m=mac,
        mac_le_x_m=mac_le_x,
        cg_x_m=cg_x,
        cg_frac_mac=cg_frac,
    )


def reference_cruise_speed(design: Design, mass_kg: float, ref_area_m2: float) -> float:
    """Airspeed at which the glider carries its weight at ``REFERENCE_CRUISE_CL``.

    Clamped between a floor and the declared launch speed, so the stability numbers are quoted
    at a speed the glider actually flies at.
    """
    speed = math.sqrt(
        2.0 * mass_kg * GRAVITY_MPS2 / (AIR_DENSITY_KG_M3 * max(ref_area_m2, 1e-6) * REFERENCE_CRUISE_CL)
    )
    upper = max(float(design.launch.speed_mps), MIN_REFERENCE_SPEED_MPS)
    return min(max(speed, MIN_REFERENCE_SPEED_MPS), upper)


def _wing_reference(aero_model, layout: Optional[LayoutReport]) -> tuple[float, float, float]:
    """Area, span and chord the reported speed and coefficients refer to: the whole main wing, however it is drawn.

    The flight model normalizes by its own single reference surface, which cancels out of every force it
    computes but not out of a printed coefficient. A wing in one piece keeps the model's own values."""
    if layout is None or len(layout.main_surfaces) < 2:
        return aero_model.ref_area_m2, aero_model.ref_span_m, aero_model.ref_mac_m
    strips = [batch for name in layout.main_surfaces for batch in aero_model._batches_by_surface[name]]
    y = np.concatenate([batch.centers_b[:, 1] for batch in strips])
    area = sum(float(np.sum(batch.areas)) for batch in strips)
    return area, max(0.1, float(np.ptp(y))), sum(float(np.sum(b.chords * b.areas)) for b in strips) / area


def trim_report(design: Design, validation: ValidationResult, aero_model: object = None) -> Optional[TrimReport]:
    """Angle of attack of zero pitching moment at the launch speed, and lift over weight there.

    Only a stable crossing counts (nose-up moment below it, nose-down above). With more than one,
    the one nearest zero angle of attack is reported. Uniform still air, no pitch rate, no gravity
    component: the balance the glider is pulled toward just after release, not a flight path.
    Returns None when the design did not assemble.
    """
    if validation.structural_model is None or validation.mass_kg <= 0.0:
        return None
    if aero_model is None:
        from soarsim.aero import AeroModel

        aero_model = AeroModel.from_design(design, validation)
    speed = float(design.launch.speed_mps)
    coeffs = [aero_model.evaluate_uniform(speed, alpha) for alpha in TRIM_ALPHAS_DEG]
    crossings = []
    for k in range(len(coeffs) - 1):
        cm0, cm1 = coeffs[k].Cm, coeffs[k + 1].Cm
        if cm0 > 0.0 >= cm1:
            frac = cm0 / (cm0 - cm1)
            alpha = TRIM_ALPHAS_DEG[k] + frac * (TRIM_ALPHAS_DEG[k + 1] - TRIM_ALPHAS_DEG[k])
            crossings.append((alpha, coeffs[k].CL + frac * (coeffs[k + 1].CL - coeffs[k].CL)))
    if not crossings:
        return TrimReport(speed, None, None)
    alpha, cl = min(crossings, key=lambda c: abs(c[0]))
    lift = 0.5 * AIR_DENSITY_KG_M3 * speed**2 * aero_model.ref_area_m2 * cl
    return TrimReport(speed, float(alpha), float(lift / (validation.mass_kg * GRAVITY_MPS2)))


def stability_report(
    design: Design,
    validation: ValidationResult,
    layout: Optional[LayoutReport] = None,
    aero_model: object = None,
) -> Optional[StabilityReport]:
    """Neutral point and static margin about the CG, from the flight aerodynamic model.

    Lift and pitching-moment coefficients are evaluated at ``STABILITY_ALPHAS_DEG`` and fitted
    with straight lines. The static margin is ``-dCm/dCL``: the distance from the CG aft to the
    neutral point, as a fraction of the main wing's MAC. Yaw stability is the yawing-moment
    slope across ``+/-YAW_SIDESLIP_DEG``. Returns None when the design did not assemble or
    generates no usable lift slope.
    """
    if validation.structural_model is None:
        return None
    if aero_model is None:
        from soarsim.aero import AeroModel

        aero_model = AeroModel.from_design(design, validation)
    if layout is None:
        layout = layout_report(validation)

    wing_area, wing_span, wing_chord = _wing_reference(aero_model, layout)
    speed = reference_cruise_speed(design, validation.mass_kg, wing_area)
    area_ratio = aero_model.ref_area_m2 / wing_area
    alphas = np.radians(np.array(STABILITY_ALPHAS_DEG, dtype=float))
    cl = np.empty_like(alphas)
    cm = np.empty_like(alphas)
    for i, alpha_deg in enumerate(STABILITY_ALPHAS_DEG):
        coeffs = aero_model.evaluate_uniform(speed, alpha_deg)
        cl[i], cm[i] = coeffs.CL, coeffs.Cm
    cl_alpha = float(np.polyfit(alphas, cl, 1)[0])
    cm_alpha = float(np.polyfit(alphas, cm, 1)[0])
    if not math.isfinite(cl_alpha) or not math.isfinite(cm_alpha) or abs(cl_alpha) < 1e-6:
        return None

    # The model's moment coefficient is normalized by its own reference chord, so work in metres
    # first and only then express the result on the geometric MAC.
    np_aft_of_cg_m = -(cm_alpha / cl_alpha) * aero_model.ref_mac_m
    cg_x = float(validation.cg_m[0])
    np_x = cg_x - np_aft_of_cg_m
    mac = layout.mac_m if layout is not None and layout.mac_m > 1e-9 else aero_model.ref_mac_m
    np_frac = (layout.mac_le_x_m - np_x) / mac if layout is not None and layout.mac_m > 1e-9 else None

    cn_plus = aero_model.evaluate_uniform(speed, YAW_ALPHA_DEG, YAW_SIDESLIP_DEG).Cn
    cn_minus = aero_model.evaluate_uniform(speed, YAW_ALPHA_DEG, -YAW_SIDESLIP_DEG).Cn
    cn_beta = float((cn_plus - cn_minus) / (2.0 * math.radians(YAW_SIDESLIP_DEG)))
    cn_beta *= area_ratio * (aero_model.ref_span_m / wing_span)
    return StabilityReport(
        airspeed_mps=speed,
        cl_alpha_per_rad=cl_alpha * area_ratio,
        cm_alpha_per_rad=cm_alpha * area_ratio * (aero_model.ref_mac_m / wing_chord),
        static_margin_frac_mac=np_aft_of_cg_m / mac,
        neutral_point_x_m=np_x,
        neutral_point_frac_mac=np_frac,
        cn_beta_per_rad=cn_beta,
    )
