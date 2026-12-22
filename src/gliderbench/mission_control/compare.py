"""``GET /api/compare``: scored runs grouped by condition set and model group.

Grouping and statistics come from :mod:`gliderbench.run_groups`, the same code the sweep
dashboard uses. This module only reads files already on disk: it never runs a simulation or an
evaluation, and the starter's score comes from the scorecards' ``vs_starter`` blocks.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from gliderbench.config import BENCHMARK_VERSION, DEFAULT_BUDGET_BY_MODE, SCORING_SINCE_VERSION
from gliderbench.redteam_v2 import load_class_references
from gliderbench.run_groups import (
    group_by_conditions,
    group_key,
    load_run_entry,
    model_group_id,
    model_group_rows,
    normalized_model_config,
    pareto_ids,
    read_json,
    run_model_and_config,
    run_score,
    efficiency_curve,
)
from gliderbench.stats import paired_comparison

from .classes import class_label
from .runs import REFERENCE_DESIGN, REFERENCE_DESIGN_BEFORE_V4, _is_run_dir, derive_status, is_run_dir_name, resolve_run_dir

PAIR_FIELDS = ("n_seeds", "mean_delta_m", "ci95_low_m", "ci95_high_m", "wins", "losses", "ties", "distinguishable")
MIN_RUNS_FOR_CI = 3


def parse_requested(raw: str | None) -> list[str] | None:
    """The ``runs=`` query value as a list of distinct ids in request order; None when absent."""
    if raw is None:
        return None
    out: list[str] = []
    for part in raw.split(","):
        part = part.strip()
        if part and part not in out:
            out.append(part)
    return out


def _rd(v: Any, nd: int = 4) -> Any:
    return round(float(v), nd) if isinstance(v, (int, float)) and not isinstance(v, bool) else v


def _version_of(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 1 else 1


def _first_version(params: dict[str, Any], live: dict[str, Any]) -> int:
    return _version_of(params.get("benchmark_version") or live.get("benchmark_version"))


def _unfinished_conditions(params: dict[str, Any]) -> dict[str, Any] | None:
    """What a run that never finished says about its conditions (only the keys it states)."""
    mode = params.get("mode")
    if not mode:
        return None
    known: dict[str, Any] = {"mode": mode}
    budget = params.get("budget")
    budget = DEFAULT_BUDGET_BY_MODE.get(str(mode)) if budget is None else budget
    if budget is not None:
        known["flight_budget"] = budget
    for key in ("track", "split", "starting_design", "design_version", "construction_class", "noisy_sensors", "max_turns"):
        if params.get(key) is not None:
            known[key] = params[key]
    known.setdefault("starting_design", "starter")
    # A run queued before the benchmark recorded its version is version 1.
    known["benchmark_version"] = params.get("benchmark_version") or 1
    return known


def _match_group(known: dict[str, Any] | None, groups: list[dict[str, Any]]) -> str | None:
    """Key of the one condition group consistent with ``known``; None when none or several fit."""
    if not known:
        return None
    fits = [
        g["key"] for g in groups
        if g["conditions"].get("benchmark_version", 1) == known.get("benchmark_version", 1)
        and all(k not in g["conditions"] or g["conditions"][k] == v for k, v in known.items() if k != "benchmark_version")
    ]
    return fits[0] if len(fits) == 1 else None


def _unfinished_record(d: Path, now: float) -> dict[str, Any]:
    run_json = read_json(d / "run.json")
    run_json = run_json if isinstance(run_json, dict) else {}
    summary = read_json(d / "run_summary.json")
    summary = summary if isinstance(summary, dict) else {}
    live = read_json(d / "live_state.json")
    live = live if isinstance(live, dict) else {}
    params = run_json.get("params") if isinstance(run_json.get("params"), dict) else {}
    model, cfg = run_model_and_config(d, summary, run_json)
    model = model or (str(live["model"]) if live.get("model") else None)
    if cfg is None and not params and isinstance(live.get("model_config"), dict):
        cfg = normalized_model_config(live["model_config"])
    version = _first_version(params, live)
    known = _unfinished_conditions(params)
    if known:
        known["benchmark_version"] = version
    return {
        "run_id": d.name,
        "status": derive_status(d, now),
        "model": model,
        "model_group": model_group_id(model, cfg) if model else None,
        "group_key": None,
        "benchmark_version": version,
        "_known": known,
    }


def _seed_table(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[int, dict[str, Any]] = {}
    for e in entries:
        for r in e["_scorecard"].get("seed_results") or []:
            if isinstance(r, dict) and r.get("seed_id") is not None:
                seen.setdefault(int(r["seed_id"]), {"seed_id": int(r["seed_id"]), "name": r.get("name"), "regime": r.get("regime")})
    return [seen[k] for k in sorted(seen)]


def _per_seed(sc: dict[str, Any], seeds: list[dict[str, Any]]) -> tuple[list[Any] | None, list[Any] | None]:
    rows = {int(r["seed_id"]): r for r in (sc.get("seed_results") or []) if isinstance(r, dict) and r.get("seed_id") is not None}
    if not rows:
        return None, None
    scores: list[Any] = []
    breaks: list[Any] = []
    for s in seeds:
        r = rows.get(s["seed_id"])
        if r is None:
            scores.append(None)
            breaks.append(None)
        else:
            scores.append(_rd(r.get("score_m", max(0.0, float(r.get("x_land_m", 0.0))))))
            breaks.append(bool(r.get("structural_failure")))
    return scores, breaks


def _run_item(e: dict[str, Any], seeds: list[dict[str, Any]]) -> dict[str, Any]:
    sc = e["_scorecard"]
    summary = e["_summary"]
    scores, breaks = _per_seed(sc, seeds)
    updated = e.get("_updated_at")
    return {
        "run_id": e["id"],
        "model_group": e["model_group"],
        "valid": e["valid"],
        "submission_kind": e["submission_kind"] if e["submission_kind"] in ("explicit", "recovered", "none") else "unknown",
        "score_m": run_score(e),
        "raw_score_m": e["primary_score_m"],
        "intact_score_m": e["intact_score_m"] if e["valid"] else 0.0,
        "median_distance_m": e["median_distance_m"],
        "break_rate": float(sc.get("structural_failure_rate", 0.0)),
        "seed_scores_m": scores,
        "seed_breaks": breaks,
        "regimes": e["regime_breakdown"],
        "efficiency": efficiency_curve(e),
        "cost": {
            "usd": e["cost_usd"],
            "status": e["cost_status"],
            "basis": e["cost_basis"],
            "tokens": e["tokens"],
            "llm_s": e["llm_s"],
            "wall_s": e["elapsed_s"],
        },
        "flights_used": e["flights_used"],
        "flight_budget": e["flight_budget"],
        "updated_at": updated if updated is not None else (summary.get("updated_at") if isinstance(summary, dict) else None),
    }


def _model_item(row: dict[str, Any], run_ids: list[str], n_unfinished: int) -> dict[str, Any]:
    n = row["n_runs"]
    ci = n >= MIN_RUNS_FOR_CI
    return {
        "id": row["model_group"],
        "model": row["model_id"],
        "model_config": row["model_config"],
        "color_index": 0,  # filled in once every model group of the response is known
        "run_ids": run_ids,
        "n_unfinished": n_unfinished,
        "score": {
            "n": n,
            "mean": row["mean"],
            "std": row["std"],
            "min": row["min"],
            "max": row["max"],
            "ci95_low": row["ci95_low"] if ci else None,
            "ci95_high": row["ci95_high"] if ci else None,
        },
        "mean_intact_m": row["mean_intact"],
        "submit_rate": row["submit_rate"],
        "valid_rate": row["valid_rate"],
        "cost": {
            "n_priced": row["n_priced"],
            "mean_usd": row["mean_usd"],
            "mean_tokens": row["mean_tokens"],
            "mean_llm_s": row["mean_llm_s"],
            "mean_wall_s": row["mean_wall_s"],
        },
        "efficiency_mean": row["efficiency_mean"],
    }


def _pareto(runs: list[dict[str, Any]]) -> dict[str, list[str]]:
    pick = {
        "usd": lambda r: r["cost"]["usd"],
        "tokens": lambda r: r["cost"]["tokens"],
        "llm_s": lambda r: r["cost"]["llm_s"],
        "wall_s": lambda r: r["cost"]["wall_s"],
    }
    out: dict[str, list[str]] = {}
    for name, get in pick.items():
        pts = [(r["run_id"], float(get(r)), float(r["score_m"])) for r in runs if get(r) is not None]
        front = pareto_ids(pts)
        out[name] = [r["run_id"] for r in runs if r["run_id"] in front]
    return out


def _build_group(g: dict[str, Any], unfinished: list[dict[str, Any]]) -> dict[str, Any]:
    entries = g["entries"]
    cond = g["conditions"]
    seeds = _seed_table(entries)
    regimes = list(dict.fromkeys(s["regime"] for s in seeds if s["regime"]))
    for e in entries:
        for rg in e["regime_breakdown"]:
            if rg not in regimes:
                regimes.append(rg)

    rows = model_group_rows(entries)
    order = {r["model_group"]: i for i, r in enumerate(rows)}
    run_items = sorted(
        (_run_item(e, seeds) for e in entries),
        key=lambda r: (order[r["model_group"]], -r["score_m"], r["run_id"]),
    )
    models = []
    for r in rows:
        ids = [x["run_id"] for x in run_items if x["model_group"] == r["model_group"]]
        n_unf = sum(1 for u in unfinished if u["group_key"] == g["key"] and u["model_group"] == r["model_group"])
        models.append(_model_item(r, ids, n_unf))

    starter = None
    for e in sorted(entries, key=lambda e: e["id"]):
        vs = e.get("vs_starter") or {}
        if vs.get("starter_score_m") is not None:
            starter = {"score_m": vs["starter_score_m"], "intact_score_m": vs.get("starter_intact_score_m")}
            break
    class_id = cond.get("construction_class") or "open"
    on_standard_val = cond.get("track") == "standard" and cond.get("split", "val") == "val"
    reference = None
    if on_standard_val and cond.get("design_version", 1) == 1:
        # The v1 reference design was measured on the validation seeds of the standard track.
        v1 = REFERENCE_DESIGN if _version_of(cond.get("benchmark_version")) >= 4 else REFERENCE_DESIGN_BEFORE_V4
        reference = {"name": v1["name"], "score_m": v1["primary_score_m"]}
    elif on_standard_val and cond.get("design_version") == 2 and _version_of(cond.get("benchmark_version")) >= SCORING_SINCE_VERSION:
        # A v2 class has its own reference and starter, measured the same way (data/class_references.json)
        # under today's scoring: a group from before it was scored by other rules and has neither.
        known = load_class_references().get(class_id) or {}
        reference = known.get("reference")
        if starter is None and known.get("starter_score_m") is not None:
            starter = {"score_m": known["starter_score_m"], "intact_score_m": None}
    return {
        "key": g["key"],
        "label": g["label"],
        "class_id": class_id,
        "class_label": class_label(class_id),
        "conditions": cond,
        "benchmark_version": _version_of(cond.get("benchmark_version")),
        "legacy": g["legacy"],
        "iterative": cond.get("mode") != "one_shot",
        "seeds": seeds,
        "regimes": regimes,
        "reference": reference,
        "starter": starter,
        "checkpoints": sorted({p["flights"] for r in run_items for p in r["efficiency"]}),
        "models": models,
        "runs": run_items,
        "pareto": _pareto(run_items),
    }


def _pair(requested: list[str], entries_by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    a_id, b_id = requested
    out: dict[str, Any] = {"a": a_id, "b": b_id, "comparable": False, "reason": None, **{k: None for k in PAIR_FIELDS}}
    a, b = entries_by_id.get(a_id), entries_by_id.get(b_id)
    if a is None or b is None:
        out["reason"] = "a run is not scored"
        return out
    if group_key(a["_conditions"], a["_legacy"]) != group_key(b["_conditions"], b["_legacy"]):
        out["reason"] = "different conditions"
        return out
    rows_a = [r for r in (a["_scorecard"].get("seed_results") or []) if isinstance(r, dict)]
    rows_b = [r for r in (b["_scorecard"].get("seed_results") or []) if isinstance(r, dict)]
    if not rows_a or not rows_b:
        out["reason"] = "a run has no per-seed scores"
        return out
    if {int(r["seed_id"]) for r in rows_a} != {int(r["seed_id"]) for r in rows_b}:
        out["reason"] = "different seed sets"
        return out
    cmp = paired_comparison(b["_scorecard"], a["_scorecard"])  # b minus a
    if cmp is None:
        out["reason"] = "different seed sets"
        return out
    out["comparable"] = True
    for k in PAIR_FIELDS:
        out[k] = cmp[k]
    return out


def build_compare(runs_dir: Path, runs_param: str | None = None, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    runs_dir = Path(runs_dir)
    requested = parse_requested(runs_param)

    dirs: list[Path] = []
    missing: list[str] = []
    if requested is None:
        if runs_dir.exists():
            for d in sorted(runs_dir.iterdir()):
                try:
                    if _is_run_dir(d):
                        dirs.append(d)
                except OSError:
                    continue
    else:
        for rid in requested:
            d = None if ("/" in rid or "\\" in rid or not is_run_dir_name(rid)) else resolve_run_dir(runs_dir, rid)
            if d is None or not _is_run_dir(d):
                missing.append(rid)
            else:
                dirs.append(d)

    entries: list[dict[str, Any]] = []
    unfinished: list[dict[str, Any]] = []
    for d in dirs:
        e = load_run_entry(d)
        if e is not None:
            entries.append(e)
        else:
            unfinished.append(_unfinished_record(d, now))
    unscored = [u["run_id"] for u in unfinished] if requested is not None else []

    cond_groups = group_by_conditions(entries)
    for u in unfinished:
        u["group_key"] = _match_group(u.pop("_known"), cond_groups)
    groups = [_build_group(g, unfinished) for g in cond_groups]

    # Colours are stable for the runs dir: the index is the model group's position among the model
    # groups of every scored run, not just those in this response.
    if requested is None:
        all_entries = entries
    else:
        all_entries = []
        if runs_dir.exists():
            for d in sorted(runs_dir.iterdir()):
                try:
                    if _is_run_dir(d):
                        e = load_run_entry(d)
                        if e is not None:
                            all_entries.append(e)
                except OSError:
                    continue
    mg_ids = sorted({e["model_group"] for e in all_entries} | {m["id"] for g in groups for m in g["models"]})
    color = {mg: i for i, mg in enumerate(mg_ids)}
    for g in groups:
        for m in g["models"]:
            m["color_index"] = color[m["id"]]

    pair = _pair(requested, {e["id"]: e for e in entries}) if requested is not None and len(requested) == 2 else None
    return {
        "generated_at": now,
        "selection": {"requested": requested, "missing": missing, "unscored": unscored},
        "benchmark_version": BENCHMARK_VERSION,
        "groups": groups,
        "unfinished": sorted(unfinished, key=lambda u: u["run_id"]),
        "pair": pair,
    }

