"""The held-out flights of a scored run, kept so they can be watched.

The worker saves each flight as it lands (`HeldOutFlightRecorder`); Mission Control reads them back
(`mission_control/held_out.py`). Files, under `<run>/eval/flights/`:

- `index.json`: one entry per saved flight, rewritten after each one. A flight counts as saved once it is listed here.
- `design.yaml`: the design that was scored.
- `seed_<id>/telemetry.csv` and `events.json`: the same files a test flight leaves.

This is a module of its own, and not part of `scoring` or `soarsim`, on purpose: `simulator_fingerprint` hashes those,
and keeping flights must not make saved results look like they came from another simulator.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any, Callable, Sequence

from gliderbench.scoring import _default_simulate, _extract_sim_metrics
from gliderbench.seeds import WindSeed

_LOG = logging.getLogger(__name__)

FLIGHTS_DIR = "flights"
INDEX_NAME = "index.json"
MAX_PATH_POINTS = 48


def flights_dir(run_dir: Path) -> Path:
    return run_dir / "eval" / FLIGHTS_DIR


def index_path(run_dir: Path) -> Path:
    return flights_dir(run_dir) / INDEX_NAME


def path_points(rows: Sequence[tuple[float, float, float]], break_t: float | None) -> tuple[list[list[float]], int | None]:
    """Downsample (t, x, z) rows to <= MAX_PATH_POINTS (x, z) points evenly by path length.

    Returns the points and the index of the first point at/after the break time, if any.
    """
    if not rows:
        return [], None
    break_row: int | None = None
    if break_t is not None:
        break_row = next((i for i, r in enumerate(rows) if r[0] >= break_t), len(rows) - 1)
    cum = [0.0]
    for a, b in zip(rows, rows[1:]):
        cum.append(cum[-1] + math.hypot(b[1] - a[1], b[2] - a[2]))
    total = cum[-1]
    keep = {0, len(rows) - 1}
    if break_row is not None:
        keep.add(break_row)
    if total > 0:
        budget = MAX_PATH_POINTS - len(keep)
        step = total / max(1, budget)
        nxt = step
        for i, d in enumerate(cum):
            if d >= nxt:
                keep.add(i)
                nxt = d + step
    idx = sorted(keep)
    while len(idx) > MAX_PATH_POINTS:  # trim evenly, never the ends or the break row
        removable = [i for i in idx[1:-1] if i != break_row]
        idx.remove(removable[len(removable) // 2])
    points = [[round(rows[i][1], 3), round(rows[i][2], 3)] for i in idx]
    break_index = idx.index(break_row) if break_row is not None and break_row in idx else None
    return points, break_index


def telemetry_rows(sim_result: Any) -> list[dict[str, float]]:
    """A simulation's telemetry with the columns of `telemetry.csv`."""
    from soarsim.cli import TELEMETRY_COLUMNS

    rows = []
    for item in getattr(sim_result, "telemetry", None) or []:
        get = item.get if isinstance(item, dict) else lambda c, d, item=item: getattr(item, c, d)
        rows.append({c: float(get(c, 0.0)) for c in TELEMETRY_COLUMNS})
    return rows


def _wind_key(w: Any) -> tuple[float, ...]:
    """What tells two seeds' winds apart; `WindSeed` and `WindField` have the same field names."""
    return (w.seed, w.mean_speed_mps, w.heading_deg, w.turbulence_intensity)


class HeldOutFlightRecorder:
    """The `sim_fn` for `evaluate_design`: flies each seed exactly as it would, and saves the flight.

    A flight that can't be saved is logged and left out. It never changes or stops the evaluation.
    """

    def __init__(
        self,
        run_dir: Path,
        design_path: Path,
        seeds: Sequence[WindSeed],
        *,
        track: str,
        split: str,
        write_json: Callable[[Path, Any], None],
    ) -> None:
        self._run_dir = run_dir
        self._dir = flights_dir(run_dir)
        self._design_path = design_path
        self._seeds = {_wind_key(s): s for s in seeds}
        self._write_json = write_json
        self._index: dict[str, Any] = {"schema": 1, "track": track, "split": split, "flights": []}
        try:
            # An earlier evaluation in the same folder: its flights are not this design's.
            index_path(run_dir).unlink(missing_ok=True)
        except OSError:
            _LOG.warning("Could not clear the held-out flights of an earlier evaluation", exc_info=True)

    def __call__(self, design: Any, val_res: Any, aero_model: Any, wind_field: Any) -> Any:
        result = _default_simulate(design, val_res, aero_model, wind_field)
        try:
            self._save(self._seeds[_wind_key(wind_field)], result, design.launch.speed_mps)
        except Exception:
            _LOG.warning("Could not save a held-out flight; it is still scored", exc_info=True)
        return result

    def _save(self, seed: WindSeed, result: Any, launch_speed_mps: float) -> None:
        from soarsim.cli import _write_flight_outputs

        if not self._index["flights"]:
            self._dir.mkdir(parents=True, exist_ok=True)
            (self._dir / "design.yaml").write_bytes(self._design_path.read_bytes())
        name = f"seed_{seed.seed_id:02d}"
        _write_flight_outputs(self._dir / name, result, seed.name)
        m = _extract_sim_metrics(result, launch_speed_mps)
        break_t = next((float(ev["t"]) for ev in result.events if ev.get("type") == "structural_failure"), None)
        points, break_index = path_points([(r["t"], r["x"], r["z"]) for r in telemetry_rows(result)], break_t)
        self._index["flights"].append(
            {
                "seed_id": seed.seed_id,
                "name": seed.name,
                "regime": seed.regime,
                "seed": seed.seed,
                "mean_speed_mps": seed.mean_speed_mps,
                "heading_deg": seed.heading_deg,
                "dir": name,
                "x_land_m": m["x_land_m"],
                "y_land_m": m["y_land_m"],
                "flight_time_s": m["flight_time_s"],
                "peak_stress_ratio": m["peak_stress_ratio"],
                "structural_failure": m["structural_failure"],
                "break_component": m["break_component"],
                "termination": m["termination"],
                "points": points,
                "break_index": break_index,
            }
        )
        self._write_json(index_path(self._run_dir), self._index)
