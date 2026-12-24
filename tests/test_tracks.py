"""Ground tracks for the Compare page's landing field (`mission_control/tracks.py`)."""

from __future__ import annotations

import http.client
import json
import math
import shutil
import threading
from pathlib import Path

import pytest

from compare_fixtures import SEED_IDS, conditions, write_flights, write_scored_run, write_unfinished_run
from gliderbench.held_out_flights import flights_dir
from gliderbench.mission_control import create_mission_control_server, tracks
from gliderbench.mission_control.endpoints import ApiError
from gliderbench.mission_control.gliders import NO_RUN
from gliderbench.mission_control.tracks import (
    INVALID_DESIGN,
    MAX_TRACK_POINTS,
    MAX_TRACK_RUNS,
    NOT_SAVED,
    NOT_SCORED,
    SAVED_SINCE,
    build_tracks,
)


def write_run(runs: Path, name: str, *, flights: bool = True, **kw) -> Path:
    """A scored run of three flights, one of them behind the thrower, with saved tracks unless told otherwise."""
    kw.setdefault("seed_scores", [20.0, -3.0, 31.5])
    kw.setdefault("seed_sides", [1.5, 6.0, -27.0])
    run = write_scored_run(runs, name, **kw)
    if flights:
        write_flights(run)
    return run


def get(runs: Path, name: str) -> dict:
    return build_tracks(runs, [name])["tracks"][name]


def telemetry(run: Path, seed: int) -> Path:
    return flights_dir(run) / f"seed_{seed:02d}" / "telemetry.csv"


def test_a_track_starts_at_the_throw_and_ends_at_the_scorecards_landing(tmp_path):
    run = write_run(tmp_path, "r", flights=False)
    # The telemetry's last row is only close to the landing.
    write_flights(run, paths={s: [(0.0, 0.0), (10.0, 0.2), (19.996, 1.497)] for s in SEED_IDS})
    flights = get(tmp_path, "r")["flights"]
    assert [f["seed"] for f in flights] == SEED_IDS[:3]
    assert [f["points"][0] for f in flights] == [[0.0, 0.0]] * 3
    assert [f["points"][-1] for f in flights] == [[20.0, 1.5], [-3.0, 6.0], [31.5, -27.0]]


def test_a_track_has_at_most_48_points_spread_along_its_length(tmp_path):
    run = write_run(tmp_path, "r", flights=False)
    # Uneven in time: most rows are bunched at the start.
    write_flights(run, paths={s: [(20.0 * (i / 400) ** 3, 1.5 * (i / 400) ** 3) for i in range(401)] for s in SEED_IDS})
    points = get(tmp_path, "r")["flights"][0]["points"]
    assert len(points) == MAX_TRACK_POINTS
    steps = [math.dist(a, b) for a, b in zip(points[:-2], points[1:-1])]  # the last one ends at the landing instead
    assert max(steps) - min(steps) < 0.01


def test_a_flight_that_circles_back_keeps_its_shape(tmp_path):
    run = write_run(tmp_path, "r", flights=False, seed_scores=[-3.0], seed_sides=[0.0])
    circle = [(8.0 * math.sin(a), 8.0 - 8.0 * math.cos(a)) for a in (2 * math.pi * i / 500 for i in range(451))]
    write_flights(run, paths={SEED_IDS[0]: circle})
    points = get(tmp_path, "r")["flights"][0]["points"]
    assert len(points) == MAX_TRACK_POINTS and points[-1] == [-3.0, 0.0]
    assert max(x for x, _ in points) == pytest.approx(8.0, abs=0.05)
    assert max(y for _, y in points) == pytest.approx(16.0, abs=0.05)
    assert min(x for x, _ in points) == pytest.approx(-8.0, abs=0.05)


@pytest.mark.parametrize("damage", ["gone", "garbled"])
def test_a_missing_or_unreadable_file_leaves_out_one_flight(tmp_path, damage):
    run = write_run(tmp_path, "r")
    path = telemetry(run, SEED_IDS[1])
    if damage == "gone":
        path.unlink()
    else:
        path.write_text("t,x,y\n0,zero,0\n", encoding="utf-8")
    assert [f["seed"] for f in get(tmp_path, "r")["flights"]] == [SEED_IDS[0], SEED_IDS[2]]


def test_a_flight_of_another_evaluation_is_left_out(tmp_path):
    run = write_run(tmp_path, "r")
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8"))
    summary["scorecard"]["seed_results"][0]["x_land_m"] = 25.0
    (run / "run_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    assert [f["seed"] for f in get(tmp_path, "r")["flights"]] == SEED_IDS[1:3]


def test_a_run_without_tracks_says_why(tmp_path):
    write_run(tmp_path, "old", flights=False, cond=conditions(benchmark_version=3))
    write_run(tmp_path, "unsaved", flights=False)
    write_run(tmp_path, "invalid", valid=False, flights=False)
    write_unfinished_run(tmp_path, "stopped")
    got = build_tracks(tmp_path, ["old", "unsaved", "invalid", "stopped", "gone"])["tracks"]
    assert got == {
        "old": {"missing": SAVED_SINCE}, "unsaved": {"missing": NOT_SAVED}, "invalid": {"missing": INVALID_DESIGN},
        "stopped": {"missing": NOT_SCORED}, "gone": {"missing": NO_RUN},
    }
    assert SAVED_SINCE == "Flight tracks were first saved in version 4"


@pytest.mark.parametrize("ids", [[], [""], [f"r{i}" for i in range(MAX_TRACK_RUNS + 1)], ["../r"], ["r/eval"], ["r\\eval"], [".."]])
def test_bad_requests_are_refused(tmp_path, ids):
    with pytest.raises(ApiError) as err:
        build_tracks(tmp_path, ids)
    assert err.value.status == 400


@pytest.fixture
def reads(monkeypatch) -> list[Path]:
    """Every file opened from here on."""
    opened: list[Path] = []
    real = Path.open

    def spy(self, *args, **kwargs):
        opened.append(self)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", spy)
    return opened


def test_a_second_request_reads_no_files(tmp_path, reads):
    write_run(tmp_path, "r")
    first = get(tmp_path, "r")
    assert reads
    reads.clear()
    assert get(tmp_path, "r") == first and reads == []


def test_another_run_under_a_deleted_runs_id_is_read_afresh(tmp_path):
    write_run(tmp_path, "r")
    assert len(get(tmp_path, "r")["flights"]) == 3
    shutil.rmtree(tmp_path / "r")
    assert get(tmp_path, "r") == {"missing": NO_RUN}
    write_run(tmp_path, "r", seed_scores=[10.0], seed_sides=[0.0])
    assert [f["points"][-1] for f in get(tmp_path, "r")["flights"]] == [[10.0, 0.0]]


def test_an_unfinished_run_is_not_kept(tmp_path, reads):
    run = write_run(tmp_path, "r")
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8"))
    (run / "eval" / "scorecard.json").write_text(json.dumps(summary["scorecard"]), encoding="utf-8")
    (run / "run_summary.json").unlink()
    assert len(get(tmp_path, "r")["flights"]) == 3
    reads.clear()
    assert len(get(tmp_path, "r")["flights"]) == 3 and reads


def test_only_so_many_runs_are_kept(tmp_path, monkeypatch, reads):
    monkeypatch.setattr(tracks, "MAX_CACHED_RUNS", 2)
    for name in "abc":
        write_run(tmp_path, name)
        get(tmp_path, name)
    reads.clear()
    get(tmp_path, "c")
    assert reads == []
    get(tmp_path, "a")
    assert reads and len(tracks._CACHE) == 2


def test_over_http(tmp_path):
    runs = tmp_path / "runs"
    write_run(runs, "a")
    write_run(runs, "b c", flights=False)
    srv = create_mission_control_server(runs, "127.0.0.1", 0, start_scheduler=False, endpoints_path=tmp_path / "endpoints.json")
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def fetch(path: str):
        conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=20)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read())
        finally:
            conn.close()

    try:
        status, data = fetch("/api/compare/tracks?runs=a,b%20c,gone")
        assert status == 200 and list(data["tracks"]) == ["a", "b c", "gone"]
        assert data["tracks"]["a"]["flights"] and data["tracks"]["b c"] == {"missing": NOT_SAVED}
        assert fetch("/api/compare/tracks")[0] == 400
        status, data = fetch("/api/compare/tracks?runs=..%2Fendpoints.json")
        assert status == 400 and data["error"]
    finally:
        srv.shutdown()
        srv.server_close()
