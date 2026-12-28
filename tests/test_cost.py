"""Cost tracking: usage parsing, pricing, frozen rates, endpoint settings and real agent runs."""

from __future__ import annotations

import json
import runpy
import threading
import time
from pathlib import Path

import pytest

from gliderbench.cost import (
    CostConfigError,
    cost_config_for,
    normalize_cost_settings,
    normalize_usage,
    resolve_rates,
    suggest_prices,
    summarize_cost,
    token_cost_usd,
)
from gliderbench.mission_control.endpoints import ApiError, EndpointStore
from stub_openai_server import StubServer
from test_mission_control import Env, scripts, wait_for  # noqa: F401  (fixture re-export)

TOKENS = {"mode": "tokens", "models": {"stub/glider-stub": {"input": 1.0, "output": 2.0, "cache_read": 0.1}}}


def test_brochure_exports_only_displayed_runs_and_cost_fields(tmp_path):
    tool = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools" / "landing_cost_data.py"))
    public = "qwen4_35b_a3b_iter"
    for name in (public, "private-run"):
        directory = tmp_path / name
        directory.mkdir()
        summary = {"model": "private-model", "cost": {"usd": 0.25, "status": "complete",
                   "basis": "energy", "llm_s": 30, "tokens": {"prompt": 500}}}
        (directory / "run_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    assert tool["collect"](tmp_path) == {public: {"usd": 0.25, "status": "complete", "basis": "energy"}}


# --------------------------------------------------------------------------- usage


def test_usage_openai_shape_with_cache_and_reasoning() -> None:
    u = normalize_usage({
        "prompt_tokens": 1000, "completion_tokens": 300, "total_tokens": 1300,
        "prompt_tokens_details": {"cached_tokens": 400},
        "completion_tokens_details": {"reasoning_tokens": 200},
    })
    assert u == {"prompt": 1000, "cached": 400, "cache_write": 0, "completion": 300, "output": 300,
                 "reasoning": 200, "reported_usd": None}


def test_usage_deepseek_cache_hits() -> None:
    u = normalize_usage({"prompt_tokens": 900, "completion_tokens": 50, "prompt_cache_hit_tokens": 600,
                         "prompt_cache_miss_tokens": 300})
    assert u["cached"] == 600 and u["prompt"] == 900


def test_usage_gemini_thinking_tokens_outside_completion_bill_as_output() -> None:
    u = normalize_usage({"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 170})
    assert u["completion"] == 20 and u["output"] == 70


def test_usage_openrouter_cost_and_cache_writes() -> None:
    u = normalize_usage({"prompt_tokens": 100, "completion_tokens": 10, "cost": 0.0042,
                         "prompt_tokens_details": {"cached_tokens": 30, "cache_write_tokens": 50}})
    assert u["reported_usd"] == 0.0042 and u["cached"] == 30 and u["cache_write"] == 50


def test_usage_missing_or_empty_is_none() -> None:
    assert normalize_usage(None) is None
    assert normalize_usage({}) is None


def test_token_cost_prices_cache_reads_and_writes_separately() -> None:
    u = {"prompt": 1_000_000, "cached": 400_000, "cache_write": 100_000, "output": 1_000_000}
    rates = {"input": 1.0, "output": 4.0, "cache_read": 0.1, "cache_write": 1.25}
    # 500k uncached * 1 + 400k * 0.1 + 100k * 1.25 + 1M * 4
    assert token_cost_usd(u, rates) == pytest.approx(0.5 + 0.04 + 0.125 + 4.0)
    # blank cache rates fall back to the input rate
    assert token_cost_usd(u, {"input": 1.0, "output": 4.0}) == pytest.approx(1.0 + 4.0)
    assert token_cost_usd(u, {"input": None, "output": 4.0}) is None


# --------------------------------------------------------------------------- rates


def test_resolve_rates_tokens_by_model_and_unpriced() -> None:
    cfg = normalize_cost_settings({"mode": "tokens", "models": {"Deepseek-Chat": {"input": 0.27, "output": 1.1}}})
    r = resolve_rates(cfg, "deepseek-chat")
    assert r["priced"] and r["input"] == 0.27
    other = resolve_rates(cfg, "deepseek-reasoner")
    assert other["priced"] is False and "deepseek-reasoner" in other["missing"]


def test_resolve_rates_energy_model_watts_and_global_kwh() -> None:
    cfg = normalize_cost_settings({"mode": "energy", "watts": 300, "models": {"big": {"watts": 520}}})
    frozen = {**cfg, "global_usd_per_kwh": 0.2, "source": "endpoint:local"}
    big = resolve_rates(frozen, "big")
    small = resolve_rates(frozen, "small")
    assert big["watts"] == 520 and small["watts"] == 300
    assert big["usd_per_kwh"] == 0.2 and big["usd_per_kwh_source"] == "global"
    own = resolve_rates({**frozen, "usd_per_kwh": 0.31}, "small")
    assert own["usd_per_kwh"] == 0.31 and own["usd_per_kwh_source"] == "endpoint"
    assert resolve_rates({**cfg, "global_usd_per_kwh": None}, "small")["priced"] is False


def test_flat_inline_block_applies_to_any_model() -> None:
    cfg = normalize_cost_settings({"mode": "tokens", "input": 3, "output": 15})
    assert resolve_rates(cfg, "whatever")["output"] == 15


def test_untracked_and_invalid_settings() -> None:
    assert normalize_cost_settings({"mode": None}) is None
    assert resolve_rates(None, "m") is None
    with pytest.raises(CostConfigError):
        normalize_cost_settings({"mode": "dollars"})
    with pytest.raises(CostConfigError):
        normalize_cost_settings({"mode": "tokens", "models": {"m": {"input": -1}}})
    with pytest.raises(CostConfigError):
        normalize_cost_settings({"mode": "tokens", "models": {"m": {"inptu": 1}}})


# --------------------------------------------------------------------------- summary


def _call(src: str, usage=None, llm_s=1.0) -> dict:
    return {"turn": 1, "started_at": 0.0, "llm_s": llm_s, "usage_source": src, "usage": usage}


U = {"prompt": 1_000_000, "cached": 0, "cache_write": 0, "completion": 0, "output": 0, "reasoning": 0, "reported_usd": None}
RATES = {"mode": "tokens", "input": 2.0, "output": 8.0, "cache_read": None, "cache_write": None, "priced": True}


def test_summary_complete_unknown_and_lower_bound() -> None:
    assert summarize_cost([_call("reported", U)], RATES)["usd"] == pytest.approx(2.0)
    unknown = summarize_cost([_call("reported", U), _call("missing")], RATES)
    assert unknown["status"] == "unknown" and unknown["usd"] is None and unknown["warnings"]
    cut = summarize_cost([_call("reported", U), _call("cut_off")], RATES)
    assert cut["status"] == "lower_bound" and cut["usd"] == pytest.approx(2.0)
    failed = summarize_cost([_call("reported", U), _call("failed")], RATES)
    assert failed["status"] == "complete" and failed["usd"] == pytest.approx(2.0)


def test_summary_prefers_provider_reported_cost() -> None:
    u = {**U, "reported_usd": 1.5}
    s = summarize_cost([_call("reported", u)], RATES)
    assert s["usd"] == 1.5 and s["usd_table"] == pytest.approx(2.0) and s["usd_reported"] == 1.5
    # without a price table the provider's number still prices the run
    s2 = summarize_cost([_call("reported", u)], {**RATES, "input": None, "priced": False})
    assert s2["status"] == "complete" and s2["usd"] == 1.5


def test_summary_energy_counts_every_second_and_untracked() -> None:
    rates = {"mode": "energy", "watts": 400.0, "usd_per_kwh": 0.25, "priced": True}
    s = summarize_cost([_call("missing", llm_s=1800), _call("cut_off", llm_s=1800)], rates)
    assert s["basis"] == "energy" and s["status"] == "complete"
    assert s["usd"] == pytest.approx(0.4 * 1.0 * 0.25)  # 400 W for one hour
    none = summarize_cost([_call("reported", U)], None)
    assert none["status"] == "untracked" and none["usd"] is None and none["tokens"]["prompt"] == 1_000_000


# --------------------------------------------------------------------------- prefill


SNAP = {"models": {
    "deepseek/deepseek-chat": {"input": 0.27, "output": 1.1, "cache_read": 0.07, "cache_write": None},
    "openrouter/deepseek/deepseek-chat": {"input": 0.3, "output": 1.2, "cache_read": None, "cache_write": None},
    "gpt-5": {"input": 1.25, "output": 10.0, "cache_read": 0.125, "cache_write": None},
    "azure/gpt-5": {"input": 1.25, "output": 10.0, "cache_read": 0.125, "cache_write": None},
}}


def test_suggest_prices_uses_endpoint_host_then_exact_then_unique_tail() -> None:
    ds = suggest_prices(["deepseek-chat", "nope"], "https://api.deepseek.com/v1", SNAP)
    assert ds["deepseek-chat"]["source_key"] == "deepseek/deepseek-chat" and "nope" not in ds
    orr = suggest_prices(["deepseek/deepseek-chat"], "https://openrouter.ai/api/v1", SNAP)
    assert orr["deepseek/deepseek-chat"]["input"] == 0.3
    assert suggest_prices(["gpt-5"], "http://localhost:8000/v1", SNAP)["gpt-5"]["source_key"] == "gpt-5"


# --------------------------------------------------------------------------- endpoint store


def test_endpoint_cost_saved_kept_and_frozen(tmp_path: Path) -> None:
    store = EndpointStore(tmp_path / "endpoints.json")
    store.upsert({"name": "ds", "base_url": "https://api.deepseek.com/v1", "cost": TOKENS})
    store.save_settings({"usd_per_kwh": 0.18})
    # a save that leaves cost out keeps it, like the API key
    store.upsert({"name": "ds", "base_url": "https://api.deepseek.com/v1", "default_model": "deepseek-chat"})
    pub = next(p for p in store.list_public() if p["name"] == "ds")
    assert pub["cost"]["models"]["stub/glider-stub"]["input"] == 1.0
    assert store.settings() == {"usd_per_kwh": 0.18}
    frozen = store.frozen_cost_config("ds")
    assert frozen["source"] == "endpoint:ds" and frozen["global_usd_per_kwh"] == 0.18
    with pytest.raises(ApiError):
        store.upsert({"name": "ds", "base_url": "https://api.deepseek.com/v1", "cost": {"mode": "bitcoin"}})
    with pytest.raises(ApiError):
        store.save_settings({"usd_per_kwh": -1})
    assert cost_config_for("ds", {"mode": "tokens", "output": 9}, endpoints_path=store.path)["models"]["*"]["output"] == 9
    with pytest.raises(CostConfigError):
        cost_config_for("missing", None, endpoints_path=store.path)


def test_launcher_freezes_endpoint_cost_when_the_run_starts(tmp_path: Path, scripts) -> None:  # noqa: F811
    env = Env(tmp_path, scripts).start()
    try:
        env.post("/api/endpoints", {"name": "ds", "base_url": "http://127.0.0.1:9/v1", "cost": TOKENS})
        env.post("/api/cost-settings", {"usd_per_kwh": 0.21})
        st, body = env.req("GET", "/api/endpoints")
        assert st == 200 and body["settings"] == {"usd_per_kwh": 0.21}
        rid = env.post("/api/runs", {"endpoint": "ds", "name": "priced"})[1]["run_ids"][0]
        queued = json.loads((env.runs / rid / "run.json").read_text(encoding="utf-8"))
        assert "cost_config" not in queued  # frozen at start, not at queue time
        assert env.launcher.tick() == rid
        run_json = json.loads((env.runs / rid / "run.json").read_text(encoding="utf-8"))
        assert run_json["cost_config"]["models"]["stub/glider-stub"]["output"] == 2.0
        assert run_json["cost_config"]["global_usd_per_kwh"] == 0.21
        wait_for(lambda: env.status_of(rid) == "completed")
        st, sugg = env.post("/api/endpoints/price-suggestions", {"endpoint": "ds", "models": ["x"]})
        assert st == 200 and "prices" in sugg
    finally:
        env.stop()


# --------------------------------------------------------------------------- real runs


def _run(tmp_path: Path, stub: StubServer, **kw):
    from gliderbench.agent_runner import run_openai_agent

    out = tmp_path / "run"
    args = dict(
        base_url=stub.base_url, model="stub/glider-stub", out_dir=out, starting_design="blank",
        max_turns=2, allow_python=False, efficiency=False, verbose=False,
    )
    args.update(kw)
    result = run_openai_agent(**args)
    return out, result


def _frozen(settings: dict) -> dict:
    return {**normalize_cost_settings(settings), "global_usd_per_kwh": None, "source": "test"}


def test_streamed_run_records_usage_and_token_cost(tmp_path: Path) -> None:
    with StubServer(script="slow", delay=0) as stub:
        out, result = _run(tmp_path, stub, cost_config=_frozen(TOKENS))
    assert all(c["stream_options"] == {"include_usage": True} for c in stub.chats)
    cost = result.cost
    # turn 1: 1000 prompt, 100 out; turn 2: 2000 prompt (500 cached), 100 out; $1/$2/$0.10 per 1M
    assert cost["status"] == "complete" and cost["basis"] == "api"
    assert cost["usd"] == pytest.approx((1000 + 200 + 1500 + 50 + 200) / 1e6)
    assert cost["tokens"]["prompt"] == 3000 and cost["tokens"]["cached"] == 500
    usage = json.loads((out / "usage.json").read_text(encoding="utf-8"))
    assert [c["usage_source"] for c in usage["calls"]] == ["reported", "reported"]
    summary = json.loads((out / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["cost"]["usd"] == cost["usd"]
    run_json = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert run_json["cost_rates"]["input"] == 1.0 and run_json["cost_rates"]["priced"] is True
    assert json.loads((out / "live_state.json").read_text(encoding="utf-8"))["cost"]["usd"] == cost["usd"]


def test_server_without_usage_makes_cost_unknown(tmp_path: Path) -> None:
    with StubServer(script="slow", delay=0, usage="none") as stub:
        _, result = _run(tmp_path, stub, cost_config=_frozen(TOKENS))
    assert result.cost["status"] == "unknown" and result.cost["usd"] is None
    assert "without reporting token usage" in result.cost["warnings"][0]


def test_server_that_rejects_stream_options_is_asked_again_without(tmp_path: Path) -> None:
    with StubServer(script="slow", delay=0, usage="deepseek", reject_stream_options=True) as stub:
        _, result = _run(tmp_path, stub, cost_config=_frozen(TOKENS))
    assert result.cost["status"] == "complete"
    assert "stream_options" in stub.chats[0] and all("stream_options" not in c for c in stub.chats[1:])


def test_non_streamed_run_with_provider_cost_and_energy(tmp_path: Path) -> None:
    with StubServer(script="slow", delay=0, report_cost=True) as stub:
        _, result = _run(tmp_path / "a", stub, stream=False, cost_config=_frozen(TOKENS))
    assert result.cost["usd"] == pytest.approx(0.001 + 0.002) and result.cost["usd_table"] > 0
    with StubServer(script="slow", delay=0.5) as stub:
        _, result = _run(tmp_path / "b", stub, stream=False,
                         cost_config=_frozen({"mode": "energy", "watts": 3600, "usd_per_kwh": 1000}))
    # 3600 W at $1000/kWh is $1 per second of model time
    assert result.cost["basis"] == "energy" and result.cost["usd"] == pytest.approx(result.cost["llm_s"], rel=1e-3)
    assert result.cost["llm_s"] >= 1.0


def test_stopped_mid_stream_is_a_lower_bound(tmp_path: Path) -> None:
    out = tmp_path / "run"
    with StubServer(script="slow", delay=30) as stub:
        def stopper() -> None:
            wait_for(lambda: len(stub.chats) >= 1, 60, what="first call")
            time.sleep(0.5)
            (out / "stop_requested").touch()

        t = threading.Thread(target=stopper, daemon=True)
        t.start()
        _, result = _run(tmp_path, stub, max_turns=5, cost_config=_frozen(TOKENS))
        t.join(5)
    assert result.cost["calls_by_usage"]["cut_off"] == 1
    assert result.cost["status"] == "lower_bound"
    live = json.loads((out / "live_state.json").read_text(encoding="utf-8"))
    assert live["status"] == "stopped" and live["cost"]["status"] == "lower_bound"


# --------------------------------------------------------------------------- dashboard


def test_dashboard_model_cost_ignores_unpriced_runs_and_marks_the_front() -> None:
    from gliderbench.dashboard import _model_rows

    def entry(model, score, usd, status="complete", basis="api", tokens=1000):
        return {"model": model, "primary_score_m": score, "valid": True, "intact_score_m": score,
                "vs_starter": None, "submission_kind": "explicit", "cost_usd": usd, "cost_status": status,
                "cost_basis": basis, "tokens": tokens, "llm_s": 10.0}

    rows = {r["model"]: r for r in _model_rows([
        entry("cheap", 20.0, 0.01, basis="energy"), entry("cheap", 22.0, 0.03, basis="energy"),
        entry("cheap", 25.0, None, status="unknown", basis="energy"),
        entry("pricey", 30.0, 1.0), entry("worse", 15.0, 2.0),
    ])}
    cheap = rows["cheap"]
    assert cheap["n_priced"] == 2 and cheap["mean_usd"] == pytest.approx(0.02)
    assert cheap["score_per_usd"] == pytest.approx(21.0 / 0.02)
    assert cheap["cost_basis"] == "energy" and cheap["mean_tokens"] == 1000
    assert cheap["pareto"] and rows["pricey"]["pareto"] and not rows["worse"]["pareto"]
