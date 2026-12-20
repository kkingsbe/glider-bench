"""Standalone interactive 3D HTML flight replay generator for SoarSim.

Generates a single self-contained HTML file featuring:
- 3D glider geometry (booms and lifting surface panels) rendered with true attitude
- 3D trajectory ribbon colored by airspeed or structural stress
- Live 3D wind vector arrows sampled around the aircraft along the flight
- Broken-panel visual indicator when a structural failure occurs
- Camera presets (Orbit, Chase, Side, Top), playback controls, and scrub slider
- Synced interactive telemetry plots (x/z, airspeed, alpha/beta, stress ratio)
- Graceful Canvas 2D 3D-projection fallback if CDN scripts are unavailable offline
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        f = float(val)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


def _extract_from_structural_model(design_name: str, sm: Any) -> dict[str, Any]:
    """Extract exact 3D booms and surface panels from a StructuralModel."""
    booms_data: list[dict[str, Any]] = []
    panels_data: list[dict[str, Any]] = []

    for bm in getattr(sm, "booms", {}).values():
        cs = getattr(bm, "cs", None)
        radius = getattr(cs, "c_width_m", 0.006) if cs is not None else 0.006
        booms_data.append(
            {
                "name": str(bm.name),
                "start": [float(bm.start_m[0]), float(bm.start_m[1]), float(bm.start_m[2])],
                "end": [float(bm.end_m[0]), float(bm.end_m[1]), float(bm.end_m[2])],
                "radius": max(0.003, float(radius)),
                "material": str(bm.material),
            }
        )

    for ss in getattr(sm, "surface_sides", {}).values():
        le_arr = ss.station_le_m
        te_arr = ss.station_te_m
        for idx in range(len(le_arr) - 1):
            panels_data.append(
                {
                    "surface": str(ss.surface_name),
                    "side": str(ss.side),
                    "panel_index": idx,
                    "component": str(ss.component_id),
                    **({"normal": ss.spar_stations[-1].normal_up.tolist(),
                        "spar": [ss.spar_stations[0].station_pos_m.tolist(),
                                 ss.spar_stations[-1].station_pos_m.tolist()]}
                       if getattr(sm, "frame", None) is not None else {}),
                    "quad": [
                        [float(le_arr[idx][0]), float(le_arr[idx][1]), float(le_arr[idx][2])],
                        [float(te_arr[idx][0]), float(te_arr[idx][1]), float(te_arr[idx][2])],
                        [float(te_arr[idx + 1][0]), float(te_arr[idx + 1][1]), float(te_arr[idx + 1][2])],
                        [float(le_arr[idx + 1][0]), float(le_arr[idx + 1][1]), float(le_arr[idx + 1][2])],
                    ],
                }
            )

    pods_data: list[dict[str, Any]] = []
    for pod in getattr(sm, "pods", []) or []:
        pods_data.append(
            {
                "name": str(pod.name),
                "centroid": [float(pod.centroid_m[0]), float(pod.centroid_m[1]), float(pod.centroid_m[2])],
                "axis": [float(pod.axis[0]), float(pod.axis[1]), float(pod.axis[2])],
                "length_m": float(pod.length_m),
                "max_diameter_m": float(pod.max_diameter_m),
                "material": str(pod.material),
            }
        )

    # Telemetry positions are the CG's, so a viewer must draw this mesh about ``cg_m``.
    cg = getattr(sm, "cg_m", None)
    return {
        "name": design_name,
        "booms": booms_data,
        "panels": panels_data,
        "joints": ([sm.frame.points[p].tolist() for p in sorted(sm.frame.joints)]
                   if getattr(sm, "frame", None) is not None else []),
        "pods": pods_data,
        "cg_m": [float(cg[0]), float(cg[1]), float(cg[2])] if cg is not None else None,
    }


def _extract_design_geometry(design: Any) -> dict[str, Any]:
    """Fallback geometry extraction when a StructuralModel is not available."""
    booms_data: list[dict[str, Any]] = []
    panels_data: list[dict[str, Any]] = []

    name = getattr(design, "name", None) or "Glider"

    booms = getattr(design, "booms", None) or []
    for boom in booms:
        b_name = getattr(boom, "name", "boom")
        start = getattr(boom, "start", None) or getattr(boom, "start_m", [0.0, 0.0, 0.0])
        end = getattr(boom, "end", None) or getattr(boom, "end_m", [0.8, 0.0, 0.0])
        radius = (
            getattr(boom, "outer_diameter_m", None)
            or getattr(boom, "width_m", None)
            or getattr(boom, "diameter_m", None)
            or 0.012
        )
        material = str(getattr(boom, "material", "balsa"))
        booms_data.append(
            {
                "name": str(b_name),
                "start": [_safe_float(start[0]), _safe_float(start[1]), _safe_float(start[2])],
                "end": [_safe_float(end[0]), _safe_float(end[1]), _safe_float(end[2])],
                "radius": max(0.003, _safe_float(radius, 0.012) * 0.5),
                "material": material,
            }
        )

    surfaces = getattr(design, "surfaces", None) or []
    boom_map = {b["name"]: b for b in booms_data}
    surf_stations_map: dict[str, list[tuple[list[float], list[float]]]] = {}

    for surf in surfaces:
        s_name = str(getattr(surf, "name", "surface"))
        symmetry = str(getattr(surf, "symmetry", "mirrored")).lower()
        sections = getattr(surf, "sections", None) or []
        if len(sections) < 2:
            continue

        incidence_deg = _safe_float(getattr(surf, "incidence_deg", 0.0), 0.0)
        origin = _resolve_surface_origin(surf, boom_map, surf_stations_map)
        sides = [1.0, -1.0] if symmetry == "mirrored" else [1.0]

        for side in sides:
            side_label = "right" if side > 0 else "left"
            if symmetry != "mirrored":
                side_label = "single"

            station_pts = _compute_section_le_te(sections, origin, side, incidence_deg)
            if side > 0:
                surf_stations_map[s_name] = station_pts
            for idx in range(len(station_pts) - 1):
                le0, te0 = station_pts[idx]
                le1, te1 = station_pts[idx + 1]
                panels_data.append(
                    {
                        "surface": s_name,
                        "side": side_label,
                        "panel_index": idx,
                        "component": f"{s_name}:{side_label}",
                        "quad": [le0, te0, te1, le1],
                    }
                )

    return {
        "name": str(name),
        "booms": booms_data,
        "panels": panels_data,
    }


def _resolve_surface_origin(
    surf: Any,
    boom_map: dict[str, dict[str, Any]],
    surf_stations_map: dict[str, list[tuple[list[float], list[float]]]],
) -> list[float]:
    """Best-effort origin resolution for visualization when StructuralModel isn't available."""
    root_le = getattr(surf, "root_le", None) or getattr(surf, "origin", None) or getattr(surf, "root_xyz", None)
    if root_le is not None and len(root_le) == 3:
        return [_safe_float(root_le[0]), _safe_float(root_le[1]), _safe_float(root_le[2])]

    parent = getattr(surf, "parent", None)
    station = getattr(surf, "parent_station", None)
    if station is None:
        station = getattr(surf, "attachment_station", None)
    offset = getattr(surf, "offset", None) or [0.0, 0.0, 0.0]

    if isinstance(parent, str) and parent in boom_map:
        b = boom_map[parent]
        s = b["start"]
        e = b["end"]
        frac = _safe_float(station, 0.5)
        px = s[0] + frac * (e[0] - s[0])
        py = s[1] + frac * (e[1] - s[1])
        pz = s[2] + frac * (e[2] - s[2])
        return [px + _safe_float(offset[0]), py + _safe_float(offset[1]), pz + _safe_float(offset[2])]

    if isinstance(parent, str) and parent in surf_stations_map:
        pts = surf_stations_map[parent]
        frac = _safe_float(station, 1.0)
        idx = min(len(pts) - 1, max(0, round(frac * (len(pts) - 1))))
        le = pts[idx][0]
        return [le[0] + _safe_float(offset[0]), le[1] + _safe_float(offset[1]), le[2] + _safe_float(offset[2])]

    return [_safe_float(offset[0]), _safe_float(offset[1]), _safe_float(offset[2])]


def _compute_section_le_te(
    sections: list[Any], origin: list[float], side: float, incidence_deg: float = 0.0
) -> list[tuple[list[float], list[float]]]:
    """Compute (LE_xyz, TE_xyz) pairs in FRD body coordinates along span sections."""
    pts: list[tuple[list[float], list[float]]] = []
    cur_x, cur_y, cur_z = origin[0], origin[1], origin[2]

    for i, sec in enumerate(sections):
        chord = _safe_float(getattr(sec, "chord_m", getattr(sec, "chord", 0.15)), 0.15)
        twist_deg = _safe_float(getattr(sec, "twist_deg", 0.0), 0.0) + incidence_deg
        dihedral_deg = _safe_float(getattr(sec, "dihedral_deg", 0.0), 0.0)
        sweep_deg = _safe_float(getattr(sec, "sweep_deg", 0.0), 0.0)

        length_m = _safe_float(getattr(sec, "length_m", 0.0), 0.0)
        if i > 0 and length_m > 0.0:
            d_rad = math.radians(dihedral_deg)
            s_rad = math.radians(sweep_deg)
            cur_x -= length_m * math.tan(s_rad)
            cur_y += side * length_m * math.cos(d_rad)
            cur_z -= length_m * math.sin(d_rad)

        t_rad = math.radians(twist_deg)
        te_x = cur_x - chord * math.cos(t_rad)
        te_y = cur_y
        te_z = cur_z + chord * math.sin(t_rad)
        pts.append(([cur_x, cur_y, cur_z], [te_x, te_y, te_z]))

    return pts


def _extract_mesh_from_sim_or_design(design: Any, sim_result: Any) -> dict[str, Any]:
    """Use StructuralModel mesh if available or via validate_design, else fallback."""
    design_name = str(getattr(design, "name", None) or "Glider")

    mesh = getattr(sim_result, "geometry_mesh", None) or getattr(sim_result, "mesh", None)
    if isinstance(mesh, dict) and mesh.get("booms") is not None and mesh.get("panels") is not None:
        return {
            **mesh,
            "name": design_name,
        }

    sm = getattr(sim_result, "structural_model", None)
    if sm is not None:
        return _extract_from_structural_model(design_name, sm)

    try:
        from soarsim.schema import Design
        from soarsim.structure import validate_design

        if isinstance(design, Design):
            val = validate_design(design, airfoil_validator=None)
            if val.structural_model is not None:
                return _extract_from_structural_model(design_name, val.structural_model)
    except Exception:
        pass

    return _extract_design_geometry(design)


def _extract_telemetry_and_events(sim_result: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract normalized frame dictionaries and physical break events from sim_result."""
    rows: list[dict[str, Any]] = []

    telemetry = getattr(sim_result, "telemetry", None)
    if telemetry is None:
        telemetry = getattr(sim_result, "frames", None) or getattr(sim_result, "states", None)

    if isinstance(telemetry, list):
        for item in telemetry:
            if isinstance(item, dict):
                rows.append({k: _safe_float(v) for k, v in item.items()})
            else:
                rows.append(
                    {
                        "t": _safe_float(getattr(item, "t", 0.0)),
                        "x": _safe_float(getattr(item, "x", 0.0)),
                        "y": _safe_float(getattr(item, "y", 0.0)),
                        "z": _safe_float(getattr(item, "z", 0.0)),
                        "vx": _safe_float(getattr(item, "vx", 0.0)),
                        "vy": _safe_float(getattr(item, "vy", 0.0)),
                        "vz": _safe_float(getattr(item, "vz", 0.0)),
                        "roll_deg": _safe_float(getattr(item, "roll_deg", 0.0)),
                        "pitch_deg": _safe_float(getattr(item, "pitch_deg", 0.0)),
                        "yaw_deg": _safe_float(getattr(item, "yaw_deg", 0.0)),
                        "qw": _safe_float(getattr(item, "qw", 1.0), 1.0),
                        "qx": _safe_float(getattr(item, "qx", 0.0)),
                        "qy": _safe_float(getattr(item, "qy", 0.0)),
                        "qz": _safe_float(getattr(item, "qz", 0.0)),
                        "airspeed": _safe_float(getattr(item, "airspeed", 0.0)),
                        "alpha_deg": _safe_float(getattr(item, "alpha_deg", 0.0)),
                        "beta_deg": _safe_float(getattr(item, "beta_deg", 0.0)),
                        "load_factor_g": _safe_float(getattr(item, "load_factor_g", 1.0), 1.0),
                        "peak_stress_ratio": _safe_float(getattr(item, "peak_stress_ratio", 0.0)),
                    }
                )
    elif hasattr(sim_result, "t"):
        # Columnar arrays on sim_result
        t_arr = np.asarray(getattr(sim_result, "t"), dtype=float)
        n = len(t_arr)

        def _col(name: str, default: float = 0.0) -> np.ndarray:
            arr = getattr(sim_result, name, None)
            if arr is None:
                return np.full(n, default, dtype=float)
            return np.asarray(arr, dtype=float)

        t_col = t_arr
        x_col = _col("x")
        y_col = _col("y")
        z_col = _col("z")
        vx_col = _col("vx")
        vy_col = _col("vy")
        vz_col = _col("vz")
        roll_col = _col("roll_deg")
        pitch_col = _col("pitch_deg")
        yaw_col = _col("yaw_deg")
        qw_col = _col("qw", 1.0)
        qx_col = _col("qx")
        qy_col = _col("qy")
        qz_col = _col("qz")
        airspeed_col = _col("airspeed")
        alpha_col = _col("alpha_deg")
        beta_col = _col("beta_deg")
        load_col = _col("load_factor_g", 1.0)
        stress_col = _col("peak_stress_ratio")

        for i in range(n):
            rows.append(
                {
                    "t": float(t_col[i]),
                    "x": float(x_col[i]),
                    "y": float(y_col[i]),
                    "z": float(z_col[i]),
                    "vx": float(vx_col[i]),
                    "vy": float(vy_col[i]),
                    "vz": float(vz_col[i]),
                    "roll_deg": float(roll_col[i]),
                    "pitch_deg": float(pitch_col[i]),
                    "yaw_deg": float(yaw_col[i]),
                    "qw": float(qw_col[i]),
                    "qx": float(qx_col[i]),
                    "qy": float(qy_col[i]),
                    "qz": float(qz_col[i]),
                    "airspeed": float(airspeed_col[i]),
                    "alpha_deg": float(alpha_col[i]),
                    "beta_deg": float(beta_col[i]),
                    "load_factor_g": float(load_col[i]),
                    "peak_stress_ratio": float(stress_col[i]),
                }
            )

    raw_events = getattr(sim_result, "events", None) or []
    events: list[dict[str, Any]] = []
    for ev in raw_events:
        if isinstance(ev, dict):
            events.append(dict(ev))
        elif hasattr(ev, "__dict__"):
            events.append(dict(ev.__dict__))

    return rows, events


def _sample_wind_vectors(
    rows: list[dict[str, Any]], wind_field: Any
) -> list[dict[str, Any]]:
    """Sample 3D wind vectors around the glider at each playback frame."""
    if wind_field is None or not rows:
        return []

    sample_fn = getattr(wind_field, "sample", None)
    if sample_fn is None:
        return []

    # Sample a 5-point local probe cluster around each frame position:
    # center, +0.8m y, -0.8m y, +0.8m z, -0.5m z (clamped >= 0.05m)
    offsets = np.array(
        [
            [0.0, 0.0, 0.0],
            [0.0, 0.9, 0.0],
            [0.0, -0.9, 0.0],
            [0.0, 0.0, 0.8],
            [0.6, 0.0, 0.0],
        ],
        dtype=float,
    )

    wind_frames: list[dict[str, Any]] = []
    for row in rows:
        pos = np.array([row["x"], row["y"], max(0.05, row["z"])], dtype=float)
        pts = pos[None, :] + offsets
        pts[:, 2] = np.maximum(pts[:, 2], 0.05)
        try:
            w = np.asarray(sample_fn(pts, row["t"]), dtype=float)
            probes = []
            for j in range(len(offsets)):
                probes.append(
                    {
                        "p": [round(float(pts[j, 0]), 3), round(float(pts[j, 1]), 3), round(float(pts[j, 2]), 3)],
                        "w": [round(float(w[j, 0]), 3), round(float(w[j, 1]), 3), round(float(w[j, 2]), 3)],
                    }
                )
            wind_frames.append({"center": probes[0]["w"], "probes": probes})
        except Exception:
            wind_frames.append({"center": [0.0, 0.0, 0.0], "probes": []})
    return wind_frames


def generate_replay_html(
    design: Any,
    sim_result: Any,
    wind_field: Any,
    out_path: str | Path,
    title: str | None = None,
) -> Path:
    """Generate a standalone interactive 3D HTML replay viewer for a simulated flight.

    Parameters
    ----------
    design:
        Validated ``GliderDesign`` (or compatible object with booms/surfaces).
    sim_result:
        Simulation output containing telemetry frames/arrays and physical events.
    wind_field:
        ``WindField`` instance used during the simulation (optional for wind arrows).
    out_path:
        Destination HTML file path.
    title:
        Optional display title in the viewer header.

    Returns
    -------
    Path
        Absolute path to the written HTML file.
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    geom = _extract_mesh_from_sim_or_design(design, sim_result)
    rows, events = _extract_telemetry_and_events(sim_result)

    # Downsample frames only if excessively dense (> 1800 frames, i.e., > 36s at 50Hz)
    # while always preserving the first, break-event, and last frames.
    stride = max(1, len(rows) // 1500) if len(rows) > 1500 else 1
    sampled_rows = rows[::stride]
    if rows and sampled_rows[-1]["t"] != rows[-1]["t"]:
        sampled_rows.append(rows[-1])

    wind_samples = _sample_wind_vectors(sampled_rows, wind_field)

    # Identify structural break events for visual panel detachment / highlight
    break_events = [
        ev
        for ev in events
        if str(ev.get("type", ev.get("event_type", ev.get("event", "")))).lower()
        in {"structural_failure", "structural_break", "break", "failure", "snap"}
        or "stress_ratio" in ev
        and ev.get("component") is not None
    ]

    landing_x = sampled_rows[-1]["x"] if sampled_rows else 0.0
    landing_y = sampled_rows[-1]["y"] if sampled_rows else 0.0
    flight_time = sampled_rows[-1]["t"] if sampled_rows else 0.0
    max_alt = max((r["z"] for r in sampled_rows), default=0.0)
    max_stress = max((r["peak_stress_ratio"] for r in sampled_rows), default=0.0)

    wind_summary = {}
    if wind_field is not None:
        wind_summary = {
            "seed": getattr(wind_field, "seed", None),
            "mean_speed_mps": _safe_float(getattr(wind_field, "mean_speed_mps", 0.0)),
            "heading_deg": _safe_float(getattr(wind_field, "heading_deg", 0.0)),
            "turbulence_intensity": _safe_float(getattr(wind_field, "turbulence_intensity", 0.0)),
        }

    payload = {
        "title": title or f"SoarSim 3D Flight Replay — {geom['name']}",
        "geometry": geom,
        "frames": sampled_rows,
        "wind": wind_samples,
        "wind_meta": wind_summary,
        "events": events,
        "breaks": break_events,
        "summary": {
            "landing_x": round(landing_x, 3),
            "landing_y": round(landing_y, 3),
            "flight_time": round(flight_time, 3),
            "max_altitude": round(max_alt, 3),
            "peak_stress_ratio": round(max_stress, 3),
            "broken": len(break_events) > 0,
        },
    }

    html_content = _render_html_template(payload)
    out.write_text(html_content, encoding="utf-8")
    return out.resolve()


def _render_html_template(payload: dict[str, Any]) -> str:
    data_json = json.dumps(payload, separators=(",", ":"))
    safe_title = (
        str(payload["title"])
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{safe_title}</title>
<style>
  :root {{
    --bg: #0b1017;
    --panel: #131b26;
    --panel-border: #243246;
    --text: #e6edf5;
    --muted: #8b9bb0;
    --accent: #38bdf8;
    --accent-2: #34d399;
    --warn: #fbbf24;
    --danger: #f87171;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    display: flex;
    flex-direction: column;
    height: 100vh;
    overflow: hidden;
  }}
  header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 16px;
    background: var(--panel);
    border-bottom: 1px solid var(--panel-border);
    gap: 12px;
    flex-wrap: wrap;
  }}
  .title-block {{
    display: flex;
    align-items: center;
    gap: 10px;
  }}
  .badge {{
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    padding: 3px 8px;
    border-radius: 4px;
    background: rgba(56, 189, 248, 0.14);
    color: var(--accent);
    border: 1px solid rgba(56, 189, 248, 0.35);
  }}
  .badge.danger {{
    background: rgba(248, 113, 113, 0.16);
    color: var(--danger);
    border-color: rgba(248, 113, 113, 0.45);
  }}
  .summary-pills {{
    display: flex;
    gap: 14px;
    font-size: 12px;
    color: var(--muted);
  }}
  .summary-pills strong {{
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }}
  .main-grid {{
    flex: 1;
    display: grid;
    grid-template-columns: 1.45fr 1fr;
    min-height: 0;
  }}
  .viewport-wrap {{
    position: relative;
    background: radial-gradient(circle at 50% 25%, #162232 0%, #0b1017 75%);
    border-right: 1px solid var(--panel-border);
    min-height: 0;
    overflow: hidden;
  }}
  #gl-container {{
    width: 100%;
    height: 100%;
    display: block;
  }}
  .hud-overlay {{
    position: absolute;
    top: 12px;
    left: 12px;
    background: rgba(11, 16, 23, 0.78);
    backdrop-filter: blur(6px);
    border: 1px solid var(--panel-border);
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 12px;
    pointer-events: none;
    min-width: 210px;
  }}
  .hud-grid {{
    display: grid;
    grid-template-columns: auto auto;
    gap: 4px 14px;
    font-variant-numeric: tabular-nums;
  }}
  .hud-grid span.lbl {{ color: var(--muted); }}
  .hud-grid span.val {{ color: var(--text); text-align: right; font-weight: 600; }}
  .break-banner {{
    position: absolute;
    top: 12px;
    right: 12px;
    background: rgba(127, 29, 29, 0.88);
    border: 1px solid var(--danger);
    color: #fee2e2;
    padding: 8px 12px;
    border-radius: 8px;
    font-size: 12px;
    font-weight: 600;
    display: none;
  }}
  .cam-bar {{
    position: absolute;
    bottom: 12px;
    left: 12px;
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }}
  .cam-btn {{
    background: rgba(19, 27, 38, 0.88);
    color: var(--text);
    border: 1px solid var(--panel-border);
    border-radius: 6px;
    padding: 5px 10px;
    font-size: 12px;
    cursor: pointer;
  }}
  .cam-btn.active {{
    background: var(--accent);
    color: #06131f;
    border-color: var(--accent);
    font-weight: 600;
  }}
  .charts-col {{
    display: grid;
    grid-template-rows: repeat(4, 1fr);
    gap: 8px;
    padding: 10px;
    background: var(--bg);
    min-height: 0;
  }}
  .chart-card {{
    background: var(--panel);
    border: 1px solid var(--panel-border);
    border-radius: 8px;
    padding: 6px 10px;
    display: flex;
    flex-direction: column;
    min-height: 0;
  }}
  .chart-title {{
    font-size: 11px;
    color: var(--muted);
    display: flex;
    justify-content: space-between;
    margin-bottom: 4px;
  }}
  .chart-card canvas {{
    width: 100%;
    flex: 1;
    min-height: 0;
    cursor: crosshair;
  }}
  footer.controls {{
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 16px;
    background: var(--panel);
    border-top: 1px solid var(--panel-border);
  }}
  button.ctrl {{
    background: #1d2939;
    color: var(--text);
    border: 1px solid var(--panel-border);
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 12px;
    cursor: pointer;
    font-weight: 600;
  }}
  button.ctrl:hover {{ border-color: var(--accent); }}
  input[type="range"] {{
    flex: 1;
    accent-color: var(--accent);
    cursor: pointer;
  }}
  select.speed {{
    background: #1d2939;
    color: var(--text);
    border: 1px solid var(--panel-border);
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 12px;
  }}
  .time-readout {{
    font-size: 12px;
    font-variant-numeric: tabular-nums;
    color: var(--muted);
    min-width: 110px;
    text-align: right;
  }}
  @media (max-width: 960px) {{
    .main-grid {{ grid-template-columns: 1fr; grid-template-rows: 52% 48%; }}
  }}
</style>
</head>
<body>
<header>
  <div class="title-block">
    <span class="badge">SoarSim 3D</span>
    <strong style="font-size:14px;">{safe_title}</strong>
    <span id="status-badge" class="badge" style="display:none;"></span>
  </div>
  <div class="summary-pills" id="summary-pills"></div>
</header>

<div class="main-grid">
  <div class="viewport-wrap">
    <div id="gl-container"></div>
    <div class="hud-overlay">
      <div class="hud-grid" id="hud-grid"></div>
    </div>
    <div class="break-banner" id="break-banner"></div>
    <div class="cam-bar">
      <button class="cam-btn active" data-cam="chase">Chase</button>
      <button class="cam-btn" data-cam="orbit">Orbit</button>
      <button class="cam-btn" data-cam="side">Side</button>
      <button class="cam-btn" data-cam="top">Top</button>
      <button class="cam-btn" id="btn-wind" style="margin-left:6px;">Wind Vectors: ON</button>
    </div>
  </div>

  <div class="charts-col">
    <div class="chart-card">
      <div class="chart-title"><span>Position: Altitude z (m) &amp; Downrange x (m)</span><span id="val-pos"></span></div>
      <canvas id="chart-pos"></canvas>
    </div>
    <div class="chart-card">
      <div class="chart-title"><span>Airspeed (m/s) &amp; Ground Speed (m/s)</span><span id="val-spd"></span></div>
      <canvas id="chart-spd"></canvas>
    </div>
    <div class="chart-card">
      <div class="chart-title"><span>AoA alpha (deg) &amp; Sideslip beta (deg)</span><span id="val-ang"></span></div>
      <canvas id="chart-ang"></canvas>
    </div>
    <div class="chart-card">
      <div class="chart-title"><span>Peak Stress Ratio (eta) &amp; Load Factor (g)</span><span id="val-str"></span></div>
      <canvas id="chart-str"></canvas>
    </div>
  </div>
</div>

<footer class="controls">
  <button class="ctrl" id="btn-play">Pause</button>
  <button class="ctrl" id="btn-reset">Reset</button>
  <select class="speed" id="sel-speed">
    <option value="0.25">0.25x</option>
    <option value="0.5">0.5x</option>
    <option value="1" selected>1.0x</option>
    <option value="2">2.0x</option>
    <option value="4">4.0x</option>
  </select>
  <input type="range" id="scrub" min="0" max="1" step="1" value="0" />
  <span class="time-readout" id="time-readout">t = 0.00 s</span>
</footer>

<script id="flight-data" type="application/json">{data_json}</script>
<script src="https://unpkg.com/three@0.160.0/build/three.min.js"></script>
<script>
(() => {{
  const DATA = JSON.parse(document.getElementById("flight-data").textContent);
  const frames = DATA.frames || [];
  const geom = DATA.geometry || {{ booms: [], panels: [] }};
  const windFrames = DATA.wind || [];
  const breaks = DATA.breaks || [];
  const summary = DATA.summary || {{}};

  // Populate header summary
  const pills = document.getElementById("summary-pills");
  pills.innerHTML = [
    `<span>Downrange x: <strong>${{(summary.landing_x ?? 0).toFixed(2)}} m</strong></span>`,
    `<span>Lateral y: <strong>${{(summary.landing_y ?? 0).toFixed(2)}} m</strong></span>`,
    `<span>Flight t: <strong>${{(summary.flight_time ?? 0).toFixed(2)}} s</strong></span>`,
    `<span>Max Alt: <strong>${{(summary.max_altitude ?? 0).toFixed(2)}} m</strong></span>`,
    `<span>Max Stress: <strong>${{((summary.peak_stress_ratio ?? 0) * 100).toFixed(0)}}%</strong></span>`,
  ].join("");

  if (breaks.length > 0) {{
    const sb = document.getElementById("status-badge");
    sb.style.display = "inline-block";
    sb.className = "badge danger";
    sb.textContent = "STRUCTURAL FAILURE";
  }}

  const state = {{
    idx: 0,
    playing: true,
    speed: 1.0,
    camMode: "chase",
    showWind: true,
    simTime: frames.length ? frames[0].t : 0,
    orbitYaw: -0.75,
    orbitPitch: 0.35,
    orbitDist: 4.5,
  }};

  const scrub = document.getElementById("scrub");
  scrub.max = Math.max(0, frames.length - 1);

  // --- Coordinate Mapping ---
  // Inertial Z-up: +x downrange, +y left/lateral, +z up
  // Three.js: +X = +x, +Y = +z (up), +Z = -y (starboard)
  function p2t(x, y, z) {{
    return [x, z, -y];
  }}
  // FRD body frame: +x nose, +y starboard, +z down -> Three.js: (x, -z, y)
  function b2t(x, y, z) {{
    return [x, -z, y];
  }}

  // --- 3D Renderer (Three.js with graceful 2D fallback) ---
  const container = document.getElementById("gl-container");
  let useThree = typeof THREE !== "undefined";
  let renderer, scene, camera, gliderGroup, windGroup;
  let panelMeshes = [];
  let fallbackCanvas, fallbackCtx;

  function init3D() {{
    if (!useThree) {{
      initFallback2D();
      return;
    }}
    try {{
      scene = new THREE.Scene();
      scene.fog = new THREE.FogExp2(0x0b1017, 0.008);

      const w = container.clientWidth || 800;
      const h = container.clientHeight || 500;
      camera = new THREE.PerspectiveCamera(50, w / h, 0.05, 600);

      renderer = new THREE.WebGLRenderer({{ antialias: true, alpha: true }});
      renderer.setSize(w, h);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      container.appendChild(renderer.domElement);

      // Lights
      scene.add(new THREE.AmbientLight(0xcbd5e1, 0.75));
      const sun = new THREE.DirectionalLight(0xffffff, 1.15);
      sun.position.set(18, 35, 14);
      scene.add(sun);
      const rim = new THREE.DirectionalLight(0x38bdf8, 0.4);
      rim.position.set(-12, 8, -14);
      scene.add(rim);

      // Ground plane & range markers
      const maxX = Math.max(20, ...frames.map(f => Math.abs(f.x) + 10));
      const maxY = Math.max(20, ...frames.map(f => Math.abs(f.y) + 10));
      const gridSize = Math.ceil(Math.max(maxX, maxY) / 10) * 20;
      const grid = new THREE.GridHelper(gridSize, Math.min(80, Math.max(20, gridSize / 2)), 0x2a3b52, 0x182334);
      grid.position.set(maxX * 0.35, 0, 0);
      scene.add(grid);

      // Launch origin axis triad
      const axes = new THREE.AxesHelper(1.5);
      scene.add(axes);

      // Trajectory ribbon
      if (frames.length > 1) {{
        const pts = frames.map(f => new THREE.Vector3(...p2t(f.x, f.y, f.z)));
        const colors = [];
        const cLow = new THREE.Color(0x38bdf8);
        const cMid = new THREE.Color(0x34d399);
        const cDanger = new THREE.Color(0xf87171);
        for (const f of frames) {{
          const s = f.peak_stress_ratio || 0;
          const col = s >= 0.85 ? cDanger : (f.airspeed > 9 ? cMid : cLow);
          colors.push(col.r, col.g, col.b);
        }}
        const trajGeom = new THREE.BufferGeometry().setFromPoints(pts);
        trajGeom.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
        const trajMat = new THREE.LineBasicMaterial({{ vertexColors: true, linewidth: 2 }});
        scene.add(new THREE.Line(trajGeom, trajMat));

        // Ground shadow projection
        const shadowPts = frames.map(f => new THREE.Vector3(f.x, 0.01, -f.y));
        const shGeom = new THREE.BufferGeometry().setFromPoints(shadowPts);
        const shMat = new THREE.LineBasicMaterial({{ color: 0x334155, transparent: true, opacity: 0.65 }});
        scene.add(new THREE.Line(shGeom, shMat));
      }}

      // Build glider 3D model
      // gliderGroup follows the telemetry, which is the CG's path. The airframe hangs inside it,
      // shifted so its CG (not its body-frame origin) sits on that path.
      gliderGroup = new THREE.Group();
      scene.add(gliderGroup);
      const gliderBody = new THREE.Group();
      const cgBody = Array.isArray(geom.cg_m) && geom.cg_m.length === 3 ? geom.cg_m : [0, 0, 0];
      const cgT = b2t(...cgBody);
      gliderBody.position.set(-cgT[0], -cgT[1], -cgT[2]);
      gliderGroup.add(gliderBody);

      const matMap = {{
        balsa: new THREE.MeshStandardMaterial({{ color: 0xe6c38d, roughness: 0.65 }}),
        spruce: new THREE.MeshStandardMaterial({{ color: 0xd49a59, roughness: 0.55 }}),
        carbon: new THREE.MeshStandardMaterial({{ color: 0x334155, roughness: 0.35, metalness: 0.4 }}),
      }};

      for (const b of geom.booms || []) {{
        const s = new THREE.Vector3(...b2t(...b.start));
        const e = new THREE.Vector3(...b2t(...b.end));
        const diff = new THREE.Vector3().subVectors(e, s);
        const len = diff.length();
        if (len < 1e-4) continue;
        const cylGeom = new THREE.CylinderGeometry(b.radius, b.radius, len, 10);
        const mesh = new THREE.Mesh(cylGeom, matMap[b.material] || matMap.carbon);
        mesh.position.copy(s).addScaledVector(diff, 0.5);
        mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), diff.clone().normalize());
        gliderBody.add(mesh);
      }}

      for (const p of geom.panels || []) {{
        const q = p.quad;
        if (!q || q.length !== 4) continue;
        const v0 = b2t(...q[0]);
        const v1 = b2t(...q[1]);
        const v2 = b2t(...q[2]);
        const v3 = b2t(...q[3]);
        const verts = new Float32Array([
          ...v0, ...v1, ...v2,
          ...v0, ...v2, ...v3,
        ]);
        const pGeom = new THREE.BufferGeometry();
        pGeom.setAttribute("position", new THREE.BufferAttribute(verts, 3));
        pGeom.computeVertexNormals();
        const pMat = new THREE.MeshStandardMaterial({{
          color: 0xf1f5f9,
          emissive: 0x0f172a,
          roughness: 0.55,
          side: THREE.DoubleSide,
          transparent: true,
          opacity: 0.92,
        }});
        const mesh = new THREE.Mesh(pGeom, pMat);
        // Leading-edge wireframe highlight
        const edgePts = [
          new THREE.Vector3(...v0),
          new THREE.Vector3(...v3),
          new THREE.Vector3(...v2),
          new THREE.Vector3(...v1),
          new THREE.Vector3(...v0),
        ];
        const edgeLine = new THREE.Line(
          new THREE.BufferGeometry().setFromPoints(edgePts),
          new THREE.LineBasicMaterial({{ color: 0x38bdf8 }})
        );
        mesh.add(edgeLine);
        gliderBody.add(mesh);
        panelMeshes.push({{ mesh, mat: pMat, meta: p }});
      }}

      // Wind arrow pool
      windGroup = new THREE.Group();
      scene.add(windGroup);
      for (let i = 0; i < 5; i++) {{
        const arr = new THREE.ArrowHelper(new THREE.Vector3(1, 0, 0), new THREE.Vector3(), 1, 0x22d3ee, 0.22, 0.12);
        windGroup.add(arr);
      }}

      // Mouse drag orbit controls
      let dragging = false;
      let lastX = 0, lastY = 0;
      renderer.domElement.addEventListener("pointerdown", (ev) => {{
        dragging = true;
        lastX = ev.clientX;
        lastY = ev.clientY;
      }});
      window.addEventListener("pointerup", () => {{ dragging = false; }});
      window.addEventListener("pointermove", (ev) => {{
        if (!dragging) return;
        const dx = ev.clientX - lastX;
        const dy = ev.clientY - lastY;
        lastX = ev.clientX;
        lastY = ev.clientY;
        state.orbitYaw -= dx * 0.008;
        state.orbitPitch = Math.max(-1.2, Math.min(1.4, state.orbitPitch + dy * 0.008));
      }});
      renderer.domElement.addEventListener("wheel", (ev) => {{
        ev.preventDefault();
        state.orbitDist = Math.max(1.2, Math.min(40, state.orbitDist * (1 + ev.deltaY * 0.001)));
      }}, {{ passive: false }});

      window.addEventListener("resize", () => {{
        const nw = container.clientWidth || 800;
        const nh = container.clientHeight || 500;
        camera.aspect = nw / nh;
        camera.updateProjectionMatrix();
        renderer.setSize(nw, nh);
      }});
    }} catch (err) {{
      console.warn("Three.js init failed, falling back to 2D canvas:", err);
      useThree = false;
      initFallback2D();
    }}
  }}

  function initFallback2D() {{
    fallbackCanvas = document.createElement("canvas");
    fallbackCanvas.style.width = "100%";
    fallbackCanvas.style.height = "100%";
    container.innerHTML = "";
    container.appendChild(fallbackCanvas);
    fallbackCtx = fallbackCanvas.getContext("2d");
  }}

  function update3DScene(f, wFrame) {{
    if (!useThree) {{
      drawFallback2D(f, wFrame);
      return;
    }}
    const pos = p2t(f.x, f.y, f.z);
    gliderGroup.position.set(pos[0], pos[1], pos[2]);

    // Convert physics quaternion [qw, qx, qy, qz] from physics frame (x, y, z) to Three.js (x, z, -y)
    // Basis change R: [X_t, Y_t, Z_t] = [x, z, -y] -> determinant +1 (rotation around X by -90 deg).
    // q_three = q_basis * q_phys * q_basis^-1 -> axis (qx, qz, -qy)
    const q = new THREE.Quaternion(f.qx || 0, f.qz || 0, -(f.qy || 0), f.qw ?? 1);
    if (q.lengthSq() > 1e-8) {{
      q.normalize();
      gliderGroup.quaternion.copy(q);
    }} else {{
      const eul = new THREE.Euler(
        THREE.MathUtils.degToRad(f.roll_deg || 0),
        THREE.MathUtils.degToRad(f.yaw_deg || 0),
        THREE.MathUtils.degToRad(-(f.pitch_deg || 0)),
        "YXZ"
      );
      gliderGroup.quaternion.setFromEuler(eul);
    }}

    // Highlight broken panels if any structural break occurred at or before f.t
    const activeBreaks = breaks.filter(b => (b.t ?? Infinity) <= f.t);
    const brokenNames = new Set(activeBreaks.map(b => String(b.component || "").toLowerCase()));
    const banner = document.getElementById("break-banner");
    if (activeBreaks.length > 0) {{
      const b0 = activeBreaks[0];
      banner.style.display = "block";
      banner.textContent = `BREAK @ t=${{(b0.t ?? 0).toFixed(2)}}s: ${{b0.component || "structure"}} (eta=${{(b0.stress_ratio ?? 1).toFixed(2)}})`;
    }} else {{
      banner.style.display = "none";
    }}

    for (const pm of panelMeshes) {{
      const surfName = String(pm.meta.surface || "").toLowerCase();
      const compName = String(pm.meta.component || "").toLowerCase();
      const isBroken = brokenNames.size > 0 && (
        brokenNames.has(compName) || brokenNames.has(surfName)
      );
      if (isBroken) {{
        pm.mat.color.setHex(0xef4444);
        pm.mat.opacity = 0.45;
        pm.mesh.position.set(0, 0.08, 0);
        pm.mesh.rotation.set(0.35, 0, 0.25);
      }} else {{
        pm.mat.color.setHex(0xf1f5f9);
        pm.mat.opacity = 0.92;
        pm.mesh.position.set(0, 0, 0);
        pm.mesh.rotation.set(0, 0, 0);
      }}
    }}

    // Update live wind vectors
    windGroup.visible = state.showWind && wFrame && wFrame.probes && wFrame.probes.length > 0;
    if (windGroup.visible) {{
      wFrame.probes.forEach((pr, idx) => {{
        const arr = windGroup.children[idx];
        if (!arr) return;
        const orig = new THREE.Vector3(...p2t(pr.p[0], pr.p[1], pr.p[2]));
        const dir = new THREE.Vector3(...p2t(pr.w[0], pr.w[1], pr.w[2]));
        const mag = dir.length();
        arr.position.copy(orig);
        if (mag > 0.05) {{
          arr.visible = true;
          arr.setDirection(dir.normalize());
          arr.setLength(Math.min(2.2, 0.25 + mag * 0.28), 0.18, 0.10);
        }} else {{
          arr.visible = false;
        }}
      }});
    }}

    // Camera positioning
    const target = new THREE.Vector3(pos[0], pos[1], pos[2]);
    if (state.camMode === "chase") {{
      const offset = new THREE.Vector3(
        -Math.cos(state.orbitYaw) * state.orbitDist,
        Math.sin(state.orbitPitch) * state.orbitDist + 0.6,
        Math.sin(state.orbitYaw) * state.orbitDist
      );
      camera.position.copy(target).add(offset);
      camera.lookAt(target);
    }} else if (state.camMode === "orbit") {{
      const midX = frames.length ? frames[Math.floor(frames.length / 2)].x : 0;
      const orbitCenter = new THREE.Vector3(midX, 1.5, 0);
      const r = Math.max(6, state.orbitDist * 3.5);
      camera.position.set(
        orbitCenter.x + Math.cos(state.orbitYaw) * r,
        Math.max(1.0, orbitCenter.y + Math.sin(state.orbitPitch) * r),
        orbitCenter.z + Math.sin(state.orbitYaw) * r
      );
      camera.lookAt(orbitCenter);
    }} else if (state.camMode === "side") {{
      camera.position.set(target.x, Math.max(1.2, target.y), target.z + state.orbitDist * 2.0);
      camera.lookAt(target);
    }} else if (state.camMode === "top") {{
      camera.position.set(target.x, target.y + state.orbitDist * 2.5, target.z + 0.01);
      camera.lookAt(target);
    }}

    renderer.render(scene, camera);
  }}

  function drawFallback2D(f, wFrame) {{
    const dpr = window.devicePixelRatio || 1;
    const w = fallbackCanvas.clientWidth || 600;
    const h = fallbackCanvas.clientHeight || 400;
    fallbackCanvas.width = w * dpr;
    fallbackCanvas.height = h * dpr;
    const ctx = fallbackCtx;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const minX = Math.min(0, ...frames.map(r => r.x)) - 2;
    const maxX = Math.max(10, ...frames.map(r => r.x)) + 2;
    const maxZ = Math.max(4, ...frames.map(r => r.z)) + 1.5;
    const sx = (x) => 40 + ((x - minX) / (maxX - minX)) * (w - 80);
    const sy = (z) => (h - 40) - (z / maxZ) * (h - 80);

    // Ground line
    ctx.strokeStyle = "#334155";
    ctx.beginPath();
    ctx.moveTo(20, sy(0));
    ctx.lineTo(w - 20, sy(0));
    ctx.stroke();

    // Path
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 2;
    ctx.beginPath();
    frames.forEach((r, i) => {{
      if (i === 0) ctx.moveTo(sx(r.x), sy(r.z));
      else ctx.lineTo(sx(r.x), sy(r.z));
    }});
    ctx.stroke();

    // Marker
    ctx.fillStyle = "#34d399";
    ctx.beginPath();
    ctx.arc(sx(f.x), sy(f.z), 6, 0, Math.PI * 2);
    ctx.fill();
  }}

  // --- Telemetry Charts ---
  const charts = [
    {{ id: "chart-pos", valId: "val-pos", keys: ["z", "x"], colors: ["#38bdf8", "#a78bfa"], labels: ["z", "x"] }},
    {{ id: "chart-spd", valId: "val-spd", keys: ["airspeed"], colors: ["#34d399"], labels: ["V_air"] }},
    {{ id: "chart-ang", valId: "val-ang", keys: ["alpha_deg", "beta_deg"], colors: ["#fbbf24", "#f472b6"], labels: ["alpha", "beta"] }},
    {{ id: "chart-str", valId: "val-str", keys: ["peak_stress_ratio", "load_factor_g"], colors: ["#f87171", "#60a5fa"], labels: ["eta", "g"], threshold: 1.0 }},
  ];

  function drawCharts(curIdx) {{
    if (!frames.length) return;
    const tMax = Math.max(0.1, frames[frames.length - 1].t);
    const f = frames[curIdx];

    for (const cfg of charts) {{
      const canvas = document.getElementById(cfg.id);
      const valSpan = document.getElementById(cfg.valId);
      valSpan.textContent = cfg.keys.map((k, i) => `${{cfg.labels[i]}}: ${{(f[k] ?? 0).toFixed(2)}}`).join(" | ");

      const dpr = window.devicePixelRatio || 1;
      const w = canvas.clientWidth || 300;
      const h = canvas.clientHeight || 90;
      if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {{
        canvas.width = Math.floor(w * dpr);
        canvas.height = Math.floor(h * dpr);
      }}
      const ctx = canvas.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      let minV = Infinity, maxV = -Infinity;
      for (const r of frames) {{
        for (const k of cfg.keys) {{
          const v = r[k] ?? 0;
          if (v < minV) minV = v;
          if (v > maxV) maxV = v;
        }}
      }}
      if (cfg.threshold !== undefined) {{
        maxV = Math.max(maxV, cfg.threshold * 1.1);
        minV = Math.min(minV, 0);
      }}
      if (Math.abs(maxV - minV) < 1e-4) {{ maxV += 1; minV -= 1; }}
      const pad = 6;
      const px = (t) => pad + (t / tMax) * (w - pad * 2);
      const py = (v) => (h - pad) - ((v - minV) / (maxV - minV)) * (h - pad * 2);

      // Zero line
      if (minV < 0 && maxV > 0) {{
        ctx.strokeStyle = "#243246";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(pad, py(0));
        ctx.lineTo(w - pad, py(0));
        ctx.stroke();
      }}

      // Failure threshold line
      if (cfg.threshold !== undefined) {{
        ctx.strokeStyle = "rgba(248, 113, 113, 0.55)";
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(pad, py(cfg.threshold));
        ctx.lineTo(w - pad, py(cfg.threshold));
        ctx.stroke();
        ctx.setLineDash([]);
      }}

      cfg.keys.forEach((k, ki) => {{
        ctx.strokeStyle = cfg.colors[ki];
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        frames.forEach((r, ri) => {{
          const x = px(r.t), y = py(r[k] ?? 0);
          if (ri === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }});
        ctx.stroke();
      }});

      // Playhead
      const cx = px(f.t);
      ctx.strokeStyle = "#e2e8f0";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(cx, 2);
      ctx.lineTo(cx, h - 2);
      ctx.stroke();
    }}
  }}

  // Click/drag on charts to scrub
  for (const cfg of charts) {{
    const canvas = document.getElementById(cfg.id);
    const seekFromEvent = (ev) => {{
      if (!frames.length) return;
      const rect = canvas.getBoundingClientRect();
      const frac = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
      state.idx = Math.round(frac * (frames.length - 1));
      state.simTime = frames[state.idx].t;
      renderFrame();
    }};
    let chartDrag = false;
    canvas.addEventListener("pointerdown", (ev) => {{ chartDrag = true; state.playing = false; updatePlayBtn(); seekFromEvent(ev); }});
    window.addEventListener("pointerup", () => {{ chartDrag = false; }});
    canvas.addEventListener("pointermove", (ev) => {{ if (chartDrag) seekFromEvent(ev); }});
  }}

  function updateHUD(f, wFrame) {{
    const wVec = (wFrame && wFrame.center) ? wFrame.center : [0, 0, 0];
    const wMag = Math.hypot(wVec[0], wVec[1], wVec[2]);
    const hud = document.getElementById("hud-grid");
    hud.innerHTML = [
      ["t", `${{f.t.toFixed(2)}} s`],
      ["x / y / z", `${{f.x.toFixed(2)}} / ${{f.y.toFixed(2)}} / ${{f.z.toFixed(2)}} m`],
      ["Airspeed", `${{(f.airspeed ?? 0).toFixed(2)}} m/s`],
      ["alpha / beta", `${{(f.alpha_deg ?? 0).toFixed(1)}}° / ${{(f.beta_deg ?? 0).toFixed(1)}}°`],
      ["R / P / Y", `${{(f.roll_deg ?? 0).toFixed(1)}}° / ${{(f.pitch_deg ?? 0).toFixed(1)}}° / ${{(f.yaw_deg ?? 0).toFixed(1)}}°`],
      ["Load / Stress", `${{(f.load_factor_g ?? 1).toFixed(2)}}g / ${{(f.peak_stress_ratio ?? 0).toFixed(2)}}`],
      ["Local Wind", `${{wMag.toFixed(2)}} m/s`],
    ].map(([l, v]) => `<span class="lbl">${{l}}</span><span class="val">${{v}}</span>`).join("");

    scrub.value = state.idx;
    document.getElementById("time-readout").textContent = `t = ${{f.t.toFixed(2)}} s`;
  }}

  function renderFrame() {{
    if (!frames.length) return;
    const f = frames[state.idx];
    const wf = windFrames[state.idx] || null;
    update3DScene(f, wf);
    updateHUD(f, wf);
    drawCharts(state.idx);
  }}

  // Controls
  const btnPlay = document.getElementById("btn-play");
  function updatePlayBtn() {{
    btnPlay.textContent = state.playing ? "Pause" : "Play";
  }}
  btnPlay.addEventListener("click", () => {{
    if (state.idx >= frames.length - 1) {{
      state.idx = 0;
      state.simTime = frames.length ? frames[0].t : 0;
    }}
    state.playing = !state.playing;
    updatePlayBtn();
  }});
  document.getElementById("btn-reset").addEventListener("click", () => {{
    state.idx = 0;
    state.simTime = frames.length ? frames[0].t : 0;
    state.playing = true;
    updatePlayBtn();
    renderFrame();
  }});
  document.getElementById("sel-speed").addEventListener("change", (ev) => {{
    state.speed = parseFloat(ev.target.value) || 1.0;
  }});
  scrub.addEventListener("input", (ev) => {{
    state.playing = false;
    updatePlayBtn();
    state.idx = parseInt(ev.target.value, 10) || 0;
    state.simTime = frames.length ? frames[state.idx].t : 0;
    renderFrame();
  }});
  document.querySelectorAll(".cam-btn[data-cam]").forEach(btn => {{
    btn.addEventListener("click", () => {{
      document.querySelectorAll(".cam-btn[data-cam]").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      state.camMode = btn.dataset.cam;
      renderFrame();
    }});
  }});
  const btnWind = document.getElementById("btn-wind");
  btnWind.addEventListener("click", () => {{
    state.showWind = !state.showWind;
    btnWind.textContent = `Wind Vectors: ${{state.showWind ? "ON" : "OFF"}}`;
    renderFrame();
  }});
  window.addEventListener("keydown", (ev) => {{
    if (ev.code === "Space") {{
      ev.preventDefault();
      btnPlay.click();
    }} else if (ev.code === "ArrowRight") {{
      state.playing = false; updatePlayBtn();
      state.idx = Math.min(frames.length - 1, state.idx + 1);
      state.simTime = frames[state.idx]?.t ?? 0;
      renderFrame();
    }} else if (ev.code === "ArrowLeft") {{
      state.playing = false; updatePlayBtn();
      state.idx = Math.max(0, state.idx - 1);
      state.simTime = frames[state.idx]?.t ?? 0;
      renderFrame();
    }}
  }});

  // Animation loop
  let lastTs = performance.now();
  function tick(now) {{
    const dt = Math.min(0.1, (now - lastTs) / 1000);
    lastTs = now;
    if (state.playing && frames.length > 1) {{
      state.simTime += dt * state.speed;
      while (state.idx < frames.length - 1 && frames[state.idx + 1].t <= state.simTime) {{
        state.idx++;
      }}
      if (state.idx >= frames.length - 1) {{
        state.idx = frames.length - 1;
        state.playing = false;
        updatePlayBtn();
      }}
    }}
    renderFrame();
    requestAnimationFrame(tick);
  }}

  init3D();
  renderFrame();
  requestAnimationFrame(tick);
}})();
</script>
</body>
</html>
"""
