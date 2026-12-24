"""``GET /api/compare``: every scored run as tables of model setups by class.

Grouping and statistics come from :mod:`gliderbench.run_groups`, the same code the sweep
dashboard uses. A condition group there is one class under one mode, starting design and
settings, so it becomes one column here. This module only reads files already on disk: it never
runs a simulation or an evaluation.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Sequence

from gliderbench.config import BENCHMARK_VERSION, DEFAULT_BUDGET_BY_MODE, EFFICIENCY_CHECKPOINTS, SCORING_SINCE_VERSION
from gliderbench.redteam_v2 import load_class_references
from gliderbench.run_groups import (
    efficiency_curve,
    group_by_conditions,
    load_run_entry,
    model_group_rows,
    read_json,
    run_score,
)

from .classes import class_label
from .held_out import _scored_rows
from .runs import REFERENCE_DESIGN, REFERENCE_DESIGN_BEFORE_V4, _is_run_dir, _safe_float, derive_status

MIN_RUNS_FOR_CI = 3
DEFAULT_MAX_TURNS = 100
SAME_SCORE_M = 0.001

# What `data/class_references.json` held for benchmark versions 2 and 3: the same designs, measured in the
# winds those versions used. Without them an archived table would have nothing to be measured against.
CLASS_REFERENCES_V2_V3: dict[str, dict[str, Any]] = {
    cid: {"starter_score_m": starter, "reference": {"name": f"reference_{cid}_v2", "score_m": score}}
    for cid, starter, score in (
        ("open", 19.70, 46.88),
        ("chuck", 4.77, 31.96),
        ("built_up", 19.70, 38.18),
        ("foamie", 7.06, 32.54),
        ("printed", 23.77, 36.22),
    )
}

# Conditions that place a run in an edition or a column. Every other one is a setting.
_PLACED = {"benchmark_version", "design_version", "construction_class", "mode", "starting_design"}


def _version_of(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 1 else 1


def _settings(cond: dict[str, Any], legacy: bool) -> str:
    """What differs from the defaults of a run, in the words of ``condition_label``; "" when nothing does."""
    out: list[str] = []
    if cond.get("track", "standard") != "standard":
        out.append(f"{cond['track']} track")
    if cond.get("split", "val") != "val":
        out.append(f"{cond['split']} split")
    budget = cond.get("flight_budget")
    if budget is not None and budget != DEFAULT_BUDGET_BY_MODE.get(str(cond.get("mode"))):
        out.append(f"{budget} flight{'s' if budget != 1 else ''}")
    if cond.get("noisy_sensors"):
        out.append("noisy sensors")
    if cond.get("allow_python") is False:
        out.append("no Python tool")
    if cond.get("max_turns") not in (None, DEFAULT_MAX_TURNS):
        out.append(f"{cond['max_turns']} turns max")
    known = _PLACED | {"track", "split", "flight_budget", "noisy_sensors", "allow_python", "max_turns"}
    # A condition a later benchmark adds must still keep its runs in a column of their own.
    out.extend(f"{k.replace('_', ' ')} {cond[k]}" for k in sorted(set(cond) - known) if cond[k] is not None)
    if legacy:
        out.append("conditions inferred")
    return " · ".join(out)


def _references(cond: dict[str, Any], entries: Sequence[dict[str, Any]]) -> tuple[dict[str, Any] | None, float | None]:
    """The reference glider and the starter's score for one condition group, each None where never measured."""
    starter: float | None = None
    for e in sorted(entries, key=lambda e: e["id"]):
        score = (e.get("vs_starter") or {}).get("starter_score_m")
        if score is not None:
            starter = float(score)
            break
    if cond.get("track") != "standard" or cond.get("split", "val") != "val":
        return None, starter
    version = _version_of(cond.get("benchmark_version"))
    design = cond.get("design_version", 1)
    if design == 1:
        # The v1 reference design was measured on the validation seeds of the standard track.
        v1 = REFERENCE_DESIGN if version >= 4 else REFERENCE_DESIGN_BEFORE_V4
        return {"name": v1["name"], "score_m": v1["primary_score_m"]}, starter
    if design != 2 or version < 2:
        return None, starter  # version 1 scored design v2 by other aerodynamics
    known = load_class_references() if version >= SCORING_SINCE_VERSION else CLASS_REFERENCES_V2_V3
    ref = known.get(cond.get("construction_class") or "open") or {}
    if starter is None:
        starter = ref.get("starter_score_m")
    return ref.get("reference"), starter


def _curve(runs: Sequence[dict[str, Any]], cond: dict[str, Any], mean_m: float, starter_m: float | None) -> list[dict[str, Any]] | None:
    """The mean held-out score of the design held after N test flights.

    A run that stops early still holds its last design, so it counts with its final score from its
    last flight on. The curve therefore always ends at the cell's mean.
    """
    budget = cond.get("flight_budget")
    if cond.get("mode") == "one_shot" or not budget or any(r["flights_used"] is None for r in runs):
        return None
    used = [min(int(r["flights_used"]), budget) for r in runs]
    recorded = [{p["flights"]: p["score_m"] for p in efficiency_curve(r)} for r in runs]
    out: list[dict[str, Any]] = []
    if starter_m is not None:
        out.append({"flights": 0, "score_m": starter_m, "flying": True})
    for k in sorted({c for c in EFFICIENCY_CHECKPOINTS if c < budget} | {budget}):
        flying = k <= max(used)
        if k == budget or k >= max(used):
            out.append({"flights": k, "score_m": mean_m, "flying": flying})
            continue
        scores = [run_score(r) if k >= u else rec.get(k) for r, u, rec in zip(runs, used, recorded)]
        known = [s for s in scores if s is not None]
        if len(known) == len(runs):
            out.append({"flights": k, "score_m": round(sum(known) / len(known), 4), "flying": flying})
    return out


def landings(card: dict[str, Any]) -> list[dict[str, Any]]:
    """Where each scored flight came down, in seed order; none for an invalid design.

    ``x_m`` is the distance as measured, so a landing behind the thrower is negative, though it scores 0.
    """
    return [
        {
            "seed": seed_id,
            "x_m": round(_safe_float(r.get("x_land_m", r.get("score_m"))), 3),
            "y_m": round(_safe_float(r.get("y_land_m")), 3),  # very old scorecards have no sideways position
            "broke": bool(r.get("structural_failure")),
        }
        for seed_id, r in sorted(_scored_rows(card), key=lambda pair: pair[0])
    ]


def _cell(row: dict[str, Any], runs: list[dict[str, Any]], cond: dict[str, Any], starter_m: float | None) -> dict[str, Any]:
    runs = sorted(runs, key=lambda r: (-run_score(r), r["id"]))
    ci = len(runs) >= MIN_RUNS_FOR_CI and row["ci95_low"] is not None and row["ci95_high"] is not None
    curve = _curve(runs, cond, row["mean"], starter_m)
    return {
        "setup": row["model_group"],
        "mean_m": row["mean"],
        "plus_minus_m": round((row["ci95_high"] - row["ci95_low"]) / 2, 4) if ci else None,
        "n_invalid": sum(1 for r in runs if not r["valid"]),
        "same_as_starter": starter_m is not None
        and all(r["valid"] and abs(run_score(r) - starter_m) <= SAME_SCORE_M for r in runs),
        "wall_s": row["mean_wall_s"],
        "tokens": row["mean_tokens"],
        "usd": row["mean_usd"],
        "curve": curve,
        "runs": [
            {
                "run_id": r["id"],
                "score_m": run_score(r),
                "valid": r["valid"],
                "submission_kind": r["submission_kind"] if r["submission_kind"] in ("explicit", "recovered", "none") else "unknown",
                "wall_s": r["elapsed_s"],
                "tokens": r["tokens"],
                "usd": r["cost_usd"],
                "flights_used": r["flights_used"],
                "flight_budget": r["flight_budget"],
                "landings": landings(r["_scorecard"]),
                # A run's own curve is a cell of one run, rounded as a cell's mean is.
                "curve": None if curve is None else _curve([r], cond, round(run_score(r), 4), starter_m),
            }
            for r in runs
        ],
    }


def _column(g: dict[str, Any]) -> dict[str, Any]:
    cond, entries = g["conditions"], g["entries"]
    class_id = cond.get("construction_class") or "open"
    start = "blank" if cond.get("starting_design") == "blank" else "starter"
    reference, starter_m = _references(cond, entries)
    if start == "blank":
        starter_m = None
    by_setup: dict[str, list[dict[str, Any]]] = {}
    for e in entries:
        by_setup.setdefault(e["model_group"], []).append(e)
    return {
        "class_id": class_id,
        "class_label": class_label(class_id),
        "mode": cond.get("mode") or "iterative",
        "start": start,
        "settings": _settings(cond, g["legacy"]),
        "reference": reference,
        "starter_m": starter_m,
        "cells": [_cell(row, by_setup[row["model_group"]], cond, starter_m) for row in model_group_rows(entries)],
    }


def _waiting_run(d: Path, now: float) -> dict[str, Any] | None:
    """Version, design format and state of a run that is queued or in progress; None for any other."""
    status = derive_status(d, now)
    if status not in ("queued", "starting", "running"):
        return None
    run_json, live = read_json(d / "run.json"), read_json(d / "live_state.json")
    params = run_json.get("params") if isinstance(run_json, dict) else None
    params = params if isinstance(params, dict) else {}
    live = live if isinstance(live, dict) else {}
    return {
        "state": "queued" if status == "queued" else "running",
        # A run queued before the benchmark recorded its version is version 1.
        "version": _version_of(params.get("benchmark_version") or live.get("benchmark_version")),
        "design": params.get("design_version") or live.get("design_version") or 1,
    }


def _edition(version: int, design: int | None, groups: list[dict[str, Any]], waiting: list[dict[str, Any]]) -> dict[str, Any]:
    """One entry of the version picker. ``design`` is None unless the version has two design formats."""
    mine = [w for w in waiting if w["version"] == version and design in (None, w["design"])]
    setups = {
        e["model_group"]: {"id": e["model_group"], "model": e["model"], "model_config": e["model_config"]}
        for g in groups for e in g["entries"]
    }
    columns = [_column(g) for g in groups]
    return {
        "id": str(version) if design is None else f"{version}-d{design}",
        "label": f"v{version}" if design is None else f"v{version}, design format {design}",
        "current": version == BENCHMARK_VERSION,
        "waiting": {state: sum(1 for w in mine if w["state"] == state) for state in ("queued", "running")},
        "setups": sorted(setups.values(), key=lambda s: (str(s["model"]), s["id"])),
        "columns": sorted(columns, key=lambda c: (c["class_id"], c["mode"], c["start"], c["settings"])),
    }


def build_compare(runs_dir: Path, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    runs_dir = Path(runs_dir)
    entries: list[dict[str, Any]] = []
    waiting: list[dict[str, Any]] = []
    for d in sorted(runs_dir.iterdir()) if runs_dir.exists() else []:
        try:
            if not _is_run_dir(d):
                continue
            entry = load_run_entry(d)
            if entry is not None:
                entries.append(entry)
            elif (w := _waiting_run(d, now)) is not None:
                waiting.append(w)
        except OSError:
            continue

    by_version: dict[int, dict[int, list[dict[str, Any]]]] = {BENCHMARK_VERSION: {}}
    for g in group_by_conditions(entries):
        cond = g["conditions"]
        formats = by_version.setdefault(_version_of(cond.get("benchmark_version")), {})
        formats.setdefault(cond.get("design_version") or 1, []).append(g)
    editions: list[dict[str, Any]] = []
    for version in sorted(by_version, reverse=True):
        formats = by_version[version]
        if len(formats) > 1:
            editions.extend(_edition(version, f, formats[f], waiting) for f in sorted(formats, reverse=True))
        else:
            editions.append(_edition(version, None, next(iter(formats.values()), []), waiting))
    return {"benchmark_version": BENCHMARK_VERSION, "generated_at": now, "editions": editions}
