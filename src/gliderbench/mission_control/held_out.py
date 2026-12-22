"""Replays of a run's held-out flights, the ones its score comes from.

Newer runs saved them (`gliderbench.held_out_flights`), so they are read back like any test flight. Older runs only
kept the scores: one of their flights is flown again when it is opened, from the design that was scored and the same
seed. It is shown only if it ends where the scorecard says it did, because the simulator may have changed since.
A finished run's files never change, so flights flown again are kept in memory and not written to the run.
"""

from __future__ import annotations

import csv
import logging
import threading
from collections import OrderedDict
from dataclasses import replace
from pathlib import Path
from typing import Any

from gliderbench.held_out_flights import flights_dir, index_path, telemetry_rows
from gliderbench.seeds import PrivateSeedsUnavailable, WindSeed, get_eval_seeds
from soarsim.cli import design_digest
from soarsim.schema import load_design

from .runs import (
    _event_list,
    _find_ledger_path,
    _load_design_snapshot,
    _read_json_safe,
    _safe_float,
    _sig,
    replay_frames,
    wind_probe_series,
)

_LOG = logging.getLogger(__name__)

# How far a flight flown again may end from the scorecard's landing and still be the same flight. The simulator is
# deterministic; this only leaves room for rounding between platforms.
SAME_LANDING_M = 0.01
SAME_TIME_S = 0.02

MAX_REFLOWN = 60
_REFLOWN: OrderedDict[tuple[Any, ...], "dict[str, Any] | HeldOutReplayError"] = OrderedDict()
# One at a time: a flight takes seconds of CPU, and an agent's run may be using the same machine.
_REFLY_LOCK = threading.Lock()


class HeldOutReplayError(Exception):
    """A held-out flight that can't be shown. The message is for the reader of the run page."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def read_scorecard(run_dir: Path) -> dict[str, Any]:
    summary = _read_json_safe(run_dir / "run_summary.json")
    card = summary.get("scorecard") if isinstance(summary, dict) else None
    card = card or _read_json_safe(run_dir / "eval" / "scorecard.json")
    return card if isinstance(card, dict) else {}


def _saved_index(run_dir: Path) -> dict[str, Any]:
    raw = _read_json_safe(index_path(run_dir))
    return raw if isinstance(raw, dict) else {}


def _saved_flights(index: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {int(f["seed_id"]): f for f in index.get("flights") or [] if isinstance(f, dict) and "seed_id" in f}


def _scored_rows(card: dict[str, Any]) -> list[tuple[int, dict[str, Any]]]:
    if not card.get("valid"):
        return []
    rows = [r for r in card.get("seed_results") or [] if isinstance(r, dict)]
    return [(int(r.get("seed_id") or i + 1), r) for i, r in enumerate(rows)]


def _same_flight(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Whether two results (landing, time, break) are one flight's."""
    return (
        abs(_safe_float(a.get("x_land_m")) - _safe_float(b.get("x_land_m"))) <= SAME_LANDING_M
        and abs(_safe_float(a.get("y_land_m")) - _safe_float(b.get("y_land_m"))) <= SAME_LANDING_M
        and abs(_safe_float(a.get("flight_time_s")) - _safe_float(b.get("flight_time_s"))) <= SAME_TIME_S
        and bool(a.get("structural_failure")) == bool(b.get("structural_failure"))
    )


def held_out_flights(run_dir: Path, scorecard: Any) -> list[dict[str, Any]]:
    """The run's held-out flights in seed order: every scored one, or, while they are being flown, those that landed.

    `index` is the seed's id and `wind` its name, so the page can treat them like test flights. `points` (the path) is
    there for saved flights only.
    """
    saved = _saved_flights(_saved_index(run_dir))
    rows = _scored_rows(scorecard) if isinstance(scorecard, dict) else sorted(saved.items())
    out = []
    for seed_id, r in rows:
        kept = saved.get(seed_id)
        if kept is not None and not _same_flight(kept, r):
            kept = None  # from another evaluation than the one that was scored
        out.append(
            {
                "index": seed_id,
                "wind": str(r.get("name") or f"seed {seed_id}"),
                "regime": str(r.get("regime") or ""),
                "x_land_m": round(_safe_float(r.get("x_land_m", r.get("score_m"))), 3),
                "structural_failure": bool(r.get("structural_failure")),
                "break_component": r.get("break_component"),
                "termination": r.get("termination"),
                "peak_stress_ratio": round(_safe_float(r.get("peak_stress_ratio")), 3),
                "saved": kept is not None,
                "points": kept.get("points") or [] if kept else [],
                "break_index": kept.get("break_index") if kept else None,
            }
        )
    return out


def _find_seed(track: Any, split: Any, seed_id: int, row: dict[str, Any]) -> WindSeed | None:
    """The wind a scored row was flown in, or None when this version (or machine) doesn't have it."""
    try:
        seeds = get_eval_seeds(track=track or "standard", split=split or "val")
    except (PrivateSeedsUnavailable, ValueError):
        return None
    for s in seeds:
        if s.seed_id == seed_id and s.seed == row.get("seed", s.seed):
            # Benchmark version 4 slowed the standard track's winds and changed nothing else about them. The row has the
            # speed its own flight was flown at.
            return replace(s, mean_speed_mps=_safe_float(row.get("mean_speed_mps"), s.mean_speed_mps))
    return None


def _payload(
    seed_id: int, row: dict[str, Any], seed: WindSeed | None, design_path: Path,
    frames: list[dict[str, Any]], events: list[dict[str, Any]], source: str,
) -> dict[str, Any]:
    snap = _load_design_snapshot(design_path)
    return {
        "kind": "held_out",
        "source": source,  # "saved", or "reflown": simulated again just now, with the same landing
        "index": seed_id,
        "wind": str(row.get("name") or f"seed {seed_id}"),
        "regime": row.get("regime"),
        "mesh": snap.get("mesh"),
        "airframe_source": "scored_design",
        "design_name": snap.get("name"),
        "termination": row.get("termination"),
        "frames": frames,
        "events": events,
        "wind_probes": wind_probe_series(seed.to_wind_field() if seed else None, frames),
    }


def _load_saved(run_dir: Path, seed_id: int, entry: dict[str, Any], index: dict[str, Any]) -> dict[str, Any] | None:
    root = flights_dir(run_dir)
    folder = (root / str(entry.get("dir") or "")).resolve()
    if folder.parent != root.resolve():
        return None
    try:
        with (folder / "telemetry.csv").open("r", encoding="utf-8", newline="") as f:
            frames = replay_frames(csv.DictReader(f))
    except OSError:
        return None
    if not frames:
        return None
    seed = _find_seed(index.get("track"), index.get("split"), seed_id, entry)
    events = _event_list(_read_json_safe(folder / "events.json"))
    return _payload(seed_id, entry, seed, root / "design.yaml", frames, events, "saved")


def scored_design(run_dir: Path, digest: str | None) -> Path | None:
    """The design file that was scored: the frozen submission, or the workspace's if that is the same file."""
    ledger = _find_ledger_path(run_dir)
    found = sorted(ledger.parent.glob("*_submission/*.yaml")) if ledger else []
    for p in [*found, run_dir / "workspace" / "design.yaml"]:
        try:
            data = p.read_bytes()
            if digest is None or design_digest(data) == digest:
                return p
        except OSError:
            continue
    return None


def _refly(run_dir: Path, seed_id: int, row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
    from gliderbench.scoring import _default_simulate, _default_validate_and_prepare, _extract_sim_metrics

    what = f"Held-out flight {seed_id}"
    seed = _find_seed(card.get("track"), card.get("split"), seed_id, row)
    if seed is None:
        raise HeldOutReplayError(409, f"{what} wasn't saved, and its wind isn't available here to fly it again.")
    design_path = scored_design(run_dir, card.get("design_sha256"))
    if design_path is None:
        raise HeldOutReplayError(409, f"{what} wasn't saved, and neither was the design that was scored.")
    try:
        design = load_design(design_path)
        checked, aero = _default_validate_and_prepare(design)
    except Exception:
        _LOG.warning("Could not load %s to fly it again", design_path, exc_info=True)
        raise HeldOutReplayError(409, f"{what} can't be flown again: this version can't read the design.") from None
    if not checked.valid:
        _LOG.info("%s of %s: %s", what, run_dir.name, "; ".join(checked.errors))
        raise HeldOutReplayError(
            409, f"{what} can't be flown again: the design breaks a rule that was added after it was scored."
        )
    result = _default_simulate(design, checked, aero, seed.to_wind_field())
    flown = _extract_sim_metrics(result, design.launch.speed_mps)
    if not _same_flight(flown, row):
        raise HeldOutReplayError(
            409,
            f"{what} can't be replayed: the simulator has changed since this run was scored. The flight now ends at "
            f"{flown['x_land_m']:.2f} m, and the scorecard says {_safe_float(row.get('x_land_m')):.2f} m.",
        )
    # As text, like the rows of a telemetry.csv, so a flight looks the same whether it was saved or flown again.
    frames = replay_frames({k: f"{v:.6f}" for k, v in r.items()} for r in telemetry_rows(result))
    return _payload(seed_id, row, seed, design_path, frames, list(result.events), "reflown")


def load_held_out_replay(run_dir: Path, seed_id: int) -> dict[str, Any]:
    """The replay of one held-out flight, saved or flown again. Raises `HeldOutReplayError` when it can't be shown."""
    card = read_scorecard(run_dir)
    index = _saved_index(run_dir)
    kept = _saved_flights(index).get(seed_id)
    row = dict(_scored_rows(card)).get(seed_id)
    if kept is not None and (not card or (row is not None and _same_flight(kept, row))):
        saved = _load_saved(run_dir, seed_id, kept, index)
        if saved is not None:
            return saved
    if row is None:
        raise HeldOutReplayError(404, f"This run has no held-out flight {seed_id}.")

    key = (str(run_dir), seed_id, _sig(run_dir / "run_summary.json"), _sig(run_dir / "eval" / "scorecard.json"))
    with _REFLY_LOCK:
        got = _REFLOWN.get(key)
        if got is None:
            try:
                got = _refly(run_dir, seed_id, row, card)
            except HeldOutReplayError as exc:
                # The best, median and worst flights were saved as pages of their own when the run was scored.
                page = any((run_dir / "eval" / "replays").glob(f"*_{seed_id:02d}_*.html"))
                got = HeldOutReplayError(exc.status, f"{exc} The Scorecard tab links its original replay." if page else str(exc))
            _REFLOWN[key] = got
            while len(_REFLOWN) > MAX_REFLOWN:
                _REFLOWN.popitem(last=False)
        else:
            _REFLOWN.move_to_end(key)
    if isinstance(got, HeldOutReplayError):
        raise HeldOutReplayError(got.status, str(got))
    return got
