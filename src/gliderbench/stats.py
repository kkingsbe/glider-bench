"""Paired statistics for GliderBench results.

Every design is evaluated on the same deterministic seeds, so comparisons are paired: the
difference is taken seed by seed before averaging. That removes the large seed-to-seed spread
(a tailwind seed is far for everyone) from the comparison.

* ``paired_comparison``        mean per-seed difference, bootstrap 95% CI, win/loss count
* ``attach_starter_comparison`` improvement of a design over the unmodified starter design
* ``efficiency_curve``         held-out score of the design the agent held after k test flights
* ``summarize_repeats``        run-to-run mean and spread over independent runs of one model
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np

from gliderbench.scoring import EvalScorecard, evaluate_design, scorecard_from_dict

BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 20260101


def paired_bootstrap_ci(
    deltas: Sequence[float],
    *,
    confidence: float = 0.95,
    n_boot: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[float, float]:
    """Percentile bootstrap confidence interval for the mean of paired differences.

    Deterministic: the resampling uses a fixed seed, so the same scorecards always give the
    same interval.
    """
    arr = np.asarray(list(deltas), dtype=float)
    if arr.size == 0:
        return (0.0, 0.0)
    if arr.size == 1 or float(np.ptp(arr)) == 0.0:
        return (float(arr.mean()), float(arr.mean()))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, arr.size, size=(n_boot, arr.size))
    means = arr[idx].mean(axis=1)
    tail = (1.0 - confidence) / 2.0
    lo, hi = np.quantile(means, [tail, 1.0 - tail])
    return (float(lo), float(hi))


def _scores_by_seed(card: EvalScorecard | dict[str, Any]) -> dict[int, float]:
    rows = card.seed_results if isinstance(card, EvalScorecard) else (card.get("seed_results") or [])
    out: dict[int, float] = {}
    for r in rows:
        if isinstance(r, dict):
            out[int(r["seed_id"])] = float(r.get("score_m", max(0.0, float(r.get("x_land_m", 0.0)))))
        else:
            out[int(r.seed_id)] = float(r.score_m)
    return out


def paired_comparison(
    card_a: EvalScorecard | dict[str, Any],
    card_b: EvalScorecard | dict[str, Any],
    *,
    tie_tolerance_m: float = 0.01,
) -> dict[str, Any] | None:
    """Compare design A against design B on the seeds both were evaluated on (A minus B).

    Returns None when the two scorecards share no seeds (different track or split): such
    designs cannot be compared.
    """
    a, b = _scores_by_seed(card_a), _scores_by_seed(card_b)
    shared = sorted(set(a) & set(b))
    if not shared:
        return None
    deltas = [a[i] - b[i] for i in shared]
    lo, hi = paired_bootstrap_ci(deltas)
    mean = statistics.fmean(deltas)
    return {
        "n_seeds": len(shared),
        "mean_delta_m": round(mean, 4),
        "median_delta_m": round(statistics.median(deltas), 4),
        "ci95_low_m": round(lo, 4),
        "ci95_high_m": round(hi, 4),
        "wins": sum(1 for d in deltas if d > tie_tolerance_m),
        "losses": sum(1 for d in deltas if d < -tie_tolerance_m),
        "ties": sum(1 for d in deltas if abs(d) <= tie_tolerance_m),
        # True when the 95% interval excludes zero.
        "distinguishable": bool(lo > 0.0 or hi < 0.0),
    }


# ---------------------------------------------------------------------------
# Starter baseline
# ---------------------------------------------------------------------------

_STARTER_MEMO: dict[str, EvalScorecard] = {}


def starter_digest(design_version: int = 2, construction: str | None = None) -> str:
    from gliderbench.workspace import starter_for
    from soarsim.cli import design_digest

    return design_digest(starter_for(design_version, construction).encode("utf-8"))


def starter_scorecard(
    *,
    design_version: int = 2,
    track: str = "standard",
    split: str = "val",
    allowed_construction: str | None = None,
    use_disk_cache: bool = True,
) -> EvalScorecard:
    """Scorecard of the unmodified starter design on a (track, split).

    Cached in memory and, by default, on disk under the evaluator directory. The cache key
    includes the simulator and seed-set fingerprints, so a physics or seed change recomputes it.
    """

    from gliderbench.config import evaluation_fingerprint
    from gliderbench.seeds import evaluator_dir
    from gliderbench.workspace import starter_for

    digest = starter_digest(design_version, allowed_construction)
    key = f"v{design_version}_{track}_{split}_{allowed_construction or 'open'}_{evaluation_fingerprint(track, split)}_{digest[:12]}"
    if key in _STARTER_MEMO:
        return _STARTER_MEMO[key]

    cache_file = evaluator_dir() / "cache" / f"starter_{key}.json"
    if use_disk_cache and cache_file.exists():
        try:
            card = scorecard_from_dict(json.loads(cache_file.read_text(encoding="utf-8")))
            _STARTER_MEMO[key] = card
            return card
        except (OSError, ValueError, TypeError, KeyError):
            pass

    from soarsim.schema import design_from_yaml

    card = evaluate_design(  # type: ignore[assignment]
        design_from_yaml(starter_for(design_version, allowed_construction)),
        track=track, split=split, allowed_construction=allowed_construction  # type: ignore[arg-type]
    )
    card.design_path = None
    card.design_sha256 = digest
    _STARTER_MEMO[key] = card
    if use_disk_cache:
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(card.to_dict()), encoding="utf-8")
        except OSError:
            pass
    return card


def attach_starter_comparison(
    card: EvalScorecard,
    *,
    track: str = "standard",
    split: str = "val",
    allowed_construction: str | None = None,
    use_disk_cache: bool = True,
) -> EvalScorecard:
    """Fill ``card.vs_starter`` with the paired improvement over the starter design.

    An invalid design gets no comparison. A design identical to the starter is compared with
    itself without a second evaluation.
    """
    if not card.valid or not card.seed_results:
        card.vs_starter = None
        return card
    if card.design_sha256 and card.design_sha256 == starter_digest(card.design_version, allowed_construction):
        base: EvalScorecard = card
    else:
        base = starter_scorecard(
            design_version=card.design_version,
            track=track, split=split, allowed_construction=allowed_construction, use_disk_cache=use_disk_cache
        )
    if not base.valid:
        card.vs_starter = None
        return card
    cmp = paired_comparison(card, base)
    if cmp is not None:
        cmp["starter_score_m"] = base.primary_score_m
        cmp["starter_intact_score_m"] = base.intact_score_m
        cmp["starter_break_rate"] = base.structural_failure_rate
    card.vs_starter = cmp
    return card


# ---------------------------------------------------------------------------
# Optimization efficiency
# ---------------------------------------------------------------------------

def efficiency_curve(
    flight_designs: Sequence[Path | None],
    final_design: Path | None,
    final_card: EvalScorecard,
    *,
    checkpoints: Sequence[int],
    evaluate: Callable[[Path], EvalScorecard],
    starter_card: EvalScorecard | None,
) -> list[dict[str, Any]]:
    """Held-out score of the design the agent held after k test flights.

    ``flight_designs[i]`` is the recorded airframe of test flight ``i + 1``. The design held
    after k flights is the one the agent flew next (flight k + 1), or the final design when
    flight k was the last. Checkpoints the run never reached are reported with ``reached``
    false. Identical designs are evaluated once.
    """
    from soarsim.cli import design_digest

    n = len(flight_designs)
    by_sha: dict[str, EvalScorecard] = {}
    if final_card.design_sha256:
        by_sha[final_card.design_sha256] = final_card
    if starter_card is not None and starter_card.design_sha256:
        by_sha.setdefault(starter_card.design_sha256, starter_card)
    starter_score = starter_card.primary_score_m if starter_card is not None and starter_card.valid else None

    points: list[dict[str, Any]] = []
    if starter_score is not None:
        points.append({"flights": 0, "reached": True, "score_m": starter_score, "improvement_m": 0.0, "source": "starter"})

    for k in checkpoints:
        if k > n:
            points.append({"flights": k, "reached": False, "score_m": None, "improvement_m": None, "source": None})
            continue
        if k < n:
            path, source = flight_designs[k], f"flight_{k + 1}"
        else:
            path, source = final_design, "final"
        if path is None or not Path(path).exists():
            points.append({"flights": k, "reached": True, "score_m": None, "improvement_m": None, "source": source})
            continue
        sha = design_digest(Path(path).read_bytes())
        card = by_sha.get(sha)
        if card is None:
            card = evaluate(Path(path))
            by_sha[sha] = card
        score = card.primary_score_m if card.valid else 0.0
        points.append(
            {
                "flights": k,
                "reached": True,
                "score_m": round(score, 4),
                "improvement_m": round(score - starter_score, 4) if starter_score is not None else None,
                "source": source,
                "design_sha256": sha,
            }
        )
    return points


# ---------------------------------------------------------------------------
# Run-to-run variation
# ---------------------------------------------------------------------------

def summarize_repeats(scores: Sequence[float]) -> dict[str, Any]:
    """Mean and spread of one model's score over independent runs.

    ``std`` is the sample standard deviation (n - 1). The 95% interval of the mean uses
    Student's t; with fewer than two runs there is no spread to report.
    """
    vals = [float(v) for v in scores]
    n = len(vals)
    if n == 0:
        return {"n_runs": 0, "mean": None, "std": None, "min": None, "max": None, "ci95_low": None, "ci95_high": None}
    mean = statistics.fmean(vals)
    if n == 1:
        return {"n_runs": 1, "mean": round(mean, 4), "std": None, "min": round(mean, 4), "max": round(mean, 4), "ci95_low": None, "ci95_high": None}
    std = statistics.stdev(vals)
    half = _t_critical_95(n - 1) * std / math.sqrt(n)
    return {
        "n_runs": n,
        "mean": round(mean, 4),
        "std": round(std, 4),
        "min": round(min(vals), 4),
        "max": round(max(vals), 4),
        "ci95_low": round(mean - half, 4),
        "ci95_high": round(mean + half, 4),
    }


def _t_critical_95(dof: int) -> float:
    """Two-sided 95% Student's t critical value."""
    table = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
             11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
             25: 2.060, 30: 2.042}
    if dof in table:
        return table[dof]
    if dof > 30:
        return 1.96 + 2.4 / dof
    lower = max(k for k in table if k < dof)
    upper = min(k for k in table if k > dof)
    return table[lower] + (table[upper] - table[lower]) * (dof - lower) / (upper - lower)
