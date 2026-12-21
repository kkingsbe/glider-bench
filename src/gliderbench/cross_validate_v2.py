"""Independent cross-validation of the design v2 aerodynamics.

For a design v2 glider the simulator does not use AeroSandbox. `AeroModel.from_design` builds its own
Weissinger lifting surface over every surface strip (`_build_influence`: bound vortex at the quarter chord,
flow condition at the three-quarter chord, induced drag from the trailing wake) and reads viscous section
polars (NeuralFoil for NACA sections, a fitted polar for plates). Nothing independent has checked that
solve. This module builds an AeroSandbox vortex-lattice model (VLM) of each design from the design file's
own points, sections and surfaces (never from the simulator's compiled structural model), compares the
simulator's stability derivatives, induced drag and static margin with it, checks the geometry the two
sides use against each other, and runs two integrator checks.

Run it with `python -m gliderbench.cross_validate_v2`. It writes `docs/PHYSICS_VALIDATION_V2.md`. Every
number and every statement of agreement in that file is computed in the run that writes it.

Frames. A v2 design file and AeroSandbox geometry both use x aft, y right, z up (the station frame). The
simulator's body frame is x forward, y right, z down. A point converts between them by (x, y, z) ->
(-x, y, -z), which is a half turn about y, so vectors and moments convert the same way.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import io
import math
import time
import warnings
from contextlib import redirect_stdout
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

import aerosandbox as asb
import numpy as np
import yaml

from soarsim.aero import AeroModel
from soarsim.airfoils import validate_airfoil
from soarsim.materials import AIR_DENSITY_KG_M3, AIR_KINEMATIC_VISCOSITY_M2_S, GRAVITY_MPS2
from soarsim.schema import design_from_yaml
from soarsim.sim import simulate_flight
from soarsim.stability import layout_report, stability_report
from soarsim.structure import validate_design
from soarsim.wind import WindField, get_wind_profile

# ---------------------------------------------------------------------------
# Designs, speeds and thresholds
# ---------------------------------------------------------------------------

# (label, path, class id). A file that is missing is skipped and listed, not tabulated.
DESIGNS: tuple[tuple[str, str, str], ...] = (
    ("reference_chuck_v2", "examples/reference_chuck_v2.yaml", "chuck"),
    ("reference_built_up_v2", "examples/reference_built_up_v2.yaml", "built_up"),
    ("reference_foamie_v2", "examples/reference_foamie_v2.yaml", "foamie"),
    ("reference_printed_v2", "examples/reference_printed_v2.yaml", "printed"),
    ("reference_open_v2", "examples/reference_open_v2.yaml", "open"),
    ("chuck_search_best", "calibration_out/v2/chuck/kept_01.yaml", "chuck"),
)

FIXED_SPEED_MPS = 8.0
DEFAULT_OUT = Path("docs") / "PHYSICS_VALIDATION_V2.md"

# Thresholds. Each row over one is listed under its table, and the values are printed in the report.
CL_ALPHA_TOL = 0.15            # relative: simulator against the VLM slope scaled by (section slope / 2 pi)
NEUTRAL_POINT_TOL_MAC = 0.05   # neutral point difference, in mean chords of the main wing
GEOMETRY_TOL_MM = 1.0          # leading and trailing edge points, independent against structural model
LANDING_DT_TOL = 0.02          # relative landing distance change between dt 0.005 and 0.00125
ENERGY_DRIFT_TOL = 1.0e-4      # relative specific-energy drift of the zero-aero flight
SPAN_EFFICIENCY_TOL = 0.25     # relative: simulator induced-only span efficiency against the VLM one
LL_REDUCTION_TOL = 0.06        # relative: simulator reduction factor against the VLM's, main wings and tailplanes
LL_REDUCTION_FIN_TOL = 0.10    # the same for fins, whose aspect ratio is about 1 to 3
VLM_CONVERGENCE_TOL = 0.01     # CL_alpha change when the spanwise resolution doubles
SIGN_FLOOR = 1.0e-4            # |derivative| below this is "zero" and has no sign to compare (per rad)

# Finite differences: angles in degrees. The slopes use 0 to 4 deg as the v1 report does.
ALPHA_LO_DEG = 0.0
ALPHA_HI_DEG = 4.0
BETA_DEG = 2.0
BETA_ALPHA_DEG = 2.0           # angle of attack the sideslip derivatives are taken at, as `stability_report` does

# VLM resolution: spanwise panels per pair of stations and chordwise panels per section.
VLM_SPAN_RES = 24
VLM_CHORD_RES = 4
VLM_SPEED_MPS = 10.0

DT_VALUES = (0.005, 0.0025, 0.00125)

_AXES_FLIP = np.array([-1.0, 1.0, -1.0])  # station frame <-> body frame, self-inverse


def _flip(p: Any) -> np.ndarray:
    return np.asarray(p, dtype=float) * _AXES_FLIP


# ---------------------------------------------------------------------------
# Independent geometry, from the design file's own fields
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RawFoil:
    kind: str  # "naca4" or "plate"
    digits: str = ""
    camber_frac: float = 0.0


@dataclass
class RawSurface:
    """One lifting surface as the design file states it, in the station frame."""

    name: str
    path: list[str]
    le: np.ndarray  # (N, 3) leading edge at each station
    te: np.ndarray
    chord: np.ndarray  # (N,)
    incidence_deg: np.ndarray  # (N,)
    foils: list[RawFoil]
    up: np.ndarray  # (N, 3) upper-face direction of the section at each station (README rule)
    spar_member: str | None = None

    @property
    def span_dir(self) -> np.ndarray:
        d = self.le[-1] - self.le[0]
        d = d.copy()
        d[0] = 0.0
        return d / max(float(np.linalg.norm(d)), 1e-12)


def _foil_of(section: dict[str, Any], surface: dict[str, Any]) -> RawFoil:
    af = section["airfoil"]
    if "naca4" in af:
        return RawFoil("naca4", digits=str(af["naca4"]))
    if af.get("name") == "plate":
        camber = float((surface.get("structure") or {}).get("plate_camber_frac", 0.0) or 0.0)
        return RawFoil("plate", camber_frac=camber)
    raise NotImplementedError(f"airfoil {af!r} is not handled by the independent model")


def raw_surfaces(raw: dict[str, Any]) -> list[RawSurface]:
    """Leading and trailing edges of every surface, built from `points_m`, `sections` and `surfaces`.

    The rule is the one in docs/design-v2/README.md ("From points to surfaces"): the span direction of a
    segment is its y-z projection normalised, an interior station uses the normalised sum of the two
    adjacent unit directions, the upper face at zero incidence is x_aft cross s, and
    `forward = -cos(i) x + sin(i) n`, `LE = P + f c forward`, `TE = P - (1 - f) c forward`.
    """
    points = {k: np.asarray(v, dtype=float) for k, v in raw["points_m"].items()}
    out: list[RawSurface] = []
    x_aft = np.array([1.0, 0.0, 0.0])
    for name, spec in raw["surfaces"].items():
        spar = spec.get("spar")
        path = list(raw["members"][spar]["path"]) if spar else list(spec["path"])
        sections = [raw["sections"][spec["stations"][p]] for p in path]
        pts = np.array([points[p] for p in path])
        seg = np.diff(pts, axis=0)
        seg[:, 0] = 0.0
        norm = np.linalg.norm(seg, axis=1)
        if np.any(norm < 1e-5):
            raise ValueError(f"surface {name!r} has a segment with no span in the y-z plane")
        seg = seg / norm[:, None]
        axes = np.vstack((seg[0], seg[1:] + seg[:-1], seg[-1]))
        axes = axes / np.linalg.norm(axes, axis=1)[:, None]
        n_up = np.cross(x_aft, axes)  # upper face at zero incidence
        inc = np.array([float(s["incidence_deg"]) for s in sections])
        chord = np.array([float(s["chord_m"]) for s in sections])
        frac = np.array([float(s["spar_x_frac"]) for s in sections])
        i_rad = np.deg2rad(inc)[:, None]
        forward = -np.cos(i_rad) * x_aft + np.sin(i_rad) * n_up
        le = pts + (frac * chord)[:, None] * forward
        te = pts - ((1.0 - frac) * chord)[:, None] * forward
        # The upper face after the incidence turn is perpendicular to the chord, in the plane of x and n.
        up = np.cos(i_rad) * n_up + np.sin(i_rad) * x_aft
        foils = [_foil_of(s, spec) for s in sections]
        out.append(RawSurface(name, path, le, te, chord, inc, foils, up, spar))
    return out


def _plate_airfoil(camber_frac: float) -> asb.Airfoil:
    """A thin section whose mean line is the circular arc of a plate: the VLM reads only the mean line."""
    s = np.linspace(0.0, np.pi, 61)
    x = 0.5 * (1.0 - np.cos(s))
    if camber_frac > 1e-9:
        radius = (0.25 + camber_frac**2) / (2.0 * camber_frac)
        yc = np.sqrt(np.maximum(radius**2 - (x - 0.5) ** 2, 0.0)) - (radius - camber_frac)
    else:
        yc = np.zeros_like(x)
    half = 0.004 * np.sqrt(x * (1.0 - x))
    upper = np.column_stack((x, yc + half))[::-1]
    lower = np.column_stack((x, yc - half))[1:]
    return asb.Airfoil(name=f"plate_{camber_frac:.4f}", coordinates=np.vstack((upper, lower)))


def _asb_airfoil(foil: RawFoil) -> asb.Airfoil:
    if foil.kind == "naca4":
        return asb.Airfoil(f"naca{foil.digits}")
    return _plate_airfoil(foil.camber_frac)


def _asb_wing(surf: RawSurface, twist_sign: float = 1.0) -> asb.Wing:
    xsecs = [
        asb.WingXSec(
            xyz_le=surf.le[i].tolist(),
            chord=float(surf.chord[i]),
            twist=float(twist_sign * surf.incidence_deg[i]),
            airfoil=_asb_airfoil(surf.foils[i]),
        )
        for i in range(len(surf.path))
    ]
    return asb.Wing(name=surf.name, symmetric=False, xsecs=xsecs)


def geometry_agreement_asb(surfaces: Sequence[RawSurface]) -> dict[str, float]:
    """How well AeroSandbox's own geometry reproduces the leading and trailing edges built above.

    `twist` is about the leading edge about an axis AeroSandbox derives from the quarter-chord line, so
    this is a real check on the incidence sign and axis, not a tautology. Returns the largest leading
    edge, trailing edge and upper-face direction differences (mm, mm, degrees).
    """
    le_err = te_err = up_err = 0.0
    for surf in surfaces:
        wing = _asb_wing(surf)
        le = np.array(wing.mesh_line(x_nondim=0.0, z_nondim=0.0, add_camber=False))
        te = np.array(wing.mesh_line(x_nondim=1.0, z_nondim=0.0, add_camber=False))
        le_err = max(le_err, float(np.max(np.linalg.norm(le - surf.le, axis=1))))
        te_err = max(te_err, float(np.max(np.linalg.norm(te - surf.te, axis=1))))
        for i in range(len(surf.path)):
            _, _, zg = wing._compute_frame_of_WingXSec(i)
            cosang = float(np.clip(np.dot(np.asarray(zg, float), surf.up[i]), -1.0, 1.0))
            up_err = max(up_err, math.degrees(math.acos(cosang)))
    return {"le_mm": le_err * 1e3, "te_mm": te_err * 1e3, "up_deg": up_err}


def structural_geometry_agreement(surfaces: Sequence[RawSurface], validation: Any) -> dict[str, Any]:
    """Largest difference (mm) between the independent edges and the structural model's, after converting frames."""
    model = validation.structural_model
    worst_le = worst_te = worst_chord = 0.0
    worst_where = ""
    seen = 0
    by_name = {s.name: s for s in surfaces}
    for (sname, side), sm in model.surface_sides.items():
        surf = by_name.get(sname)
        if surf is None:
            raise KeyError(f"structural model has surface {sname!r} that the design file does not")
        i = int(side)
        le = _flip(sm.station_le_m)
        te = _flip(sm.station_te_m)
        d_le = float(np.max(np.linalg.norm(le - surf.le[i : i + 2], axis=1))) * 1e3
        d_te = float(np.max(np.linalg.norm(te - surf.te[i : i + 2], axis=1))) * 1e3
        d_c = float(np.max(np.abs(np.asarray(sm.station_chords_m) - surf.chord[i : i + 2]))) * 1e3
        seen += 1
        if max(d_le, d_te) >= max(worst_le, worst_te):
            worst_where = f"{sname} panel {i}"
        worst_le, worst_te, worst_chord = max(worst_le, d_le), max(worst_te, d_te), max(worst_chord, d_c)
    missing = sorted(set(by_name) - {s for s, _ in model.surface_sides})
    return {
        "le_mm": worst_le, "te_mm": worst_te, "chord_mm": worst_chord,
        "max_mm": max(worst_le, worst_te), "where": worst_where, "panels": seen, "missing_surfaces": missing,
    }


def _horizontal(surf: RawSurface) -> bool:
    d = surf.le[-1] - surf.le[0]
    return abs(float(d[1])) >= abs(float(d[2]))


def projected_wing_geometry(surf: RawSurface) -> dict[str, float]:
    """Projected area, tip-to-tip span, aspect ratio and mean chords of a surface, from the file's stations.

    A mostly horizontal surface is projected on the x-y plane, a mostly vertical one on the x-z plane.
    """
    axis = 1 if _horizontal(surf) else 2
    y = surf.le[:, axis]
    c = surf.chord
    area = 0.0
    c2 = 0.0
    for k in range(len(c) - 1):
        dy = abs(float(y[k + 1] - y[k]))
        area += dy * 0.5 * (c[k] + c[k + 1])
        c2 += dy * (c[k] ** 2 + c[k] * c[k + 1] + c[k + 1] ** 2) / 3.0
    span = float(np.max(y) - np.min(y))
    return {
        "area_m2": area, "span_m": span, "aspect_ratio": span**2 / max(area, 1e-12),
        "mean_chord_m": area / max(span, 1e-12), "mac_m": c2 / max(area, 1e-12),
    }


# ---------------------------------------------------------------------------
# The VLM
# ---------------------------------------------------------------------------


def build_airplane(
    surfaces: Sequence[RawSurface], cg_station: Sequence[float], s_ref: float, c_ref: float, b_ref: float,
    only: Sequence[str] | None = None,
) -> asb.Airplane:
    wings = [_asb_wing(s) for s in surfaces if only is None or s.name in only]
    return asb.Airplane(name="v2", xyz_ref=list(map(float, cg_station)), s_ref=s_ref, c_ref=c_ref, b_ref=b_ref, wings=wings)


def vlm_coefficients(
    plane: asb.Airplane, alpha_deg: float, beta_deg: float = 0.0, span_res: int = VLM_SPAN_RES,
    chord_res: int = VLM_CHORD_RES,
) -> dict[str, float]:
    vlm = asb.VortexLatticeMethod(
        airplane=plane,
        op_point=asb.OperatingPoint(velocity=VLM_SPEED_MPS, alpha=alpha_deg, beta=beta_deg),
        spanwise_resolution=span_res,
        chordwise_resolution=chord_res,
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = vlm.run()
    return {k: float(res[k]) for k in ("CL", "CD", "CY", "Cl", "Cm", "Cn")}


def vlm_moment_convention_check(plane: asb.Airplane) -> dict[str, float]:
    """Recompute the VLM moment from its panel forces and compare with the coefficients it reports.

    Panel forces and vortex centres are in geometry axes (x aft, z up). Converted to body axes by
    (-x, y, -z) the sum of r x F about the reference point must equal `M_b`, and the coefficients
    `Cl`, `Cm`, `Cn` must be `M_b` over q S b, q S c, q S b. Returns the largest relative discrepancy.
    """
    vlm = asb.VortexLatticeMethod(
        airplane=plane,
        op_point=asb.OperatingPoint(velocity=VLM_SPEED_MPS, alpha=2.0, beta=BETA_DEG),
        spanwise_resolution=VLM_SPAN_RES,
        chordwise_resolution=VLM_CHORD_RES,
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = vlm.run()
    r = vlm.vortex_centers - np.asarray(plane.xyz_ref, dtype=float)[None, :]
    m_geom = np.sum(np.cross(r, vlm.forces_geometry), axis=0)
    m_body = m_geom * _AXES_FLIP
    q = vlm.op_point.dynamic_pressure()
    coeffs = np.array([m_body[0] / (q * plane.s_ref * plane.b_ref),
                       m_body[1] / (q * plane.s_ref * plane.c_ref),
                       m_body[2] / (q * plane.s_ref * plane.b_ref)])
    reported = np.array([res["Cl"], res["Cm"], res["Cn"]], dtype=float)
    scale = max(float(np.max(np.abs(reported))), 1e-9)
    return {"max_rel_diff": float(np.max(np.abs(coeffs - reported)) / scale)}


# ---------------------------------------------------------------------------
# The simulator's coefficients, with parts removed
# ---------------------------------------------------------------------------


def sim_coefficients(aero: AeroModel, speed: float, alpha_deg: float, beta_deg: float = 0.0,
                     detached: frozenset[str] = frozenset()) -> dict[str, float]:
    """`AeroModel.evaluate_uniform`, with the option of detaching components. With none it is identical."""
    a, b = math.radians(alpha_deg), math.radians(beta_deg)
    vel = np.array([speed * math.cos(a) * math.cos(b), speed * math.sin(b), speed * math.sin(a) * math.cos(b)])
    ev = aero.evaluate_forces_and_moments(
        vel, np.zeros(3), np.eye(3), np.array([0.0, 0.0, -10.0]), aero.cg_ref_m, detached_components=set(detached))
    q_s = 0.5 * AIR_DENSITY_KG_M3 * max(speed**2, 1e-6) * aero.ref_area_m2
    return {
        "CL": float(ev.cl_total), "CD": float(ev.cd_total), "CY": float(ev.force_body[1] / q_s),
        "Cl": float(ev.moment_body[0] / (q_s * aero.ref_span_m)),
        "Cm": float(ev.moment_body[1] / (q_s * aero.ref_mac_m)),
        "Cn": float(ev.moment_body[2] / (q_s * aero.ref_span_m)),
    }


def component_groups(aero: AeroModel) -> dict[str, Any]:
    strips: dict[str, set[str]] = {}
    for b in aero._batches:
        strips.setdefault(b.surface_name, set()).add(b.component_id)
    others = {bm.component_id for bm in aero._boom_batches} | {p.component_id for p in aero._pods}
    return {"strips": strips, "others": frozenset(others)}


def induced_only_model(aero: AeroModel) -> AeroModel:
    """A shallow copy of the model whose section profile drag is zero, so its drag is the induced drag alone.

    The simulator's v2 drag is `cd_p + max(0, -induced_wake * cl)`, the lift tilted by the trailing wake's downwash angle;
    with `cd_p` zero what is left is the term the lifting surface produces. Only this copy is changed, the cached polars are not touched.
    """
    model = copy.copy(aero)
    cache: dict[int, Any] = {}

    def z(p: Any) -> Any:
        if id(p) not in cache:
            cache[id(p)] = dataclasses.replace(p, cd_table=np.zeros_like(p.cd_table))
        return cache[id(p)]

    model._flat_polar_groups = [(z(p), idx) for p, idx in aero._flat_polar_groups]
    model._mixed_groups = [(z(pa), z(pb), idx, w) for pa, pb, idx, w in aero._mixed_groups]
    model._flat_mixed = [(g, z(pa), z(pb), w) for g, pa, pb, w in aero._flat_mixed]
    return model


# ---------------------------------------------------------------------------
# Derivatives and the section polar slope
# ---------------------------------------------------------------------------

CoeffFn = Callable[[float, float], dict[str, float]]


def derivatives(fn: CoeffFn, lateral: bool = True) -> dict[str, float]:
    """CL_alpha and Cm_alpha from 0 to 4 deg, sideslip derivatives from +-2 deg at 2 deg. All per radian."""
    c0, c4 = fn(ALPHA_LO_DEG, 0.0), fn(ALPHA_HI_DEG, 0.0)
    dalpha = math.radians(ALPHA_HI_DEG - ALPHA_LO_DEG)
    out = {
        "CL_alpha": (c4["CL"] - c0["CL"]) / dalpha,
        "Cm_alpha": (c4["Cm"] - c0["Cm"]) / dalpha,
        "CL_0": c0["CL"], "CL_4": c4["CL"], "CD_0": c0["CD"], "CD_4": c4["CD"],
    }
    if lateral:
        cp, cm_ = fn(BETA_ALPHA_DEG, BETA_DEG), fn(BETA_ALPHA_DEG, -BETA_DEG)
        dbeta = 2.0 * math.radians(BETA_DEG)
        out.update({
            "Cl_beta": (cp["Cl"] - cm_["Cl"]) / dbeta,
            "Cn_beta": (cp["Cn"] - cm_["Cn"]) / dbeta,
            "CY_beta": (cp["CY"] - cm_["CY"]) / dbeta,
        })
    return out


def neutral_point(deriv: dict[str, float], cg_station_x: float, ref_mac: float) -> float:
    """Neutral point x in the station frame (aft positive), from the slopes about the CG."""
    aft_of_cg = -(deriv["Cm_alpha"] / deriv["CL_alpha"]) * ref_mac
    return cg_station_x + aft_of_cg


def strip_lookup_angles(aero: AeroModel, speed: float, alpha_deg: float, beta_deg: float,
                        detached: frozenset[str]) -> tuple[np.ndarray, np.ndarray]:
    """The angle each strip's polar is read at, and its Reynolds number, in steady uniform flow.

    This mirrors the first half of `AeroModel._eval_flat_strips` (geometric angle, stall blend, induced angle from the coupling
    matrix of the active components, the wake part of it weakened by the ground-effect factor at the 10 m the uniform evaluation
    uses) for a model with no tabs
    and no wake coupling, which holds for the v2 path. Returns arrays over all strips in flat order.
    """
    if aero._flat_tab is not None:
        raise NotImplementedError("tabbed surfaces are not handled by the section slope measurement")
    model = copy.copy(aero)
    model._update_coupling(set(detached))
    a, b = math.radians(alpha_deg), math.radians(beta_deg)
    v = speed * np.array([math.cos(a) * math.cos(b), math.sin(b), math.sin(a) * math.cos(b)])
    v_fwd = model._flat_e_fwd @ v
    v_down = -(model._flat_e_up @ v)
    alpha_geom = np.arctan2(v_down, v_fwd)
    blend = ((np.abs(alpha_geom) - 0.244346095) / 0.13962634).clip(0.0, 1.0)
    incidence = (alpha_geom - model._flat_alpha0) * (1.0 - blend)
    induced = model._coupling @ incidence
    alt = 10.0 - (model._flat_centers - np.asarray(model.cg_ref_m)[None, :])[:, 2]
    g = 16.0 * np.maximum(alt, 0.02) / model.ref_span_m
    induced = induced - (1.0 - g * g / (1.0 + g * g)) * (model._drag_coupling @ incidence)
    re = np.maximum(np.sqrt(v_fwd**2 + v_down**2) * model._flat_chords / AIR_KINEMATIC_VISCOSITY_M2_S, 1.5e4)
    return alpha_geom + induced * (1.0 - blend), re


def section_slopes(aero: AeroModel, surface: str, speed: float, flow: str = "alpha",
                   detached: frozenset[str] = frozenset()) -> dict[str, float]:
    """Area-weighted 2D lift slope (per rad) of the polars a surface's strips read, at their Reynolds numbers.

    `absolute` is the slope between 0 and 4 deg of section angle. `operating` is the slope between the angles the strips'
    polars are actually read at (`strip_lookup_angles`, so including incidence, camber offset and the lifting line's
    induced angle) at body angles of attack 0 and 4 deg, or with `flow="beta"` at sideslip of minus and plus `BETA_DEG`.
    The two differ where a polar is not linear over the range the strips use, which is the case for a plate near its stall.
    """
    if flow == "alpha":
        lo, hi = (ALPHA_LO_DEG, 0.0), (ALPHA_HI_DEG, 0.0)
    else:
        lo, hi = (BETA_ALPHA_DEG, -BETA_DEG), (BETA_ALPHA_DEG, BETA_DEG)
    ang_lo, re_lo = strip_lookup_angles(aero, speed, lo[0], lo[1], detached)
    ang_hi, re_hi = strip_lookup_angles(aero, speed, hi[0], hi[1], detached)
    a_lo, a_hi = math.radians(ALPHA_LO_DEG), math.radians(ALPHA_HI_DEG)
    num_abs = num_op = area = 0.0
    for b, s0, s1 in aero._batch_slices:
        if b.surface_name != surface:
            continue
        for k in range(s1 - s0):
            i = s0 + k
            w = float(b.polar_blend[k])

            def cl_at(alpha: float, re: float) -> float:
                ca, _, _ = b.polar_a[k].lookup(np.array([alpha]), np.array([re]))
                cb, _, _ = b.polar_b[k].lookup(np.array([alpha]), np.array([re]))
                return float((1.0 - w) * ca[0] + w * cb[0])

            re_ref = 0.5 * (float(re_lo[i]) + float(re_hi[i]))
            slope_abs = (cl_at(a_hi, re_ref) - cl_at(a_lo, re_ref)) / (a_hi - a_lo)
            d_ang = float(ang_hi[i] - ang_lo[i])
            slope_op = (cl_at(float(ang_hi[i]), float(re_hi[i])) - cl_at(float(ang_lo[i]), float(re_lo[i]))) / d_ang \
                if abs(d_ang) > 1e-6 else slope_abs
            num_abs += float(b.areas[k]) * slope_abs
            num_op += float(b.areas[k]) * slope_op
            area += float(b.areas[k])
    return {"absolute": num_abs / area, "operating": num_op / area}


def helmbold(aspect_ratio: float, section_slope: float) -> float:
    """Helmbold's formula for a straight elliptic-planform wing with section slope a0 (per rad)."""
    k = section_slope / (math.pi * aspect_ratio)
    return section_slope / (math.sqrt(1.0 + k * k) + k)


def prandtl(aspect_ratio: float) -> float:
    return 2.0 * math.pi * aspect_ratio / (aspect_ratio + 2.0)


def sign_agrees(a: float, b: float) -> bool:
    if abs(a) < SIGN_FLOOR and abs(b) < SIGN_FLOOR:
        return True
    return (a > 0) == (b > 0) and abs(a) >= SIGN_FLOOR and abs(b) >= SIGN_FLOOR


# ---------------------------------------------------------------------------
# One design
# ---------------------------------------------------------------------------


@dataclass
class Case:
    label: str
    path: str
    cls: str
    text: str  # read once


def _read_case(label: str, path: str, cls: str, root: Path) -> Case | None:
    p = root / path
    try:
        text = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    return Case(label, path, cls, text)


def analyse_design(case: Case, *, include_integrator: bool = True, dt_values: Sequence[float] = DT_VALUES,
                   speeds: Sequence[float] | None = None) -> dict[str, Any]:
    """All the checks of one design. Returns a dict of plain numbers, one entry per table."""
    raw = yaml.safe_load(case.text)
    design = design_from_yaml(case.text, require_frame=True)
    val = validate_design(design, airfoil_validator=validate_airfoil, allowed_construction=case.cls)
    if not val.valid:
        raise ValueError("; ".join(val.errors))
    aero = AeroModel.from_design(design, val)
    layout = layout_report(val)
    surfaces = raw_surfaces(raw)
    by_name = {s.name: s for s in surfaces}
    main = layout.main_surface
    cg_body = np.asarray(val.cg_m, dtype=float)
    cg_station = _flip(cg_body)
    launch = float(design.launch.speed_mps)
    if speeds is None:
        speeds = (launch, FIXED_SPEED_MPS)

    out: dict[str, Any] = {"label": case.label, "path": case.path, "cls": case.cls, "main_surface": main,
                           "launch_speed_mps": launch, "mass_kg": val.mass_kg,
                           "sha1": hashlib.sha1(case.text.encode("utf-8")).hexdigest()[:10]}

    # Reference geometry, the simulator's and the one the file gives.
    mine = projected_wing_geometry(by_name[main])
    out["reference"] = {
        "sim_area_m2": aero.ref_area_m2, "sim_span_m": aero.ref_span_m, "sim_mac_m": aero.ref_mac_m,
        "layout_mac_m": layout.mac_m, "file_area_m2": mine["area_m2"], "file_span_m": mine["span_m"],
        "file_aspect_ratio": mine["aspect_ratio"], "file_mean_chord_m": mine["mean_chord_m"],
        "file_mac_m": mine["mac_m"], "cg_station_x_m": float(cg_station[0]),
    }

    # Geometry: against the structural model, and AeroSandbox's own reconstruction.
    out["geometry"] = {**structural_geometry_agreement(surfaces, val), **{f"asb_{k}": v for k, v in geometry_agreement_asb(surfaces).items()}}

    # VLM models.
    s_ref, c_ref, b_ref = aero.ref_area_m2, aero.ref_mac_m, aero.ref_span_m
    plane = build_airplane(surfaces, cg_station, s_ref, c_ref, b_ref)
    plane_main = build_airplane(surfaces, cg_station, s_ref, c_ref, b_ref, only=[main])

    def vlm_fn(p: asb.Airplane, span_res: int = VLM_SPAN_RES) -> CoeffFn:
        cache: dict[tuple[float, float], dict[str, float]] = {}

        def f(alpha: float, beta: float) -> dict[str, float]:
            key = (alpha, beta)
            if key not in cache:
                cache[key] = vlm_coefficients(p, alpha, beta, span_res=span_res)
            return cache[key]
        return f

    v_all = derivatives(vlm_fn(plane))
    v_all_fine = derivatives(vlm_fn(plane, 2 * VLM_SPAN_RES), lateral=False)
    v_main = derivatives(vlm_fn(plane_main), lateral=False)
    out["vlm"] = {
        "all": v_all, "main_only": v_main,
        "convergence_CL_alpha": abs(v_all_fine["CL_alpha"] / v_all["CL_alpha"] - 1.0),
        "convergence_Cm_alpha": abs(v_all_fine["Cm_alpha"] / v_all["Cm_alpha"] - 1.0),
        "span_res": VLM_SPAN_RES, "chord_res": VLM_CHORD_RES,
    }
    out["conventions"] = {"vlm_moment_recompute": vlm_moment_convention_check(plane)}

    groups = component_groups(aero)
    all_strips = set().union(*groups["strips"].values())
    no_extras = groups["others"]
    only_main = frozenset(groups["others"] | (all_strips - groups["strips"][main]))
    ind_model = induced_only_model(aero)

    def sim_fn(model: AeroModel, speed: float, det: frozenset[str]) -> CoeffFn:
        cache: dict[tuple[float, float], dict[str, float]] = {}

        def f(alpha: float, beta: float) -> dict[str, float]:
            key = (alpha, beta)
            if key not in cache:
                cache[key] = sim_coefficients(model, speed, alpha, beta, det)
            return cache[key]
        return f

    # Replication check against evaluate_uniform.
    ev = aero.evaluate_uniform(speeds[0], 3.0, 1.5)
    rp = sim_coefficients(aero, speeds[0], 3.0, 1.5)
    out["conventions"]["sim_replication_max_abs_diff"] = max(
        abs(rp[k] - getattr(ev, k)) for k in ("CL", "CD", "CY", "Cl", "Cm", "Cn"))

    # Validator.
    rep = stability_report(design, val, layout, aero)
    out["validator"] = None if rep is None else {
        "speed_mps": rep.airspeed_mps, "static_margin_mac": rep.static_margin_frac_mac,
        "neutral_point_station_x_m": -rep.neutral_point_x_m, "cl_alpha": rep.cl_alpha_per_rad,
        "cm_alpha": rep.cm_alpha_per_rad, "cn_beta": rep.cn_beta_per_rad, "layout_mac_m": layout.mac_m,
    }

    mac = layout.mac_m

    def margin(d: dict[str, float]) -> float:
        return -(d["Cm_alpha"] / d["CL_alpha"]) * c_ref / mac

    out["speeds"] = []
    check_speeds = list(speeds)
    if rep is not None:
        check_speeds.append(rep.airspeed_mps)
    for k_speed, speed in enumerate(check_speeds):
        is_validator = k_speed >= len(speeds)
        d_tot = derivatives(sim_fn(aero, speed, frozenset()))
        d_srf = derivatives(sim_fn(aero, speed, no_extras))
        d_main = derivatives(sim_fn(aero, speed, only_main), lateral=False)
        sl = section_slopes(aero, main, speed)
        scale = sl["operating"] / (2.0 * math.pi)
        scale_abs = sl["absolute"] / (2.0 * math.pi)
        entry: dict[str, Any] = {
            "speed_mps": speed, "validator_speed": is_validator, "sim": d_tot, "sim_surfaces": d_srf, "sim_main": d_main,
            "section_slope": sl, "scale": scale,
            "cl_alpha_ratio_scaled_abs": d_tot["CL_alpha"] / (v_all["CL_alpha"] * scale_abs) - 1.0,
            "np_sim_x": neutral_point(d_tot, cg_station[0], c_ref), "np_vlm_x": neutral_point(v_all, cg_station[0], c_ref),
            "margin_sim": margin(d_tot), "margin_vlm": margin(v_all),
            "cl_alpha_ratio_scaled": d_tot["CL_alpha"] / (v_all["CL_alpha"] * scale) - 1.0,
            "cl_alpha_ratio_raw": d_tot["CL_alpha"] / v_all["CL_alpha"] - 1.0,
        }
        entry["np_diff_mac"] = (entry["np_sim_x"] - entry["np_vlm_x"]) / mac
        # Main wing alone against analytic, all on the file's projected area.
        s_conv = aero.ref_area_m2 / mine["area_m2"]
        ar = mine["aspect_ratio"]
        sl_w = section_slopes(aero, main, speed, detached=only_main)
        scale_w = sl_w["operating"] / (2.0 * math.pi)
        entry["wing_alone"] = {
            "sim": d_main["CL_alpha"] * s_conv, "vlm": v_main["CL_alpha"] * s_conv,
            "vlm_scaled": v_main["CL_alpha"] * s_conv * scale_w, "section_slope": sl_w["operating"],
            "section_slope_abs": sl_w["absolute"],
            "prandtl": prandtl(ar), "helmbold_2pi": helmbold(ar, 2.0 * math.pi),
            "helmbold_section": helmbold(ar, sl_w["operating"]), "aspect_ratio": ar,
            "sim_vs_scaled": d_main["CL_alpha"] / (v_main["CL_alpha"] * scale_w) - 1.0,
            "sim_vs_scaled_abs": d_main["CL_alpha"] / (v_main["CL_alpha"] * sl_w["absolute"] / (2.0 * math.pi)) - 1.0,
        }
        # Induced drag. Everything on the file's projected area, as the span efficiency needs.
        ind = derivatives(sim_fn(ind_model, speed, no_extras), lateral=False)
        entry["induced"] = _induced_block(d_tot, ind, v_all, s_conv, ar)
        out["speeds"].append(entry)

    # Single surface checks of the moment and side-force conventions.
    out["single_surface"] = _single_surface_checks(aero, surfaces, groups, cg_station, (c_ref, b_ref, s_ref), speeds[0], main, v_main)
    out["conventions"]["cg_difference_mm"] = float(np.max(np.abs(np.asarray(aero.cg_ref_m) - cg_body))) * 1e3

    if include_integrator:
        out["integrator"] = integrator_checks(design, val, aero, dt_values)
    return out


def _induced_block(d_tot: dict[str, float], d_ind: dict[str, float], d_vlm: dict[str, float], s_conv: float, ar: float) -> dict[str, float]:
    """Drag rise with lift, as a span efficiency, for the simulator (total and induced only) and the VLM.

    `e` is `dCL^2 / (pi AR dCD)` between 0 and 4 deg, on the main wing's projected area and aspect ratio.
    """
    def eff(d: dict[str, float]) -> float:
        dcl2 = ((d["CL_4"] * s_conv) ** 2 - (d["CL_0"] * s_conv) ** 2)
        dcd = (d["CD_4"] - d["CD_0"]) * s_conv
        return dcl2 / (math.pi * ar * dcd) if abs(dcd) > 1e-12 else float("nan")

    def point(d: dict[str, float]) -> float:  # CL^2 / (pi AR CD) at 4 deg
        return (d["CL_4"] * s_conv) ** 2 / (math.pi * ar * d["CD_4"] * s_conv)

    return {
        "e_sim_total": eff(d_tot), "e_sim_induced": eff(d_ind), "e_vlm": eff(d_vlm),
        "e_point_sim_induced": point(d_ind), "e_point_vlm": point(d_vlm),
        "cl4_sim": d_tot["CL_4"] * s_conv, "cl4_vlm": d_vlm["CL_4"] * s_conv,
        "cd_ind_sim_4": d_ind["CD_4"] * s_conv, "cd_vlm_4": d_vlm["CD_4"] * s_conv,
        "cd_sim_total_4": d_tot["CD_4"] * s_conv,
        "cd_ideal_sim": (d_ind["CL_4"] * s_conv) ** 2 / (math.pi * ar),
        "cd_ideal_vlm": (d_vlm["CL_4"] * s_conv) ** 2 / (math.pi * ar),
    }


def ll_reduction_sim(aero: AeroModel, surface: str, groups: dict[str, Any]) -> float:
    """The simulator's lifting-line reduction of the section angle for a uniform unit angle on one surface alone.

    The coupling matrix of `AeroModel` turns an incidence into the angle the polar is read at, `alpha + C @ incidence`,
    and is built for a section slope of 2 pi. With only `surface` active, `1 + C @ 1` averaged by strip area is the factor
    a Weissinger lifting surface of that planform gives, the same number as `CL_alpha / 2 pi` of an inviscid wing.
    """
    all_strips = set().union(*groups["strips"].values())
    det = set(groups["others"] | (all_strips - groups["strips"][surface]))
    model = copy.copy(aero)
    model._update_coupling(det)
    inc = np.zeros(model._n_strips)
    areas = np.zeros(model._n_strips)
    for b, s0, s1 in model._batch_slices:
        if b.surface_name == surface:
            inc[s0:s1] = 1.0
            areas[s0:s1] = b.areas
    ratio = 1.0 + model._coupling @ inc
    return float(np.sum(ratio * areas) / np.sum(areas))


def _single_surface_checks(aero: AeroModel, surfaces: Sequence[RawSurface], groups: dict[str, Any], cg_station: np.ndarray,
                           refs: tuple[float, float, float], speed: float, main: str, v_main: dict[str, float]) -> dict[str, Any]:
    """The main wing, the tail and the fin alone, in both models.

    They fix the sign convention of the moments by physics (a lifting surface aft of the CG makes a nose-down moment for
    positive lift, `Cm_alpha < 0`; a fin aft of the CG turns the nose into a wind from the right, `Cn_beta > 0`) and they
    separate the section polar from the three-dimensional lifting line: each surface's slope on its own projected area is
    compared with the VLM slope scaled by the section slope over 2 pi and with Helmbold's formula for that section slope.
    """
    c_ref, b_ref, s_ref = refs
    all_strips = set().union(*groups["strips"].values())
    by_name = {s.name: s for s in surfaces}
    horiz = [s for s in surfaces if s.name != main and _horizontal(s)]
    vert = [s for s in surfaces if s.name != main and not _horizontal(s)]
    roles = [("main", by_name[main])]
    if horiz:
        roles.append(("tail", max(horiz, key=lambda s: float(np.max(s.le[:, 0])))))
    if vert:
        roles.append(("fin", max(vert, key=lambda s: float(np.max(s.le[:, 0])))))
    result: dict[str, Any] = {}
    for role, surf in roles:
        det = frozenset(groups["others"] | (all_strips - groups["strips"][surf.name]))
        lateral = role == "fin"
        d_sim = derivatives(lambda a, b: sim_coefficients(aero, speed, a, b, det), lateral=lateral)
        if role == "main":
            d_vlm = v_main
        else:
            plane = build_airplane(surfaces, cg_station, s_ref, c_ref, b_ref, only=[surf.name])
            d_vlm = derivatives(lambda a, b: vlm_coefficients(plane, a, b), lateral=lateral)
        geom = projected_wing_geometry(surf)
        s_conv = s_ref / geom["area_m2"]
        key, sgn = ("CY_beta", -1.0) if role == "fin" else ("CL_alpha", 1.0)
        sim_local = sgn * d_sim[key] * s_conv
        vlm_local = sgn * d_vlm[key] * s_conv
        sl = section_slopes(aero, surf.name, speed, flow="beta" if role == "fin" else "alpha", detached=det)
        a0 = sl["operating"]
        ar = geom["aspect_ratio"]
        arm = float(np.mean(surf.le[:, 0] + 0.5 * surf.chord) - cg_station[0])
        result[role] = {
            "surface": surf.name, "aft_of_cg_m": arm, "sim": d_sim, "vlm": d_vlm, "aspect_ratio": ar, "area_m2": geom["area_m2"],
            "section_slope": a0, "section_slope_abs": sl["absolute"], "sim_local": sim_local, "vlm_local": vlm_local, "vlm_scaled": vlm_local * a0 / (2.0 * math.pi),
            "helmbold_section": helmbold(ar, a0), "prandtl": prandtl(ar), "helmbold_2pi": helmbold(ar, 2.0 * math.pi),
            "sim_vs_scaled": sim_local / (vlm_local * a0 / (2.0 * math.pi)) - 1.0,
            "sim_vs_scaled_abs": sim_local / (vlm_local * sl["absolute"] / (2.0 * math.pi)) - 1.0,
            "ll_sim": ll_reduction_sim(aero, surf.name, groups), "ll_vlm": vlm_local / (2.0 * math.pi),
            "ll_prandtl": 1.0 / (1.0 + 2.0 / ar), "ll_helmbold": helmbold(ar, 2.0 * math.pi) / (2.0 * math.pi),
        }
    return result


# ---------------------------------------------------------------------------
# Integrator
# ---------------------------------------------------------------------------


def _specific_energy(row: dict[str, float]) -> float:
    return GRAVITY_MPS2 * row["z"] + 0.5 * (row["vx"] ** 2 + row["vy"] ** 2 + row["vz"] ** 2)


def integrator_checks(design: Any, val: Any, aero: AeroModel, dt_values: Sequence[float] = DT_VALUES) -> dict[str, Any]:
    vac = simulate_flight(design, WindField(), validation=val, aero_model=aero, zero_aero=True)
    e0, e1 = _specific_energy(vac.telemetry[0]), _specific_energy(vac.telemetry[-1])
    drift = abs(e1 - e0) / max(abs(e0), 1e-9)
    flights = []
    for dt in dt_values:
        t0 = time.perf_counter()
        res = simulate_flight(design, WindField(), validation=val, aero_model=aero, dt=dt)
        flights.append({
            "dt": dt, "x_land_m": float(res.x_land_m), "y_land_m": float(res.y_land_m),
            "flight_time_s": float(res.flight_time_s), "termination": res.termination,
            "structural_failure": bool(res.structural_failure), "wall_s": time.perf_counter() - t0,
        })
    ref_x = flights[0]["x_land_m"]
    fin_x = flights[-1]["x_land_m"]
    return {
        "energy_drift": drift, "energy_e0": e0, "energy_e1": e1, "flights": flights,
        "landing_change": abs(fin_x - ref_x) / max(abs(ref_x), 1e-9),
        "wind_is_zero": bool(WindField().is_zero), "calm_profile_is_zero": bool(get_wind_profile("calm").is_zero),
    }


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------


def _fmt(x: float, nd: int = 3, sign: bool = False) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "n/a"
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def _pct(x: float, nd: int = 1) -> str:
    return f"{100.0 * x:+.{nd}f} %"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    aligns = ["---"] + ["---:"] * (len(headers) - 1)
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(aligns) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return lines


def _exceed(title: str, found: Sequence[str]) -> list[str]:
    if not found:
        return ["", f"No row exceeds {title}.", ""]
    return ["", f"Rows over {title}:", "", *[f"- {f}" for f in found], ""]


def build_report(results: dict[str, Any]) -> tuple[str, dict[str, list[str]]]:
    d = results["designs"]
    ex: dict[str, list[str]] = {}
    L: list[str] = []
    t = results["thresholds"]
    L += [
        "# Design v2 aerodynamics cross-validation",
        "",
        "Generated by `python -m gliderbench.cross_validate_v2`. Every number below was computed in the run that wrote this file.",
        "",
        "The simulator's design v2 aerodynamics is its own linearised Weissinger lifting surface over the strips of every surface "
        "(a bound vortex at the quarter chord, the flow condition at the three-quarter chord, induced drag from the trailing wake), with viscous "
        "section polars (`soarsim.aero`). It does not use AeroSandbox. This report compares it with an AeroSandbox vortex-lattice "
        f"model (VLM) built from each design file's own points, sections and surfaces, with {results['vlm_span_res']} spanwise panels "
        f"per pair of stations and {results['vlm_chord_res']} chordwise panels. The VLM is inviscid, so its section lift slope is 2 pi.",
        "",
        "Frames. Design files and AeroSandbox geometry use x aft, y right, z up. The simulator's body frame is x forward, y right, z "
        "down, and a point converts by (x, y, z) to (-x, y, -z). Neutral points are quoted in the station frame, x aft of the file's datum.",
        "",
        "Method. Derivatives are finite differences of `AeroModel.evaluate_uniform` (replicated with the option to detach parts) and of "
        f"the VLM: `CL_alpha` and `Cm_alpha` between {ALPHA_LO_DEG:g} and {ALPHA_HI_DEG:g} deg, sideslip derivatives from plus and minus "
        f"{BETA_DEG:g} deg at {BETA_ALPHA_DEG:g} deg. Moments are about the centre of gravity the validator reports, which both models "
        "use. Coefficients use the simulator's own reference area, span and mean chord in both models unless a table says otherwise. "
        "The VLM has no speed dependence, the simulator has, through Reynolds number. "
        "The VLM holds the lifting surfaces only. The simulator also has slender-body forces on every member and on pods, and `Sim surfaces` is the simulator without "
        "them. Lead enters only through the centre of gravity, which both models take from the validator. The VLM trailing vortices run along the body axis, "
        "as the simulator's do.",
        "",
        "## Thresholds",
        "",
        *_table(["Check", "Threshold"], [
            ["`CL_alpha`, simulator against VLM scaled by (section slope / 2 pi)", f"{t['cl_alpha_tol'] * 100:.0f} %"],
            ["Neutral point difference", f"{t['neutral_point_tol_mac']:g} mean chords"],
            ["Sign of `Cl_beta` and `Cn_beta`", "must agree (derivatives under 1e-4 per rad count as zero)"],
            ["Geometry, leading and trailing edge points", f"{t['geometry_tol_mm']:g} mm"],
            [f"Landing distance, dt {results['dt_values'][0]:g} against dt {results['dt_values'][-1]:g}", f"{t['landing_dt_tol'] * 100:.0f} %"],
            ["Zero-aero specific-energy drift", f"{t['energy_drift_tol']:g}"],
            ["Induced-only span efficiency, simulator against VLM", f"{t['span_efficiency_tol'] * 100:.0f} %"],
            ["Lifting-surface reduction factor, simulator against VLM (main wings and tailplanes, fins)", f"{t['ll_reduction_tol'] * 100:.0f} %, {t['ll_reduction_fin_tol'] * 100:.0f} %"],
            ["VLM `CL_alpha` change when the spanwise resolution doubles", f"{t['vlm_convergence_tol'] * 100:.0f} %"],
        ]),
        "",
        "## Designs",
        "",
    ]
    rows = []
    for label, r in d.items():
        ref = r["reference"]
        rows.append([f"`{label}`", f"`{r['cls']}`", f"`{r['path']}`", f"`{r['main_surface']}`", _fmt(r['mass_kg'] * 1e3, 1),
                     _fmt(r["launch_speed_mps"], 2), _fmt(ref["file_aspect_ratio"], 2), f"`{r['sha1']}`"])
    L += _table(["Design", "Class", "File", "Main surface", "Mass (g)", "Launch speed (m/s)", "Main wing AR (from file)", "File sha1 (10)"], rows)
    if results["skipped"]:
        L += ["", "Not tabulated:", ""] + [f"- `{p}`: {why}" for p, why in results["skipped"]]
    L.append("")

    # --- Geometry
    L += ["## Geometry: independent construction against the structural model", "",
          "The independent edges come from the file's points and the README rules. They are converted to the body frame and compared "
          "with `validation.structural_model.surface_sides` for every panel. The last two columns are the largest differences between "
          "those edges and AeroSandbox's own reconstruction from `xyz_le`, `chord` and `twist` (so they test the incidence sign and axis), and "
          "between AeroSandbox's local upper-face direction and the README's.", ""]
    rows, bad = [], []
    for label, r in d.items():
        g = r["geometry"]
        rows.append([f"`{label}`", _fmt(g["le_mm"], 4), _fmt(g["te_mm"], 4), _fmt(g["chord_mm"], 4), g["where"], str(g["panels"]),
                     _fmt(g["asb_le_mm"], 4), _fmt(g["asb_te_mm"], 4), _fmt(g["asb_up_deg"], 3)])
        if g["max_mm"] > GEOMETRY_TOL_MM:
            bad.append(f"`{label}`: structural model differs by {g['max_mm']:.3f} mm ({g['where']})")
        if max(g["asb_le_mm"], g["asb_te_mm"]) > GEOMETRY_TOL_MM:
            bad.append(f"`{label}`: AeroSandbox geometry differs from the independent edges by "
                       f"{max(g['asb_le_mm'], g['asb_te_mm']):.3f} mm")
        if g["missing_surfaces"]:
            bad.append(f"`{label}`: structural model lacks surfaces {', '.join(g['missing_surfaces'])}")
    L += _table(["Design", "LE diff (mm)", "TE diff (mm)", "Chord diff (mm)", "Worst at", "Panels", "ASB LE (mm)", "ASB TE (mm)",
                 "ASB upper face (deg)"], rows)
    L += _exceed(f"{GEOMETRY_TOL_MM:g} mm", bad)
    ex["geometry"] = bad

    # --- Reference
    L += ["## Reference geometry", "",
          "The simulator normalises by the area of its largest horizontal surface (its strips' own chord times span, not projected), by the "
          "spread of the strip centres in y, and by the area-weighted mean chord. The validator's mean aerodynamic chord is the chord-squared "
          "weighted one. The file columns are computed from the main wing's stations: projected area, tip-to-tip span, and the same two chords.", ""]
    rows = []
    for label, r in d.items():
        f = r["reference"]
        rows.append([f"`{label}`", _fmt(f["sim_area_m2"] * 1e4, 1), _fmt(f["file_area_m2"] * 1e4, 1), _fmt(f["sim_span_m"], 4),
                     _fmt(f["file_span_m"], 4), _fmt(f["sim_mac_m"] * 1e3, 2), _fmt(f["layout_mac_m"] * 1e3, 2),
                     _fmt(f["file_mean_chord_m"] * 1e3, 2), _fmt(f["file_mac_m"] * 1e3, 2)])
    L += _table(["Design", "Sim S (cm2)", "File S (cm2)", "Sim b (m)", "File b (m)", "Sim mean chord (mm)", "Validator MAC (mm)",
                 "File mean chord (mm)", "File MAC (mm)"], rows)
    L.append("")

    # --- VLM convergence
    L += ["## VLM resolution", "",
          f"`CL_alpha` and `Cm_alpha` of the whole aircraft at {results['vlm_span_res']} and {2 * results['vlm_span_res']} spanwise panels per pair of stations.", ""]
    rows, bad = [], []
    for label, r in d.items():
        v = r["vlm"]
        rows.append([f"`{label}`", _fmt(v["all"]["CL_alpha"], 4), _pct(v["convergence_CL_alpha"], 3), _pct(v["convergence_Cm_alpha"], 3)])
        if v["convergence_CL_alpha"] > VLM_CONVERGENCE_TOL:
            bad.append(f"`{label}`: `CL_alpha` changes by {100 * v['convergence_CL_alpha']:.3f} %")
    L += _table(["Design", "VLM `CL_alpha` (per rad)", "Change in `CL_alpha` on doubling", "Change in `Cm_alpha` on doubling"], rows)
    L += _exceed(f"{VLM_CONVERGENCE_TOL * 100:g} %", bad)
    ex["vlm_convergence"] = bad

    # --- Lift slope
    speeds_by = {label: r["speeds"] for label, r in d.items()}
    L += ["## Lift-curve slope", "",
          "`CL_alpha` per radian of the whole aircraft. `Sim` is the full simulator including fuselage and pod forces. `Sim surfaces` has the "
          "fuselage members and pods removed, leaving the lifting surfaces the VLM models. The section slope is the area-weighted 2D slope of the polars "
          "the main wing's strips read, at their Reynolds number. `abs` is between 0 and 4 deg of section angle. `op` is between the angles the polars are "
          "actually read at (including incidence and the lifting line's induced angle) for body angles of attack 0 and 4 deg. The VLM is scaled by "
          "`op / 2 pi`, and the threshold applies to that column. The scaling uses the main wing's slope for the whole aircraft, so it is only "
          "approximate where the tail uses a different section.", ""]
    rows, bad = [], []
    for label, ss in speeds_by.items():
        for e in ss:
            if e["validator_speed"]:
                continue
            v = d[label]["vlm"]["all"]["CL_alpha"]
            rows.append([f"`{label}`", _fmt(e["speed_mps"], 2), _fmt(e["sim"]["CL_alpha"], 3), _fmt(e["sim_surfaces"]["CL_alpha"], 3),
                         _fmt(v, 3), _fmt(e["section_slope"]["absolute"], 3), _fmt(e["section_slope"]["operating"], 3),
                         _fmt(v * e["scale"], 3), _pct(e["cl_alpha_ratio_raw"]), _pct(e["cl_alpha_ratio_scaled_abs"]), _pct(e["cl_alpha_ratio_scaled"])])
            if abs(e["cl_alpha_ratio_scaled"]) > CL_ALPHA_TOL:
                bad.append(f"`{label}` at {e['speed_mps']:.2f} m/s: simulator `CL_alpha` is {100 * e['cl_alpha_ratio_scaled']:+.1f} % of the scaled VLM value")
    L += _table(["Design", "V (m/s)", "Sim", "Sim surfaces", "VLM", "Section slope abs", "Section slope op", "VLM scaled (op)", "Sim vs VLM",
                 "Sim vs VLM scaled (abs)", "Sim vs VLM scaled (op)"], rows)
    L += _exceed(f"{CL_ALPHA_TOL * 100:g} % on the scaled `CL_alpha`", bad)
    ex["cl_alpha"] = bad

    # --- Pitch
    L += ["## Pitch stiffness and neutral point", "",
          "`Cm_alpha` about the centre of gravity, per radian, normalised by the simulator's reference area and mean chord in both models. The neutral point "
          "is `x_cg + (-Cm_alpha / CL_alpha) c_ref` in the station frame, and the static margin is its distance aft of the CG in mean chords of the "
          "validator's main-wing MAC.", ""]
    rows, bad = [], []
    for label, ss in speeds_by.items():
        r = d[label]
        for e in ss:
            if e["validator_speed"]:
                continue
            v = r["vlm"]["all"]
            rows.append([f"`{label}`", _fmt(e["speed_mps"], 2), _fmt(e["sim"]["Cm_alpha"], 3), _fmt(e["sim_surfaces"]["Cm_alpha"], 3), _fmt(v["Cm_alpha"], 3),
                         _fmt(e["np_sim_x"] * 1e3, 1), _fmt(e["np_vlm_x"] * 1e3, 1), _fmt(e["np_diff_mac"], 3, True),
                         _fmt(e["margin_sim"], 3, True), _fmt(e["margin_vlm"], 3, True)])
            if abs(e["np_diff_mac"]) > NEUTRAL_POINT_TOL_MAC:
                bad.append(f"`{label}` at {e['speed_mps']:.2f} m/s: neutral points differ by {e['np_diff_mac']:+.3f} mean chords "
                           f"(simulator {e['np_sim_x'] * 1e3:.1f} mm, VLM {e['np_vlm_x'] * 1e3:.1f} mm)")
    L += _table(["Design", "V (m/s)", "Sim `Cm_alpha`", "Sim surfaces `Cm_alpha`", "VLM `Cm_alpha`", "Sim NP x (mm)", "VLM NP x (mm)",
                 "NP diff (MAC)", "Sim margin (MAC)", "VLM margin (MAC)"], rows)
    L += _exceed(f"{NEUTRAL_POINT_TOL_MAC:g} mean chords on the neutral point", bad)
    ex["neutral_point"] = bad

    # --- Validator
    L += ["", "## Static margin the validator reports", "",
          "`soarsim.stability.stability_report` evaluates the model at its own reference cruise speed and fits `CL` and `Cm` through 0, 2 and 4 deg. "
          "The simulator column repeats the 0 to 4 deg difference at that speed. All margins are in mean chords of the validator's MAC.", ""]
    rows, bad = [], []
    for label, ss in speeds_by.items():
        r = d[label]
        if r["validator"] is None:
            continue
        e = next(x for x in ss if x["validator_speed"])
        v = r["validator"]
        diff = e["margin_sim"] - v["static_margin_mac"]
        diff_vlm = e["margin_vlm"] - v["static_margin_mac"]
        rows.append([f"`{label}`", _fmt(v["speed_mps"], 2), _fmt(v["static_margin_mac"], 3, True), _fmt(e["margin_sim"], 3, True),
                     _fmt(e["margin_vlm"], 3, True), _fmt(diff, 3, True), _fmt(diff_vlm, 3, True)])
        if abs(diff) > NEUTRAL_POINT_TOL_MAC:
            bad.append(f"`{label}`: the validator's margin differs from the simulator's own slopes by {diff:+.3f} mean chords")
        if abs(diff_vlm) > NEUTRAL_POINT_TOL_MAC:
            bad.append(f"`{label}`: the validator's margin differs from the VLM's by {diff_vlm:+.3f} mean chords")
    L += _table(["Design", "V (m/s)", "Validator margin", "Sim 0 to 4 deg margin", "VLM margin", "Sim minus validator", "VLM minus validator"], rows)
    L += _exceed(f"{NEUTRAL_POINT_TOL_MAC:g} mean chords on the static margin", bad)
    ex["validator_margin"] = bad

    # --- Lateral
    L += ["## Sideslip derivatives", "",
          "`Cl_beta` and `Cn_beta` per radian, from plus and minus 2 deg of sideslip at 2 deg of angle of attack, `Cl` normalised by the reference span and "
          "area, `Cn` likewise. Positive `Cn_beta` is nose into the wind and negative `Cl_beta` is roll away from the side the wind comes from. `CY_beta` is "
          "the side force coefficient slope.", ""]
    rows, bad = [], []
    for label, ss in speeds_by.items():
        r = d[label]
        for e in ss:
            if e["validator_speed"]:
                continue
            v = r["vlm"]["all"]
            s = e["sim"]
            agree_l = sign_agrees(s["Cl_beta"], v["Cl_beta"])
            agree_n = sign_agrees(s["Cn_beta"], v["Cn_beta"])
            rows.append([f"`{label}`", _fmt(e["speed_mps"], 2), _fmt(s["Cl_beta"], 4, True), _fmt(v["Cl_beta"], 4, True),
                         "yes" if agree_l else "NO", _fmt(s["Cn_beta"], 4, True), _fmt(v["Cn_beta"], 4, True), "yes" if agree_n else "NO",
                         _fmt(s["CY_beta"], 4, True), _fmt(v["CY_beta"], 4, True)])
            if not agree_l:
                bad.append(f"`{label}` at {e['speed_mps']:.2f} m/s: `Cl_beta` signs differ (simulator {s['Cl_beta']:+.4f}, VLM {v['Cl_beta']:+.4f})")
            if not agree_n:
                bad.append(f"`{label}` at {e['speed_mps']:.2f} m/s: `Cn_beta` signs differ (simulator {s['Cn_beta']:+.4f}, VLM {v['Cn_beta']:+.4f})")
    L += _table(["Design", "V (m/s)", "Sim `Cl_beta`", "VLM `Cl_beta`", "Sign agrees", "Sim `Cn_beta`", "VLM `Cn_beta`", "Sign agrees",
                 "Sim `CY_beta`", "VLM `CY_beta`"], rows)
    L += _exceed("a sign disagreement on `Cl_beta` or `Cn_beta`", bad)
    ex["sideslip_sign"] = bad

    # --- Induced drag
    L += ["## Induced drag", "",
          "Span efficiency `e = dCL^2 / (pi AR dCD)` from 0 to 4 deg, with CL and CD on the main wing's projected area and `AR` from the file. "
          "`Sim total` uses the simulator's whole drag (profile drag changes with angle too). `Sim induced` is the simulator with its section profile "
          "drag set to zero and the fuselage and pods removed, so its drag is the induced term of the lifting surface (the lift tilted by the trailing wake's downwash angle). `VLM` is the VLM's own drag. "
          "The ideal wing at the same CL has `e = 1` by definition. The last columns give the induced drag coefficient at 4 deg and the ideal "
          "`CL^2 / (pi AR)` at that model's own CL. The whole aircraft is used in each model, so the tail lifts and drags too.", ""]
    rows, bad = [], []
    for label, ss in speeds_by.items():
        for e in ss:
            if e["validator_speed"]:
                continue
            i = e["induced"]
            rel = i["e_sim_induced"] / i["e_vlm"] - 1.0 if math.isfinite(i["e_vlm"]) and i["e_vlm"] else float("nan")
            rows.append([f"`{label}`", _fmt(e["speed_mps"], 2), _fmt(i["e_sim_total"], 3), _fmt(i["e_sim_induced"], 3), _fmt(i["e_vlm"], 3),
                         _pct(rel) if math.isfinite(rel) else "n/a", _fmt(i["cd_ind_sim_4"] * 1e3, 2), _fmt(i["cd_vlm_4"] * 1e3, 2),
                         _fmt(i["cd_ideal_sim"] * 1e3, 2), _fmt(i["cd_ideal_vlm"] * 1e3, 2)])
            if math.isfinite(rel) and abs(rel) > SPAN_EFFICIENCY_TOL:
                bad.append(f"`{label}` at {e['speed_mps']:.2f} m/s: induced-only span efficiency is {100 * rel:+.1f} % of the VLM's "
                           f"({i['e_sim_induced']:.3f} against {i['e_vlm']:.3f})")
    L += _table(["Design", "V (m/s)", "e sim total", "e sim induced", "e VLM", "Sim induced vs VLM", "CDi sim (1e-3)", "CDi VLM (1e-3)",
                 "Ideal CDi sim CL (1e-3)", "Ideal CDi VLM CL (1e-3)"], rows)
    L += _exceed(f"{SPAN_EFFICIENCY_TOL * 100:g} % between the induced-only and VLM span efficiencies", bad)
    ex["induced_drag"] = bad

    # --- Wing alone
    L += ["## Main wing alone against analytic formulas", "",
          "Only the main wing is left in each model (the simulator with every other component detached). `CL_alpha` per radian on the file's projected area. "
          "Prandtl is `2 pi AR / (AR + 2)`. Helmbold with `a0 = 2 pi` is the inviscid one, and with the measured operating section slope `a0` (here with only the "
          "wing active) it is the viscous one. The last two columns compare the simulator with the VLM scaled by `a0 / 2 pi`, with the absolute and the operating "
          "slope. The threshold applies to the operating one.", ""]
    rows, bad = [], []
    for label, ss in speeds_by.items():
        for e in ss:
            if e["validator_speed"]:
                continue
            w = e["wing_alone"]
            rows.append([f"`{label}`", _fmt(e["speed_mps"], 2), _fmt(w["aspect_ratio"], 2), _fmt(w["section_slope"], 2), _fmt(w["sim"], 3), _fmt(w["vlm"], 3),
                         _fmt(w["vlm_scaled"], 3), _fmt(w["prandtl"], 3), _fmt(w["helmbold_2pi"], 3), _fmt(w["helmbold_section"], 3),
                         _pct(w["sim"] / w["vlm"] - 1.0), _pct(w["sim_vs_scaled_abs"]), _pct(w["sim_vs_scaled"])])
            if abs(w["sim_vs_scaled"]) > CL_ALPHA_TOL:
                bad.append(f"`{label}` at {e['speed_mps']:.2f} m/s: simulator wing-alone `CL_alpha` is {100 * w['sim_vs_scaled']:+.1f} % of the scaled VLM value")
    L += _table(["Design", "V (m/s)", "AR", "a0 op", "Sim", "VLM", "VLM scaled (op)", "Prandtl", "Helmbold 2 pi", "Helmbold a0", "Sim vs VLM",
                 "Sim vs VLM scaled (abs)", "Sim vs VLM scaled (op)"], rows)
    L += _exceed(f"{CL_ALPHA_TOL * 100:g} % on the scaled wing-alone `CL_alpha`", bad)
    ex["wing_alone"] = bad

    # --- Single surface
    L += ["## Isolated surfaces", "",
          "One surface at a time in each model, at the launch speed, the others removed (detached in the simulator, left out of the VLM). Slopes are per radian on "
          "that surface's own projected area: the lift slope for the main wing and tail, and for the fin the side-force slope with sideslip. `a0 op` is the "
          "operating section slope of the surface's strips with only that surface active: between the angles the polars are read at for 0 and 4 deg of angle "
          "of attack, or for the fin for minus and plus 2 deg of sideslip. `VLM scaled` is the VLM slope times `a0 op / 2 pi`, and the threshold applies to the last "
          "column (the `abs` column uses the plain 0 to 4 deg section slope). Helmbold is for a straight elliptic wing with that `a0`.", ""]
    rows, bad = [], []
    for label, r in d.items():
        for role, s_ in r["single_surface"].items():
            rows.append([f"`{label}`", role, f"`{s_['surface']}`", _fmt(s_["aspect_ratio"], 2), _fmt(s_["section_slope"], 2), _fmt(s_["sim_local"], 3),
                         _fmt(s_["vlm_local"], 3), _fmt(s_["vlm_scaled"], 3), _fmt(s_["helmbold_section"], 3), _pct(s_["sim_local"] / s_["vlm_local"] - 1.0),
                         _pct(s_["sim_vs_scaled_abs"]), _pct(s_["sim_vs_scaled"])])
            if abs(s_["sim_vs_scaled"]) > CL_ALPHA_TOL:
                bad.append(f"`{label}` {role} (`{s_['surface']}`, AR {s_['aspect_ratio']:.2f}): simulator slope {s_['sim_local']:.3f} is "
                           f"{100 * s_['sim_vs_scaled']:+.1f} % of the scaled VLM value {s_['vlm_scaled']:.3f}")
    L += _table(["Design", "Role", "Surface", "AR", "a0 op", "Sim", "VLM", "VLM scaled (op)", "Helmbold a0", "Sim vs VLM", "Sim vs VLM scaled (abs)",
                 "Sim vs VLM scaled (op)"], rows)
    L += _exceed(f"{CL_ALPHA_TOL * 100:g} % on the scaled single-surface slope", bad)
    ex["isolated_slope"] = bad

    L += ["### Lifting-line reduction factor", "",
          "The factor by which a surface's three-dimensional lifting surface reduces the section angle, independent of the section polar. For the VLM it is its slope "
          "over 2 pi. For the simulator it is `1 + C @ 1` from its own coupling matrix (built for a section slope of 2 pi), averaged by strip area, with only that surface "
          "active. Prandtl's `1 / (1 + 2 / AR)` and Helmbold's `a / 2 pi` for `a0 = 2 pi` are alongside. The last three columns check the split: the simulator's slope "
          "should be about the operating section slope times its reduction factor. The threshold applies to the simulator against the VLM, "
          f"{LL_REDUCTION_TOL * 100:g} % for a main wing or tailplane and {LL_REDUCTION_FIN_TOL * 100:g} % for a fin.", ""]
    rows, bad = [], []
    for label, r in d.items():
        for role, s_ in r["single_surface"].items():
            prod = s_["section_slope"] * s_["ll_sim"]
            tol = LL_REDUCTION_FIN_TOL if role == "fin" else LL_REDUCTION_TOL
            if abs(s_["ll_sim"] / s_["ll_vlm"] - 1.0) > tol:
                bad.append(f"`{label}` {role}: simulator reduction factor {s_['ll_sim']:.3f} is {100 * (s_['ll_sim'] / s_['ll_vlm'] - 1.0):+.1f} % of the VLM's {s_['ll_vlm']:.3f}")
            rows.append([f"`{label}`", role, _fmt(s_["aspect_ratio"], 2), _fmt(s_["ll_sim"], 3), _fmt(s_["ll_vlm"], 3), _fmt(s_["ll_prandtl"], 3),
                         _fmt(s_["ll_helmbold"], 3), _pct(s_["ll_sim"] / s_["ll_vlm"] - 1.0), _pct(s_["ll_sim"] / s_["ll_prandtl"] - 1.0),
                         _fmt(prod, 3), _fmt(s_["sim_local"], 3), _pct(prod / s_["sim_local"] - 1.0)])
    L += _table(["Design", "Role", "AR", "Sim", "VLM", "Prandtl", "Helmbold 2 pi", "Sim vs VLM", "Sim vs Prandtl", "a0 op x sim factor", "Sim slope",
                 "Product vs sim slope"], rows)
    L += _exceed("the reduction factor threshold", bad)
    ex["reduction_factor"] = bad

    L += ["### Signs of the single-surface derivatives", "",
          "A surface aft of the CG should give a negative `Cm_alpha`. A fin aft of the CG should give a positive `Cn_beta` and a negative `CY_beta`. "
          "These fix the signs of the moments by physics in both models, independently of how either defines its axes.", ""]
    rows, bad = [], []
    for label, r in d.items():
        for role, s_ in r["single_surface"].items():
            if role == "main":
                continue
            sim, vlm = s_["sim"], s_["vlm"]
            if role == "tail":
                keys = ("Cm_alpha",)
            else:
                keys = ("Cn_beta", "CY_beta", "Cl_beta")
            for key in keys:
                a, b = sim[key], vlm[key]
                rows.append([f"`{label}`", role, f"`{s_['surface']}`", _fmt(s_["aft_of_cg_m"] * 1e3, 0), f"`{key}`", _fmt(a, 4, True), _fmt(b, 4, True),
                             "yes" if sign_agrees(a, b) else "NO"])
                if not sign_agrees(a, b):
                    bad.append(f"`{label}` {role} `{key}`: simulator {a:+.4f}, VLM {b:+.4f}")
            if role == "tail" and not (sim["Cm_alpha"] < 0 and vlm["Cm_alpha"] < 0 and s_["aft_of_cg_m"] > 0):
                bad.append(f"`{label}` tail: `Cm_alpha` is not negative in both models for a surface aft of the CG")
            if role == "fin" and not (sim["Cn_beta"] > 0 and vlm["Cn_beta"] > 0 and sim["CY_beta"] < 0 and vlm["CY_beta"] < 0):
                bad.append(f"`{label}` fin: `Cn_beta` is not positive and `CY_beta` not negative in both models")
    L += _table(["Design", "Role", "Surface", "Aft of CG (mm)", "Derivative", "Sim", "VLM", "Sign agrees"], rows)
    L += _exceed("a sign disagreement or an unphysical sign for a single surface", bad)
    ex["single_surface"] = bad

    L += ["### Where the pitch stiffness comes from", "",
          "`Cm_alpha` and `CL_alpha` of the whole aircraft at the launch speed, split into the three surfaces alone (the tables above) and what is left, which is "
          "the interaction between surfaces (mainly the wing's downwash at the tail) and, in the simulator, the fuselage and pod forces.", ""]
    rows = []
    for label, r in d.items():
        e0 = r["speeds"][0]
        ss = r["single_surface"]
        for model, whole, key in (("sim", e0["sim"], "sim"), ("VLM", r["vlm"]["all"], "vlm")):
            parts = [ss[x][key]["Cm_alpha"] if x in ss else 0.0 for x in ("main", "tail", "fin")]
            cl_parts = [ss[x][key]["CL_alpha"] if x in ss else 0.0 for x in ("main", "tail", "fin")]
            rows.append([f"`{label}`", model, _fmt(whole["Cm_alpha"], 3, True), *[_fmt(v, 3, True) for v in parts],
                         _fmt(whole["Cm_alpha"] - sum(parts), 3, True), _fmt(whole["CL_alpha"], 3), _fmt(whole["CL_alpha"] - sum(cl_parts), 3, True)])
    L += _table(["Design", "Model", "`Cm_alpha` whole", "Main alone", "Tail alone", "Fin alone", "Interaction", "`CL_alpha` whole", "`CL_alpha` interaction"], rows)
    L.append("")

    # --- Conventions
    L += ["## Convention checks", ""]
    rows, bad = [], []
    for label, r in d.items():
        c = r["conventions"]
        e0 = r["speeds"][0]
        up_ok = e0["sim"]["CL_alpha"] > 0 and r["vlm"]["all"]["CL_alpha"] > 0
        rows.append([f"`{label}`", "yes" if up_ok else "NO", f"{c['sim_replication_max_abs_diff']:.2e}", f"{c['vlm_moment_recompute']['max_rel_diff']:.2e}",
                     f"{c['cg_difference_mm']:.3f}"])
        if not up_ok:
            bad.append(f"`{label}`: `CL_alpha` is not positive in both models")
        if c["sim_replication_max_abs_diff"] > 1e-9:
            bad.append(f"`{label}`: the replicated coefficient routine differs from `evaluate_uniform` by {c['sim_replication_max_abs_diff']:.2e}")
        if c["cg_difference_mm"] > 1e-3:
            bad.append(f"`{label}`: the simulator's CG differs from the validator's by {c['cg_difference_mm']:.3f} mm")
        if c["vlm_moment_recompute"]["max_rel_diff"] > 1e-6:
            bad.append(f"`{label}`: the VLM's reported moments differ from r x F of its panels by {c['vlm_moment_recompute']['max_rel_diff']:.2e}")
    L += _table(["Design", "`CL_alpha` positive in both", "Replicated sim routine vs `evaluate_uniform` (max abs)", "VLM moment vs r x F of its panels (max rel)", "Simulator CG vs validator CG (mm)"], rows)
    ss_tail = [(lab, r["single_surface"]["tail"]) for lab, r in d.items() if "tail" in r["single_surface"]]
    ss_fin = [(lab, r["single_surface"]["fin"]) for lab, r in d.items() if "fin" in r["single_surface"]]
    n_tail = sum(1 for _, t_ in ss_tail if t_["sim"]["Cm_alpha"] < 0 and t_["vlm"]["Cm_alpha"] < 0 and t_["aft_of_cg_m"] > 0)
    n_fin = sum(1 for _, f_ in ss_fin if f_["sim"]["Cn_beta"] > 0 and f_["vlm"]["Cn_beta"] > 0 and f_["sim"]["CY_beta"] < 0 and f_["vlm"]["CY_beta"] < 0)
    n_cl = sum(1 for r in d.values() if r["speeds"][0]["sim"]["Cl_beta"] < 0 and r["vlm"]["all"]["Cl_beta"] < 0)
    L += ["", f"Physical sign checks: the tail alone aft of the CG has negative `Cm_alpha` in both models for {n_tail} of {len(ss_tail)} designs. "
          f"The fin alone aft of the CG has positive `Cn_beta` and negative `CY_beta` in both models for {n_fin} of {len(ss_fin)} designs. "
          f"The whole aircraft has negative `Cl_beta` in both models (at the launch speed) for {n_cl} of {len(d)} designs.", ""]
    L += ["The VLM moment check converts the panel forces and vortex centres from geometry axes to body axes by (-x, y, -z), sums r x F about the "
          "reference point, and compares with the reported `Cl`, `Cm`, `Cn` times q S b or q S c. The replication check calls the coefficient routine used "
          "here and `AeroModel.evaluate_uniform` at one condition with no component detached."]
    L += _exceed("a convention check threshold", bad)
    ex["conventions"] = bad

    # --- Integrator
    if results["include_integrator"] and d:
        L += ["## Integrator", "",
              "Zero-aero flight: `simulate_flight(..., zero_aero=True)`, specific energy `g z + v^2 / 2` at the first and last telemetry rows. "
              "Time step: landing distance (downrange `x`, as the score uses) of the same design in `WindField()` (is_zero: "
              f"{next(iter(d.values()))['integrator']['wind_is_zero']}); the `calm` development profile has is_zero "
              f"{next(iter(d.values()))['integrator']['calm_profile_is_zero']}. Terminations and structural failures are listed because a flight that ends otherwise "
              "than at the ground, or breaks, is not comparable.", ""]
        rows, bad = [], []
        dts = results["dt_values"]
        for label, r in d.items():
            ig = r["integrator"]
            fl = ig["flights"]
            rows.append([f"`{label}`", f"{ig['energy_drift']:.2e}", *[_fmt(f["x_land_m"], 3) for f in fl], _pct(ig["landing_change"], 3),
                         ", ".join(sorted({f["termination"] + ("+break" if f["structural_failure"] else "") for f in fl})),
                         _fmt(fl[0]["flight_time_s"], 2)])
            if ig["energy_drift"] > ENERGY_DRIFT_TOL:
                bad.append(f"`{label}`: zero-aero energy drift is {ig['energy_drift']:.2e}")
            if ig["landing_change"] > LANDING_DT_TOL:
                bad.append(f"`{label}`: landing distance changes by {100 * ig['landing_change']:.2f} % between dt {dts[0]:g} and {dts[-1]:g}")
            if any(f["termination"] != "ground_contact" or f["structural_failure"] for f in fl):
                bad.append(f"`{label}`: a flight did not end at ground contact intact ({', '.join(f['termination'] for f in fl)})")
        L += _table(["Design", "Energy drift", *[f"x at dt {dt:g} (m)" for dt in dts], f"Change, dt {dts[0]:g} to {dts[-1]:g}", "Terminations", "Flight time (s)"], rows)
        L += _exceed("the energy drift, landing distance or termination thresholds", bad)
        ex["integrator"] = bad
    return "\n".join(L).rstrip() + "\n", ex


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------


def thresholds() -> dict[str, float]:
    return {
        "cl_alpha_tol": CL_ALPHA_TOL, "neutral_point_tol_mac": NEUTRAL_POINT_TOL_MAC, "geometry_tol_mm": GEOMETRY_TOL_MM,
        "landing_dt_tol": LANDING_DT_TOL, "energy_drift_tol": ENERGY_DRIFT_TOL, "span_efficiency_tol": SPAN_EFFICIENCY_TOL,
        "vlm_convergence_tol": VLM_CONVERGENCE_TOL, "ll_reduction_tol": LL_REDUCTION_TOL, "ll_reduction_fin_tol": LL_REDUCTION_FIN_TOL,
    }


def run_cross_validation_v2(
    out_md: str | Path | None = DEFAULT_OUT, *, root: str | Path = ".", designs: Sequence[tuple[str, str, str]] | None = None,
    include_integrator: bool = True, dt_values: Sequence[float] = DT_VALUES, verbose: bool = False,
) -> dict[str, Any]:
    """Run every check and write the report. Returns the numbers, the Markdown text and the generated exceedance lists."""
    root = Path(root)
    results: dict[str, Any] = {
        "designs": {}, "skipped": [], "thresholds": thresholds(), "vlm_span_res": VLM_SPAN_RES, "vlm_chord_res": VLM_CHORD_RES,
        "include_integrator": include_integrator, "dt_values": list(dt_values),
    }
    for label, path, cls in (designs if designs is not None else DESIGNS):
        case = _read_case(label, path, cls, root)
        if case is None:
            results["skipped"].append((path, "file not found"))
            continue
        try:
            if verbose:
                print(f"analysing {label} ...", flush=True)
            with redirect_stdout(io.StringIO()):
                results["designs"][label] = analyse_design(case, include_integrator=include_integrator, dt_values=dt_values)
        except Exception as exc:  # a design that cannot be analysed is listed, not tabulated
            results["skipped"].append((path, f"{type(exc).__name__}: {exc}"))
    md, ex = build_report(results)
    results["markdown"] = md
    results["exceedances"] = ex
    if out_md is not None:
        out = Path(out_md)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(md)
    return results


def main() -> None:
    res = run_cross_validation_v2(verbose=True)
    n = sum(len(v) for v in res["exceedances"].values())
    print(f"wrote {DEFAULT_OUT} ({len(res['designs'])} designs, {n} rows over a threshold)")


if __name__ == "__main__":
    main()
