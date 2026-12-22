"""Gliders seen from above, for the Compare page (`mission_control/gliders.py`)."""

from __future__ import annotations

import http.client
import json
import shutil
import threading
from pathlib import Path

import pytest
import yaml

from gliderbench.mission_control import create_mission_control_server
from gliderbench.mission_control.endpoints import ApiError
from gliderbench.mission_control.gliders import MAX_RUNS, NEVER_DESIGNED, NO_DESIGN, NO_RUN, NOT_BUILDABLE, build_gliders
from soarsim.cli import design_digest

ROOT = Path(__file__).resolve().parents[1]
DESIGNS = sorted(p for p in (ROOT / "examples").glob("*.yaml") if p.name != "sweep_roster.yaml")
OPEN = ROOT / "examples" / "reference_open_v2.yaml"
CHUCK = ROOT / "examples" / "starter_chuck_v2.yaml"


def write_run(runs: Path, name: str, design: Path | None, scored: Path | None = None) -> Path:
    """A run whose workspace holds `design` and whose scorecard is for `scored` (the same one by default)."""
    run = runs / name
    (run / "workspace").mkdir(parents=True)
    if design is not None:
        shutil.copyfile(design, run / "workspace" / "design.yaml")
    scored = scored or design
    card = {"valid": scored is not None, "design_sha256": design_digest(scored.read_bytes()) if scored else None}
    (run / "eval").mkdir()
    (run / "eval" / "scorecard.json").write_text(json.dumps(card), encoding="utf-8")
    return run


def glider(runs: Path, name: str) -> dict:
    return build_gliders(runs, [name])["gliders"][name]


def bounds(g: dict) -> tuple[float, float, float, float]:
    points = [p for s in g["shapes"] for p in s["points"]]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), max(xs), min(ys), max(ys)


@pytest.mark.parametrize("path", DESIGNS, ids=lambda p: p.stem)
def test_an_outline_has_the_size_of_its_design(tmp_path, path):
    write_run(tmp_path, "r", path)
    g = glider(tmp_path, "r")
    left, right, back, front = bounds(g)
    assert right - left == pytest.approx(g["span_m"], abs=0.01)
    assert front - back == pytest.approx(g["length_m"], abs=0.01)
    assert {s["kind"] for s in g["shapes"]} <= {"surface", "member", "pod"}


def test_a_symmetric_design_is_symmetric_with_its_nose_up(tmp_path):
    write_run(tmp_path, "r", OPEN)
    g = glider(tmp_path, "r")
    points = {(round(x, 3), round(y, 3)) for s in g["shapes"] if s["kind"] == "surface" for x, y in s["points"]}
    assert all(any(abs(x + a) < 0.002 and abs(y - b) < 0.002 for a, b in points) for x, y in points)
    # The wing, the widest surface, is ahead of the middle.
    wing = max((s for s in g["shapes"] if s["kind"] == "surface"), key=lambda s: max(abs(p[0]) for p in s["points"]))
    _, _, back, front = bounds(g)
    assert max(p[1] for p in wing["points"]) > (back + front) / 2


def test_the_scored_submission_is_drawn_when_the_workspace_changed_afterwards(tmp_path):
    run = write_run(tmp_path, "r", CHUCK, scored=OPEN)
    frozen = run / "_ledger" / "r_submission"
    frozen.mkdir(parents=True)
    shutil.copyfile(OPEN, frozen / "design.yaml")
    (run / "_ledger" / "ledger_r.json").write_text(json.dumps({"runs": []}), encoding="utf-8")
    write_run(tmp_path, "open", OPEN)
    write_run(tmp_path, "chuck", CHUCK)
    assert glider(tmp_path, "r") == glider(tmp_path, "open") != glider(tmp_path, "chuck")


def test_a_run_without_a_drawing_says_why(tmp_path):
    write_run(tmp_path, "empty", None)
    write_run(tmp_path, "changed", CHUCK, scored=OPEN)
    broken = tmp_path / "broken.yaml"
    broken.write_text("name: [", encoding="utf-8")
    write_run(tmp_path, "broken", broken)
    # Scored, so there was a design, but neither it nor its digest was kept.
    lost = write_run(tmp_path, "lost", None)
    (lost / "eval" / "scorecard.json").write_text(json.dumps({"valid": True}), encoding="utf-8")
    got = build_gliders(tmp_path, ["empty", "changed", "lost", "broken", "gone"])["gliders"]
    assert got == {
        "lost": {"missing": NO_DESIGN},
        "empty": {"missing": NEVER_DESIGNED}, "changed": {"missing": NO_DESIGN},
        "broken": {"missing": NOT_BUILDABLE}, "gone": {"missing": NO_RUN},
    }


def test_an_invalid_design_that_can_be_built_is_drawn(tmp_path):
    raw = yaml.safe_load(OPEN.read_text(encoding="utf-8"))
    raw["launch"]["speed_mps"] = 19.0
    fast = tmp_path / "fast.yaml"
    fast.write_text(yaml.safe_dump(raw), encoding="utf-8")
    run = write_run(tmp_path, "r", fast)
    from gliderbench.mission_control.runs import _load_design_snapshot

    assert not _load_design_snapshot(run / "workspace" / "design.yaml")["valid"]
    assert glider(tmp_path, "r")["shapes"]


@pytest.mark.parametrize("ids", [[], [""], [f"r{i}" for i in range(MAX_RUNS + 1)], ["../r"], ["r/workspace"], ["r\\workspace"], [".."], ["C:"]])
def test_bad_requests_are_refused(tmp_path, ids):
    with pytest.raises(ApiError) as err:
        build_gliders(tmp_path, ids)
    assert err.value.status == 400


def test_over_http(tmp_path):
    runs = tmp_path / "runs"
    write_run(runs, "a", OPEN)
    write_run(runs, "b c", CHUCK)
    srv = create_mission_control_server(runs, "127.0.0.1", 0, start_scheduler=False, endpoints_path=tmp_path / "endpoints.json")
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def get(path: str):
        conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=20)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read())
        finally:
            conn.close()

    try:
        status, data = get("/api/compare/gliders?runs=a,b%20c,gone")
        assert status == 200 and list(data["gliders"]) == ["a", "b c", "gone"]
        assert data["gliders"]["b c"]["shapes"] and data["gliders"]["gone"] == {"missing": NO_RUN}
        assert get("/api/compare/gliders")[0] == 400
        status, data = get("/api/compare/gliders?runs=..%2Fendpoints.json")
        assert status == 400 and data["error"]
    finally:
        srv.shutdown()
        srv.server_close()
