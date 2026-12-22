"""Run listing, derived status and design/flight/replay loaders for Mission Control.

(Originally the head of the single-file Mission Control server.)

Live Mission Control Web UI server for GliderBench.

Serves a real-time browser dashboard (`gliderbench ui` or `gliderbench run-agent --live-ui`)
to watch local/API agent runs live:
- Streams agent reasoning traces (`reasoning_content`), assistant responses, and tool calls/outputs via SSE.
- Renders the live 3D glider geometry (`design.yaml`) with CG marker, mass, v_max, and validation status,
  auto-updating whenever the agent edits `design.yaml`.
- Lets users click any `soarsim fly` test flight to play an interactive 3D Three.js flight replay with
  synced telemetry curves and wind vectors directly inside Mission Control.
- Shows live flight progression charts, 20-seed held-out scorecards, and raw `design.yaml`.
"""

from __future__ import annotations

import csv
import json
import logging
import math
import threading
import time
import urllib.parse
from dataclasses import replace
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import numpy as np

from gliderbench.cost import cost_brief
from gliderbench.ledger_paths import recorded_path
from gliderbench.mission_control.airframe import describe_airframe
from soarsim.schema import body_to_frame, load_design
from soarsim.structure import validate_design
from soarsim.viewer import _extract_from_structural_model, _extract_mesh_from_sim_or_design
from soarsim.wind import DEV_WIND_PROFILES, get_wind_profile


# ---------------------------------------------------------------------------
# Cached design & flight loaders
# ---------------------------------------------------------------------------

_LOG = logging.getLogger(__name__)
_DESIGN_CACHE: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
_DESIGN_CACHE_LOCK = threading.Lock()


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        f = float(val)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


def _first_int(*vals: Any, default: int) -> int:
    """First value that is a usable integer. Workers write None for fields not known yet."""
    for v in vals:
        if v is None or isinstance(v, bool):
            continue
        try:
            return int(v)
        except (TypeError, ValueError):
            continue
    return default


def _read_json_safe(path: Path) -> Any:
    if not path.exists():
        return None
    for _ in range(3):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            time.sleep(0.03)
    return None


def _find_ledger_path(run_dir: Path) -> Path | None:
    ledger_dir = run_dir / "_ledger"
    if not ledger_dir.exists():
        return None
    cands = sorted(ledger_dir.glob("ledger_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return cands[0] if cands else None


def _load_design_snapshot(design_path: Path) -> dict[str, Any]:
    if not design_path.exists():
        return {"exists": False, "valid": False, "errors": ["design.yaml not found"], "yaml_text": "", "mesh": None}

    st = design_path.stat()
    sig = (st.st_mtime_ns, st.st_size)
    key = str(design_path.resolve())
    with _DESIGN_CACHE_LOCK:
        cached = _DESIGN_CACHE.get(key)
        if cached is not None and cached[0] == sig:
            return cached[1]

    yaml_text = design_path.read_text(encoding="utf-8", errors="replace")
    result: dict[str, Any] = {
        "exists": True,
        "valid": False,
        "errors": [],
        "warnings": [],
        "name": "unknown",
        "mass_kg": None,
        "cg_m": None,
        # `cg_m` is in the body frame the mesh is drawn in. `frame` is the frame the YAML is
        # written in and `cg_frame_m` the CG in that frame, for showing next to the YAML.
        "frame": None,
        "cg_frame_m": None,
        "span_m": None,
        "length_m": None,
        "v_max_mps": None,
        "launch": None,
        "yaml_text": yaml_text,
        "mesh": None,
    }
    try:
        design = load_design(design_path)
        result["name"] = design.name
        result["design_version"] = getattr(design, "schema_version", 1)
        result["launch"] = {
            "elevation_deg": float(design.launch.elevation_deg),
            "speed_mps": float(design.launch.speed_mps),
        }
        # Fast structural validation (skip NeuralFoil confidence check during live preview for instant UI responsiveness)
        val = validate_design(design, airfoil_validator=lambda spec: _fast_airfoil_check(spec))
        result["valid"] = bool(val.valid)
        result["errors"] = list(val.errors)
        result["warnings"] = list(val.warnings)
        result["mass_kg"] = round(float(val.mass_kg), 6) if val.mass_kg is not None else None
        result["cg_m"] = [round(float(c), 5) for c in val.cg_m] if val.cg_m is not None else None
        result["frame"] = design.frame
        if val.cg_m is not None:
            result["cg_frame_m"] = [round(float(c), 5) for c in body_to_frame(val.cg_m, design.frame)]
        result["span_m"] = round(float(val.span_m), 4) if val.span_m is not None else None
        result["length_m"] = round(float(val.length_m), 4) if val.length_m is not None else None
        result["v_max_mps"] = round(float(val.max_launch_speed_mps), 3) if val.max_launch_speed_mps else None
        if val.structural_model is not None:
            result["mesh"] = _extract_from_structural_model(design.name, val.structural_model)
            try:
                result["mesh"].update(describe_airframe(design, val))
            except Exception:
                # Only the drawing gets plainer: the design and its checks are still right.
                _LOG.exception("Could not describe the parts of %s", design_path)
        elif result["design_version"] == 1:
            result["mesh"] = _extract_mesh_from_sim_or_design(design, None)
    except Exception as exc:
        result["errors"] = [str(exc)]

    with _DESIGN_CACHE_LOCK:
        _DESIGN_CACHE[key] = (sig, result)
    return result


def _fast_airfoil_check(spec: Any) -> Any:
    from soarsim.airfoils import validate_airfoil

    return validate_airfoil(spec, check_confidence=False)


END_EVENT_TYPES = ("ground_contact", "time_limit", "numerical_failure", "airframe_destroyed")


def _flight_record_dir(ws_dir: Path, run_entry: dict[str, Any]) -> Path | None:
    """The evaluator's own record of a test flight (airframe, telemetry, events), if it kept one.

    Written next to the ledger at flight time, outside the workspace, so it still shows the
    glider that flew even after `design.yaml` changed or the flight's --out directory was reused.
    """
    rel = run_entry.get("record_dir")
    if not rel:
        return None
    ledger_dir = ws_dir.parent / "_ledger"
    rec = (ledger_dir / recorded_path(rel)).resolve()
    try:
        rec.relative_to(ledger_dir.resolve())
    except ValueError:
        return None
    return rec if rec.is_dir() else None


def _flight_files(ws_dir: Path, run_entry: dict[str, Any]) -> tuple[Path, Path, Path | None]:
    """(telemetry.csv, events.json, design.yaml or None) for a flight: the record when there is one."""
    rec = _flight_record_dir(ws_dir, run_entry)
    if rec is not None and (rec / "telemetry.csv").exists():
        design = rec / "design.yaml"
        return rec / "telemetry.csv", rec / "events.json", design if design.exists() else None
    out_path = recorded_path(run_entry.get("out_dir", ""))
    if not out_path.is_absolute():
        out_path = (ws_dir / out_path).resolve()
    return out_path / "telemetry.csv", out_path / "events.json", None


def _summarize_flight_dir(ws_dir: Path, run_entry: dict[str, Any]) -> dict[str, Any]:
    out_rel = str(run_entry.get("out_dir", ""))
    csv_path, events_path, design_record = _flight_files(ws_dir, run_entry)

    summary: dict[str, Any] = {
        "index": int(run_entry.get("run_index", 0)),
        "wind": str(run_entry.get("wind", "calm")),
        "out_dir": out_rel,
        "timestamp_utc": run_entry.get("timestamp_utc"),
        "x_land_m": 0.0,
        "y_land_m": 0.0,
        "flight_time_s": 0.0,
        "max_alt_m": 1.8,
        "peak_stress_ratio": 0.0,
        "structural_failure": False,
        "break_component": None,
        "has_telemetry": csv_path.exists(),
        # How the flight ended; None for flights logged before this was recorded.
        "termination": run_entry.get("termination"),
        # True when the exact airframe of this flight was kept; the replay then shows that
        # airframe and not the workspace's current design.yaml.
        "has_airframe_record": design_record is not None,
        "design_sha256": run_entry.get("design_sha256"),
    }

    events = _event_list(_read_json_safe(events_path))
    if events:
        for ev in events:
            et = ev.get("event") or ev.get("type")
            if et == "structural_failure":
                summary["structural_failure"] = True
                if summary["break_component"] is None:
                    summary["break_component"] = ev.get("component")
            elif et in END_EVENT_TYPES:
                summary["x_land_m"] = round(_safe_float(ev.get("x_m", ev.get("x", 0.0))), 3)
                summary["y_land_m"] = round(_safe_float(ev.get("y_m", ev.get("y", 0.0))), 3)
                summary["flight_time_s"] = round(_safe_float(ev.get("t_s", ev.get("t", 0.0))), 3)
                if summary["termination"] is None:
                    summary["termination"] = et
    if run_entry.get("structural_failure") is True:
        # The evaluator's ledger entry is authoritative even if the events file is unreadable.
        summary["structural_failure"] = True

    if csv_path.exists():
        try:
            max_z = 0.0
            max_stress = 0.0
            last_row: dict[str, str] | None = None
            with csv_path.open("r", encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    last_row = row
                    z = _safe_float(row.get("z"))
                    st = _safe_float(row.get("peak_stress_ratio"))
                    if z > max_z:
                        max_z = z
                    if st > max_stress:
                        max_stress = st
            summary["max_alt_m"] = round(max_z, 3)
            summary["peak_stress_ratio"] = round(max_stress, 3)
            if last_row is not None and summary["flight_time_s"] == 0.0:
                summary["x_land_m"] = round(_safe_float(last_row.get("x")), 3)
                summary["y_land_m"] = round(_safe_float(last_row.get("y")), 3)
                summary["flight_time_s"] = round(_safe_float(last_row.get("t")), 3)
        except OSError:
            pass

    return summary


def _euler_deg_to_flu_quat(roll_deg: float, pitch_deg: float, yaw_deg: float) -> tuple[float, float, float, float]:
    """Convert FRD Euler angles (deg) to FLU->Earth_Zup unit quaternion (qw, qx, qy, qz) matching viewer.py."""
    r = math.radians(roll_deg)
    p = math.radians(pitch_deg)
    y = math.radians(yaw_deg)
    cr, sr = math.cos(r * 0.5), math.sin(r * 0.5)
    cp, sp = math.cos(p * 0.5), math.sin(p * 0.5)
    cy, sy = math.cos(y * 0.5), math.sin(y * 0.5)
    # ZYX intrinsic (body FRD -> NED)
    w_n = cr * cp * cy + sr * sp * sy
    x_n = sr * cp * cy - cr * sp * sy
    y_n = cr * sp * cy + sr * cp * sy
    z_n = cr * cp * sy - sr * sp * cy
    # Conjugate by diag(1, -1, -1) (FRD->FLU and NED->Earth_Zup): (w, x, -y, -z)
    return (w_n, x_n, -y_n, -z_n)


# Mean speeds of the practice profiles that were slowed in benchmark version 4, as runs before it flew them.
_PRACTICE_WIND_MPS_BEFORE_V4 = {"crosswind": 3.5, "gusty": 5.5}


def _practice_wind(run_dir: Path, ledger: dict[str, Any], name: str) -> Any:
    """The wind a run's test flight was flown in, or None for a profile this version doesn't have."""
    if name not in DEV_WIND_PROFILES:
        return None
    wind = get_wind_profile(name)
    if name not in _PRACTICE_WIND_MPS_BEFORE_V4:
        return wind
    summary, live = _read_json_safe(run_dir / "run_summary.json"), _read_json_safe(run_dir / "live_state.json")
    conditions = summary.get("conditions") if isinstance(summary, dict) else None
    params = read_run_json(run_dir).get("params")
    version = _benchmark_version(conditions if isinstance(conditions, dict) else None, live if isinstance(live, dict) else {},
                                 params if isinstance(params, dict) else {}, ledger)
    return wind if version >= 4 else replace(wind, mean_speed_mps=_PRACTICE_WIND_MPS_BEFORE_V4[name])


def _load_flight_replay_payload(run_dir: Path, flight_index: int) -> dict[str, Any] | None:
    ledger_path = _find_ledger_path(run_dir)
    if ledger_path is None:
        return None
    ledger = _read_json_safe(ledger_path)
    if not isinstance(ledger, dict):
        return None
    ws_dir = run_dir / "workspace"
    target_entry = None
    for r in ledger.get("runs") or []:
        if int(r.get("run_index", -1)) == flight_index:
            target_entry = r
            break
    if target_entry is None:
        return None

    out_rel = str(target_entry.get("out_dir", ""))
    csv_path, events_path, design_record = _flight_files(ws_dir, target_entry)
    if not csv_path.exists():
        return None

    wind_name = str(target_entry.get("wind", "calm"))
    wind_field = _practice_wind(run_dir, ledger, wind_name)

    frames: list[dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            t = _safe_float(row.get("t"))
            x = _safe_float(row.get("x"))
            y = _safe_float(row.get("y"))
            z = _safe_float(row.get("z"))
            vx = _safe_float(row.get("vx"))
            vy = _safe_float(row.get("vy"))
            vz = _safe_float(row.get("vz"))
            roll = _safe_float(row.get("roll_deg"))
            pitch = _safe_float(row.get("pitch_deg"))
            yaw = _safe_float(row.get("yaw_deg"))
            qw, qx, qy, qz = _euler_deg_to_flu_quat(roll, pitch, yaw)
            frames.append(
                {
                    "t": round(t, 4),
                    "x": round(x, 4),
                    "y": round(y, 4),
                    "z": round(z, 4),
                    "vx": round(vx, 3),
                    "vy": round(vy, 3),
                    "vz": round(vz, 3),
                    "roll_deg": round(roll, 2),
                    "pitch_deg": round(pitch, 2),
                    "yaw_deg": round(yaw, 2),
                    "airspeed": round(_safe_float(row.get("airspeed")), 3),
                    # The noisy logger has no angle vanes. A blank is distinct from 0 degrees.
                    "alpha_deg": round(_safe_float(row["alpha_deg"]), 2) if row.get("alpha_deg") else None,
                    "beta_deg": round(_safe_float(row["beta_deg"]), 2) if row.get("beta_deg") else None,
                    "load_factor_g": round(_safe_float(row.get("load_factor_g", 1.0), 1.0), 3),
                    "peak_stress_ratio": round(_safe_float(row.get("peak_stress_ratio")), 4),
                    "qw": round(qw, 5),
                    "qx": round(qx, 5),
                    "qy": round(qy, 5),
                    "qz": round(qz, 5),
                }
            )

    # Sample local wind vectors at a few probe points around glider every 5th frame
    wind_probes: list[list[list[float]]] = []
    if wind_field is not None and frames:
        offsets = np.array(
            [
                [0.0, 0.0, 0.0],
                [1.4, 0.0, 0.4],
                [-1.4, 0.0, 0.4],
                [0.0, 1.5, 0.0],
                [0.0, -1.5, 0.0],
            ],
            dtype=float,
        )
        for idx, fr in enumerate(frames):
            if idx % 3 == 0 or idx == len(frames) - 1:
                pts = offsets + np.array([fr["x"], fr["y"], max(0.05, fr["z"])])
                vecs = wind_field.sample(pts, fr["t"])
                probes = [
                    [
                        round(float(pts[k, 0]), 3),
                        round(float(pts[k, 1]), 3),
                        round(float(pts[k, 2]), 3),
                        round(float(vecs[k, 0]), 3),
                        round(float(vecs[k, 1]), 3),
                        round(float(vecs[k, 2]), 3),
                    ]
                    for k in range(len(offsets))
                ]
                wind_probes.append(probes)
            else:
                wind_probes.append(wind_probes[-1] if wind_probes else [])

    events = _event_list(_read_json_safe(events_path))
    # Show the airframe that flew. Only flights logged before airframes were recorded fall
    # back to the workspace's current design.yaml, and the payload says so.
    design_snap = _load_design_snapshot(design_record if design_record is not None else ws_dir / "design.yaml")
    return {
        "index": flight_index,
        "wind": wind_name,
        "out_dir": out_rel,
        "mesh": design_snap.get("mesh"),
        "airframe_source": "flight_record" if design_record is not None else "current_design",
        "design_name": design_snap.get("name"),
        "design_yaml": design_snap.get("yaml_text") if design_record is not None else None,
        "design_sha256": target_entry.get("design_sha256"),
        "termination": target_entry.get("termination"),
        "frames": frames,
        "events": events,
        "wind_probes": wind_probes,
    }


# ---------------------------------------------------------------------------
# Run files, derived status
# ---------------------------------------------------------------------------

TERMINAL_STATUSES = ("completed", "failed", "stopped")
BLOCKING_STATUSES = ("starting", "running")
CAN_STOP_STATUSES = ("queued", "starting", "running", "interrupted")
# A run whose worker is gone. Queued runs are taken off the queue with Stop instead.
CAN_DELETE_STATUSES = TERMINAL_STATUSES + ("interrupted",)
# Deleted runs move here; the "_" prefix keeps it out of every run listing.
TRASH_DIR = "_trash"
HEARTBEAT_FRESH_S = 15.0
STARTING_GRACE_S = 60.0

_TRANSCRIPT_CACHE: dict[str, tuple[tuple[int, int], Any]] = {}
_TRANSCRIPT_CACHE_LOCK = threading.Lock()


def is_run_dir_name(name: str) -> bool:
    return bool(name) and not name.startswith(("_", "."))


def _sig(p: Path | None) -> tuple[int, int]:
    if p is None:
        return (0, 0)
    try:
        st = p.stat()
    except OSError:
        return (0, 0)
    return (st.st_mtime_ns, st.st_size)


def read_transcript(run_dir: Path) -> list[Any]:
    """Read transcript.json, cached on (mtime, size)."""
    path = run_dir / "transcript.json"
    sig = _sig(path)
    if sig == (0, 0):
        return []
    key = str(path)
    with _TRANSCRIPT_CACHE_LOCK:
        cached = _TRANSCRIPT_CACHE.get(key)
        if cached is not None and cached[0] == sig:
            return cached[1]
    data = _read_json_safe(path)
    if not isinstance(data, list):
        data = []
    with _TRANSCRIPT_CACHE_LOCK:
        if len(_TRANSCRIPT_CACHE) > 64:
            _TRANSCRIPT_CACHE.clear()
        _TRANSCRIPT_CACHE[key] = (sig, data)
    return data


def read_messages(run_dir: Path) -> list[Any]:
    return [m for m in read_transcript(run_dir) if not (isinstance(m, dict) and m.get("role") == "system")]


def read_heartbeat_age(run_dir: Path, now: float) -> float | None:
    """Seconds since the last heartbeat, or None if there is no heartbeat file."""
    hb = run_dir / "heartbeat"
    try:
        text = hb.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    try:
        return now - float(text)
    except ValueError:
        try:
            return now - hb.stat().st_mtime
        except OSError:
            return None


def _legacy_reference_time(run_dir: Path, live: dict[str, Any]) -> float:
    try:
        if live.get("updated_at"):
            return float(live["updated_at"])
    except (TypeError, ValueError):
        pass
    best = 0.0
    for name in ("live_state.json", "transcript.json"):
        try:
            best = max(best, (run_dir / name).stat().st_mtime)
        except OSError:
            pass
    if best == 0.0:
        try:
            best = run_dir.stat().st_mtime
        except OSError:
            pass
    return best


def _derive_status(
    run_dir: Path,
    live: dict[str, Any] | None,
    run_json: dict[str, Any] | None,
    now: float,
    has_summary: bool | None = None,
) -> str:
    live_exists = live is not None
    live = live or {}
    if has_summary is None:
        has_summary = (run_dir / "run_summary.json").exists()
    status = live.get("status")

    if status in TERMINAL_STATUSES:
        return str(status)

    if status in BLOCKING_STATUSES:
        age = read_heartbeat_age(run_dir, now)
        if age is not None:
            return str(status) if age <= HEARTBEAT_FRESH_S else "interrupted"
        ref: float | None = None
        for cand in (live.get("updated_at"), (run_json or {}).get("started_at")):
            try:
                if cand:
                    ref = float(cand)
                    break
            except (TypeError, ValueError):
                continue
        if ref is not None and now - ref <= STARTING_GRACE_S:
            return "starting"
        return "interrupted"

    # Rule 3: queued (run.json only).
    if not live_exists and run_json is not None and not has_summary and not (run_dir / "transcript.json").exists():
        return "queued"

    # Rule 4: legacy runs without a status field.
    if has_summary:
        return "completed"
    if live.get("phase") == "completed":
        return "completed"
    age = read_heartbeat_age(run_dir, now)
    if age is not None:
        return "running" if age <= HEARTBEAT_FRESH_S else "interrupted"
    return "interrupted" if now - _legacy_reference_time(run_dir, live) > HEARTBEAT_FRESH_S else "running"


def derive_status(run_dir: Path, now: float | None = None) -> str:
    """Derive the run status from the files in `run_dir` (see the run protocol)."""
    run_dir = Path(run_dir)
    return _derive_status(
        run_dir,
        _read_json_safe(run_dir / "live_state.json"),
        _read_json_safe(run_dir / "run.json"),
        time.time() if now is None else now,
    )


def read_run_json(run_dir: Path) -> dict[str, Any]:
    data = _read_json_safe(run_dir / "run.json")
    return data if isinstance(data, dict) else {}


def _is_run_dir(d: Path) -> bool:
    if not d.is_dir() or not is_run_dir_name(d.name):
        return False
    return any((d / n).exists() for n in ("workspace", "transcript.json", "live_state.json", "run.json"))


def _run_cost(live: dict[str, Any], summary: dict[str, Any]) -> dict[str, Any] | None:
    """The run's cost block: the final one from run_summary.json, else the running one."""
    for src in (summary, live):
        c = src.get("cost")
        if isinstance(c, dict) and c:
            return c
    return None


def _construction_class(conditions: dict[str, Any] | None, live: dict[str, Any], params: dict[str, Any],
                        ledger: dict[str, Any]) -> str:
    """The run's construction class, resolved like `design_version`; `open` when none was recorded."""
    for src in (conditions or {}, live, params, ledger):
        value = src.get("construction_class")
        if isinstance(value, str) and value:
            return value
    return "open"


def _benchmark_version(conditions: dict[str, Any] | None, live: dict[str, Any], params: dict[str, Any],
                       ledger: dict[str, Any]) -> int:
    """The benchmark version the run was made under, resolved like `design_version`; 1 when none was recorded."""
    return _first_int((conditions or {}).get("benchmark_version"), live.get("benchmark_version"),
                      params.get("benchmark_version"), ledger.get("benchmark_version"), default=1)


def _list_item(d: Path, now: float) -> dict[str, Any]:
    live_raw = _read_json_safe(d / "live_state.json")
    live = live_raw if isinstance(live_raw, dict) else {}
    run_json = read_run_json(d)
    params = run_json.get("params") if isinstance(run_json.get("params"), dict) else {}
    summary = _read_json_safe(d / "run_summary.json")
    summary = summary if isinstance(summary, dict) else {}
    ledger_path = _find_ledger_path(d)
    ledger = (_read_json_safe(ledger_path) if ledger_path else {}) or {}
    sc = summary.get("scorecard") or _read_json_safe(d / "eval" / "scorecard.json") or {}

    status = _derive_status(d, live_raw if isinstance(live_raw, dict) else None, run_json or None, now, bool(summary))
    phase = live.get("phase")
    if not phase:
        phase = "queued" if status == "queued" else ("completed" if summary else "idle")

    queued_at = run_json.get("queued_at")
    try:
        updated_at = float(live.get("updated_at") or 0) or float(queued_at or 0) or d.stat().st_mtime
    except (TypeError, ValueError, OSError):
        updated_at = 0.0
    unknown_model = None if status == "queued" else "unknown"
    conditions = summary.get("conditions") if isinstance(summary.get("conditions"), dict) else None
    return {
        "run_id": d.name,
        "status": status,
        "phase": phase,
        "model": live.get("model") or summary.get("model") or params.get("model") or unknown_model,
        "base_url": live.get("base_url") or summary.get("base_url") or params.get("base_url") or "",
        "endpoint": params.get("endpoint"),
        "mode": live.get("mode") or summary.get("mode") or params.get("mode") or ledger.get("mode") or "iterative",
        "design_version": _first_int((conditions or {}).get("design_version"), live.get("design_version"),
                                     params.get("design_version"), ledger.get("design_version"), default=1),
        "starting_design": (
            live.get("starting_design")
            or (conditions or {}).get("starting_design")
            or params.get("starting_design")
            or ledger.get("starting_design")
            or "starter"
        ),
        "construction_class": _construction_class(conditions, live, params, ledger),
        "benchmark_version": _benchmark_version(conditions, live, params, ledger),
        "source": run_json.get("source") or "cli",
        "batch_id": run_json.get("batch_id"),
        "turn": int(live.get("turn") or summary.get("turns_used") or 0),
        "max_turns": int(live.get("max_turns") or params.get("max_turns") or 100),
        "flights_used": _first_int(ledger.get("flights_used"), live.get("flights_used"), summary.get("flights_used"), default=0),
        "flight_budget": _first_int(ledger.get("flight_budget"), live.get("flight_budget"), summary.get("flight_budget"), params.get("budget"), default=0 if (params.get("mode") or live.get("mode")) == "one_shot" else 20),
        "submitted": bool(ledger.get("submitted", summary.get("submitted", False))),
        # "explicit" (the agent ran submit), "recovered" (it never did; its last design was scored) or None.
        "submission_kind": (summary.get("submission") or {}).get("kind") if isinstance(summary.get("submission"), dict) else None,
        "conditions": conditions,
        "primary_score_m": sc.get("primary_score_m") if sc.get("valid") else None,
        "median_distance_m": sc.get("median_distance_m") if sc.get("valid") else None,
        "structural_failure_rate": sc.get("structural_failure_rate") if sc.get("valid") else None,
        "queued_at": queued_at,
        "started_at": run_json.get("started_at"),
        "updated_at": updated_at,
        "elapsed_s": float(live.get("elapsed_s") or summary.get("elapsed_s") or 0.0),
        "cost": cost_brief(_run_cost(live, summary)),
        "error": live.get("error"),
        "can_stop": status in CAN_STOP_STATUSES,
        "can_delete": status in CAN_DELETE_STATUSES,
    }


def list_runs_with_queue(runs_dir: Path, now: float | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """All runs and the queue, read from disk. Mission Control serves them from `RunIndex` instead."""
    now = time.time() if now is None else now
    runs_dir = Path(runs_dir)
    if not runs_dir.exists():
        return [], {"active": None, "queued": []}
    items: list[dict[str, Any]] = []
    for d in runs_dir.iterdir():
        try:
            if _is_run_dir(d):
                items.append(_list_item(d, now))
        except OSError:
            continue
    return sort_runs(items)


def sort_runs(items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Runs in display order (active, queued by queued_at, then the rest by updated_at desc) plus queue info."""
    active = sorted((r for r in items if r["status"] in BLOCKING_STATUSES), key=lambda r: -r["updated_at"])
    queued = sorted((r for r in items if r["status"] == "queued"), key=lambda r: (float(r["queued_at"] or 0), r["run_id"]))
    rest = sorted(
        (r for r in items if r["status"] not in BLOCKING_STATUSES and r["status"] != "queued"),
        key=lambda r: -r["updated_at"],
    )
    queue = {"active": active[0]["run_id"] if active else None, "queued": [r["run_id"] for r in queued]}
    return active + queued + rest, queue


def list_runs(runs_dir: Path) -> list[dict[str, Any]]:
    """Scan `runs_dir` for GliderBench agent run directories."""
    return list_runs_with_queue(runs_dir)[0]


# ---------------------------------------------------------------------------
# Run state, split into the parts the SSE stream sends independently
# ---------------------------------------------------------------------------

def resolve_run_dir(runs_dir: Path, run_id: str) -> Path | None:
    runs_root = Path(runs_dir).resolve()
    run_dir = (runs_root / run_id).resolve()
    try:
        run_dir.relative_to(runs_root)
    except ValueError:
        return None
    if run_dir == runs_root or not run_dir.is_dir():
        return None
    return run_dir


def build_meta(run_dir: Path, run_id: str, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    live_raw = _read_json_safe(run_dir / "live_state.json")
    live = live_raw if isinstance(live_raw, dict) else {}
    summary = _read_json_safe(run_dir / "run_summary.json")
    summary = summary if isinstance(summary, dict) else {}
    run_json = read_run_json(run_dir)
    params = run_json.get("params") if isinstance(run_json.get("params"), dict) else {}
    ledger_path = _find_ledger_path(run_dir)
    ledger = (_read_json_safe(ledger_path) if ledger_path else {}) or {}
    transcript = read_transcript(run_dir)

    status = _derive_status(run_dir, live_raw if isinstance(live_raw, dict) else None, run_json or None, now, bool(summary))
    phase = live.get("phase")
    if not phase:
        phase = "queued" if status == "queued" else ("completed" if summary else "idle")
    turns_used = int(
        live.get("turn")
        or summary.get("turns_used")
        or sum(1 for m in transcript if isinstance(m, dict) and m.get("role") == "assistant")
    )
    n_messages = sum(1 for m in transcript if not (isinstance(m, dict) and m.get("role") == "system"))
    unknown_model = None if status == "queued" else "unknown"
    conditions = summary.get("conditions") if isinstance(summary.get("conditions"), dict) else None
    copied_from = run_json.get("copied_from")
    copied_from = copied_from if isinstance(copied_from, str) and is_run_dir_name(copied_from) and "/" not in copied_from and "\\" not in copied_from else None
    return {
        "run_id": run_id,
        "status": status,
        "error": live.get("error"),
        "can_stop": status in CAN_STOP_STATUSES,
        "can_delete": status in CAN_DELETE_STATUSES,
        "source": run_json.get("source") or "cli",
        # the run this one was queued from with Run again, and whether it is still there to link to
        "copied_from": copied_from,
        "copied_from_exists": bool(copied_from) and (run_dir.parent / copied_from).is_dir(),
        "endpoint": params.get("endpoint"),
        "params": params or None,
        "batch_id": run_json.get("batch_id"),
        "queued_at": run_json.get("queued_at"),
        "started_at": run_json.get("started_at"),
        "model": live.get("model") or summary.get("model") or params.get("model") or unknown_model,
        "base_url": live.get("base_url") or summary.get("base_url") or params.get("base_url") or "",
        "mode": live.get("mode") or summary.get("mode") or params.get("mode") or ledger.get("mode") or "iterative",
        "design_version": _first_int((conditions or {}).get("design_version"), live.get("design_version"),
                                     params.get("design_version"), ledger.get("design_version"), default=1),
        "starting_design": (
            live.get("starting_design")
            or (conditions or {}).get("starting_design")
            or params.get("starting_design")
            or ledger.get("starting_design")
            or "starter"
        ),
        "construction_class": _construction_class(conditions, live, params, ledger),
        "benchmark_version": _benchmark_version(conditions, live, params, ledger),
        "phase": phase,
        "turn": turns_used,
        "max_turns": int(live.get("max_turns") or params.get("max_turns") or 100),
        "flights_used": _first_int(ledger.get("flights_used"), default=len(ledger.get("runs") or [])),
        "flight_budget": _first_int(ledger.get("flight_budget"), live.get("flight_budget"), summary.get("flight_budget"), params.get("budget"), default=0 if (params.get("mode") or live.get("mode")) == "one_shot" else 20),
        "submitted": bool(ledger.get("submitted", summary.get("submitted", False))),
        # "explicit" (the agent ran submit), "recovered" (it never did; its last design was scored) or None.
        "submission_kind": (summary.get("submission") or {}).get("kind") if isinstance(summary.get("submission"), dict) else None,
        "conditions": conditions,
        "elapsed_s": float(live.get("elapsed_s") or summary.get("elapsed_s") or 0.0),
        "cost": _run_cost(live, summary),
        "active_tool": live.get("active_tool"),
        "active_tool_args": live.get("active_tool_args"),
        "streaming_reasoning": live.get("streaming_reasoning") or "",
        "streaming_content": live.get("streaming_content") or "",
        "message_count": n_messages,
        "updated_at": float(live.get("updated_at") or run_json.get("queued_at") or 0.0),
    }


def build_design(run_dir: Path) -> dict[str, Any]:
    return _load_design_snapshot(run_dir / "workspace" / "design.yaml")


def build_flights_part(run_dir: Path, run_id: str) -> dict[str, Any]:
    summary = _read_json_safe(run_dir / "run_summary.json")
    summary = summary if isinstance(summary, dict) else {}
    ledger_path = _find_ledger_path(run_dir)
    ledger = (_read_json_safe(ledger_path) if ledger_path else {}) or {}
    scorecard = summary.get("scorecard") or _read_json_safe(run_dir / "eval" / "scorecard.json")
    ws_dir = run_dir / "workspace"
    flights = [_summarize_flight_dir(ws_dir, r) for r in (ledger.get("runs") or [])]

    eval_replays: list[dict[str, str]] = []
    eval_replay_dir = run_dir / "eval" / "replays"
    if eval_replay_dir.exists():
        for hp in sorted(eval_replay_dir.glob("*.html")):
            eval_replays.append(
                {"name": hp.name, "url": f"/api/run/{urllib.parse.quote(run_id)}/eval-replay/{urllib.parse.quote(hp.name)}"}
            )
    return {"flights": flights, "scorecard": scorecard, "eval_replays": eval_replays}


def build_run_state(runs_dir: Path, run_id: str) -> dict[str, Any] | None:
    """Build complete live state snapshot for a single run."""
    run_dir = resolve_run_dir(runs_dir, run_id)
    if run_dir is None:
        return None
    part = build_flights_part(run_dir, run_id)
    return {
        "meta": build_meta(run_dir, run_id),
        "design": build_design(run_dir),
        "messages": read_messages(run_dir),
        "flights": part["flights"],
        "scorecard": part["scorecard"],
        "eval_replays": part["eval_replays"],
    }


def flights_fingerprint(run_dir: Path) -> tuple[Any, ...]:
    return (
        _sig(_find_ledger_path(run_dir)),
        _sig(run_dir / "run_summary.json"),
        _sig(run_dir / "eval" / "scorecard.json"),
        _sig(run_dir / "eval" / "replays"),
    )


def design_fingerprint(run_dir: Path) -> tuple[int, int]:
    return _sig(run_dir / "workspace" / "design.yaml")


def transcript_fingerprint(run_dir: Path) -> tuple[int, int]:
    return _sig(run_dir / "transcript.json")


# ---------------------------------------------------------------------------
# Flight paths for the runs table and the home plate
# ---------------------------------------------------------------------------

REFERENCE_DESIGN = {"name": "classic_balsa", "primary_score_m": 32.27}
# The same glider in the stronger winds of the benchmark before version 4.
REFERENCE_DESIGN_BEFORE_V4 = {"name": "classic_balsa", "primary_score_m": 29.33}
MAX_PATH_POINTS = 48
_PATHS_CACHE: dict[str, tuple[tuple[Any, ...], dict[str, Any]]] = {}
_PATHS_CACHE_LOCK = threading.Lock()


def _event_list(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        raw = raw.get("events")
    return [e for e in raw if isinstance(e, dict)] if isinstance(raw, list) else []


def _flight_points(csv_path: Path, break_t: float | None) -> tuple[list[list[float]], int | None]:
    """Downsample telemetry to <= MAX_PATH_POINTS (x, z) points evenly by path length.

    Returns the points and the index of the first point at/after the break time, if any.
    """
    rows: list[tuple[float, float, float]] = []
    try:
        with csv_path.open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                rows.append((_safe_float(row.get("t")), _safe_float(row.get("x")), _safe_float(row.get("z"))))
    except OSError:
        return [], None
    if not rows:
        return [], None
    break_row: int | None = None
    if break_t is not None:
        break_row = next((i for i, r in enumerate(rows) if r[0] >= break_t), len(rows) - 1)
    cum = [0.0]
    for a, b in zip(rows, rows[1:]):
        cum.append(cum[-1] + math.hypot(b[1] - a[1], b[2] - a[2]))
    total = cum[-1]
    keep = {0, len(rows) - 1}
    if break_row is not None:
        keep.add(break_row)
    if total > 0:
        budget = MAX_PATH_POINTS - len(keep)
        step = total / max(1, budget)
        nxt = step
        for i, d in enumerate(cum):
            if d >= nxt:
                keep.add(i)
                nxt = d + step
    idx = sorted(keep)
    while len(idx) > MAX_PATH_POINTS:  # trim evenly, never the ends or the break row
        removable = [i for i in idx[1:-1] if i != break_row]
        idx.remove(removable[len(removable) // 2])
    points = [[round(rows[i][1], 3), round(rows[i][2], 3)] for i in idx]
    break_index = idx.index(break_row) if break_row is not None and break_row in idx else None
    return points, break_index


def _flight_path_entry(ws_dir: Path, run_entry: dict[str, Any]) -> dict[str, Any]:
    summary = _summarize_flight_dir(ws_dir, run_entry)
    csv_path, events_path, _ = _flight_files(ws_dir, run_entry)
    break_t: float | None = None
    for ev in _event_list(_read_json_safe(events_path)):
        if (ev.get("event") or ev.get("type")) == "structural_failure":
            break_t = _safe_float(ev.get("t", ev.get("t_s", 0.0)))
            if summary["break_component"] is None:
                summary["break_component"] = ev.get("component")
            summary["structural_failure"] = True
            break
    points, break_index = _flight_points(csv_path, break_t)
    return {
        "index": summary["index"],
        "wind": summary["wind"],
        "x_land_m": summary["x_land_m"],
        "structural_failure": summary["structural_failure"],
        "break_component": summary["break_component"],
        "break_index": break_index,  # extension: index into `points` where the first break happened
        "points": points,
    }


def paths_fingerprint(run_dir: Path) -> tuple[Any, ...]:
    return flights_fingerprint(run_dir) + (_sig(run_dir / "workspace" / "runs"),)


def _run_reference(run_dir: Path, summary: dict[str, Any], ledger: dict[str, Any]) -> dict[str, Any] | None:
    """The reference design a run's score is read against, or None when its conditions have none.

    A design v1 run has `classic_balsa`. A design v2 run scored by today's rules has its
    class's hand-built reference glider (`data/class_references.json`), measured on the standard
    track's validation seeds."""
    conditions = summary.get("conditions") if isinstance(summary.get("conditions"), dict) else {}
    live = _read_json_safe(run_dir / "live_state.json")
    live = live if isinstance(live, dict) else {}
    run_json = read_run_json(run_dir)
    params = run_json.get("params") if isinstance(run_json.get("params"), dict) else {}
    version = _first_int(conditions.get("design_version"), live.get("design_version"), params.get("design_version"),
                         ledger.get("design_version"), default=1)
    benchmark = _benchmark_version(conditions, live, params, ledger)
    if version != 2:
        return dict(REFERENCE_DESIGN if benchmark >= 4 else REFERENCE_DESIGN_BEFORE_V4)
    from gliderbench.config import SCORING_SINCE_VERSION

    if benchmark < SCORING_SINCE_VERSION:
        return None  # scored by other rules or winds than the class references were measured under
    track = conditions.get("track") or params.get("track") or "standard"
    split = conditions.get("split") or params.get("split") or "val"
    if track != "standard" or split != "val":
        return None
    from gliderbench.redteam_v2 import load_class_references

    from .classes import class_label

    cls = _construction_class(conditions, live, params, ledger)
    ref = (load_class_references().get(cls) or {}).get("reference")
    if not ref:
        return None
    return {"name": f"{class_label(cls)} reference", "primary_score_m": ref["score_m"]}


def build_paths(runs_dir: Path, run_id: str) -> dict[str, Any] | None:
    """Flight paths and held-out landings for one run, cached on the flights fingerprint."""
    run_dir = resolve_run_dir(runs_dir, run_id)
    if run_dir is None:
        return None
    fp = paths_fingerprint(run_dir)
    key = str(run_dir)
    with _PATHS_CACHE_LOCK:
        cached = _PATHS_CACHE.get(key)
        if cached is not None and cached[0] == fp:
            return cached[1]

    summary = _read_json_safe(run_dir / "run_summary.json")
    summary = summary if isinstance(summary, dict) else {}
    scorecard = summary.get("scorecard") or _read_json_safe(run_dir / "eval" / "scorecard.json")
    scorecard = scorecard if isinstance(scorecard, dict) else {}
    valid = bool(scorecard.get("valid"))
    ledger_path = _find_ledger_path(run_dir)
    ledger = (_read_json_safe(ledger_path) if ledger_path else {}) or {}
    ws_dir = run_dir / "workspace"
    flights = [_flight_path_entry(ws_dir, r) for r in (ledger.get("runs") or []) if isinstance(r, dict)]
    seeds = []
    if valid:
        for s in scorecard.get("seed_results") or []:
            if isinstance(s, dict):
                seeds.append(
                    {
                        "name": s.get("name"),
                        "regime": s.get("regime"),
                        "x_land_m": round(_safe_float(s.get("x_land_m", s.get("score_m"))), 3),
                        "structural_failure": bool(s.get("structural_failure")),
                    }
                )
    primary = scorecard.get("primary_score_m") if valid else None
    result = {
        "run_id": run_id,
        "reference": _run_reference(run_dir, summary, ledger),
        "primary_score_m": primary,
        "flights": flights,
        "seeds": seeds,
    }
    with _PATHS_CACHE_LOCK:
        if len(_PATHS_CACHE) > 256:
            _PATHS_CACHE.clear()
        _PATHS_CACHE[key] = (fp, result)
    return result
