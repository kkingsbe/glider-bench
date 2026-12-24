"""GET /api/compare: editions, columns, cells, improvement curves and waiting runs."""

from __future__ import annotations

import http.client
import json
import threading
from pathlib import Path

import pytest

from compare_fixtures import (
    GPT,
    NOW,
    QWEN,
    QWEN_A,
    QWEN_B,
    conditions,
    cost_block,
    efficiency_points,
    write_demo,
    write_flights,
    write_scored_run,
    write_unfinished_run,
)
from gliderbench.config import BENCHMARK_VERSION
from gliderbench.mission_control.compare import build_compare

N_SEEDS = 20
CURRENT = str(BENCHMARK_VERSION)


@pytest.fixture
def runs(tmp_path) -> Path:
    r = tmp_path / "runs"
    r.mkdir()
    return r


def v2(mode: str = "iterative", start: str = "blank", cls: str = "open", **kw) -> dict:
    return conditions(mode, kw.pop("budget", None), start, design_version=2, construction_class=cls, **kw)


def edition(runs_dir: Path, eid: str = CURRENT) -> dict:
    return next(e for e in build_compare(runs_dir, now=NOW)["editions"] if e["id"] == eid)


def column(ed: dict, **want) -> dict:
    (c,) = [c for c in ed["columns"] if all(c[k] == v for k, v in want.items())]
    return c


def only_cell(runs_dir: Path, **want) -> dict:
    (cell,) = column(edition(runs_dir), **want)["cells"]
    return cell


def write_waiting_run(root: Path, name: str, status: str, cond: dict) -> None:
    d = write_unfinished_run(root, name, cond=cond)
    if status == "queued":
        (d / "live_state.json").unlink()
        run = json.loads((d / "run.json").read_text(encoding="utf-8"))
        run.pop("started_at")
        (d / "run.json").write_text(json.dumps(run), encoding="utf-8")
    else:
        live = json.loads((d / "live_state.json").read_text(encoding="utf-8"))
        live.update(status=status, phase=status, updated_at=NOW - 1)
        (d / "live_state.json").write_text(json.dumps(live), encoding="utf-8")


# ---------------------------------------------------------------------------
# editions, columns and setups
# ---------------------------------------------------------------------------

def test_an_empty_folder_still_has_the_current_version(tmp_path):
    data = build_compare(tmp_path / "missing", now=NOW)
    assert data["benchmark_version"] == BENCHMARK_VERSION and data["generated_at"] == NOW
    assert data["editions"] == [{"id": CURRENT, "label": f"v{CURRENT}", "current": True,
                                 "waiting": {"queued": 0, "running": 0}, "setups": [], "columns": []}]


def test_two_settings_of_one_model_are_two_setups(runs):
    write_scored_run(runs, "a1", model=QWEN, model_config=QWEN_A, score=30.0, cond=v2())
    write_scored_run(runs, "a2", model=QWEN, model_config=dict(reversed(list(QWEN_A.items()))), score=32.0, cond=v2())  # key order differs
    write_scored_run(runs, "b1", model=QWEN, model_config=QWEN_B, score=20.0, cond=v2())
    write_scored_run(runs, "c1", model=QWEN, score=10.0, cond=v2())  # no config
    write_scored_run(runs, "c2", model=QWEN, model_config={}, score=12.0, cond=v2())  # empty is the same as none
    write_scored_run(runs, "d1", model=QWEN, model_config=QWEN_A, score=41.0, cond=v2("one_shot"))
    ed = edition(runs)
    assert [s["model"] for s in ed["setups"]] == [QWEN] * 3
    assert [s["id"] for s in ed["setups"]] == sorted(s["id"] for s in ed["setups"])  # an order that scores can't change
    by_cfg = {json.dumps(s["model_config"], sort_keys=True): s["id"] for s in ed["setups"]}
    cells = {c["setup"]: c for c in column(ed, mode="iterative")["cells"]}
    a = cells[by_cfg[json.dumps(QWEN_A, sort_keys=True)]]
    assert a["mean_m"] == 31.0 and [r["run_id"] for r in a["runs"]] == ["a2", "a1"]  # best first
    assert cells[by_cfg["null"]]["mean_m"] == 11.0
    assert column(ed, mode="one_shot")["cells"][0]["setup"] == a["setup"]  # the same id in every column


def test_classes_modes_starts_settings_and_versions_are_kept_apart(runs):
    for name, cond in {
        "base": v2(), "cls": v2(cls="chuck"), "mode": v2("one_shot"), "start": v2(start="starter"),
        "set": v2(track="thermal"), "ver": v2(benchmark_version=3),
    }.items():
        write_scored_run(runs, name, score=20.0, cond=cond)
    (runs / "_trash").mkdir()
    write_scored_run(runs / "_trash", "ghost", score=99.0)
    data = build_compare(runs, now=NOW)
    assert [(e["id"], e["current"]) for e in data["editions"]] == [(CURRENT, True), ("3", False)]
    where = {(c["class_id"], c["mode"], c["start"], c["settings"]): [r["run_id"] for x in c["cells"] for r in x["runs"]]
             for c in data["editions"][0]["columns"]}
    assert where == {
        ("open", "iterative", "blank", ""): ["base"], ("chuck", "iterative", "blank", ""): ["cls"],
        ("open", "one_shot", "blank", ""): ["mode"], ("open", "iterative", "starter", ""): ["start"],
        ("open", "iterative", "blank", "thermal track"): ["set"],
    }
    assert column(data["editions"][0], class_id="chuck")["class_label"] == "Chuck"


def test_a_version_with_two_design_formats_is_two_editions(runs):
    write_scored_run(runs, "f1", score=20.0, cond=conditions(benchmark_version=1))
    assert [e["id"] for e in build_compare(runs, now=NOW)["editions"]] == [CURRENT, "1"]
    write_scored_run(runs, "f2", score=20.0, cond=v2(benchmark_version=1))
    eds = build_compare(runs, now=NOW)["editions"]
    assert [(e["id"], e["label"]) for e in eds] == [
        (CURRENT, f"v{CURRENT}"), ("1-d2", "v1, design format 2"), ("1-d1", "v1, design format 1")]
    assert [e["columns"][0]["cells"][0]["runs"][0]["run_id"] for e in eds[1:]] == ["f2", "f1"]


def test_settings_name_what_differs_from_the_defaults(runs):
    turns = {**v2(), "max_turns": 40}
    plain = {**v2(), "allow_python": False, "noisy_sensors": True}
    for name, cond in {"a": v2(), "b": turns, "c": v2(budget=8), "d": plain, "e": v2("sample_efficient")}.items():
        write_scored_run(runs, name, score=20.0, cond=cond)
    write_scored_run(runs, "old", score=20.0, no_cond=True)  # saved before conditions were recorded
    got = {c["cells"][0]["runs"][0]["run_id"]: c["settings"] for e in build_compare(runs, now=NOW)["editions"] for c in e["columns"]}
    assert got == {"a": "", "b": "40 turns max", "c": "8 flights", "d": "noisy sensors · no Python tool", "e": "",
                   "old": "conditions inferred"}


# ---------------------------------------------------------------------------
# references and the starter
# ---------------------------------------------------------------------------

def test_reference_and_starter_of_a_class(runs):
    write_scored_run(runs, "blank", score=20.0, cond=v2(cls="chuck"))
    write_scored_run(runs, "start", score=20.0, cond=v2(cls="chuck", start="starter"))
    write_scored_run(runs, "off", score=20.0, cond=v2(cls="foamie", start="starter", track="thermal"))
    ed = edition(runs)
    blank, start = (column(ed, class_id="chuck", start=s) for s in ("blank", "starter"))
    assert blank["reference"] == start["reference"] == {"name": "reference_chuck_v2", "score_m": 33.79}
    assert blank["starter_m"] is None and start["starter_m"] == 5.93
    off = column(ed, class_id="foamie")
    assert off["reference"] is None and off["starter_m"] is None  # measured on the standard track only


def test_a_starter_score_in_a_scorecard_wins(runs):
    vs = {"mean_delta_m": 3.0, "ci95_low_m": 1.0, "ci95_high_m": 5.0, "starter_score_m": 5.5, "starter_intact_score_m": 5.1}
    write_scored_run(runs, "c1", score=20.0, vs_starter=vs, cond=v2(cls="chuck", start="starter"))
    assert column(edition(runs))["starter_m"] == 5.5


def test_older_versions_keep_the_references_measured_in_their_own_winds(runs):
    for v in (BENCHMARK_VERSION, 3, 2, 1):
        write_scored_run(runs, f"v{v}", score=20.0, cond=v2(cls="chuck", start="starter", benchmark_version=v))
    write_scored_run(runs, "classic", score=20.0, cond=conditions(benchmark_version=3))
    write_scored_run(runs, "classic_now", score=20.0, cond=conditions())
    data = build_compare(runs, now=NOW)
    got = {e["id"]: (c["reference"] and c["reference"]["score_m"], c["starter_m"])
           for e in data["editions"] for c in e["columns"] if c["class_id"] == "chuck"}
    assert got == {f"{CURRENT}-d2": (33.79, 5.93), "3-d2": (31.96, 4.77), "2": (31.96, 4.77), "1": (None, None)}
    classic = {e["id"]: c["reference"] for e in data["editions"] for c in e["columns"] if c["class_id"] == "open"}
    assert classic == {f"{CURRENT}-d1": {"name": "classic_balsa", "score_m": 32.27},
                       "3-d1": {"name": "classic_balsa", "score_m": 29.33}}


def test_same_as_starter(runs):
    cond = v2(cls="chuck", start="starter")
    write_scored_run(runs, "s1", model="same", score=5.93, cond=cond)
    write_scored_run(runs, "s2", model="same", score=5.9305, cond=cond)
    write_scored_run(runs, "d1", model="moved", score=5.93, cond=cond)
    write_scored_run(runs, "d2", model="moved", score=5.94, cond=cond)
    write_scored_run(runs, "i1", model="broke", score=5.93, cond=cond)
    write_scored_run(runs, "i2", model="broke", valid=False, cond=cond)
    write_scored_run(runs, "b1", model="same", score=5.93, cond=v2(cls="chuck"))  # began from nothing
    ed = edition(runs)
    name = {s["id"]: s["model"] for s in ed["setups"]}
    assert {name[c["setup"]]: c["same_as_starter"] for c in column(ed, start="starter")["cells"]} == {
        "same": True, "moved": False, "broke": False}
    assert column(ed, start="blank")["cells"][0]["same_as_starter"] is False


# ---------------------------------------------------------------------------
# cells
# ---------------------------------------------------------------------------

def test_an_invalid_design_counts_as_zero(runs):
    write_scored_run(runs, "ok", score=30.0, cond=v2())
    write_scored_run(runs, "bad", valid=False, score=7.0, cond=v2())
    cell = only_cell(runs)
    assert cell["mean_m"] == 15.0 and cell["n_invalid"] == 1
    assert [(r["run_id"], r["valid"], r["score_m"]) for r in cell["runs"]] == [("ok", True, 30.0), ("bad", False, 0.0)]


def test_the_interval_needs_three_runs(runs):
    for i, s in enumerate((20.0, 22.0)):
        write_scored_run(runs, f"x{i}", score=s, cond=v2())
    assert only_cell(runs)["plus_minus_m"] is None
    write_scored_run(runs, "x2", score=24.0, cond=v2())
    cell = only_cell(runs)
    assert cell["mean_m"] == 22.0 and cell["plus_minus_m"] == pytest.approx(4.303 * 2.0 / 3 ** 0.5, abs=1e-3)


def test_time_tokens_and_price(runs):
    write_scored_run(runs, "api", score=30.0, elapsed_s=100.0, cond=v2(), cost=cost_block("complete", 0.50, "api", 1000, 500, 10, 40.0))
    write_scored_run(runs, "nousage", score=25.0, elapsed_s=None, cond=v2(), cost=cost_block("unpriced", None, None, 0, 0, 0, 20.0))
    write_scored_run(runs, "plain", score=20.0, elapsed_s=300.0, cond=v2(), kind="recovered", flights_used=7)
    cell = only_cell(runs)
    assert (cell["wall_s"], cell["tokens"], cell["usd"]) == (200.0, 1500, 0.5)  # each over the runs that have it
    api, nousage, plain = cell["runs"]
    assert (api["wall_s"], api["tokens"], api["usd"]) == (100.0, 1500, 0.5)
    assert (nousage["wall_s"], nousage["tokens"], nousage["usd"]) == (None, None, None)
    assert (plain["submission_kind"], plain["flights_used"], plain["flight_budget"]) == ("recovered", 7, 20)


# ---------------------------------------------------------------------------
# improvement curves
# ---------------------------------------------------------------------------

def steps(curve: list[dict]) -> list[tuple]:
    return [(p["flights"], p["score_m"], p["flying"]) for p in curve]


def test_a_curve_ends_at_the_score_of_a_run_that_stopped_between_checkpoints(runs):
    write_scored_run(runs, "a", score=25.0, cond=v2(), flights_used=7, efficiency=efficiency_points(9.0, {1: 10.0, 5: 18.0, 10: None, 20: None}))
    assert steps(only_cell(runs)["curve"]) == [(1, 10.0, True), (5, 18.0, True), (10, 25.0, False), (20, 25.0, False)]


def test_a_curve_is_flying_up_to_the_last_flight(runs):
    write_scored_run(runs, "a", score=25.0, cond=v2(), flights_used=20, efficiency=efficiency_points(9.0, {1: 10.0, 5: 18.0, 10: 21.0, 20: 24.0}))
    assert steps(only_cell(runs)["curve"])[-2:] == [(10, 21.0, True), (20, 25.0, True)]


@pytest.mark.parametrize("valid,score", [(True, 12.0), (False, 0.0)])
def test_a_curve_of_a_run_that_never_flew_or_is_invalid_ends_at_its_score(runs, valid, score):
    write_scored_run(runs, "a", score=12.0, valid=valid, cond=v2(), flights_used=0 if valid else 5,
                     efficiency=[] if valid else efficiency_points(9.0, {1: 10.0, 5: 11.0}))
    cell = only_cell(runs)
    assert cell["mean_m"] == score and cell["curve"][-1] == {"flights": 20, "score_m": score, "flying": False}
    assert all(p["score_m"] == score for p in cell["curve"] if not p["flying"])


def test_a_curve_averages_runs_that_stopped_at_different_times(runs):
    eff = lambda *s: efficiency_points(9.0, dict(zip((1, 5, 10, 20), s)))  # noqa: E731
    write_scored_run(runs, "a", score=30.0, cond=v2(), flights_used=20, efficiency=eff(12.0, 20.0, 25.0, 30.0))
    write_scored_run(runs, "b", score=21.0, cond=v2(), flights_used=6, efficiency=eff(9.0, 14.0, None, None))
    write_scored_run(runs, "c", score=0.0, valid=False, cond=v2(), flights_used=1, efficiency=eff(6.0, None, None, None))
    cell = only_cell(runs)
    assert cell["mean_m"] == 17.0
    # c holds its invalid design from its only flight on, and b its 21 m from its sixth
    assert steps(cell["curve"]) == [(1, 7.0, True), (5, round(34 / 3, 4), True), (10, round(46 / 3, 4), True), (20, 17.0, True)]


def test_a_checkpoint_a_flying_run_has_no_score_for_is_left_out(runs):
    write_scored_run(runs, "a", score=30.0, cond=v2(), flights_used=15, efficiency=efficiency_points(9.0, {1: 12.0, 10: 25.0}))
    assert [p["flights"] for p in only_cell(runs)["curve"]] == [1, 10, 20]


def test_only_a_starter_curve_has_a_point_at_zero_flights(runs):
    eff = efficiency_points(9.0, {1: 10.0, 5: 11.0, 10: 12.0, 20: 13.0})
    write_scored_run(runs, "s", score=13.0, cond=v2(start="starter"), flights_used=20, efficiency=eff)
    write_scored_run(runs, "b", score=13.0, cond=v2(), flights_used=20, efficiency=eff)
    assert steps(only_cell(runs, start="starter")["curve"])[0] == (0, 23.24, True)
    assert only_cell(runs, start="blank")["curve"][0]["flights"] == 1


def test_no_curve_for_one_shot_or_unknown_flights(runs):
    write_scored_run(runs, "o", score=13.0, cond=v2("one_shot"), flights_used=0)
    write_scored_run(runs, "u", score=13.0, cond=v2(), flights_used=None)
    assert only_cell(runs, mode="one_shot")["curve"] is None and only_cell(runs, mode="iterative")["curve"] is None


def test_a_curve_ends_at_a_budget_that_is_no_checkpoint(runs):
    write_scored_run(runs, "a", score=13.0, cond=v2(budget=8), flights_used=8, efficiency=efficiency_points(9.0, {1: 10.0, 5: 11.0}))
    assert steps(only_cell(runs)["curve"]) == [(1, 10.0, True), (5, 11.0, True), (8, 13.0, True)]


# ---------------------------------------------------------------------------
# landings and single-run curves
# ---------------------------------------------------------------------------

def test_landings_are_in_seed_order_with_distance_side_and_break(runs):
    d = write_scored_run(runs, "a", cond=v2(), seed_scores=[10.0, -3.5, 12.0], breaks=[False, False, True],
                         seed_sides=[0.5, -2.0, 27.0])
    summary = json.loads((d / "run_summary.json").read_text(encoding="utf-8"))
    summary["scorecard"]["seed_results"].reverse()
    (d / "run_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    assert only_cell(runs)["runs"][0]["landings"] == [
        {"seed": 1, "x_m": 10.0, "y_m": 0.5, "broke": False},
        {"seed": 2, "x_m": -3.5, "y_m": -2.0, "broke": False},  # behind the thrower: as measured, though it scores 0
        {"seed": 3, "x_m": 12.0, "y_m": 27.0, "broke": True},
    ]


def test_an_invalid_run_has_no_landings_and_no_side_position_is_zero(runs):
    write_scored_run(runs, "ok", score=30.0, cond=v2())  # rows without y_land_m
    write_scored_run(runs, "bad", valid=False, score=7.0, cond=v2())
    ok, bad = only_cell(runs)["runs"]
    assert len(ok["landings"]) == N_SEEDS and {p["y_m"] for p in ok["landings"]} == {0.0}
    assert bad["landings"] == []


def test_a_cell_of_one_run_has_that_runs_curve(runs):
    write_scored_run(runs, "a", cond=v2(), seed_scores=[25.0, 25.0, 25.00001], flights_used=7,
                     efficiency=efficiency_points(9.0, {1: 10.0, 5: 18.0}))
    cell = only_cell(runs)
    assert cell["runs"][0]["curve"] == cell["curve"] and cell["curve"][-1]["score_m"] == cell["mean_m"]


def test_each_of_several_runs_keeps_its_own_curve(runs):
    write_scored_run(runs, "a", score=30.0, cond=v2(), flights_used=20,
                     efficiency=efficiency_points(9.0, {1: 12.0, 5: 20.0, 10: 25.0, 20: 30.0}))
    write_scored_run(runs, "b", score=20.0, cond=v2(), flights_used=6, efficiency=efficiency_points(9.0, {1: 9.0, 5: 14.0}))
    cell = only_cell(runs)
    a, b = cell["runs"]
    assert steps(a["curve"]) == [(1, 12.0, True), (5, 20.0, True), (10, 25.0, True), (20, 30.0, True)]
    assert steps(b["curve"]) == [(1, 9.0, True), (5, 14.0, True), (10, 20.0, False), (20, 20.0, False)]
    assert cell["curve"][-1]["score_m"] == 25.0


def test_no_run_has_a_curve_where_the_cell_has_none(runs):
    write_scored_run(runs, "o", score=13.0, cond=v2("one_shot"), flights_used=0)
    write_scored_run(runs, "u", score=13.0, cond=v2(), flights_used=None)
    write_scored_run(runs, "k", score=13.0, cond=v2(), flights_used=4)
    assert only_cell(runs, mode="one_shot")["runs"][0]["curve"] is None
    assert [r["curve"] for r in only_cell(runs, mode="iterative")["runs"]] == [None, None]


# ---------------------------------------------------------------------------
# waiting runs
# ---------------------------------------------------------------------------

def test_waiting_runs_are_counted_under_their_version(runs):
    write_scored_run(runs, "old", score=20.0, cond=v2(benchmark_version=3))
    for name, status, cond in (("q1", "queued", v2()), ("q2", "queued", v2(cls="chuck")), ("r1", "running", v2()),
                               ("r2", "starting", v2()), ("q3", "queued", v2(benchmark_version=3))):
        write_waiting_run(runs, name, status, cond)
    for status in ("stopped", "failed", "interrupted"):
        write_unfinished_run(runs, status, status=status, cond=v2())
    assert {e["id"]: e["waiting"] for e in build_compare(runs, now=NOW)["editions"]} == {
        CURRENT: {"queued": 2, "running": 2}, "3": {"queued": 1, "running": 0}}


def test_a_waiting_run_without_a_version_belongs_to_version_one(runs):
    write_scored_run(runs, "f1", score=20.0, cond=conditions(benchmark_version=1))
    write_scored_run(runs, "f2", score=20.0, cond=v2(benchmark_version=1))
    write_waiting_run(runs, "q", "queued", v2(benchmark_version=1))
    assert {e["id"]: e["waiting"]["queued"] for e in build_compare(runs, now=NOW)["editions"]} == {CURRENT: 0, "1-d2": 1, "1-d1": 0}


# ---------------------------------------------------------------------------
# through the real HTTP handler
# ---------------------------------------------------------------------------

@pytest.fixture
def server(tmp_path):
    from gliderbench.mission_control import create_mission_control_server

    runs_dir = tmp_path / "runs"
    srv = create_mission_control_server(runs_dir, "127.0.0.1", 0, start_scheduler=False, endpoints_path=tmp_path / "endpoints.json")
    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    t.start()
    yield srv, runs_dir
    srv.shutdown()
    srv.server_close()


def http_get(srv, path: str):
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=20)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read()
        return resp.status, json.loads(body)
    finally:
        conn.close()


def test_http_compare_ignores_its_query(server):
    srv, runs_dir = server
    write_scored_run(runs_dir, "a", model="m1", score=20.0, cond=v2())
    write_scored_run(runs_dir, "b", model="m2", score=22.0, cond=v2())
    st, data = http_get(srv, "/api/compare")
    assert st == 200 and data["benchmark_version"] == BENCHMARK_VERSION and len(data["editions"][0]["setups"]) == 2
    st, narrowed = http_get(srv, "/api/compare?runs=a&view=archive")
    assert st == 200 and narrowed["editions"] == data["editions"]
    # the server guard applies like for every other route
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
    conn.putrequest("GET", "/api/compare", skip_host=True)
    conn.putheader("Host", "evil.example")
    conn.endheaders()
    assert conn.getresponse().status == 403
    conn.close()


def test_demo_dataset_loads_everywhere(server):
    srv, runs_dir = server
    info = write_demo(runs_dir)
    st, listed = http_get(srv, "/api/runs")
    assert st == 200 and len(listed["runs"]) == len(info["scored"]) + len(info["unfinished"])
    assert {r["status"] for r in listed["runs"]} == {"completed", "stopped", "failed"}  # nothing a server would start
    rid = info["scored"][0]
    st, state = http_get(srv, f"/api/run/{rid}/state")
    assert st == 200 and state["meta"]["status"] == "completed" and state["scorecard"]["valid"] is True
    st, data = http_get(srv, "/api/compare")
    assert st == 200 and [e["id"] for e in data["editions"]] == [CURRENT, "2"]
    assert {c["settings"] for c in data["editions"][1]["columns"]} == {"", "40 turns max"}
    ed = data["editions"][0]
    assert len(ed["setups"]) == 7 and len(ed["columns"]) == 12  # three classes, two modes, two starts
    cells = [c for col in ed["columns"] for c in col["cells"]]
    assert {len(c["runs"]) for c in cells} == {1, 2, 3}
    assert any(c["same_as_starter"] for c in cells) and any(c["n_invalid"] == len(c["runs"]) for c in cells)
    assert any(0 < c["n_invalid"] < len(c["runs"]) for c in cells)
    for c in cells:
        assert c["curve"] is None or c["curve"][-1]["score_m"] == c["mean_m"]
    full = column(ed, class_id="open", mode="iterative", start="starter")["cells"]
    assert len(full) == 7 and all(len(c["runs"]) == 3 for c in full)
    assert {c["n_invalid"] for c in full} >= {1, 3}
    landed = [p for c in cells for r in c["runs"] for p in r["landings"]]
    assert any(p["x_m"] < 0 for p in landed) and any(abs(p["y_m"]) > 13 for p in landed)
    got = {r["run_id"]: http_get(srv, f"/api/compare/tracks?runs={r['run_id']}")[1]["tracks"][r["run_id"]]
           for c in full for r in c["runs"] if r["valid"]}
    assert any("missing" in t for t in got.values())
    assert {len(t["flights"]) for t in got.values() if "flights" in t} == {N_SEEDS, N_SEEDS - 6}
    assert http_get(srv, "/api/compare/gliders?runs=" + next(iter(got)))[1]["gliders"][next(iter(got))]["shapes"]
    assert http_get(srv, f"/api/run/{next(iter(got))}/held-out/1")[0] == 200


# ---------------------------------------------------------------------------
# the sweep dashboard uses the same grouping
# ---------------------------------------------------------------------------

def test_dashboard_splits_settings_variants(tmp_path):
    from gliderbench.dashboard import generate_leaderboard_dashboard

    runs_dir = tmp_path / "runs"
    for i, s in enumerate((30.0, 32.0)):
        write_scored_run(runs_dir, f"a{i}", model=QWEN, model_config=QWEN_A, score=s)
    write_scored_run(runs_dir, "b0", model=QWEN, model_config=QWEN_B, score=20.0)
    write_scored_run(runs_dir, "g0", model=GPT, score=25.0)
    out = generate_leaderboard_dashboard(runs_dir, tmp_path / "dash")
    assert "__DASH_PAYLOAD__" not in out.read_text(encoding="utf-8")
    payload = json.loads((tmp_path / "dash" / "dashboard_data.json").read_text(encoding="utf-8"))
    assert len(payload["groups"]) == 1
    g = payload["groups"][0]
    models = g["models"]
    assert len(models) == 3
    names = [m["model"] for m in models]
    assert len(set(names)) == 3 and sum(1 for n in names if n.startswith(QWEN)) == 2
    assert any("ctx 49152" in n for n in names) and any("ctx 16384" in n for n in names)
    assert {m["model_id"] for m in models} == {QWEN, GPT}
    top = models[0]
    assert top["n_runs"] == 2 and top["mean"] == 31.0 and "mean_usd" in top and "pareto" in top
    assert [e["id"] for e in g["entries"]] == ["a1", "a0", "g0", "b0"]
    assert all(not k.startswith("_") for e in payload["entries"] for k in e)

    # the dashboard and Compare agree on the groups and setups
    ed = next(e for e in build_compare(runs_dir, now=NOW)["editions"] if e["columns"])
    (col,) = ed["columns"]
    assert {c["setup"]: (c["mean_m"], len(c["runs"])) for c in col["cells"]} == {
        m["model_group"]: (m["mean"], m["n_runs"]) for m in models}
