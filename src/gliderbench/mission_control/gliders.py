"""A finished run's glider seen from above, for the Compare page.

The outline comes from the parts of the 3D view (`airframe.py`): the outside of the surfaces, the members and the
pods. It stays out of `soarsim`, because `simulator_fingerprint` hashes that package and a drawing change there would
make every finished run look out of date.
"""

from __future__ import annotations

from pathlib import Path, PureWindowsPath
from typing import Any

import numpy as np

from .endpoints import ApiError
from .held_out import read_scorecard, scored_design
from .runs import _load_design_snapshot, resolve_run_dir

MAX_RUNS = 60
POD_POINTS = 24

NO_RUN = "This run can't be found."
NEVER_DESIGNED = "The model left no design."
NO_DESIGN = "The design that was scored wasn't saved."
NOT_BUILDABLE = "This design can't be built, so there is no drawing."


def _loft(geometry: dict[str, Any]) -> np.ndarray:
    """The whole panel. A trim tab is part of it, so tabs aren't drawn themselves."""
    a, b = geometry["a"], geometry["b"]
    return np.array([a["le"], b["le"], b["te"], a["te"]])[:, :2]


def _bar(geometry: dict[str, Any]) -> np.ndarray:
    start, end = np.array(geometry["start"])[:2], np.array(geometry["end"])[:2]
    along = end - start
    size = float(np.linalg.norm(along))
    if size < 1e-9:  # upright
        return np.array([start, end])
    side = np.array([-along[1], along[0]]) / size * geometry["width_m"] / 2.0
    return np.array([start + side, end + side, end - side, start - side])


def _ellipsoid(geometry: dict[str, Any]) -> np.ndarray:
    axis = np.array(geometry["axis"], dtype=float)
    axis /= max(float(np.linalg.norm(axis)), 1e-12)
    long, short = geometry["length_m"] / 2.0, geometry["diameter_m"] / 2.0
    # The ellipsoid is this matrix applied to a unit sphere; its shadow is an ellipse with these half axes.
    matrix = short * np.eye(3) + (long - short) * np.outer(axis, axis)
    directions, sizes, _ = np.linalg.svd(matrix[:2])
    turn = np.linspace(0.0, 2.0 * np.pi, POD_POINTS, endpoint=False)
    return np.array(geometry["center"])[:2] + (directions * sizes @ np.array([np.cos(turn), np.sin(turn)])).T


_KINDS = {"loft": ("surface", _loft), "bar": ("member", _bar), "ellipsoid": ("pod", _ellipsoid)}


def outline(parts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The outside parts as polygons in metres: x to the glider's right, y toward its nose."""
    shapes = []
    for part in parts:
        shape = part["geometry"]["shape"]
        # A plate's spar is glued under the sheet, which hides it.
        if part["layer"] != "outside" or part["role"] in ("tab", "spar") or shape not in _KINDS:
            continue
        kind, project = _KINDS[shape]
        shapes.append({"kind": kind, "points": [[round(float(y), 4), round(float(x), 4)] for x, y in project(part["geometry"])]})
    return shapes


def _glider(runs_dir: Path, run_id: str) -> dict[str, Any]:
    run_dir = resolve_run_dir(runs_dir, run_id)
    if run_dir is None:
        return {"missing": NO_RUN}
    card = read_scorecard(run_dir)
    digest = card.get("design_sha256")
    path = scored_design(run_dir, digest)
    if path is None:
        return {"missing": NO_DESIGN if digest or card.get("valid") else NEVER_DESIGNED}
    design = _load_design_snapshot(path)
    shapes = outline((design.get("mesh") or {}).get("parts") or [])
    if not shapes or design["span_m"] is None or design["length_m"] is None:
        return {"missing": NOT_BUILDABLE}
    return {"span_m": design["span_m"], "length_m": design["length_m"], "shapes": shapes}


def checked_run_ids(run_ids: list[str], most: int) -> list[str]:
    """The run ids of a request, each once. Raises `ApiError` for none, too many, or one that is a path."""
    ids = list(dict.fromkeys(i for i in run_ids if i))
    if not ids:
        raise ApiError(400, "Name at least one run")
    if len(ids) > most:
        raise ApiError(400, f"At most {most} runs at a time")
    # PureWindowsPath knows both kinds of slash, and drive letters.
    if any(i in (".", "..") or PureWindowsPath(i).name != i for i in ids):
        raise ApiError(400, "Invalid run id")
    return ids


def build_gliders(runs_dir: Path, run_ids: list[str]) -> dict[str, Any]:
    """`GET /api/compare/gliders`: each run's glider, or in words why there is no drawing of it."""
    return {"gliders": {i: _glider(runs_dir, i) for i in checked_run_ids(run_ids, MAX_RUNS)}}
