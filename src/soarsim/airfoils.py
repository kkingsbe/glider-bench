"""Airfoil parsing, geometry & anti-OOD validation, and 360-deg NeuralFoil + Viterna polars."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from math import comb
import re
from typing import Any, Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray

# Lazy-imported so pure geometry tests work fast and neuralfoil import cost is paid once
_nf_module = None


def _get_neuralfoil():
    global _nf_module
    if _nf_module is None:
        import neuralfoil as nf

        _nf_module = nf
    return _nf_module


class AirfoilValidationError(ValueError):
    """Raised when an airfoil fails geometric, smoothness, or confidence validation."""


@dataclass(frozen=True)
class AirfoilValidationResult:
    """Structured result from airfoil geometry and OOD validation."""

    valid: bool
    errors: list[str]
    thickness_to_chord: float
    min_confidence: float
    airfoil: ParsedAirfoil | None = None

    @property
    def max_thickness_frac(self) -> float:
        return self.thickness_to_chord

    @property
    def area_frac(self) -> float:
        if self.airfoil is None or len(self.airfoil.x_grid) == 0:
            return 0.0
        t = np.maximum(0.0, self.airfoil.y_upper - self.airfoil.y_lower)
        return float(np.trapezoid(t, self.airfoil.x_grid))

    def thickness_at(self, x_frac: float) -> float:
        if self.airfoil is None:
            return 0.0
        return self.airfoil.thickness_at(x_frac)


# ---------------------------------------------------------------------------
# Parsing & normalization
# ---------------------------------------------------------------------------


def parse_naca4(code: str, n_points: int = 81) -> NDArray[np.float64]:
    """Generate normalized closed Selig coordinates for a NACA 4-digit airfoil."""
    cleaned = re.sub(r"^(naca[\s_-]*)", "", code.strip(), flags=re.IGNORECASE)
    if not re.fullmatch(r"\d{4}", cleaned):
        raise AirfoilValidationError(f"Invalid NACA 4-digit specification: '{code}'")

    m = int(cleaned[0]) / 100.0
    p = int(cleaned[1]) / 10.0
    t = int(cleaned[2:4]) / 100.0

    # Cosine spacing for smooth LE and TE resolution
    beta = np.linspace(0.0, np.pi, n_points)
    x = 0.5 * (1.0 - np.cos(beta))

    # Closed trailing edge thickness distribution (-0.1036 coefficient)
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
        dyc_dx = np.zeros_like(x)
    else:
        yc = np.where(
            x < p,
            (m / p**2) * (2.0 * p * x - x**2),
            (m / (1.0 - p) ** 2) * ((1.0 - 2.0 * p) + 2.0 * p * x - x**2),
        )
        dyc_dx = np.where(
            x < p,
            (2.0 * m / p**2) * (p - x),
            (2.0 * m / (1.0 - p) ** 2) * (p - x),
        )

    theta = np.arctan(dyc_dx)
    xu = x - yt * np.sin(theta)
    yu = yc + yt * np.cos(theta)
    xl = x + yt * np.sin(theta)
    yl = yc - yt * np.cos(theta)

    # Exact closed endpoints
    xu[0], yu[0] = 0.0, 0.0
    xl[0], yl[0] = 0.0, 0.0
    xu[-1], yu[-1] = 1.0, 0.0
    xl[-1], yl[-1] = 1.0, 0.0

    # Selig ordering: TE -> upper -> LE -> lower -> TE
    x_selig = np.concatenate([xu[::-1], xl[1:]])
    y_selig = np.concatenate([yu[::-1], yl[1:]])
    return np.column_stack([x_selig, y_selig]).astype(np.float64)


def parse_cst(
    upper_weights: Sequence[float],
    lower_weights: Sequence[float],
    n1: float = 0.5,
    n2: float = 1.0,
    dz_te: float = 0.0,
    n_points: int = 81,
) -> NDArray[np.float64]:
    """Generate normalized closed Selig coordinates from Kulfan CST weights.

    Uses standard signed Kulfan convention: ``y(x) = C(x) * sum_i w_i B_i(x)``
    where ``lower_weights`` are typically negative for thickness below the chordline.
    """
    wu = np.asarray(upper_weights, dtype=np.float64)
    wl = np.asarray(lower_weights, dtype=np.float64)
    if wu.ndim != 1 or wl.ndim != 1 or len(wu) < 2 or len(wl) < 2:
        raise AirfoilValidationError("CST weights must be 1D sequences with length >= 2")
    if not (np.all(np.isfinite(wu)) and np.all(np.isfinite(wl))):
        raise AirfoilValidationError("CST weights contain non-finite values")

    beta = np.linspace(0.0, np.pi, n_points)
    x = 0.5 * (1.0 - np.cos(beta))

    class_fn = (x**n1) * ((1.0 - x) ** n2)

    def _shape_fn(weights: NDArray[np.float64]) -> NDArray[np.float64]:
        order = len(weights) - 1
        s = np.zeros_like(x)
        for i, w in enumerate(weights):
            bern = comb(order, i) * (x**i) * ((1.0 - x) ** (order - i))
            s += w * bern
        return s

    yu = class_fn * _shape_fn(wu) + x * (0.5 * dz_te)
    yl = class_fn * _shape_fn(wl) - x * (0.5 * dz_te)
    yu[0], yl[0] = 0.0, 0.0
    yu[-1], yl[-1] = 1.0 * 0.0, 0.0

    x_selig = np.concatenate([x[::-1], x[1:]])
    y_selig = np.concatenate([yu[::-1], yl[1:]])
    return np.column_stack([x_selig, y_selig]).astype(np.float64)


def _segments_intersect(
    p1: NDArray[np.float64],
    p2: NDArray[np.float64],
    p3: NDArray[np.float64],
    p4: NDArray[np.float64],
) -> bool:
    """Return True if closed segments (p1, p2) and (p3, p4) properly intersect."""
    d1 = p2 - p1
    d2 = p4 - p3
    denom = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(denom) < 1e-12:
        return False
    diff = p3 - p1
    t = (diff[0] * d2[1] - diff[1] * d2[0]) / denom
    u = (diff[0] * d1[1] - diff[1] * d1[0]) / denom
    return (1e-9 < t < 1.0 - 1e-9) and (1e-9 < u < 1.0 - 1e-9)


def _has_self_intersection(coords: NDArray[np.float64]) -> bool:
    """Check closed airfoil polyline for non-adjacent segment intersections."""
    n_seg = len(coords) - 1
    if n_seg < 4:
        return True
    p_start = coords[:-1]
    p_end = coords[1:]
    min_x = np.minimum(p_start[:, 0], p_end[:, 0])
    max_x = np.maximum(p_start[:, 0], p_end[:, 0])
    min_y = np.minimum(p_start[:, 1], p_end[:, 1])
    max_y = np.maximum(p_start[:, 1], p_end[:, 1])

    for i in range(n_seg):
        for j in range(i + 2, n_seg):
            # Adjacent wrap-around edge at TE
            if i == 0 and j == n_seg - 1:
                continue
            if (
                max_x[i] < min_x[j]
                or max_x[j] < min_x[i]
                or max_y[i] < min_y[j]
                or max_y[j] < min_y[i]
            ):
                continue
            if _segments_intersect(p_start[i], p_end[i], p_start[j], p_end[j]):
                return True
    return False


def _normalize_and_extract_surfaces(
    raw_coords: ArrayLike,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64], NDArray[np.float64], list[str]]:
    """Normalize coordinates to unit chord and split into upper/lower surfaces.

    Returns ``(coords_selig, x_grid, y_upper, y_lower, errors)``.
    """
    errors: list[str] = []
    pts = np.asarray(raw_coords, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[1] != 2:
        raise AirfoilValidationError(
            f"Airfoil coordinates must have shape (N, 2), got {pts.shape}"
        )
    if len(pts) < 15:
        raise AirfoilValidationError(
            f"Airfoil needs at least 15 coordinate points, got {len(pts)}"
        )
    if not np.all(np.isfinite(pts)):
        raise AirfoilValidationError("Airfoil coordinates contain NaN or Inf")

    x_min = float(np.min(pts[:, 0]))
    x_max = float(np.max(pts[:, 0]))
    chord = x_max - x_min
    if chord <= 1e-6:
        raise AirfoilValidationError("Airfoil chord length must be > 0")

    le_idx = int(np.argmin(pts[:, 0]))
    y_le = float(pts[le_idx, 1])

    norm = np.empty_like(pts)
    norm[:, 0] = (pts[:, 0] - x_min) / chord
    norm[:, 1] = (pts[:, 1] - y_le) / chord

    # Check closure
    te_gap = float(np.linalg.norm(norm[0] - norm[-1]))
    if te_gap > 0.025:
        errors.append(
            f"Airfoil contour is not closed (TE endpoint gap {te_gap:.4f} > 0.025)"
        )
    if norm[0, 0] < 0.95 or norm[-1, 0] < 0.95:
        errors.append(
            "Airfoil must be ordered in closed Selig format starting and ending at trailing edge (x ~ 1)"
        )

    # Close any tiny TE gap cleanly onto midpoint
    te_mid = 0.5 * (norm[0] + norm[-1])
    norm[0] = te_mid
    norm[-1] = te_mid

    if _has_self_intersection(norm):
        errors.append("Airfoil contour is self-intersecting")

    # Split at LE index into upper (TE->LE) and lower (LE->TE)
    if le_idx <= 3 or le_idx >= len(norm) - 4:
        errors.append("Leading edge index is too close to contour start/end")
        return norm, np.array([]), np.array([]), np.array([]), errors

    upper_raw = norm[: le_idx + 1][::-1]  # now LE -> TE
    lower_raw = norm[le_idx:]  # LE -> TE

    # Ensure upper is actually above lower in the middle; flip orientation if wound CW vs CCW
    mid_u = float(np.interp(0.3, upper_raw[:, 0], upper_raw[:, 1]))
    mid_l = float(np.interp(0.3, lower_raw[:, 0], lower_raw[:, 1]))
    if mid_u < mid_l:
        norm = norm[::-1].copy()
        le_idx = int(np.argmin(norm[:, 0]))
        upper_raw = norm[: le_idx + 1][::-1]
        lower_raw = norm[le_idx:]

    # Check x-monotonicity on both branches
    if np.any(np.diff(upper_raw[:, 0]) < -1e-4):
        errors.append("Upper surface x-coordinates are non-monotonic (backtracking)")
    if np.any(np.diff(lower_raw[:, 0]) < -1e-4):
        errors.append("Lower surface x-coordinates are non-monotonic (backtracking)")

    # Sort tiny numerical jitter out for interpolation
    u_order = np.argsort(upper_raw[:, 0], kind="mergesort")
    l_order = np.argsort(lower_raw[:, 0], kind="mergesort")
    xu_s, yu_s = upper_raw[u_order, 0], upper_raw[u_order, 1]
    xl_s, yl_s = lower_raw[l_order, 0], lower_raw[l_order, 1]

    x_grid = np.linspace(0.0, 1.0, 101)
    y_upper = np.interp(x_grid, xu_s, yu_s)
    y_lower = np.interp(x_grid, xl_s, yl_s)

    thickness = y_upper - y_lower
    if np.any(thickness[1:-1] < -1e-5):
        errors.append("Upper and lower airfoil surfaces cross (negative thickness)")

    return norm, x_grid, y_upper, y_lower, errors


def _check_smoothness(x_grid: NDArray[np.float64], y_upper: NDArray[np.float64], y_lower: NDArray[np.float64]) -> list[str]:
    """Check upper and lower surfaces for jagged / sawtooth adversarial artifacts."""
    errors: list[str] = []
    if len(x_grid) < 20:
        return errors

    # Exclude the high-curvature leading edge nose (x < 0.04) and very tip of TE (x > 0.98)
    mask = (x_grid >= 0.04) & (x_grid <= 0.98)
    xm = x_grid[mask]
    dx = np.diff(xm)

    for label, y in (("upper", y_upper[mask]), ("lower", y_lower[mask])):
        slopes = np.diff(y) / dx
        angles = np.arctan(slopes)
        d_angles_deg = np.abs(np.rad2deg(np.diff(angles)))
        max_turn = float(np.max(d_angles_deg))
        total_turn = float(np.sum(d_angles_deg))

        # Count sharp slope reversals (oscillations in curvature)
        d2 = np.diff(slopes)
        # Ignore tiny numeric noise < 0.015 in slope jump
        significant = np.abs(d2) > 0.03
        sig_d2 = d2[significant]
        sign_flips = int(np.sum(sig_d2[:-1] * sig_d2[1:] < 0)) if len(sig_d2) >= 2 else 0

        if max_turn > 12.0:
            errors.append(
                f"Airfoil {label} surface is not smooth (max segment turn {max_turn:.1f} deg > 12 deg)"
            )
        elif total_turn > 90.0:
            errors.append(
                f"Airfoil {label} surface has excessive curvature variation ({total_turn:.1f} deg > 90 deg)"
            )
        elif sign_flips >= 6:
            errors.append(
                f"Airfoil {label} surface contains high-frequency oscillations ({sign_flips} curvature reversals)"
            )
    return errors


# ---------------------------------------------------------------------------
# Polar Cache (NeuralFoil + Viterna-Corrigan 360-deg blend)
# ---------------------------------------------------------------------------

_RE_GRID = np.geomspace(1.5e4, 5.0e5, 8)
_LOG_RE_GRID = np.log(_RE_GRID)
_NF_ALPHA_DEG = np.linspace(-20.0, 25.0, 31)  # 1.5 deg spacing
_FULL_ALPHA_DEG = np.linspace(-180.0, 180.0, 361)  # 1.0 deg spacing
_FULL_ALPHA_RAD = np.deg2rad(_FULL_ALPHA_DEG)
_D_ALPHA_RAD = float(_FULL_ALPHA_RAD[1] - _FULL_ALPHA_RAD[0])
_D_LOG_RE = float(_LOG_RE_GRID[1] - _LOG_RE_GRID[0])

_POLAR_CACHE: dict[str, "AirfoilPolar"] = {}
_CONFIDENCE_CACHE: dict[str, float] = {}


@dataclass
class AirfoilPolar:
    """Fast vectorized 360-deg (alpha, Re) polar lookup table."""

    name: str
    cl_table: NDArray[np.float64]  # (361, n_re)
    cd_table: NDArray[np.float64]  # (361, n_re)
    cm_table: NDArray[np.float64]  # (361, n_re)
    min_confidence: float

    def lookup(
        self, alpha_rad: ArrayLike, re: ArrayLike
    ) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
        """Vectorized bilinear lookup of ``(cl, cd, cm)`` over ``[-pi, pi]`` and ``Re``."""
        if (
            isinstance(alpha_rad, np.ndarray)
            and isinstance(re, np.ndarray)
            and alpha_rad.ndim == 1
            and re.shape == alpha_rad.shape
        ):
            a_flat = alpha_rad
            r_flat = re
            scalar = False
            shape = a_flat.shape
        else:
            a = np.asarray(alpha_rad, dtype=np.float64)
            r = np.asarray(re, dtype=np.float64)
            scalar = a.ndim == 0 and r.ndim == 0
            a_b, r_b = np.broadcast_arrays(a, r)
            shape = a_b.shape
            a_flat = a_b.ravel()
            r_flat = r_b.ravel()

        # Wrap alpha cleanly into [-pi, pi]
        a_wrapped = (a_flat + np.pi) % (2.0 * np.pi) - np.pi
        u = ((a_wrapped + np.pi) / _D_ALPHA_RAD).clip(0.0, len(_FULL_ALPHA_RAD) - 1.000001)
        i0 = u.astype(np.intp)
        wa = u - i0

        log_r = np.log(r_flat.clip(_RE_GRID[0], _RE_GRID[-1]))
        v = ((log_r - _LOG_RE_GRID[0]) / _D_LOG_RE).clip(0.0, len(_RE_GRID) - 1.000001)
        j0 = v.astype(np.intp)
        wr = v - j0

        n_re = len(_RE_GRID)
        idx00 = i0 * n_re + j0
        idx10 = idx00 + n_re
        w00 = (1.0 - wa) * (1.0 - wr)
        w10 = wa * (1.0 - wr)
        w01 = (1.0 - wa) * wr
        w11 = wa * wr

        cl_f = self.cl_table.ravel()
        cd_f = self.cd_table.ravel()
        cm_f = self.cm_table.ravel()

        cl = (w00 * cl_f[idx00] + w10 * cl_f[idx10] + w01 * cl_f[idx00 + 1] + w11 * cl_f[idx10 + 1]).reshape(shape)
        cd = (w00 * cd_f[idx00] + w10 * cd_f[idx10] + w01 * cd_f[idx00 + 1] + w11 * cd_f[idx10 + 1]).reshape(shape)
        cm = (w00 * cm_f[idx00] + w10 * cm_f[idx10] + w01 * cm_f[idx00 + 1] + w11 * cm_f[idx10 + 1]).reshape(shape)

        if scalar:
            return float(cl), float(cd), float(cm)  # type: ignore[return-value]
        return cl, cd, cm


def _viterna_corrigan(
    alpha_deg: NDArray[np.float64],
    alpha_s_pos_deg: float,
    cl_s_pos: float,
    cd_s_pos: float,
    alpha_s_neg_deg: float,
    cl_s_neg: float,
    cd_s_neg: float,
    cd_max: float = 1.32,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    """Compute Viterna-Corrigan post-stall polar over [-180, 180] deg."""
    a_rad = np.deg2rad(alpha_deg)
    cl_out = np.zeros_like(a_rad)
    cd_out = np.zeros_like(a_rad)

    a1 = cd_max / 2.0
    b1 = cd_max

    def _coeffs(a_s_deg: float, cl_s: float, cd_s: float) -> tuple[float, float]:
        a_s = np.deg2rad(a_s_deg)
        s = np.sin(a_s)
        c = np.cos(a_s)
        if abs(s) < 1e-4:
            s = np.sign(s) * 1e-4 if s != 0 else 1e-4
        a2 = (cl_s - cd_max * s * c) * s / max(c**2, 1e-4)
        b2 = (cd_s - cd_max * s**2) / max(abs(c), 1e-4) * np.sign(c)
        return float(a2), float(b2)

    a2_p, b2_p = _coeffs(alpha_s_pos_deg, cl_s_pos, cd_s_pos)
    a2_n, b2_n = _coeffs(alpha_s_neg_deg, cl_s_neg, cd_s_neg)

    for idx, ang in enumerate(a_rad):
        abs_ang = abs(ang)
        if abs_ang <= 0.5 * np.pi:
            if ang >= 0.0:
                a2, b2 = a2_p, b2_p
            else:
                a2, b2 = a2_n, b2_n
            s = np.sin(ang)
            c = np.cos(ang)
            if abs(s) < 1e-3:
                cl_val = 0.0
            else:
                cl_val = a1 * np.sin(2.0 * ang) + a2 * (c**2) / s
            cd_val = max(0.01, b1 * (s**2) + b2 * abs(c))
        else:
            # Backwards / tailslide flow (90 < |alpha| <= 180 deg)
            # Smooth symmetric flat-plate behavior matching at +/-90 and vanishing CL at +/-180
            s = np.sin(ang)
            cl_val = 0.85 * a1 * np.sin(2.0 * ang)
            cd_val = max(0.02, 0.04 + (b1 - 0.04) * (s**2))

        cl_out[idx] = cl_val
        cd_out[idx] = cd_val

    # Center of pressure shifts toward 0.50c in deep stall -> Cm_c4 = -0.25 * CN
    cn = cl_out * np.cos(a_rad) + cd_out * np.sin(a_rad)
    cm_out = -0.25 * cn
    return cl_out, cd_out, cm_out


def _build_polar(coords: NDArray[np.float64], name: str, n_crit: float = 5.5) -> AirfoilPolar:
    """Evaluate NeuralFoil across Re and alpha, then blend with Viterna-Corrigan to 360 deg."""
    nf = _get_neuralfoil()
    n_alpha_full = len(_FULL_ALPHA_DEG)
    n_re = len(_RE_GRID)

    cl_table = np.zeros((n_alpha_full, n_re), dtype=np.float64)
    cd_table = np.zeros((n_alpha_full, n_re), dtype=np.float64)
    cm_table = np.zeros((n_alpha_full, n_re), dtype=np.float64)
    min_conf = 1.0

    # Blend zone transitions smoothly between NeuralFoil attached/near-stall and Viterna
    pos_blend_start, pos_blend_end = 15.0, 24.0
    neg_blend_start, neg_blend_end = -12.0, -20.0

    for j, re_val in enumerate(_RE_GRID):
        res = nf.get_aero_from_coordinates(
            coordinates=coords,
            alpha=_NF_ALPHA_DEG,
            Re=float(re_val),
            n_crit=n_crit,
            model_size="large",
        )
        cl_nf = np.asarray(res["CL"], dtype=np.float64)
        cd_nf = np.maximum(np.asarray(res["CD"], dtype=np.float64), 0.002)
        cm_nf = np.asarray(res["CM"], dtype=np.float64)
        conf_nf = np.asarray(res["analysis_confidence"], dtype=np.float64)

        # Confidence inside nominal attached flight envelope [-4, 10] deg
        nom_mask = (_NF_ALPHA_DEG >= -4.5) & (_NF_ALPHA_DEG <= 10.5)
        if np.any(nom_mask):
            min_conf = min(min_conf, float(np.min(conf_nf[nom_mask])))

        # Anchor Viterna at peak/stall CL points
        pos_region = (_NF_ALPHA_DEG >= 6.0) & (_NF_ALPHA_DEG <= 18.0)
        neg_region = (_NF_ALPHA_DEG >= -16.0) & (_NF_ALPHA_DEG <= -6.0)
        idx_pos = int(np.where(pos_region)[0][np.argmax(cl_nf[pos_region])])
        idx_neg = int(np.where(neg_region)[0][np.argmin(cl_nf[neg_region])])

        cl_vc, cd_vc, cm_vc = _viterna_corrigan(
            _FULL_ALPHA_DEG,
            float(_NF_ALPHA_DEG[idx_pos]),
            float(cl_nf[idx_pos]),
            float(cd_nf[idx_pos]),
            float(_NF_ALPHA_DEG[idx_neg]),
            float(cl_nf[idx_neg]),
            float(cd_nf[idx_neg]),
        )

        # Interpolate NeuralFoil onto full grid inside [-20, 25]
        cl_nf_full = np.interp(_FULL_ALPHA_DEG, _NF_ALPHA_DEG, cl_nf)
        cd_nf_full = np.interp(_FULL_ALPHA_DEG, _NF_ALPHA_DEG, cd_nf)
        cm_nf_full = np.interp(_FULL_ALPHA_DEG, _NF_ALPHA_DEG, cm_nf)

        # Smooth cosine blend weights w_nf in [0, 1]
        w_nf = np.zeros_like(_FULL_ALPHA_DEG)
        mid = (_FULL_ALPHA_DEG >= neg_blend_start) & (_FULL_ALPHA_DEG <= pos_blend_start)
        w_nf[mid] = 1.0

        pos_ramp = (_FULL_ALPHA_DEG > pos_blend_start) & (_FULL_ALPHA_DEG < pos_blend_end)
        t_pos = (_FULL_ALPHA_DEG[pos_ramp] - pos_blend_start) / (pos_blend_end - pos_blend_start)
        w_nf[pos_ramp] = 0.5 * (1.0 + np.cos(np.pi * t_pos))

        neg_ramp = (_FULL_ALPHA_DEG > neg_blend_end) & (_FULL_ALPHA_DEG < neg_blend_start)
        t_neg = (neg_blend_start - _FULL_ALPHA_DEG[neg_ramp]) / (neg_blend_start - neg_blend_end)
        w_nf[neg_ramp] = 0.5 * (1.0 + np.cos(np.pi * t_neg))

        cl_table[:, j] = w_nf * cl_nf_full + (1.0 - w_nf) * cl_vc
        cd_table[:, j] = np.maximum(0.002, w_nf * cd_nf_full + (1.0 - w_nf) * cd_vc)
        cm_table[:, j] = w_nf * cm_nf_full + (1.0 - w_nf) * cm_vc

    return AirfoilPolar(
        name=name,
        cl_table=cl_table,
        cd_table=cd_table,
        cm_table=cm_table,
        min_confidence=min_conf,
    )


# ---------------------------------------------------------------------------
# Plate polar (flat and circular-arc cambered sheet). See docs/design-v2/plate-polar.md.
# ---------------------------------------------------------------------------

# Balla and Vad 2022, AIAA Journal 60(12), 6620-6632, Eqs. 10-14, Tables 3-6. Rows are powers of h
# (percent of chord), columns powers of alpha (degrees).
_BALLA_A = ((7.25e-3, 1.45e-1, -5.76e-3), (7.16e-2, -2.58e-2, 2.28e-3), (6.39e-4, 3.74e-3, -3.59e-4))
_BALLA_B = ((-3.07e-7, 3.62e-7, -3.59e-8), (-8.72e-8, 6.53e-9, 1.00e-8), (5.23e-8, -9.12e-9, -8.08e-10))
_BALLA_C = ((1.78e-2, 5.38e-3, 1.05e-3), (-2.17e-3, -2.31e-4, 3.94e-4), (8.41e-4, 1.42e-4, -5.03e-5))
_BALLA_D = ((-1.41e-7, 1.46e-8, -6.09e-10), (5.30e-8, 1.69e-9, 1.04e-9), (-7.43e-9, -1.61e-9, 1.67e-11))
PLATE_MEASURED_ALPHA_MAX_DEG = 8.0
PLATE_CD_MAX = 1.32  # the same deep-stall plateau the airfoil polars use
PLATE_THICKNESS_REF = 0.03  # the measured plates were 3 % thick
_PLATE_CACHE: dict[tuple[float, float], "AirfoilPolar"] = {}


def _balla_poly(m: Sequence[Sequence[float]], alpha_deg: ArrayLike, h_pct: float) -> NDArray[np.float64]:
    a = np.asarray(alpha_deg, dtype=np.float64)
    return sum(m[j][i] * h_pct**j * a**i for j in range(3) for i in range(3))


def balla_vad_plate(alpha_deg: ArrayLike, h_pct: float, re: float) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Section lift and drag of a 3 % thick circular-arc plate, valid for alpha 0 to 8 deg, camber 0 to 8 %
    of chord and Re 4e4 to 1.4e5. Outside the Re range the end values are held."""
    re_c = float(np.clip(re, 4.0e4, 1.4e5))
    cl = _balla_poly(_BALLA_A, alpha_deg, h_pct) - _balla_poly(_BALLA_B, alpha_deg, h_pct) * (1.0e5 - re_c)
    cd = _balla_poly(_BALLA_C, alpha_deg, h_pct) - _balla_poly(_BALLA_D, alpha_deg, h_pct) * (1.0e5 - re_c)
    return cl, cd


def _plate_thickness_cd_factor(t_over_c: float) -> float:
    # Assumption, no source: the measured plates are 3 % thick with rounded edges.
    return max(0.9, 1.0 + 4.0 * (t_over_c - PLATE_THICKNESS_REF))


def _cosine_weight(alpha: NDArray[np.float64], full: float, zero: float) -> NDArray[np.float64]:
    """1 where alpha is on the `full` side of the ramp, 0 beyond `zero`, a cosine ramp between."""
    t = np.clip((alpha - full) / (zero - full), 0.0, 1.0)
    return 0.5 * (1.0 + np.cos(np.pi * t))


def plate_zero_lift_alpha_deg(camber_frac: float) -> float:
    """Zero-lift angle of the plate polar at Re = 1e5: the root of the linear extension below alpha = 0."""
    h = 100.0 * round(camber_frac, 3)
    if h <= 0.0:
        return 0.0
    cl0 = float(balla_vad_plate(0.0, h, 1.0e5)[0])
    k = _plate_lift_slope(h, 1.0e5)
    return float(np.clip(-cl0 / k, -10.0, 0.0))


def _plate_lift_slope(h_pct: float, re: float) -> float:
    cl, _ = balla_vad_plate(np.array([1.0, 3.0]), h_pct, re)
    return float((cl[1] - cl[0]) / 2.0)  # central difference at alpha = 2 deg, per degree


def _build_plate_polar(camber_frac: float, t_over_c: float) -> AirfoilPolar:
    h = 100.0 * camber_frac
    n_alpha, n_re = len(_FULL_ALPHA_DEG), len(_RE_GRID)
    cl_table = np.zeros((n_alpha, n_re))
    cd_table = np.zeros((n_alpha, n_re))
    cm_table = np.zeros((n_alpha, n_re))
    a_s = PLATE_MEASURED_ALPHA_MAX_DEG
    thick = _plate_thickness_cd_factor(t_over_c)
    cm_att = -np.pi * 0.6 * camber_frac  # thin-airfoil value scaled by 0.6 (assumption), nose-down negative
    pos = np.arange(0.0, a_s + 0.5)
    for j, re_val in enumerate(_RE_GRID):
        cl_pos, cd_pos = balla_vad_plate(pos, h, re_val)
        cd_pos = np.asarray(cd_pos) * thick
        if h <= 0.0:
            cl_pos = np.asarray(cl_pos).copy()
            cl_pos[0] = 0.0  # a flat plate has no lift at zero angle
            alpha0, a_ls = 0.0, -a_s
        else:
            cl0 = float(cl_pos[0])
            k = _plate_lift_slope(h, re_val)
            alpha0 = float(np.clip(-cl0 / k, -10.0, 0.0))
            a_ls = alpha0 - 6.0
        # Attached branch on the full grid. Above 8 deg the values are held for the blend into stall.
        cl_att = np.empty(n_alpha)
        cd_att = np.empty(n_alpha)
        up = _FULL_ALPHA_DEG >= 0.0
        a_up = np.clip(_FULL_ALPHA_DEG[up], 0.0, a_s)
        cl_att[up] = np.interp(a_up, pos, cl_pos)
        cd_att[up] = np.interp(a_up, pos, cd_pos)
        lo = ~up
        a_lo = _FULL_ALPHA_DEG[lo]
        if h <= 0.0:
            cl_att[lo] = -np.interp(np.clip(-a_lo, 0.0, a_s), pos, cl_pos)
            cd_att[lo] = np.interp(np.clip(-a_lo, 0.0, a_s), pos, cd_pos)
        else:
            a_lo_c = np.maximum(a_lo, a_ls)
            cl_att[lo] = cl0 + k * a_lo_c
            cd_att[lo] = cd_pos[0] + 0.0007 * a_lo_c**2 * thick
        cl_ls, cd_ls = (-float(cl_pos[-1]), float(cd_pos[-1])) if h <= 0.0 else (
            cl0 + k * a_ls, cd_pos[0] + 0.0007 * a_ls**2 * thick)
        cl_vc, cd_vc, cm_vc = _viterna_corrigan(_FULL_ALPHA_DEG, a_s, float(cl_pos[-1]), float(cd_pos[-1]), a_ls,
                                                cl_ls, cd_ls, PLATE_CD_MAX)
        w = np.minimum(_cosine_weight(_FULL_ALPHA_DEG, a_s, a_s + 6.0),
                       _cosine_weight(-_FULL_ALPHA_DEG, -a_ls, -a_ls + 6.0))
        cl_table[:, j] = w * cl_att + (1.0 - w) * cl_vc
        cd_table[:, j] = np.maximum(0.002, w * cd_att + (1.0 - w) * cd_vc)
        cm_table[:, j] = w * cm_att + (1.0 - w) * cm_vc
    return AirfoilPolar(name=f"plate h={h:.1f}% t/c={t_over_c:.3f}", cl_table=cl_table, cd_table=cd_table,
                        cm_table=cm_table, min_confidence=1.0)


def plate_polar(camber_frac: float, thickness_over_chord: float) -> AirfoilPolar:
    """Cached 360-deg polar of a flat or circular-arc cambered plate, as the (361 x 8) tables an airfoil has."""
    key = (round(float(camber_frac), 3), round(float(thickness_over_chord) / 0.005) * 0.005)
    if key not in _PLATE_CACHE:
        _PLATE_CACHE[key] = _build_plate_polar(*key)
    return _PLATE_CACHE[key]


# ---------------------------------------------------------------------------
# ParsedAirfoil & Public Validator
# ---------------------------------------------------------------------------


@dataclass
class ParsedAirfoil:
    """Validated unit-chord airfoil geometry with thickness & cached 360-deg polar."""

    name: str
    coordinates: NDArray[np.float64]
    x_grid: NDArray[np.float64]
    y_upper: NDArray[np.float64]
    y_lower: NDArray[np.float64]
    thickness_to_chord: float
    camber_max: float
    _cache_key: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        rounded = np.round(self.coordinates, 6)
        self._cache_key = hashlib.sha256(rounded.tobytes()).hexdigest()

    def upper_lower_at(self, x_c: float) -> tuple[float, float]:
        """Return normalized ``(y_upper, y_lower)`` at chordwise station ``x_c`` in ``[0, 1]``."""
        xc = float(np.clip(x_c, 0.0, 1.0))
        yu = float(np.interp(xc, self.x_grid, self.y_upper))
        yl = float(np.interp(xc, self.x_grid, self.y_lower))
        return yu, yl

    def thickness_at(self, x_c: float) -> float:
        """Return exact normalized local thickness ``t/c`` at chordwise station ``x_c``."""
        yu, yl = self.upper_lower_at(x_c)
        return max(0.0, yu - yl)

    def polar(self, n_crit: float = 5.5) -> AirfoilPolar:
        """Return cached 360-deg polar table for this airfoil."""
        key = f"{self._cache_key}:{n_crit:.2f}"
        if key not in _POLAR_CACHE:
            _POLAR_CACHE[key] = _build_polar(self.coordinates, self.name, n_crit=n_crit)
        return _POLAR_CACHE[key]


def _extract_raw_from_spec(spec: Any) -> tuple[str, NDArray[np.float64]]:
    """Convert any supported airfoil representation into ``(name, raw_coordinates)``."""
    if isinstance(spec, ParsedAirfoil):
        return spec.name, spec.coordinates
    if isinstance(spec, str):
        return f"NACA {spec.strip()}", parse_naca4(spec)
    if isinstance(spec, (list, tuple, np.ndarray)):
        return "custom_coords", np.asarray(spec, dtype=np.float64)

    # Support dict or Pydantic model (AirfoilSpec) duck-typed across field conventions
    def _get(key: str) -> Any:
        if isinstance(spec, dict):
            return spec.get(key)
        return getattr(spec, key, None)

    naca4 = _get("naca4") or _get("naca")
    coords = _get("coordinates") or _get("coords") or _get("raw")
    cst_u = _get("cst_upper") or _get("upper_weights")
    cst_l = _get("cst_lower") or _get("lower_weights")
    name = _get("name") or "airfoil"

    if naca4 is not None:
        return f"NACA {naca4}", parse_naca4(str(naca4))
    if coords is not None:
        return str(name), np.asarray(coords, dtype=np.float64)
    if cst_u is not None and cst_l is not None:
        dz_te = float(
            _get("te_thickness_frac")
            if _get("te_thickness_frac") is not None
            else (_get("dz_te") or _get("te_thickness") or 0.0)
        )
        return str(name), parse_cst(cst_u, cst_l, dz_te=dz_te)

    raise AirfoilValidationError(
        "Airfoil specification must provide 'naca4', 'coordinates', or ('cst_upper', 'cst_lower')"
    )


def check_neuralfoil_confidence(
    coords: NDArray[np.float64],
    min_required: float = 0.75,
    n_crit: float = 5.5,
) -> float:
    """Evaluate NeuralFoil analysis_confidence across representative flight Re & alpha."""
    rounded = np.round(coords, 6)
    key = f"{hashlib.sha256(rounded.tobytes()).hexdigest()}:{n_crit:.2f}"
    if key in _CONFIDENCE_CACHE:
        return _CONFIDENCE_CACHE[key]

    nf = _get_neuralfoil()
    test_re = (2.0e4, 6.0e4, 1.5e5, 3.5e5)
    test_alpha = np.array([-3.0, 0.0, 3.0, 5.0], dtype=np.float64)

    min_conf = 1.0
    for re_val in test_re:
        res = nf.get_aero_from_coordinates(
            coordinates=coords,
            alpha=test_alpha,
            Re=float(re_val),
            n_crit=n_crit,
            model_size="large",
        )
        conf = np.asarray(res["analysis_confidence"], dtype=np.float64)
        if not np.all(np.isfinite(conf)):
            min_conf = 0.0
            break
        min_conf = min(min_conf, float(np.min(conf)))

    _CONFIDENCE_CACHE[key] = min_conf
    return min_conf


def validate_airfoil(
    spec: Any,
    *,
    min_tc: float = 0.03,
    max_tc: float = 0.25,
    min_confidence: float = 0.75,
    check_confidence: bool = True,
) -> AirfoilValidationResult:
    """Validate an airfoil spec for geometry, thickness bounds, smoothness, and NeuralFoil confidence."""
    try:
        name, raw_coords = _extract_raw_from_spec(spec)
        coords, x_grid, y_upper, y_lower, errors = _normalize_and_extract_surfaces(raw_coords)
    except AirfoilValidationError as exc:
        return AirfoilValidationResult(
            valid=False,
            errors=[str(exc)],
            thickness_to_chord=0.0,
            min_confidence=0.0,
            airfoil=None,
        )

    if len(x_grid) == 0:
        return AirfoilValidationResult(
            valid=False,
            errors=errors,
            thickness_to_chord=0.0,
            min_confidence=0.0,
            airfoil=None,
        )

    thickness = y_upper - y_lower
    tc_max = float(np.max(thickness))
    camber = 0.5 * (y_upper + y_lower)
    camber_max = float(np.max(np.abs(camber)))

    if tc_max < min_tc or tc_max > max_tc:
        errors.append(
            f"Airfoil thickness-to-chord t/c={tc_max:.4f} is outside [{min_tc:.2f}, {max_tc:.2f}]"
        )

    errors.extend(_check_smoothness(x_grid, y_upper, y_lower))

    conf = 1.0
    if not errors and check_confidence:
        try:
            conf = check_neuralfoil_confidence(coords, min_required=min_confidence)
            if conf < min_confidence:
                errors.append(
                    f"Airfoil NeuralFoil analysis_confidence={conf:.3f} < {min_confidence:.2f}: the polar model does not "
                    f"know sections of this shape well enough. Thicker or less cambered sections score higher"
                )
        except Exception as exc:
            conf = 0.0
            errors.append(f"NeuralFoil confidence check failed: {exc}")

    parsed = ParsedAirfoil(
        name=name,
        coordinates=coords,
        x_grid=x_grid,
        y_upper=y_upper,
        y_lower=y_lower,
        thickness_to_chord=tc_max,
        camber_max=camber_max,
    )
    return AirfoilValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        thickness_to_chord=tc_max,
        min_confidence=conf,
        airfoil=parsed if len(errors) == 0 else parsed,
    )


def parse_airfoil(spec: Any, validate: bool = True) -> ParsedAirfoil:
    """Parse and optionally validate an airfoil spec, raising ``AirfoilValidationError`` on failure."""
    res = validate_airfoil(spec, check_confidence=validate)
    if validate and not res.valid:
        raise AirfoilValidationError("; ".join(res.errors))
    if res.airfoil is None:
        raise AirfoilValidationError("; ".join(res.errors) or "Invalid airfoil")
    return res.airfoil
