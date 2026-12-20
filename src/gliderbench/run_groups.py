"""Scored runs, grouped by experimental conditions and then by model group.

This is the single place that decides which runs may be compared and how a model's runs are
summarised. The sweep dashboard (``gliderbench.dashboard``) and Mission Control's Compare page
(``gliderbench.mission_control.compare``) both build on it, so they cannot disagree.

* A **condition group** holds runs made under one set of conditions (``config.condition_key``).
  Runs saved before conditions were recorded are grouped separately (``legacy``).
* A **model group** is a model id plus its normalised model settings. The same model loaded
  with different settings is a different model group and is never pooled with another.
* Statistics are taken per model group inside one condition group; an invalid final design
  counts as a score of 0.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from gliderbench.config import condition_key, condition_label, infer_conditions
from gliderbench.stats import summarize_repeats

Enricher = Callable[[Path, dict[str, Any], dict[str, Any], dict[str, Any]], dict[str, Any]]


def read_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


# ---------------------------------------------------------------------------
# Model groups
# ---------------------------------------------------------------------------

def normalized_model_config(raw: Any) -> dict[str, Any] | None:
    """A stored model config in canonical sparse form; None when it asks for nothing."""
    if not isinstance(raw, dict) or not raw:
        return None
    from gliderbench.model_config import normalize_model_config

    try:
        cfg = normalize_model_config(raw, strict=False)
    except Exception:  # a config another version saved: keep it as stored rather than lose the variant
        cfg = dict(raw)
    return cfg or None


def model_group_id(model: str, model_config: dict[str, Any] | None) -> str:
    """Stable id of (model, normalised model_config): ``mg-`` plus 8 hex digits."""
    payload = json.dumps([model, model_config or {}], sort_keys=True, separators=(",", ":"), default=str)
    return "mg-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]


def model_display_name(model: str, model_config: dict[str, Any] | None) -> str:
    """The model id, followed by a short summary of its settings when it has any."""
    if not model_config:
        return model
    from gliderbench.model_config import summarize

    return f"{model} ({summarize(model_config)})"


# ---------------------------------------------------------------------------
# Loading scored runs
# ---------------------------------------------------------------------------

def intact_score(sc: dict[str, Any]) -> float:
    """Mean distance with broken flights counted as zero (recomputed for scorecards saved without it)."""
    if sc.get("intact_score_m") is not None:
        return float(sc["intact_score_m"])
    seeds = [r for r in (sc.get("seed_results") or []) if isinstance(r, dict)]
    if not seeds:
        return float(sc.get("primary_score_m", 0.0))
    total = sum(0.0 if r.get("structural_failure") else float(r.get("score_m", max(0.0, float(r.get("x_land_m", 0.0))))) for r in seeds)
    return round(total / len(seeds), 4)


def entry_cost(summary: dict[str, Any]) -> dict[str, Any]:
    """A run's cost fields; usd is None unless the run was priced."""
    c = summary.get("cost") if isinstance(summary.get("cost"), dict) else None
    if not c:
        return {"cost_usd": None, "cost_status": None, "cost_basis": None, "tokens": None, "llm_s": None}
    tok = c.get("tokens") or {}
    priced = c.get("status") in ("complete", "lower_bound") and c.get("usd") is not None
    reported = int((c.get("calls_by_usage") or {}).get("reported") or 0)
    return {
        "cost_usd": float(c["usd"]) if priced else None,
        "cost_status": c.get("status"),
        "cost_basis": c.get("basis"),
        # None, not 0, when the server never reported usage: a count nobody gave is unknown.
        "tokens": int(tok.get("prompt") or 0) + int(tok.get("output") or 0) if reported else None,
        "llm_s": c.get("llm_s"),
    }


def scorecard_of(run_dir: Path, summary: dict[str, Any] | None = None) -> dict[str, Any] | None:
    summary = summary if summary is not None else (read_json(run_dir / "run_summary.json") or {})
    sc = summary.get("scorecard") if isinstance(summary, dict) else None
    sc = sc or read_json(run_dir / "eval" / "scorecard.json")
    return sc if isinstance(sc, dict) else None


def run_model_and_config(run_dir: Path, summary: dict[str, Any], run_json: dict[str, Any]) -> tuple[str | None, dict[str, Any] | None]:
    params = run_json.get("params") if isinstance(run_json.get("params"), dict) else {}
    model = summary.get("model") or params.get("model")
    raw_cfg = params.get("model_config") if params.get("model_config") is not None else summary.get("model_config")
    return (str(model) if model else None), normalized_model_config(raw_cfg)


def _mtime(p: Path) -> float | None:
    try:
        return p.stat().st_mtime
    except OSError:
        return None


def load_run_entry(d: Path, enrich: Enricher | None = None) -> dict[str, Any] | None:
    """The scored-run entry for one run directory, or None when it has no scorecard."""
    summary = read_json(d / "run_summary.json")
    summary = summary if isinstance(summary, dict) else {}
    sc = scorecard_of(d, summary)
    if sc is None:
        return None
    run_json = read_json(d / "run.json")
    run_json = run_json if isinstance(run_json, dict) else {}
    conditions = infer_conditions(summary, sc)
    legacy = bool(conditions.pop("_legacy", False))
    model, model_config = run_model_and_config(d, summary, run_json)
    model = model or sc.get("design_name") or d.name
    submission = summary.get("submission") if isinstance(summary.get("submission"), dict) else {}
    kind = submission.get("kind")
    if kind is None:
        # Runs saved before submissions were frozen: the flag is all there is.
        kind = "explicit" if summary.get("submitted") else ("recovered" if "submitted" in summary else "unknown")
    entry: dict[str, Any] = {
        "id": d.name,
        "model": model,
        "model_config": model_config,
        "model_group": model_group_id(model, model_config),
        "model_label": model_display_name(model, model_config),
        "design_name": sc.get("design_name", d.name),
        "valid": bool(sc.get("valid", False)),
        "primary_score_m": float(sc.get("primary_score_m", 0.0)),
        "intact_score_m": intact_score(sc),
        "median_distance_m": float(sc.get("median_distance_m", 0.0)),
        "min_distance_m": float(sc.get("min_distance_m", 0.0)),
        "max_distance_m": float(sc.get("max_distance_m", 0.0)),
        "break_rate_pct": round(float(sc.get("structural_failure_rate", 0.0)) * 100.0, 1),
        "calm_ld": float(sc.get("calm_steady_glide_ratio", sc.get("mean_effective_glide_ratio", 0.0))),
        "rms_y": float(sc.get("rms_lateral_drift_m", 0.0)),
        "flights_used": summary.get("flights_used"),
        "flight_budget": summary.get("flight_budget"),
        "elapsed_s": summary.get("elapsed_s"),
        **entry_cost(summary),
        "submission_kind": kind,
        "submission_reason": submission.get("reason"),
        "vs_starter": sc.get("vs_starter") if isinstance(sc.get("vs_starter"), dict) else None,
        "efficiency": summary.get("efficiency") or [],
        "regime_breakdown": sc.get("regime_breakdown") or {},
        # underscore keys are working data, not part of any published payload
        "_conditions": conditions,
        "_legacy": legacy,
        "_scorecard": sc,
        "_summary": summary,
        "_updated_at": _mtime(d / "run_summary.json") or _mtime(d / "eval" / "scorecard.json"),
    }
    if enrich is not None:
        entry.update(enrich(d, summary, sc, conditions))
    return entry


def load_run_entries(
    runs_dir: str | Path,
    *,
    only: Iterable[str] | None = None,
    exclude: Sequence[str] = (),
    enrich: Enricher | None = None,
) -> list[dict[str, Any]]:
    """Scored runs of a runs dir (all of them, or only the named ones), sorted by run id.

    Directories whose name starts with ``_`` or ``.`` and those named in ``exclude`` are ignored.
    """
    rdir = Path(runs_dir)
    if not rdir.exists():
        return []
    skip = set(exclude)
    wanted = None if only is None else set(only)
    out: list[dict[str, Any]] = []
    for d in sorted(rdir.iterdir()):
        if not d.is_dir() or d.name.startswith(("_", ".")) or d.name in skip:
            continue
        if wanted is not None and d.name not in wanted:
            continue
        entry = load_run_entry(d, enrich)
        if entry is not None:
            out.append(entry)
    return out


def public_entry(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if not k.startswith("_")}


# ---------------------------------------------------------------------------
# Grouping
# ---------------------------------------------------------------------------

def group_key(conditions: dict[str, Any], legacy: bool) -> str:
    return condition_key(conditions) + ("|legacy" if legacy else "")


def group_by_conditions(entries: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Condition groups, non-legacy first, then more runs first, then label."""
    groups: dict[str, dict[str, Any]] = {}
    for e in entries:
        key = group_key(e["_conditions"], e["_legacy"])
        g = groups.setdefault(
            key,
            {
                "key": key,
                "label": condition_label(e["_conditions"]),
                "conditions": e["_conditions"],
                "legacy": e["_legacy"],
                "entries": [],
            },
        )
        g["entries"].append(e)
    return sorted(groups.values(), key=lambda g: (g["legacy"], -len(g["entries"]), g["label"]))


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def run_score(e: dict[str, Any]) -> float:
    """The score a run counts for: an invalid final design is a real outcome and counts as zero."""
    return e["primary_score_m"] if e["valid"] else 0.0


def cost_fields(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Cost summary over one model group's runs. Unpriced runs are left out of the dollar figures
    (never counted as $0); ``n_priced`` says how many runs the figures cover."""
    priced = [r for r in runs if r.get("cost_usd") is not None]
    with_usage = [r for r in runs if r.get("tokens") is not None]
    timed = [r for r in runs if r.get("llm_s") is not None]
    walled = [r for r in runs if r.get("elapsed_s") is not None]
    bases = {r.get("cost_basis") for r in priced if r.get("cost_basis")}
    out: dict[str, Any] = {
        "n_priced": len(priced),
        # runs whose endpoint tracks cost at all (priced or not): "0/N priced" only means something for these
        "n_tracked": sum(1 for r in runs if r.get("cost_status") not in (None, "untracked")),
        "mean_usd": None,
        "score_per_usd": None,
        "cost_lower_bound": any(r.get("cost_status") == "lower_bound" for r in priced),
        "cost_basis": (bases.pop() if len(bases) == 1 else "mixed") if bases else None,
        "mean_tokens": round(sum(r["tokens"] for r in with_usage) / len(with_usage)) if with_usage else None,
        # model time is measured here, so it is known even when the server reported no token counts
        "mean_llm_s": round(sum(float(r["llm_s"]) for r in timed) / len(timed), 1) if timed else None,
        "mean_wall_s": round(sum(float(r["elapsed_s"]) for r in walled) / len(walled), 1) if walled else None,
        "pareto": False,
    }
    if priced:
        mean_usd = sum(r["cost_usd"] for r in priced) / len(priced)
        out["mean_usd"] = round(mean_usd, 6)
        # Score per dollar over the same priced runs, so the two figures describe one set of runs.
        mean_score = sum(run_score(r) for r in priced) / len(priced)
        out["mean_score_priced"] = round(mean_score, 4)
        out["score_per_usd"] = round(mean_score / mean_usd, 2) if mean_usd > 0 else None
    return out


def pareto_ids(points: Sequence[tuple[str, float, float]]) -> set[str]:
    """Ids of (id, cost, score) points no other point beats on both cost (lower) and score (higher)."""
    keep: set[str] = set()
    for pid, cost, score in points:
        if not any(
            oid != pid and oc <= cost and os_ >= score and (oc < cost or os_ > score)
            for oid, oc, os_ in points
        ):
            keep.add(pid)
    return keep


def mark_pareto(rows: list[dict[str, Any]]) -> None:
    """Flag the model rows no other row beats on both cost (lower) and score (higher)."""
    pts = [(str(i), r["mean_usd"], r["mean_score_priced"]) for i, r in enumerate(rows)
           if r.get("mean_usd") is not None and r.get("mean_score_priced") is not None]
    front = pareto_ids(pts)
    for i, r in enumerate(rows):
        if r.get("mean_usd") is not None and r.get("mean_score_priced") is not None:
            r["pareto"] = str(i) in front


def efficiency_curve(entry: dict[str, Any]) -> list[dict[str, float]]:
    """A run's held-out score after k flights, for the checkpoints it reached."""
    pts = []
    for p in entry.get("efficiency") or []:
        if isinstance(p, dict) and p.get("reached", True) and p.get("score_m") is not None and p.get("flights") is not None:
            pts.append({"flights": int(p["flights"]), "score_m": float(p["score_m"])})
    return sorted(pts, key=lambda p: p["flights"])


def efficiency_mean(runs: Sequence[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """Mean efficiency curve over the runs that have one; None unless at least two do."""
    curves = [c for c in (efficiency_curve(r) for r in runs) if c]
    if len(curves) < 2:
        return None
    by_k: dict[int, list[float]] = {}
    for c in curves:
        for p in c:
            by_k.setdefault(p["flights"], []).append(p["score_m"])
    return [{"flights": k, "score_m": round(sum(v) / len(v), 4), "n": len(v)} for k, v in sorted(by_k.items())]


def model_group_rows(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per model group within a condition group, best mean score first.

    ``model`` is a display name that tells settings variants of one model apart; ``model_id`` is
    the bare model id.
    """
    by_group: dict[str, list[dict[str, Any]]] = {}
    for e in entries:
        by_group.setdefault(e.get("model_group") or model_group_id(str(e["model"]), e.get("model_config")), []).append(e)
    rows: list[dict[str, Any]] = []
    for mg, runs in by_group.items():
        model = str(runs[0]["model"])
        cfg = runs[0].get("model_config")
        stats = summarize_repeats([run_score(r) for r in runs])
        improvements = [r["vs_starter"]["mean_delta_m"] for r in runs if r.get("vs_starter")]
        rows.append(
            {
                "model": model_display_name(model, cfg),
                "model_id": model,
                "model_group": mg,
                "model_config": cfg,
                "run_ids": [r.get("id") for r in runs],
                **stats,
                "mean_intact": round(sum(r["intact_score_m"] if r["valid"] else 0.0 for r in runs) / len(runs), 4),
                "mean_improvement": round(sum(improvements) / len(improvements), 4) if improvements else None,
                "submit_rate": round(sum(1 for r in runs if r["submission_kind"] == "explicit") / len(runs), 4),
                "valid_rate": round(sum(1 for r in runs if r["valid"]) / len(runs), 4),
                **cost_fields(runs),
                "efficiency_mean": efficiency_mean(runs),
            }
        )
    # two variants whose settings summarise alike still need distinct names
    names = [r["model"] for r in rows]
    for r in rows:
        if names.count(r["model"]) > 1:
            r["model"] += f" #{r['model_group'][3:7]}"
    rows.sort(key=lambda r: r["mean"] if r["mean"] is not None else -1.0, reverse=True)
    mark_pareto(rows)
    return rows
