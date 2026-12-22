"""Held-out flights: saved by the worker as they land, replayed in Mission Control, and flown again for older runs."""

from __future__ import annotations

import http.client
import json
import shutil
import threading
from dataclasses import replace
from pathlib import Path

import pytest

from gliderbench.held_out_flights import HeldOutFlightRecorder, index_path
from gliderbench.mission_control import held_out
from gliderbench.mission_control.held_out import HeldOutReplayError, load_held_out_replay
from gliderbench.mission_control.runs import _practice_wind, build_flights_part, flights_fingerprint
from gliderbench.mission_control.server import create_mission_control_server
from gliderbench.scoring import evaluate_design
from gliderbench.seeds import HELD_OUT_SEEDS

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "examples" / "starter_chuck_v2.yaml"
SEEDS = HELD_OUT_SEEDS[:2]


def wjson(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def recorder_for(run: Path, write_json=wjson) -> HeldOutFlightRecorder:
    return HeldOutFlightRecorder(run, DESIGN, SEEDS, track="standard", split="val", write_json=write_json)


@pytest.fixture(scope="module")
def scored(tmp_path_factory) -> tuple[Path, dict]:
    """A run that saved its two held-out flights, and its scorecard."""
    run = tmp_path_factory.mktemp("held_out") / "saved"
    card = evaluate_design(DESIGN, seeds=SEEDS, sim_fn=recorder_for(run)).to_dict()
    card.update(track="standard", split="val")
    wjson(run / "eval" / "scorecard.json", card)
    (run / "workspace").mkdir()
    shutil.copyfile(DESIGN, run / "workspace" / "design.yaml")
    return run, card


@pytest.fixture
def old_run(scored, tmp_path) -> Path:
    """The same run as an older version left it: scores and the design, no flights."""
    run = tmp_path / "runs" / "old"
    shutil.copytree(scored[0], run)
    shutil.rmtree(run / "eval" / "flights")
    return run


def test_recording_does_not_change_the_score(scored):
    plain = evaluate_design(DESIGN, seeds=SEEDS).to_dict()
    assert plain["seed_results"] == scored[1]["seed_results"]
    assert plain["simulator_fingerprint"] == scored[1]["simulator_fingerprint"]


def test_a_flight_that_cannot_be_saved_is_still_scored(tmp_path, scored):
    def full_disk(path, data):
        raise OSError("no space left on device")

    card = evaluate_design(DESIGN, seeds=SEEDS[:1], sim_fn=recorder_for(tmp_path / "r", full_disk))
    assert card.seed_results[0].x_land_m == scored[1]["seed_results"][0]["x_land_m"]


def test_list_has_every_scored_flight_with_its_path(scored):
    run, card = scored
    flights = build_flights_part(run, "saved")["held_out"]
    assert [(f["index"], f["wind"], f["saved"]) for f in flights] == [(1, "calm_dead_air", True), (2, "calm_light_drift", True)]
    assert flights[0]["x_land_m"] == pytest.approx(card["seed_results"][0]["x_land_m"], abs=1e-3)
    assert 2 < len(flights[0]["points"]) <= 48
    assert flights[0]["points"][-1][0] == pytest.approx(flights[0]["x_land_m"], abs=0.01)


def test_flights_are_listed_as_they_land(tmp_path):
    run = tmp_path / "live"
    seen, prints = [], []

    def write(path, data):
        wjson(path, data)
        seen.append([f["index"] for f in build_flights_part(run, "live")["held_out"]])
        prints.append(flights_fingerprint(run))

    evaluate_design(DESIGN, seeds=SEEDS, sim_fn=recorder_for(run, write))
    assert seen == [[1], [1, 2]]
    assert len(set(prints)) == 2  # so the live stream sends each one
    assert load_held_out_replay(run, 2)["source"] == "saved"  # watchable before there is a scorecard
    recorder_for(run)  # scored again into the same folder: the old flights are gone from the list
    assert not index_path(run).exists() and build_flights_part(run, "live")["held_out"] == []


def test_flown_again_is_the_flight_that_was_saved(scored, old_run):
    assert [f["saved"] for f in build_flights_part(old_run, "old")["held_out"]] == [False, False]
    saved, again = load_held_out_replay(scored[0], 2), load_held_out_replay(old_run, 2)
    assert (saved["source"], again["source"]) == ("saved", "reflown")
    for key in ("kind", "index", "wind", "regime", "frames", "events", "wind_probes", "mesh", "design_name", "termination"):
        assert saved[key] == again[key], key
    assert saved["mesh"] and len(saved["wind_probes"]) == len(saved["frames"]) > 10
    assert not (old_run / "eval" / "flights").exists()  # a finished run's folder is left as it was


def test_flown_again_once(old_run, monkeypatch):
    calls = []
    monkeypatch.setattr(held_out, "_refly", lambda *a: calls.append(a) or {"source": "reflown"})
    assert load_held_out_replay(old_run, 1) is load_held_out_replay(old_run, 1)
    assert len(calls) == 1


def test_a_different_landing_is_refused(old_run):
    path = old_run / "eval" / "scorecard.json"
    card = json.loads(path.read_text(encoding="utf-8"))
    card["seed_results"][0]["x_land_m"] += 0.5
    wjson(path, card)
    with pytest.raises(HeldOutReplayError, match="simulator has changed") as err:
        load_held_out_replay(old_run, 1)
    assert err.value.status == 409 and "Scorecard tab" not in str(err.value)
    (old_run / "eval" / "replays").mkdir()
    (old_run / "eval" / "replays" / "best_01_calm_dead_air.html").write_text("x", encoding="utf-8")
    held_out._REFLOWN.clear()
    with pytest.raises(HeldOutReplayError, match="Scorecard tab links its original replay"):
        load_held_out_replay(old_run, 1)


def test_saved_flights_of_another_evaluation_are_not_shown_as_scored(scored, tmp_path):
    run = tmp_path / "mixed"
    shutil.copytree(scored[0], run)
    path = run / "eval" / "scorecard.json"
    card = json.loads(path.read_text(encoding="utf-8"))
    card["seed_results"][0]["x_land_m"] += 0.5
    wjson(path, card)
    assert [f["saved"] for f in build_flights_part(run, "mixed")["held_out"]] == [False, True]
    with pytest.raises(HeldOutReplayError, match="simulator has changed"):
        load_held_out_replay(run, 1)


def test_refusals(old_run):
    design = old_run / "workspace" / "design.yaml"
    text = design.read_text(encoding="utf-8")
    path = old_run / "eval" / "scorecard.json"
    card = json.loads(path.read_text(encoding="utf-8"))

    design.write_text(text + "\n# edited after it was scored\n", encoding="utf-8")
    with pytest.raises(HeldOutReplayError, match="neither was the design"):
        load_held_out_replay(old_run, 1)

    held_out._REFLOWN.clear()
    design.write_text("name: [", encoding="utf-8")
    wjson(path, {**card, "design_sha256": None})
    with pytest.raises(HeldOutReplayError, match="can't read the design"):
        load_held_out_replay(old_run, 1)

    wjson(path, {**card, "seed_results": [{**card["seed_results"][0], "seed": 999}]})
    with pytest.raises(HeldOutReplayError, match="wind isn't available"):
        load_held_out_replay(old_run, 1)

    wjson(path, {"valid": False, "seed_results": []})
    assert build_flights_part(old_run, "old")["held_out"] == []
    with pytest.raises(HeldOutReplayError) as err:
        load_held_out_replay(old_run, 1)
    assert err.value.status == 404


def test_an_older_run_is_shown_in_the_faster_wind_it_was_scored_in(tmp_path):
    """Benchmark version 4 slowed the standard track's winds. A run from before it keeps its own."""
    now = next(s for s in HELD_OUT_SEEDS if s.seed_id == 19)
    then = replace(now, mean_speed_mps=6.2)
    run = tmp_path / "runs" / "v3"
    card = evaluate_design(DESIGN, seeds=[then]).to_dict()
    card.update(track="standard", split="val")
    wjson(run / "eval" / "scorecard.json", card)
    (run / "workspace").mkdir()
    shutil.copyfile(DESIGN, run / "workspace" / "design.yaml")
    replay = load_held_out_replay(run, 19)
    assert replay["source"] == "reflown"
    x, y, z, *wind = replay["wind_probes"][0][0]
    assert wind == pytest.approx(then.to_wind_field().sample([x, y, z], 0.0), abs=0.01)
    assert wind != pytest.approx(now.to_wind_field().sample([x, y, z], 0.0), abs=0.5)


@pytest.mark.parametrize("version,crosswind,gusty", [(None, 3.5, 5.5), (3, 3.5, 5.5), (4, 2.5, 2.7)])
def test_test_flights_are_shown_in_the_practice_wind_of_their_version(tmp_path, version, crosswind, gusty):
    wjson(tmp_path / "live_state.json", {"benchmark_version": version} if version else {})
    assert _practice_wind(tmp_path, {}, "crosswind").mean_speed_mps == crosswind
    assert _practice_wind(tmp_path, {}, "gusty").mean_speed_mps == gusty
    assert _practice_wind(tmp_path, {}, "light_breeze").mean_speed_mps == 2.2
    assert _practice_wind(tmp_path, {}, "storm") is None  # the profile is gone


def test_route(scored, tmp_path):
    server = create_mission_control_server(
        scored[0].parent, "127.0.0.1", 0, start_scheduler=False, endpoints_path=tmp_path / "endpoints.json"
    )
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def get(path):
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read())
        finally:
            conn.close()

    try:
        status, body = get("/api/run/saved/held-out/1")
        assert status == 200 and body["kind"] == "held_out" and body["wind"] == "calm_dead_air"
        assert get("/api/run/saved/held-out/77") == (404, {"error": "This run has no held-out flight 77."})
        assert get("/api/run/saved/held-out/x")[0] == 400
        assert get("/api/run/nope/held-out/1")[0] == 404
    finally:
        server.shutdown()
        server.server_close()
