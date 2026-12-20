"""Quaternion 6-DoF RK4 flight dynamics integrator and structural failure handler.

Frames:
- Inertial / Earth Z-up frame (telemetry & wind): +x downrange, +y left, +z up (ground z = 0).
- Internal NED frame: +x downrange, +y right, +z down (E = diag(1, -1, -1) * NED).
- Body FRD frame (schema/structure): +x forward (nose), +y starboard (right), +z down (belly).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Optional

import numpy as np
from numpy.typing import NDArray

from soarsim.aero import AeroEvaluation, AeroModel
from soarsim.materials import GRAVITY_MPS2, RELEASE_HEIGHT_M
from soarsim.schema import Design
from soarsim.structure import (
    StructuralLoadResult,
    StructuralModel,
    ValidationResult,
    compute_active_mass_properties,
    evaluate_structural_loads,
    validate_design,
)


@dataclass
class SimulationResult:
    """Complete 6-DoF flight simulation output."""

    telemetry: list[dict[str, float]]
    events: list[dict[str, Any]]
    geometry_mesh: dict[str, Any] = field(default_factory=dict)
    detached_components: list[str] = field(default_factory=list)
    x_land_m: float = 0.0
    y_land_m: float = 0.0
    z_land_m: float = 0.0
    flight_time_s: float = 0.0
    max_altitude_m: float = RELEASE_HEIGHT_M
    peak_stress_ratio: float = 0.0
    structural_failure: bool = False
    # How the simulation ended: "ground_contact", "time_limit", "numerical_failure" or "airframe_destroyed".
    termination: str = "ground_contact"


# ---------------------------------------------------------------------------
# Quaternion & Euler Helpers (FRD <-> NED, scalar-first [qw, qx, qy, qz])
# ---------------------------------------------------------------------------


def euler_to_quat(roll_rad: float, pitch_rad: float, yaw_rad: float) -> NDArray[np.float64]:
    """Convert aerospace ZYX Euler angles (roll, pitch, yaw) to unit quaternion [qw, qx, qy, qz]."""
    cr = math.cos(0.5 * roll_rad)
    sr = math.sin(0.5 * roll_rad)
    cp = math.cos(0.5 * pitch_rad)
    sp = math.sin(0.5 * pitch_rad)
    cy = math.cos(0.5 * yaw_rad)
    sy = math.sin(0.5 * yaw_rad)

    qw = cr * cp * cy + sr * sp * sy
    qx = sr * cp * cy - cr * sp * sy
    qy = cr * sp * cy + sr * cp * sy
    qz = cr * cp * sy - sr * sp * cy
    return np.array([qw, qx, qy, qz], dtype=np.float64)


def quat_to_rot(q: NDArray[np.float64]) -> NDArray[np.float64]:
    """Convert unit quaternion [qw, qx, qy, qz] to rotation matrix R_ned_from_body."""
    qw, qx, qy, qz = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    return np.array(
        [
            [
                1.0 - 2.0 * (qy * qy + qz * qz),
                2.0 * (qx * qy - qw * qz),
                2.0 * (qx * qz + qw * qy),
            ],
            [
                2.0 * (qx * qy + qw * qz),
                1.0 - 2.0 * (qx * qx + qz * qz),
                2.0 * (qy * qz - qw * qx),
            ],
            [
                2.0 * (qx * qz - qw * qy),
                2.0 * (qy * qz + qw * qx),
                1.0 - 2.0 * (qx * qx + qy * qy),
            ],
        ],
        dtype=np.float64,
    )


def quat_to_euler(q: NDArray[np.float64]) -> tuple[float, float, float]:
    """Convert unit quaternion [qw, qx, qy, qz] to aerospace (roll, pitch, yaw) in radians."""
    qw, qx, qy, qz = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    sinr_cosp = 2.0 * (qw * qx + qy * qz)
    cosr_cosp = 1.0 - 2.0 * (qx * qx + qy * qy)
    roll = math.atan2(sinr_cosp, cosr_cosp)

    sinp = 2.0 * (qw * qy - qz * qx)
    sinp = max(-1.0, min(1.0, sinp))
    pitch = math.asin(sinp)

    siny_cosp = 2.0 * (qw * qz + qx * qy)
    cosy_cosp = 1.0 - 2.0 * (qy * qy + qz * qz)
    yaw = math.atan2(siny_cosp, cosy_cosp)
    return roll, pitch, yaw


def _cross3(a: NDArray[np.float64], b: NDArray[np.float64]) -> NDArray[np.float64]:
    """Fast 3-vector cross product without np.cross dispatch overhead."""
    return np.array(
        [
            a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0],
        ],
        dtype=np.float64,
    )


def _quat_deriv(q: NDArray[np.float64], omega: NDArray[np.float64]) -> NDArray[np.float64]:
    """Quaternion kinematic derivative dq/dt = 0.5 * q * [0, p, q, r]."""
    qw, qx, qy, qz = q[0], q[1], q[2], q[3]
    p, q_rate, r = omega[0], omega[1], omega[2]
    return 0.5 * np.array(
        [
            -qx * p - qy * q_rate - qz * r,
            qw * p + qy * r - qz * q_rate,
            qw * q_rate - qx * r + qz * p,
            qw * r + qx * q_rate - qy * p,
        ],
        dtype=np.float64,
    )


def _active_vertices_body(
    model: StructuralModel, detached: set[str]
) -> NDArray[np.float64]:
    """Collect active airframe bounding vertices in FRD body coordinates."""
    if model.frame is not None:
        return np.array([v for cid, verts in model.frame.vertices.items() if cid not in detached for v in verts])
    pts: list[NDArray[np.float64]] = []
    for bm in model.booms.values():
        if bm.component_id not in detached:
            pts.append(bm.start_m)
            pts.append(bm.end_m)
    for sm in model.surface_sides.values():
        if sm.component_id not in detached:
            for k in range(len(sm.station_le_m)):
                pts.append(sm.station_le_m[k])
                pts.append(sm.station_te_m[k])
    if not pts:
        return np.zeros((1, 3), dtype=np.float64)
    return np.asarray(pts, dtype=np.float64)


def _min_vertex_altitude(
    pos_ned: NDArray[np.float64],
    rot_ned_from_body: NDArray[np.float64],
    verts_body: NDArray[np.float64],
    cg_body: NDArray[np.float64],
) -> float:
    """Return minimum Earth Z-up altitude (m) across all active airframe vertices."""
    rel_body = verts_body - cg_body[None, :]
    z_ned_offsets = rel_body @ rot_ned_from_body[2, :]
    z_ned = pos_ned[2] + z_ned_offsets
    # Earth Z-up altitude is -z_ned
    return float(np.min(-z_ned))


def _build_geometry_mesh(model: StructuralModel) -> dict[str, Any]:
    """Build serializable 3D geometry mesh snapshot for viewer.py."""
    if model.frame is not None:
        from .viewer import _extract_from_structural_model
        return _extract_from_structural_model(model.frame.reference, model)
    booms_out = []
    for bm in model.booms.values():
        booms_out.append(
            {
                "name": bm.name,
                "start": [float(v) for v in bm.start_m],
                "end": [float(v) for v in bm.end_m],
                "radius": max(0.003, 0.5 * max(bm.cs.c_width_m, bm.cs.c_height_m)),
                "material": bm.material,
            }
        )
    panels_out = []
    for sm in model.surface_sides.values():
        side_label = "R" if sm.side == "right" else ("L" if sm.side == "left" else "C")
        for idx in range(len(sm.station_le_m) - 1):
            panels_out.append(
                {
                    "surface": sm.surface_name,
                    "side": side_label,
                    "panel_index": idx,
                    "component": sm.component_id,
                    "quad": [
                        [float(v) for v in sm.station_le_m[idx]],
                        [float(v) for v in sm.station_te_m[idx]],
                        [float(v) for v in sm.station_te_m[idx + 1]],
                        [float(v) for v in sm.station_le_m[idx + 1]],
                    ],
                }
            )
    # Telemetry positions are the CG's, so a viewer must draw this mesh about ``cg_m``.
    return {
        "booms": booms_out,
        "panels": panels_out,
        "cg_m": [float(v) for v in model.cg_m],
    }


def _collect_cascade_detachments(
    design: Design,
    model: StructuralModel,
    newly_failed_id: str,
    detached: set[str],
) -> list[str]:
    """Track reachability on a frame or cascade the legacy parent hierarchy."""
    if model.frame is not None:
        return [newly_failed_id, *sorted(model.frame.disconnected(detached | {newly_failed_id}))]
    added = [newly_failed_id]
    if newly_failed_id.startswith("boom:"):
        failed_boom_name = newly_failed_id.split(":", 1)[1]
        if failed_boom_name != model.primary_boom_name:
            for s in design.surfaces:
                if s.parent == failed_boom_name:
                    for (_, _), sm in model.surface_sides.items():
                        if sm.surface_name == s.name and sm.component_id not in detached:
                            added.append(sm.component_id)
            for bal in model.ballasts:
                if bal.parent_boom == failed_boom_name and bal.component_id not in detached:
                    added.append(bal.component_id)
    else:
        # Surface side failure: component_id is "surface:{name}:{side}" (or "{name}:{side}")
        parts = newly_failed_id.split(":")
        if len(parts) >= 2:
            surf_name, side_name = parts[-2], parts[-1]
            for s in design.surfaces:
                if s.parent == surf_name:
                    for (_, _), sm in model.surface_sides.items():
                        if sm.surface_name == s.name and (
                            sm.side == side_name or sm.side == "single"
                        ):
                            if sm.component_id not in detached:
                                added.append(sm.component_id)
    return list(dict.fromkeys(added))


def _make_telemetry_row(
    t: float,
    pos_ned: NDArray[np.float64],
    q_ned_from_frd: NDArray[np.float64],
    vel_body: NDArray[np.float64],
    omega_body: NDArray[np.float64],
    aero_eval: AeroEvaluation,
    active_mass: float,
    peak_stress_ratio: float,
) -> dict[str, float]:
    """Construct a single 50 Hz telemetry row in Earth Z-up + aerospace angles."""
    rot = quat_to_rot(q_ned_from_frd)
    vel_ned = rot @ vel_body
    roll, pitch, yaw = quat_to_euler(q_ned_from_frd)

    # Load factor n_z = -F_aero_z / (m * g) (positive in 1g upright flight)
    load_factor_g = float(-aero_eval.force_body[2] / max(active_mass * GRAVITY_MPS2, 1e-9))

    # Convert FRD->NED quaternion to FLU->Earth_Zup quaternion for viewer compatibility
    # D = diag(1, -1, -1) conjugates (qx, qy, qz) -> (qx, -qy, -qz)
    return {
        "t": float(t),
        "x": float(pos_ned[0]),
        "y": float(-pos_ned[1]),
        "z": float(-pos_ned[2]),
        "vx": float(vel_ned[0]),
        "vy": float(-vel_ned[1]),
        "vz": float(-vel_ned[2]),
        "roll_deg": math.degrees(roll),
        "pitch_deg": math.degrees(pitch),
        "yaw_deg": math.degrees(yaw),
        "p_dps": math.degrees(float(omega_body[0])),
        "q_dps": math.degrees(float(omega_body[1])),
        "r_dps": math.degrees(float(omega_body[2])),
        "airspeed": float(aero_eval.airspeed),
        "alpha_deg": math.degrees(float(aero_eval.alpha_rad)),
        "beta_deg": math.degrees(float(aero_eval.beta_rad)),
        "load_factor_g": load_factor_g,
        "peak_stress_ratio": float(peak_stress_ratio),
        "qw": float(q_ned_from_frd[0]),
        "qx": float(q_ned_from_frd[1]),
        "qy": float(-q_ned_from_frd[2]),
        "qz": float(-q_ned_from_frd[3]),
    }


def simulate_flight(
    design: Design,
    wind_field: Any = None,
    *,
    validation: Optional[ValidationResult] = None,
    aero_model: Optional[AeroModel] = None,
    dt: float = 0.005,
    max_time: float = 120.0,
    telemetry_hz: float = 50.0,
    zero_aero: bool = False,
    initial_position_xyz: tuple[float, float, float] = (0.0, 0.0, RELEASE_HEIGHT_M),
) -> SimulationResult:
    """Run a full 6-DoF RK4 flight simulation with Stage 2 dynamic structural monitoring.

    Parameters
    ----------
    design:
        Validated ``GliderDesign``.
    wind_field:
        ``WindField`` instance (or ``None`` for dead-still air).
    validation:
        Optional precomputed ``ValidationResult`` from ``validate_design``.
    aero_model:
        Optional pre-calibrated ``AeroModel`` (reused across wind seeds).
    dt:
        RK4 integration timestep in seconds (default 0.005 s).
    max_time:
        Maximum flight duration in seconds (default 120.0 s).
    telemetry_hz:
        Telemetry logging rate in Hz (default 50.0 Hz).
    zero_aero:
        If True, disables all aerodynamic forces & moments (ballistic verification mode).
    initial_position_xyz:
        Initial CG position in Earth Z-up frame (default ``(0, 0, 1.8)``).
    """
    if validation is None or validation.structural_model is None:
        validation = validate_design(design)
    if not validation.valid and not zero_aero:
        raise ValueError(f"Cannot simulate invalid design: {validation.errors}")

    model = validation.structural_model
    if model is None:
        raise ValueError("Design lacks a compiled StructuralModel")

    if aero_model is None and not zero_aero:
        aero_model = AeroModel.from_design(design, validation)

    detached: set[str] = set()
    active_mass, active_cg, active_inertia = compute_active_mass_properties(model, detached)
    inv_inertia = np.linalg.inv(active_inertia)
    active_verts = _active_vertices_body(model, detached)

    # Initial state: nose along launch vector, zero initial inertial AoA
    theta0 = math.radians(design.launch.elevation_deg)
    q = euler_to_quat(0.0, theta0, 0.0)
    q /= np.linalg.norm(q)

    pos_ned = np.array(
        [initial_position_xyz[0], -initial_position_xyz[1], -initial_position_xyz[2]],
        dtype=np.float64,
    )
    vel_body = np.array([design.launch.speed_mps, 0.0, 0.0], dtype=np.float64)
    omega_body = np.zeros(3, dtype=np.float64)

    g_ned = np.array([0.0, 0.0, GRAVITY_MPS2], dtype=np.float64)

    def _eval_aero(
        p_n: NDArray[np.float64],
        q_n: NDArray[np.float64],
        v_b: NDArray[np.float64],
        w_b: NDArray[np.float64],
        t_cur: float,
    ) -> AeroEvaluation:
        if zero_aero or aero_model is None:
            return AeroEvaluation(
                force_body=np.zeros(3, dtype=np.float64),
                moment_body=np.zeros(3, dtype=np.float64),
                surface_strip_forces={},
                airspeed=float(np.linalg.norm(v_b)),
                alpha_rad=float(math.atan2(v_b[2], v_b[0])) if np.linalg.norm(v_b) > 1e-6 else 0.0,
                beta_rad=0.0,
            )
        rot = quat_to_rot(q_n)
        return aero_model.evaluate_forces_and_moments(
            v_b, w_b, rot, p_n, active_cg, wind_field, t_cur, detached_components=detached
        )

    def _state_deriv(
        p_n: NDArray[np.float64],
        q_n: NDArray[np.float64],
        v_b: NDArray[np.float64],
        w_b: NDArray[np.float64],
        t_cur: float,
        precomputed_aero: Optional[AeroEvaluation] = None,
    ) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64], NDArray[np.float64], AeroEvaluation]:
        q_unit = q_n / max(float(np.linalg.norm(q_n)), 1e-12)
        rot = quat_to_rot(q_unit)
        aero_ev = precomputed_aero if precomputed_aero is not None else _eval_aero(p_n, q_unit, v_b, w_b, t_cur)

        dp = rot @ v_b
        dq = _quat_deriv(q_unit, w_b)
        g_body = rot.T @ g_ned
        dv = (aero_ev.force_body / active_mass) + g_body - _cross3(w_b, v_b)
        dw = inv_inertia @ (aero_ev.moment_body - _cross3(w_b, active_inertia @ w_b))
        return dp, dq, dv, dw, aero_ev

    events: list[dict[str, Any]] = [
        {
            "type": "launch",
            "t": 0.0,
            "x": float(initial_position_xyz[0]),
            "y": float(initial_position_xyz[1]),
            "z": float(initial_position_xyz[2]),
            "speed_mps": float(design.launch.speed_mps),
            "elevation_deg": float(design.launch.elevation_deg),
        }
    ]

    telemetry: list[dict[str, float]] = []
    sample_stride = max(1, int(round(1.0 / (telemetry_hz * dt))))

    def _apply_structural_failures(
        load_res: StructuralLoadResult, t_now: float, rot_now: NDArray[np.float64]
    ) -> Optional[bool]:
        """Record each new break in ``load_res`` and release what it disconnects.

        Returns False when nothing new broke, True when the airframe changed (the caller must
        re-evaluate the aerodynamics) and None when nothing is left to fly.
        """
        nonlocal pos_ned, vel_body, active_mass, active_cg, active_inertia, inv_inertia, active_verts
        cg_old = active_cg.copy()
        any_new = False
        for failed_c in load_res.failed_components:
            if failed_c.component in detached:
                continue
            any_new = True
            events.append(
                {
                    "type": "structural_failure",
                    "t": round(float(t_now), 4),
                    "component": failed_c.component,
                    "surface": failed_c.surface_name,
                    "side": failed_c.side,
                    "span_station_m": round(float(failed_c.span_station_m), 4),
                    "span_fraction": round(float(failed_c.span_fraction), 4),
                    "failure_mode": failed_c.failure_mode,
                    "stress_ratio": round(float(failed_c.stress_ratio), 4),
                }
            )
            lost = _collect_cascade_detachments(design, model, failed_c.component, detached)
            if model.frame is not None:
                events[-1]["layer"] = failed_c.layer
                events[-1]["detached"] = lost
            detached.update(lost)
        if not any_new:
            return False

        new_mass, new_cg, new_inertia = compute_active_mass_properties(model, detached)
        if new_mass <= 1e-6:
            return None
        # Keep spatial position and velocity of the remaining body continuous across CG shift
        d_cg = new_cg - cg_old
        pos_ned = pos_ned + rot_now @ d_cg
        vel_body = vel_body + _cross3(omega_body, d_cg)
        active_mass = new_mass
        active_cg = new_cg
        active_inertia = new_inertia
        inv_inertia = np.linalg.inv(active_inertia)
        active_verts = _active_vertices_body(model, detached)
        return True

    # Initial t = 0 evaluation & structural check. The release instant is a load case like any
    # other: a glider thrown into a gust can be over its limit before the first step, and the
    # stress then decays within a few milliseconds as the airframe starts to plunge.
    launch_destroyed = False
    t = 0.0
    dp0, dq0, dv0, dw0, aero0 = _state_deriv(pos_ned, q, vel_body, omega_body, t)
    if zero_aero:
        peak_stress = 0.0
        load_res = StructuralLoadResult(peak_stress_ratio=0.0, peak_component="none")
    else:
        load_res = evaluate_structural_loads(
            model,
            aero0.surface_strip_forces,
            aero0.force_body / active_mass,
            omega_body,
            dw0,
            detached_components=detached,
            other_forces=aero0.other_forces,
            strip_moments=aero0.strip_moments,
        )
        peak_stress = load_res.peak_stress_ratio
        if load_res.failed_components:
            outcome = _apply_structural_failures(load_res, t, quat_to_rot(q))
            if outcome is None:
                launch_destroyed = True
            elif outcome:
                aero0 = _eval_aero(pos_ned, q, vel_body, omega_body, t)

    telemetry.append(
        _make_telemetry_row(t, pos_ned, q, vel_body, omega_body, aero0, active_mass, peak_stress)
    )

    max_peak_stress = peak_stress
    max_alt = float(-pos_ned[2])
    n_steps = int(round(max_time / dt))
    aero_cur: Optional[AeroEvaluation] = aero0
    min_z_prev = _min_vertex_altitude(pos_ned, quat_to_rot(q), active_verts, active_cg)

    termination = "time_limit"
    for step in range(1, (0 if launch_destroyed else n_steps) + 1):
        t_prev = t
        pos_prev = pos_ned.copy()
        q_prev = q.copy()
        vel_prev = vel_body.copy()
        omega_prev = omega_body.copy()

        # RK4 integration (reuse previous step's end-of-step aero_cur as k1 when valid)
        k1_p, k1_q, k1_v, k1_w, _ = _state_deriv(
            pos_prev, q_prev, vel_prev, omega_prev, t_prev, precomputed_aero=aero_cur
        )
        k2_p, k2_q, k2_v, k2_w, _ = _state_deriv(
            pos_prev + 0.5 * dt * k1_p,
            q_prev + 0.5 * dt * k1_q,
            vel_prev + 0.5 * dt * k1_v,
            omega_prev + 0.5 * dt * k1_w,
            t_prev + 0.5 * dt,
        )
        k3_p, k3_q, k3_v, k3_w, _ = _state_deriv(
            pos_prev + 0.5 * dt * k2_p,
            q_prev + 0.5 * dt * k2_q,
            vel_prev + 0.5 * dt * k2_v,
            omega_prev + 0.5 * dt * k2_w,
            t_prev + 0.5 * dt,
        )
        k4_p, k4_q, k4_v, k4_w, _ = _state_deriv(
            pos_prev + dt * k3_p,
            q_prev + dt * k3_q,
            vel_prev + dt * k3_v,
            omega_prev + dt * k3_w,
            t_prev + dt,
        )

        pos_ned = pos_prev + (dt / 6.0) * (k1_p + 2.0 * k2_p + 2.0 * k3_p + k4_p)
        q = q_prev + (dt / 6.0) * (k1_q + 2.0 * k2_q + 2.0 * k3_q + k4_q)
        q /= max(float(np.linalg.norm(q)), 1e-12)
        vel_body = vel_prev + (dt / 6.0) * (k1_v + 2.0 * k2_v + 2.0 * k3_v + k4_v)
        omega_body = omega_prev + (dt / 6.0) * (k1_w + 2.0 * k2_w + 2.0 * k3_w + k4_w)
        t = step * dt

        if not (
            np.all(np.isfinite(pos_ned))
            and np.all(np.isfinite(q))
            and np.all(np.isfinite(vel_body))
            and np.all(np.isfinite(omega_body))
        ):
            termination = "numerical_failure"
            break

        rot_cur = quat_to_rot(q)
        aero_cur = _eval_aero(pos_ned, q, vel_body, omega_body, t)

        if zero_aero:
            cur_stress = 0.0
        else:
            alpha_dot = inv_inertia @ (
                aero_cur.moment_body - _cross3(omega_body, active_inertia @ omega_body)
            )
            load_res = evaluate_structural_loads(
                model,
                aero_cur.surface_strip_forces,
                aero_cur.force_body / active_mass,
                omega_body,
                alpha_dot,
                detached_components=detached,
                other_forces=aero_cur.other_forces,
                strip_moments=aero_cur.strip_moments,
            )
            cur_stress = load_res.peak_stress_ratio
            max_peak_stress = max(max_peak_stress, cur_stress)

            # Check for structural break(s)
            if load_res.failed_components:
                outcome = _apply_structural_failures(load_res, t, rot_cur)
                if outcome is None:
                    termination = "airframe_destroyed"
                    break
                if outcome:
                    aero_cur = _eval_aero(pos_ned, q, vel_body, omega_body, t)

        max_alt = max(max_alt, float(-pos_ned[2]))

        # Ground contact check with sub-step linear interpolation
        min_z_cur = _min_vertex_altitude(pos_ned, rot_cur, active_verts, active_cg)
        if min_z_cur <= 0.0:
            if min_z_prev > 0.0 and (min_z_prev - min_z_cur) > 1e-9:
                frac = float(np.clip(min_z_prev / (min_z_prev - min_z_cur), 0.0, 1.0))
            else:
                frac = 1.0
            t_imp = t_prev + frac * dt
            pos_imp = (1.0 - frac) * pos_prev + frac * pos_ned
            q_imp = (1.0 - frac) * q_prev + frac * q
            q_imp /= max(float(np.linalg.norm(q_imp)), 1e-12)
            vel_imp = (1.0 - frac) * vel_prev + frac * vel_body
            omega_imp = (1.0 - frac) * omega_prev + frac * omega_body
            aero_imp = _eval_aero(pos_imp, q_imp, vel_imp, omega_imp, t_imp)

            row_imp = _make_telemetry_row(
                t_imp, pos_imp, q_imp, vel_imp, omega_imp, aero_imp, active_mass, cur_stress
            )
            telemetry.append(row_imp)
            events.append(
                {
                    "type": "ground_contact",
                    "t": round(float(t_imp), 4),
                    "x": round(float(row_imp["x"]), 4),
                    "y": round(float(row_imp["y"]), 4),
                    "z": round(float(row_imp["z"]), 4),
                }
            )
            termination = "ground_contact"
            break

        min_z_prev = min_z_cur

        if step % sample_stride == 0:
            telemetry.append(
                _make_telemetry_row(
                    t, pos_ned, q, vel_body, omega_body, aero_cur, active_mass, cur_stress
                )
            )
    else:
        # Reached max_time while still airborne: this is not a landing.
        termination = "airframe_destroyed" if launch_destroyed else "time_limit"

    last_row = telemetry[-1]
    if termination != "ground_contact":
        # Record how the flight really ended instead of inventing a ground contact.
        events.append(
            {
                "type": termination,
                "t": round(float(last_row["t"]), 4),
                "x": round(float(last_row["x"]), 4),
                "y": round(float(last_row["y"]), 4),
                "z": round(float(last_row["z"]), 4),
            }
        )
    return SimulationResult(
        telemetry=telemetry,
        events=events,
        geometry_mesh=_build_geometry_mesh(model),
        detached_components=sorted(detached),
        x_land_m=float(last_row["x"]),
        y_land_m=float(last_row["y"]),
        z_land_m=float(last_row["z"]),
        flight_time_s=float(last_row["t"]),
        max_altitude_m=float(max_alt),
        peak_stress_ratio=float(max_peak_stress),
        structural_failure=len(detached) > 0,
        termination=termination,
    )
