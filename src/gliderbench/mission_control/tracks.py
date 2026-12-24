"""Ground tracks of a run's scored flights, seen from above, for the Compare page's landing field.

They are read from the flights a run saved (`gliderbench.held_out_flights`). No flight is flown again here: that takes
seconds each. A finished run's files never change, so its tracks are read once and kept in memory.
"""

from __future__ import annotations

import csv
import logging
import math
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

from gliderbench.held_out_flights import flights_dir, index_path
from gliderbench.run_groups import infer_conditions

from .compare import _version_of, landings
from .gliders import NO_RUN, checked_run_ids
from .held_out import held_out_flights, read_scorecard
from .runs import _read_json_safe, _sig, resolve_run_dir

_LOG = logging.getLogger(__name__)

MAX_TRACK_RUNS = 12
MAX_TRACK_POINTS = 48
TRACKS_SINCE_VERSION = 4

NOT_SCORED = "This run has no score yet."
INVALID_DESIGN = "No valid design, so there are no scored flights."
SAVED_SINCE = "Flight tracks were first saved in version 4"
NOT_SAVED = "No flight tracks were saved for this run."

# A run is 20 tracks of 48 points, some 200 kB as Python objects.
MAX_CACHED_RUNS = 100
_CACHE: OrderedDict[Path, tuple[tuple[Any, ...], dict[str, Any]]] = OrderedDict()
_CACHE_LOCK = threading.Lock()  # the server answers each request on a thread of its own

Point = tuple[float, float]


def thin(points: list[Point]) -> list[list[float]]:
    """At most `MAX_TRACK_POINTS` points, evenly spaced along the length on the ground; the first and last are kept."""
    along = [0.0]
    for a, b in zip(points, points[1:]):
        along.append(along[-1] + math.dist(a, b))
    total = along[-1]
    if len(points) > MAX_TRACK_POINTS:
        # By length, not by time or by x, so a flight that circles back keeps its shape.
        kept, i = [points[0]], 0
        for k in range(1, MAX_TRACK_POINTS - 1):
            want = total * k / (MAX_TRACK_POINTS - 1)
            while i < len(points) - 2 and along[i + 1] < want:
                i += 1
            span = along[i + 1] - along[i]
            t = (want - along[i]) / span if span else 0.0
            a, b = points[i], points[i + 1]
            kept.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        points = [*kept, points[-1]]
    return [[round(x, 3), round(y, 3)] for x, y in points]


def _ground_points(telemetry: Path) -> list[Point]:
    with telemetry.open("r", encoding="utf-8", newline="") as f:
        points = [(float(r["x"]), float(r["y"])) for r in csv.DictReader(f)]
    if len(points) < 2 or not all(math.isfinite(v) for p in points for v in p):
        raise ValueError("no track")
    return points


def _read_tracks(run_dir: Path) -> tuple[dict[str, Any], bool]:
    """A run's `RunTracks`, and whether it may be kept: not if a file could not be opened just now."""
    summary = _read_json_safe(run_dir / "run_summary.json")
    summary = summary if isinstance(summary, dict) else {}
    card = read_scorecard(run_dir)
    if not card:
        return {"missing": NOT_SCORED}, True
    if not card.get("valid"):
        return {"missing": INVALID_DESIGN}, True
    at = {p["seed"]: (p["x_m"], p["y_m"]) for p in landings(card)}
    flights, keep = [], True
    # `saved` is true only for a flight that is the one the scorecard counted.
    for flight in held_out_flights(run_dir, card):
        seed = flight["index"]
        if not flight["saved"] or seed not in at:
            continue
        path = flights_dir(run_dir) / f"seed_{seed:02d}" / "telemetry.csv"
        try:
            points = _ground_points(path)
        except (OSError, csv.Error, KeyError, TypeError, ValueError) as exc:
            _LOG.warning("No track for flight %s of %s: %s", seed, run_dir.name, exc)
            keep = keep and not (isinstance(exc, OSError) and not isinstance(exc, FileNotFoundError))
            continue
        points[-1] = at[seed]  # the track ends where the scorecard says the flight landed
        flights.append({"seed": seed, "points": thin(points)})
    if flights:
        return {"flights": sorted(flights, key=lambda f: f["seed"])}, keep
    version = _version_of(infer_conditions(summary, card).get("benchmark_version"))
    return {"missing": SAVED_SINCE if version < TRACKS_SINCE_VERSION else NOT_SAVED}, keep


def _tracks(runs_dir: Path, run_id: str) -> dict[str, Any]:
    run_dir = resolve_run_dir(runs_dir, run_id)
    if run_dir is None:
        return {"missing": NO_RUN}
    try:
        folder = run_dir.stat()
    except OSError:
        return {"missing": NO_RUN}
    summary = _sig(run_dir / "run_summary.json")
    # Another run under the same id, after a delete, is another folder with other files. Only stats, no reads.
    signature = (
        folder.st_dev, folder.st_ino, summary,
        _sig(run_dir / "eval" / "scorecard.json"), _sig(index_path(run_dir)),
    )
    with _CACHE_LOCK:
        cached = _CACHE.get(run_dir)
        if cached is not None and cached[0] == signature:
            _CACHE.move_to_end(run_dir)
            return cached[1]
    # Read outside the lock: two requests for one run may both read it, which costs time only.
    tracks, keep = _read_tracks(run_dir)
    # Without a run_summary.json the run hasn't finished, and its files may still change.
    if keep and summary != (0, 0):
        with _CACHE_LOCK:
            _CACHE[run_dir] = (signature, tracks)
            _CACHE.move_to_end(run_dir)
            while len(_CACHE) > MAX_CACHED_RUNS:
                _CACHE.popitem(last=False)
    return tracks


def build_tracks(runs_dir: Path, run_ids: list[str]) -> dict[str, Any]:
    """`GET /api/compare/tracks`: each run's ground tracks, or in words why there are none."""
    return {"tracks": {i: _tracks(runs_dir, i) for i in checked_run_ids(run_ids, MAX_TRACK_RUNS)}}
