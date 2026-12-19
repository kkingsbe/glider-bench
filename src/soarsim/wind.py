"""Seeded 3D atmospheric wind field with boundary-layer shear and coherent turbulence.

Coordinate convention (Earth / inertial frame):
- +x: downrange (launch heading psi_0 = 0)
- +y: lateral (left when facing +x, right-handed Z-up frame)
- +z: vertical up (ground at z = 0)
- heading_deg: direction the wind vector blows TOWARD in the horizontal (x, y) plane
  (0 deg = +x tailwind, 90 deg = +y crosswind, 180 deg = -x headwind).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import numpy as np
from numpy.typing import ArrayLike, NDArray


@dataclass
class WindField:
    """Deterministic 3D wind field combining mean wind, vertical shear, and coherent turbulence.

    Parameters
    ----------
    seed:
        Integer RNG seed for deterministic turbulence mode generation.
    mean_speed_mps:
        Reference horizontal wind speed at ``ref_height_m`` (m/s).
    heading_deg:
        Direction wind blows *toward* in degrees from +x toward +y.
    turbulence_intensity:
        Dimensionless horizontal turbulence intensity (sigma / U_ref). When
        ``mean_speed_mps == 0`` and ``turbulence_intensity > 0``, a 2.0 m/s
        convective reference velocity is used.
    vertical_gust_ratio:
        Vertical gust strength well above the ground, as a fraction of the
        horizontal (default 0.5, the usual surface-layer ratio).
    ground_blocking_height_m:
        Height scale over which the ground suppresses vertical gusts: they are
        scaled by ``tanh(z / ground_blocking_height_m)`` (default 2.0 m).
    shear_exp:
        Power-law boundary-layer exponent (default 0.16 for open field).
    ref_height_m:
        Reference anemometer height for ``mean_speed_mps`` (default 10.0 m).
    length_scale_m:
        Integral turbulence length scale (default 20.0 m).
    n_modes:
        Number of 3D Fourier wave modes (default 48).
    """

    seed: int = 0
    mean_speed_mps: float = 0.0
    heading_deg: float = 0.0
    turbulence_intensity: float = 0.0
    shear_exp: float = 0.16
    ref_height_m: float = 10.0
    length_scale_m: float = 20.0
    n_modes: int = 48
    thermal_strength_mps: float = 0.0
    thermal_count: int = 0
    thermal_radius_m: float = 9.0
    vertical_gust_ratio: float = 0.5
    ground_blocking_height_m: float = 2.0

    _dir_xy: NDArray[np.float64] = field(init=False, repr=False)
    _advect_vel: NDArray[np.float64] = field(init=False, repr=False)
    _k_mat: NDArray[np.float64] = field(init=False, repr=False)
    _amp_mat: NDArray[np.float64] = field(init=False, repr=False)
    _omega: NDArray[np.float64] = field(init=False, repr=False)
    _phi: NDArray[np.float64] = field(init=False, repr=False)
    _sigma: float = field(init=False, repr=False)
    _thermal_xy: NDArray[np.float64] = field(init=False, repr=False)
    _thermal_w0: NDArray[np.float64] = field(init=False, repr=False)
    _thermal_r: NDArray[np.float64] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if self.mean_speed_mps < 0.0:
            raise ValueError(f"mean_speed_mps must be >= 0, got {self.mean_speed_mps}")
        if self.turbulence_intensity < 0.0:
            raise ValueError(
                f"turbulence_intensity must be >= 0, got {self.turbulence_intensity}"
            )
        if self.ref_height_m <= 0.0:
            raise ValueError(f"ref_height_m must be > 0, got {self.ref_height_m}")
        if self.vertical_gust_ratio < 0.0:
            raise ValueError(f"vertical_gust_ratio must be >= 0, got {self.vertical_gust_ratio}")
        if self.ground_blocking_height_m <= 0.0:
            raise ValueError(
                f"ground_blocking_height_m must be > 0, got {self.ground_blocking_height_m}"
            )

        heading_rad = np.deg2rad(self.heading_deg)
        self._dir_xy = np.array(
            [np.cos(heading_rad), np.sin(heading_rad)], dtype=np.float64
        )

        # Representative advection velocity at typical glider flight height (~3 m)
        advect_speed = self.mean_speed_mps * (3.0 / self.ref_height_m) ** self.shear_exp
        self._advect_vel = np.array(
            [
                advect_speed * self._dir_xy[0],
                advect_speed * self._dir_xy[1],
                0.0,
            ],
            dtype=np.float64,
        )

        ref_u = self.mean_speed_mps if self.mean_speed_mps > 0.0 else 2.0
        self._sigma = float(self.turbulence_intensity * ref_u)

        rng = np.random.default_rng(int(self.seed))
        m = max(1, int(self.n_modes))

        # Log-spaced wavenumbers covering wavelengths from ~1.5 m (wingspan) to ~80 m (gust)
        k_min = 2.0 * np.pi / 80.0
        k_max = 2.0 * np.pi / 1.5
        k_edges = np.geomspace(k_min, k_max, m + 1)
        k_mag = np.sqrt(k_edges[:-1] * k_edges[1:])
        dk = k_edges[1:] - k_edges[:-1]

        # Isotropic random unit wavevectors
        cos_theta = rng.uniform(-1.0, 1.0, size=m)
        sin_theta = np.sqrt(np.maximum(0.0, 1.0 - cos_theta**2))
        az = rng.uniform(0.0, 2.0 * np.pi, size=m)
        k_unit = np.stack(
            [sin_theta * np.cos(az), sin_theta * np.sin(az), cos_theta], axis=0
        )  # (3, m)
        self._k_mat = k_unit * k_mag[None, :]  # (3, m)

        # von Karman / Dryden-like 3D energy spectrum E(k) ~ (kL)^4 / (1 + (kL)^2)^(17/6)
        kL = k_mag * self.length_scale_m
        psd = (kL**4) / ((1.0 + kL**2) ** (17.0 / 6.0))
        weights = psd * dk
        weights_sum = float(np.sum(weights))
        if weights_sum > 0.0:
            weights /= weights_sum
        else:
            weights = np.full(m, 1.0 / m)

        # For each mode, build a random divergence-free polarization vector perpendicular to k_unit
        raw_pol = rng.normal(size=(m, 3))
        # Project out component parallel to k_unit
        k_T = k_unit.T  # (m, 3)
        proj = np.sum(raw_pol * k_T, axis=1, keepdims=True) * k_T
        perp = raw_pol - proj
        norms = np.linalg.norm(perp, axis=1, keepdims=True)
        # Fallback if raw_pol happened to be collinear with k_T
        bad = norms[:, 0] < 1e-8
        if np.any(bad):
            perp[bad] = np.cross(k_T[bad], np.array([1.0, 0.0, 0.0]))
            still_bad = np.linalg.norm(perp, axis=1) < 1e-8
            if np.any(still_bad):
                perp[still_bad] = np.cross(k_T[still_bad], np.array([0.0, 1.0, 0.0]))
            norms = np.linalg.norm(perp, axis=1, keepdims=True)
        pol_unit = perp / norms

        # Variance of sum_m A_m cos(phase_m) per component is 0.5 * sum_m A_{m,j}^2.
        # For isotropic variance sigma^2 per axis (total 3 * sigma^2):
        # E[pol_unit^2] = 1/3 per axis, so modal amplitude scale = sqrt(6 * sigma^2 * w_m).
        amp_scale = np.sqrt(6.0 * (self._sigma**2) * weights)[:, None]
        self._amp_mat = (pol_unit * amp_scale).astype(np.float64)  # (m, 3)

        # Slow intrinsic eddy turnover frequency (decorrelates frozen turbulence slowly)
        self._omega = (0.15 * np.maximum(self._sigma, 0.3) * k_mag).astype(np.float64)
        self._phi = rng.uniform(0.0, 2.0 * np.pi, size=m).astype(np.float64)

        # Optional deterministic localized thermal columns (updraft core + compensating sink ring)
        if self.thermal_strength_mps > 0.0 and self.thermal_count > 0:
            trng = np.random.default_rng(int(self.seed) + 7919)
            n_th = int(self.thermal_count)
            tx = trng.uniform(8.0, 95.0, size=n_th)
            ty = trng.uniform(-22.0, 22.0, size=n_th)
            self._thermal_xy = np.stack([tx, ty], axis=1).astype(np.float64)
            self._thermal_w0 = (
                self.thermal_strength_mps * trng.uniform(0.75, 1.25, size=n_th)
            ).astype(np.float64)
            self._thermal_r = (
                max(2.5, self.thermal_radius_m) * trng.uniform(0.8, 1.25, size=n_th)
            ).astype(np.float64)
        else:
            self._thermal_xy = np.zeros((0, 2), dtype=np.float64)
            self._thermal_w0 = np.zeros((0,), dtype=np.float64)
            self._thermal_r = np.zeros((0,), dtype=np.float64)

    @property
    def is_zero(self) -> bool:
        """Return True if this wind field is identically zero everywhere."""
        return self.mean_speed_mps == 0.0 and self._sigma == 0.0 and len(self._thermal_w0) == 0

    def mean_wind_at_z(self, z: ArrayLike) -> NDArray[np.float64]:
        """Return horizontal mean wind speed (m/s) at altitude(s) ``z`` using power-law shear."""
        z_arr = np.asarray(z, dtype=np.float64)
        z_clamped = np.maximum(z_arr, 0.05)
        return self.mean_speed_mps * (z_clamped / self.ref_height_m) ** self.shear_exp

    def sample(self, points_xyz: ArrayLike, t: float = 0.0) -> NDArray[np.float64]:
        """Evaluate 3D wind velocity vector(s) at inertial position(s) ``points_xyz`` and time ``t``.

        Parameters
        ----------
        points_xyz:
            Array-like of shape ``(3,)`` or ``(N, 3)`` in inertial frame (m).
        t:
            Simulation time in seconds.

        Returns
        -------
        NDArray[np.float64]
            Wind velocity vector(s) in inertial frame (m/s), matching input shape
            ``(3,)`` or ``(N, 3)``.
        """
        pts = np.asarray(points_xyz, dtype=np.float64)
        single = pts.ndim == 1
        if single:
            pts_2d = pts[None, :]
        else:
            pts_2d = pts

        z = pts_2d[:, 2]
        u_mean = self.mean_wind_at_z(z)

        wind = np.empty_like(pts_2d)
        wind[:, 0] = u_mean * self._dir_xy[0]
        wind[:, 1] = u_mean * self._dir_xy[1]
        wind[:, 2] = 0.0

        if self._sigma > 0.0:
            # Taylor's frozen turbulence advection: x_adv = x - U_adv * t
            adv_shift = np.dot(self._advect_vel, self._k_mat) * t
            phases = pts_2d @ self._k_mat - adv_shift[None, :] + (self._omega * t + self._phi)[None, :]
            turb = np.cos(phases) @ self._amp_mat  # (N, 3)
            # Vertical gusts are weaker than horizontal ones, and the ground blocks them:
            # they fade to zero at z -> 0 over a few metres of height.
            w_damp = self.vertical_gust_ratio * np.tanh(
                np.maximum(z, 0.0) / self.ground_blocking_height_m
            )
            turb[:, 2] *= w_damp
            wind += turb

        if len(self._thermal_w0) > 0:
            # Localized buoyant thermal columns drifting gently with mean wind
            centers = self._thermal_xy + self._advect_vel[:2][None, :] * (0.5 * t)
            dx = pts_2d[:, 0:1] - centers[None, :, 0]
            dy = pts_2d[:, 1:2] - centers[None, :, 1]
            r2_norm = (dx * dx + dy * dy) / (self._thermal_r[None, :] ** 2)
            # Mexican-hat profile: buoyant updraft core (r < sqrt(2)*R), mild compensating sink ring outside
            w_th = np.sum(
                self._thermal_w0[None, :] * (1.0 - 0.5 * r2_norm) * np.exp(-0.5 * r2_norm),
                axis=1,
            )
            wind[:, 2] += w_th * np.tanh(np.maximum(z, 0.0) / 1.2)

        return wind[0] if single else wind


DEV_WIND_PROFILES: dict[str, WindField] = {
    "calm": WindField(
        seed=101,
        mean_speed_mps=0.0,
        heading_deg=0.0,
        turbulence_intensity=0.0,
    ),
    "light_breeze": WindField(
        seed=102,
        mean_speed_mps=2.2,
        heading_deg=170.0,
        turbulence_intensity=0.08,
    ),
    "crosswind": WindField(
        seed=103,
        mean_speed_mps=3.5,
        heading_deg=90.0,
        turbulence_intensity=0.14,
    ),
    "gusty": WindField(
        seed=104,
        mean_speed_mps=5.5,
        heading_deg=145.0,
        turbulence_intensity=0.25,
    ),
    "thermal": WindField(
        seed=105,
        mean_speed_mps=1.6,
        heading_deg=60.0,
        turbulence_intensity=0.12,
        thermal_strength_mps=2.4,
        thermal_count=6,
        thermal_radius_m=10.0,
    ),
    "storm": WindField(
        seed=106,
        mean_speed_mps=7.2,
        heading_deg=175.0,
        turbulence_intensity=0.34,
        shear_exp=0.26,
    ),
}


def get_wind_profile(name: str) -> WindField:
    """Look up a named development wind profile."""
    if name not in DEV_WIND_PROFILES:
        valid = ", ".join(sorted(DEV_WIND_PROFILES))
        raise KeyError(f"Unknown wind profile '{name}'. Available: {valid}")
    return DEV_WIND_PROFILES[name]
