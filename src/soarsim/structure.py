"""Stage 1 static structural verifier, mass/inertia integrator, and Stage 2 dynamic load solver."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional, Sequence

import numpy as np

from soarsim.classes import LEGACY_CLASSES, V2_CLASSES, class_violations, envelope_rules
from soarsim.materials import (
    BALLAST_DENSITY_KG_M3,
    FOAM_CORE_MIN_THICKNESS_M,
    COVERING_AREAL_DENSITY_KG_M2,
    FOAMBOARD_SHEET_THICKNESS_M,
    GRAVITY_MPS2,
    MAX_LENGTH_M,
    MAX_PRINT_WALL_M,
    MAX_RIB_SPACING_M,
    MAX_SPAN_M,
    MIN_BOOM_DIM_M,
    MIN_LE_TE_DIM_M,
    MIN_POD_WALL_M,
    MIN_PRINT_WALL_M,
    MIN_RIB_SPACING_M,
    MIN_RIB_THICKNESS_M,
    MIN_SPAR_DIM_M,
    MIN_WALL_THICKNESS_M,
    SKIN_CLEARANCE_M,
    get_construction_profile,
    get_material,
    max_launch_speed,
)
from soarsim.schema import (
    AirfoilSpec,
    BoomSpec,
    CrossSectionShape,
    Design,
    DesignErrors,
    GliderDesignV2,
    LiftingSurfaceSpec,
    body_to_frame,
)

# ---------------------------------------------------------------------------
# Lightweight built-in airfoil geometry helper (fallback if no external
# airfoil_validator callable is supplied)
# ---------------------------------------------------------------------------


def _naca4_coords(code: str, n_points_per_side: int = 41) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (x_grid, y_upper, y_lower) on [0, 1] for a 4-digit NACA airfoil."""
    m = int(code[0]) / 100.0
    p = int(code[1]) / 10.0
    t = int(code[2:]) / 100.0

    beta = np.linspace(0.0, math.pi, n_points_per_side)
    x = 0.5 * (1.0 - np.cos(beta))
    yt = (
        5.0
        * t
        * (
            0.2969 * np.sqrt(x)
            - 0.1260 * x
            - 0.3516 * x**2
            + 0.2843 * x**3
            - 0.1036 * x**4
        )
    )

    if m == 0.0 or p == 0.0:
        yc = np.zeros_like(x)
        dyc = np.zeros_like(x)
    else:
        yc = np.where(
            x < p,
            (m / p**2) * (2.0 * p * x - x**2),
            (m / (1.0 - p) ** 2) * ((1.0 - 2.0 * p) + 2.0 * p * x - x**2),
        )
        dyc = np.where(
            x < p,
            (2.0 * m / p**2) * (p - x),
            (2.0 * m / (1.0 - p) ** 2) * (p - x),
        )
    theta = np.arctan(dyc)
    yu = yc + yt * np.cos(theta)
    yl = yc - yt * np.cos(theta)
    return x, yu, yl


def _cst_coords(
    upper: Sequence[float],
    lower: Sequence[float],
    te_thickness_frac: float = 0.0,
    n_points_per_side: int = 41,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Evaluate CST upper/lower coordinates on cosine-spaced x in [0, 1]."""
    beta = np.linspace(0.0, math.pi, n_points_per_side)
    x = 0.5 * (1.0 - np.cos(beta))
    class_fn = np.sqrt(np.maximum(x, 0.0)) * (1.0 - x)

    def _bernstein_sum(weights: Sequence[float]) -> np.ndarray:
        n = len(weights) - 1
        s = np.zeros_like(x)
        for i, w in enumerate(weights):
            binom = math.comb(n, i)
            s += w * binom * (x**i) * ((1.0 - x) ** (n - i))
        return s

    yu = class_fn * _bernstein_sum(upper) + 0.5 * te_thickness_frac * x
    yl = class_fn * _bernstein_sum(lower) - 0.5 * te_thickness_frac * x
    return x, yu, yl


def _raw_coords_profile(
    coords: Sequence[tuple[float, float]],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Extract normalized (x_grid, y_upper, y_lower) from raw closed (x, y) coords."""
    pts = np.asarray(coords, dtype=float)
    x_min = float(np.min(pts[:, 0]))
    x_max = float(np.max(pts[:, 0]))
    chord = x_max - x_min
    if chord <= 1e-9:
        raise ValueError("Airfoil coordinates have zero chord")
    pts = (pts - np.array([x_min, 0.0])) / chord

    le_idx = int(np.argmin(pts[:, 0]))
    # Split at LE into two halves; identify upper vs lower by mean y
    seg1 = pts[: le_idx + 1][::-1]  # LE -> start
    seg2 = pts[le_idx:]  # LE -> end
    if len(seg1) < 2 or len(seg2) < 2:
        # Closed loop starting at LE or non-standard ordering: sort by y relative to chord line
        raise ValueError("Airfoil coordinates must trace TE -> upper -> LE -> lower -> TE (or reverse)")

    x_grid = np.linspace(0.0, 1.0, 65)
    # Sort each half monotonically by x
    s1 = seg1[np.argsort(seg1[:, 0])]
    s2 = seg2[np.argsort(seg2[:, 0])]
    y1 = np.interp(x_grid, s1[:, 0], s1[:, 1])
    y2 = np.interp(x_grid, s2[:, 0], s2[:, 1])
    if float(np.mean(y1)) >= float(np.mean(y2)):
        yu, yl = y1, y2
    else:
        yu, yl = y2, y1
    return x_grid, yu, yl


@dataclass(frozen=True)
class AirfoilGeometrySummary:
    """Geometric properties of a normalized unit-chord airfoil."""

    valid: bool
    errors: list[str]
    x_grid: np.ndarray
    y_upper: np.ndarray
    y_lower: np.ndarray
    area_frac: float
    max_thickness_frac: float

    def thickness_at(self, x_frac: float) -> float:
        xf = float(np.clip(x_frac, 0.0, 1.0))
        t_arr = np.maximum(0.0, self.y_upper - self.y_lower)
        return float(np.interp(xf, self.x_grid, t_arr))


def _builtin_airfoil_summary(spec: AirfoilSpec) -> AirfoilGeometrySummary:
    """Evaluate basic airfoil geometry & thickness bounds without external NeuralFoil."""
    errors: list[str] = []
    try:
        if spec.naca4 is not None:
            x, yu, yl = _naca4_coords(spec.naca4)
        elif spec.cst_upper is not None and spec.cst_lower is not None:
            x, yu, yl = _cst_coords(spec.cst_upper, spec.cst_lower, spec.te_thickness_frac)
        elif spec.coordinates is not None:
            x, yu, yl = _raw_coords_profile(spec.coordinates)
        else:
            raise ValueError("Empty AirfoilSpec")
    except Exception as exc:
        x = np.linspace(0.0, 1.0, 41)
        z = np.zeros_like(x)
        return AirfoilGeometrySummary(
            valid=False,
            errors=[f"Invalid airfoil geometry: {exc}"],
            x_grid=x,
            y_upper=z,
            y_lower=z,
            area_frac=0.0,
            max_thickness_frac=0.0,
        )

    thickness = yu - yl
    if float(np.min(thickness[1:-1])) < -1e-4:
        errors.append("Airfoil self-intersects (upper surface drops below lower surface)")
    max_t = float(np.max(thickness))
    if max_t < 0.03 or max_t > 0.25:
        errors.append(f"Airfoil max thickness-to-chord t/c={max_t:.4f} outside [0.03, 0.25]")
    area_frac = float(np.trapezoid(np.maximum(thickness, 0.0), x))
    return AirfoilGeometrySummary(
        valid=len(errors) == 0,
        errors=errors,
        x_grid=x,
        y_upper=yu,
        y_lower=yl,
        area_frac=area_frac,
        max_thickness_frac=max_t,
    )


def _adapt_external_airfoil_check(
    spec: AirfoilSpec,
    external_result: Any,
    fallback: AirfoilGeometrySummary,
) -> AirfoilGeometrySummary:
    """Adapt result from an external airfoil_validator callable (object or dict)."""
    if isinstance(external_result, dict):
        valid = bool(external_result.get("valid", True))
        errs = list(external_result.get("errors", []))
        t_fn = external_result.get("thickness_at")
        area = float(external_result.get("area_frac", fallback.area_frac))
        max_t = float(external_result.get("max_thickness_frac", fallback.max_thickness_frac))
    else:
        valid = bool(getattr(external_result, "valid", True))
        errs = list(getattr(external_result, "errors", []))
        t_fn = getattr(external_result, "thickness_at", None)
        area = float(getattr(external_result, "area_frac", fallback.area_frac))
        max_t = float(getattr(external_result, "max_thickness_frac", fallback.max_thickness_frac))

    if callable(t_fn):
        xg = fallback.x_grid
        t_vals = np.array([float(t_fn(float(xi))) for xi in xg], dtype=float)
        mid = 0.5 * (fallback.y_upper + fallback.y_lower)
        yu = mid + 0.5 * t_vals
        yl = mid - 0.5 * t_vals
        max_t = float(np.max(t_vals))
        area = float(np.trapezoid(np.maximum(t_vals, 0.0), xg))
    else:
        xg = fallback.x_grid
        yu = fallback.y_upper
        yl = fallback.y_lower

    return AirfoilGeometrySummary(
        valid=valid,
        errors=errs,
        x_grid=xg,
        y_upper=yu,
        y_lower=yl,
        area_frac=area,
        max_thickness_frac=max_t,
    )


# ---------------------------------------------------------------------------
# Section geometry from the airfoil outline (design v2 foam cores, sheeting and D-boxes)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SectionProps:
    """Solid-section properties of a unit-chord outline. `i_flap` is about the chordwise axis through
    the centroid and `i_chord` about the vertical axis through it. `centroid_x` is from the leading
    edge, aft positive, and `centroid_y` from the chord line. Area scales with chord^2, second
    moments with chord^4 and lengths with chord."""

    area: float
    centroid_x: float
    centroid_y: float
    i_flap: float
    i_chord: float
    max_thickness: float

    def scaled(self, chord: float) -> SectionProps:
        return SectionProps(self.area * chord**2, self.centroid_x * chord, self.centroid_y * chord,
                            self.i_flap * chord**4, self.i_chord * chord**4, self.max_thickness * chord)

    @staticmethod
    def mean(parts: Sequence[SectionProps]) -> SectionProps:
        return SectionProps(*(float(np.mean([getattr(p, f) for p in parts])) for f in SectionProps.__dataclass_fields__))


@dataclass(frozen=True)
class PartGeometry:
    """The outline ahead of the chord fraction `x_f` of a unit chord, with the section closed by a
    vertical line at `x_f` (for the whole outline, `x_f` = 1 closes the trailing edge). `area` is the
    enclosed area, `arc_upper` and `arc_lower` the outline lengths from the leading edge, `thickness`
    the section thickness at `x_f` and `max_thickness` the largest ahead of it. The line integrals run
    over the upper and lower outline only: `y1` = integral of y ds, `y2` of y^2 ds, `x1` of x ds and
    `x2` of x^2 ds, with y from the chord line and x from the leading edge. Scaling by a chord c:
    area c^2, arcs and thicknesses c, `y1` and `x1` c^2, `y2` and `x2` c^3 (`x_f` stays a fraction)."""

    x_f: float
    area: float
    arc_upper: float
    arc_lower: float
    thickness: float
    max_thickness: float
    y1: float
    y2: float
    x1: float
    x2: float

    @property
    def arc(self) -> float:
        return self.arc_upper + self.arc_lower

    def scaled(self, chord: float) -> PartGeometry:
        return PartGeometry(self.x_f, self.area * chord**2, self.arc_upper * chord, self.arc_lower * chord,
                            self.thickness * chord, self.max_thickness * chord, self.y1 * chord**2,
                            self.y2 * chord**3, self.x1 * chord**2, self.x2 * chord**3)

    @staticmethod
    def mean(parts: Sequence[PartGeometry]) -> PartGeometry:
        return PartGeometry(*(float(np.mean([getattr(p, f) for p in parts])) for f in PartGeometry.__dataclass_fields__))


def _polygon_moments(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float, float, float]:
    """Area, centroid and second moments about the origin (integral y^2 dA, integral x^2 dA) of a
    closed polygon, by the shoelace formulas. The vertex order may be either way round."""
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    cross = x * y1 - x1 * y
    signed = 0.5 * float(np.sum(cross))
    sign = 1.0 if signed >= 0 else -1.0
    area = abs(signed)
    cx = sign * float(np.sum((x + x1) * cross)) / (6 * area)
    cy = sign * float(np.sum((y + y1) * cross)) / (6 * area)
    ixx = sign * float(np.sum((y * y + y * y1 + y1 * y1) * cross)) / 12
    iyy = sign * float(np.sum((x * x + x * x1 + x1 * x1) * cross)) / 12
    return area, cx, cy, ixx, iyy


def _line_integrals(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float, float, float]:
    """Length and the integrals of y, y^2, x and x^2 ds along a polyline (exact for straight segments)."""
    seg = np.hypot(np.diff(x), np.diff(y))
    x0, x1, y0, y1 = x[:-1], x[1:], y[:-1], y[1:]
    return (float(seg.sum()), float(np.sum(seg * (y0 + y1) / 2)), float(np.sum(seg * (y0**2 + y0 * y1 + y1**2) / 3)),
            float(np.sum(seg * (x0 + x1) / 2)), float(np.sum(seg * (x0**2 + x0 * x1 + x1**2) / 3)))


class SectionGeometry:
    """Cached unit-chord geometry of one airfoil outline, from its upper and lower coordinates on a
    shared increasing x grid that runs from the leading edge to the trailing edge."""

    def __init__(self, x: np.ndarray, y_upper: np.ndarray, y_lower: np.ndarray):
        self.x, self.y_upper, self.y_lower = x, y_upper, y_lower
        self._ahead: dict[float, PartGeometry] = {}
        self.props = self._section()

    def thickness_at(self, x_f: float) -> float:
        return float(np.interp(x_f, self.x, np.maximum(0.0, self.y_upper - self.y_lower)))

    def _clipped(self, x_f: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        if x_f >= self.x[-1]:
            return self.x, self.y_upper, self.x, self.y_lower
        k = int(np.count_nonzero(self.x < x_f))
        xs = np.append(self.x[:k], x_f)
        return (xs, np.append(self.y_upper[:k], np.interp(x_f, self.x, self.y_upper)),
                xs, np.append(self.y_lower[:k], np.interp(x_f, self.x, self.y_lower)))

    def _polygon(self, x_f: float) -> tuple[float, float, float, float, float]:
        xu, yu, xl, yl = self._clipped(x_f)
        return _polygon_moments(np.concatenate([xu, xl[::-1]]), np.concatenate([yu, yl[::-1]]))

    def _section(self) -> SectionProps:
        area, cx, cy, ixx, iyy = self._polygon(float(self.x[-1]))
        return SectionProps(area, cx, cy, ixx - area * cy**2, iyy - area * cx**2,
                            float(np.max(self.y_upper - self.y_lower)))

    def ahead(self, x_f: float) -> PartGeometry:
        """The outline from the leading edge to the chord fraction `x_f` (cached)."""
        x_f = min(float(x_f), float(self.x[-1]))
        if x_f not in self._ahead:
            xu, yu, xl, yl = self._clipped(x_f)
            (arc_u, y1u, y2u, x1u, x2u), (arc_l, y1l, y2l, x1l, x2l) = _line_integrals(xu, yu), _line_integrals(xl, yl)
            keep = self.x <= x_f
            span = np.append(self.y_upper[keep] - self.y_lower[keep], self.thickness_at(x_f))
            self._ahead[x_f] = PartGeometry(
                x_f, self._polygon(x_f)[0], arc_u, arc_l, self.thickness_at(x_f), float(np.max(span)),
                y1u + y1l, y2u + y2l, x1u + x1l, x2u + x2l)
        return self._ahead[x_f]


_SECTION_CACHE: dict[bytes, SectionGeometry] = {}


def section_geometry(summary: AirfoilGeometrySummary) -> SectionGeometry:
    """Unit-chord outline geometry of an airfoil summary, cached on its coordinates."""
    x, yu, yl = (np.ascontiguousarray(a, dtype=float) for a in (summary.x_grid, summary.y_upper, summary.y_lower))
    key = x.tobytes() + yu.tobytes() + yl.tobytes()
    if key not in _SECTION_CACHE:
        _SECTION_CACHE[key] = SectionGeometry(x, yu, yl)
    return _SECTION_CACHE[key]


# ---------------------------------------------------------------------------
# Cross-section mechanics helpers
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CrossSectionProps:
    """Area, second moments of area, and extreme fiber distances."""

    area_m2: float
    ixx_area_m4: float  # torsional / polar-like reference
    iyy_area_m4: float  # bending about local chordwise/width axis (resists normal/z load)
    izz_area_m4: float  # bending about local normal/height axis (resists drag/y load)
    c_height_m: float  # half-height (extreme fiber for iyy bending)
    c_width_m: float  # half-width (extreme fiber for izz bending)
    shear_coeff: float


def compute_cross_section(
    shape: CrossSectionShape,
    width_m: float,
    height_m: float,
    wall_thickness_m: Optional[float] = None,
) -> CrossSectionProps:
    """Exact cross-section properties for solid/hollow rectangular or circular sections."""
    if shape == "solid_rect":
        area = width_m * height_m
        iyy = (width_m * height_m**3) / 12.0
        izz = (height_m * width_m**3) / 12.0
        ixx = iyy + izz
        return CrossSectionProps(
            area_m2=area,
            ixx_area_m4=ixx,
            iyy_area_m4=iyy,
            izz_area_m4=izz,
            c_height_m=0.5 * height_m,
            c_width_m=0.5 * width_m,
            shear_coeff=1.5,
        )
    if shape == "hollow_rect":
        t = float(wall_thickness_m or 0.0)
        wi = max(0.0, width_m - 2.0 * t)
        hi = max(0.0, height_m - 2.0 * t)
        area = width_m * height_m - wi * hi
        iyy = (width_m * height_m**3 - wi * hi**3) / 12.0
        izz = (height_m * width_m**3 - hi * wi**3) / 12.0
        ixx = iyy + izz
        return CrossSectionProps(
            area_m2=area,
            ixx_area_m4=ixx,
            iyy_area_m4=iyy,
            izz_area_m4=izz,
            c_height_m=0.5 * height_m,
            c_width_m=0.5 * width_m,
            shear_coeff=1.5,
        )
    if shape == "solid_circle":
        ro = 0.5 * width_m
        area = math.pi * ro**2
        i_bend = 0.25 * math.pi * ro**4
        ixx = 0.5 * math.pi * ro**4
        return CrossSectionProps(
            area_m2=area,
            ixx_area_m4=ixx,
            iyy_area_m4=i_bend,
            izz_area_m4=i_bend,
            c_height_m=ro,
            c_width_m=ro,
            shear_coeff=4.0 / 3.0,
        )
    if shape == "hollow_circle":
        t = float(wall_thickness_m or 0.0)
        ro = 0.5 * width_m
        ri = max(0.0, ro - t)
        area = math.pi * (ro**2 - ri**2)
        i_bend = 0.25 * math.pi * (ro**4 - ri**4)
        ixx = 0.5 * math.pi * (ro**4 - ri**4)
        return CrossSectionProps(
            area_m2=area,
            ixx_area_m4=ixx,
            iyy_area_m4=i_bend,
            izz_area_m4=i_bend,
            c_height_m=ro,
            c_width_m=ro,
            shear_coeff=2.0,
        )
    raise ValueError(f"Unsupported cross-section shape: {shape!r}")


def _orthonormal_basis_from_x(axis: np.ndarray, ref_up: np.ndarray | None = None) -> np.ndarray:
    """Return 3x3 rotation matrix R=[u, v, w] with u along `axis`."""
    u = axis / np.linalg.norm(axis)
    if ref_up is None:
        ref = np.array([0.0, 0.0, -1.0]) if abs(u[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    else:
        ref = ref_up
    v = np.cross(ref, u)
    norm_v = np.linalg.norm(v)
    if norm_v < 1e-9:
        ref = np.array([0.0, 1.0, 0.0]) if abs(u[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
        v = np.cross(ref, u)
        norm_v = np.linalg.norm(v)
    v = v / norm_v
    w = np.cross(u, v)
    return np.column_stack([u, v, w])


def _rod_inertia_world(
    mass: float,
    length: float,
    cs: CrossSectionProps,
    basis: np.ndarray,
) -> np.ndarray:
    """Compute 3x3 inertia tensor about element centroid in body frame."""
    if mass <= 0.0 or cs.area_m2 <= 0.0:
        return np.zeros((3, 3), dtype=float)
    # Local coordinates: column 0 is along rod axis (u), column 1 is width/v, column 2 is height/w
    ixx_local = mass * (cs.ixx_area_m4 / cs.area_m2)
    iyy_local = mass * (length**2 / 12.0 + cs.iyy_area_m4 / cs.area_m2)
    izz_local = mass * (length**2 / 12.0 + cs.izz_area_m4 / cs.area_m2)
    i_local = np.diag([ixx_local, iyy_local, izz_local])
    return basis @ i_local @ basis.T


def _segment_to_segment_distance(
    p1: np.ndarray,
    p2: np.ndarray,
    q1: np.ndarray,
    q2: np.ndarray,
) -> float:
    """Exact minimum Euclidean distance between two 3D line segments [p1, p2] and [q1, q2]."""
    d1 = p2 - p1
    d2 = q2 - q1
    r = p1 - q1
    a = float(np.dot(d1, d1))
    e = float(np.dot(d2, d2))
    f = float(np.dot(d2, r))

    if a <= 1e-12 and e <= 1e-12:
        return float(np.linalg.norm(r))
    if a <= 1e-12:
        s = 0.0
        t = float(np.clip(f / e, 0.0, 1.0))
    else:
        c = float(np.dot(d1, r))
        if e <= 1e-12:
            t = 0.0
            s = float(np.clip(-c / a, 0.0, 1.0))
        else:
            b = float(np.dot(d1, d2))
            denom = a * e - b * b
            if denom > 1e-12:
                s = float(np.clip((b * f - c * e) / denom, 0.0, 1.0))
            else:
                s = 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t = 0.0
                s = float(np.clip(-c / a, 0.0, 1.0))
            elif t > 1.0:
                t = 1.0
                s = float(np.clip((b - c) / a, 0.0, 1.0))

    closest = (p1 + s * d1) - (q1 + t * d2)
    return float(np.linalg.norm(closest))


def _point_to_segment_fraction(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """Return (distance, closest_fraction_in_0_1) from point p to segment [a, b]."""
    ab = b - a
    denom = float(np.dot(ab, ab))
    if denom <= 1e-12:
        return float(np.linalg.norm(p - a)), 0.0
    frac = float(np.clip(np.dot(p - a, ab) / denom, 0.0, 1.0))
    dist = float(np.linalg.norm(p - (a + frac * ab)))
    return dist, frac


# ---------------------------------------------------------------------------
# Precomputed Structural Geometry & Mass Model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MassElement:
    """Discrete structural mass element for inertia integration & Stage 2 inertial relief."""

    component_id: str  # e.g. "boom:fuselage", "surface:main_wing:right", "ballast:nose"
    mass_kg: float
    centroid_m: np.ndarray
    inertia_local_kg_m2: np.ndarray  # 3x3 about element centroid in body frame
    span_s_m: float = 0.0  # distance along component axis from root/start


@dataclass(frozen=True)
class SparStation:
    """Discretized spar station for Stage 2 tip-to-root bending & shear integration."""

    station_pos_m: np.ndarray
    span_s_m: float
    span_axis: np.ndarray  # unit vector root -> tip along panel
    normal_up: np.ndarray  # unit vector pointing toward upper skin
    chord_fwd: np.ndarray  # unit vector pointing toward LE (approx +x)


@dataclass(frozen=True)
class SurfaceSideModel:
    """Structural representation of one side ('right', 'left', or 'single') of a surface."""

    component_id: str  # e.g. "main_wing:right"
    surface_name: str
    side: str  # "right" | "left" | "single"
    parent_name: str
    root_attach_pos_m: np.ndarray
    station_le_m: np.ndarray  # (N_sec, 3)
    station_te_m: np.ndarray  # (N_sec, 3)
    station_chords_m: np.ndarray  # (N_sec,)
    station_twists_deg: np.ndarray  # (N_sec,)
    spar_stations: list[SparStation]
    spar_material: str
    spar_cs: CrossSectionProps
    planform_area_m2: float
    total_span_m: float
    elements: list[MassElement]
    extra_ei_bend_nm2: float = 0.0
    build_method: str | None = None  # design v2: the surface's own method, None means the design's


@dataclass(frozen=True)
class BoomModel:
    """Structural representation of a fuselage/tail boom."""

    component_id: str  # e.g. "boom:fuselage"
    name: str
    start_m: np.ndarray
    end_m: np.ndarray
    length_m: float
    axis: np.ndarray
    basis: np.ndarray
    material: str
    cs: CrossSectionProps
    mass_kg: float
    centroid_m: np.ndarray
    inertia_local_kg_m2: np.ndarray
    parent_name: Optional[str]


@dataclass(frozen=True)
class BallastModel:
    """Structural representation of a compact lead ballast mass."""

    component_id: str
    name: str
    parent_boom: str
    mass_kg: float
    position_m: np.ndarray
    frac_along_boom: float
    inertia_local_kg_m2: np.ndarray


@dataclass(frozen=True)
class PodModel:
    """Structural & aerodynamic representation of a streamlined hollow fuselage pod."""

    component_id: str
    name: str
    parent_boom: str
    centroid_m: np.ndarray
    axis: np.ndarray
    length_m: float
    max_diameter_m: float
    wall_thickness_m: float
    material: str
    wetted_area_m2: float
    frontal_area_m2: float
    mass_kg: float
    inertia_local_kg_m2: np.ndarray


@dataclass
class StructuralModel:
    """Precomputed discrete structural model for flight sim & dynamic stress evaluation."""

    primary_boom_name: str
    booms: dict[str, BoomModel]
    surface_sides: dict[tuple[str, str], SurfaceSideModel]
    ballasts: list[BallastModel]
    all_elements: list[MassElement]
    total_mass_kg: float
    cg_m: np.ndarray
    inertia_kg_m2: np.ndarray
    bounding_vertices: list[tuple[float, float, float]]
    pods: list[PodModel] = field(default_factory=list)
    construction: str = "balsa_rib"
    frame: Any = None


@dataclass
class ValidationResult:
    """Result returned by Stage 1 static verifier `validate_design`."""

    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    mass_kg: float = 0.0
    cg_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    inertia_kg_m2: list[list[float]] = field(
        default_factory=lambda: [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
    )
    max_launch_speed_mps: float = 0.0
    span_m: float = 0.0
    length_m: float = 0.0
    height_m: float = 0.0
    total_wing_area_m2: float = 0.0
    bounding_vertices: list[tuple[float, float, float]] = field(default_factory=list)
    component_masses: dict[str, float] = field(default_factory=dict)
    structural_model: Optional[StructuralModel] = None


@dataclass(frozen=True)
class ComponentLoad:
    """Peak stress state for a single structural component (surface side or boom)."""

    component: str
    surface_name: Optional[str]
    side: Optional[str]
    span_station_m: float
    span_fraction: float
    bending_moment_nm: float
    shear_force_n: float
    bending_stress_pa: float
    shear_stress_pa: float
    stress_ratio: float
    failure_mode: str  # "ok" | "bending" | "shear"
    layer: str = "spar"  # v2 only: which section layer governed


@dataclass
class StructuralLoadResult:
    """Result returned by Stage 2 dynamic load solver `evaluate_structural_loads`."""

    peak_stress_ratio: float
    peak_component: str
    failed_components: list[ComponentLoad] = field(default_factory=list)
    loads: dict[str, ComponentLoad] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Mass / Inertia Aggregation
# ---------------------------------------------------------------------------


def aggregate_mass_properties(
    elements: Sequence[MassElement],
) -> tuple[float, np.ndarray, np.ndarray]:
    """Compute exact (total_mass_kg, cg_m, 3x3 inertia_kg_m2) via parallel-axis theorem."""
    total_mass = sum(el.mass_kg for el in elements)
    if total_mass <= 0.0:
        return 0.0, np.zeros(3, dtype=float), np.zeros((3, 3), dtype=float)

    cg = sum(el.mass_kg * el.centroid_m for el in elements) / total_mass
    inertia = np.zeros((3, 3), dtype=float)
    eye3 = np.eye(3, dtype=float)
    for el in elements:
        d = el.centroid_m - cg
        d_sq = float(np.dot(d, d))
        inertia += el.inertia_local_kg_m2 + el.mass_kg * (d_sq * eye3 - np.outer(d, d))
    # Symmetrize against floating-point drift
    inertia = 0.5 * (inertia + inertia.T)
    return float(total_mass), cg, inertia


def compute_active_mass_properties(
    model: StructuralModel,
    detached_components: set[str] | None = None,
) -> tuple[float, np.ndarray, np.ndarray]:
    """Recompute (mass_kg, cg_m, inertia_kg_m2) excluding detached components."""
    if not detached_components:
        return model.total_mass_kg, model.cg_m.copy(), model.inertia_kg_m2.copy()
    active_els = [el for el in model.all_elements if el.component_id not in detached_components]
    return aggregate_mass_properties(active_els)


# ---------------------------------------------------------------------------
# Surface Geometry Builder
# ---------------------------------------------------------------------------


def _build_station_geometry(
    surface: LiftingSurfaceSpec,
    root_le: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute starboard/primary station LE, TE, chords, and total twists (deg)."""
    n_sec = len(surface.sections)
    le_pts = np.zeros((n_sec, 3), dtype=float)
    te_pts = np.zeros((n_sec, 3), dtype=float)
    chords = np.zeros(n_sec, dtype=float)
    twists = np.zeros(n_sec, dtype=float)

    le_pts[0] = root_le
    for k in range(1, n_sec):
        sec = surface.sections[k]
        dih = math.radians(sec.dihedral_deg)
        swp = math.radians(sec.sweep_deg)
        dx = -sec.length_m * math.tan(swp)
        dy = sec.length_m * math.cos(dih)
        dz = -sec.length_m * math.sin(dih)
        le_pts[k] = le_pts[k - 1] + np.array([dx, dy, dz], dtype=float)

    for k, sec in enumerate(surface.sections):
        chords[k] = sec.chord_m
        twists[k] = surface.incidence_deg + sec.twist_deg
        # Determine local dihedral for twist axis orientation
        if k == 0:
            dih_deg = surface.sections[1].dihedral_deg if n_sec > 1 else sec.dihedral_deg
        else:
            dih_deg = sec.dihedral_deg
        dih = math.radians(dih_deg)
        # Local upward normal perpendicular to span & x-axis
        e_up_local = np.array([0.0, -math.sin(dih), -math.cos(dih)], dtype=float)
        theta = math.radians(twists[k])
        # Positive twist raises LE relative to TE (rotates TE down along -e_up_local)
        chord_aft_dir = -math.cos(theta) * np.array([1.0, 0.0, 0.0]) - math.sin(theta) * e_up_local
        te_pts[k] = le_pts[k] + sec.chord_m * chord_aft_dir

    return le_pts, te_pts, chords, twists


def _mirror_points_y(pts: np.ndarray) -> np.ndarray:
    """Mirror (N, 3) points across y = 0."""
    out = pts.copy()
    out[:, 1] = -out[:, 1]
    return out


def _interpolate_surface_station(
    le_pts: np.ndarray,
    te_pts: np.ndarray,
    station_frac: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Interpolate LE and TE along normalized cumulative panel span fraction in [0, 1]."""
    seg_lens = np.linalg.norm(np.diff(le_pts, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg_lens)])
    total = float(cum[-1])
    if total <= 1e-12:
        return le_pts[0].copy(), te_pts[0].copy()
    target = float(np.clip(station_frac, 0.0, 1.0)) * total
    idx = int(np.searchsorted(cum, target, side="right")) - 1
    idx = max(0, min(idx, len(le_pts) - 2))
    local_len = float(cum[idx + 1] - cum[idx])
    u = 0.0 if local_len <= 1e-12 else (target - float(cum[idx])) / local_len
    le = (1.0 - u) * le_pts[idx] + u * le_pts[idx + 1]
    te = (1.0 - u) * te_pts[idx] + u * te_pts[idx + 1]
    return le, te


def _build_surface_side_model(
    surface: LiftingSurfaceSpec,
    side: str,
    le_pts: np.ndarray,
    te_pts: np.ndarray,
    chords: np.ndarray,
    twists: np.ndarray,
    airfoils: list[AirfoilGeometrySummary],
    include_root_rib: bool = True,
    construction: str = "balsa_rib",
    spar_points: np.ndarray | None = None,
    has_spar: bool = True,
    lookup: Callable[[str], Any] = get_material,
    covering_kg_m2: float = COVERING_AREAL_DENSITY_KG_M2,
    edge_material: str = "balsa",
    spar_name: str | None = None,
    plate_areal_kg_m2: float | None = None,
    foam_core: tuple[float, float] | None = None,
    dbox_areal_kg_m2: float | None = None,
    section_fractions: Sequence[float] | None = None,
) -> SurfaceSideModel:
    """Discretize one side of a lifting surface into exact structural elements.

    The defaults are design v1. Design v2 passes its own material `lookup`, the `covering_kg_m2` per
    side, the wood (`edge_material`) of the ribs and leading and trailing edge strips, and the stock
    name of the spar (`spar_name`) because `StructureSpec` only holds the six v1 names."""
    st = surface.structure
    balsa = lookup(edge_material)
    foam_mat = lookup("foamboard")
    shell_mat = lookup(st.shell_material)
    spar_mat = lookup(spar_name or st.spar_material)
    spar_cs = compute_cross_section(
        st.spar_shape,
        st.spar_width_m,
        st.spar_height_m or st.spar_width_m,
        st.spar_wall_thickness_m,
    )
    le_area = st.le_width_m * st.le_height_m
    te_area = st.te_width_m * st.te_height_m
    le_cs = compute_cross_section("solid_rect", st.le_width_m, st.le_height_m)
    te_cs = compute_cross_section("solid_rect", st.te_width_m, st.te_height_m)

    comp_id = f"surface:{surface.name}:{side}"
    elements: list[MassElement] = []
    spar_stations: list[SparStation] = []

    n_sec = len(le_pts)
    cum_s = 0.0
    total_area = 0.0

    # Root spar station
    root_spar = (1.0 - st.spar_x_frac) * le_pts[0] + st.spar_x_frac * te_pts[0]
    sec0_dir = (1.0 - st.spar_x_frac) * le_pts[1] + st.spar_x_frac * te_pts[1] - root_spar
    if spar_points is not None:
        root_spar = spar_points[0]
        sec0_dir = spar_points[1] - root_spar
    sec0_len = float(np.linalg.norm(sec0_dir))
    span_axis0 = sec0_dir / max(sec0_len, 1e-9)
    chord_fwd0 = (le_pts[0] - te_pts[0]) / max(float(np.linalg.norm(le_pts[0] - te_pts[0])), 1e-9)
    # Normal up: for right/single (span_axis ~ +y), chord_fwd (+x) x span_axis (+y) = +z (down), so -cross = up (-z).
    # For left mirrored (span_axis ~ -y), flip sign so normal_up still points toward upper skin (-z).
    sign_side = -1.0 if side == "left" else 1.0
    normal_up0 = sign_side * np.cross(span_axis0, chord_fwd0)
    norm_u0 = float(np.linalg.norm(normal_up0))
    if norm_u0 > 1e-9:
        normal_up0 /= norm_u0
    spar_stations.append(
        SparStation(
            station_pos_m=root_spar,
            span_s_m=0.0,
            span_axis=span_axis0,
            normal_up=normal_up0,
            chord_fwd=chord_fwd0,
        )
    )

    for k in range(1, n_sec):
        le0, le1 = le_pts[k - 1], le_pts[k]
        te0, te1 = te_pts[k - 1], te_pts[k]
        sp0 = (1.0 - st.spar_x_frac) * le0 + st.spar_x_frac * te0
        sp1 = (1.0 - st.spar_x_frac) * le1 + st.spar_x_frac * te1

        if spar_points is not None:
            sp0, sp1 = spar_points[k-1:k+1]
        panel_span = float(np.linalg.norm(sp1 - sp0))
        le_len = float(np.linalg.norm(le1 - le0))
        te_len = float(np.linalg.norm(te1 - te0))

        # Planform area of 3D quad [le0, le1, te1, te0] via two triangles
        tri1 = 0.5 * float(np.linalg.norm(np.cross(le1 - le0, te0 - le0)))
        tri2 = 0.5 * float(np.linalg.norm(np.cross(te1 - le1, te0 - le1)))
        panel_area = tri1 + tri2
        total_area += panel_area

        # Local orthonormal frame for panel elements
        span_axis = (sp1 - sp0) / max(panel_span, 1e-9)
        chord_fwd_mid = 0.5 * (le0 - te0 + le1 - te1)
        chord_fwd_mid /= max(float(np.linalg.norm(chord_fwd_mid)), 1e-9)
        normal_up = sign_side * np.cross(span_axis, chord_fwd_mid)
        nu = float(np.linalg.norm(normal_up))
        normal_up = normal_up / nu if nu > 1e-9 else np.array([0.0, 0.0, -1.0])

        # 1. Spar segment (subdivided into 4 sub-segments for accurate distributed inertia)
        n_sub = 4
        spar_basis = _orthonormal_basis_from_x(span_axis, normal_up)
        for j in range(n_sub if has_spar else 0):
            u_mid = (j + 0.5) / n_sub
            sub_len = panel_span / n_sub
            sub_mass = spar_mat.density_kg_m3 * spar_cs.area_m2 * sub_len
            sub_pos = (1.0 - u_mid) * sp0 + u_mid * sp1
            elements.append(
                MassElement(
                    component_id=comp_id,
                    mass_kg=sub_mass,
                    centroid_m=sub_pos,
                    inertia_local_kg_m2=_rod_inertia_world(sub_mass, sub_len, spar_cs, spar_basis),
                    span_s_m=cum_s + u_mid * panel_span,
                )
            )

        # Add intermediate spar stations for accurate Stage 2 bending checks
        n_spar_nodes = max(2, int(math.ceil(panel_span / 0.08)))
        for j in range(1, n_spar_nodes + 1):
            u_st = j / n_spar_nodes
            pos_st = (1.0 - u_st) * sp0 + u_st * sp1
            le_st = (1.0 - u_st) * le0 + u_st * le1
            te_st = (1.0 - u_st) * te0 + u_st * te1
            cf_st = le_st - te_st
            cf_st /= max(float(np.linalg.norm(cf_st)), 1e-9)
            spar_stations.append(
                SparStation(
                    station_pos_m=pos_st,
                    span_s_m=cum_s + u_st * panel_span,
                    span_axis=span_axis,
                    normal_up=normal_up,
                    chord_fwd=cf_st,
                )
            )

        # 2 & 3. Leading/Trailing Edge strips (balsa_rib only)
        if construction == "balsa_rib":
            le_axis = (le1 - le0) / max(le_len, 1e-9)
            le_basis = _orthonormal_basis_from_x(le_axis, normal_up)
            le_mass = balsa.density_kg_m3 * le_area * le_len
            elements.append(
                MassElement(
                    component_id=comp_id,
                    mass_kg=le_mass,
                    centroid_m=0.5 * (le0 + le1),
                    inertia_local_kg_m2=_rod_inertia_world(le_mass, le_len, le_cs, le_basis),
                    span_s_m=cum_s + 0.5 * panel_span,
                )
            )

            te_axis = (te1 - te0) / max(te_len, 1e-9)
            te_basis = _orthonormal_basis_from_x(te_axis, normal_up)
            te_mass = balsa.density_kg_m3 * te_area * te_len
            elements.append(
                MassElement(
                    component_id=comp_id,
                    mass_kg=te_mass,
                    centroid_m=0.5 * (te0 + te1),
                    inertia_local_kg_m2=_rod_inertia_world(te_mass, te_len, te_cs, te_basis),
                    span_s_m=cum_s + 0.5 * panel_span,
                )
            )

        # 2b. Sheeted D-box (balsa_rib only): upper and lower sheeting from the leading edge back to the
        # spar line, plus a shear web the height of the section at the spar. One element per segment.
        if dbox_areal_kg_m2 is not None:
            lengths, extents, points = [], [], []
            for af, fr, c, le_s, te_s in zip(airfoils[k - 1:k + 1], section_fractions[k - 1:k + 1],
                                             chords[k - 1:k + 1], le_pts[k - 1:k + 1], te_pts[k - 1:k + 1]):
                c = float(c)
                part = section_geometry(af).ahead(fr).scaled(c)
                length = part.arc + part.thickness
                x_c = (part.x1 + part.thickness * fr * c) / length
                lengths.append(length)
                extents.append(fr * c)
                points.append((1.0 - x_c / c) * le_s + (x_c / c) * te_s)
            box_mass = dbox_areal_kg_m2 * float(np.mean(lengths)) * panel_span
            box_c = float(np.mean(extents))
            box_basis = _orthonormal_basis_from_x(span_axis, normal_up)
            box_inertia = np.diag([box_mass * box_c**2 / 12.0, box_mass * panel_span**2 / 12.0,
                                   box_mass * (box_c**2 + panel_span**2) / 12.0])
            elements.append(
                MassElement(
                    component_id=comp_id,
                    mass_kg=box_mass,
                    centroid_m=0.5 * (points[0] + points[1]),
                    inertia_local_kg_m2=box_basis @ box_inertia @ box_basis.T,
                    span_s_m=cum_s + 0.5 * panel_span,
                )
            )

        # 4. Ribs along panel (balsa_rib or printed_pla internal ribs; foamboard uses solid core sheet)
        if construction in ("balsa_rib", "printed_pla"):
            rib_density = balsa.density_kg_m3 if construction == "balsa_rib" else shell_mat.density_kg_m3
            n_bays = max(1, int(math.ceil(panel_span / st.rib_spacing_m)))
            start_rib_idx = 0 if (k == 1 and include_root_rib) else 1
            af0, af1 = airfoils[k - 1], airfoils[k]
            for r_idx in range(start_rib_idx, n_bays + 1):
                u_r = r_idx / n_bays
                c_r = (1.0 - u_r) * float(chords[k - 1]) + u_r * float(chords[k])
                af_area_frac = (1.0 - u_r) * af0.area_frac + u_r * af1.area_frac
                t_mean = (1.0 - u_r) * af0.max_thickness_frac + u_r * af1.max_thickness_frac
                rib_vol = af_area_frac * (c_r**2) * st.rib_thickness_m
                rib_mass = rib_density * rib_vol
                le_r = (1.0 - u_r) * le0 + u_r * le1
                te_r = (1.0 - u_r) * te0 + u_r * te1
                rib_centroid = 0.58 * le_r + 0.42 * te_r
                h_eff = max(1e-4, t_mean * c_r * 0.7)
                rib_basis = _orthonormal_basis_from_x(chord_fwd_mid, normal_up)
                rib_cs = compute_cross_section("solid_rect", st.rib_thickness_m, h_eff)
                elements.append(
                    MassElement(
                        component_id=comp_id,
                        mass_kg=rib_mass,
                        centroid_m=rib_centroid,
                        inertia_local_kg_m2=_rod_inertia_world(rib_mass, c_r, rib_cs, rib_basis),
                        span_s_m=cum_s + u_r * panel_span,
                    )
                )

        # 5. Surface skin / core mass (balsa_rib covering film | 5 mm foamboard sheet | 3D-printed shell)
        if construction == "foamboard":
            areal_density = foam_mat.density_kg_m3 * FOAMBOARD_SHEET_THICKNESS_M * float(st.foam_layers)
        elif construction == "printed_pla":
            # Closed top + bottom airfoil perimeter (~2.1x planform area) * wall thickness * density
            areal_density = 2.1 * st.shell_wall_thickness_m * shell_mat.density_kg_m3
        elif construction == "plate":
            areal_density = float(plate_areal_kg_m2)  # density x thickness x arc-length factor, one sheet
        else:
            areal_density = 2.0 * covering_kg_m2

        # 5a. Foam core and its balsa sheeting (foam_core only): mass per unit length from the outline
        # at each end station, linear between them. The centroid sits at the mass-weighted section centroid.
        if foam_core is not None:
            core_rho, sheet_kg_m2 = foam_core
            ends = []
            for af, c in zip(airfoils[k - 1:k + 1], chords[k - 1:k + 1]):
                c = float(c)
                geometry = section_geometry(af)
                solid, whole = geometry.props.scaled(c), geometry.ahead(1.0).scaled(c)
                per_length = core_rho * solid.area + sheet_kg_m2 * whole.arc
                x_c = (core_rho * solid.area * solid.centroid_x + sheet_kg_m2 * whole.x1) / per_length
                ends.append((per_length, x_c / c))
            for j in range(n_sub):
                um = (j + 0.5) / n_sub
                per_length = (1.0 - um) * ends[0][0] + um * ends[1][0]
                x_frac = (1.0 - um) * ends[0][1] + um * ends[1][1]
                core_mass = per_length * panel_span / n_sub
                c_mid = (1.0 - um) * float(chords[k - 1]) + um * float(chords[k])
                core_inertia = np.diag([core_mass * c_mid**2 / 12.0, core_mass * (panel_span / n_sub)**2 / 12.0,
                                        core_mass * (c_mid**2 + (panel_span / n_sub)**2) / 12.0])
                core_basis = _orthonormal_basis_from_x(span_axis, normal_up)
                elements.append(
                    MassElement(
                        component_id=comp_id,
                        mass_kg=core_mass,
                        centroid_m=(1.0 - x_frac) * ((1.0 - um) * le0 + um * le1) + x_frac * ((1.0 - um) * te0 + um * te1),
                        inertia_local_kg_m2=core_basis @ core_inertia @ core_basis.T,
                        span_s_m=cum_s + um * panel_span,
                    )
                )

        for j in range(n_sub):
            u0 = j / n_sub
            u1 = (j + 1) / n_sub
            um = 0.5 * (u0 + u1)
            if foam_core is not None and areal_density == 0.0:
                continue  # a bare foam core has no covering
            le_a = (1.0 - u0) * le0 + u0 * le1
            le_b = (1.0 - u1) * le0 + u1 * le1
            te_a = (1.0 - u0) * te0 + u0 * te1
            te_b = (1.0 - u1) * te0 + u1 * te1
            sub_area = (
                0.5 * float(np.linalg.norm(np.cross(le_b - le_a, te_a - le_a)))
                + 0.5 * float(np.linalg.norm(np.cross(te_b - le_b, te_a - le_b)))
            )
            cov_mass = areal_density * sub_area
            cov_centroid = 0.25 * (le_a + le_b + te_a + te_b)
            c_mid = (1.0 - um) * float(chords[k - 1]) + um * float(chords[k])
            sub_span = panel_span / n_sub
            i_local_cov = np.diag(
                [
                    cov_mass * (c_mid**2) / 12.0,
                    cov_mass * (sub_span**2) / 12.0,
                    cov_mass * (c_mid**2 + sub_span**2) / 12.0,
                ]
            )
            cov_basis = _orthonormal_basis_from_x(span_axis, normal_up)
            elements.append(
                MassElement(
                    component_id=comp_id,
                    mass_kg=cov_mass,
                    centroid_m=cov_centroid,
                    inertia_local_kg_m2=cov_basis @ i_local_cov @ cov_basis.T,
                    span_s_m=cum_s + um * panel_span,
                )
            )

        cum_s += panel_span

    # Additional bending stiffness contributed by foamboard sheet or closed 3D-printed shell
    mean_c = float(np.mean(chords))
    mean_t = float(np.mean([af.max_thickness_frac for af in airfoils])) * mean_c
    extra_ei = 0.0
    if construction == "foamboard":
        t_eff = FOAMBOARD_SHEET_THICKNESS_M * (1.5 if st.foam_layers == 2 else 1.0)
        extra_ei = foam_mat.elastic_modulus_pa * (mean_c * (t_eff**3) / 12.0)
    elif construction == "printed_pla":
        # Thin-walled closed airfoil box bending inertia: I_shell ~ 0.045 * t_wall * c * t_max^2
        extra_ei = shell_mat.elastic_modulus_pa * (0.045 * st.shell_wall_thickness_m * mean_c * (mean_t**2))

    return SurfaceSideModel(
        component_id=comp_id,
        surface_name=surface.name,
        side=side,
        parent_name=surface.parent,
        root_attach_pos_m=root_spar.copy(),
        station_le_m=le_pts,
        station_te_m=te_pts,
        station_chords_m=chords,
        station_twists_deg=twists,
        spar_stations=spar_stations,
        spar_material=spar_name or st.spar_material,
        spar_cs=spar_cs,
        planform_area_m2=total_area,
        total_span_m=cum_s,
        elements=elements,
        extra_ei_bend_nm2=extra_ei,
    )


# ---------------------------------------------------------------------------
# Stage 1 Static Verifier
# ---------------------------------------------------------------------------


def _airfoil_checker(ext_validator):
    # Cache airfoil validations by serialized JSON to avoid redundant NeuralFoil calls
    af_cache: dict[str, AirfoilGeometrySummary] = {}

    def _check_airfoil(af: AirfoilSpec) -> AirfoilGeometrySummary:
        key = af.model_dump_json()
        if key in af_cache:
            return af_cache[key]
        fallback = _builtin_airfoil_summary(af)
        if ext_validator is not None and fallback.valid:
            try:
                ext_res = ext_validator(af)
                summary = _adapt_external_airfoil_check(af, ext_res, fallback)
            except Exception as exc:
                summary = AirfoilGeometrySummary(
                    valid=False,
                    errors=[f"Airfoil validator failed: {exc}"],
                    x_grid=fallback.x_grid,
                    y_upper=fallback.y_upper,
                    y_lower=fallback.y_lower,
                    area_frac=fallback.area_frac,
                    max_thickness_frac=fallback.max_thickness_frac,
                )
        else:
            summary = fallback
        af_cache[key] = summary
        return summary

    return _check_airfoil


def _flat_plate_summary(thickness_over_chord: float) -> AirfoilGeometrySummary:
    """Geometry of a plate station: a rectangle of constant thickness. Camber is not part of it."""
    x = np.linspace(0.0, 1.0, 41)
    return AirfoilGeometrySummary(
        valid=True, errors=[], x_grid=x, y_upper=np.full_like(x, thickness_over_chord / 2),
        y_lower=np.full_like(x, -thickness_over_chord / 2), area_frac=thickness_over_chord,
        max_thickness_frac=thickness_over_chord)


def _check_surface(s, construction, _check_airfoil, errors, fractions=None, has_spar=True, plate_thickness_m=None,
                   station_labels=None, stock_id=None):
    """Shared construction and station checks for both input formats.

    A v2 surface without a spar skips every check on the spar member itself. A `plate` surface
    (`plate_thickness_m` given) has no airfoil to check and no internal space for a spar to fit.
    Messages use the v1 field names unless v2 gives its own `station_labels` and `stock_id`. Stations with
    the same label are one section, so it is reported once."""
    labels = station_labels or [f"section {idx}" for idx in range(len(s.sections))]
    spar_width, spar_wall = (("spar_width_m", "spar_wall_thickness_m") if stock_id is None else
                             (f"stock {stock_id!r} width_m", f"stock {stock_id!r} wall_thickness_m"))
    c_prof = get_construction_profile(construction)
    st = s.structure
    spar_h = st.spar_height_m or st.spar_width_m
    if has_spar and (st.spar_width_m < MIN_SPAR_DIM_M or spar_h < MIN_SPAR_DIM_M):
        errors.append(
            f"Surface {s.name!r} spar{'' if stock_id is None else f' stock {stock_id!r}'} dimensions "
            f"({st.spar_width_m:.4f} x {spar_h:.4f} m) "
            f"below minimum {MIN_SPAR_DIM_M} m"
        )
    if has_spar and st.spar_wall_thickness_m is not None and st.spar_wall_thickness_m < MIN_WALL_THICKNESS_M:
        errors.append(
            f"Surface {s.name!r} {spar_wall}={st.spar_wall_thickness_m:.4f} m "
            f"below minimum {MIN_WALL_THICKNESS_M} m"
        )
    min_rib_t = c_prof.min_rib_thickness_m if construction == "printed_pla" else MIN_RIB_THICKNESS_M
    if construction in ("balsa_rib", "printed_pla") and st.rib_thickness_m < min_rib_t:
        errors.append(
            f"Surface {s.name!r} rib_thickness_m={st.rib_thickness_m:.4f} m "
            f"below minimum {min_rib_t} m for {construction}"
        )
    if construction == "balsa_rib" and (st.rib_spacing_m < MIN_RIB_SPACING_M or st.rib_spacing_m > MAX_RIB_SPACING_M):
        errors.append(
            f"Surface {s.name!r} rib_spacing_m={st.rib_spacing_m:.4f} m "
            f"outside manufacturable range [{MIN_RIB_SPACING_M}, {MAX_RIB_SPACING_M}] m"
        )
    if construction == "printed_pla" and (
        st.shell_wall_thickness_m < MIN_PRINT_WALL_M or st.shell_wall_thickness_m > MAX_PRINT_WALL_M
    ):
        errors.append(
            f"Surface {s.name!r} shell_wall_thickness_m={st.shell_wall_thickness_m:.4f} m "
            f"outside 3D-print wall range [{MIN_PRINT_WALL_M}, {MAX_PRINT_WALL_M}] m"
        )
    if construction == "balsa_rib" and (
        st.le_width_m < MIN_LE_TE_DIM_M
        or st.le_height_m < MIN_LE_TE_DIM_M
        or st.te_width_m < MIN_LE_TE_DIM_M
        or st.te_height_m < MIN_LE_TE_DIM_M
    ):
        errors.append(
            f"Surface {s.name!r} LE/TE strip dimensions must be >= {MIN_LE_TE_DIM_M} m"
        )

    # Airfoils & spar-inside-airfoil check at every station
    sec_airfoils: list[AirfoilGeometrySummary] = []
    reported: set[str] = set()
    all_errors = errors
    for idx, sec in enumerate(s.sections):
        errors = all_errors if labels[idx] not in reported else []
        reported.add(labels[idx])
        if construction == "plate":
            sec_airfoils.append(_flat_plate_summary(plate_thickness_m / sec.chord_m))
            if has_spar and st.spar_width_m > 0.4 * sec.chord_m:
                errors.append(
                    f"Surface {s.name!r} {labels[idx]}: {spar_width}={st.spar_width_m:.4f} m "
                    f"exceeds 40% of local chord ({sec.chord_m:.4f} m)"
                )
            continue
        af_sum = _check_airfoil(sec.airfoil)
        sec_airfoils.append(af_sum)
        if not af_sum.valid:
            for err in af_sum.errors:
                errors.append(f"Surface {s.name!r} {labels[idx]}: {err}")
        fraction = st.spar_x_frac if fractions is None else fractions[idx]
        local_t = af_sum.thickness_at(fraction) * sec.chord_m
        if construction == "foamboard":
            max_t_m = af_sum.max_thickness_frac * sec.chord_m
            if max_t_m < FOAMBOARD_SHEET_THICKNESS_M - 1e-4:
                errors.append(
                    f"Surface {s.name!r} {labels[idx]}: max airfoil thickness {max_t_m*1e3:.2f} mm "
                    f"is thinner than 5.0 mm foamboard sheet"
                )
        if construction == "foam_core":
            max_t_m = af_sum.max_thickness_frac * sec.chord_m
            if max_t_m < FOAM_CORE_MIN_THICKNESS_M - 1e-9:
                errors.append(
                    f"Surface {s.name!r} {labels[idx]}: max airfoil thickness {max_t_m*1e3:.2f} mm "
                    f"is thinner than the {FOAM_CORE_MIN_THICKNESS_M*1e3:.1f} mm minimum a hot wire can cut"
                )
        avail_h = local_t - 2.0 * SKIN_CLEARANCE_M
        if has_spar and spar_h > avail_h:
            errors.append(
                f"Surface {s.name!r} {labels[idx]}: stock {stock_id!r} height_m={spar_h:.4f} m does not fit: the "
                f"internal airfoil thickness is {max(0.0, avail_h):.4f} m at `spar_x_frac` {fraction:.2f} "
                f"({local_t:.4f} m less {2*SKIN_CLEARANCE_M:g} m clearance). Use a lower stock, a longer chord or a "
                f"thicker airfoil"
                if stock_id is not None else
                f"Surface {s.name!r} {labels[idx]}: spar_height_m={spar_h*1e3:.2f} mm "
                f"exceeds available internal airfoil thickness {max(0.0, avail_h)*1e3:.2f} mm "
                f"at x/c={fraction:.2f} (local t={local_t*1e3:.2f} mm, clearance={2*SKIN_CLEARANCE_M*1e3:.2f} mm)"
            )
        if has_spar and st.spar_width_m > 0.4 * sec.chord_m:
            errors.append(
                f"Surface {s.name!r} {labels[idx]}: {spar_width}={st.spar_width_m:.4f} m "
                f"exceeds 40% of local chord ({sec.chord_m:.4f} m)"
            )

    return sec_airfoils


def validate_design(
    design: Design,
    airfoil_validator: Optional[Callable[[AirfoilSpec], Any]] = None,
    allowed_construction: Optional[str] = None,
) -> ValidationResult:
    """Run Stage 1 static checks, connectivity verification, and mass/inertia integration."""
    errors: list[str] = []
    warnings: list[str] = []
    construction = design.construction
    rules = None
    if allowed_construction in V2_CLASSES and allowed_construction != "open" and not isinstance(design, GliderDesignV2):
        errors.append(f"Class {allowed_construction!r} needs `schema_version: 2`; this is a v1 design")
    elif isinstance(design, GliderDesignV2):
        # A v2 design is checked against its class's rules. No class is the Open class. A legacy class name
        # keeps its one-method check and the 1.5 m envelope.
        if allowed_construction is not None and allowed_construction not in (*V2_CLASSES, *LEGACY_CLASSES):
            # An unknown name is reported, and the design is then checked as Open so the other errors still show.
            errors.append(f"Unknown class {allowed_construction!r}; the classes are {', '.join(V2_CLASSES)}")
            allowed_construction = None
        rules = envelope_rules(allowed_construction)
        if allowed_construction in LEGACY_CLASSES:
            if construction != allowed_construction:
                errors.append(
                    f"Construction {construction!r} is not allowed in class {allowed_construction!r}"
                )
            for name, surface in design.surfaces.items():
                method = surface.structure.method
                if method is not None and method != allowed_construction:
                    errors.append(
                        f"Surface {name!r} uses build method {method!r}, which is not allowed in class "
                        f"{allowed_construction!r}"
                    )
        else:
            errors.extend(class_violations(design, rules))
    elif allowed_construction is not None and allowed_construction != "open":
        if construction != allowed_construction:
            errors.append(
                f"Construction {construction!r} is not allowed in class {allowed_construction!r}"
            )

    # Resolve airfoil validator (use external if provided; try default soarsim.airfoils if installed)
    ext_validator = airfoil_validator
    if ext_validator is None:
        try:
            from soarsim.airfoils import validate_airfoil as _default_af_validator  # type: ignore

            ext_validator = _default_af_validator
        except ImportError:
            ext_validator = None

    if isinstance(design, GliderDesignV2):
        from .assembly import assemble, design_warnings
        warnings = design_warnings(design)
        try:
            result = assemble(design, _airfoil_checker(ext_validator), errors, rules)
        except DesignErrors as exc:
            return ValidationResult(False, errors + exc.errors, warnings)
        except (ValueError, ArithmeticError, RuntimeError, np.linalg.LinAlgError) as exc:
            return ValidationResult(False, errors + [str(exc)], warnings)
        result.warnings = warnings
        return result

    # 1. Identify primary boom
    boom_map: dict[str, BoomSpec] = {b.name: b for b in design.booms}
    surface_map: dict[str, LiftingSurfaceSpec] = {s.name: s for s in design.surfaces}

    primaries = [b for b in design.booms if b.is_primary]
    if primaries:
        primary_boom = primaries[0]
        if primary_boom.parent is not None:
            errors.append(
                f"Primary boom {primary_boom.name!r} cannot declare a parent"
            )
    else:
        roots = [b for b in design.booms if b.parent is None]
        if not roots:
            errors.append("No primary fuselage boom found (set is_primary=True or omit parent on primary boom)")
            primary_boom = design.booms[0]
        else:
            primary_boom = roots[0]

    # 2. Build booms & check manufacturability bounds
    boom_models: dict[str, BoomModel] = {}
    all_elements: list[MassElement] = []
    component_masses: dict[str, float] = {}
    bounding_vertices: list[tuple[float, float, float]] = []

    for b in design.booms:
        h_m = b.height_m or b.width_m
        if b.width_m < MIN_BOOM_DIM_M or h_m < MIN_BOOM_DIM_M:
            errors.append(
                f"Boom {b.name!r} dimensions ({b.width_m:.4f} x {h_m:.4f} m) below minimum {MIN_BOOM_DIM_M} m"
            )
        if b.wall_thickness_m is not None and b.wall_thickness_m < MIN_WALL_THICKNESS_M:
            errors.append(
                f"Boom {b.name!r} wall_thickness_m={b.wall_thickness_m:.4f} m below minimum {MIN_WALL_THICKNESS_M} m"
            )
        start = np.array(b.start, dtype=float)
        end = np.array(b.end, dtype=float)
        vec = end - start
        length = float(np.linalg.norm(vec))
        axis = vec / max(length, 1e-9)
        basis = _orthonormal_basis_from_x(axis)
        cs = compute_cross_section(b.shape, b.width_m, h_m, b.wall_thickness_m)
        mat = get_material(b.material)
        mass = mat.density_kg_m3 * cs.area_m2 * length
        centroid = 0.5 * (start + end)
        i_local = _rod_inertia_world(mass, length, cs, basis)
        comp_id = f"boom:{b.name}"
        boom_models[b.name] = BoomModel(
            component_id=comp_id,
            name=b.name,
            start_m=start,
            end_m=end,
            length_m=length,
            axis=axis,
            basis=basis,
            material=b.material,
            cs=cs,
            mass_kg=mass,
            centroid_m=centroid,
            inertia_local_kg_m2=i_local,
            parent_name=b.parent,
        )
        all_elements.append(
            MassElement(
                component_id=comp_id,
                mass_kg=mass,
                centroid_m=centroid,
                inertia_local_kg_m2=i_local,
                span_s_m=0.5 * length,
            )
        )
        component_masses[comp_id] = mass
        bounding_vertices.append((float(start[0]), float(start[1]), float(start[2])))
        bounding_vertices.append((float(end[0]), float(end[1]), float(end[2])))

    # 3. Validate airfoils & internal structure per lifting surface, resolve parent stations
    surface_side_models: dict[tuple[str, str], SurfaceSideModel] = {}
    # Order surfaces topologically so child surfaces can inherit parent_station root_le
    ordered_surfaces: list[LiftingSurfaceSpec] = []
    remaining = list(design.surfaces)
    resolved_names: set[str] = set(boom_map.keys())
    while remaining:
        progressed = False
        next_remaining: list[LiftingSurfaceSpec] = []
        for s in remaining:
            if s.parent in resolved_names:
                ordered_surfaces.append(s)
                resolved_names.add(s.name)
                progressed = True
            else:
                next_remaining.append(s)
        if not progressed:
            # Remaining surfaces have unknown or cyclic parents
            ordered_surfaces.extend(next_remaining)
            break
        remaining = next_remaining

    _check_airfoil = _airfoil_checker(ext_validator)

    total_wing_area = 0.0
    surface_primary_coords: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    for s in ordered_surfaces:
        sec_airfoils = _check_surface(s, construction, _check_airfoil, errors)

        # Determine root_le
        if s.root_le is not None:
            root_le = np.array(s.root_le, dtype=float)
        elif s.parent in surface_primary_coords:
            p_le, p_te = surface_primary_coords[s.parent]
            station = 1.0 if s.parent_station is None else s.parent_station
            root_le, _ = _interpolate_surface_station(p_le, p_te, station)
        elif s.parent in boom_models:
            bm = boom_models[s.parent]
            if s.parent_station is not None:
                root_le = bm.start_m + s.parent_station * (bm.end_m - bm.start_m)
            else:
                root_le = bm.centroid_m.copy()
        else:
            root_le = np.zeros(3, dtype=float)

        le_pts, te_pts, chords, twists = _build_station_geometry(s, root_le)
        surface_primary_coords[s.name] = (le_pts, te_pts)

        if s.symmetry == "mirrored":
            # Right side (+y)
            r_model = _build_surface_side_model(
                s,
                "right",
                le_pts,
                te_pts,
                chords,
                twists,
                sec_airfoils,
                include_root_rib=True,
                construction=construction,
            )
            # Left side (-y); if root_le[1] ~ 0, omit duplicate root rib on left side
            inc_left_root = abs(float(root_le[1])) > 1e-4
            l_model = _build_surface_side_model(
                s,
                "left",
                _mirror_points_y(le_pts),
                _mirror_points_y(te_pts),
                chords,
                twists,
                sec_airfoils,
                include_root_rib=inc_left_root,
                construction=construction,
            )
            for side_m in (r_model, l_model):
                surface_side_models[(s.name, side_m.side)] = side_m
                all_elements.extend(side_m.elements)
                component_masses[side_m.component_id] = sum(e.mass_kg for e in side_m.elements)
                total_wing_area += side_m.planform_area_m2
                for p in side_m.station_le_m:
                    bounding_vertices.append((float(p[0]), float(p[1]), float(p[2])))
                for p in side_m.station_te_m:
                    bounding_vertices.append((float(p[0]), float(p[1]), float(p[2])))
        else:
            side_m = _build_surface_side_model(
                s,
                "single",
                le_pts,
                te_pts,
                chords,
                twists,
                sec_airfoils,
                include_root_rib=True,
                construction=construction,
            )
            surface_side_models[(s.name, "single")] = side_m
            all_elements.extend(side_m.elements)
            component_masses[side_m.component_id] = sum(e.mass_kg for e in side_m.elements)
            total_wing_area += side_m.planform_area_m2
            for p in side_m.station_le_m:
                bounding_vertices.append((float(p[0]), float(p[1]), float(p[2])))
            for p in side_m.station_te_m:
                bounding_vertices.append((float(p[0]), float(p[1]), float(p[2])))

    # 4. Ballast placement
    ballast_models: list[BallastModel] = []
    for idx, bal in enumerate(design.ballast):
        if bal.parent not in boom_models:
            errors.append(
                f"Ballast {bal.name!r} references unknown parent boom {bal.parent!r}"
            )
            continue
        bm = boom_models[bal.parent]
        if bal.position_frac is not None:
            frac = bal.position_frac
            pos = bm.start_m + frac * (bm.end_m - bm.start_m)
        else:
            x_target = float(bal.x_m)
            dx = float(bm.end_m[0] - bm.start_m[0])
            x_min = min(float(bm.start_m[0]), float(bm.end_m[0]))
            x_max = max(float(bm.start_m[0]), float(bm.end_m[0]))
            if x_target < x_min - 1e-4 or x_target > x_max + 1e-4:
                # Quote the numbers in the frame the design file is written in.
                shown = sorted(body_to_frame((x, 0.0, 0.0), design.frame)[0] for x in (x_min, x_max))
                shown_target = body_to_frame((x_target, 0.0, 0.0), design.frame)[0]
                errors.append(
                    f"Ballast {bal.name!r} x_m={shown_target:.4f} outside parent boom {bm.name!r} "
                    f"x-range [{shown[0]:.4f}, {shown[1]:.4f}]"
                )
                frac = 0.0
                pos = bm.start_m.copy()
            elif abs(dx) < 1e-9:
                frac = 0.5
                pos = bm.centroid_m.copy()
            else:
                frac = float(np.clip((x_target - float(bm.start_m[0])) / dx, 0.0, 1.0))
                pos = bm.start_m + frac * (bm.end_m - bm.start_m)

        radius = (3.0 * bal.mass_kg / (4.0 * math.pi * BALLAST_DENSITY_KG_M3)) ** (1.0 / 3.0)
        i_sphere = (2.0 / 5.0) * bal.mass_kg * (radius**2) * np.eye(3, dtype=float)
        comp_id = f"ballast:{bal.name}:{idx}"
        bal_model = BallastModel(
            component_id=comp_id,
            name=bal.name,
            parent_boom=bm.name,
            mass_kg=bal.mass_kg,
            position_m=pos,
            frac_along_boom=frac,
            inertia_local_kg_m2=i_sphere,
        )
        ballast_models.append(bal_model)
        all_elements.append(
            MassElement(
                component_id=comp_id,
                mass_kg=bal.mass_kg,
                centroid_m=pos,
                inertia_local_kg_m2=i_sphere,
                span_s_m=frac * bm.length_m,
            )
        )
        component_masses[comp_id] = bal.mass_kg

    # 4b. Streamlined fuselage pods
    pod_models: list[PodModel] = []
    for idx, pod in enumerate(design.pods):
        if pod.parent not in boom_models:
            errors.append(f"Pod {pod.name!r} references unknown parent boom {pod.parent!r}")
            continue
        if pod.wall_thickness_m < MIN_POD_WALL_M:
            errors.append(
                f"Pod {pod.name!r} wall_thickness_m={pod.wall_thickness_m:.4f} m below minimum {MIN_POD_WALL_M} m"
            )
        bm = boom_models[pod.parent]
        center = bm.start_m + pod.position_frac * (bm.end_m - bm.start_m)
        a_semi = 0.5 * pod.length_m
        r_semi = 0.5 * pod.max_diameter_m
        # Prolate spheroid surface area (Knud Thomsen p=1.6075)
        p_exp = 1.6075
        s_wet = 4.0 * math.pi * (
            ((a_semi**p_exp) * (r_semi**p_exp) * 2.0 + (r_semi**p_exp) * (r_semi**p_exp)) / 3.0
        ) ** (1.0 / p_exp)
        s_front = math.pi * (r_semi**2)
        pmat = get_material(pod.material)
        p_mass = pmat.density_kg_m3 * s_wet * pod.wall_thickness_m
        # Thin-walled prolate spheroid shell inertia in local boom frame (x along boom axis)
        i_xx = (2.0 / 3.0) * p_mass * (r_semi**2)
        i_yy = (1.0 / 3.0) * p_mass * (a_semi**2 + r_semi**2)
        i_loc = bm.basis @ np.diag([i_xx, i_yy, i_yy]) @ bm.basis.T
        comp_id = f"pod:{pod.name}:{idx}"
        pod_models.append(
            PodModel(
                component_id=comp_id,
                name=pod.name,
                parent_boom=bm.name,
                centroid_m=center,
                axis=bm.axis.copy(),
                length_m=pod.length_m,
                max_diameter_m=pod.max_diameter_m,
                wall_thickness_m=pod.wall_thickness_m,
                material=pod.material,
                wetted_area_m2=s_wet,
                frontal_area_m2=s_front,
                mass_kg=p_mass,
                inertia_local_kg_m2=i_loc,
            )
        )
        all_elements.append(
            MassElement(
                component_id=comp_id,
                mass_kg=p_mass,
                centroid_m=center,
                inertia_local_kg_m2=i_loc,
                span_s_m=pod.position_frac * bm.length_m,
            )
        )
        component_masses[comp_id] = p_mass
        p_nose = center + a_semi * bm.axis
        p_tail = center - a_semi * bm.axis
        for pt in (p_nose, p_tail):
            bounding_vertices.append((float(pt[0]), float(pt[1]), float(pt[2])))
        for off in ((0, r_semi, 0), (0, -r_semi, 0), (0, 0, r_semi), (0, 0, -r_semi)):
            bounding_vertices.append((float(center[0] + off[0]), float(center[1] + off[1]), float(center[2] + off[2])))

    # 5. Structural connectivity graph & physical contact check
    adj: dict[str, list[str]] = {name: [] for name in list(boom_map) + list(surface_map)}
    attach_tol_extra = 0.03  # 3 cm joint/fillet tolerance

    # Boom-to-parent connectivity
    for b in design.booms:
        if b.name == primary_boom.name:
            continue
        if b.parent is None:
            # Must physically touch primary boom or another boom/surface
            bm = boom_models[b.name]
            touched = None
            for other_name, other_bm in boom_models.items():
                if other_name == b.name:
                    continue
                dist = _segment_to_segment_distance(
                    bm.start_m, bm.end_m, other_bm.start_m, other_bm.end_m
                )
                tol = 0.5 * (
                    max(b.width_m, b.height_m or b.width_m)
                    + max(boom_map[other_name].width_m, boom_map[other_name].height_m or boom_map[other_name].width_m)
                ) + attach_tol_extra
                if dist <= tol:
                    touched = other_name
                    break
            if touched is None:
                errors.append(
                    f"Boom {b.name!r} has no parent and does not physically connect to any other component"
                )
            else:
                adj[touched].append(b.name)
        else:
            if b.parent not in adj:
                errors.append(f"Boom {b.name!r} references unknown parent {b.parent!r}")
                continue
            bm = boom_models[b.name]
            if b.parent in boom_models:
                pbm = boom_models[b.parent]
                dist = _segment_to_segment_distance(bm.start_m, bm.end_m, pbm.start_m, pbm.end_m)
                pb_spec = boom_map[b.parent]
                tol = 0.5 * (
                    max(b.width_m, b.height_m or b.width_m)
                    + max(pb_spec.width_m, pb_spec.height_m or pb_spec.width_m)
                ) + attach_tol_extra
                if dist > tol:
                    errors.append(
                        f"Boom {b.name!r} is detached from parent boom {b.parent!r} (gap={dist:.3f} m)"
                    )
                else:
                    adj[b.parent].append(b.name)
            elif b.parent in surface_primary_coords:
                p_le, p_te = surface_primary_coords[b.parent]
                # Check distance to any panel on primary or mirrored side
                min_dist = float("inf")
                for pts_le, pts_te in (
                    (p_le, p_te),
                    (_mirror_points_y(p_le), _mirror_points_y(p_te)),
                ):
                    for k in range(len(pts_le) - 1):
                        for seg_a, seg_b in ((pts_le[k], pts_le[k + 1]), (pts_te[k], pts_te[k + 1])):
                            min_dist = min(
                                min_dist,
                                _segment_to_segment_distance(bm.start_m, bm.end_m, seg_a, seg_b),
                            )
                if min_dist > attach_tol_extra + 0.05:
                    errors.append(
                        f"Boom {b.name!r} does not physically touch parent surface {b.parent!r} (gap={min_dist:.3f} m)"
                    )
                else:
                    adj[b.parent].append(b.name)

    # Surface-to-parent connectivity
    for s in design.surfaces:
        if s.parent not in adj:
            errors.append(f"Surface {s.name!r} references unknown parent {s.parent!r}")
            continue
        p_le, p_te = surface_primary_coords[s.name]
        root_le = p_le[0]
        root_te = p_te[0]

        if s.parent in boom_models:
            pbm = boom_models[s.parent]
            pb_spec = boom_map[s.parent]
            dist = _segment_to_segment_distance(root_le, root_te, pbm.start_m, pbm.end_m)
            tol = 0.5 * max(pb_spec.width_m, pb_spec.height_m or pb_spec.width_m) + attach_tol_extra
            if dist > tol:
                errors.append(
                    f"Surface {s.name!r} root chord is detached from parent boom {s.parent!r} "
                    f"(distance={dist:.3f} m > {tol:.3f} m)"
                )
            else:
                adj[s.parent].append(s.name)
        elif s.parent in surface_primary_coords:
            par_le, par_te = surface_primary_coords[s.parent]
            par_spec = surface_map[s.parent]
            station = 1.0 if s.parent_station is None else s.parent_station
            exp_le, exp_te = _interpolate_surface_station(par_le, par_te, station)
            dist = _segment_to_segment_distance(root_le, root_te, exp_le, exp_te)
            if dist > attach_tol_extra + 0.02 and par_spec.symmetry == "mirrored":
                # Also check mirrored side if single surface attaches to left wingtip
                m_le, m_te = _interpolate_surface_station(
                    _mirror_points_y(par_le), _mirror_points_y(par_te), station
                )
                dist = min(dist, _segment_to_segment_distance(root_le, root_te, m_le, m_te))
            if dist > attach_tol_extra + 0.02:
                errors.append(
                    f"Surface {s.name!r} is detached from parent surface {s.parent!r} "
                    f"at station {station:.2f} (distance={dist:.3f} m)"
                )
            else:
                adj[s.parent].append(s.name)

    # BFS reachability from primary boom
    visited: set[str] = {primary_boom.name}
    queue: list[str] = [primary_boom.name]
    while queue:
        cur = queue.pop(0)
        for nxt in adj.get(cur, []):
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)

    for b in design.booms:
        if b.name not in visited:
            errors.append(f"Boom {b.name!r} is disconnected from primary fuselage {primary_boom.name!r}")
    for s in design.surfaces:
        if s.name not in visited:
            errors.append(f"Surface {s.name!r} is disconnected from primary fuselage {primary_boom.name!r}")
    for bal in design.ballast:
        if bal.parent not in visited:
            errors.append(f"Ballast {bal.name!r} parent boom {bal.parent!r} is disconnected from primary fuselage")

    # 6. Bounding envelope check (1.5 m x 1.5 m)
    if bounding_vertices:
        verts_arr = np.asarray(bounding_vertices, dtype=float)
        length_m = float(np.max(verts_arr[:, 0]) - np.min(verts_arr[:, 0]))
        span_m = float(np.max(verts_arr[:, 1]) - np.min(verts_arr[:, 1]))
        height_m = float(np.max(verts_arr[:, 2]) - np.min(verts_arr[:, 2]))
    else:
        length_m = span_m = height_m = 0.0

    if span_m > MAX_SPAN_M + 1e-6:
        errors.append(f"Total wingspan {span_m:.4f} m exceeds maximum {MAX_SPAN_M:.2f} m")
    if length_m > MAX_LENGTH_M + 1e-6:
        errors.append(f"Total airframe length {length_m:.4f} m exceeds maximum {MAX_LENGTH_M:.2f} m")
    if height_m > MAX_SPAN_M + 1e-6:
        errors.append(f"Total airframe height {height_m:.4f} m exceeds maximum {MAX_SPAN_M:.2f} m")

    # 7. Exact mass, CG, and inertia tensor + launch speed check
    total_mass, cg, inertia = aggregate_mass_properties(all_elements)
    v_max = max_launch_speed(total_mass) if total_mass > 0.0 else max_launch_speed(0.0)
    if design.launch.speed_mps > v_max + 1e-9:
        errors.append(
            f"Launch speed {design.launch.speed_mps:.3f} m/s exceeds human throw limit "
            f"v_max({total_mass:.4f} kg) = {v_max:.3f} m/s"
        )

    # 7b. Static aeroelastic self-weight droop & spar stiffness check (rejects "wet-noodle" wings)
    max_static_droop_ratio = 0.50
    for key, side_m in surface_side_models.items():
        if side_m.side == "left":
            continue  # symmetric with right
        span_l = side_m.total_span_m
        if span_l < 0.15:
            continue
        mat_p = get_material(side_m.spar_material)
        ei_bend = mat_p.elastic_modulus_pa * max(side_m.spar_cs.iyy_area_m4, 1e-18) + side_m.extra_ei_bend_nm2
        side_mass = sum(e.mass_kg for e in side_m.elements)
        # Cantilever tip droop under 1g self-weight: delta = (m*g*L^3) / (8*E*I)
        droop_m = (side_mass * GRAVITY_MPS2 * (span_l ** 3)) / (8.0 * ei_bend)
        droop_ratio = droop_m / span_l
        if droop_ratio > max_static_droop_ratio:
            errors.append(
                f"Surface {side_m.surface_name!r} spar is too flexible: 1g self-weight tip droop "
                f"is {droop_ratio * 100:.1f}% of span (limit {max_static_droop_ratio * 100:.0f}%; "
                f"increase spar height/width or use stiffer material)"
            )

    model = StructuralModel(
        primary_boom_name=primary_boom.name,
        booms=boom_models,
        surface_sides=surface_side_models,
        ballasts=ballast_models,
        all_elements=all_elements,
        total_mass_kg=total_mass,
        cg_m=cg,
        inertia_kg_m2=inertia,
        bounding_vertices=bounding_vertices,
        pods=pod_models,
        construction=construction,
    )

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        mass_kg=total_mass,
        cg_m=(float(cg[0]), float(cg[1]), float(cg[2])),
        inertia_kg_m2=[[float(v) for v in row] for row in inertia],
        max_launch_speed_mps=v_max,
        span_m=span_m,
        length_m=length_m,
        height_m=height_m,
        total_wing_area_m2=total_wing_area,
        bounding_vertices=bounding_vertices,
        component_masses=component_masses,
        structural_model=model,
    )


# ---------------------------------------------------------------------------
# Stage 2 Dynamic Structural Load Solver (Vectorized)
# ---------------------------------------------------------------------------


def _cross3_batch(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Fast inline 3D cross product for (..., 3) arrays without np.cross overhead."""
    return np.stack(
        (
            a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1],
            a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2],
            a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0],
        ),
        axis=-1,
    )


def _cross3_1d(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Fast 3-vector cross product with (N, 3) array."""
    ax, ay, az = float(a[0]), float(a[1]), float(a[2])
    return np.stack(
        (
            ay * b[:, 2] - az * b[:, 1],
            az * b[:, 0] - ax * b[:, 2],
            ax * b[:, 1] - ay * b[:, 0],
        ),
        axis=-1,
    )


def _section_stress_ratio_batch(
    moment_vecs: np.ndarray,
    shear_vecs: np.ndarray,
    axis_along: np.ndarray,
    axis_width: np.ndarray,
    axis_height: np.ndarray,
    cs: CrossSectionProps,
    sigma_y: float,
    tau_y: float,
    is_circular: bool,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Vectorized stress ratio across M stations: returns (sigma_b, tau_s, m_mag, v_mag, eta, eta_b >= eta_s)."""
    m_along = np.einsum("ij,ij->i", moment_vecs, axis_along)
    m_bend = moment_vecs - m_along[:, None] * axis_along
    m_mag = np.sqrt(np.einsum("ij,ij->i", m_bend, m_bend))

    v_along = np.einsum("ij,ij->i", shear_vecs, axis_along)
    v_trans_vec = shear_vecs - v_along[:, None] * axis_along
    v_trans = np.sqrt(np.einsum("ij,ij->i", v_trans_vec, v_trans_vec))
    v_mag = np.sqrt(np.einsum("ij,ij->i", shear_vecs, shear_vecs))

    iyy = max(cs.iyy_area_m4, 1e-18)
    izz = max(cs.izz_area_m4, 1e-18)
    if is_circular:
        sigma_bend = m_mag * (cs.c_height_m / iyy)
    else:
        m_w = np.abs(np.einsum("ij,ij->i", m_bend, axis_width))
        m_h = np.abs(np.einsum("ij,ij->i", m_bend, axis_height))
        sigma_bend = m_w * (cs.c_height_m / iyy) + m_h * (cs.c_width_m / izz)

    tau_shear = (cs.shear_coeff / max(cs.area_m2, 1e-18)) * v_trans
    eta_bend = sigma_bend / sigma_y
    eta_shear = tau_shear / tau_y
    eta = np.sqrt(eta_bend * eta_bend + eta_shear * eta_shear)
    return sigma_bend, tau_shear, m_mag, v_mag, eta, eta_bend >= eta_shear


def _bincount_vec3(indices: np.ndarray, values: np.ndarray, length: int) -> np.ndarray:
    """Sum (N, 3) rows into (length, 3) bins via C-level np.bincount."""
    out = np.zeros((length, 3), dtype=float)
    if len(indices) == 0:
        return out
    out[:, 0] = np.bincount(indices, weights=values[:, 0], minlength=length)
    out[:, 1] = np.bincount(indices, weights=values[:, 1], minlength=length)
    out[:, 2] = np.bincount(indices, weights=values[:, 2], minlength=length)
    return out


def _get_load_cache(model: StructuralModel) -> dict[str, Any]:
    """Lazily build and cache flat numpy arrays on StructuralModel for O(1) Stage 2 steps."""
    cache = getattr(model, "_load_cache", None)
    if cache is not None:
        return cache

    side_arrays: dict[tuple[str, str], dict[str, Any]] = {}
    for key, sm in model.surface_sides.items():
        sp_pos = np.array([st.station_pos_m for st in sm.spar_stations], dtype=float)
        sp_s = np.array([st.span_s_m for st in sm.spar_stations], dtype=float)
        sp_axis = np.array([st.span_axis for st in sm.spar_stations], dtype=float)
        sp_chord = np.array([st.chord_fwd for st in sm.spar_stations], dtype=float)
        sp_up = np.array([st.normal_up for st in sm.spar_stations], dtype=float)
        el_pos = np.array([el.centroid_m for el in sm.elements], dtype=float)
        el_mass = np.array([el.mass_kg for el in sm.elements], dtype=float)
        el_s = np.array([el.span_s_m for el in sm.elements], dtype=float)
        n_sp = len(sp_s)
        el_bins = np.clip(np.searchsorted(sp_s, el_s + 1e-6, side="right") - 1, 0, n_sp - 1)
        mat = get_material(sm.spar_material)
        is_circ = sm.spar_cs.c_height_m == sm.spar_cs.c_width_m and (
            abs(sm.spar_cs.iyy_area_m4 - sm.spar_cs.izz_area_m4) < 1e-18
        )
        side_arrays[key] = {
            "sp_pos": sp_pos,
            "sp_s": sp_s,
            "sp_axis": sp_axis,
            "sp_chord": sp_chord,
            "sp_up": sp_up,
            "el_pos": el_pos,
            "el_mass": el_mass,
            "el_bins": el_bins,
            "n_sp": n_sp,
            "sigma_y": mat.yield_strength_pa,
            "tau_y": mat.shear_strength_pa,
            "ei_bend": mat.elastic_modulus_pa * max(sm.spar_cs.iyy_area_m4, 1e-18) + sm.extra_ei_bend_nm2,
            "is_circ": is_circ,
        }

    boom_arrays: dict[str, dict[str, Any]] = {}
    n_boom_seg = 10
    n_eval = 19
    eval_frac = np.arange(1, n_eval, dtype=float) / n_eval
    seg_frac = (np.arange(n_boom_seg, dtype=float) + 0.5) / n_boom_seg
    for b_name, bm in model.booms.items():
        mat = get_material(bm.material)
        is_circ = abs(bm.cs.iyy_area_m4 - bm.cs.izz_area_m4) < 1e-18 and (
            bm.cs.c_height_m == bm.cs.c_width_m
        )
        seg_pos = bm.start_m[None, :] + seg_frac[:, None] * (bm.end_m - bm.start_m)[None, :]
        seg_s = seg_frac * bm.length_m
        eval_s = eval_frac * bm.length_m
        eval_pos = bm.start_m[None, :] + eval_frac[:, None] * (bm.end_m - bm.start_m)[None, :]
        boom_arrays[b_name] = {
            "seg_pos": seg_pos,
            "seg_s": seg_s,
            "seg_mass": bm.mass_kg / n_boom_seg,
            "n_seg": n_boom_seg,
            "eval_frac": eval_frac,
            "eval_s": eval_s,
            "eval_pos": eval_pos,
            "n_eval_pts": len(eval_frac),
            "axis_along": np.broadcast_to(bm.basis[:, 0], (len(eval_frac), 3)).copy(),
            "axis_width": np.broadcast_to(bm.basis[:, 1], (len(eval_frac), 3)).copy(),
            "axis_height": np.broadcast_to(bm.basis[:, 2], (len(eval_frac), 3)).copy(),
            "sigma_y": mat.yield_strength_pa,
            "tau_y": mat.shear_strength_pa,
            "ei_bend": mat.elastic_modulus_pa * max(sm.spar_cs.iyy_area_m4, 1e-18) + sm.extra_ei_bend_nm2,
            "is_circ": is_circ,
        }

    cache = {"sides": side_arrays, "booms": boom_arrays}
    setattr(model, "_load_cache", cache)
    return cache


def evaluate_structural_loads(
    model: StructuralModel,
    surface_strip_forces: Mapping[tuple[str, str], tuple[np.ndarray, np.ndarray]],
    specific_force_body: tuple[float, float, float] | np.ndarray,
    angular_vel_body: tuple[float, float, float] | np.ndarray = (0.0, 0.0, 0.0),
    angular_accel_body: tuple[float, float, float] | np.ndarray = (0.0, 0.0, 0.0),
    detached_components: set[str] | None = None,
    *,
    other_forces=None,
    strip_moments=None,
) -> StructuralLoadResult:
    """Evaluate tip-to-root spar bending/shear and boom bending stress ratios.

    Args:
        model: Precomputed `StructuralModel` from `ValidationResult.structural_model`.
        surface_strip_forces: Mapping `{(surface_name, side): (centers_xyz, forces_xyz)}`
            where `centers_xyz` and `forces_xyz` are `(N, 3)` arrays in body frame.
        specific_force_body: `(F_aero_total / m_active)` in m/s^2 (body frame).
            Equivalent to `a_cg - g` in body frame.
        angular_vel_body: Body angular velocity `(p, q, r)` in rad/s.
        angular_accel_body: Body angular acceleration `(p_dot, q_dot, r_dot)` in rad/s^2.
        detached_components: Optional set of `component_id` strings already detached.
    """
    detached = detached_components or set()
    f_spec = np.asarray(specific_force_body, dtype=float)
    omega = np.asarray(angular_vel_body, dtype=float)
    alpha_dot = np.asarray(angular_accel_body, dtype=float)

    active_mass, active_cg, _ = compute_active_mass_properties(model, detached)
    if active_mass <= 0.0:
        return StructuralLoadResult(peak_stress_ratio=0.0, peak_component="none")

    if model.frame is not None:
        return model.frame.solver(model.all_elements, detached).loads(
            surface_strip_forces, f_spec, omega, alpha_dot, other_forces, strip_moments
        )

    cache = _get_load_cache(model)
    side_cache = cache["sides"]
    boom_cache = cache["booms"]
    has_rot = bool(np.any(omega) or np.any(alpha_dot))

    def _inertial_accel_batch(pos: np.ndarray) -> np.ndarray:
        if not has_rot:
            return np.broadcast_to(f_spec, pos.shape)
        r = pos - active_cg[None, :]
        oxr = _cross3_1d(omega, r)
        return f_spec[None, :] + _cross3_1d(omega, oxr) + _cross3_1d(alpha_dot, r)

    loads: dict[str, ComponentLoad] = {}
    failed: list[ComponentLoad] = []
    surface_root_reactions: list[tuple[str, np.ndarray, np.ndarray, np.ndarray]] = []
    total_surface_aero_force = np.zeros(3, dtype=float)

    # 1. Lifting surface spars: vectorized tip-to-root cumulative integration
    for key, side_model in model.surface_sides.items():
        if side_model.component_id in detached:
            continue

        sc = side_cache[key]
        sp_pos = sc["sp_pos"]
        sp_s = sc["sp_s"]
        n_sp = sc["n_sp"]

        # Inertial forces on structural elements
        el_pos = sc["el_pos"]
        el_frc = -sc["el_mass"][:, None] * _inertial_accel_batch(el_pos)
        el_rxf = _cross3_batch(el_pos, el_frc)
        v_bins = _bincount_vec3(sc["el_bins"], el_frc, n_sp)
        m0_bins = _bincount_vec3(sc["el_bins"], el_rxf, n_sp)

        # Aerodynamic strip forces
        strip_data = surface_strip_forces.get(key)
        if strip_data is not None and len(strip_data[0]) > 0:
            s_pos = np.asarray(strip_data[0], dtype=float)
            s_frc = np.asarray(strip_data[1], dtype=float)
            total_surface_aero_force += np.sum(s_frc, axis=0)

            diff = s_pos[:, None, :] - sp_pos[None, :, :]
            nearest_sp = np.argmin(np.einsum("ijk,ijk->ij", diff, diff), axis=1)
            strip_s = sp_s[nearest_sp]
            s_bins = np.clip(np.searchsorted(sp_s, strip_s + 1e-6, side="right") - 1, 0, n_sp - 1)
            s_rxf = _cross3_batch(s_pos, s_frc)
            v_bins += _bincount_vec3(s_bins, s_frc, n_sp)
            m0_bins += _bincount_vec3(s_bins, s_rxf, n_sp)

        # Tip-to-root cumulative sum
        v_all = np.cumsum(v_bins[::-1], axis=0)[::-1]
        m0_all = np.cumsum(m0_bins[::-1], axis=0)[::-1]
        m_all = m0_all - _cross3_batch(sp_pos, v_all)

        root_force = v_all[0].copy()
        root_moment = m_all[0].copy()

        sigma_b, tau_s, m_mag, v_mag, eta_arr, bend_dom = _section_stress_ratio_batch(
            moment_vecs=m_all,
            shear_vecs=v_all,
            axis_along=sc["sp_axis"],
            axis_width=sc["sp_chord"],
            axis_height=sc["sp_up"],
            cs=side_model.spar_cs,
            sigma_y=sc["sigma_y"],
            tau_y=sc["tau_y"],
            is_circular=sc["is_circ"],
        )

        best_idx = int(np.argmax(eta_arr))
        best_eta = float(eta_arr[best_idx])
        mode = "bending" if bool(bend_dom[best_idx]) else "shear"

        # Stage 2 dynamic aeroelastic tip-deflection check (Euler-Bernoulli curvature integration)
        span_l = side_model.total_span_m
        if span_l >= 0.12 and n_sp >= 2:
            ei_bend = sc["ei_bend"]
            # Curvature kappa(s) = |M_bend(s)| / (E*I) integrated twice from root (s=0) to tip (s=L)
            kappa = m_mag / ei_bend
            ds = np.diff(sp_s)
            theta_inc = 0.5 * (kappa[:-1] + kappa[1:]) * ds
            theta = np.empty(n_sp, dtype=float)
            theta[0] = 0.0
            theta[1:] = np.cumsum(theta_inc)
            delta_tip = float(np.sum(0.5 * (theta[:-1] + theta[1:]) * ds))
            defl_ratio = delta_tip / span_l
            eta_defl = defl_ratio / 0.25  # 25% half-span dynamic flex limit
            if eta_defl > best_eta:
                best_eta = eta_defl
                mode = "aeroelastic_deflection"

        s_cur = float(sp_s[best_idx])
        best_load = ComponentLoad(
            component=side_model.component_id,
            surface_name=side_model.surface_name,
            side=side_model.side,
            span_station_m=s_cur,
            span_fraction=s_cur / max(side_model.total_span_m, 1e-9),
            bending_moment_nm=float(m_mag[best_idx]),
            shear_force_n=float(v_mag[best_idx]),
            bending_stress_pa=float(sigma_b[best_idx]),
            shear_stress_pa=float(tau_s[best_idx]),
            stress_ratio=best_eta,
            failure_mode=mode if best_eta >= 1.0 else "ok",
        )
        loads[side_model.component_id] = best_load
        if best_eta >= 1.0:
            failed.append(best_load)

        surface_root_reactions.append(
            (side_model.parent_name, side_model.root_attach_pos_m, root_force, root_moment)
        )

    # 2. Boom bending & shear (free-free vectorized cumulative integration)
    unallocated_aero = active_mass * f_spec - total_surface_aero_force

    for b_name, bm in model.booms.items():
        if bm.component_id in detached:
            continue
        bc = boom_cache[b_name]
        n_seg = bc["n_seg"]
        seg_pos = bc["seg_pos"]
        seg_frc = -bc["seg_mass"] * _inertial_accel_batch(seg_pos)
        if b_name == model.primary_boom_name:
            seg_frc = seg_frc + (unallocated_aero / n_seg)[None, :]

        pt_s_list = [bc["seg_s"]]
        pt_p_list = [seg_pos]
        pt_f_list = [seg_frc]
        pt_m_list = [np.zeros((n_seg, 3), dtype=float)]

        bal_positions = []
        bal_s = []
        bal_masses = []
        for bal in model.ballasts:
            if bal.component_id in detached or bal.parent_boom != b_name:
                continue
            bal_positions.append(bal.position_m)
            bal_s.append(bal.frac_along_boom * bm.length_m)
            bal_masses.append(bal.mass_kg)
        if bal_positions:
            bp = np.asarray(bal_positions, dtype=float)
            bm_arr = np.asarray(bal_masses, dtype=float)
            bf = -bm_arr[:, None] * _inertial_accel_batch(bp)
            pt_s_list.append(np.asarray(bal_s, dtype=float))
            pt_p_list.append(bp)
            pt_f_list.append(bf)
            pt_m_list.append(np.zeros((len(bp), 3), dtype=float))

        r_s = []
        r_p = []
        r_f = []
        r_m = []
        for p_name, att_pos, r_force, r_moment in surface_root_reactions:
            if p_name == b_name or (p_name not in model.booms and b_name == model.primary_boom_name):
                _, frac = _point_to_segment_fraction(att_pos, bm.start_m, bm.end_m)
                r_s.append(frac * bm.length_m)
                r_p.append(att_pos)
                r_f.append(r_force)
                r_m.append(r_moment)
        if r_s:
            pt_s_list.append(np.asarray(r_s, dtype=float))
            pt_p_list.append(np.asarray(r_p, dtype=float))
            pt_f_list.append(np.asarray(r_f, dtype=float))
            pt_m_list.append(np.asarray(r_m, dtype=float))

        all_s = np.concatenate(pt_s_list)
        all_p = np.concatenate(pt_p_list, axis=0)
        all_f = np.concatenate(pt_f_list, axis=0)
        all_m = np.concatenate(pt_m_list, axis=0)

        eval_s = bc["eval_s"]
        eval_pos = bc["eval_pos"]
        n_ep = bc["n_eval_pts"]

        bins = np.searchsorted(eval_s, all_s, side="left")
        mask = bins < n_ep
        bins_m = bins[mask]
        f_m = all_f[mask]
        m0_m = all_m[mask] + _cross3_batch(all_p[mask], f_m)

        v_cum = np.cumsum(_bincount_vec3(bins_m, f_m, n_ep), axis=0)
        m0_cum = np.cumsum(_bincount_vec3(bins_m, m0_m, n_ep), axis=0)
        m_all = m0_cum - _cross3_batch(eval_pos, v_cum)

        sigma_b, tau_s, m_mag, v_mag, eta_arr, bend_dom = _section_stress_ratio_batch(
            moment_vecs=m_all,
            shear_vecs=v_cum,
            axis_along=bc["axis_along"],
            axis_width=bc["axis_width"],
            axis_height=bc["axis_height"],
            cs=bm.cs,
            sigma_y=bc["sigma_y"],
            tau_y=bc["tau_y"],
            is_circular=bc["is_circ"],
        )

        best_idx = int(np.argmax(eta_arr))
        best_eta = float(eta_arr[best_idx])
        mode = "bending" if bool(bend_dom[best_idx]) else "shear"
        best_boom_load = ComponentLoad(
            component=bm.component_id,
            surface_name=None,
            side=None,
            span_station_m=float(eval_s[best_idx]),
            span_fraction=float(bc["eval_frac"][best_idx]),
            bending_moment_nm=float(m_mag[best_idx]),
            shear_force_n=float(v_mag[best_idx]),
            bending_stress_pa=float(sigma_b[best_idx]),
            shear_stress_pa=float(tau_s[best_idx]),
            stress_ratio=best_eta,
            failure_mode=mode if best_eta >= 1.0 else "ok",
        )
        loads[bm.component_id] = best_boom_load
        if best_eta >= 1.0:
            failed.append(best_boom_load)

    if not loads:
        return StructuralLoadResult(peak_stress_ratio=0.0, peak_component="none")

    peak_entry = max(loads.values(), key=lambda c: c.stress_ratio)
    return StructuralLoadResult(
        peak_stress_ratio=peak_entry.stress_ratio,
        peak_component=peak_entry.component,
        failed_components=failed,
        loads=loads,
    )
