"""The in-memory runs list: what a scan reads again, what it keeps, and that nothing waits for it needlessly."""

from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path

import pytest

from gliderbench.mission_control import run_index
from gliderbench.mission_control.run_index import RECHECK_SHARE, RunIndex
from gliderbench.mission_control.runs import list_runs_with_queue
from test_mission_control import env, make_run, scripts, wjson  # noqa: F401


@pytest.fixture
def reads(monkeypatch):
    """The run ids read from disk, in order."""
    seen: list[str] = []
    real = run_index._list_item

    def spy(run_dir, now):
        seen.append(run_dir.name)
        return real(run_dir, now)

    monkeypatch.setattr(run_index, "_list_item", spy)
    return seen


def finished(root: Path, n: int) -> None:
    for i in range(n):
        make_run(root, f"done_{i:02d}", live={"status": "completed", "updated_at": 100.0 + i})


def statuses(index: RunIndex, **kw) -> dict[str, str]:
    return {r["run_id"]: r["status"] for r in index.get(**kw)[0]}


def test_same_answer_as_reading_everything(tmp_path):
    finished(tmp_path, 3)
    make_run(tmp_path, "act", live={"status": "running", "updated_at": time.time()}, heartbeat_age=1)
    make_run(tmp_path, "gone", live={"status": "running", "updated_at": 5.0}, heartbeat_age=100)
    make_run(tmp_path, "q2", run_json={"queued_at": 20.0})
    make_run(tmp_path, "q1", run_json={"queued_at": 10.0})
    make_run(tmp_path, "legacy", summary={"model": "old"}, transcript=[])
    make_run(tmp_path, "_trash", live={"status": "running"})
    (tmp_path / "plain_dir").mkdir()
    index = RunIndex(tmp_path)
    for _ in range(3):  # from disk, then from memory
        assert index.get() == list_runs_with_queue(tmp_path)


def test_missing_runs_dir_is_empty(tmp_path):
    assert RunIndex(tmp_path / "nope").get() == ([], {"active": None, "queued": []})


def test_a_scan_reads_active_runs_and_a_share_of_the_rest(tmp_path, reads):
    finished(tmp_path, RECHECK_SHARE)
    make_run(tmp_path, "act", live={"status": "running", "updated_at": time.time()}, heartbeat_age=0)
    make_run(tmp_path, "waiting", run_json={"queued_at": 10.0})
    index = RunIndex(tmp_path)
    index.get()
    assert len(reads) == RECHECK_SHARE + 2
    reads.clear()
    index.get()
    assert "act" in reads
    assert len(reads) == 1 + 2  # 21 kept runs: 2 are re-read each time


def test_an_active_run_is_followed_to_its_score(tmp_path):
    d = make_run(tmp_path, "act", live={"status": "running", "updated_at": time.time()}, heartbeat_age=0)
    index = RunIndex(tmp_path)
    assert statuses(index) == {"act": "running"}
    wjson(d / "run_summary.json", {"scorecard": {"valid": True, "primary_score_m": 12.5}})
    wjson(d / "live_state.json", {"status": "completed", "updated_at": time.time()})
    (run,), queue = index.get()
    assert (run["status"], run["primary_score_m"], queue["active"]) == ("completed", 12.5, None)


def test_queued_and_interrupted_runs_are_read_again_when_they_move(tmp_path, monkeypatch):
    monkeypatch.setattr(run_index, "RECHECK_SHARE", 10**9)  # one recheck a scan: the oldest, `filler`
    make_run(tmp_path, "filler", live={"status": "completed"})
    index = RunIndex(tmp_path)
    index.get()
    q = make_run(tmp_path, "q", run_json={"queued_at": 10.0})
    gone = make_run(tmp_path, "gone", live={"status": "running", "updated_at": 5.0}, heartbeat_age=100)
    assert statuses(index) == {"filler": "completed", "q": "queued", "gone": "interrupted"}
    wjson(q / "live_state.json", {"status": "starting", "updated_at": time.time()})
    (gone / "heartbeat").write_text(repr(time.time()), encoding="utf-8")  # the machine woke up
    assert statuses(index) == {"filler": "completed", "q": "starting", "gone": "running"}


def test_an_outside_edit_to_a_finished_run_shows_up(tmp_path):
    finished(tmp_path, 40)
    index = RunIndex(tmp_path)
    index.get()
    wjson(tmp_path / "done_39" / "live_state.json", {"status": "completed", "model": "rescored", "updated_at": 1.0})
    for _ in range(RECHECK_SHARE):
        models = {r["run_id"]: r["model"] for r in index.get()[0]}
    assert models["done_39"] == "rescored"


def test_max_age_reuses_the_last_scan_until_forget(tmp_path, reads):
    make_run(tmp_path, "a", live={"status": "completed", "model": "old"})
    index = RunIndex(tmp_path)
    index.get()
    reads.clear()
    assert index.get(max_age_s=60)[0][0]["model"] == "old" and reads == []
    # Same id, new run: what `delete_runs` followed by `create_runs` with that name does.
    shutil.rmtree(tmp_path / "a")
    make_run(tmp_path, "a", run_json={"queued_at": 10.0, "params": {"model": "new"}})
    index.forget("a")
    run = index.get(max_age_s=60)[0][0]
    assert (run["status"], run["model"]) == ("queued", "new")


def test_forget_during_a_scan_is_not_lost(tmp_path, monkeypatch):
    make_run(tmp_path, "a", live={"status": "completed"})
    index = RunIndex(tmp_path)
    real = run_index._list_item

    def slow(run_dir, now):
        item = real(run_dir, now)
        monkeypatch.setattr(run_index, "_list_item", real)
        make_run(tmp_path, "b", run_json={"queued_at": 1.0})  # created after the scan listed the folder
        index.forget("b")
        return item

    monkeypatch.setattr(run_index, "_list_item", slow)
    index.get()
    assert set(statuses(index, max_age_s=60)) == {"a", "b"}


def test_callers_that_wait_share_one_scan(tmp_path, monkeypatch):
    index = RunIndex(tmp_path)
    scans = []
    real = index._scan
    gate = threading.Event()

    def slow():
        scans.append(1)
        gate.wait(5)
        return real()

    monkeypatch.setattr(index, "_scan", slow)
    threads = [threading.Thread(target=index.get) for _ in range(8)]
    for t in threads:
        t.start()
    time.sleep(0.2)
    gate.set()
    for t in threads:
        t.join()
    assert len(scans) <= 2  # the one under way when they asked, then one for all of them


# ---------------------------------------------------------------------------
# through the server
# ---------------------------------------------------------------------------

def test_queueing_does_not_wait_for_a_scan(env, monkeypatch):  # noqa: F811
    env.start()
    scanning, release = threading.Event(), threading.Event()
    real = env.launcher.index.get

    def slow(*args):
        scanning.set()
        release.wait(10)
        return real(*args)

    monkeypatch.setattr(env.launcher.index, "get", slow)
    tick = threading.Thread(target=env.launcher.tick)
    tick.start()
    try:
        assert scanning.wait(5)
        t0 = time.perf_counter()
        assert env.post("/api/runs", {"endpoint": "local", "name": "quick"})[0] == 201
        assert time.perf_counter() - t0 < 3 and tick.is_alive()
    finally:
        release.set()
        tick.join(10)


def test_tick_skips_a_run_that_left_the_queue_after_the_scan(env, monkeypatch):  # noqa: F811
    env.start()
    rid = env.post("/api/runs", {"endpoint": "local", "name": "brief"})[1]["run_ids"][0]
    stale = env.launcher.index.get()
    assert stale[1]["queued"] == [rid]
    assert env.post(f"/api/run/{rid}/stop")[1] == {"status": "removed"}
    monkeypatch.setattr(env.launcher.index, "get", lambda *a: stale)
    assert env.launcher.tick() is None
    assert not (env.runs / rid).exists()


def test_changes_made_here_show_in_the_next_listing(env):  # noqa: F811
    make_run(env.runs, "busy", live={"status": "running", "updated_at": time.time()}, heartbeat_age=-60)
    make_run(env.runs, "fin", live={"status": "completed", "updated_at": 1.0})
    env.start()
    env.launcher.interval = 60  # one scan at the start, so only `forget` can bring a change in
    env.launcher.start()

    def listed():
        return {r["run_id"]: r["status"] for r in env.get("/api/runs")[1]["runs"]}

    assert listed() == {"busy": "running", "fin": "completed"}
    env.post("/api/runs", {"endpoint": "local", "name": "new"})
    assert listed()["new"] == "queued"
    env.post("/api/run/new/stop")
    assert "new" not in listed()
    trash_id = env.post("/api/runs/delete", {"run_ids": ["fin"]})[1]["deleted"][0]["trash_id"]
    assert "fin" not in listed()
    env.post("/api/runs/restore", {"trash_ids": [trash_id]})
    assert listed()["fin"] == "completed"


def test_health_check_does_not_read_the_runs(env, monkeypatch):  # noqa: F811
    env.start()
    monkeypatch.setattr(env.launcher.index, "get", lambda *a: pytest.fail("scanned the runs"))
    assert env.get("/api/health") == (200, {"status": "ok"})
    dockerfile = (Path(__file__).parents[1] / "Dockerfile").read_text(encoding="utf-8")
    assert "http://127.0.0.1:8770/api/health" in dockerfile
