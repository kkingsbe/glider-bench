"""Run creation, naming, the scheduler thread, worker spawn/stop and the exit watcher."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from gliderbench.config import BENCHMARK_VERSION

from .endpoints import NAME_RE, ApiError, EndpointStore

from .run_index import RunIndex
from .runs import (
    BLOCKING_STATUSES,
    CAN_DELETE_STATUSES,
    TERMINAL_STATUSES,
    TRASH_DIR,
    _read_json_safe,
    derive_status,
    is_run_dir_name,
    read_run_json,
)

CommandFactory = Callable[[Path, dict[str, Any]], "list[str]"]


_WRITE_RETRY_S = 5.0
# The scheduler scans the runs about once a second; a listing takes its last scan if it is this recent.
_LIST_MAX_AGE_S = 3.0


def _atomic_write_json(path: Path, data: Any) -> None:
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    # Windows refuses the replace while another process (a second Mission Control, a virus
    # scanner) has the file open, so wait for it to let go rather than fail the write.
    deadline = time.monotonic() + _WRITE_RETRY_S
    delay = 0.015
    while True:
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(delay)
            delay = min(delay * 2, 0.25)


# Runs in a short-lived intermediate process: start the worker, print its pid, exit. The worker is then an
# orphan, outside the server's process tree, so tearing that tree down (taskkill /T, an IDE or process
# manager stopping the server) leaves the run going. Breakaway also takes it out of the server's job
# where the job allows that. The API key travels in the inherited environment, never in this command line.
_DETACH_CODE = r"""
import json, os, subprocess, sys
cmd, log_path, flags, venv = json.loads(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4]
if venv:  # Python drops this from the environment once read; the worker needs it to find the venv
    os.environ["__PYVENV_LAUNCHER__"] = venv
with open(log_path, "ab") as log:
    kw = dict(stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, close_fds=True)
    try:
        p = subprocess.Popen(cmd, creationflags=flags | 0x01000000, **kw)
    except OSError:
        p = subprocess.Popen(cmd, creationflags=flags, **kw)
print(p.pid, flush=True)
"""


class _WinProcess:
    """Exit-waitable handle on a process we did not start directly (pid from the intermediate).

    Opens a real process handle (no signal probing: os.kill(pid, 0) terminates the target on Windows).
    If the worker already exited before the handle was opened, wait() returns None.
    """

    SYNCHRONIZE = 0x00100000
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

    def __init__(self, pid: int) -> None:
        import ctypes
        from ctypes import wintypes

        self.pid = pid
        self._k = ctypes.WinDLL("kernel32", use_last_error=True)
        self._k.OpenProcess.restype = wintypes.HANDLE
        self._k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self._k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        self._k.CloseHandle.argtypes = [wintypes.HANDLE]
        self._h = self._k.OpenProcess(self.SYNCHRONIZE | self.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)

    def wait(self) -> int | None:
        import ctypes
        from ctypes import wintypes

        if not self._h:
            return None
        try:
            self._k.WaitForSingleObject(self._h, 0xFFFFFFFF)
            code = wintypes.DWORD()
            ok = self._k.GetExitCodeProcess(self._h, ctypes.byref(code))
            return int(code.value) if ok else None
        finally:
            self._k.CloseHandle(self._h)
            self._h = None


def _spawn_detached_windows(cmd: list[str], env: dict[str, str], log_path: Path, flags: int) -> _WinProcess:
    helper = subprocess.run(
        [cmd[0], "-I", "-c", _DETACH_CODE, json.dumps(cmd), str(log_path), str(flags), env.get("__PYVENV_LAUNCHER__", "")],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    out = helper.stdout.strip().splitlines()
    if helper.returncode != 0 or not out or not out[-1].isdigit():
        raise RuntimeError(f"worker launch helper failed: {(helper.stderr or helper.stdout).strip()[-500:]}")
    return _WinProcess(int(out[-1]))


def default_command(run_dir: Path, run_json: dict[str, Any]) -> list[str]:
    p = run_json["params"]
    cmd = [
        sys.executable, "-m", "gliderbench.runner", "run-agent",
        "--out", str(run_dir.resolve()),
        "--base-url", str(p["base_url"]),
    ]
    if p.get("model"):
        cmd += ["--model", str(p["model"])]
    cmd += ["--mode", str(p["mode"])]
    # Older queued runs predate the format switch.
    cmd += ["--design-version", str(p.get("design_version", 1))]
    if p.get("starting_design", "starter") != "starter":
        cmd += ["--starting-design", str(p["starting_design"])]
    if p.get("budget") is not None:
        cmd += ["--budget", str(p["budget"])]
    cmd += ["--max-turns", str(p["max_turns"]), "--temperature", str(p["temperature"]), "--max-tokens", str(p["max_tokens"])]
    if not p.get("allow_python", True):
        cmd.append("--no-python")
    if not p.get("stream", True):
        cmd.append("--no-stream")
    if p.get("model_config"):
        # Read from run.json rather than passed inline: a chat template does not fit a command line.
        cmd += ["--model-config", str((run_dir / "run.json").resolve())]
    # Settings the New run form has no field for. They are present only on a run queued with Run
    # again from a run that had them (a CLI or sweep run); otherwise the worker's defaults apply.
    if p.get("track") is not None:
        cmd += ["--track", str(p["track"])]
    if p.get("split") is not None:
        cmd += ["--split", str(p["split"])]
    if p.get("noisy_sensors"):
        cmd.append("--noisy-sensors")
    if p.get("construction_class") is not None:
        cmd += ["--class", str(p["construction_class"])]
    if p.get("python_sandbox") is not None:
        cmd += ["--python-sandbox", str(p["python_sandbox"])]
    return cmd


# The part of a run id that names its mode (see _auto_name)
MODE_TAGS = {"iterative": "iter", "sample_efficient": "sampleeff", "one_shot": "oneshot"}

# A run folder in the trash: <run id>__<UTC yyyymmdd-hhmmss>[-n]
TRASH_NAME_RE = re.compile(r"^(?P<run_id>[A-Za-z0-9][A-Za-z0-9._-]{0,63})__\d{8}-\d{6}(?:-\d{1,3})?$")
_MOVE_RETRY_S = 2.0


def _move_dir(src: Path, dst: Path) -> None:
    """Rename a run folder. On Windows a rename fails while any file inside is open (the live
    stream reading it, a virus scanner), so ride out a short hold before giving up."""
    deadline = time.monotonic() + _MOVE_RETRY_S
    delay = 0.02
    while True:
        try:
            src.rename(dst)
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 0.25)


def _slug(model: str | None) -> str:
    if not model:
        return "auto"
    last = model.replace("\\", "/").rstrip("/").split("/")[-1].lower()
    slug = re.sub(r"[^a-z0-9]+", "_", last).strip("_")[:40].strip("_")
    return slug or "model"


MAX_NAME_LEN = 64  # what NAME_RE allows


def _auto_name(model: str | None, entry: dict[str, Any], n: int) -> str:
    """``<model>[_<class>]_<mode>[_blank]_<nn>``: Open and starter go unsaid. The model part gives way
    when the whole would be too long, because the rest is what tells the runs of a grid apart."""
    cls = entry["construction_class"]
    rest = (
        (f"_{cls}" if cls not in (None, "open") else "")
        + f"_{MODE_TAGS[entry['mode']]}"
        + ("_blank" if entry["starting_design"] == "blank" else "")
        + f"_{n:02d}"
    )
    return _slug(model)[: MAX_NAME_LEN - len(rest)].rstrip("_") + rest


GRID_KEYS = ("construction_class", "mode", "starting_design")


def _grid_entries(body: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    """The class, mode and start combinations a request asks for, and whether it gave them as a `grid`.
    Without one it is the single combination of its top-level fields; a class it does not name is None."""
    grid = body.get("grid")
    if grid is None:
        mode = body.get("mode", "iterative")
        if mode not in MODE_TAGS:
            raise ApiError(400, "'mode' must be 'iterative', 'sample_efficient' or 'one_shot'")
        starting_design = body.get("starting_design", "starter")
        if starting_design not in ("starter", "blank"):
            raise ApiError(400, "'starting_design' must be 'starter' or 'blank'")
        cls = body.get("construction_class")
        if cls is not None and (not isinstance(cls, str) or not cls):
            raise ApiError(400, "'construction_class' must be a string")
        return [{"construction_class": cls, "mode": mode, "starting_design": starting_design}], False

    both = [k for k in GRID_KEYS if body.get(k) is not None]
    if both:
        raise ApiError(400, f"'grid' cannot be combined with '{both[0]}'")
    if not isinstance(grid, list) or not grid:
        raise ApiError(400, "'grid' must be a non-empty list")
    entries: list[dict[str, Any]] = []
    for i, e in enumerate(grid, 1):
        if not isinstance(e, dict) or set(e) != set(GRID_KEYS) or not all(isinstance(v, str) and v for v in e.values()):
            raise ApiError(400, f"grid entry {i} must have exactly the text fields {', '.join(GRID_KEYS)}")
        if e in entries:
            raise ApiError(400, f"{_entry_label(i, e)} is listed twice")
        entries.append({k: e[k] for k in GRID_KEYS})
    return entries, True


def _entry_label(i: int, entry: dict[str, Any]) -> str:
    return f"grid entry {i} ({', '.join(entry[k] for k in GRID_KEYS)})"


def _num(body: dict[str, Any], key: str, default: Any, lo: float, hi: float, *, integer: bool) -> Any:
    v = body.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (integer and isinstance(v, float) and not v.is_integer()):
        raise ApiError(400, f"'{key}' must be {'an integer' if integer else 'a number'}")
    if not (lo <= v <= hi):
        raise ApiError(400, f"'{key}' must be between {lo:g} and {hi:g}")
    return int(v) if integer else float(v)


def _tail(path: Path, n: int = 20) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-n:])


class RunLauncher:
    def __init__(
        self,
        runs_dir: Path,
        endpoints: EndpointStore,
        command_factory: CommandFactory | None = None,
        interval: float = 1.0,
    ) -> None:
        self.runs_dir = Path(runs_dir)
        self.endpoints = endpoints
        self.command_factory = command_factory or default_command
        self.interval = interval
        self.index = RunIndex(self.runs_dir)
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._watchers: dict[str, threading.Thread] = {}

    def list_runs(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """All runs in display order plus the queue. Scans the runs dir only when the scheduler has not just done so."""
        scheduled = self._thread is not None and self._thread.is_alive()
        return self.index.get(_LIST_MAX_AGE_S if scheduled else 0.0)

    # -- run creation -------------------------------------------------------

    def create_runs(self, body: Any) -> list[str]:
        if not isinstance(body, dict):
            raise ApiError(400, "Body must be a JSON object")
        from gliderbench.config import PYTHON_SANDBOXES, ConfigError, resolve_run_config

        entries, from_grid = _grid_entries(body)
        design_version = body.get("design_version", 2)
        budget = body.get("budget")
        if budget is not None:
            budget = _num(body, "budget", None, 0, 200, integer=True)
        # Settings with no field in the form, sent only by Run again from a run that had them.
        # Each is stored only when given, so other runs keep the worker's defaults.
        inherited: dict[str, Any] = {}
        for key in ("track", "split", "python_sandbox"):
            v = body.get(key)
            if v is None:
                continue
            if not isinstance(v, str) or not v:
                raise ApiError(400, f"'{key}' must be a string")
            inherited[key] = v
        if body.get("noisy_sensors") is not None:
            if not isinstance(body["noisy_sensors"], bool):
                raise ApiError(400, "'noisy_sensors' must be a boolean")
            inherited["noisy_sensors"] = body["noisy_sensors"]
        if "python_sandbox" in inherited and inherited["python_sandbox"] not in PYTHON_SANDBOXES:
            raise ApiError(400, f"'python_sandbox' must be one of {', '.join(PYTHON_SANDBOXES)}")
        # The same check every other entry point uses: a mode and a budget that contradict each
        # other (one_shot with flights, iterative with none) are refused before a run is queued.
        # A grid has one budget for all its entries, which its one-shot entries have no use for.
        for i, entry in enumerate(entries, 1):
            entry["budget"] = 0 if from_grid and entry["mode"] == "one_shot" else budget
            try:
                resolve_run_config(
                    mode=entry["mode"],
                    flight_budget=entry["budget"],
                    starting_design=entry["starting_design"],
                    design_version=design_version,
                    track=inherited.get("track", "standard"),
                    split=inherited.get("split", "val"),
                    noisy_sensors=inherited.get("noisy_sensors", False),
                    construction_class=entry["construction_class"] or "open",
                )
            except ConfigError as exc:
                raise ApiError(400, f"{_entry_label(i, entry)}: {exc}" if from_grid else str(exc)) from None
        copied_from = body.get("copied_from")
        if copied_from is not None and (
            not isinstance(copied_from, str) or not NAME_RE.match(copied_from) or not is_run_dir_name(copied_from)
        ):
            raise ApiError(400, "'copied_from' must be a run id")
        max_turns = _num(body, "max_turns", 100, 1, 500, integer=True)
        temperature = _num(body, "temperature", 0.6, 0, 2, integer=False)
        max_tokens = _num(body, "max_tokens", 4096, 256, 65536, integer=True)
        repeats = _num(body, "repeats", 1, 1, 20, integer=True)
        flags = {}
        for key in ("allow_python", "stream"):
            v = body.get(key, True)
            if not isinstance(v, bool):
                raise ApiError(400, f"'{key}' must be a boolean")
            flags[key] = v

        endpoint_name = body.get("endpoint")
        if not isinstance(endpoint_name, str) or not endpoint_name:
            raise ApiError(400, "'endpoint' (profile name) is required")
        profile = self.endpoints.get(endpoint_name)
        if profile is None:
            raise ApiError(400, f"Unknown endpoint '{endpoint_name}'")

        models_in = body.get("models")
        if models_in is None:
            models_in = []
        if not isinstance(models_in, list) or not all(isinstance(m, str) and m.strip() for m in models_in):
            raise ApiError(400, "'models' must be a list of non-empty strings")
        models: list[str | None] = [m.strip() for m in models_in] or [None]

        # How each model is loaded and sampled: `model_config` for every run of this request,
        # `model_configs` ({model id: config}) for one model, which wins over it.
        from gliderbench.model_config import ModelConfigError, normalize_model_config

        try:
            shared_config = normalize_model_config(body.get("model_config"))
            per_model_in = body.get("model_configs")
            if per_model_in is None:
                per_model_in = {}
            if not isinstance(per_model_in, dict):
                raise ApiError(400, "'model_configs' must be an object keyed by model id")
            per_model = {str(k).strip(): normalize_model_config(v) for k, v in per_model_in.items()}
        except ModelConfigError as exc:
            raise ApiError(400, str(exc)) from None
        unknown = sorted(k for k in per_model if k not in models)
        if unknown:
            raise ApiError(400, f"'model_configs' names a model that is not in 'models': {unknown[0]}")

        name = body.get("name")
        total = len(models) * repeats * len(entries)
        if name is not None:
            if total != 1:
                raise ApiError(400, "'name' is only allowed when exactly one run results")
            if not isinstance(name, str) or not NAME_RE.match(name) or not is_run_dir_name(name):
                raise ApiError(400, "'name' must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

        from gliderbench.agent_runner import _normalize_base_url

        base_url = _normalize_base_url(profile["base_url"])
        # One model finishes before the next is loaded, and each repeat goes through the whole grid, so
        # stopping early leaves complete passes over it.
        planned = [(model, entry) for model in models for _ in range(repeats) for entry in entries]
        batch_id = f"batch_{int(time.time())}_{uuid.uuid4().hex[:6]}" if total > 1 else None
        base_time = time.time()

        with self._lock:
            self.runs_dir.mkdir(parents=True, exist_ok=True)
            created: list[str] = []
            try:
                for i, (model, entry) in enumerate(planned):
                    if name is not None:
                        rid = name
                    else:
                        n = 1
                        while (self.runs_dir / _auto_name(model, entry, n)).exists():
                            n += 1
                        rid = _auto_name(model, entry, n)
                    run_dir = self.runs_dir / rid
                    try:
                        run_dir.mkdir()
                    except FileExistsError:
                        raise ApiError(409, f"Run '{rid}' already exists") from None
                    created.append(rid)
                    model_config = per_model.get(model, shared_config) if model is not None else shared_config
                    run_temperature = (model_config.get("sampling") or {}).get("temperature", temperature)
                    cls = entry["construction_class"]
                    run_json = {
                        "run_id": rid,
                        "source": "ui",
                        "batch_id": batch_id,
                        **({"copied_from": copied_from} if copied_from else {}),
                        "queued_at": base_time + i * 0.001,
                        "started_at": None,
                        "pid": None,
                        "params": {
                            "endpoint": endpoint_name,
                            "base_url": base_url,
                            "model": model,
                            "mode": entry["mode"],
                            "starting_design": entry["starting_design"],
                            "design_version": design_version,
                            "benchmark_version": BENCHMARK_VERSION,
                            "budget": entry["budget"],
                            "max_turns": max_turns,
                            "temperature": run_temperature,
                            "max_tokens": max_tokens,
                            "allow_python": flags["allow_python"],
                            "stream": flags["stream"],
                            **inherited,
                            **({"construction_class": cls} if cls is not None else {}),
                            **({"model_config": model_config} if model_config else {}),
                        },
                    }
                    _atomic_write_json(run_dir / "run.json", run_json)
            except Exception:
                for rid in created:  # all-or-nothing
                    shutil.rmtree(self.runs_dir / rid, ignore_errors=True)
                raise
            finally:
                self.index.forget(*created)
        return created

    # -- stop ---------------------------------------------------------------

    def stop_run(self, run_id: str) -> str:
        run_dir = self.runs_dir / run_id
        if not NAME_RE.match(run_id) or not run_dir.is_dir():
            raise ApiError(404, f"Run '{run_id}' not found")
        with self._lock:
            status = derive_status(run_dir)
            if status == "queued":
                extras = [p.name for p in run_dir.iterdir() if p.name != "run.json"]
                if extras:
                    raise ApiError(409, f"Queued run has unexpected files: {', '.join(extras)}")
                shutil.rmtree(run_dir)
                self.index.forget(run_id)
                return "removed"
            if status in BLOCKING_STATUSES:
                (run_dir / "stop_requested").touch()
                return "stopping"
            if status == "interrupted":
                live = _read_json_safe(run_dir / "live_state.json")
                live = live if isinstance(live, dict) else {}
                live.update(
                    {
                        "run_id": run_id,
                        "status": "stopped",
                        "phase": "stopped",
                        "error": "Marked stopped: worker was no longer running",
                        "updated_at": time.time(),
                    }
                )
                _atomic_write_json(run_dir / "live_state.json", live)
                self.index.forget(run_id)
                return "stopped"
            raise ApiError(409, f"Run '{run_id}' is {status} and cannot be stopped")

    # -- delete / restore ---------------------------------------------------

    @staticmethod
    def _ids(body: Any, key: str) -> list[str]:
        if not isinstance(body, dict):
            raise ApiError(400, "Body must be a JSON object")
        ids = body.get(key)
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
            raise ApiError(400, f"'{key}' must be a non-empty list of strings")
        if len(ids) > 1000:
            raise ApiError(400, f"'{key}' lists more than 1000 entries")
        return list(dict.fromkeys(ids))

    def unqueue_runs(self, body: Any) -> dict[str, Any]:
        """Take runs that are still waiting off the queue. Unlike stop_run it never touches a run that
        has started: that one, or one that cannot be removed, is skipped with a reason."""
        run_ids = self._ids(body, "run_ids")
        removed: list[str] = []
        skipped: list[dict[str, str]] = []

        def skip(run_id: str, reason: str) -> None:
            skipped.append({"run_id": run_id, "reason": reason})

        with self._lock:  # held throughout, so the scheduler cannot start one of them halfway
            for run_id in run_ids:
                run_dir = self.runs_dir / run_id
                if not NAME_RE.match(run_id) or not is_run_dir_name(run_id) or not run_dir.is_dir():
                    skip(run_id, "not found")
                    continue
                if derive_status(run_dir) != "queued":
                    skip(run_id, "already started")
                    continue
                if any(p.name != "run.json" for p in run_dir.iterdir()):
                    skip(run_id, "has unexpected files")
                    continue
                # Renamed first, so a run whose file is open stays queued whole instead of losing half its folder.
                gone = self.runs_dir / f"_unqueued_{uuid.uuid4().hex[:12]}"
                try:
                    _move_dir(run_dir, gone)
                except OSError as exc:
                    skip(run_id, "in use by another program" if isinstance(exc, PermissionError) else f"{type(exc).__name__}: {exc}")
                    continue
                shutil.rmtree(gone, ignore_errors=True)
                self.index.forget(run_id)
                removed.append(run_id)
        return {"removed": removed, "skipped": skipped}

    def delete_runs(self, body: Any) -> dict[str, Any]:
        """Move finished and interrupted runs into <runs dir>/_trash. A run that is queued, starting
        or running, or that cannot be moved, is skipped with a reason; the rest still go."""
        run_ids = self._ids(body, "run_ids")
        deleted: list[dict[str, str]] = []
        skipped: list[dict[str, str]] = []
        trash = self.runs_dir / TRASH_DIR
        with self._lock:
            for run_id in run_ids:
                run_dir = self.runs_dir / run_id
                if not NAME_RE.match(run_id) or not is_run_dir_name(run_id) or not run_dir.is_dir():
                    skipped.append({"run_id": run_id, "reason": "not found"})
                    continue
                status = derive_status(run_dir)
                if status not in CAN_DELETE_STATUSES:
                    why = "stop it first" if status in BLOCKING_STATUSES else "remove it from the queue instead" if status == "queued" else ""
                    skipped.append({"run_id": run_id, "reason": f"{status}{f'; {why}' if why else ''}"})
                    continue
                stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
                trash_id, n = f"{run_id}__{stamp}", 1
                while (trash / trash_id).exists():
                    n += 1
                    trash_id = f"{run_id}__{stamp}-{n}"
                try:
                    trash.mkdir(exist_ok=True)
                    _move_dir(run_dir, trash / trash_id)
                except OSError as exc:
                    reason = "in use by another program" if isinstance(exc, PermissionError) else f"{type(exc).__name__}: {exc}"
                    skipped.append({"run_id": run_id, "reason": reason})
                    continue
                self._watchers.pop(run_id, None)
                self.index.forget(run_id)
                deleted.append({"run_id": run_id, "trash_id": trash_id})
        return {"deleted": deleted, "skipped": skipped}

    def restore_runs(self, body: Any) -> dict[str, Any]:
        """Undo a delete: move trashed runs back under their own id, unless that id was taken since."""
        trash_ids = self._ids(body, "trash_ids")
        restored: list[str] = []
        skipped: list[dict[str, str]] = []
        trash = self.runs_dir / TRASH_DIR
        with self._lock:
            for trash_id in trash_ids:
                m = TRASH_NAME_RE.match(trash_id)
                src = trash / trash_id
                if not m or not is_run_dir_name(m["run_id"]) or not src.is_dir():
                    skipped.append({"trash_id": trash_id, "reason": "not in the trash"})
                    continue
                run_id = m["run_id"]
                dst = self.runs_dir / run_id
                if dst.exists():
                    skipped.append({"trash_id": trash_id, "reason": f"a run called {run_id} exists again"})
                    continue
                try:
                    _move_dir(src, dst)
                except OSError as exc:
                    reason = "in use by another program" if isinstance(exc, PermissionError) else f"{type(exc).__name__}: {exc}"
                    skipped.append({"trash_id": trash_id, "reason": reason})
                    continue
                self.index.forget(run_id)
                restored.append(run_id)
        return {"restored": restored, "skipped": skipped}

    # -- scheduler ----------------------------------------------------------

    def tick(self) -> str | None:
        """Spawn the oldest queued run if nothing is active. Returns the spawned run_id."""
        # Scanned without the lock, so queueing or stopping a run never waits for a slow disk.
        _, queue = self.index.get()
        if queue["active"] or not queue["queued"]:
            return None
        run_id = queue["queued"][0]
        with self._lock:
            # It may have been stopped, or spawned by another tick, since the scan.
            if derive_status(self.runs_dir / run_id) != "queued":
                return None
            try:
                self._spawn(self.runs_dir / run_id)
            finally:
                self.index.forget(run_id)
        return run_id

    def _fail(self, run_dir: Path, error: str) -> None:
        live = _read_json_safe(run_dir / "live_state.json")
        live = live if isinstance(live, dict) else {}
        live.update(
            {"run_id": run_dir.name, "status": "failed", "phase": "failed", "error": error, "updated_at": time.time()}
        )
        _atomic_write_json(run_dir / "live_state.json", live)

    def _spawn(self, run_dir: Path) -> None:
        run_json = read_run_json(run_dir)
        params = run_json.get("params") or {}
        profile = self.endpoints.get(params.get("endpoint")) if params.get("endpoint") else None
        if params.get("endpoint") and profile is None:
            self._fail(run_dir, f"Endpoint profile '{params['endpoint']}' no longer exists")
            return
        api_key = profile["api_key"] if profile else None
        if profile is not None and "cost_config" not in run_json:
            # The endpoint's cost settings as they are now: editing a price later only
            # affects runs that start later.
            run_json["cost_config"] = self.endpoints.frozen_cost_config(params["endpoint"])
            try:
                _atomic_write_json(run_dir / "run.json", run_json)
            except OSError as exc:
                self._fail(run_dir, f"Could not save the run's cost settings: {exc}")
                return

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        if api_key:
            env["OPENAI_API_KEY"] = api_key
        else:
            env.pop("OPENAI_API_KEY", None)

        try:
            cmd = list(self.command_factory(run_dir, run_json))
            if sys.platform == "win32" and cmd and cmd[0] == sys.executable and sys.prefix != sys.base_prefix:
                # In a venv, sys.executable is a redirector that runs the real interpreter inside a
                # kill-on-close job, so the worker would die with the redirector when the server's process
                # tree is torn down. Start the real interpreter and point it at the venv the way the
                # redirector does (__PYVENV_LAUNCHER__), so nothing but the worker holds the worker.
                base = getattr(sys, "_base_executable", None)
                if base and Path(base).is_file() and Path(base) != Path(sys.executable):
                    cmd[0] = base
                    env["__PYVENV_LAUNCHER__"] = sys.executable
            kwargs: dict[str, Any] = {}
            if sys.platform == "win32":
                # Own hidden console, not the server's: the worker survives the server's console closing
                # and does not get its Ctrl+C. CREATE_NO_WINDOW rather than DETACHED_PROCESS, so the
                # console tools the worker runs inherit that hidden console instead of each popping
                # up a window of its own.
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            else:
                kwargs["start_new_session"] = True
            if sys.platform == "win32":
                proc: Any = _spawn_detached_windows(cmd, env, run_dir / "run.log", kwargs["creationflags"])
            else:
                with open(run_dir / "run.log", "ab") as log:
                    proc = subprocess.Popen(
                        cmd, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, close_fds=True, **kwargs
                    )
        except Exception as exc:
            self._fail(run_dir, f"Failed to spawn worker: {type(exc).__name__}: {exc}")
            return

        # Mark as starting so the scheduler never double-spawns (unless the worker already wrote its own).
        if not (run_dir / "live_state.json").exists():
            now = time.time()
            _atomic_write_json(
                run_dir / "live_state.json",
                {
                    "run_id": run_dir.name,
                    "model": params.get("model"),
                    "base_url": params.get("base_url"),
                    "mode": params.get("mode"),
                    "status": "starting",
                    "phase": "starting",
                    "error": None,
                    "pid": proc.pid,
                    "updated_at": now,
                },
            )
        t = threading.Thread(target=self._watch, args=(run_dir, proc), name=f"watch-{run_dir.name}", daemon=True)
        self._watchers[run_dir.name] = t
        t.start()

    def _watch(self, run_dir: Path, proc: Any) -> None:
        code = proc.wait()
        if code is None:
            # No handle on the worker (Windows: it exited before we could open one, or opening was refused).
            # Don't guess; a dead worker without a final status shows as interrupted once its heartbeat ages.
            return
        with self._lock:
            live = _read_json_safe(run_dir / "live_state.json")
            if isinstance(live, dict) and live.get("status") in TERMINAL_STATUSES:
                return
            tail = _tail(run_dir / "run.log", 20)
            error = tail or f"Worker exited with code {code} without writing a final status"
            if not run_dir.exists():
                return
            self._fail(run_dir, error)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                pass
            self._stop.wait(self.interval)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="mc-scheduler", daemon=True)
        self._thread.start()

    def shutdown(self) -> None:
        """Stop the scheduler thread. Workers keep running: runs are independent."""
        self._stop.set()
        t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=5)
