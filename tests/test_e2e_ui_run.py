"""End to end: Mission Control queues runs, real workers execute them against a stub model server."""

from __future__ import annotations

import http.client
import json
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from stub_openai_server import StubServer  # noqa: E402

from gliderbench.mission_control import create_mission_control_server  # noqa: E402

KEY = "sk-test-e2e-not-a-real-key"


def _call(port: int, method: str, path: str, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    headers = {"Content-Type": "application/json"} if body is not None else {}
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
    resp = conn.getresponse()
    data = json.loads(resp.read().decode("utf-8") or "null")
    conn.close()
    return resp.status, data


def _wait_status(port: int, run_id: str, wanted: set[str], timeout: float) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        _, data = _call(port, "GET", "/api/runs")
        last = next((r for r in data["runs"] if r["run_id"] == run_id), {})
        if last.get("status") in wanted:
            return last
        time.sleep(0.5)
    raise AssertionError(f"{run_id} never reached {wanted}; last = {last}")


@pytest.fixture()
def server(tmp_path: Path):
    srv = create_mission_control_server(tmp_path / "runs", port=0, endpoints_path=tmp_path / "endpoints.json")
    srv.launcher.interval = 0.2
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
    yield srv, srv.server_address[1], tmp_path / "runs"
    srv.shutdown()
    srv.server_close()


def test_ui_run_completes_and_next_queued_run_starts(server) -> None:
    """A run created over HTTP is executed by a real worker, scored, and then the queue moves on."""
    srv, port, runs = server
    with StubServer(script="submit") as stub:
        status, _ = _call(port, "POST", "/api/endpoints", {"name": "stub", "base_url": stub.base_url, "api_key": KEY})
        assert status == 200
        status, models = _call(port, "POST", "/api/endpoints/models", {"endpoint": "stub"})
        assert status == 200 and models["models"][0]["id"] == "stub/glider-stub"

        body = {"endpoint": "stub", "models": ["stub/glider-stub"], "repeats": 2, "mode": "iterative", "max_turns": 6}
        status, created = _call(port, "POST", "/api/runs", body)
        assert status == 201
        first, second = created["run_ids"]
        assert first == "glider_stub_iter_01" and second == "glider_stub_iter_02"

        # One at a time: while the first is live the second stays queued.
        _wait_status(port, first, {"starting", "running"}, 30)
        _, data = _call(port, "GET", "/api/runs")
        assert next(r for r in data["runs"] if r["run_id"] == second)["status"] == "queued"

        done = _wait_status(port, first, {"completed", "failed", "stopped"}, 180)
        assert done["status"] == "completed", done
        assert done["submitted"] is True
        assert done["primary_score_m"] is not None

        _, state = _call(port, "GET", f"/api/run/{first}/state")
        assert state["meta"]["status"] == "completed"
        assert state["scorecard"]["valid"] is True
        assert len(state["scorecard"]["seed_results"]) == 20
        assert any(m.get("role") == "tool" for m in state["messages"])

        # The key reached the model server but was never written anywhere in the run dir.
        for f in (runs / first).rglob("*"):
            if f.is_file() and f.suffix in (".json", ".log", ".md", ".yaml"):
                assert KEY not in f.read_text(encoding="utf-8", errors="replace"), f

        # The queue moves on by itself; stop the second run rather than paying for another eval.
        _wait_status(port, second, {"starting", "running"}, 30)
        status, res = _call(port, "POST", f"/api/run/{second}/stop", {})
        assert status == 200 and res["status"] == "stopping"
        stopped = _wait_status(port, second, {"stopped", "completed"}, 60)
        assert stopped["status"] in ("stopped", "completed")


def test_ui_run_against_dead_endpoint_fails_with_reason(server) -> None:
    srv, port, runs = server
    _call(port, "POST", "/api/endpoints", {"name": "dead", "base_url": "http://127.0.0.1:9/v1"})
    status, created = _call(port, "POST", "/api/runs", {"endpoint": "dead", "name": "dead_run"})
    assert status == 201
    failed = _wait_status(port, "dead_run", {"failed", "completed", "stopped"}, 90)
    assert failed["status"] == "failed"
    assert failed["error"]
