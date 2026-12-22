"""Synthetic runs for the Compare page: tests build small ones, the CLI writes a demo runs dir.

    python tests/compare_fixtures.py <out_runs_dir>

writes a deterministic demo dataset (real seed names and regimes from ``gliderbench.seeds``,
standard track, val split, 20 seeds) that exercises every chart on the Compare page, and loads
in Mission Control's home page and run page without errors. Only files the readers use are
written: no flights, designs or transcripts.
"""

from __future__ import annotations

import json
import random
import sys
import zlib
from pathlib import Path
from typing import Any

from gliderbench.config import BENCHMARK_VERSION, RunConfig
from gliderbench.seeds import get_eval_seeds
from gliderbench.stats import paired_comparison

NOW = 1_766_246_400.0  # fixed clock of the demo data

SEEDS = get_eval_seeds(track="standard", split="val")
SEED_IDS = [s.seed_id for s in SEEDS]


def conditions(mode: str = "iterative", flight_budget: int | None = None, starting_design: str = "starter",
               track: str = "standard", split: str = "val", design_version: int = 1,
               construction_class: str = "open", benchmark_version: int = BENCHMARK_VERSION) -> dict[str, Any]:
    """Conditions of a run; version 1 is a run saved before the benchmark version existed: no key at all."""
    budget = {"iterative": 20, "sample_efficient": 5, "one_shot": 0}[mode] if flight_budget is None else flight_budget
    cond = RunConfig(
        mode=mode, flight_budget=budget, track=track, split=split, noisy_sensors=False, construction_class=construction_class,
        allow_python=True, max_turns=100, starting_design=starting_design, design_version=design_version,
    ).conditions()
    if benchmark_version == 1:
        cond.pop("benchmark_version")
    elif benchmark_version != BENCHMARK_VERSION:
        cond["benchmark_version"] = benchmark_version
    return cond


def _wjson(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")


def seed_rows(scores: list[float], breaks: list[bool] | None = None) -> list[dict[str, Any]]:
    breaks = breaks or [False] * len(scores)
    return [
        {"seed_id": s.seed_id, "name": s.name, "regime": s.regime, "x_land_m": sc, "score_m": sc,
         "structural_failure": bool(b), "termination": "ground_contact"}
        for s, sc, b in zip(SEEDS, scores, breaks)
    ]


def scorecard(name: str, rows: list[dict[str, Any]] | None, *, valid: bool = True, primary: float | None = None,
              vs_starter: dict[str, Any] | None = None, track: str = "standard", split: str = "val") -> dict[str, Any]:
    """A scorecard dict in the shape the evaluator saves (only the fields the readers use)."""
    if not valid or not rows:
        return {"design_name": name, "valid": valid, "validation_errors": [] if valid else ["wing spar is thinner than the minimum"],
                "primary_score_m": primary or 0.0, "intact_score_m": primary or 0.0, "median_distance_m": primary or 0.0,
                "min_distance_m": 0.0, "max_distance_m": 0.0, "structural_failure_rate": 0.0, "regime_breakdown": {},
                "seed_results": [], "vs_starter": None, "track": track, "split": split, "design_version": 1}
    scores = [r["score_m"] for r in rows]
    n = len(scores)
    regime_breakdown: dict[str, Any] = {}
    for rg in dict.fromkeys(r["regime"] for r in rows):
        sub = [r for r in rows if r["regime"] == rg]
        regime_breakdown[rg] = {
            "count": len(sub),
            "mean_distance_m": round(sum(r["score_m"] for r in sub) / len(sub), 3),
            "failure_rate": round(sum(1 for r in sub if r["structural_failure"]) / len(sub), 3),
        }
    ordered = sorted(scores)
    return {
        "design_name": name, "valid": True, "validation_errors": [],
        "primary_score_m": round(sum(scores) / n, 4) if primary is None else primary,
        "intact_score_m": round(sum(0.0 if r["structural_failure"] else r["score_m"] for r in rows) / n, 4),
        "median_distance_m": round((ordered[(n - 1) // 2] + ordered[n // 2]) / 2, 4),
        "min_distance_m": min(scores), "max_distance_m": max(scores),
        "structural_failure_rate": round(sum(1 for r in rows if r["structural_failure"]) / n, 4),
        "calm_steady_glide_ratio": 11.0, "rms_lateral_drift_m": 6.0,
        "regime_breakdown": regime_breakdown, "seed_results": rows, "vs_starter": vs_starter,
        "termination_counts": {"ground_contact": n}, "track": track, "split": split, "design_version": 1,
    }


def cost_block(status: str | None = "complete", usd: float | None = 0.4, basis: str | None = "api",
               prompt: int = 90_000, output: int = 28_000, reported: int = 40, llm_s: float | None = 300.0) -> dict[str, Any]:
    """A run_summary cost block. ``reported=0`` means the server never gave token counts."""
    return {"status": status, "usd": usd, "basis": basis, "tokens": {"prompt": prompt, "output": output},
            "calls": 40, "calls_by_usage": {"reported": reported, "missing": 40 - reported}, "llm_s": llm_s, "warnings": []}


def efficiency_points(start: float, scores_by_flights: dict[int, float | None]) -> list[dict[str, Any]]:
    """Efficiency block as the runner saves it: the starter at 0 flights, then each checkpoint."""
    pts = [{"flights": 0, "reached": True, "score_m": start, "improvement_m": 0.0, "source": "starter"}]
    for k, sc in scores_by_flights.items():
        pts.append({"flights": k, "reached": sc is not None, "score_m": sc,
                    "improvement_m": None if sc is None else round(sc - start, 4), "source": None if sc is None else "final"})
    return pts


def write_scored_run(
    root: Path,
    name: str,
    *,
    model: str = "org/Model",
    model_config: dict[str, Any] | None = None,
    cond: dict[str, Any] | None = None,
    seed_scores: list[float] | None = None,
    breaks: list[bool] | None = None,
    score: float | None = None,
    valid: bool = True,
    kind: str = "explicit",
    efficiency: list[dict[str, Any]] | None = None,
    cost: dict[str, Any] | None = None,
    elapsed_s: float | None = 900.0,
    flights_used: int | None = 12,
    vs_starter: dict[str, Any] | None = None,
    no_cond: bool = False,
) -> Path:
    """A completed run: run.json, live_state.json, run_summary.json (with scorecard)."""
    d = root / name
    cond = cond if cond is not None else conditions()
    if seed_scores is None and valid and score is not None:
        seed_scores = [score] * len(SEEDS)
    rows = seed_rows(seed_scores, breaks) if (valid and seed_scores is not None) else None
    sc = scorecard(name, rows, valid=valid, primary=None if rows else score, vs_starter=vs_starter)
    params = {"model": model, "mode": cond["mode"], "starting_design": cond["starting_design"],
              "design_version": cond["design_version"], "budget": cond["flight_budget"], "max_turns": 100}
    if "benchmark_version" in cond:
        params["benchmark_version"] = cond["benchmark_version"]
    if model_config:
        params["model_config"] = model_config
    _wjson(d / "run.json", {"run_id": name, "source": "ui", "queued_at": NOW - 4000, "started_at": NOW - 3900, "params": params})
    _wjson(d / "live_state.json", {"run_id": name, "status": "completed", "phase": "completed", "model": model,
                                   "updated_at": NOW - 100, "elapsed_s": elapsed_s or 0.0})
    summary: dict[str, Any] = {
        "model": model, "mode": cond["mode"], "flight_budget": cond["flight_budget"], "flights_used": flights_used,
        "submitted": kind == "explicit", "elapsed_s": elapsed_s,
        "submission": {"kind": kind, "reason": None if kind == "explicit" else "turn_limit"},
        "efficiency": efficiency or [], "scorecard": sc,
    }
    if not no_cond:
        summary["conditions"] = cond
    if cost is not None:
        summary["cost"] = cost
    _wjson(d / "run_summary.json", summary)
    return d


def write_unfinished_run(root: Path, name: str, *, status: str = "stopped", model: str = "org/Model",
                         model_config: dict[str, Any] | None = None, cond: dict[str, Any] | None = None) -> Path:
    """A run that never produced a scorecard: run.json plus a terminal live_state.json."""
    d = root / name
    cond = cond if cond is not None else conditions()
    params = {"model": model, "mode": cond["mode"], "starting_design": cond["starting_design"],
              "design_version": cond["design_version"], "budget": cond["flight_budget"], "max_turns": 100,
              "track": cond["track"], "split": cond["split"]}
    if "benchmark_version" in cond:
        params["benchmark_version"] = cond["benchmark_version"]
    if model_config:
        params["model_config"] = model_config
    _wjson(d / "run.json", {"run_id": name, "source": "ui", "queued_at": NOW - 5000, "started_at": NOW - 4900, "params": params})
    _wjson(d / "live_state.json", {"run_id": name, "status": status, "phase": status, "model": model,
                                   "updated_at": NOW - 4000, "error": "worker crashed" if status == "failed" else None})
    return d


# ---------------------------------------------------------------------------
# demo dataset
# ---------------------------------------------------------------------------

_REGIME_BASE = {"calm": 24.0, "mild_axial": 28.0, "crosswind": 22.0, "gusty_turbulence": 18.0}


def _seed_base(seed) -> float:
    return _REGIME_BASE.get(seed.regime, 20.0) + (zlib.crc32(seed.name.encode()) % 7) - 3


def _starter_rows() -> list[dict[str, Any]]:
    return seed_rows([round(max(0.0, _seed_base(s) * 0.62), 2) for s in SEEDS])


def _synth_scores(name: str, skill: float, fragility: float) -> tuple[list[float], list[bool]]:
    rng = random.Random(zlib.crc32(name.encode()))
    scores, breaks = [], []
    for s in SEEDS:
        v = _seed_base(s) * skill + rng.gauss(0.0, 2.2)
        broke = s.regime == "gusty_turbulence" and rng.random() < fragility
        if broke:
            v *= 0.3
        scores.append(round(min(45.0, max(0.0, v)), 2))
        breaks.append(broke)
    return scores, breaks


def _vs_starter(rows: list[dict[str, Any]]) -> dict[str, Any]:
    base = {"valid": True, "seed_results": _starter_rows()}
    cmp = paired_comparison({"seed_results": rows}, base) or {}
    starter = [r["score_m"] for r in base["seed_results"]]
    cmp["starter_score_m"] = round(sum(starter) / len(starter), 4)
    cmp["starter_intact_score_m"] = cmp["starter_score_m"]
    cmp["starter_break_rate"] = 0.0
    return cmp


QWEN = "unsloth/Qwen4-35B-A3B-GGUF"
QWEN_A = {"context_length": 49152, "kv_cache_dtype": "q8_0"}
QWEN_B = {"context_length": 16384, "kv_cache_dtype": "q4_0"}
GPT = "openai/gpt-5-mini"
GEMMA = "google/gemma-4-27b-it"
DEEPSEEK = "deepseek/deepseek-v4"

# (slug, model, model_config, skill, fragility, cost style)
_ITER_MODELS = [
    ("qwen4-a", QWEN, QWEN_A, 1.08, 0.15, "energy", 4),
    ("qwen4-b", QWEN, QWEN_B, 0.92, 0.35, "energy_no_usage", 3),
    ("gpt5mini", GPT, None, 1.22, 0.05, "api", 3),
    ("gemma4", GEMMA, None, 0.85, 0.30, "unpriced", 2),
    ("deepseek", DEEPSEEK, None, 1.30, 0.10, "api_mixed", 2),
]
_ONESHOT_MODELS = [
    ("qwen4-a", QWEN, QWEN_A, 0.90, 0.30, "energy", 3),
    ("gpt5mini", GPT, None, 1.00, 0.15, "api", 3),
    ("gemma4", GEMMA, None, 0.72, 0.40, "unpriced", 1),
    ("deepseek", DEEPSEEK, None, 1.06, 0.20, "api", 1),
]


def _demo_cost(style: str, i: int, rng: random.Random, iterative: bool) -> tuple[dict[str, Any] | None, float]:
    scale = 1.0 if iterative else 0.25
    llm_s = round(rng.uniform(240, 520) * scale, 1)
    tokens = int(rng.uniform(80_000, 160_000) * scale)
    if style == "api":
        usd = round(tokens * 3.1e-6 * rng.uniform(0.85, 1.15), 4)
        return cost_block("complete", usd, "api", int(tokens * 0.8), int(tokens * 0.2), 40, llm_s), llm_s
    if style == "api_mixed":  # the second run of this model has no cost block at all (untracked endpoint)
        if i == 1:
            return {"status": "untracked", "usd": None, "basis": None, "tokens": {"prompt": 0, "output": 0},
                    "calls": 40, "calls_by_usage": {"reported": 0, "missing": 40}, "llm_s": llm_s}, llm_s
        usd = round(tokens * 1.2e-6, 4)
        return cost_block("complete", usd, "api", int(tokens * 0.8), int(tokens * 0.2), 40, llm_s), llm_s
    if style == "energy":
        return cost_block("complete", round(llm_s * 0.0000125, 5), "energy", int(tokens * 0.8), int(tokens * 0.2), 40, llm_s), llm_s
    if style == "energy_no_usage":
        return cost_block("complete", round(llm_s * 0.0000125, 5), "energy", 0, 0, 0, llm_s), llm_s
    return cost_block("unpriced", None, None, int(tokens * 0.8), int(tokens * 0.2), 40, llm_s), llm_s


def _write_group(root: Path, cond: dict[str, Any], models: list[tuple], tag: str, ids: dict[str, list[str]]) -> None:
    iterative = cond["mode"] != "one_shot"
    for slug, model, cfg, skill, fragility, cost_style, n in models:
        for i in range(n):
            name = f"{slug}_{tag}_{i + 1:02d}"
            rng = random.Random(zlib.crc32(("cost" + name).encode()))
            scores, breaks = _synth_scores(name, skill, fragility)
            rows = seed_rows(scores, breaks)
            invalid = slug == "gemma4" and iterative and i == 1
            kind = "recovered" if (slug == "qwen4-b" and iterative and i == 2) else "explicit"
            cost, llm_s = _demo_cost(cost_style, i, rng, iterative)
            eff = []
            if iterative and not invalid:
                final = sum(scores) / len(scores)
                start = round(sum(r["score_m"] for r in _starter_rows()) / len(SEEDS), 4)
                eff = efficiency_points(start, {
                    1: round(start + (final - start) * 0.25 + rng.gauss(0, 0.6), 4),
                    5: round(start + (final - start) * 0.6 + rng.gauss(0, 0.6), 4),
                    10: round(start + (final - start) * 0.85 + rng.gauss(0, 0.5), 4),
                    20: round(final, 4) if rng.random() < 0.8 else None,
                })
            write_scored_run(
                root, name, model=model, model_config=cfg, cond=cond, seed_scores=scores, breaks=breaks,
                valid=not invalid, kind=kind, efficiency=eff, cost=cost,
                elapsed_s=round(llm_s * rng.uniform(2.2, 3.4), 1), flights_used=(rng.randint(8, 20) if iterative else 0),
                vs_starter=None if invalid else _vs_starter(rows),
            )
            ids.setdefault(f"{tag}:{slug}", []).append(name)


def write_demo(out_runs_dir: str | Path) -> dict[str, Any]:
    """Write the demo runs dir; returns what it holds (run ids per condition group and the pair)."""
    root = Path(out_runs_dir)
    root.mkdir(parents=True, exist_ok=True)
    ids: dict[str, list[str]] = {}
    iter_cond = conditions("iterative", 20, "starter")
    oneshot_cond = conditions("one_shot", 0, "blank")
    _write_group(root, iter_cond, _ITER_MODELS, "iter", ids)
    _write_group(root, oneshot_cond, _ONESHOT_MODELS, "oneshot", ids)
    unfinished = [
        write_unfinished_run(root, "qwen4-a_iter_05", status="stopped", model=QWEN, model_config=QWEN_A, cond=iter_cond).name,
        write_unfinished_run(root, "gpt5mini_iter_04", status="failed", model=GPT, cond=iter_cond).name,
        write_unfinished_run(root, "gemma4_oneshot_02", status="stopped", model=GEMMA, cond=oneshot_cond).name,
    ]
    return {
        "iterative": [n for k, v in ids.items() if k.startswith("iter:") for n in v],
        "one_shot": [n for k, v in ids.items() if k.startswith("oneshot:") for n in v],
        "by_model_group": ids,
        "unfinished": unfinished,
        "pair": ["qwen4-a_iter_01", "gpt5mini_iter_01"],
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python tests/compare_fixtures.py <out_runs_dir>")
    info = write_demo(sys.argv[1])
    print(json.dumps(info, indent=2))
