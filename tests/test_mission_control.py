"""Mission Control server: derived status, run creation, queue, stop, endpoints, SSE, static."""

from __future__ import annotations

import http.client
import http.server
import json
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

from gliderbench.config import BENCHMARK_VERSION
from gliderbench.mission_control import create_mission_control_server
from gliderbench.mission_control.runs import derive_status, list_runs, list_runs_with_queue

NOW = 1_000_000.0


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def wjson(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def make_run(root: Path, name: str, *, live=None, heartbeat_age=None, run_json=None, summary=None, transcript=None) -> Path:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    if live is not None:
        wjson(d / "live_state.json", live)
    if heartbeat_age is not None:
        (d / "heartbeat").write_text(str(time.time() - heartbeat_age), encoding="utf-8")
    if run_json is not None:
        wjson(d / "run.json", run_json)
    if summary is not None:
        wjson(d / "run_summary.json", summary)
    if transcript is not None:
        wjson(d / "transcript.json", transcript)
    return d


def wait_for(pred, timeout=20.0, interval=0.05, what="condition"):
    end = time.time() + timeout
    while time.time() < end:
        val = pred()
        if val:
            return val
        time.sleep(interval)
    raise AssertionError(f"timed out waiting for {what}")


# Fake workers (small python programs written to tmp_path) -------------------

OK_WORKER = r"""
import json, os, sys, time
from pathlib import Path
run_dir = Path(sys.argv[1]); work = float(sys.argv[2]); order = Path(sys.argv[3])
rid = run_dir.name
def live(status, **kw):
    d = {"run_id": rid, "status": status, "phase": status, "pid": os.getpid(), "updated_at": time.time()}
    d.update(kw)
    tmp = run_dir / "live_state.json.w"
    tmp.write_text(json.dumps(d))
    # Like the real worker: Windows refuses the replace while Mission Control has the file open.
    deadline = time.time() + 10
    while True:
        try:
            tmp.replace(run_dir / "live_state.json")
            break
        except PermissionError:
            if time.time() > deadline:
                raise
            time.sleep(0.02)
def hb(): (run_dir / "heartbeat").write_text(str(time.time()))
with order.open("a") as f: f.write("start " + rid + "\n")
hb(); live("running")
end = time.time() + work
while time.time() < end:
    hb(); time.sleep(0.05)
with order.open("a") as f: f.write("end " + rid + "\n")
live("completed")
"""

KEY_WORKER = r"""
import json, os, sys, time
from pathlib import Path
run_dir = Path(sys.argv[1])
(run_dir / "key.txt").write_text(os.environ.get("OPENAI_API_KEY", "NONE"))
(run_dir / "argv.txt").write_text(" ".join(sys.argv))
print("worker log line, key not printed")
(run_dir / "heartbeat").write_text(str(time.time()))
(run_dir / "live_state.json").write_text(json.dumps({"run_id": run_dir.name, "status": "completed", "phase": "completed", "updated_at": time.time()}))
"""

CRASH_WORKER = r"""
import sys
for i in range(1, 31):
    print("log line", i)
sys.exit(1)
"""


@pytest.fixture
def scripts(tmp_path):
    out = {}
    for name, src in (("ok", OK_WORKER), ("key", KEY_WORKER), ("crash", CRASH_WORKER)):
        p = tmp_path / f"{name}_worker.py"
        p.write_text(src, encoding="utf-8")
        out[name] = p
    return out


class Env:
    def __init__(self, tmp_path: Path, scripts: dict[str, Path]):
        self.tmp = tmp_path
        self.runs = tmp_path / "runs"
        self.order = tmp_path / "order.log"
        self.scripts = scripts
        self.script = "ok"
        self.work = 0.3
        self.server = None
        self.thread = None

    def factory(self, run_dir: Path, run_json: dict) -> list[str]:
        if self.script == "ok":
            return [sys.executable, str(self.scripts["ok"]), str(run_dir), str(self.work), str(self.order)]
        return [sys.executable, str(self.scripts[self.script]), str(run_dir)]

    def start(self, scheduler: bool = False, host: str = "127.0.0.1"):
        self.server = create_mission_control_server(
            self.runs, host, 0, start_scheduler=False, command_factory=self.factory,
            endpoints_path=self.tmp / "endpoints.json",
        )
        self.launcher = self.server.launcher
        self.launcher.interval = 0.1
        if scheduler:
            self.launcher.start()
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]
        return self

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()

    # http ---------------------------------------------------------------
    def req(self, method, path, body=None, *, ctype="application/json", host=None, origin=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            conn.putrequest(method, path, skip_host=True)
            conn.putheader("Host", host or f"127.0.0.1:{self.port}")
            if origin:
                conn.putheader("Origin", origin)
            data = raw if raw is not None else (json.dumps(body).encode() if body is not None else b"")
            if method == "POST" and ctype:
                conn.putheader("Content-Type", ctype)
            conn.putheader("Content-Length", str(len(data)))
            conn.endheaders(data)
            resp = conn.getresponse()
            payload = resp.read()
            try:
                parsed = json.loads(payload)
            except ValueError:
                parsed = payload
            return resp.status, parsed
        finally:
            conn.close()

    def post(self, path, body=None, **kw):
        if "raw" in kw:
            return self.req("POST", path, None, **kw)
        return self.req("POST", path, {} if body is None else body, **kw)

    def get(self, path, **kw):
        return self.req("GET", path, **kw)

    def add_endpoint(self, name="ep1", base_url="http://127.0.0.1:9/v1", **extra):
        st, _ = self.post("/api/endpoints", {"name": name, "base_url": base_url, **extra})
        assert st == 200
        return name

    def status_of(self, run_id):
        return derive_status(self.runs / run_id)


@pytest.fixture
def env(tmp_path, scripts):
    e = Env(tmp_path, scripts)
    yield e
    e.stop()


# ---------------------------------------------------------------------------
# derived status
# ---------------------------------------------------------------------------

def _hb(d: Path, age: float) -> None:
    (d / "heartbeat").write_text(str(NOW - age), encoding="utf-8")


@pytest.mark.parametrize("status", ["completed", "failed", "stopped"])
def test_status_terminal_wins_over_heartbeat(tmp_path, status):
    d = make_run(tmp_path, "r", live={"status": status, "updated_at": NOW})
    assert derive_status(d, NOW) == status
    _hb(d, 500)  # a stale heartbeat does not matter for terminal states
    assert derive_status(d, NOW) == status


@pytest.mark.parametrize("status", ["starting", "running"])
def test_status_fresh_heartbeat_keeps_live_status(tmp_path, status):
    d = make_run(tmp_path, "r", live={"status": status, "updated_at": NOW - 1000})
    _hb(d, 14)
    assert derive_status(d, NOW) == status


def test_status_stale_heartbeat_is_interrupted(tmp_path):
    d = make_run(tmp_path, "r", live={"status": "running", "updated_at": NOW - 1})
    _hb(d, 16)
    assert derive_status(d, NOW) == "interrupted"


def test_status_no_heartbeat_grace_then_interrupted(tmp_path):
    d = make_run(tmp_path, "r", live={"status": "starting", "updated_at": NOW - 59})
    assert derive_status(d, NOW) == "starting"
    d2 = make_run(tmp_path, "r2", live={"status": "running", "updated_at": NOW - 61})
    assert derive_status(d2, NOW) == "interrupted"
    # started_at from run.json is used when live_state has no updated_at
    d3 = make_run(tmp_path, "r3", live={"status": "starting"}, run_json={"started_at": NOW - 10})
    assert derive_status(d3, NOW) == "starting"
    d4 = make_run(tmp_path, "r4", live={"status": "starting"}, run_json={"started_at": NOW - 100})
    assert derive_status(d4, NOW) == "interrupted"


def test_status_queued_only_run_json(tmp_path):
    d = make_run(tmp_path, "q", run_json={"run_id": "q", "queued_at": NOW})
    assert derive_status(d, NOW) == "queued"


def test_status_legacy_rules(tmp_path):
    # run_summary.json exists -> completed (even with a stale non-terminal phase)
    d = make_run(tmp_path, "a", live={"phase": "idle", "updated_at": NOW - 9999}, summary={"model": "m"})
    assert derive_status(d, NOW) == "completed"
    # no live_state at all, only a summary
    assert derive_status(make_run(tmp_path, "b", summary={}, transcript=[]), NOW) == "completed"
    # phase == completed without summary
    d = make_run(tmp_path, "c", live={"phase": "completed", "updated_at": NOW - 9999})
    assert derive_status(d, NOW) == "completed"
    # heartbeat-less, old -> interrupted ; recent -> running
    d = make_run(tmp_path, "d", live={"phase": "thinking", "updated_at": NOW - 16})
    assert derive_status(d, NOW) == "interrupted"
    d = make_run(tmp_path, "e", live={"phase": "thinking", "updated_at": NOW - 5})
    assert derive_status(d, NOW) == "running"
    # run.json + transcript but no live_state is a legacy run, not queued
    d = make_run(tmp_path, "f", run_json={"run_id": "f"}, transcript=[{"role": "user"}])
    assert derive_status(d, NOW) != "queued"


def test_list_runs_filters_and_legacy(tmp_path):
    make_run(tmp_path, "_trash", live={"status": "running"})
    make_run(tmp_path, ".soarsim_ledgers", live={"status": "running"})
    (tmp_path / "plain_dir").mkdir()
    make_run(tmp_path, "queued_one", run_json={"run_id": "queued_one", "queued_at": 5.0, "source": "ui", "params": {"model": "m1"}})
    legacy = make_run(tmp_path, "legacy", summary={"model": "old", "turns_used": 3}, transcript=[{"role": "user", "content": "x"}])
    (legacy / "workspace").mkdir()
    runs, queue = list_runs_with_queue(tmp_path)
    ids = {r["run_id"]: r for r in runs}
    assert set(ids) == {"queued_one", "legacy"}
    assert ids["legacy"]["status"] == "completed" and ids["legacy"]["can_stop"] is False
    assert ids["queued_one"]["status"] == "queued" and ids["queued_one"]["can_stop"] is True
    assert queue == {"active": None, "queued": ["queued_one"]}
    assert [r["run_id"] for r in list_runs(tmp_path)] == [r["run_id"] for r in runs]


def test_list_runs_sort_order(tmp_path):
    make_run(tmp_path, "done_old", live={"status": "completed", "updated_at": 100.0})
    make_run(tmp_path, "done_new", live={"status": "completed", "updated_at": 200.0})
    make_run(tmp_path, "q2", run_json={"queued_at": 20.0})
    make_run(tmp_path, "q1", run_json={"queued_at": 10.0})
    make_run(tmp_path, "act", live={"status": "running", "updated_at": time.time()}, heartbeat_age=1)
    runs, queue = list_runs_with_queue(tmp_path)
    assert [r["run_id"] for r in runs] == ["act", "q1", "q2", "done_new", "done_old"]
    assert queue == {"active": "act", "queued": ["q1", "q2"]}


# ---------------------------------------------------------------------------
# POST /api/runs
# ---------------------------------------------------------------------------

def test_create_run_writes_run_json_and_queues(env):
    env.start()
    env.add_endpoint("ep1", "http://127.0.0.1:9", api_key="sk-secret-123")
    st, body = env.post("/api/runs", {"endpoint": "ep1", "name": "my_run", "mode": "one_shot", "budget": 0,
                                       "max_turns": 7, "temperature": 0.2, "max_tokens": 512,
                                       "allow_python": False, "stream": False, "models": ["org/Some-Model"]})
    assert st == 201 and body == {"run_ids": ["my_run"]}
    rj = json.loads((env.runs / "my_run" / "run.json").read_text())
    assert rj["run_id"] == "my_run" and rj["source"] == "ui" and rj["batch_id"] is None
    assert rj["started_at"] is None and rj["pid"] is None and isinstance(rj["queued_at"], float)
    assert rj["params"] == {
        "endpoint": "ep1", "base_url": "http://127.0.0.1:9/v1", "model": "org/Some-Model", "mode": "one_shot",
        "starting_design": "starter", "design_version": 2, "benchmark_version": BENCHMARK_VERSION, "budget": 0, "max_turns": 7, "temperature": 0.2, "max_tokens": 512,
        "allow_python": False, "stream": False,
    }
    assert "sk-secret-123" not in json.dumps(rj)
    assert env.status_of("my_run") == "queued"
    st, listing = env.get("/api/runs")
    assert listing["queue"] == {"active": None, "queued": ["my_run"]}
    assert listing["runs"][0]["endpoint"] == "ep1" and listing["runs"][0]["source"] == "ui"


def test_create_run_defaults(env):
    env.start()
    st, body = env.post("/api/runs", {"endpoint": "local"})
    assert st == 201 and body == {"run_ids": ["auto_iter_01"]}
    params = json.loads((env.runs / "auto_iter_01" / "run.json").read_text())["params"]
    assert params["model"] is None and params["mode"] == "iterative" and params["budget"] is None
    assert params["starting_design"] == "starter"
    assert params["design_version"] == 2
    assert params["max_turns"] == 100 and params["temperature"] == 0.6 and params["max_tokens"] == 4096
    assert params["allow_python"] is True and params["stream"] is True
    assert env.post("/api/runs", {"endpoint": "local", "mode": "one_shot"})[1] == {"run_ids": ["auto_oneshot_01"]}
    assert env.post("/api/runs", {"endpoint": "local"})[1] == {"run_ids": ["auto_iter_02"]}


def test_create_run_can_start_blank(env):
    env.start()
    st, body = env.post(
        "/api/runs", {"endpoint": "local", "name": "blank_run", "starting_design": "blank", "design_version": 1}
    )
    assert st == 201 and body == {"run_ids": ["blank_run"]}
    params = json.loads((env.runs / "blank_run" / "run.json").read_text())["params"]
    assert params["starting_design"] == "blank"
    runs = env.get("/api/runs")[1]["runs"]
    assert runs[0]["starting_design"] == "blank"
    assert runs[0]["design_version"] == 1


def test_auto_naming_models_times_repeats(env):
    env.start()
    (env.runs / "b_iter_01").mkdir(parents=True)  # existing name is skipped
    st, body = env.post("/api/runs", {"endpoint": "local", "models": ["org/Model-A.gguf", "b"], "repeats": 2})
    assert st == 201
    assert body["run_ids"] == ["model_a_gguf_iter_01", "model_a_gguf_iter_02", "b_iter_02", "b_iter_03"]
    rjs = [json.loads((env.runs / r / "run.json").read_text()) for r in body["run_ids"]]
    assert len({r["batch_id"] for r in rjs}) == 1 and rjs[0]["batch_id"].startswith("batch_")
    assert [r["queued_at"] for r in rjs] == sorted(r["queued_at"] for r in rjs)
    assert [r["params"]["model"] for r in rjs] == ["org/Model-A.gguf"] * 2 + ["b"] * 2


def test_model_slug_is_capped(env):
    env.start()
    st, body = env.post("/api/runs", {"endpoint": "local", "models": ["x/" + "A" * 80]})
    assert body["run_ids"] == ["a" * 40 + "_iter_01"]


# The same cases are in frontend/src/dialogs/newRunLogic.test.ts: the dialog suggests the name the server would give.
@pytest.mark.parametrize(
    ("model", "cls", "mode", "start", "existing", "name"),
    [
        ("a/m", "open", "iterative", "starter", [], "m_iter_01"),
        ("a/m", "open", "iterative", "blank", ["m_iter_01"], "m_iter_blank_01"),
        ("a/m", "foamie", "iterative", "blank", ["m_foamie_iter_blank_01"], "m_foamie_iter_blank_02"),
        ("a/m", "built_up", "one_shot", "starter", [], "m_built_up_oneshot_01"),
        ("a/m", "printed_pla", "sample_efficient", "blank", [], "m_printed_pla_sampleeff_blank_01"),
        (None, "chuck", "iterative", "blank", [], "auto_chuck_iter_blank_01"),
        ("x/" + "A" * 80, "open", "iterative", "starter", [], "a" * 40 + "_iter_01"),
        ("x/" + "A" * 80, "printed_pla", "sample_efficient", "blank", [], "a" * 33 + "_printed_pla_sampleeff_blank_01"),
        # cut right after a separator: no double underscore
        ("x/" + "a" * 32 + "-" + "b" * 40, "printed_pla", "sample_efficient", "blank", [], "a" * 32 + "_printed_pla_sampleeff_blank_01"),
    ],
)
def test_auto_names_say_class_and_blank(env, model, cls, mode, start, existing, name):
    env.start()
    for rid in existing:
        (env.runs / rid).mkdir(parents=True)
    st, body = env.post("/api/runs", {
        "endpoint": "local", "models": [model] if model else [], "design_version": 1 if cls == "printed_pla" else 2,
        "grid": [{"construction_class": cls, "mode": mode, "starting_design": start}],
    })
    assert st == 201 and body == {"run_ids": [name]} and len(name) <= 64


def test_auto_name_fits_with_three_digits():
    from gliderbench.mission_control.endpoints import NAME_RE
    from gliderbench.mission_control.launcher import _auto_name

    entry = {"construction_class": "printed_pla", "mode": "sample_efficient", "starting_design": "blank"}
    name = _auto_name("x/" + "A" * 80, entry, 100)
    assert name == "a" * 32 + "_printed_pla_sampleeff_blank_100" and NAME_RE.match(name)


def _cell(cls="open", mode="iterative", start="blank"):
    return {"construction_class": cls, "mode": mode, "starting_design": start}


def test_grid_queues_every_entry_per_repeat_per_model(env):
    env.start()
    grid = [_cell("open"), _cell("foamie", start="starter"), _cell("foamie")]
    st, body = env.post("/api/runs", {"endpoint": "local", "models": ["a", "b"], "repeats": 2, "grid": grid})
    assert st == 201
    assert body["run_ids"] == [
        "a_iter_blank_01", "a_foamie_iter_01", "a_foamie_iter_blank_01",
        "a_iter_blank_02", "a_foamie_iter_02", "a_foamie_iter_blank_02",
        "b_iter_blank_01", "b_foamie_iter_01", "b_foamie_iter_blank_01",
        "b_iter_blank_02", "b_foamie_iter_02", "b_foamie_iter_blank_02",
    ]
    rjs = [json.loads((env.runs / r / "run.json").read_text()) for r in body["run_ids"]]
    queued_at = [r["queued_at"] for r in rjs]
    assert queued_at == sorted(set(queued_at))
    assert len({r["batch_id"] for r in rjs}) == 1 and rjs[0]["batch_id"].startswith("batch_")
    assert [{k: r["params"][k] for k in grid[0]} for r in rjs] == grid * 4
    assert [r["params"]["model"] for r in rjs] == ["a"] * 6 + ["b"] * 6
    assert env.get("/api/runs")[1]["queue"] == {"active": None, "queued": body["run_ids"]}


def test_grid_budget_is_for_the_entries_with_flights(env):
    env.start()
    grid = [_cell(), _cell(mode="one_shot")]
    for budget, recorded in ((5, [5, 0]), (None, [None, 0])):
        ids = env.post("/api/runs", {"endpoint": "local", "budget": budget, "grid": grid})[1]["run_ids"]
        assert [json.loads((env.runs / r / "run.json").read_text())["params"]["budget"] for r in ids] == recorded


@pytest.mark.parametrize(
    ("patch", "says"),
    [
        ({"grid": []}, "non-empty list"), ({"grid": {}}, "non-empty list"), ({"grid": "open"}, "non-empty list"),
        ({"grid": ["open"]}, "grid entry 1"), ({"grid": [{"mode": "iterative"}]}, "grid entry 1"),
        ({"grid": [_cell(), {**_cell("chuck"), "budget": 3}]}, "grid entry 2"),
        ({"grid": [{**_cell(), "mode": 1}]}, "grid entry 1"), ({"grid": [{**_cell(), "construction_class": ""}]}, "grid entry 1"),
        ({"grid": [_cell(), _cell("chuck"), _cell()]}, "grid entry 3 (open, iterative, blank) is listed twice"),
        ({"grid": [_cell()], "mode": "iterative"}, "'mode'"),
        ({"grid": [_cell()], "starting_design": "blank"}, "'starting_design'"),
        ({"grid": [_cell()], "construction_class": "open"}, "'construction_class'"),
        ({"grid": [_cell(), _cell("foamie"), _cell("steel")]}, "grid entry 3 (steel, iterative, blank): "),
        ({"grid": [_cell(), _cell(mode="weird")]}, "grid entry 2 (open, weird, blank): "),
        ({"grid": [_cell(), _cell(start="none")]}, "grid entry 2 (open, iterative, none): "),
        ({"grid": [_cell("balsa_rib")]}, "grid entry 1 (balsa_rib, iterative, blank): "),  # a v1 class; v2 is the default
        ({"grid": [_cell(mode="one_shot"), _cell()], "budget": 0}, "grid entry 2 (open, iterative, blank): "),
        ({"grid": [_cell(), _cell("chuck")], "name": "two"}, "'name'"),
    ],
)
def test_grid_validation_400(env, patch, says):
    env.start()
    st, resp = env.post("/api/runs", {"endpoint": "local", **patch})
    assert st == 400 and says in resp["error"]
    assert not env.runs.exists() or not any(env.runs.iterdir())


def test_grid_of_one_can_be_named(env):
    env.start()
    st, body = env.post("/api/runs", {"endpoint": "local", "name": "mine", "grid": [_cell("chuck")]})
    assert st == 201 and body == {"run_ids": ["mine"]}
    rj = json.loads((env.runs / "mine" / "run.json").read_text())
    assert rj["batch_id"] is None and rj["params"]["construction_class"] == "chuck"


@pytest.mark.parametrize(
    "patch",
    [
        {"design_version": 3}, {"design_version": True},
        {"mode": "weird"}, {"starting_design": "none"}, {"budget": 201}, {"budget": -1}, {"budget": 1.5}, {"max_turns": 0}, {"max_turns": 501},
        {"temperature": 2.5}, {"temperature": -0.1}, {"max_tokens": 255}, {"max_tokens": 70000},
        {"repeats": 0}, {"repeats": 21}, {"endpoint": None}, {"endpoint": "nope"}, {"name": "../evil"},
        {"name": "_hidden"}, {"models": "m"}, {"models": [1]}, {"allow_python": "yes"}, {"stream": 1},
        {"name": "two", "models": ["a", "b"]}, {"name": "two", "repeats": 2}, {"max_turns": True},
    ],
)
def test_create_run_validation_400(env, patch):
    env.start()
    body = {"endpoint": "local", **patch}
    st, resp = env.post("/api/runs", body)
    assert st == 400 and "error" in resp
    assert not env.runs.exists() or not [d for d in env.runs.iterdir() if d.is_dir()]


def test_create_run_bad_body(env):
    env.start()
    assert env.post("/api/runs", raw=b"{not json")[0] == 400
    assert env.post("/api/runs", [1, 2])[0] == 400


def test_create_run_name_collision_409(env):
    env.start()
    assert env.post("/api/runs", {"endpoint": "local", "name": "dup"})[0] == 201
    st, resp = env.post("/api/runs", {"endpoint": "local", "name": "dup"})
    assert st == 409 and "dup" in resp["error"]


def test_api_key_goes_to_child_env_only(env, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "ambient-key")
    env.script = "key"
    env.start()
    env.add_endpoint("keyed", "http://127.0.0.1:9/v1", api_key="sk-secret-123")
    env.add_endpoint("nokey", "http://127.0.0.1:9/v1")
    ids = env.post("/api/runs", {"endpoint": "keyed", "name": "withkey"})[1]["run_ids"]
    ids += env.post("/api/runs", {"endpoint": "nokey", "name": "nokey_run"})[1]["run_ids"]

    for rid in ids:
        assert env.launcher.tick() == rid
        wait_for(lambda rid=rid: env.status_of(rid) == "completed", what=f"{rid} completed")
        wait_for(lambda rid=rid: (env.runs / rid / "argv.txt").exists())
    assert (env.runs / "withkey" / "key.txt").read_text() == "sk-secret-123"
    assert (env.runs / "nokey_run" / "key.txt").read_text() == "NONE"  # ambient key removed
    for rid in ids:
        for f in ("run.json", "run.log", "argv.txt", "live_state.json"):
            assert "sk-secret-123" not in (env.runs / rid / f).read_text()
    assert "worker log line" in (env.runs / "withkey" / "run.log").read_text()


def test_default_command_matches_contract(tmp_path):
    from gliderbench.mission_control.launcher import default_command

    rj = {"params": {"base_url": "http://h/v1", "model": "m", "mode": "iterative", "budget": 5, "max_turns": 9,
                     "temperature": 0.5, "max_tokens": 600, "allow_python": False, "stream": False}}
    cmd = default_command(tmp_path, rj)
    assert cmd[1:5] == ["-m", "gliderbench.runner", "run-agent", "--out"]
    assert cmd[5] == str(tmp_path.resolve())
    assert cmd[cmd.index("--model") + 1] == "m" and cmd[cmd.index("--budget") + 1] == "5"
    assert "--no-python" in cmd and "--no-stream" in cmd
    rj["params"].update(model=None, budget=None, allow_python=True, stream=True)
    cmd = default_command(tmp_path, rj)
    assert "--model" not in cmd and "--budget" not in cmd and "--no-python" not in cmd and "--no-stream" not in cmd
    rj["params"]["starting_design"] = "blank"
    cmd = default_command(tmp_path, rj)
    assert cmd[cmd.index("--starting-design") + 1] == "blank"


# ---------------------------------------------------------------------------
# POST guard
# ---------------------------------------------------------------------------

def test_post_guard(env):
    env.start()
    body = {"endpoint": "local", "name": "g1"}
    assert env.post("/api/runs", body, ctype="text/plain")[0] == 415
    assert env.post("/api/runs", body, ctype=None)[0] == 415
    assert env.post("/api/runs", body, origin="http://evil.example")[0] == 403
    assert env.post("/api/runs", body, origin="null")[0] == 403
    assert env.post("/api/runs", body, host="evil.example")[0] == 403
    assert env.post("/api/runs", body, host="evil.example", origin="http://evil.example")[0] == 403
    assert env.req("DELETE", "/api/endpoints/local", host="evil.example")[0] == 403
    assert not (env.runs / "g1").exists()
    # same-origin and "application/json; charset=utf-8" pass
    ok_origin = f"http://127.0.0.1:{env.port}"
    assert env.post("/api/runs", body, origin=ok_origin, ctype="application/json; charset=utf-8")[0] == 201
    assert env.post("/api/runs", {"endpoint": "local", "name": "g2"}, host=f"localhost:{env.port}",
                    origin=f"http://localhost:{env.port}")[0] == 201


def test_default_bind_is_loopback(tmp_path):
    with create_mission_control_server(tmp_path / "runs", port=0, start_scheduler=False,
                                       endpoints_path=tmp_path / "endpoints.json") as server:
        assert server.server_address[0] == "127.0.0.1"


def test_wildcard_bind_accepts_lan_hosts(env):
    env.start(host="0.0.0.0")
    lan = f"192.168.1.50:{env.port}"
    assert env.post("/api/runs", {"endpoint": "local", "name": "lan1"}, host=lan,
                    origin=f"http://{lan}")[0] == 201
    assert env.get("/api/runs", host=lan)[0] == 200
    hostname = f"{socket.gethostname()}:{env.port}"
    assert env.post("/api/runs", {"endpoint": "local", "name": "lan2"}, host=hostname,
                    origin=f"http://{hostname}")[0] == 201
    # Cross-origin and DNS-rebinding Host headers are still refused.
    assert env.post("/api/runs", {"endpoint": "local", "name": "evil"}, host=lan,
                    origin="http://evil.example")[0] == 403
    evil = f"evil.example:{env.port}"
    assert env.post("/api/runs", {"endpoint": "local", "name": "evil"}, host=evil,
                    origin=f"http://{evil}")[0] == 403
    assert env.get("/api/runs", host=evil)[0] == 403
    assert not (env.runs / "evil").exists()


def test_public_url_allows_tunnel_host_and_origin(env, monkeypatch):
    monkeypatch.setenv("GLIDERBENCH_PUBLIC_URL", "https://glider-bench.example.com/")
    env.start()
    host = "glider-bench.example.com"
    origin = f"https://{host}"
    assert env.get("/api/runs", host=host)[0] == 200
    assert env.post("/api/runs", {"endpoint": "local", "name": "tunnel"},
                    host=host, origin=origin)[0] == 201
    # Only the configured public scheme, host, and origin are trusted.
    assert env.post("/api/runs", {"endpoint": "local", "name": "wrong-scheme"},
                    host=host, origin=f"http://{host}")[0] == 403
    assert env.post("/api/runs", {"endpoint": "local", "name": "wrong-origin"},
                    host=host, origin="https://evil.example")[0] == 403
    assert env.get("/api/runs", host="evil.example")[0] == 403
    assert not (env.runs / "wrong-scheme").exists()
    assert not (env.runs / "wrong-origin").exists()


def test_public_url_requires_origin(monkeypatch):
    from gliderbench.mission_control.server import _public_origins

    monkeypatch.setenv("GLIDERBENCH_PUBLIC_URL", "glider-bench.example.com")
    with pytest.raises(ValueError, match="http:// or https://"):
        _public_origins()
    monkeypatch.setenv("GLIDERBENCH_PUBLIC_URL", "https://glider-bench.example.com/path")
    with pytest.raises(ValueError, match="without credentials"):
        _public_origins()


# ---------------------------------------------------------------------------
# queue / scheduler
# ---------------------------------------------------------------------------

def test_queue_runs_one_at_a_time_in_order(env):
    env.work = 0.4
    env.start(scheduler=True)
    ids = env.post("/api/runs", {"endpoint": "local", "models": ["a", "b", "c"]})[1]["run_ids"]
    assert ids == ["a_iter_01", "b_iter_01", "c_iter_01"]
    wait_for(lambda: all(env.status_of(i) == "completed" for i in ids), timeout=40, what="all runs complete")
    assert env.order.read_text().split("\n")[:-1] == [
        "start a_iter_01", "end a_iter_01", "start b_iter_01", "end b_iter_01", "start c_iter_01", "end c_iter_01",
    ]


def test_grid_runs_in_the_order_it_was_queued(env):
    env.work = 0.1
    env.start(scheduler=True)
    grid = [_cell("open", start="starter"), _cell("chuck")]
    ids = env.post("/api/runs", {"endpoint": "local", "models": ["a"], "repeats": 2, "grid": grid})[1]["run_ids"]
    assert ids == ["a_iter_01", "a_chuck_iter_blank_01", "a_iter_02", "a_chuck_iter_blank_02"]
    wait_for(lambda: all(env.status_of(i) == "completed" for i in ids), timeout=40, what="all runs complete")
    assert [line for line in env.order.read_text().split("\n") if line.startswith("start")] == [f"start {i}" for i in ids]


def test_cli_run_blocks_queue(env):
    env.start()
    cli = make_run(env.runs, "cli_run", live={"status": "running", "updated_at": time.time()},
                   heartbeat_age=0, run_json={"source": "cli", "queued_at": 1.0, "started_at": 1.0})
    rid = env.post("/api/runs", {"endpoint": "local", "name": "waiting"})[1]["run_ids"][0]
    for _ in range(3):
        assert env.launcher.tick() is None
    assert env.status_of(rid) == "queued"
    assert env.get("/api/runs")[1]["queue"] == {"active": "cli_run", "queued": ["waiting"]}
    wjson(cli / "live_state.json", {"status": "completed", "updated_at": time.time()})
    assert env.launcher.tick() == rid
    wait_for(lambda: env.status_of(rid) == "completed")


def test_tick_never_double_spawns(env):
    env.work = 1.0
    env.start()
    rid = env.post("/api/runs", {"endpoint": "local", "name": "once"})[1]["run_ids"][0]
    results = []
    threads = [threading.Thread(target=lambda: results.append(env.launcher.tick())) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(rid) == 1
    wait_for(lambda: env.status_of(rid) == "completed")
    assert env.order.read_text().count("start once") == 1


# ---------------------------------------------------------------------------
# stop
# ---------------------------------------------------------------------------

def test_stop_queued_removes_dir(env):
    env.start()
    rid = env.post("/api/runs", {"endpoint": "local", "name": "qq"})[1]["run_ids"][0]
    st, body = env.post(f"/api/run/{rid}/stop")
    assert st == 200 and body == {"status": "removed"}
    assert not (env.runs / "qq").exists()


def test_stop_queued_with_extra_files_409(env):
    env.start()
    rid = env.post("/api/runs", {"endpoint": "local", "name": "qq"})[1]["run_ids"][0]
    (env.runs / rid / "something.txt").write_text("x")
    assert env.post(f"/api/run/{rid}/stop")[0] == 409
    assert (env.runs / rid).exists()


def test_unqueue_removes_only_waiting_runs(env):
    env.start()
    make_run(env.runs, "fin", live={"status": "completed", "updated_at": time.time()})
    live = make_run(env.runs, "live1", live={"status": "running", "updated_at": time.time()}, heartbeat_age=0)
    ids = env.post("/api/runs", {"endpoint": "local", "models": ["m"], "repeats": 4})[1]["run_ids"]
    (env.runs / ids[1] / "notes.txt").write_text("x")
    asked = [ids[2], "live1", "fin", "missing", "../fin", "_trash", ids[1], ids[0], ids[2]]
    st, body = env.post("/api/runs/unqueue", {"run_ids": asked})
    assert st == 200 and body == {
        "removed": [ids[2], ids[0]],
        "skipped": [
            {"run_id": "live1", "reason": "already started"},
            {"run_id": "fin", "reason": "already started"},
            {"run_id": "missing", "reason": "not found"},
            {"run_id": "../fin", "reason": "not found"},
            {"run_id": "_trash", "reason": "not found"},
            {"run_id": ids[1], "reason": "has unexpected files"},
        ],
    }
    assert sorted(p.name for p in env.runs.iterdir()) == sorted(["fin", "live1", ids[1], ids[3]])
    assert (env.runs / ids[1] / "notes.txt").exists()
    assert not (live / "stop_requested").exists()
    assert env.get("/api/runs")[1]["queue"] == {"active": "live1", "queued": [ids[1], ids[3]]}


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses to move a folder with an open file")
def test_unqueue_leaves_a_run_whose_file_is_open_queued(env, monkeypatch):
    from gliderbench.mission_control import launcher

    monkeypatch.setattr(launcher, "_MOVE_RETRY_S", 0.1)
    env.start()
    ids = env.post("/api/runs", {"endpoint": "local", "models": ["m"], "repeats": 2})[1]["run_ids"]
    with open(env.runs / ids[0] / "run.json", "rb"):
        st, body = env.post("/api/runs/unqueue", {"run_ids": ids})
    assert st == 200 and body == {
        "removed": [ids[1]], "skipped": [{"run_id": ids[0], "reason": "in use by another program"}]}
    assert env.status_of(ids[0]) == "queued"


def test_unqueued_grid_never_starts(env):
    env.work = 1.0
    env.start(scheduler=True)
    first = env.post("/api/runs", {"endpoint": "local", "name": "first"})[1]["run_ids"][0]
    wait_for(lambda: env.status_of(first) == "running", what="first run started")
    ids = env.post("/api/runs", {"endpoint": "local", "grid": [_cell(), _cell("chuck")], "repeats": 3})[1]["run_ids"]
    st, body = env.post("/api/runs/unqueue", {"run_ids": [first, *ids]})
    assert st == 200 and body == {"removed": ids, "skipped": [{"run_id": first, "reason": "already started"}]}
    wait_for(lambda: env.status_of(first) == "completed", what="first run completes untouched")
    time.sleep(0.5)
    assert [line for line in env.order.read_text().split("\n") if line.startswith("start")] == ["start first"]
    assert [p.name for p in env.runs.iterdir()] == ["first"]


@pytest.mark.parametrize("body", [{}, {"run_ids": []}, {"run_ids": "a"}, {"run_ids": [1]}, ["a"]])
def test_unqueue_validation_400(env, body):
    env.start()
    assert env.post("/api/runs/unqueue", body)[0] == 400


def test_stop_running_creates_stop_requested(env):
    env.start()
    d = make_run(env.runs, "live1", live={"status": "running", "updated_at": time.time()}, heartbeat_age=0)
    st, body = env.post("/api/run/live1/stop")
    assert st == 200 and body == {"status": "stopping"}
    assert (d / "stop_requested").exists()


def test_stop_interrupted_marks_stopped(env):
    env.start()
    d = make_run(env.runs, "gone", live={"status": "running", "updated_at": time.time() - 100, "turn": 3},
                 heartbeat_age=100)
    assert env.status_of("gone") == "interrupted"
    st, body = env.post("/api/run/gone/stop")
    assert st == 200 and body == {"status": "stopped"}
    live = json.loads((d / "live_state.json").read_text())
    assert live["status"] == "stopped" and live["error"] == "Marked stopped: worker was no longer running"
    assert live["turn"] == 3
    assert env.status_of("gone") == "stopped"


def test_stop_completed_409_and_unknown_404(env):
    env.start()
    make_run(env.runs, "fin", live={"status": "completed", "updated_at": time.time()})
    assert env.post("/api/run/fin/stop")[0] == 409
    assert env.post("/api/run/missing/stop")[0] == 404


# ---------------------------------------------------------------------------
# exit watcher
# ---------------------------------------------------------------------------

def test_exit_watcher_marks_failed_with_log_tail(env):
    env.script = "crash"
    env.start()
    rid = env.post("/api/runs", {"endpoint": "local", "name": "boom"})[1]["run_ids"][0]
    assert env.launcher.tick() == rid
    wait_for(lambda: env.status_of(rid) == "failed", what="failed status")
    live = json.loads((env.runs / rid / "live_state.json").read_text())
    assert live["status"] == "failed" and live["phase"] == "failed"
    lines = live["error"].splitlines()
    assert len(lines) == 20 and lines[-1] == "log line 30" and lines[0] == "log line 11"
    item = env.get("/api/runs")[1]["runs"][0]
    assert item["status"] == "failed" and item["error"] == live["error"] and item["can_stop"] is False


def test_exit_watcher_keeps_worker_terminal_status(env):
    env.script = "key"
    env.start()
    rid = env.post("/api/runs", {"endpoint": "local", "name": "fine"})[1]["run_ids"][0]
    env.launcher.tick()
    wait_for(lambda: env.status_of(rid) == "completed")
    time.sleep(0.3)
    assert env.status_of(rid) == "completed"


# ---------------------------------------------------------------------------
# endpoints
# ---------------------------------------------------------------------------

def test_endpoints_default_local_without_file(env):
    env.start()
    st, body = env.get("/api/endpoints")
    assert st == 200
    assert body == {
        "profiles": [{"name": "local", "base_url": "http://localhost:8888/v1", "default_model": None, "has_key": False, "cost": None}],
        "settings": {"usd_per_kwh": None},
    }
    assert not (env.tmp / "endpoints.json").exists()


def test_endpoints_default_home_is_the_working_directory(tmp_path, monkeypatch):
    from gliderbench.mission_control.endpoints import EndpointStore, default_endpoints_path

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GLIDERBENCH_HOME", raising=False)
    assert default_endpoints_path() == tmp_path.resolve() / ".gliderbench" / "endpoints.json"
    EndpointStore().upsert({"name": "ep", "base_url": "http://h:1/v1"})
    assert (tmp_path / ".gliderbench" / "endpoints.json").exists()

    monkeypatch.setenv("GLIDERBENCH_HOME", str(tmp_path / "elsewhere"))
    assert default_endpoints_path() == tmp_path.resolve() / "elsewhere" / "endpoints.json"


def test_endpoints_upsert_key_semantics_and_never_leak(env):
    env.start()
    path = env.tmp / "endpoints.json"
    st, body = env.post("/api/endpoints", {"name": "ep", "base_url": "http://h:1/v1", "api_key": "sk-abc", "default_model": "m"})
    assert st == 200 and body["has_key"] is True
    assert "sk-abc" not in json.dumps(body)
    assert json.loads(path.read_text())["profiles"][-1]["api_key"] == "sk-abc"
    # absent api_key keeps the key
    env.post("/api/endpoints", {"name": "ep", "base_url": "http://h:2/v1"})
    prof = [p for p in json.loads(path.read_text())["profiles"] if p["name"] == "ep"][0]
    assert prof["api_key"] == "sk-abc" and prof["base_url"] == "http://h:2/v1" and prof["default_model"] == "m"
    # GET never returns a key
    st, listing = env.get("/api/endpoints")
    assert "sk-abc" not in json.dumps(listing)
    assert {p["name"]: p["has_key"] for p in listing["profiles"]} == {"local": False, "ep": True}
    # "" clears it
    env.post("/api/endpoints", {"name": "ep", "base_url": "http://h:2/v1", "api_key": ""})
    prof = [p for p in json.loads(path.read_text())["profiles"] if p["name"] == "ep"][0]
    assert prof["api_key"] is None
    assert [p["has_key"] for p in env.get("/api/endpoints")[1]["profiles"] if p["name"] == "ep"] == [False]


def test_endpoints_validation_and_delete(env):
    env.start()
    assert env.post("/api/endpoints", {"name": "bad name", "base_url": "http://h/v1"})[0] == 400
    assert env.post("/api/endpoints", {"name": "ok", "base_url": "ftp://h"})[0] == 400
    assert env.post("/api/endpoints", {"name": "ok", "base_url": "http://h/v1", "api_key": 5})[0] == 400
    env.add_endpoint("gone")
    assert env.req("DELETE", "/api/endpoints/gone")[0] == 200
    assert env.req("DELETE", "/api/endpoints/gone")[0] == 404
    assert "gone" not in [p["name"] for p in env.get("/api/endpoints")[1]["profiles"]]


class _ModelsHandler(http.server.BaseHTTPRequestHandler):
    seen_auth: list = []

    def do_GET(self):
        if self.path == "/v1/models":
            _ModelsHandler.seen_auth.append(self.headers.get("Authorization"))
            body = json.dumps({"data": [
                {"id": "idle-model"},
                {"id": "router-loaded", "status": {"value": "loaded"}},
                {"id": "flag-loaded", "loaded": True},
            ]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()

    def log_message(self, *a):
        pass


@pytest.fixture
def model_server():
    _ModelsHandler.seen_auth = []
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _ModelsHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def test_endpoint_models_listing(env, model_server):
    env.start()
    expected = [{"id": "router-loaded", "loaded": True}, {"id": "flag-loaded", "loaded": True}, {"id": "idle-model", "loaded": False}]
    # by profile (with its key); a base_url without /v1 is normalized
    env.add_endpoint("m", f"http://127.0.0.1:{model_server}", api_key="sk-models")
    st, body = env.post("/api/endpoints/models", {"endpoint": "m"})
    assert st == 200 and body == {"models": expected}
    assert _ModelsHandler.seen_auth[-1] == "Bearer sk-models"
    # ad-hoc base_url + key
    st, body = env.post("/api/endpoints/models", {"base_url": f"http://127.0.0.1:{model_server}/v1", "api_key": "k2"})
    assert st == 200 and body == {"models": expected}
    assert _ModelsHandler.seen_auth[-1] == "Bearer k2"
    assert env.post("/api/endpoints/models", {"endpoint": "nope"})[0] == 404
    assert env.post("/api/endpoints/models", {})[0] == 400


def test_endpoint_models_502_on_dead_port(env):
    env.start()
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    dead = s.getsockname()[1]
    s.close()
    st, body = env.post("/api/endpoints/models", {"base_url": f"http://127.0.0.1:{dead}/v1"})
    assert st == 502 and "error" in body


# ---------------------------------------------------------------------------
# SSE
# ---------------------------------------------------------------------------

class SSEClient:
    def __init__(self, env: Env, run_id: str, since: int | None = None):
        q = "" if since is None else f"?since={since}"
        self.conn = http.client.HTTPConnection("127.0.0.1", env.port, timeout=10)
        self.conn.request("GET", f"/api/run/{run_id}/stream{q}")
        self.resp = self.conn.getresponse()
        assert self.resp.status == 200

    def event(self):
        name, data = None, []
        while True:
            line = self.resp.readline()
            if not line:
                raise EOFError
            line = line.decode().rstrip("\r\n")
            if line.startswith(":"):
                continue
            if line == "":
                if name:
                    return name, json.loads("\n".join(data))
                continue
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].strip())

    def until(self, wanted: str):
        for _ in range(50):
            name, data = self.event()
            if name == wanted:
                return data
        raise AssertionError(f"no {wanted} event")

    def close(self):
        self.conn.close()


def _msgs(n):
    return [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(n)]


def test_sse_since_and_incremental_messages(env):
    env.start()
    d = make_run(env.runs, "sse", live={"status": "completed", "updated_at": time.time(), "model": "mm"},
                 transcript=[{"role": "system", "content": "sys"}] + _msgs(4))
    c = SSEClient(env, "sse", since=2)
    try:
        assert [c.event()[0] for _ in range(3)] == ["meta", "design", "flights"]
        name, data = c.event()
        assert name == "messages" and data["start"] == 2 and [m["content"] for m in data["messages"]] == ["m2", "m3"]
        # append exactly one message
        wjson(d / "transcript.json", [{"role": "system", "content": "sys"}] + _msgs(5))
        data = c.until("messages")
        assert data["start"] == 4 and [m["content"] for m in data["messages"]] == ["m4"]
        # a meta change arrives on its own, without re-sending messages
        wjson(d / "live_state.json", {"status": "completed", "updated_at": time.time(), "model": "mm", "turn": 9})
        name, data = c.event()
        assert name == "meta" and data["turn"] == 9 and data["status"] == "completed"
        # shrinking transcript -> reset
        wjson(d / "transcript.json", [{"role": "system", "content": "sys"}] + _msgs(2))
        data = c.until("messages")
        assert data["reset"] is True and data["start"] == 0 and len(data["messages"]) == 2
    finally:
        c.close()


def test_sse_default_since_sends_everything_and_unknown_run_404(env):
    env.start()
    make_run(env.runs, "sse2", live={"status": "completed", "updated_at": 1.0}, transcript=_msgs(3))
    c = SSEClient(env, "sse2")
    try:
        data = c.until("messages")
        assert data["start"] == 0 and len(data["messages"]) == 3
    finally:
        c.close()
    assert env.get("/api/run/nothere/stream")[0] == 404


def test_state_route_has_new_meta_fields(env):
    env.start()
    rid = env.post("/api/runs", {"endpoint": "local", "name": "st"})[1]["run_ids"][0]
    st, state = env.get(f"/api/run/{rid}/state")
    assert st == 200
    meta = state["meta"]
    assert meta["status"] == "queued" and meta["can_stop"] is True and meta["source"] == "ui"
    assert meta["endpoint"] == "local" and meta["params"]["mode"] == "iterative" and meta["error"] is None
    assert set(state) == {"meta", "design", "messages", "flights", "scorecard", "eval_replays", "held_out"}
    assert meta["construction_class"] == "open"
    assert env.get("/api/run/zzz/state")[0] == 404


# ---------------------------------------------------------------------------
# flight paths
# ---------------------------------------------------------------------------

def _make_flight(ws: Path, name: str, n: int, *, break_t: float | None = None, backwards: bool = False) -> None:
    d = ws / "runs" / name
    d.mkdir(parents=True, exist_ok=True)
    lines = ["t,x,y,z"]
    for i in range(n):
        x = (-0.5 if backwards else 1.0) * i * 0.1
        lines.append(f"{i * 0.02},{x},0,{max(0.0, 1.8 - i * 0.004)}")
    (d / "telemetry.csv").write_text("\n".join(lines), encoding="utf-8")
    events = [{"type": "launch", "t": 0.0}]
    if break_t is not None:
        events.append({"type": "structural_failure", "t": break_t, "component": "surface:wing:left"})
    events.append({"type": "ground_contact", "t": (n - 1) * 0.02, "x": (n - 1) * 0.1, "y": 0, "z": 0})
    wjson(d / "events.json", {"events": events})


def _make_paths_run(root: Path, with_scorecard: bool) -> Path:
    d = make_run(root, "pr", live={"status": "completed", "phase": "completed", "updated_at": 5.0})
    ws = d / "workspace"
    _make_flight(ws, "f1", 400)
    _make_flight(ws, "f2", 300, break_t=1.0)
    _make_flight(ws, "f3", 50, backwards=True)
    runs = [{"run_index": i + 1, "wind": w, "out_dir": f"runs\\{n}"} for i, (n, w) in enumerate([("f1", "calm"), ("f2", "gusty"), ("f3", "crosswind")])]
    wjson(d / "_ledger" / "ledger_ws.json", {"flight_budget": 20, "flights_used": 3, "runs": runs})
    if with_scorecard:
        wjson(d / "eval" / "scorecard.json", {
            "valid": True, "primary_score_m": 21.82,
            "seed_results": [
                {"name": "calm_dead_air", "regime": "calm", "x_land_m": 29.1, "structural_failure": False},
                {"name": "gusty_head", "regime": "gusty", "x_land_m": 3.0, "structural_failure": True},
            ],
        })
    return d


def test_paths_shape_downsample_and_breaks(env):
    env.start()
    _make_paths_run(env.runs, with_scorecard=True)
    st, body = env.get("/api/run/pr/paths")
    assert st == 200
    assert body["run_id"] == "pr" and body["reference"] == {"name": "classic_balsa", "primary_score_m": 29.33}
    assert body["primary_score_m"] == 21.82
    f1, f2, f3 = body["flights"]
    assert [f["index"] for f in body["flights"]] == [1, 2, 3]
    assert f1["wind"] == "calm" and not f1["structural_failure"] and f1["break_component"] is None
    assert len(f1["points"]) <= 48 and len(f1["points"]) > 20
    assert f1["points"][0] == [0.0, 1.8] and f1["points"][-1][0] == pytest.approx(39.9, abs=0.01)
    xs = [p[0] for p in f1["points"]]
    assert xs == sorted(xs)
    assert f2["structural_failure"] is True and f2["break_component"] == "surface:wing:left"
    assert f2["break_index"] is not None and 0 <= f2["break_index"] < len(f2["points"])
    assert len(f3["points"]) == len(set(map(tuple, f3["points"]))) and f3["points"][-1][0] < 0
    assert body["seeds"] == [
        {"name": "calm_dead_air", "regime": "calm", "x_land_m": 29.1, "structural_failure": False},
        {"name": "gusty_head", "regime": "gusty", "x_land_m": 3.0, "structural_failure": True},
    ]


def test_paths_reference_follows_the_design_version_and_class(env):
    from gliderbench.mission_control.runs import _run_reference

    env.start()
    d = _make_paths_run(env.runs, with_scorecard=True)
    v2 = {"design_version": 2, "track": "standard", "split": "val", "benchmark_version": BENCHMARK_VERSION}
    chuck = {"name": "Chuck reference", "primary_score_m": 33.79}
    archived = {"design_version": 2, "track": "standard", "split": "val", "construction_class": "chuck"}
    assert _run_reference(d, {"conditions": archived}, {}) is None  # scored before the class references were measured
    assert _run_reference(d, {"conditions": {**archived, "benchmark_version": 3}}, {}) is None  # in stronger winds
    assert _run_reference(d, {"conditions": {**v2, "construction_class": "chuck"}}, {}) == chuck
    assert _run_reference(d, {"conditions": v2}, {})["name"] == "Open reference"
    assert _run_reference(d, {"conditions": {**v2, "construction_class": "built_up", "split": "test"}}, {}) is None
    assert _run_reference(d, {"conditions": {"design_version": 1}}, {}) == {"name": "classic_balsa", "primary_score_m": 29.33}
    assert _run_reference(d, {}, {}) == {"name": "classic_balsa", "primary_score_m": 29.33}  # no version recorded: v1

    # a run still in flight has no summary: the class comes from what it was queued with
    wjson(d / "run.json", {"run_id": "pr", "params": {"design_version": 2, "construction_class": "chuck", "benchmark_version": BENCHMARK_VERSION}})
    st, body = env.get("/api/run/pr/paths")
    assert st == 200 and body["reference"] == chuck


def test_paths_without_scorecard_and_cache_invalidation(env):
    env.start()
    d = _make_paths_run(env.runs, with_scorecard=False)
    st, body = env.get("/api/run/pr/paths")
    assert st == 200 and body["seeds"] == [] and body["primary_score_m"] is None and len(body["flights"]) == 3
    # adding a flight to the ledger changes the fingerprint, so the cached payload is rebuilt
    _make_flight(d / "workspace", "f4", 60)
    ledger = d / "_ledger" / "ledger_ws.json"
    data = json.loads(ledger.read_text(encoding="utf-8"))
    data["runs"].append({"run_index": 4, "wind": "calm", "out_dir": "runs\\f4"})
    time.sleep(0.02)
    wjson(ledger, data)
    assert len(env.get("/api/run/pr/paths")[1]["flights"]) == 4


def test_paths_run_with_no_ledger_and_unknown_run(env):
    env.start()
    make_run(env.runs, "empty", run_json={"run_id": "empty", "queued_at": 1.0, "params": {}})
    st, body = env.get("/api/run/empty/paths")
    assert st == 200 and body["flights"] == [] and body["seeds"] == []
    assert env.get("/api/run/nope/paths")[0] == 404


def test_paths_real_legacy_shape_events_dict(env):
    """events.json written as {"events": [...]} (real worker output) is understood."""
    env.start()
    d = _make_paths_run(env.runs, with_scorecard=False)
    assert env.get("/api/run/pr/paths")[1]["flights"][1]["break_component"] == "surface:wing:left"


# ---------------------------------------------------------------------------
# static
# ---------------------------------------------------------------------------

STUB_INDEX = b"<!DOCTYPE html><title>stub</title><script type=module src=/static/assets/app-abc123.js></script>"
STUB_JS = b"console.log('stub');"


@pytest.fixture
def static_dir(tmp_path, monkeypatch):
    """A stand-in for the built UI, so these tests need neither Node nor a real build."""
    from gliderbench.mission_control import server as mc_server

    root = tmp_path / "static"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_bytes(STUB_INDEX)
    (root / "assets" / "app-abc123.js").write_bytes(STUB_JS)
    monkeypatch.setattr(mc_server, "STATIC_DIR", root)
    return root


def _get_with_headers(env, path):
    conn = http.client.HTTPConnection("127.0.0.1", env.port, timeout=15)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, resp.read(), resp
    finally:
        conn.close()


def test_static_index_and_files(env, static_dir):
    env.start()
    st, body = env.get("/")
    assert st == 200 and body == STUB_INDEX
    st, body2 = env.get("/static/index.html")
    assert st == 200 and body2 == body
    st, js = env.get("/static/assets/app-abc123.js")
    assert st == 200 and js == STUB_JS
    assert env.get("/static/nope.js")[0] == 404
    assert env.get("/static/assets/missing-0000.js")[0] == 404


def test_brochure_public_assets(env):
    env.start()
    status, page = env.get("/brochure/")
    assert status == 200 and b"GliderBench" in page
    for asset in ("style.css", "app.js", "data.js", "cost_data.js", "img/mc-runs.png"):
        assert asset.encode() in page
        assert env.get("/brochure/" + asset)[0] == 200
    assert env.get("/brochure/_detect.json")[0] == 404


def test_static_cache_headers(env, static_dir):
    env.start()
    _, _, resp = _get_with_headers(env, "/static/assets/app-abc123.js")
    assert resp.getheader("Cache-Control") == "public, max-age=31536000, immutable"
    assert resp.getheader("Content-Type").startswith("text/javascript")
    for path in ("/", "/static/index.html"):
        _, _, resp = _get_with_headers(env, path)
        assert resp.getheader("Cache-Control") == "no-store"
    _, _, resp = _get_with_headers(env, "/api/runs")
    assert resp.getheader("Cache-Control") == "no-store"


def test_ui_not_built_serves_503_page_and_api_still_works(env, static_dir):
    (static_dir / "index.html").unlink()
    env.start()
    for path in ("/", "/index.html"):
        st, body, resp = _get_with_headers(env, path)
        assert st == 503
        assert resp.getheader("Content-Type").startswith("text/html")
        text = body.decode("utf-8")
        assert "Mission Control's UI is not built" in text
        assert "npm ci" in text and "npm run build" in text
    assert env.get("/static/nope.js")[0] == 404
    assert env.get("/api/runs")[0] == 200


@pytest.mark.parametrize(
    "path",
    ["/static/../server.py", "/static/%2e%2e/server.py", "/static/..%5cserver.py", "/static/..%2fserver.py",
     "/static/../../runs.py", "/static/C:/Windows/win.ini", "/static/%2e%2e/secret.txt",
     "/static/assets/../../secret.txt"],
)
def test_static_path_traversal_refused(env, static_dir, path):
    (static_dir.parent / "secret.txt").write_text("TOP-SECRET", encoding="utf-8")
    env.start()
    st, body = env.get(path)
    assert st in (403, 404)
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    assert b"_make_handler" not in raw and b"TOP-SECRET" not in raw


# ---------------------------------------------------------------------------
# model settings
# ---------------------------------------------------------------------------

def _params(env, rid):
    return json.loads((env.runs / rid / "run.json").read_text())["params"]


def test_create_run_with_model_configs(env):
    env.start()
    cfg_a = {"context_length": 49152, "kv_cache_dtype": "q4_0", "sampling": {"temperature": 1.0, "top_k": 20}}
    st, body = env.post("/api/runs", {
        "endpoint": "local", "models": ["org/A", "org/B", "org/C"], "temperature": 0.4,
        "model_config": {"n_parallel": 1, "spec_draft_n_max": 3},  # draft tokens without a draft type: dropped
        "model_configs": {"org/A": cfg_a, "org/C": {}},
    })
    assert st == 201
    a, b, c = (_params(env, rid) for rid in body["run_ids"])
    assert a["model_config"] == cfg_a and a["temperature"] == 1.0  # the model's own temperature wins
    assert b["model_config"] == {"n_parallel": 1} and b["temperature"] == 0.4
    assert "model_config" not in c and c["temperature"] == 0.4  # an empty per-model config means server default
    state = env.get(f"/api/run/{body['run_ids'][0]}/state")[1]
    assert state["meta"]["params"]["model_config"] == cfg_a


@pytest.mark.parametrize(
    "patch",
    [
        {"model_config": [1]}, {"model_config": {"kv_cache_dtype": "q3"}}, {"model_config": {"mystery": 1}},
        {"model_configs": []}, {"model_configs": {"m": {"context_length": 0}}},
        {"model_configs": {"other": {"context_length": 4096}}},  # not one of the run's models
    ],
)
def test_create_run_model_config_validation_400(env, patch):
    env.start()
    st, resp = env.post("/api/runs", {"endpoint": "local", "models": ["m"], **patch})
    assert st == 400 and "error" in resp
    assert not env.runs.exists() or not [d for d in env.runs.iterdir() if d.is_dir()]


def test_default_command_passes_model_config_by_file(tmp_path):
    from gliderbench.mission_control.launcher import default_command

    rj = {"params": {"base_url": "http://h/v1", "model": "m", "mode": "iterative", "budget": None, "max_turns": 9,
                     "temperature": 0.5, "max_tokens": 600, "allow_python": True, "stream": True}}
    assert "--model-config" not in default_command(tmp_path, rj)
    rj["params"]["model_config"] = {"context_length": 4096}
    cmd = default_command(tmp_path, rj)
    assert cmd[cmd.index("--model-config") + 1] == str((tmp_path / "run.json").resolve())


def test_model_config_validate_route(env):
    env.start()
    st, body = env.post("/api/model-config/validate", {"config": {
        "llama_extra_args": "--rope-scaling yarn", "context_length": 8192.0, "gpu_layers": 4, "sampling": {"seed": 3},
    }})
    assert st == 200
    assert body == {"config": {"context_length": 8192, "llama_extra_args": ["--rope-scaling", "yarn"], "sampling": {"seed": 3}}}
    assert env.post("/api/model-config/validate", {"config": None})[1] == {"config": {}}
    st, body = env.post("/api/model-config/validate", {"config": {"n_parallel": 0}})
    assert st == 400 and "n_parallel" in body["error"]
    assert env.post("/api/model-config/validate", [1])[0] == 400


def test_model_presets_crud(env):
    env.start()
    assert env.get("/api/model-presets") == (200, {"presets": []})
    st, saved = env.post("/api/model-presets", {"name": "  Fast   48K ", "config": {"context_length": 49152, "n_batch": ""}})
    assert st == 200 and saved == {"name": "Fast 48K", "config": {"context_length": 49152}}
    assert env.post("/api/model-presets", {"name": "Other", "config": {"sampling": {"top_p": 0.9}}})[0] == 200
    # Same name in another case replaces it.
    assert env.post("/api/model-presets", {"name": "fast 48k", "config": {"context_length": 32768}})[0] == 200
    presets = env.get("/api/model-presets")[1]["presets"]
    assert presets == [{"name": "fast 48k", "config": {"context_length": 32768}},
                       {"name": "Other", "config": {"sampling": {"top_p": 0.9}}}]
    assert json.loads((env.tmp / "model_presets.json").read_text())["presets"] == presets

    for bad in ({"name": "", "config": {"context_length": 1}}, {"name": "x" * 81, "config": {"context_length": 1}},
                {"name": "empty", "config": {}}, {"name": "bad", "config": {"kv_cache_dtype": "q3"}}, [1]):
        assert env.post("/api/model-presets", bad)[0] == 400

    assert env.req("DELETE", "/api/model-presets/fast%2048k")[0] == 200
    assert env.req("DELETE", "/api/model-presets/fast%2048k")[0] == 404
    assert [p["name"] for p in env.get("/api/model-presets")[1]["presets"]] == ["Other"]


def test_model_settings_route_reads_unsloth_studio(env):
    from stub_openai_server import MODEL_ID, StubServer

    env.start()
    env.post("/api/model-presets", {"name": "Mine", "config": {"n_parallel": 2}})
    with StubServer(studio=True) as studio, StubServer() as plain:
        env.add_endpoint("studio", studio.base_url, api_key="sk-secret-123")
        env.add_endpoint("plain", plain.base_url)
        st, body = env.post("/api/endpoints/model-settings", {"endpoint": "studio", "model": MODEL_ID})
        assert st == 200 and "sk-secret-123" not in json.dumps(body)
        assert body["presets"] == [{"name": "Mine", "config": {"n_parallel": 2}}]
        assert "q4_0" in body["schema"]["kv_cache_dtypes"]
        studio_cat = body["studio"]
        assert studio_cat["supported"] is True and studio_cat["resolved_key"] == f"{MODEL_ID}:Q4_0"
        assert [p["name"] for p in studio_cat["presets"]] == ["Stub 48K"]
        assert {row["key"] for row in studio_cat["saved"]} == {f"{MODEL_ID}:Q4_0", "other/model-GGUF:Q8_0"}

        st, body = env.post("/api/endpoints/model-settings", {"endpoint": "plain", "model": MODEL_ID})
        assert st == 200 and body["studio"]["supported"] is False and body["studio"]["reason"] == "not_studio"
        assert body["presets"] == [{"name": "Mine", "config": {"n_parallel": 2}}]  # still offered: sampling applies anywhere

    assert env.post("/api/endpoints/model-settings", {"endpoint": "nope"})[0] == 404
    assert env.post("/api/endpoints/model-settings", {"endpoint": "plain", "model": 3})[0] == 400


# ---------------------------------------------------------------------------
# delete (to the trash) / restore, and Run again
# ---------------------------------------------------------------------------

def _deletable_fixture(env):
    make_run(env.runs, "fin", live={"status": "completed", "updated_at": time.time()})
    make_run(env.runs, "bad", live={"status": "failed", "updated_at": time.time(), "error": "x"})
    make_run(env.runs, "gone", live={"status": "running", "updated_at": time.time() - 100}, heartbeat_age=100)
    make_run(env.runs, "live1", live={"status": "running", "updated_at": time.time()}, heartbeat_age=0)
    env.post("/api/runs", {"endpoint": "local", "name": "qq"})


def test_delete_moves_finished_and_interrupted_runs_to_trash(env):
    env.start()
    _deletable_fixture(env)
    listing = {r["run_id"]: r for r in env.get("/api/runs")[1]["runs"]}
    assert {k: v["can_delete"] for k, v in listing.items()} == {
        "fin": True, "bad": True, "gone": True, "live1": False, "qq": False}

    st, body = env.post("/api/runs/delete", {"run_ids": ["fin", "bad", "gone", "live1", "qq", "missing", "../fin", "fin"]})
    assert st == 200
    assert [d["run_id"] for d in body["deleted"]] == ["fin", "bad", "gone"]
    reasons = {s["run_id"]: s["reason"] for s in body["skipped"]}
    assert reasons["live1"].startswith("running") and reasons["qq"].startswith("queued")
    assert reasons["missing"] == "not found" and reasons["../fin"] == "not found"
    for d in body["deleted"]:
        assert d["trash_id"].startswith(d["run_id"] + "__")
        assert (env.runs / "_trash" / d["trash_id"] / "live_state.json").exists()
        assert not (env.runs / d["run_id"]).exists()
    assert {r["run_id"] for r in env.get("/api/runs")[1]["runs"]} == {"live1", "qq"}
    assert env.get("/api/run/fin/state")[0] == 404


def test_restore_puts_runs_back_unless_the_id_was_taken(env):
    env.start()
    _deletable_fixture(env)
    trash = {d["run_id"]: d["trash_id"] for d in env.post("/api/runs/delete", {"run_ids": ["fin", "bad"]})[1]["deleted"]}
    make_run(env.runs, "bad", live={"status": "completed", "updated_at": time.time()})   # a new run took the name
    st, body = env.post("/api/runs/restore", {"trash_ids": [trash["fin"], trash["bad"], "nope__20260101-000000", "../x"]})
    assert st == 200 and body["restored"] == ["fin"]
    reasons = {s["trash_id"]: s["reason"] for s in body["skipped"]}
    assert reasons[trash["bad"]] == "a run called bad exists again"
    assert reasons["nope__20260101-000000"] == "not in the trash" and reasons["../x"] == "not in the trash"
    assert env.status_of("fin") == "completed" and (env.runs / "_trash" / trash["bad"]).is_dir()
    # deleting the same run twice in one second gets two trash folders
    first = env.post("/api/runs/delete", {"run_ids": ["fin"]})[1]["deleted"][0]["trash_id"]
    make_run(env.runs, "fin", live={"status": "stopped", "updated_at": time.time()})
    second = env.post("/api/runs/delete", {"run_ids": ["fin"]})[1]["deleted"][0]["trash_id"]
    assert first != second and (env.runs / "_trash" / first).is_dir() and (env.runs / "_trash" / second).is_dir()


@pytest.mark.parametrize("body", [{}, {"run_ids": []}, {"run_ids": "fin"}, {"run_ids": [1]}, [1]])
def test_delete_and_restore_validation_400(env, body):
    env.start()
    assert env.post("/api/runs/delete", body)[0] == 400
    assert env.post("/api/runs/restore", {"trash_ids": body.get("run_ids")} if isinstance(body, dict) else body)[0] == 400


@pytest.mark.skipif(sys.platform != "win32", reason="Windows refuses to rename a folder with a file open in it")
def test_delete_skips_a_run_whose_files_are_open(env, monkeypatch):
    import gliderbench.mission_control.launcher as launcher_mod

    monkeypatch.setattr(launcher_mod, "_MOVE_RETRY_S", 0.1)
    env.start()
    d = make_run(env.runs, "fin", live={"status": "completed", "updated_at": time.time()})
    with open(d / "live_state.json", "rb"):
        st, body = env.post("/api/runs/delete", {"run_ids": ["fin"]})
    assert st == 200 and body["deleted"] == [] and body["skipped"] == [{"run_id": "fin", "reason": "in use by another program"}]
    assert d.is_dir()


def test_run_again_records_source_and_inherited_settings(env):
    env.start()
    src = make_run(env.runs, "cli_run", live={"status": "completed", "updated_at": time.time()})
    st, body = env.post("/api/runs", {
        "endpoint": "local", "mode": "sample_efficient", "copied_from": "cli_run",
        "track": "thermal", "split": "val", "noisy_sensors": True, "construction_class": "balsa_rib", "python_sandbox": "jail",
        "design_version": 1,  # a legacy class name pairs with a v1 design; v2 runs use the new class ids
    })
    assert st == 201 and body == {"run_ids": ["auto_balsa_rib_sampleeff_01"]}
    rj = json.loads((env.runs / "auto_balsa_rib_sampleeff_01" / "run.json").read_text())
    assert rj["copied_from"] == "cli_run"
    p = rj["params"]
    assert p["mode"] == "sample_efficient" and p["track"] == "thermal" and p["split"] == "val"
    assert p["noisy_sensors"] is True and p["construction_class"] == "balsa_rib" and p["python_sandbox"] == "jail"

    meta = env.get("/api/run/auto_balsa_rib_sampleeff_01/state")[1]["meta"]
    assert meta["copied_from"] == "cli_run" and meta["copied_from_exists"] is True and meta["can_delete"] is False
    env.post("/api/runs/delete", {"run_ids": ["cli_run"]})
    assert src.exists() is False
    assert env.get("/api/run/auto_balsa_rib_sampleeff_01/state")[1]["meta"]["copied_from_exists"] is False

    # a plain New run records none of it
    assert "copied_from" not in json.loads((env.runs / env.post("/api/runs", {"endpoint": "local"})[1]["run_ids"][0] / "run.json").read_text())


@pytest.mark.parametrize("patch", [
    {"copied_from": "../x"}, {"copied_from": 3}, {"track": "lunar"}, {"track": "thermal", "split": "test"},
    {"construction_class": "steel"}, {"python_sandbox": "vm"}, {"noisy_sensors": "yes"}, {"split": 5},
    {"mode": "sample_efficient", "budget": 0},
])
def test_run_again_validation_400(env, patch):
    env.start()
    assert env.post("/api/runs", {"endpoint": "local", **patch})[0] == 400
    assert not env.runs.exists() or not any(env.runs.iterdir())


def test_default_command_passes_inherited_settings(tmp_path):
    from gliderbench.mission_control.launcher import default_command

    rj = {"params": {"base_url": "http://h/v1", "model": "m", "mode": "sample_efficient", "budget": None, "max_turns": 9,
                     "temperature": 0.5, "max_tokens": 600, "track": "thermal", "split": "val", "noisy_sensors": True,
                     "construction_class": "foamboard", "python_sandbox": "docker"}}
    cmd = default_command(tmp_path, rj)
    assert cmd[cmd.index("--mode") + 1] == "sample_efficient"
    assert cmd[cmd.index("--track") + 1] == "thermal" and cmd[cmd.index("--split") + 1] == "val"
    assert "--noisy-sensors" in cmd and cmd[cmd.index("--class") + 1] == "foamboard"
    assert cmd[cmd.index("--python-sandbox") + 1] == "docker"
    rj["params"].update(noisy_sensors=False)
    for k in ("track", "split", "construction_class", "python_sandbox"):
        del rj["params"][k]
    cmd = default_command(tmp_path, rj)
    assert not {"--track", "--split", "--noisy-sensors", "--class", "--python-sandbox"} & set(cmd)


# ---------------------------------------------------------------------------
# construction classes
# ---------------------------------------------------------------------------

def test_runs_and_state_name_the_construction_class(env):
    env.start()
    make_run(env.runs, "from_conditions", run_json={"queued_at": 1.0, "params": {"construction_class": "open"}},
             live={"status": "completed", "updated_at": 5.0},
             summary={"conditions": {"construction_class": "foamie", "design_version": 2}})
    make_run(env.runs, "from_params", run_json={"queued_at": 2.0, "params": {"construction_class": "chuck"}})
    make_run(env.runs, "from_live", live={"status": "completed", "updated_at": 4.0, "construction_class": "printed"})
    make_run(env.runs, "none_recorded", live={"status": "completed", "updated_at": 3.0})
    st, listing = env.get("/api/runs")
    assert st == 200
    got = {r["run_id"]: r["construction_class"] for r in listing["runs"]}
    assert got == {"from_conditions": "foamie", "from_params": "chuck", "from_live": "printed", "none_recorded": "open"}
    assert listing["queue"]["queued"] == ["from_params"]  # a queued run is an item of `runs` too
    for rid, cls in got.items():
        st, state = env.get(f"/api/run/{rid}/state")
        assert st == 200 and state["meta"]["construction_class"] == cls


def test_a_queued_ui_run_keeps_its_class(env):
    env.start()
    rid = env.post("/api/runs", {"endpoint": "local", "name": "ch", "construction_class": "chuck"})[1]["run_ids"][0]
    assert {r["run_id"]: r for r in env.get("/api/runs")[1]["runs"]}[rid]["construction_class"] == "chuck"
    assert env.get(f"/api/run/{rid}/state")[1]["meta"]["construction_class"] == "chuck"


def test_classes_route(env):
    env.start()
    st, body = env.get("/api/classes")
    assert st == 200
    assert body["default_design_version"] == 2 and list(body["versions"]) == ["2", "1"]
    v2 = {c["id"]: c for c in body["versions"]["2"]}
    assert list(v2) == ["open", "chuck", "built_up", "foamie", "printed"]
    chuck = v2["chuck"]
    assert chuck["label"] == "Chuck" and chuck["intent"] == "Solid sheet balsa only, small, no ribs or covering."
    assert chuck["max_span_m"] == 0.6 and chuck["carbon_limit_g"] == 0.0
    assert chuck["rules"] == "Plate · span up to 0.60 m · no carbon"
    assert chuck["reference"] == {"name": "reference_chuck_v2", "score_m": 33.79} and chuck["starter_score_m"] == 5.93
    assert v2["built_up"]["label"] == "Built-up" and v2["built_up"]["carbon_limit_g"] == 20.0
    assert v2["open"]["carbon_limit_g"] is None and v2["open"]["rules"] is None
    v1 = {c["id"]: c for c in body["versions"]["1"]}
    assert list(v1) == ["open", "balsa_rib", "foamboard", "printed_pla"]
    assert v1["balsa_rib"]["label"] == "Balsa rib" and v1["printed_pla"]["label"] == "Printed PLA"
    for c in v1.values():
        assert c["rules"] is None and c["max_span_m"] == 1.5 and c["carbon_limit_g"] is None
        assert c["reference"] is None and c["starter_score_m"] is None and c["intent"]


def test_classes_without_a_references_file(env, monkeypatch):
    from gliderbench import redteam_v2

    monkeypatch.setattr(redteam_v2, "CLASS_REFERENCES_PATH", env.runs / "missing.json")
    redteam_v2.load_class_references.cache_clear()
    try:
        env.start()
        body = env.get("/api/classes")[1]
        assert all(c["reference"] is None and c["starter_score_m"] is None for c in body["versions"]["2"])
    finally:
        redteam_v2.load_class_references.cache_clear()


def test_queued_run_reports_the_benchmark_version(env):
    env.start()
    assert env.post("/api/runs", {"endpoint": "local", "name": "bv_new"})[0] == 201
    params = json.loads((env.runs / "bv_new" / "run.json").read_text())["params"]
    assert params["benchmark_version"] == BENCHMARK_VERSION
    st, listing = env.get("/api/runs")
    assert listing["benchmark_version"] == BENCHMARK_VERSION
    assert [r["benchmark_version"] for r in listing["runs"]] == [BENCHMARK_VERSION]
    assert env.get("/api/run/bv_new/state")[1]["meta"]["benchmark_version"] == BENCHMARK_VERSION


def test_run_benchmark_version_resolution_and_default(env):
    env.start()
    # a run that recorded nothing (an old run, or a CLI run on an old checkout) is version 1
    (env.runs / "bv_none").mkdir(parents=True)
    (env.runs / "bv_none" / "run.json").write_text(json.dumps({"run_id": "bv_none", "params": {"mode": "iterative"}}), encoding="utf-8")
    # live state alone says 2; saved conditions win over it
    (env.runs / "bv_live").mkdir()
    (env.runs / "bv_live" / "live_state.json").write_text(json.dumps({"run_id": "bv_live", "status": "failed", "benchmark_version": 2}), encoding="utf-8")
    (env.runs / "bv_cond").mkdir()
    (env.runs / "bv_cond" / "live_state.json").write_text(json.dumps({"run_id": "bv_cond", "status": "completed", "benchmark_version": 2}), encoding="utf-8")
    (env.runs / "bv_cond" / "run_summary.json").write_text(json.dumps({"conditions": {"mode": "iterative", "benchmark_version": 1}}), encoding="utf-8")
    st, listing = env.get("/api/runs")
    assert st == 200 and listing["benchmark_version"] == BENCHMARK_VERSION
    by_id = {r["run_id"]: r["benchmark_version"] for r in listing["runs"]}
    assert by_id == {"bv_none": 1, "bv_live": 2, "bv_cond": 1}
    assert env.get("/api/run/bv_none/state")[1]["meta"]["benchmark_version"] == 1
    assert env.get("/api/run/bv_live/state")[1]["meta"]["benchmark_version"] == 2


# ---------------------------------------------------------------------------
# Airframe parts in the design snapshot
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["classic_balsa.yaml", "reference_built_up_v2.yaml"])
def test_design_mesh_carries_parts(name):
    from gliderbench.mission_control.runs import _load_design_snapshot

    mesh = _load_design_snapshot(Path(__file__).resolve().parents[1] / "examples" / name)["mesh"]
    assert mesh["parts"] and mesh["outlines"]
    # The strobes and the camera framing still use these.
    assert mesh["booms"] and mesh["panels"] and len(mesh["cg_m"]) == 3
    assert len(json.dumps(mesh)) < 60_000


def test_design_survives_a_drawing_failure(tmp_path, monkeypatch):
    from gliderbench.mission_control import runs

    def broken(design, validation):
        raise RuntimeError("no idea what this looks like")

    monkeypatch.setattr(runs, "describe_airframe", broken)
    path = tmp_path / "design.yaml"
    path.write_bytes((Path(__file__).resolve().parents[1] / "examples/reference_printed_v2.yaml").read_bytes())
    snapshot = runs._load_design_snapshot(path)
    assert snapshot["valid"] and not snapshot["errors"] and snapshot["mass_kg"] > 0
    assert snapshot["mesh"]["panels"] and "parts" not in snapshot["mesh"]
