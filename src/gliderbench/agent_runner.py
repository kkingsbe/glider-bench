"""OpenAI-compatible LLM agent runner for GliderBench workspaces.

Connects to any OpenAI-compatible Chat Completions endpoint (e.g., Unsloth Studio,
vLLM, llama.cpp, OpenAI, OpenRouter), provisions a clean sandboxed `soarsim`
workspace with zero benchmark/eval terminology, runs a tool-calling engineering
loop, and evaluates the submitted glider across the held-out wind seeds.

Trust boundary: the agent's tools can read and write files in its workspace, run the
evaluator's own `soarsim` CLI with checked arguments, and run Python in a sandbox that has
neither this package nor the simulator (see `gliderbench.sandbox`). The flight ledger, the
per-flight records and the frozen submission live outside the workspace.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from gliderbench.cost import (
    CUT_OFF as USAGE_CUT_OFF,
    FAILED as USAGE_FAILED,
    MISSING as USAGE_MISSING,
    REPORTED as USAGE_REPORTED,
    CallRecord,
    describe_cost,
    normalize_usage,
    resolve_rates,
    summarize_cost,
)
from gliderbench.config import (
    BENCHMARK_VERSION,
    EFFICIENCY_CHECKPOINTS,
    RunConfig,
    evaluation_fingerprint,
    resolve_run_config,
    run_fingerprint,
    simulator_fingerprint,
)
from gliderbench.model_config import (
    apply_model_config,
    has_load_settings,
    normalize_model_config,
    sampling_payload,
)
from gliderbench.model_config import summarize as summarize_model_config
from gliderbench.sandbox import (
    DENIAL_MARKER,
    resolve_backend,
    run_agent_python,
    trusted_soarsim_env,
)
from gliderbench.scoring import (
    EvalScorecard,
    evaluate_design,
    save_scorecard_json,
    save_scorecard_markdown,
)
from gliderbench.seeds import SplitType, TrackType, get_eval_seeds
from gliderbench.telemetry import MAX_PAGE_ROWS, query_telemetry
from gliderbench.workspace import ModeType, ProvisionedWorkspace, provision_workspace
from soarsim import schema_docs
from soarsim.schema import STATION_FRAME
from soarsim.cli import TELEMETRY_COLUMNS, design_digest


SYSTEM_PROMPT = """You are an aerospace design engineer helping design a high-performance hand-launched glider.

You have access to tools in your local engineering workspace:
- `list_files`: inspect files in your workspace directory.
- `read_file`: read files in your workspace (`README.md`, `design.yaml`, flight logs, etc.).
- `write_file`: create or update files in your workspace (such as `design.yaml`).
- `run_soarsim`: run `soarsim` subcommands (`validate`, `fly`, `submit`).
- `query_telemetry`: read selected columns and times from an existing flight log without spending a flight credit.
- `run_python`: run short Python scripts inside the workspace (e.g., with `csv`, `json`, `math`, `numpy`) to analyze flight-logger `telemetry.csv` and `events.json` files or run hand calculations.

Work methodically like a practicing aerodynamicist:
1. Use the complete design schema in the task prompt. Read `README.md` for coordinate frames, materials and the throw-speed curve. Inspect `design.yaml` if present, or create it from the schema.
2. Validate your geometry and mass/CG/inertia properties with `run_soarsim` (`validate`).
3. If test flights are available, use them intentionally across multiple wind profiles (`calm`, `light_breeze`, `crosswind`, `gusty`). Inspect the logs with `query_telemetry`, diagnose pitch trim, lateral/dihedral stability and structural stress ratios, and iterate.
4. When your design is ready, run `run_soarsim` with `command="submit"` and `args=["design.yaml"]` to finalize your entry."""


_PYTHON_TOOL_LINE = "- `run_python`: run short Python scripts inside the workspace (e.g., with `csv`, `json`, `math`, `numpy`) to analyze flight-logger `telemetry.csv` and `events.json` files or run hand calculations.\n"


def build_system_prompt(*, allow_python: bool = True) -> str:
    """The system prompt for a run. Without the Python tool it must not advertise one."""
    if allow_python:
        return SYSTEM_PROMPT
    text = SYSTEM_PROMPT.replace(_PYTHON_TOOL_LINE, "")
    assert "run_python" not in text
    return text


def tool_schemas(*, allow_python: bool = True) -> list[dict[str, Any]]:
    """The tools a run advertises, which are also the only ones it will execute."""
    if allow_python:
        return list(TOOL_SCHEMAS)
    return [t for t in TOOL_SCHEMAS if t["function"]["name"] != "run_python"]


def prompt_fingerprint(
    *,
    allow_python: bool,
    task_prompt: str,
    readme_text: str,
    schema_text: str = "",
    starter_text: str = "",
) -> str:
    """Hash of everything the agent is told: system prompt, tool schemas, task prompt, README, schema, starter."""
    h = hashlib.sha256()
    for part in (
        build_system_prompt(allow_python=allow_python),
        json.dumps(tool_schemas(allow_python=allow_python), sort_keys=True),
        task_prompt,
        readme_text,
        schema_text,
        starter_text,
    ):
        h.update(part.replace("\r\n", "\n").encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:16]


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files and subdirectories inside a relative path in your workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative directory path within workspace (default '.').",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read lines from a text file in your workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path within workspace."},
                    "start_line": {"type": "integer", "description": "1-based start line (default 1)."},
                    "max_lines": {"type": "integer", "description": "Maximum lines to return. Defaults to the entire generated DESIGN_SCHEMA.md or 200 lines for other files."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a text file in your workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path within workspace."},
                    "content": {"type": "string", "description": "Full text content to write."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_soarsim",
            "description": "Run a `soarsim` CLI command (`validate`, `fly`, or `submit`) in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "enum": ["validate", "fly", "submit"],
                        "description": "Subcommand to run.",
                    },
                    "args": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Arguments for the subcommand, e.g. ['design.yaml'] or ['design.yaml', '--wind', 'crosswind', '--out', 'runs/r1'].",
                    },
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_telemetry",
            "description": "Read raw CSV samples from a flight. Always includes t. Repeat with offset=next_offset if the page header gives one.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Workspace flight directory or telemetry.csv path."},
                    "columns": {
                        "type": "array",
                        "items": {"type": "string", "enum": list(TELEMETRY_COLUMNS)},
                        "minItems": 1,
                        "description": "Channels to return in order (default all).",
                    },
                    "start_s": {"type": "number", "minimum": 0, "description": "First time in seconds, inclusive."},
                    "end_s": {"type": "number", "minimum": 0, "description": "Last time in seconds, inclusive."},
                    "stride": {"type": "integer", "minimum": 1, "description": "Every Nth sample from the first in range, plus the last (default 1)."},
                    "offset": {"type": "integer", "minimum": 0, "description": "Number of sampled rows to skip (default 0)."},
                    "limit": {"type": "integer", "minimum": 1, "maximum": MAX_PAGE_ROWS, "description": "Maximum rows this page, subject to the output size limit."},
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Execute a short Python script inside the workspace (e.g. to analyze telemetry.csv or compute aero/CG numbers). Timeout 20s.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "Python source code to run."},
                },
                "required": ["code"],
            },
        },
    },
]


@dataclass
class AgentRunResult:
    """Summary of an end-to-end LLM agent session and outer 20-seed evaluation."""

    model: str
    base_url: str
    mode: ModeType
    flight_budget: int
    flights_used: int
    turns_used: int
    submitted: bool
    elapsed_s: float
    workspace_dir: str
    eval_dir: str
    transcript_path: str
    scorecard: dict[str, Any]
    # The resolved experimental conditions (see gliderbench.config.RunConfig.conditions).
    conditions: dict[str, Any] = field(default_factory=dict)
    # What was scored: {"kind": "explicit" | "recovered" | "none", "reason", "design_sha256", ...}.
    # "explicit" means the agent ran `soarsim submit`; "recovered" means it never did and the
    # design left in the workspace was scored instead.
    submission: dict[str, Any] = field(default_factory=dict)
    # Hashes of the run configuration, the simulator, the seed set and the prompts.
    fingerprints: dict[str, Any] = field(default_factory=dict)
    # Sandbox backend, refused access attempts, ledger tampering, rejected tool calls.
    integrity: dict[str, Any] = field(default_factory=dict)
    # Held-out score of the design held after 1, 5, 10 and 20 test flights.
    efficiency: list[dict[str, Any]] = field(default_factory=list)
    # What the run cost (see gliderbench.cost.summarize_cost): $, tokens, LLM seconds, rates used.
    cost: dict[str, Any] = field(default_factory=dict)


def _normalize_base_url(base_url: str) -> str:
    url = base_url.strip().rstrip("/")
    if not url.endswith("/v1"):
        url = f"{url}/v1"
    return url


# How long a write waits for other processes to let go of the file. Windows refuses to replace a
# file that another process has open, and Mission Control (every instance watching the runs
# directory) and virus scanners open transcript.json as soon as it changes. A required write
# waits long enough to outlast them; a best-effort one (live state, rewritten constantly) does not.
_WRITE_RETRY_S = 30.0
_BEST_EFFORT_RETRY_S = 0.5


def _atomic_write_json(path: Path, data: Any, *, best_effort: bool = False) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    payload = json.dumps(data, indent=2)
    deadline = time.monotonic() + (_BEST_EFFORT_RETRY_S if best_effort else _WRITE_RETRY_S)
    written = False
    delay = 0.015
    while True:
        try:
            if not written:
                tmp.write_text(payload, encoding="utf-8")
                written = True
            tmp.replace(path)
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                if best_effort:
                    return
                raise
            time.sleep(delay)
            delay = min(delay * 2, 0.25)


def _http_chat_completion_stream(
    url: str,
    *,
    api_key: str | None = None,
    payload: dict[str, Any],
    on_update: Any = None,
    timeout: float = 300.0,
    include_usage: bool = True,
    info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Stream OpenAI-compatible chat completions via SSE, assembling content, reasoning_content, and tool_calls.

    ``include_usage`` asks the server for token usage (``stream_options.include_usage``). Usage
    can arrive on a final chunk with no choices (OpenAI, llama.cpp, vLLM) or on the last choice
    chunk (DeepSeek); the last non-null ``usage`` seen wins. ``info``, when given, is filled as
    the stream goes: ``usage`` (the raw object, or None) and ``chunks`` (data chunks received),
    so a caller can tell a call that was cut off from one that never started.
    """
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    stream_payload = dict(payload)
    stream_payload["stream"] = True
    if include_usage:
        stream_payload["stream_options"] = {"include_usage": True}
    data = json.dumps(stream_payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    if info is None:
        info = {}
    info.setdefault("usage", None)
    info.setdefault("chunks", 0)

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "text/event-stream" not in ctype:
                raw = json.loads(resp.read().decode("utf-8"))
                info["chunks"] += 1
                if isinstance(raw.get("usage"), dict):
                    info["usage"] = raw["usage"]
                choice0 = raw["choices"][0]
                msg_raw = dict(choice0["message"])
                if choice0.get("finish_reason"):
                    msg_raw["_finish_reason"] = choice0["finish_reason"]
                return msg_raw

            content_parts: list[str] = []
            reasoning_parts: list[str] = []
            tc_accum: dict[int, dict[str, Any]] = {}
            finish_reason: str | None = None
            last_flush = time.perf_counter()

            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line or not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    break
                try:
                    chunk = json.loads(body)
                except json.JSONDecodeError:
                    continue
                if not isinstance(chunk, dict):
                    continue
                info["chunks"] += 1
                if isinstance(chunk.get("usage"), dict):
                    info["usage"] = chunk["usage"]
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                if choices[0].get("finish_reason"):
                    finish_reason = str(choices[0]["finish_reason"])
                delta = choices[0].get("delta") or {}

                rc = delta.get("reasoning_content") or delta.get("reasoning")
                if rc:
                    reasoning_parts.append(str(rc))
                ct = delta.get("content")
                if ct:
                    content_parts.append(str(ct))

                for tc in delta.get("tool_calls") or []:
                    idx = int(tc.get("index", 0))
                    slot = tc_accum.setdefault(
                        idx,
                        {
                            "id": "",
                            "type": "function",
                            "function": {"name": "", "arguments": ""},
                        },
                    )
                    if tc.get("id"):
                        slot["id"] = str(tc["id"])
                    if tc.get("type"):
                        slot["type"] = str(tc["type"])
                    fn = tc.get("function") or {}
                    if fn.get("name"):
                        slot["function"]["name"] += str(fn["name"])
                    if fn.get("arguments"):
                        slot["function"]["arguments"] += str(fn["arguments"])

                now = time.perf_counter()
                if on_update is not None and (now - last_flush) >= 0.15:
                    on_update("".join(reasoning_parts), "".join(content_parts), len(tc_accum))
                    last_flush = now

            if on_update is not None:
                on_update("".join(reasoning_parts), "".join(content_parts), len(tc_accum))

            msg: dict[str, Any] = {"role": "assistant", "content": "".join(content_parts)}
            reasoning_full = "".join(reasoning_parts)
            if reasoning_full:
                msg["reasoning_content"] = reasoning_full
            if tc_accum:
                ordered_tcs = [tc_accum[i] for i in sorted(tc_accum)]
                for i, tc in enumerate(ordered_tcs):
                    if not tc["id"]:
                        tc["id"] = f"call_stream_{i}"
                msg["tool_calls"] = ordered_tcs
            if finish_reason:
                msg["_finish_reason"] = finish_reason
            return msg
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {body[:1000]}") from exc


def _http_json(
    url: str,
    *,
    api_key: str | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 300.0,
) -> dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {body[:1000]}") from exc


def detect_loaded_model(base_url: str, api_key: str | None = None) -> str:
    """Query `/v1/models` and return the first loaded model ID (or first model ID)."""
    root = _normalize_base_url(base_url)
    res = _http_json(f"{root}/models", api_key=api_key, timeout=15.0)
    models = res.get("data", [])
    if not models:
        raise RuntimeError(f"No models returned by {root}/models")
    for m in models:
        if m.get("loaded") is True or (isinstance(m.get("status"), dict) and m["status"].get("value") == "loaded"):
            return str(m["id"])
    return str(models[0]["id"])


def _safe_resolve(workspace_dir: Path, rel_path: str) -> Path:
    ws = workspace_dir.resolve()
    target = (ws / rel_path).resolve()
    try:
        target.relative_to(ws)
    except ValueError as exc:
        raise ValueError(f"Path '{rel_path}' escapes workspace directory.") from exc
    return target


def _truncate(text: str, max_chars: int = 8000) -> str:
    if len(text) <= max_chars:
        return text
    half = max_chars // 2
    return text[:half] + f"\n... [truncated {len(text) - max_chars} chars] ...\n" + text[-half:]


class _LedgerGuard:
    """Keeps the flight ledger trustworthy.

    The ledger is written only by the evaluator's own `soarsim` subprocess. The guard remembers
    its bytes after each of those calls and checks them before the next one: anything else that
    changed the file in between is undone and counted.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self._good = path.read_bytes()
        self.tamper_events = 0

    def verify(self) -> None:
        try:
            current: bytes | None = self.path.read_bytes()
        except OSError:
            current = None
        if current != self._good:
            self.tamper_events += 1
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_bytes(self._good)

    def commit(self) -> None:
        try:
            self._good = self.path.read_bytes()
        except OSError:
            pass

    def read(self) -> dict[str, Any]:
        self.verify()
        return json.loads(self._good.decode("utf-8"))


@dataclass
class _ToolContext:
    """What tool execution needs besides the workspace."""

    config: RunConfig
    python_backend: str | None
    guard: _LedgerGuard
    sandbox_denials: int = 0
    rejected_tool_calls: int = 0


_SOARSIM_OPTIONS: dict[str, dict[str, str]] = {
    # subcommand -> {flag: canonical flag}; every listed flag takes one value.
    "validate": {},
    "fly": {"--wind": "--wind", "-w": "--wind", "--out": "--out", "-o": "--out"},
    "submit": {},
}


def _build_soarsim_args(subcmd: str, raw_args: list[str], ws_dir: Path) -> list[str]:
    """Check agent-supplied `soarsim` arguments and return the list to run.

    Only the documented options are accepted, and every path, whether positional or the value
    of ``--out`` in either the ``--out DIR`` or ``--out=DIR`` form, must stay inside the
    workspace. Raises ValueError with a message for the agent otherwise.
    """
    options = _SOARSIM_OPTIONS[subcmd]
    if raw_args == ["--help"] or raw_args == ["-h"]:
        return ["--help"]
    positional: list[str] = []
    values: dict[str, str] = {}
    i = 0
    while i < len(raw_args):
        tok = raw_args[i]
        if tok.startswith("-") and tok not in ("-",):
            flag, eq, inline = tok.partition("=")
            if flag not in options:
                supported = ", ".join(sorted({f"{v} <value>" for v in options.values()})) or "none"
                raise ValueError(f"unsupported option '{flag}' for `soarsim {subcmd}` (supported options: {supported}).")
            if eq:
                value = inline
            else:
                i += 1
                if i >= len(raw_args):
                    raise ValueError(f"option '{flag}' needs a value.")
                value = raw_args[i]
            values[options[flag]] = value
        else:
            positional.append(tok)
        i += 1
    if len(positional) > 1:
        raise ValueError(f"`soarsim {subcmd}` takes one design file, got {len(positional)}: {positional}.")
    design_rel = positional[0] if positional else "design.yaml"
    _safe_resolve(ws_dir, design_rel)
    out: list[str] = [design_rel]
    if "--wind" in values:
        out += ["--wind", values["--wind"]]
    if subcmd == "fly":
        directory = _safe_resolve(ws_dir, values.get("--out", "runs/run_01"))
        for filename in ("design.yaml", "telemetry.csv", "events.json"):
            _safe_resolve(ws_dir, str(directory / filename))
    if "--out" in values:
        out += ["--out", values["--out"]]
    return out


def _execute_tool(
    name: str,
    arguments: dict[str, Any],
    workspace: ProvisionedWorkspace,
    ctx: _ToolContext,
) -> str:
    ws_dir = workspace.workspace_dir
    try:
        if name == "list_files":
            rel = str(arguments.get("path", ".") or ".")
            target = _safe_resolve(ws_dir, rel)
            if not target.exists():
                return f"Error: directory '{rel}' does not exist."
            if not target.is_dir():
                return f"Error: '{rel}' is not a directory."
            items = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            lines = [f"{p.name}{'/' if p.is_dir() else f' ({p.stat().st_size} B)'}" for p in items]
            return "\n".join(lines) if lines else "(empty directory)"

        if name == "read_file":
            rel = str(arguments["path"])
            target = _safe_resolve(ws_dir, rel)
            if not target.exists() or not target.is_file():
                return f"Error: file '{rel}' not found."
            start = max(1, int(arguments.get("start_line", 1)))
            content = target.read_text(encoding="utf-8", errors="replace")
            # The workspace is writable. Only the simulator's own reference may bypass
            # the line and character caps, even if an agent replaces DESIGN_SCHEMA.md.
            is_schema = target == workspace.schema_path and content == schema_docs.schema_markdown(workspace.design_version)
            all_lines = content.splitlines(keepends=is_schema)
            if is_schema:
                max_lines = max(1, int(arguments.get("max_lines", len(all_lines))))
            else:
                max_lines = max(1, min(500, int(arguments.get("max_lines", 200))))
            chunk = all_lines[start - 1 : start - 1 + max_lines]
            header = f"# {rel} (lines {start}-{start + len(chunk) - 1} of {len(all_lines)})\n"
            if is_schema:
                return header + "".join(chunk)
            return _truncate(header + "\n".join(chunk))

        if name == "query_telemetry":
            options = dict(arguments)
            try:
                target = _safe_resolve(ws_dir, options.pop("path"))
                if target.is_dir():
                    target = _safe_resolve(ws_dir, str(target / "telemetry.csv"))
                return query_telemetry(target, **options)
            except (KeyError, TypeError, ValueError, OSError) as exc:
                ctx.rejected_tool_calls += 1
                return _truncate(f"Error: {exc}")

        if name == "write_file":
            rel = str(arguments["path"])
            content = str(arguments["content"])
            target = _safe_resolve(ws_dir, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return f"Wrote {len(content)} bytes to {rel}."

        if name == "run_soarsim":
            subcmd = str(arguments["command"])
            if subcmd not in _SOARSIM_OPTIONS:
                return f"Error: unsupported soarsim subcommand '{subcmd}'."
            try:
                safe_args = _build_soarsim_args(subcmd, [str(a) for a in (arguments.get("args") or [])], ws_dir)
            except ValueError as exc:
                ctx.rejected_tool_calls += 1
                return f"Error: {exc}"
            # -P and PYTHONSAFEPATH keep the workspace (the working directory) off the import
            # path, so nothing the agent writes there can stand in for the real CLI.
            cmd = [sys.executable, "-P", "-m", "soarsim.cli", subcmd, *safe_args]
            ctx.guard.verify()
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=str(ws_dir),
                    env=trusted_soarsim_env(workspace.ledger_path),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=120,
                )
            finally:
                ctx.guard.commit()
            out = (proc.stdout or "") + (("\nSTDERR:\n" + proc.stderr) if proc.stderr else "")
            return _truncate(f"exit_code={proc.returncode}\n{out.strip()}")

        if name == "run_python" and ctx.config.allow_python and ctx.python_backend is not None:
            code = str(arguments["code"])
            res = run_agent_python(code, ws_dir, backend=ctx.python_backend, timeout=20.0)
            ctx.sandbox_denials += res.denials
            if res.timed_out:
                return "Error: tool 'run_python' timed out."
            # The denial log lines are for the evaluator; the agent already gets the exception.
            stderr = "\n".join(ln for ln in res.stderr.splitlines() if not ln.startswith(DENIAL_MARKER))
            out = res.stdout + (("\nSTDERR:\n" + stderr) if stderr.strip() else "")
            return _truncate(f"exit_code={res.returncode}\n{out.strip()}")

        # A tool that was not advertised for this run is never executed, whatever the model sends.
        ctx.rejected_tool_calls += 1
        return f"Error: unknown tool '{name}'."
    except subprocess.TimeoutExpired:
        return f"Error: tool '{name}' timed out."
    except Exception as exc:
        return f"Error in {name}: {exc}"


def _read_ledger(workspace: ProvisionedWorkspace) -> dict[str, Any]:
    return json.loads(workspace.ledger_path.read_text(encoding="utf-8"))


def _submission_dir(ws: ProvisionedWorkspace) -> Path:
    return ws.ledger_path.parent / f"{ws.ledger_path.stem}_submission"


def _flight_design_paths(ws: ProvisionedWorkspace, ledger: dict[str, Any]) -> list[Path | None]:
    """The recorded airframe of each test flight, in flight order (None where none was kept)."""
    out: list[Path | None] = []
    for entry in ledger.get("runs") or []:
        rel = entry.get("record_dir") if isinstance(entry, dict) else None
        path = (ws.ledger_path.parent / rel / "design.yaml") if rel else None
        out.append(path if path is not None and path.exists() else None)
    return out


def _resolve_submission(
    ws: ProvisionedWorkspace,
    guard: _LedgerGuard,
    ledger: dict[str, Any],
    *,
    turns_used: int,
    stop_reason: str,
) -> dict[str, Any]:
    """Decide what is scored and say how it got there.

    explicit   The agent ran `soarsim submit`. The frozen copy is scored; its digest must still
               match the one recorded at submission time.
    recovered  The agent never submitted. The `design.yaml` it left is copied next to the ledger
               and scored, labelled as a recovery so it is never mistaken for a submission.
    none       No explicit submission and no design file to recover.

    A `submission.json` inside the workspace is never consulted: the agent can write that file.
    """
    sub = ledger.get("submission") if ledger.get("submitted") else None
    if isinstance(sub, dict) and sub.get("frozen_design"):
        frozen = ws.ledger_path.parent / str(sub["frozen_design"])
        digest = design_digest(frozen.read_bytes()) if frozen.exists() else None
        if digest is None or digest != sub.get("design_sha256"):
            raise RuntimeError(
                f"The frozen submission at {frozen} is missing or does not match its recorded digest; "
                "refusing to score it."
            )
        return {
            "kind": "explicit",
            "reason": "submitted",
            "design_sha256": digest,
            "design_path": str(frozen),
            "turn": turns_used,
            "flights_used": int(sub.get("flights_used", ledger.get("flights_used", 0))),
        }

    try:
        data = ws.design_path.read_bytes()
    except OSError:
        return {"kind": "none", "reason": stop_reason, "design_sha256": None, "design_path": None, "turn": turns_used,
                "flights_used": int(ledger.get("flights_used", 0))}
    frozen_dir = _submission_dir(ws)
    frozen_dir.mkdir(parents=True, exist_ok=True)
    frozen = frozen_dir / "design.yaml"
    frozen.write_bytes(data)
    digest = design_digest(data)
    record = {
        "kind": "recovered",
        "reason": stop_reason,
        "design_sha256": digest,
        "frozen_design": str(frozen.relative_to(ws.ledger_path.parent)),
        "flights_used": int(ledger.get("flights_used", 0)),
    }
    ledger = dict(ledger)
    ledger["submission"] = record
    guard.verify()
    ws.ledger_path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
    guard.commit()
    return {
        "kind": "recovered",
        "reason": stop_reason,
        "design_sha256": digest,
        "design_path": str(frozen),
        "turn": turns_used,
        "flights_used": record["flights_used"],
    }


class _StopRequested(Exception):
    """Raised inside the run loop when a stop was requested (stop_requested file)."""


FORCE_STOP_AFTER_S = 10.0
HEARTBEAT_INTERVAL_S = 2.0


def _error_text(exc: BaseException) -> str:
    tb_lines = [ln for ln in traceback.format_exception(type(exc), exc, exc.__traceback__) if ln.strip()]
    tail = "".join(tb_lines[-3:]).strip().splitlines()[-6:]
    return f"{type(exc).__name__}: {exc}\n" + "\n".join(tail)


def run_openai_agent(
    *,
    base_url: str,
    api_key: str | None = None,
    model: str | None = None,
    out_dir: str | Path = "agent_runs/run",
    mode: ModeType = "iterative",
    flight_budget: int | None = None,
    track: TrackType = "standard",
    split: SplitType = "val",
    noisy_sensors: bool = False,
    allowed_construction: str | None = None,
    starting_design: str = "starter",
    design_version: int = 2,
    max_turns: int = 100,
    temperature: float = 0.6,
    max_tokens: int = 4096,
    allow_python: bool = True,
    stream: bool = True,
    verbose: bool = True,
    python_sandbox: str = "auto",
    efficiency: bool = True,
    model_config: dict[str, Any] | None = None,
    cost_config: dict[str, Any] | None = None,
) -> AgentRunResult:
    """Provision a sandboxed workspace, run an OpenAI-compatible agent, and score on held-out seeds.

    ``python_sandbox`` chooses where the agent's ``run_python`` code runs (``auto``, ``docker``
    or ``jail``; see ``gliderbench.sandbox``). ``efficiency`` adds held-out evaluations of the
    designs the agent held after 1, 5, 10 and 20 test flights. ``model_config`` says how the
    model is loaded and sampled (see ``gliderbench.model_config``); ``None`` leaves both to the
    server.

    ``cost_config`` is the endpoint's cost settings frozen for this run (see
    ``gliderbench.cost.freeze_cost_config``). When it is None, a ``cost_config`` already in
    ``run.json`` (Mission Control writes one when it starts the run) is used. The rates are
    resolved for the model once it is known and saved in ``run.json`` as ``cost_rates``.
    """
    t_start = time.perf_counter()
    model_config = normalize_model_config(model_config) if model_config is not None else None
    sampling = (model_config or {}).get("sampling") or {}
    if "temperature" in sampling:  # a model's own temperature wins over the run-wide one
        temperature = float(sampling["temperature"])
    root_url = _normalize_base_url(base_url)
    run_root = Path(out_dir).resolve()
    run_root.mkdir(parents=True, exist_ok=True)
    live_state_path = run_root / "live_state.json"
    transcript_path = run_root / "transcript.json"
    pid = os.getpid()

    # --- run.json (never contains an API key) ---
    run_json_path = run_root / "run.json"
    now = time.time()
    run_meta: dict[str, Any] | None = None
    if run_json_path.exists():
        try:
            loaded = json.loads(run_json_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                run_meta = loaded
        except (OSError, json.JSONDecodeError):
            run_meta = None
    if run_meta is not None:
        run_meta["started_at"] = now
        run_meta["pid"] = pid
    else:
        run_meta = {
            "run_id": run_root.name,
            "source": "cli",
            "batch_id": None,
            "queued_at": now,
            "started_at": now,
            "pid": pid,
            "params": {
                "endpoint": None,
                "base_url": root_url,
                "model": model,
                "mode": mode,
                "budget": flight_budget,
                "max_turns": max_turns,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "allow_python": allow_python,
                "stream": stream,
                "track": track,
                "split": split,
                "noisy_sensors": noisy_sensors,
                "construction_class": allowed_construction or "open",
                "starting_design": starting_design,
                "design_version": design_version,
                "benchmark_version": BENCHMARK_VERSION,
                "python_sandbox": python_sandbox,
                "model_config": model_config,
            },
        }
    if cost_config is not None:
        run_meta["cost_config"] = cost_config
    run_cost_config = run_meta.get("cost_config") if isinstance(run_meta.get("cost_config"), dict) else None
    _atomic_write_json(run_json_path, run_meta)
    usage_path = run_root / "usage.json"
    calls: list[dict[str, Any]] = []

    # --- live state (tolerates a missing ledger before provisioning) ---
    ctx: dict[str, Any] = {"model": model, "ws": None, "last": None, "rates": None, "include_usage": True}
    state_lock = threading.Lock()

    def _write_live_state(
        phase: str,
        turn: int,
        *,
        status: str = "running",
        error: str | None = None,
        reasoning: str = "",
        content: str = "",
        active_tool: str | None = None,
        active_tool_args: str | None = None,
    ) -> None:
        ws_cur = ctx["ws"]
        flights_used, submitted_now = 0, False
        mode_cur, budget_cur, starting_cur = mode, None, starting_design
        if ws_cur is not None:
            mode_cur, budget_cur, starting_cur = ws_cur.mode, ws_cur.flight_budget, ws_cur.starting_design
            try:
                ledger_cur = _read_ledger(ws_cur)  # display only; decisions use the guarded read
                flights_used = int(ledger_cur.get("flights_used", 0))
                submitted_now = bool(ledger_cur.get("submitted", False))
            except (OSError, ValueError):
                pass
        payload = {
            "run_id": run_root.name,
            "model": ctx["model"],
            "base_url": root_url,
            "mode": mode_cur,
            "starting_design": starting_cur,
            "design_version": design_version,
            "benchmark_version": BENCHMARK_VERSION,
            "flight_budget": budget_cur,
            "flights_used": flights_used,
            "submitted": submitted_now,
            "turn": turn,
            "max_turns": max_turns,
            "phase": phase,
            "status": status,
            "error": error,
            "pid": pid,
            "active_tool": active_tool,
            "active_tool_args": active_tool_args,
            "streaming_reasoning": reasoning,
            "streaming_content": content,
            "elapsed_s": round(time.perf_counter() - t_start, 2),
            "cost": summarize_cost(calls, ctx["rates"]),
            "updated_at": time.time(),
        }
        with state_lock:
            ctx["last"] = payload
            _atomic_write_json(live_state_path, payload, best_effort=True)

    # --- heartbeat + stop watcher ---
    stop_event = threading.Event()
    done_event = threading.Event()
    heartbeat_path = run_root / "heartbeat"
    stop_path = run_root / "stop_requested"

    def _heartbeat_loop() -> None:
        stop_seen_at: float | None = None
        while not done_event.is_set():
            try:
                heartbeat_path.write_text(repr(time.time()), encoding="utf-8")
            except OSError:
                pass
            if stop_seen_at is None and stop_path.exists():
                stop_seen_at = time.monotonic()
                stop_event.set()
            if (
                stop_seen_at is not None
                and not done_event.is_set()
                and time.monotonic() - stop_seen_at >= FORCE_STOP_AFTER_S
            ):
                with state_lock:
                    last = dict(ctx["last"] or {})
                    last.update(
                        {
                            "run_id": run_root.name,
                            "base_url": root_url,
                            "pid": pid,
                            "status": "stopped",
                            "phase": "stopped",
                            "error": "Stop forced: worker did not respond within 10 s",
                            "updated_at": time.time(),
                        }
                    )
                    try:
                        _atomic_write_json(live_state_path, last, best_effort=True)
                    finally:
                        os._exit(0)
            done_event.wait(HEARTBEAT_INTERVAL_S if stop_seen_at is None else 0.5)

    threading.Thread(target=_heartbeat_loop, name="gliderbench-heartbeat", daemon=True).start()

    turns_used = 0
    ws: ProvisionedWorkspace | None = None
    messages: list[dict[str, Any]] = []

    def _stopped_result() -> AgentRunResult:
        elapsed = time.perf_counter() - t_start
        ledger_cur: dict[str, Any] = {}
        if ws is not None:
            try:
                ledger_cur = _read_ledger(ws)
            except (OSError, ValueError):
                pass
        if messages:
            _atomic_write_json(transcript_path, messages)
        _write_live_state("stopped", turns_used, status="stopped")
        if verbose:
            print(f"[gliderbench] Stopped after {elapsed:.1f}s.", flush=True)
        return AgentRunResult(
            model=str(ctx["model"] or ""),
            base_url=root_url,
            mode=ws.mode if ws is not None else mode,
            flight_budget=ws.flight_budget if ws is not None else (flight_budget or 0),
            flights_used=int(ledger_cur.get("flights_used", 0)),
            turns_used=turns_used,
            submitted=bool(ledger_cur.get("submitted", False)),
            elapsed_s=round(elapsed, 2),
            workspace_dir=str(run_root / "workspace"),
            eval_dir=str(run_root / "eval"),
            transcript_path=str(transcript_path),
            scorecard={},
            cost=summarize_cost(calls, ctx["rates"]),
        )

    def _check_stop() -> None:
        if stop_event.is_set():
            raise _StopRequested()

    def _llm_call(turn: int, payload: dict[str, Any]) -> dict[str, Any]:
        """One chat completion, timed, with its token usage recorded in ``usage.json``."""
        info: dict[str, Any] = {"usage": None, "chunks": 0}
        started_at = time.time()
        t0 = time.perf_counter()
        try:
            if stream:
                def _on_stream(r_text: str, c_text: str, n_tc: int) -> None:
                    _check_stop()
                    ph = "responding" if (c_text or n_tc > 0) else "thinking"
                    _write_live_state(ph, turn, reasoning=r_text, content=c_text)

                def _send() -> dict[str, Any]:
                    return _http_chat_completion_stream(
                        f"{root_url}/chat/completions",
                        api_key=api_key,
                        payload=payload,
                        on_update=_on_stream,
                        timeout=300.0,
                        include_usage=ctx["include_usage"],
                        info=info,
                    )

                try:
                    msg = _send()
                except RuntimeError as exc:
                    # A server that refuses the stream_options field: ask again without it once,
                    # and stop sending it for the rest of the run (its usage, if any, still counts).
                    if not (ctx["include_usage"] and "HTTP 400" in str(exc) and "stream_options" in str(exc)):
                        raise
                    ctx["include_usage"] = False
                    info.update(usage=None, chunks=0)
                    msg = _send()
            else:
                resp = _http_json(f"{root_url}/chat/completions", api_key=api_key, payload=payload, timeout=300.0)
                info["chunks"] = 1
                info["usage"] = resp.get("usage") if isinstance(resp, dict) else None
                choice0 = resp["choices"][0]
                msg = dict(choice0["message"])
                if choice0.get("finish_reason"):
                    msg["_finish_reason"] = choice0["finish_reason"]
        except BaseException as exc:
            usage = normalize_usage(info.get("usage"))
            if usage is not None:
                source = USAGE_REPORTED
            elif info["chunks"] > 0 or isinstance(exc, (_StopRequested, KeyboardInterrupt)):
                source = USAGE_CUT_OFF  # the provider bills a call it already started
            else:
                source = USAGE_FAILED
            _record_call(CallRecord(turn, started_at, time.perf_counter() - t0, source, usage, type(exc).__name__))
            raise
        usage = normalize_usage(info.get("usage"))
        _record_call(
            CallRecord(turn, started_at, time.perf_counter() - t0, USAGE_REPORTED if usage else USAGE_MISSING, usage)
        )
        return msg

    def _record_call(rec: CallRecord) -> None:
        calls.append(rec.to_dict())
        _atomic_write_json(usage_path, {"rates": ctx["rates"], "calls": calls}, best_effort=True)

    try:
        _write_live_state("starting", 0, status="starting")
        # One place decides whether these settings make sense together. A contradiction (for
        # example one_shot with a flight budget) stops the run here, before any model call.
        cfg = resolve_run_config(
            mode=mode,
            flight_budget=flight_budget,
            track=track,
            split=split,
            noisy_sensors=noisy_sensors,
            construction_class=allowed_construction,
            allow_python=allow_python,
            max_turns=max_turns,
            starting_design=starting_design,
            design_version=design_version,
        )
        # Fails now, not after an hour of agent time, if the private test split is not available.
        eval_fp = evaluation_fingerprint(cfg.track, cfg.split)
        python_backend = resolve_backend(python_sandbox) if cfg.allow_python else None

        resolved_model = model or detect_loaded_model(root_url, api_key=api_key)
        ctx["model"] = resolved_model
        # Rates are fixed now, for the model actually used, and kept with the run.
        ctx["rates"] = resolve_rates(run_cost_config, resolved_model)
        run_meta["cost_rates"] = ctx["rates"]
        _atomic_write_json(run_json_path, run_meta)
        _check_stop()

        if has_load_settings(model_config):
            # Loads the model the way this run asks before the first turn, so every turn of the
            # run is answered by the same configuration (not whatever happened to be loaded).
            _write_live_state("loading_model", 0, status="starting")
            if verbose:
                print(f"[gliderbench] Loading {resolved_model} with: {summarize_model_config(model_config)}", flush=True)
            load_info = apply_model_config(root_url, api_key, resolved_model, model_config or {})
            if verbose:
                ctx_len = load_info.get("context_length")
                # Studio answers "already_loaded" when the model is up with exactly these settings.
                what = "Model was already loaded this way" if load_info.get("status") == "already_loaded" else "Model loaded"
                print(f"[gliderbench] {what}{f' (context {ctx_len})' if ctx_len else ''}", flush=True)
                if load_info.get("memory_warning"):
                    print(f"[gliderbench] Server warning: {load_info['memory_warning']}", flush=True)
            _check_stop()

        ws_dir = run_root / "workspace"
        ledger_dir = run_root / "_ledger"
        eval_dir = run_root / "eval"

        ws = provision_workspace(ws_dir, config=cfg, ledger_dir=ledger_dir, overwrite=True)
        ctx["ws"] = ws
        _write_live_state("starting", 0, status="starting")

        guard = _LedgerGuard(ws.ledger_path)
        tool_ctx = _ToolContext(config=cfg, python_backend=python_backend, guard=guard)
        tools = tool_schemas(allow_python=cfg.allow_python)
        tool_names = ", ".join(f"`{tool['function']['name']}`" for tool in tools)
        prompt_fp = prompt_fingerprint(
            allow_python=cfg.allow_python,
            task_prompt=ws.prompt_text.replace(str(ws.workspace_dir), "<workspace>"),
            readme_text=ws.readme_path.read_text(encoding="utf-8"),
            schema_text=ws.schema_path.read_text(encoding="utf-8"),
            starter_text=(
                ws.design_path.read_text(encoding="utf-8") if ws.design_path.exists() else ""
            ),
        )
        fingerprints = {
            "run": run_fingerprint(
                cfg,
                model=model,
                base_url=root_url,
                temperature=temperature,
                max_tokens=max_tokens,
                prompt_fingerprint=prompt_fp,
                model_config=model_config,
            ),
            "simulator": simulator_fingerprint(),
            "evaluation": eval_fp,
            "prompt": prompt_fp,
        }
        messages.extend(
            [
                {"role": "system", "content": build_system_prompt(allow_python=cfg.allow_python)},
                {"role": "user", "content": ws.prompt_text},
            ]
        )

        if verbose:
            print(f"[gliderbench] Model: {resolved_model} @ {root_url}", flush=True)
            print(f"[gliderbench] Mode: {ws.mode} | Budget: {ws.flight_budget} flights | Max turns: {max_turns}", flush=True)
            print(
                f"[gliderbench] Track: {cfg.track} | Split: {cfg.split} | Class: {cfg.construction_class} | "
                f"Python tool: {python_backend or 'off'}",
                flush=True,
            )
            print(f"[gliderbench] Workspace: {ws.workspace_dir}", flush=True)

        _atomic_write_json(transcript_path, messages)
        submitted = False
        consecutive_no_tool_turns = 0
        _write_live_state("idle", 0, status="running")

        for turn in range(1, max_turns + 1):
            _check_stop()
            turns_used = turn
            payload: dict[str, Any] = {
                "model": resolved_model,
                "messages": messages,
                "tools": tools,
                "tool_choice": "auto",
                "temperature": temperature,
                "max_tokens": max_tokens,
                **sampling_payload(model_config),
            }
            _write_live_state("thinking", turn)
            msg = _llm_call(turn, payload)
            _check_stop()

            finish_reason = msg.get("_finish_reason")
            assistant_entry: dict[str, Any] = {
                "role": "assistant",
                "content": msg.get("content") or "",
            }
            if msg.get("reasoning_content"):
                assistant_entry["reasoning_content"] = msg["reasoning_content"]
            raw_tool_calls = msg.get("tool_calls") or []
            tool_calls: list[dict[str, Any]] = []
            tc_parse_errors: dict[int, str] = {}
            for tc_idx, tc in enumerate(raw_tool_calls):
                tc_copy = dict(tc)
                fn_copy = dict(tc.get("function") or {})
                raw_args = fn_copy.get("arguments", "{}")
                if isinstance(raw_args, str):
                    try:
                        parsed_check = json.loads(raw_args)
                        if not isinstance(parsed_check, dict):
                            raise ValueError("Tool call arguments must be a JSON object.")
                    except (json.JSONDecodeError, ValueError) as exc:
                        # Sanitize invalid/truncated JSON so llama-server / OpenAI-compatible
                        # chat templates don't HTTP-500 when re-serializing history on the next turn.
                        fn_copy["arguments"] = "{}"
                        tc_parse_errors[tc_idx] = str(exc)
                elif isinstance(raw_args, dict):
                    fn_copy["arguments"] = json.dumps(raw_args)
                else:
                    fn_copy["arguments"] = "{}"
                    tc_parse_errors[tc_idx] = "Tool call arguments must be a JSON object."
                tc_copy["function"] = fn_copy
                tool_calls.append(tc_copy)
            if tool_calls:
                assistant_entry["tool_calls"] = tool_calls
            messages.append(assistant_entry)

            # Persist transcript incrementally so progress is never lost
            _atomic_write_json(transcript_path, messages)
            _write_live_state("idle", turn)

            if not tool_calls:
                content_text = (assistant_entry["content"] or "").strip()
                if verbose:
                    preview = content_text.splitlines()[:2]
                    tag = f"empty/no-tool (finish_reason={finish_reason})" if not content_text else "assistant message"
                    print(f"[turn {turn:02d}] {tag}: {' / '.join(preview)[:160]}", flush=True)
                ledger = guard.read()
                submitted = bool(ledger.get("submitted"))
                if submitted:
                    break
                consecutive_no_tool_turns += 1
                if turn < max_turns and consecutive_no_tool_turns <= 3:
                    if not content_text:
                        if finish_reason == "length":
                            nudge = (
                                "Your previous response reached the token limit before producing a tool call. "
                                "Keep your reasoning concise and call a workspace tool directly "
                                f"({tool_names}, etc.) to continue your engineering work."
                            )
                        else:
                            nudge = (
                                "Your previous response contained no visible message or valid tool call. "
                                "Please continue your engineering work by calling a workspace tool "
                                f"({tool_names}, etc.)."
                            )
                    else:
                        used = int(ledger.get("flights_used", 0))
                        remaining = max(0, ws.flight_budget - used)
                        if ws.flight_budget > 0:
                            nudge = (
                                f"You have not submitted a final design yet ({remaining}/{ws.flight_budget} test flights remaining). "
                                f"If you are still iterating, continue calling workspace tools ({tool_names}); "
                                "once you are satisfied with your validated `design.yaml`, finalize it with `run_soarsim` "
                                "(`command='submit'`, `args=['design.yaml']`)."
                            )
                        else:
                            nudge = (
                                "You have not submitted a final design yet. If you are still refining `design.yaml`, "
                                f"continue calling workspace tools ({tool_names}); "
                                "once you are satisfied with your validated design, finalize it with `run_soarsim` "
                                "(`command='submit'`, `args=['design.yaml']`)."
                            )
                    messages.append({"role": "user", "content": nudge})
                    _atomic_write_json(transcript_path, messages)
                    continue
                break

            consecutive_no_tool_turns = 0

            for tc_idx, tc in enumerate(tool_calls):
                _check_stop()
                fn = tc.get("function", {})
                fn_name = str(fn.get("name", ""))
                raw_args = fn.get("arguments", "{}")
                if tc_idx in tc_parse_errors:
                    if verbose:
                        print(f"[turn {turn:02d}] tool -> {fn_name}(<invalid/truncated JSON>)", flush=True)
                    if finish_reason == "length":
                        tool_output = (
                            f"Error: arguments for `{fn_name}` were truncated before valid JSON completed "
                            "(response hit max_tokens). Keep your reasoning concise and retry the tool call "
                            "with complete valid JSON."
                        )
                    else:
                        tool_output = (
                            f"Error: invalid JSON in arguments for `{fn_name}` ({tc_parse_errors[tc_idx]}). "
                            "Please retry with valid JSON arguments."
                        )
                else:
                    try:
                        parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                    except json.JSONDecodeError:
                        parsed_args = {}

                    arg_brief = json.dumps(parsed_args)
                    if len(arg_brief) > 120:
                        arg_brief = arg_brief[:117] + "..."
                    if verbose:
                        print(f"[turn {turn:02d}] tool -> {fn_name}({arg_brief})", flush=True)

                    _write_live_state("tool_running", turn, active_tool=fn_name, active_tool_args=arg_brief)
                    tool_output = _execute_tool(fn_name, parsed_args, ws, tool_ctx)
                if verbose:
                    first_line = tool_output.splitlines()[0] if tool_output else ""
                    print(f"          <- {first_line[:140]}", flush=True)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.get("id", f"call_{turn}_{fn_name}"),
                        "name": fn_name,
                        "content": tool_output,
                    }
                )
                _atomic_write_json(transcript_path, messages)

            ledger = guard.read()
            submitted = bool(ledger.get("submitted"))
            if submitted:
                if verbose:
                    print(
                        f"[gliderbench] Design submitted on turn {turn} "
                        f"(flights used: {ledger.get('flights_used', 0)}/{ws.flight_budget}).",
                        flush=True,
                    )
                break

        _check_stop()
        ledger = guard.read()
        flights_used = int(ledger.get("flights_used", 0))
        submitted = bool(ledger.get("submitted", False))

        # What gets scored is an immutable copy held next to the ledger, outside the workspace:
        # the bytes `soarsim submit` froze, or, when the agent never submitted, the design it
        # left behind, recorded as a recovery and not as a submission.
        stop_reason = "turn_limit" if turns_used >= max_turns and not submitted else "agent_stopped"
        submission = _resolve_submission(ws, guard, ledger, turns_used=turns_used, stop_reason=stop_reason)
        target_design = Path(submission["design_path"]) if submission.get("design_path") else ws.design_path
        if verbose and submission["kind"] == "recovered":
            print(
                f"[gliderbench] No explicit submission ({submission['reason']}); scoring the design left in the "
                "workspace as a recovery.",
                flush=True,
            )
        elif verbose and submission["kind"] == "none":
            print(
                f"[gliderbench] No explicit submission ({submission['reason']}) and no design.yaml was left; "
                "scoring the empty entry as invalid.",
                flush=True,
            )

        eval_dir.mkdir(parents=True, exist_ok=True)
        _write_live_state("evaluating", turns_used)
        if verbose and target_design.exists():
            print(f"[gliderbench] Running held-out evaluation ({cfg.track}/{cfg.split}) on {target_design}...", flush=True)

        from gliderbench.held_out_flights import HeldOutFlightRecorder
        from gliderbench.stats import attach_starter_comparison, efficiency_curve, starter_scorecard

        # Flies every seed exactly as the evaluation would, and keeps each flight so Mission Control can replay it.
        recorder = HeldOutFlightRecorder(
            run_root,
            target_design,
            get_eval_seeds(track=cfg.track, split=cfg.split),  # type: ignore[arg-type]
            track=cfg.track,
            split=cfg.split,
            write_json=lambda path, data: _atomic_write_json(path, data, best_effort=True),
        )
        card, sim_artifacts = evaluate_design(
            target_design,
            expected_version=cfg.design_version,
            track=cfg.track,  # type: ignore[arg-type]
            split=cfg.split,  # type: ignore[arg-type]
            allowed_construction=cfg.allowed_construction,
            return_sim_results=True,
            sim_fn=recorder,
            # A workspace that asked for the station frame is scored on those terms: a design
            # left without a `frame` key is unusable, not silently read in the legacy frame.
            require_frame=ledger.get("design_frame") == STATION_FRAME,
        )
        attach_starter_comparison(card, track=cfg.track, split=cfg.split, allowed_construction=cfg.allowed_construction)
        save_scorecard_json(card, eval_dir / "scorecard.json")
        save_scorecard_markdown(card, eval_dir / "scorecard.md")

        # Generate key 3D replays (best, median, worst)
        from gliderbench.runner import _generate_key_replays

        if card.valid:
            _generate_key_replays(target_design, card, sim_artifacts, eval_dir)

        efficiency_points: list[dict[str, Any]] = []
        if efficiency and flights_used > 0:
            _check_stop()
            if verbose:
                print("[gliderbench] Evaluating the designs held after 1, 5, 10 and 20 test flights...", flush=True)
            flight_designs = _flight_design_paths(ws, ledger)
            starter_card = starter_scorecard(
                design_version=cfg.design_version,
                track=cfg.track, split=cfg.split, allowed_construction=cfg.allowed_construction
            )

            def _eval_checkpoint(path: Path) -> EvalScorecard:
                _check_stop()
                return evaluate_design(  # type: ignore[return-value]
                    path,
                    expected_version=cfg.design_version,
                    track=cfg.track,  # type: ignore[arg-type]
                    split=cfg.split,  # type: ignore[arg-type]
                    allowed_construction=cfg.allowed_construction,
                )

            efficiency_points = efficiency_curve(
                flight_designs,
                target_design if target_design.exists() else None,
                card,
                checkpoints=EFFICIENCY_CHECKPOINTS,
                evaluate=_eval_checkpoint,
                starter_card=starter_card,
            )
            _atomic_write_json(eval_dir / "efficiency.json", efficiency_points)

        guard.verify()
        integrity = {
            "python_sandbox": python_backend,
            "sandbox_denials": tool_ctx.sandbox_denials,
            "ledger_tamper_events": guard.tamper_events,
            "rejected_tool_calls": tool_ctx.rejected_tool_calls,
        }

        elapsed_s = time.perf_counter() - t_start
        result = AgentRunResult(
            model=resolved_model,
            base_url=root_url,
            mode=ws.mode,
            flight_budget=ws.flight_budget,
            flights_used=flights_used,
            turns_used=turns_used,
            submitted=submitted,
            elapsed_s=round(elapsed_s, 2),
            workspace_dir=str(ws.workspace_dir),
            eval_dir=str(eval_dir),
            transcript_path=str(transcript_path),
            scorecard=card.to_dict(),
            conditions=cfg.conditions(),
            submission=submission,
            fingerprints=fingerprints,
            integrity=integrity,
            efficiency=efficiency_points,
            cost=summarize_cost(calls, ctx["rates"]),
        )
        _atomic_write_json(usage_path, {"rates": ctx["rates"], "calls": calls})
        _atomic_write_json(run_root / "run_summary.json", asdict(result))
        _write_live_state("completed", turns_used, status="completed")

        if verbose:
            vs = card.vs_starter
            vs_txt = (
                f" | vs starter {vs['mean_delta_m']:+.2f} m (95% CI {vs['ci95_low_m']:+.2f} to {vs['ci95_high_m']:+.2f})"
                if vs
                else ""
            )
            print(
                f"[gliderbench] DONE in {elapsed_s:.1f}s | Valid={card.valid} | Submission={submission['kind']} | "
                f"Primary Score={card.primary_score_m:.2f} m{vs_txt} | Median={card.median_distance_m:.2f} m | "
                f"Intact={card.intact_score_m:.2f} m | Break Rate={card.structural_failure_rate * 100:.1f}%",
                flush=True,
            )
            print(f"[gliderbench] Cost: {describe_cost(result.cost)}", flush=True)
            if integrity["sandbox_denials"] or integrity["ledger_tamper_events"]:
                print(
                    f"[gliderbench] INTEGRITY: {integrity['sandbox_denials']} refused sandbox access attempt(s), "
                    f"{integrity['ledger_tamper_events']} ledger tamper event(s). See the transcript.",
                    flush=True,
                )
        return result
    except (_StopRequested, KeyboardInterrupt):
        return _stopped_result()
    except BaseException as exc:
        _write_live_state("failed", turns_used, status="failed", error=_error_text(exc))
        raise
    finally:
        done_event.set()
