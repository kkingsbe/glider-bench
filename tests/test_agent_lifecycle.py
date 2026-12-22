"""Worker run-lifecycle tests: real `run-agent` CLI subprocess against a stub OpenAI server."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from stub_openai_server import StubServer, _tool_call

from gliderbench.config import BENCHMARK_VERSION

SECRET = "sk-test-secret-1234567890"
ROOT = Path(__file__).resolve().parents[1]


def _spawn(run_dir: Path, base_url: str, *extra: str, api_key: str | None = None) -> subprocess.Popen:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUNBUFFERED"] = "1"
    env.pop("OPENAI_API_KEY", None)
    if api_key:
        env["OPENAI_API_KEY"] = api_key
    cmd = [
        sys.executable, "-m", "gliderbench.runner", "run-agent",
        "--out", str(run_dir), "--base-url", base_url, *extra,
    ]
    return subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=str(ROOT))


def _live(run_dir: Path) -> dict:
    try:
        return json.loads((run_dir / "live_state.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _wait_for(pred, timeout: float, what: str):
    end = time.time() + timeout
    while time.time() < end:
        val = pred()
        if val:
            return val
        time.sleep(0.1)
    raise AssertionError(f"timed out waiting for {what}")


def _finish(proc: subprocess.Popen, timeout: float) -> tuple[int, str]:
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        raise AssertionError(f"process did not exit in {timeout}s:\n{out}")
    return proc.returncode, out


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_submit_completes_and_writes_run_files(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    with StubServer(script="submit", port=0) as stub:
        proc = _spawn(run_dir, stub.base_url, "--max-turns", "6", api_key=SECRET)
        code, out = _finish(proc, 300)
    assert code == 0, out
    live = _live(run_dir)
    assert live["status"] == "completed" and live["phase"] == "completed"
    assert live["error"] is None and isinstance(live["pid"], int)
    assert live["submitted"] is True
    assert (run_dir / "run_summary.json").exists()
    assert (run_dir / "transcript.json").exists()
    assert (run_dir / "heartbeat").exists()
    float((run_dir / "heartbeat").read_text())

    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert meta["source"] == "cli" and meta["batch_id"] is None
    assert meta["started_at"] and meta["pid"] == live["pid"]
    assert meta["params"]["endpoint"] is None and meta["params"]["max_turns"] == 6
    for f in (run_dir / "run.json", run_dir / "live_state.json", run_dir / "run_summary.json"):
        assert SECRET not in f.read_text(encoding="utf-8")
    assert SECRET not in out


@pytest.mark.parametrize("stream_args", [(), ("--no-stream",)])
@pytest.mark.parametrize("version", [1, 2])
def test_blank_start_runs_without_a_design_and_scores_invalid(tmp_path: Path, stream_args, version) -> None:
    from soarsim.schema_docs import schema_markdown

    requests = []

    class SchemaReader(StubServer):
        def _reply_for(self, req):
            requests.append(req["messages"])
            if len(requests) == 1:
                return "", [_tool_call("read_file", {"path": "DESIGN_SCHEMA.md"}, 1)]
            return super()._reply_for(req)

    run_dir = tmp_path / "run"
    with SchemaReader(script="slow", port=0, delay=0) as stub:
        proc = _spawn(
            run_dir, stub.base_url, "--starting-design", "blank", "--max-turns", "2", "--no-efficiency",
            "--design-version", str(version),
            *stream_args,
        )
        code, out = _finish(proc, 120)
    assert code == 0, out
    live = _live(run_dir)
    assert live["status"] == "completed" and live["starting_design"] == "blank"
    workspace = run_dir / "workspace"
    schema = (workspace / "DESIGN_SCHEMA.md").read_text(encoding="utf-8")
    assert schema == schema_markdown(version)
    first, second = requests
    assert first[-1]["role"] == "user" and first[-1]["content"].count(schema) == 1
    assert second[-1]["role"] == "tool" and second[-1]["content"].split("\n", 1)[1] == schema
    assert not (workspace / "design.yaml").exists()
    summary = json.loads((run_dir / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["conditions"]["starting_design"] == "blank"
    assert summary["conditions"]["design_version"] == version
    assert summary["conditions"]["benchmark_version"] == BENCHMARK_VERSION
    assert summary["submission"]["kind"] == "none"
    assert summary["scorecard"]["valid"] is False
    assert summary["scorecard"]["primary_score_m"] == 0.0
    params = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))["params"]
    assert params["starting_design"] == "blank"


def test_existing_run_json_is_updated_not_replaced(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "run.json").write_text(
        json.dumps({"run_id": "run", "source": "ui", "batch_id": "b1", "queued_at": 1.0,
                    "started_at": None, "pid": None, "params": {"endpoint": "local"}}),
        encoding="utf-8",
    )
    with StubServer(script="slow", port=0, delay=20) as stub:
        proc = _spawn(run_dir, stub.base_url, "--max-turns", "1")
        _wait_for(lambda: (run_dir / "heartbeat").exists(), 60, "heartbeat")
        meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        assert meta["source"] == "ui" and meta["batch_id"] == "b1" and meta["queued_at"] == 1.0
        assert meta["started_at"] and isinstance(meta["pid"], int)
        (run_dir / "stop_requested").touch()
        code, out = _finish(proc, 30)
    assert code == 0, out


def test_stop_request_stops_streaming_run(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    with StubServer(script="slow", port=0, delay=30) as stub:
        proc = _spawn(run_dir, stub.base_url)
        _wait_for(lambda: (run_dir / "heartbeat").exists() and _live(run_dir).get("status") == "running", 60, "running")
        (run_dir / "stop_requested").touch()
        t0 = time.time()
        code, out = _finish(proc, 15)
        elapsed = time.time() - t0
    assert code == 0, out
    assert elapsed < 10, elapsed
    live = _live(run_dir)
    assert live["status"] == "stopped" and live["phase"] == "stopped"
    assert (run_dir / "transcript.json").exists()
    assert not (run_dir / "run_summary.json").exists()


def test_hung_non_streaming_call_is_force_stopped(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    with StubServer(script="hang", port=0) as stub:
        proc = _spawn(run_dir, stub.base_url, "--no-stream")
        _wait_for(lambda: _live(run_dir).get("phase") == "thinking", 60, "thinking")
        (run_dir / "stop_requested").touch()
        t0 = time.time()
        code, out = _finish(proc, 20)
        elapsed = time.time() - t0
    assert code == 0, out
    assert elapsed < 15, elapsed
    live = _live(run_dir)
    assert live["status"] == "stopped"
    assert live["error"] == "Stop forced: worker did not respond within 10 s"
    assert not (run_dir / "run_summary.json").exists()


def test_dead_endpoint_marks_failed(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    proc = _spawn(run_dir, f"http://127.0.0.1:{_free_port()}/v1")
    code, out = _finish(proc, 60)
    assert code != 0
    live = _live(run_dir)
    assert live["status"] == "failed" and live["phase"] == "failed"
    assert live["error"] and "Error" in live["error"]
    assert (run_dir / "run.json").exists()


def test_api_key_never_written(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    with StubServer(script="slow", port=0, delay=20) as stub:
        proc = _spawn(run_dir, stub.base_url, "--max-turns", "1", api_key=SECRET)
        _wait_for(lambda: _live(run_dir).get("status") == "running", 60, "running")
        (run_dir / "stop_requested").touch()
        code, out = _finish(proc, 30)
    assert code == 0, out
    for f in run_dir.rglob("*.json"):
        assert SECRET not in f.read_text(encoding="utf-8", errors="replace"), f
