"""Synthetic runs for the Compare page: tests build small ones, the CLI writes a demo runs dir.

    python tests/compare_fixtures.py <out_runs_dir>

writes a deterministic demo dataset (real seed names and regimes from ``gliderbench.seeds``,
standard track, val split, 20 seeds) with every case the Compare page has to show, and loads
in Mission Control's home page and run page without errors. Only files the readers use are
written: no transcripts, and of a flight's files only what its replay needs.
"""

from __future__ import annotations

import json
import math
import random
import sys
import zlib
from pathlib import Path
from typing import Any

from gliderbench.config import BENCHMARK_VERSION, RunConfig
from gliderbench.held_out_flights import flights_dir, index_path, path_points
from gliderbench.redteam_v2 import load_class_references
from gliderbench.seeds import get_eval_seeds
from soarsim.cli import TELEMETRY_COLUMNS, design_digest

NOW = 1_766_246_400.0  # fixed clock of the demo data
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"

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


def seed_rows(scores: list[float], breaks: list[bool] | None = None,
              sides: list[float] | None = None) -> list[dict[str, Any]]:
    """Rows of a scorecard. A negative score is a landing behind the thrower, which counts 0. Without ``sides`` the
    rows have no sideways position, like a very old scorecard's."""
    breaks = breaks or [False] * len(scores)
    rows = [
        {"seed_id": s.seed_id, "name": s.name, "regime": s.regime, "x_land_m": sc, "score_m": max(sc, 0.0),
         "structural_failure": bool(b), "termination": "ground_contact"}
        for s, sc, b in zip(SEEDS, scores, breaks)
    ]
    for row, side in zip(rows, sides or []):
        row["y_land_m"] = side
    return rows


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
    seed_sides: list[float] | None = None,
    design: Path | None = None,
) -> Path:
    """A completed run: run.json, live_state.json, run_summary.json (with scorecard)."""
    d = root / name
    cond = cond if cond is not None else conditions()
    if seed_scores is None and valid and score is not None:
        seed_scores = [score] * len(SEEDS)
    rows = seed_rows(seed_scores, breaks, seed_sides) if (valid and seed_scores is not None) else None
    sc = scorecard(name, rows, valid=valid, primary=None if rows else score, vs_starter=vs_starter)
    if design is not None:
        (d / "workspace").mkdir(parents=True, exist_ok=True)
        (d / "workspace" / "design.yaml").write_bytes(design.read_bytes())
        sc["design_sha256"] = design_digest(design.read_bytes())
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


def flight_path(x: float, y: float, n: int = 60) -> list[tuple[float, float]]:
    """A ground track from the throw to (x, y): nearly straight at first, then off to the side. A landing behind the
    thrower is reached by flying out and coming back round."""
    out = []
    for k in range(n + 1):
        t = k / n
        loop = math.sin(math.pi * t) if x < 0 else 0.0
        out.append((x * t + 12.0 * loop, y * t**2.3 + 6.0 * loop * t))
    return out


def write_flights(run: Path, *, skip: tuple[int, ...] = (), paths: dict[int, list[tuple[float, float]]] | None = None) -> None:
    """The saved flights of a scored run, as `HeldOutFlightRecorder` leaves them, ending at the scorecard's landings.

    The seeds in ``skip`` are not saved; ``paths`` gives a seed a ground track of its own.
    """
    rows = json.loads((run / "run_summary.json").read_text(encoding="utf-8"))["scorecard"]["seed_results"]
    index = []
    for r in rows:
        seed = r["seed_id"]
        if seed in skip:
            continue
        points = (paths or {}).get(seed) or flight_path(r["x_land_m"], r.get("y_land_m", 0.0))
        telemetry = [
            {"t": 0.05 * i, "x": x, "y": y, "z": 1.5 * (1 - i / (len(points) - 1)), "airspeed": 7.0, "load_factor_g": 1.0}
            for i, (x, y) in enumerate(points)
        ]
        folder = flights_dir(run) / f"seed_{seed:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        lines = [",".join(TELEMETRY_COLUMNS)]
        lines += [",".join(f"{row.get(c, 0.0):.3f}" for c in TELEMETRY_COLUMNS) for row in telemetry]
        (folder / "telemetry.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (folder / "events.json").write_text("[]", encoding="utf-8")
        side_view, break_index = path_points([(row["t"], row["x"], row["z"]) for row in telemetry], None)
        index.append({
            "seed_id": seed, "name": r["name"], "regime": r["regime"], "dir": folder.name, "x_land_m": r["x_land_m"],
            "y_land_m": r.get("y_land_m", 0.0), "structural_failure": r["structural_failure"],
            "termination": r["termination"], "points": side_view, "break_index": break_index,
        })
    if index:
        _wjson(index_path(run), {"schema": 1, "track": "standard", "split": "val", "flights": index})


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

QWEN = "unsloth/Qwen4-35B-A3B-GGUF"
QWEN_A = {"context_length": 49152, "kv_cache_dtype": "q8_0"}
QWEN_B = {"context_length": 16384, "kv_cache_dtype": "q4_0"}
GPT = "openai/gpt-5-mini"
GEMMA = "google/gemma-4-27b-it"
DEEPSEEK = "deepseek/deepseek-v4"
LONG_NAME = "mudler/Ornith-1.5-35B-A3B-APEX-MTP-Uncensored-Heretic-GGUF:Q6_K"
SMALL = "LiquidAI/LFM3-1.7B-GGUF"

# (slug, model, model_config, skill, minutes per iterative run, million tokens, USD per run)
_DEMO_MODELS = [
    ("qwen4-a", QWEN, QWEN_A, 1.08, 21, 6.8, None),
    ("qwen4-b", QWEN, QWEN_B, 0.92, 38, 11.2, None),
    ("gpt5mini", GPT, None, 1.32, 12, 3.2, 0.31),
    ("gemma4", GEMMA, None, 0.85, 48, 4.4, None),
    ("deepseek", DEEPSEEK, None, 1.22, 15, 5.1, 0.12),
    ("ornith", LONG_NAME, None, 0.60, 64, 9.7, None),
    ("lfm3", SMALL, None, 0.30, 9, 0.6, None),
]
_DEMO_CLASSES = {"open": 1.0, "chuck": 0.62, "built_up": 0.78}  # how far the class flies, open = 1
# Cells that are not three ordinary runs, for iterative runs: (slug, class, start) -> what they are.
_DEMO_CASES = {
    ("gemma4", "open", "blank"): "one invalid",
    ("gemma4", "chuck", "blank"): "all invalid",
    ("deepseek", "chuck", "blank"): "two",
    ("ornith", "chuck", "blank"): "none",
    ("ornith", "built_up", "blank"): "one",
    ("lfm3", "open", "blank"): "none",
    ("lfm3", "chuck", "blank"): "none",
    ("lfm3", "built_up", "blank"): "none",
    ("lfm3", "open", "starter"): "starter",
    ("lfm3", "chuck", "starter"): "one starter",
    ("lfm3", "built_up", "starter"): "starter with one invalid",
    # Open, iterative, starter is the full table: seven models of three runs, one partly and one wholly invalid.
    ("gemma4", "open", "starter"): "one invalid",
    ("ornith", "open", "starter"): "all invalid",
}


def _demo_scores(name: str, skill: float) -> tuple[list[float], list[bool]]:
    rng = random.Random(zlib.crc32(name.encode()))
    run = skill * rng.uniform(0.9, 1.1)
    scores, breaks = [], []
    for s in SEEDS:
        broke = s.regime == "gusty_turbulence" and rng.random() < 0.15
        v = (_REGIME_BASE.get(s.regime, 20.0) + rng.gauss(0.0, 2.5)) * run * (0.3 if broke else 1.0)
        scores.append(round(max(0.0, v), 2))
        breaks.append(broke)
    return scores, breaks


def _demo_sides(name: str, scores: list[float]) -> list[float]:
    """Sideways landing positions: a lean of the run's own, growing with the distance."""
    rng = random.Random(zlib.crc32(("side" + name).encode()))
    lean = rng.choice((-1, 1))
    return [round((lean if rng.random() < 0.75 else -lean) * abs(rng.gauss(0.0, 0.14)) * abs(x) * math.sqrt(abs(x) / 30), 2)
            for x in scores]


def _demo_run(root: Path, name: str, model: tuple, cond: dict[str, Any], *, valid: bool, starter: bool) -> None:
    _, model_id, cfg, skill, minutes, mtok, usd = model
    rng = random.Random(zlib.crc32(("cost" + name).encode()))
    cls = cond["construction_class"]
    starter_m = load_class_references()[cls]["starter_score_m"]
    iterative = cond["mode"] != "one_shot"
    scores, breaks = ([starter_m] * len(SEEDS), None) if starter else _demo_scores(name, skill * _DEMO_CLASSES[cls] * (1.0 if iterative else 0.6))
    # Every run of an unchanged starter flies the same flights.
    sides = _demo_sides(f"starter {cls}" if starter else name, scores)
    if model[0] == "gpt5mini" and not starter and valid:
        if name.endswith("_01"):  # far out to the sides, and one lucky flight far past the reference
            sides[3], sides[8] = 27.0, -19.0
            scores[12] = round(1.9 * load_class_references()[cls]["reference"]["score_m"], 2)
        elif name.endswith("_02"):  # one that came back and landed behind the thrower
            scores[5], sides[5] = -3.5, 6.0
    final = sum(max(x, 0.0) for x in scores) / len(scores)
    used = rng.randint(3, 20) if iterative else 0
    eff = efficiency_points(starter_m, {
        k: round(final if starter else final * (1 - 0.7 * 2.718 ** (-k / 4)) * rng.uniform(0.9, 1.0), 4) if k <= used else None
        for k in (1, 5, 10, 20)
    }) if iterative and valid else []
    scale = rng.uniform(0.7, 1.3) * (1.0 if iterative else 0.25)
    tokens = int(mtok * 1e6 * scale)
    design = EXAMPLES / f"starter_{cls}_v2.yaml"
    if not (starter and design.is_file()):  # not every class has a starter file
        design = EXAMPLES / f"reference_{cls}_v2.yaml"
    run = write_scored_run(
        root, name, model=model_id, model_config=cfg, cond=cond, seed_scores=scores, breaks=breaks, valid=valid,
        seed_sides=sides, design=design if valid else None,
        kind="recovered" if model[0] == "qwen4-b" and name.endswith("_03") else "explicit",
        efficiency=eff, elapsed_s=round(minutes * 60 * scale, 1), flights_used=used,
        cost=cost_block("complete" if usd else "unpriced", round(usd * scale, 4) if usd else None, "api" if usd else None,
                        int(tokens * 0.9), tokens - int(tokens * 0.9), 40, round(minutes * 40 * scale, 1)),
    )
    # Older versions saved no flights; neither did any run of one model here, nor another model's third runs.
    current = cond.get("benchmark_version") == BENCHMARK_VERSION
    if valid and current and model[0] != "deepseek" and not (model[0] == "gpt5mini" and name.endswith("_03")):
        missing = tuple(SEED_IDS[i] for i in (2, 3, 8, 13, 14, 17)) if model[0] == "qwen4-a" and name.endswith("_01") else ()
        write_flights(run, skip=missing)


def write_demo(out_runs_dir: str | Path) -> dict[str, Any]:
    """Write the demo runs dir; returns the ids of its scored and its stopped runs.

    Every run in it has ended. A queued one would be started by the Mission Control that serves the folder.
    """
    root = Path(out_runs_dir)
    root.mkdir(parents=True, exist_ok=True)
    scored: list[str] = []
    for mode in ("iterative", "one_shot"):
        for start in ("blank", "starter"):
            for cls in _DEMO_CLASSES:
                cond = conditions(mode, None, start, design_version=2, construction_class=cls)
                for model in _DEMO_MODELS:
                    case = _DEMO_CASES.get((model[0], cls, start), "") if mode == "iterative" else ""
                    if case == "none":
                        continue
                    n = 2 if case == "two" else 1 if case in ("one", "one starter") else 3
                    for i in range(1, n + 1):
                        invalid = case == "all invalid" or (case.endswith("one invalid") and i == 1)
                        name = f"{model[0]}_{cls}_{mode}_{start}_{i:02d}"
                        _demo_run(root, name, model, cond, valid=not invalid, starter="starter" in case)
                        scored.append(name)
    # An older version, with runs under a second set of settings: the page then offers a settings menu.
    old = conditions("iterative", None, "blank", design_version=2, construction_class="open", benchmark_version=2)
    for suffix, cond in (("v2", old), ("v2_short", {**old, "max_turns": 40})):
        for model in _DEMO_MODELS[:3]:
            name = f"{model[0]}_{suffix}_01"
            _demo_run(root, name, model, cond, valid=True, starter=False)
            scored.append(name)
    it = conditions("iterative", None, "blank", design_version=2)
    unfinished = [
        write_unfinished_run(root, "qwen4-a_stopped", status="stopped", model=QWEN, model_config=QWEN_A, cond=it).name,
        write_unfinished_run(root, "gpt5mini_failed", status="failed", model=GPT, cond=it).name,
    ]
    return {"scored": scored, "unfinished": unfinished}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python tests/compare_fixtures.py <out_runs_dir>")
    info = write_demo(sys.argv[1])
    print(json.dumps(info, indent=2))
