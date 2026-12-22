"""GET /api/compare: grouping by conditions and model group, statistics, selection, pairs."""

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
    write_scored_run,
    write_unfinished_run,
)
from gliderbench.config import BENCHMARK_VERSION
from gliderbench.mission_control.compare import build_compare

N_SEEDS = 20


@pytest.fixture
def runs(tmp_path) -> Path:
    r = tmp_path / "runs"
    r.mkdir()
    return r


def compare(runs_dir: Path, sel: str | None = None) -> dict:
    return build_compare(runs_dir, sel, now=NOW)


def group_of(data: dict, mode: str) -> dict:
    return next(g for g in data["groups"] if g["conditions"]["mode"] == mode)


def model_of(group: dict, model: str, config=None) -> dict:
    return next(m for m in group["models"] if m["model"] == model and m["model_config"] == config)


def test_groups_by_conditions(runs):
    write_scored_run(runs, "a1", model="m1", score=20.0)
    write_scored_run(runs, "a2", model="m1", score=22.0)
    write_scored_run(runs, "b1", model="m1", score=30.0, cond=conditions("one_shot", 0, "blank"))
    write_scored_run(runs, "old", model="m1", score=10.0, no_cond=True)  # no recorded conditions
    (runs / "_trash").mkdir()
    write_scored_run(runs / "_trash", "ghost", score=99.0)

    data = compare(runs)
    keys = [g["key"] for g in data["groups"]]
    assert len(keys) == 3 and keys[-1].endswith("|legacy")  # legacy last
    assert data["groups"][0]["conditions"]["mode"] == "iterative" and len(data["groups"][0]["runs"]) == 2  # more runs first
    legacy = data["groups"][-1]
    assert legacy["legacy"] is True and legacy["starter"] is None
    one_shot = group_of(data, "one_shot")
    assert one_shot["iterative"] is False and group_of(data, "iterative")["iterative"] is True
    assert one_shot["label"] == "design v1 · standard track · val split · one_shot (0 flights) · 100 turns max · blank-slate start"
    assert [r["run_id"] for r in one_shot["runs"]] == ["b1"]
    assert data["selection"] == {"requested": None, "missing": [], "unscored": []}
    assert {r["run_id"] for g in data["groups"] for r in g["runs"]} == {"a1", "a2", "b1", "old"}


def test_group_seeds_regimes_reference_and_starter(runs):
    vs = {"mean_delta_m": 3.0, "ci95_low_m": 1.0, "ci95_high_m": 5.0, "starter_score_m": 18.2, "starter_intact_score_m": 17.9}
    write_scored_run(runs, "a1", score=20.0, vs_starter=vs)
    write_scored_run(runs, "t1", score=20.0, cond=conditions(design_version=2))
    write_scored_run(runs, "th1", score=20.0, cond=conditions(track="thermal"))
    data = compare(runs)
    g = next(g for g in data["groups"] if g["conditions"]["design_version"] == 1 and g["conditions"]["track"] == "standard")
    assert len(g["seeds"]) == N_SEEDS and g["seeds"][0] == {"seed_id": 1, "name": "calm_dead_air", "regime": "calm"}
    assert g["regimes"][:4] == ["calm", "mild_axial", "crosswind", "gusty_turbulence"]
    assert g["reference"] == {"name": "classic_balsa", "score_m": 32.27}
    assert g["starter"] == {"score_m": 18.2, "intact_score_m": 17.9}
    other = {g["conditions"]["design_version"]: g for g in data["groups"] if g["conditions"]["track"] == "standard"}
    assert other[2]["reference"] == {"name": "reference_open_v2", "score_m": 56.14}  # the open class's own reference
    assert next(g for g in data["groups"] if g["conditions"]["track"] == "thermal")["reference"] is None
    run = g["runs"][0]
    assert len(run["seed_scores_m"]) == N_SEEDS and len(run["seed_breaks"]) == N_SEEDS


def test_variants_are_never_pooled(runs):
    write_scored_run(runs, "a1", model=QWEN, model_config=QWEN_A, score=30.0)
    write_scored_run(runs, "a2", model=QWEN, model_config=dict(reversed(list(QWEN_A.items()))), score=32.0)  # key order differs
    write_scored_run(runs, "b1", model=QWEN, model_config=QWEN_B, score=20.0)
    write_scored_run(runs, "c1", model=QWEN, score=10.0)  # no config
    write_scored_run(runs, "c2", model=QWEN, model_config={}, score=12.0)  # empty config is the same as none
    write_scored_run(runs, "d1", model=QWEN, score=40.0, cond=conditions("one_shot", 0, "blank"))
    write_scored_run(runs, "d2", model=QWEN, model_config=QWEN_A, score=41.0, cond=conditions("one_shot", 0, "blank"))
    data = compare(runs)
    it = group_of(data, "iterative")
    assert len(it["models"]) == 3
    a, b, c = model_of(it, QWEN, QWEN_A), model_of(it, QWEN, QWEN_B), model_of(it, QWEN, None)
    assert sorted(a["run_ids"]) == ["a1", "a2"] and a["score"]["mean"] == 31.0
    assert b["run_ids"] == ["b1"] and sorted(c["run_ids"]) == ["c1", "c2"]
    assert len({a["id"], b["id"], c["id"]}) == 3 and all(m["id"].startswith("mg-") and len(m["id"]) == 11 for m in (a, b, c))
    assert [m["score"]["mean"] for m in it["models"]] == [31.0, 20.0, 11.0]  # sorted by mean
    # the same model group has the same id in every condition group, and colours follow the ids
    assert model_of(group_of(data, "one_shot"), QWEN, QWEN_A)["id"] == a["id"]
    colors = {m["id"]: m["color_index"] for g in data["groups"] for m in g["models"]}
    assert sorted(colors.values()) == [0, 1, 2] and [i for i, _ in sorted(colors.items())] == sorted(colors)
    assert {r["model_group"] for r in it["runs"]} == {a["id"], b["id"], c["id"]}
    assert [r["model_group"] for r in it["runs"]][:2] == [a["id"]] * 2  # runs follow model order, score desc
    assert [r["run_id"] for r in it["runs"] if r["model_group"] == a["id"]] == ["a2", "a1"]


def test_invalid_design_counts_as_zero(runs):
    write_scored_run(runs, "ok", model="m", score=30.0)
    write_scored_run(runs, "bad", model="m", valid=False, score=7.0)
    data = compare(runs)
    g = group_of(data, "iterative")
    m = g["models"][0]
    assert m["score"]["mean"] == 15.0 and m["score"]["n"] == 2 and m["score"]["min"] == 0.0
    assert m["valid_rate"] == 0.5 and m["mean_intact_m"] == 15.0
    bad = next(r for r in g["runs"] if r["run_id"] == "bad")
    assert bad["valid"] is False and bad["score_m"] == 0.0 and bad["raw_score_m"] == 7.0
    assert bad["seed_scores_m"] is None and bad["seed_breaks"] is None


def test_ci_needs_three_runs(runs):
    for i, s in enumerate((20.0, 22.0, 24.0)):
        write_scored_run(runs, f"x{i}", model="three", score=s)
    for i, s in enumerate((20.0, 22.0)):
        write_scored_run(runs, f"y{i}", model="two", score=s)
    write_scored_run(runs, "z0", model="one", score=20.0)
    g = group_of(compare(runs), "iterative")
    three, two, one = (next(m for m in g["models"] if m["model"] == n)["score"] for n in ("three", "two", "one"))
    assert three["n"] == 3 and three["mean"] == 22.0 and three["std"] == pytest.approx(2.0)
    assert three["ci95_low"] == pytest.approx(22.0 - 4.303 * 2.0 / 3 ** 0.5, abs=1e-3)
    assert three["ci95_high"] == pytest.approx(22.0 + 4.303 * 2.0 / 3 ** 0.5, abs=1e-3)
    assert (three["min"], three["max"]) == (20.0, 24.0)
    assert two["ci95_low"] is None and two["ci95_high"] is None and two["std"] == pytest.approx(1.414, abs=1e-3)
    assert one["std"] is None and one["ci95_low"] is None and one["mean"] == 20.0


def test_efficiency_mean_needs_two_curves(runs):
    curve = lambda start, end: efficiency_points(start, {1: start + 1, 5: end - 1, 10: end, 20: None})  # noqa: E731
    write_scored_run(runs, "e1", model="two", score=20.0, efficiency=curve(10.0, 20.0))
    write_scored_run(runs, "e2", model="two", score=24.0, efficiency=curve(12.0, 24.0))
    write_scored_run(runs, "e3", model="one-curve", score=20.0, efficiency=curve(10.0, 20.0))
    write_scored_run(runs, "e4", model="one-curve", score=20.0, efficiency=[])
    g = group_of(compare(runs), "iterative")
    two = next(m for m in g["models"] if m["model"] == "two")
    assert two["efficiency_mean"] == [
        {"flights": 0, "score_m": 11.0, "n": 2}, {"flights": 1, "score_m": 12.0, "n": 2},
        {"flights": 5, "score_m": 21.0, "n": 2}, {"flights": 10, "score_m": 22.0, "n": 2},
    ]
    assert next(m for m in g["models"] if m["model"] == "one-curve")["efficiency_mean"] is None
    r1 = next(r for r in g["runs"] if r["run_id"] == "e1")
    assert r1["efficiency"] == [{"flights": 0, "score_m": 10.0}, {"flights": 1, "score_m": 11.0}, {"flights": 5, "score_m": 19.0}, {"flights": 10, "score_m": 20.0}]
    assert next(r for r in g["runs"] if r["run_id"] == "e4")["efficiency"] == []
    assert g["checkpoints"] == [0, 1, 5, 10]


def test_cost_rules(runs):
    write_scored_run(runs, "api", model="m", score=30.0, elapsed_s=100.0,
                     cost=cost_block("complete", 0.50, "api", 1000, 500, 10, 40.0))
    write_scored_run(runs, "lb", model="m", score=20.0, elapsed_s=200.0,
                     cost=cost_block("lower_bound", 0.10, "api", 2000, 500, 10, 60.0))
    write_scored_run(runs, "unpriced", model="m", score=25.0, elapsed_s=300.0,
                     cost=cost_block("unpriced", None, None, 100, 100, 5, 80.0))
    write_scored_run(runs, "nousage", model="m", score=25.0, elapsed_s=None,
                     cost=cost_block("complete", 0.30, "energy", 0, 0, 0, 20.0))
    write_scored_run(runs, "untracked", model="m", score=25.0, cost={"status": "untracked", "usd": 0.0, "llm_s": None})
    write_scored_run(runs, "nocost", model="m", score=25.0)
    g = group_of(compare(runs), "iterative")
    runs_by = {r["run_id"]: r["cost"] for r in g["runs"]}
    assert runs_by["api"] == {"usd": 0.5, "status": "complete", "basis": "api", "tokens": 1500, "llm_s": 40.0, "wall_s": 100.0}
    assert runs_by["lb"]["usd"] == 0.1 and runs_by["lb"]["status"] == "lower_bound"
    assert runs_by["unpriced"]["usd"] is None and runs_by["unpriced"]["status"] == "unpriced" and runs_by["unpriced"]["tokens"] == 200
    assert runs_by["nousage"]["tokens"] is None and runs_by["nousage"]["basis"] == "energy" and runs_by["nousage"]["wall_s"] is None
    assert runs_by["untracked"]["usd"] is None and runs_by["untracked"]["status"] == "untracked"
    assert runs_by["nocost"] == {"usd": None, "status": None, "basis": None, "tokens": None, "llm_s": None, "wall_s": 900.0}
    cost = g["models"][0]["cost"]
    assert cost["n_priced"] == 3  # api, lb, nousage
    assert cost["mean_usd"] == pytest.approx(0.30)
    assert cost["mean_tokens"] == round((1500 + 2500 + 200) / 3)  # runs whose usage was never reported are left out
    assert cost["mean_llm_s"] == pytest.approx((40 + 60 + 80 + 20) / 4)
    assert cost["mean_wall_s"] == pytest.approx((100 + 200 + 300 + 900 + 900) / 5)

    only_unpriced = g["models"][0]
    assert only_unpriced["cost"]["mean_usd"] is not None
    write_scored_run(runs, "u1", model="free", score=20.0, cost=cost_block("unpriced", None, None, 0, 0, 0, None))
    free = next(m for m in group_of(compare(runs), "iterative")["models"] if m["model"] == "free")
    assert free["cost"] == {"n_priced": 0, "mean_usd": None, "mean_tokens": None, "mean_llm_s": None, "mean_wall_s": 900.0}


def test_pareto_per_measure(runs):
    def run(name, score, usd, tokens, llm_s, wall_s):
        write_scored_run(runs, name, model=name, score=score, elapsed_s=wall_s,
                         cost=cost_block("complete", usd, "api", tokens, 0, 5, llm_s) if usd is not None else None)

    run("best", 30.0, 1.00, 5000, 100.0, 500.0)
    run("cheap", 20.0, 0.10, 9000, 300.0, 400.0)
    run("dominated", 15.0, 0.50, 9500, 300.0, 600.0)
    run("nocost", 40.0, None, 100, 1.0, 100.0)
    g = group_of(compare(runs), "iterative")
    pareto = g["pareto"]
    assert set(pareto) == {"usd", "tokens", "llm_s", "wall_s"}
    assert set(pareto["usd"]) == {"best", "cheap"}  # nocost has no usd; dominated is beaten by cheap
    assert set(pareto["tokens"]) == {"best"}  # best is both cheaper in tokens and better than cheap and dominated
    assert set(pareto["llm_s"]) == {"best"}
    assert set(pareto["wall_s"]) == {"nocost"}  # fastest and best-scoring, though it has no dollar cost


def test_unfinished_runs_are_counted(runs):
    it, one = conditions(), conditions("one_shot", 0, "blank")
    write_scored_run(runs, "s1", model=QWEN, model_config=QWEN_A, score=20.0)
    write_scored_run(runs, "o1", model=QWEN, model_config=QWEN_A, score=20.0, cond=one)
    write_unfinished_run(runs, "u1", status="stopped", model=QWEN, model_config=QWEN_A, cond=it)
    write_unfinished_run(runs, "u2", status="failed", model=QWEN, model_config=QWEN_A, cond=it)
    write_unfinished_run(runs, "u3", status="stopped", model=QWEN, model_config=QWEN_B, cond=it)  # variant with no scored run
    write_unfinished_run(runs, "u4", status="stopped", model=QWEN, model_config=QWEN_A, cond=conditions(track="thermal"))
    (runs / "u5").mkdir()
    (runs / "u5" / "run.json").write_text(json.dumps({"params": {}}), encoding="utf-8")  # queued, nothing known
    data = compare(runs)
    by_id = {u["run_id"]: u for u in data["unfinished"]}
    assert sorted(by_id) == ["u1", "u2", "u3", "u4", "u5"]
    assert by_id["u1"]["status"] == "stopped" and by_id["u2"]["status"] == "failed" and by_id["u5"]["status"] == "queued"
    it_group = group_of(data, "iterative")
    assert by_id["u1"]["group_key"] == it_group["key"] and by_id["u1"]["model"] == QWEN
    assert by_id["u1"]["model_group"] == it_group["models"][0]["id"]
    assert it_group["models"][0]["n_unfinished"] == 2
    assert group_of(data, "one_shot")["models"][0]["n_unfinished"] == 0
    assert by_id["u3"]["group_key"] == it_group["key"] and by_id["u3"]["model_group"] != it_group["models"][0]["id"]
    assert by_id["u4"]["group_key"] is None and by_id["u5"]["group_key"] is None and by_id["u5"]["model_group"] is None
    assert len(data["groups"]) == 2 and len(it_group["runs"]) == 1  # unfinished runs are never drawn


def test_selection(runs):
    write_scored_run(runs, "a", model="m", score=20.0)
    write_scored_run(runs, "b", model="m", score=25.0)
    write_scored_run(runs, "c", model="m", score=30.0, cond=conditions("one_shot", 0, "blank"))
    write_unfinished_run(runs, "u", cond=conditions())
    write_unfinished_run(runs, "u_other", cond=conditions())
    data = compare(runs, "a,c,u,nope, a ,../etc")
    assert data["selection"] == {"requested": ["a", "c", "u", "nope", "../etc"], "missing": ["nope", "../etc"], "unscored": ["u"]}
    assert {r["run_id"] for g in data["groups"] for r in g["runs"]} == {"a", "c"}
    assert [u["run_id"] for u in data["unfinished"]] == ["u"]  # u_other is outside the selection
    assert data["pair"] is None
    assert compare(runs, "")["groups"] == [] and compare(runs, "")["selection"]["requested"] == []
    only_a = compare(runs, "a")
    assert len(only_a["groups"]) == 1 and only_a["groups"][0]["models"][0]["run_ids"] == ["a"]


def test_pair(runs):
    scores_a = [10.0 + i for i in range(N_SEEDS)]
    scores_b = [s + 2.0 for s in scores_a]
    scores_b[0] -= 5.0  # one loss
    scores_b[1] = scores_a[1]  # one tie
    write_scored_run(runs, "a", model="m1", seed_scores=scores_a)
    write_scored_run(runs, "b", model="m2", seed_scores=scores_b)
    write_scored_run(runs, "other", model="m3", score=20.0, cond=conditions("one_shot", 0, "blank"))
    write_scored_run(runs, "bad", model="m3", valid=False, score=0.0)
    write_unfinished_run(runs, "u")

    p = compare(runs, "a,b")["pair"]
    assert (p["a"], p["b"], p["comparable"], p["reason"], p["n_seeds"]) == ("a", "b", True, None, N_SEEDS)
    assert (p["wins"], p["losses"], p["ties"]) == (N_SEEDS - 2, 1, 1)
    assert p["mean_delta_m"] == pytest.approx(sum(b - a for a, b in zip(scores_a, scores_b)) / N_SEEDS, abs=1e-3)
    assert p["ci95_low_m"] < p["mean_delta_m"] < p["ci95_high_m"] and p["distinguishable"] is True
    rev = compare(runs, "b,a")["pair"]
    assert rev["a"] == "b" and rev["mean_delta_m"] == pytest.approx(-p["mean_delta_m"], abs=1e-3)  # b minus a

    nope = {"n_seeds": None, "mean_delta_m": None, "ci95_low_m": None, "ci95_high_m": None, "wins": None, "losses": None, "ties": None, "distinguishable": None}
    for sel, reason in (("a,other", "different conditions"), ("a,bad", "a run has no per-seed scores"),
                        ("a,u", "a run is not scored"), ("a,ghost", "a run is not scored")):
        p = compare(runs, sel)["pair"]
        assert p["comparable"] is False and p["reason"] == reason and {k: p[k] for k in nope} == nope, sel
    assert compare(runs, "a,b,other")["pair"] is None and compare(runs, "a")["pair"] is None


def test_pair_seed_sets_differ(runs):
    write_scored_run(runs, "a", model="m1", seed_scores=[10.0] * N_SEEDS)
    write_scored_run(runs, "b", model="m2", seed_scores=[12.0] * 19)  # one seed fewer
    p = compare(runs, "a,b")["pair"]
    assert p["comparable"] is False and p["reason"] == "different seed sets"


def test_empty_runs_dir(tmp_path):
    data = compare(tmp_path / "missing")
    assert data["groups"] == [] and data["unfinished"] == [] and data["pair"] is None and data["generated_at"] == NOW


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


def test_http_compare_endpoint(server):
    srv, runs_dir = server
    write_scored_run(runs_dir, "a", model="m1", seed_scores=[10.0 + i for i in range(N_SEEDS)])
    write_scored_run(runs_dir, "b", model="m2", seed_scores=[12.0 + i for i in range(N_SEEDS)])
    write_unfinished_run(runs_dir, "u")
    st, data = http_get(srv, "/api/compare")
    assert st == 200 and len(data["groups"]) == 1 and [u["run_id"] for u in data["unfinished"]] == ["u"]
    st, data = http_get(srv, "/api/compare?runs=a%2Cb%2Cmissing")
    assert st == 200 and data["selection"]["missing"] == ["missing"] and data["pair"] is None
    st, data = http_get(srv, "/api/compare?runs=b,a")
    assert st == 200 and data["pair"]["comparable"] is True and data["pair"]["mean_delta_m"] == pytest.approx(-2.0)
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
    st, runs = http_get(srv, "/api/runs")
    assert st == 200 and len(runs["runs"]) == len(info["iterative"]) + len(info["one_shot"]) + len(info["unfinished"])
    statuses = {r["run_id"]: r["status"] for r in runs["runs"]}
    assert statuses[info["iterative"][0]] == "completed" and statuses[info["unfinished"][0]] == "stopped"
    rid = info["iterative"][0]
    st, paths = http_get(srv, f"/api/run/{rid}/paths")
    assert st == 200 and paths["flights"] == [] and len(paths["seeds"]) == N_SEEDS
    st, state = http_get(srv, f"/api/run/{rid}/state")
    assert st == 200 and state["meta"]["status"] == "completed" and state["scorecard"]["valid"] is True

    st, data = http_get(srv, "/api/compare")
    assert st == 200
    it, one = group_of(data, "iterative"), group_of(data, "one_shot")
    assert len(data["groups"]) == 2 and len(it["models"]) == 5 and len(one["models"]) == 4
    assert sum(1 for m in it["models"] if m["model"] == QWEN) == 2  # settings variants
    assert sum(1 for m in it["models"] if m["score"]["ci95_low"] is not None) >= 2
    assert len(data["unfinished"]) == 3
    a, b = info["pair"]
    assert http_get(srv, f"/api/compare?runs={a},{b}")[1]["pair"]["comparable"] is True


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

    # the dashboard and Compare agree on the groups and model groups
    cmp = build_compare(runs_dir, None, now=NOW)
    assert [m["id"] for m in cmp["groups"][0]["models"]] == [m["model_group"] for m in models]
    assert cmp["groups"][0]["key"] == g["key"]


def test_color_index_is_stable_across_selections(runs):
    write_scored_run(runs, "a1", model=QWEN, model_config=QWEN_A, score=30.0)
    write_scored_run(runs, "b1", model=QWEN, model_config=QWEN_B, score=20.0)
    write_scored_run(runs, "g1", model=GPT, score=25.0)
    write_scored_run(runs, "g2", model=GPT, score=26.0, cond=conditions("one_shot", 0, "blank"))
    full = {m["id"]: m["color_index"] for g in compare(runs)["groups"] for m in g["models"]}
    assert sorted(full.values()) == [0, 1, 2]
    for sel in ("b1,g1", "g2", "a1,b1"):
        sub = {m["id"]: m["color_index"] for g in compare(runs, sel)["groups"] for m in g["models"]}
        assert sub and all(full[k] == v for k, v in sub.items()), sel


def test_groups_carry_the_class_and_its_reference(runs):
    write_scored_run(runs, "c1", score=20.0, cond=conditions(design_version=2, construction_class="chuck"))
    write_scored_run(runs, "f1", score=20.0, cond=conditions(design_version=2, construction_class="foamie", track="thermal"))
    write_scored_run(runs, "b1", score=20.0, cond=conditions(construction_class="balsa_rib"))
    write_scored_run(runs, "o1", score=20.0)
    write_scored_run(runs, "old", score=20.0, no_cond=True)
    data = compare(runs)
    by_class = {g["class_id"]: g for g in data["groups"] if not g["legacy"] and g["conditions"]["track"] == "standard"}
    assert set(by_class) == {"chuck", "balsa_rib", "open"}
    chuck = by_class["chuck"]
    assert chuck["class_label"] == "Chuck" and by_class["balsa_rib"]["class_label"] == "Balsa rib"
    assert chuck["reference"] == {"name": "reference_chuck_v2", "score_m": 33.79}
    assert chuck["starter"] == {"score_m": 5.93, "intact_score_m": None}  # no scorecard gave one
    assert by_class["balsa_rib"]["reference"] == {"name": "classic_balsa", "score_m": 32.27}
    assert by_class["balsa_rib"]["starter"] is None
    off_track = next(g for g in data["groups"] if g["conditions"]["track"] == "thermal")
    assert off_track["class_id"] == "foamie" and off_track["reference"] is None and off_track["starter"] is None
    legacy = next(g for g in data["groups"] if g["legacy"])
    assert legacy["class_id"] == "open" and legacy["class_label"] == "Open"


def test_scorecard_starter_wins_over_the_class_starter(runs):
    vs = {"mean_delta_m": 3.0, "ci95_low_m": 1.0, "ci95_high_m": 5.0, "starter_score_m": 5.5, "starter_intact_score_m": 5.1}
    write_scored_run(runs, "c1", score=20.0, vs_starter=vs, cond=conditions(design_version=2, construction_class="chuck"))
    (g,) = compare(runs)["groups"]
    assert g["starter"] == {"score_m": 5.5, "intact_score_m": 5.1}


def test_benchmark_version_fields_and_separate_groups(runs):
    new, old = conditions(), conditions(benchmark_version=1)
    assert new["benchmark_version"] == BENCHMARK_VERSION and "benchmark_version" not in old
    write_scored_run(runs, "n1", model=QWEN, model_config=QWEN_A, score=20.0, cond=new)
    write_scored_run(runs, "o1", model=QWEN, model_config=QWEN_A, score=21.0, cond=old)
    write_scored_run(runs, "o2", model=QWEN, model_config=QWEN_A, score=22.0, cond=old, no_cond=True)  # saved with no conditions at all
    write_unfinished_run(runs, "un", status="stopped", model=QWEN, model_config=QWEN_A, cond=new)
    write_unfinished_run(runs, "uo", status="stopped", model=QWEN, model_config=QWEN_A, cond=old)
    data = compare(runs)
    assert data["benchmark_version"] == BENCHMARK_VERSION
    versions = sorted((g["benchmark_version"], g["legacy"], sorted(r["run_id"] for r in g["runs"])) for g in data["groups"])
    assert versions == [(1, False, ["o1"]), (1, True, ["o2"]), (BENCHMARK_VERSION, False, ["n1"])]
    by_id = {u["run_id"]: u for u in data["unfinished"]}
    assert by_id["un"]["benchmark_version"] == BENCHMARK_VERSION and by_id["uo"]["benchmark_version"] == 1
    group_ver = {g["key"]: g["benchmark_version"] for g in data["groups"]}
    assert group_ver[by_id["un"]["group_key"]] == BENCHMARK_VERSION  # a new unfinished run lands in the current group
    assert group_ver[by_id["uo"]["group_key"]] == 1  # an old one never lands in it
    assert by_id["uo"]["group_key"] != by_id["un"]["group_key"]


def test_a_group_has_a_class_reference_only_if_todays_rules_scored_it(runs):
    """The class references were measured in the winds in use since version 4. An archived group gets none."""
    chuck = dict(design_version=2, construction_class="chuck")
    for run_id, version, score in (("new", BENCHMARK_VERSION, 20.0), ("three", 3, 20.5), ("old", 1, 21.0)):
        write_scored_run(runs, run_id, model=QWEN, model_config=QWEN_A, score=score,
                         cond=conditions(benchmark_version=version, **chuck))
    write_scored_run(runs, "v1", score=20.0, cond=conditions(benchmark_version=3))
    by_version = {g["benchmark_version"]: g for g in build_compare(runs, None, now=NOW)["groups"] if g["class_id"] == "chuck"}
    assert set(by_version) == {1, 3, BENCHMARK_VERSION}  # still three separate groups
    assert by_version[BENCHMARK_VERSION]["reference"]["name"] == "reference_chuck_v2"
    assert by_version[BENCHMARK_VERSION]["starter"] is not None
    assert by_version[3]["reference"] is None and by_version[3]["starter"] is None
    # a design v1 group has classic_balsa as it scored in its own winds
    (v1,) = (g for g in build_compare(runs, None, now=NOW)["groups"] if g["class_id"] == "open")
    assert v1["reference"] == {"name": "classic_balsa", "score_m": 29.33}
    assert by_version[1]["reference"] is None and by_version[1]["starter"] is None


def test_unfinished_run_without_a_recorded_version_is_version_one(runs):
    write_scored_run(runs, "n1", model=QWEN, model_config=QWEN_A, score=20.0)
    write_scored_run(runs, "o1", model=QWEN, model_config=QWEN_A, score=21.0, cond=conditions(benchmark_version=1))
    d = write_unfinished_run(runs, "q", model=QWEN, model_config=QWEN_A, cond=conditions(benchmark_version=1))
    assert "benchmark_version" not in json.loads((d / "run.json").read_text())["params"]
    (d / "live_state.json").unlink()
    (d / "live_state.json").write_text(json.dumps({"status": "failed", "benchmark_version": 2}), encoding="utf-8")
    only_live = {u["run_id"]: u for u in compare(runs)["unfinished"]}["q"]
    assert only_live["benchmark_version"] == 2  # the live state counts when the queue record is silent
    (d / "live_state.json").write_text(json.dumps({"status": "failed"}), encoding="utf-8")
    data = compare(runs)
    q = {u["run_id"]: u for u in data["unfinished"]}["q"]
    assert q["benchmark_version"] == 1
    assert {g["key"]: g["benchmark_version"] for g in data["groups"]}[q["group_key"]] == 1


def test_http_compare_carries_the_server_version(server):
    srv, runs_dir = server
    st, data = http_get(srv, "/api/compare")
    assert st == 200 and data["benchmark_version"] == BENCHMARK_VERSION and data["groups"] == []
