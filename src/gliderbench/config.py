"""One place that resolves and validates a run's whole configuration.

Every entry point (the `run-agent` and `provision` CLIs, sweeps, Mission Control) goes through
``resolve_run_config`` so contradictory settings are refused before anything is provisioned, and
so results carry the same description of the conditions they were produced under.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, get_args

from gliderbench.seeds import SplitType, TrackType
from soarsim.classes import LEGACY_CLASSES, V2_CLASSES

MODES: tuple[str, ...] = ("iterative", "sample_efficient", "one_shot")
STARTING_DESIGNS: tuple[str, ...] = ("starter", "blank")
TRACKS: tuple[str, ...] = get_args(TrackType)
SPLITS: tuple[str, ...] = get_args(SplitType)
# The class ids a run may name depend on its design format: v2 has the five classes of
# `soarsim.classes`, v1 keeps the four it always had.
CLASSES_BY_VERSION: dict[int, tuple[str, ...]] = {1: ("open", *LEGACY_CLASSES), 2: V2_CLASSES}
CONSTRUCTION_CLASSES: tuple[str, ...] = tuple(dict.fromkeys(c for ids in CLASSES_BY_VERSION.values() for c in ids))
PYTHON_SANDBOXES: tuple[str, ...] = ("auto", "docker", "jail")

DEFAULT_BUDGET_BY_MODE: dict[str, int] = {
    "iterative": 20,
    "sample_efficient": 5,
    "one_shot": 0,
}
MAX_FLIGHT_BUDGET = 200
EFFICIENCY_CHECKPOINTS: tuple[int, ...] = (1, 5, 10, 20)

# Bump when the agent-facing protocol changes in a way the prompt hash does not capture.
HARNESS_PROTOCOL_VERSION = 3

# The benchmark's own version. Bump it when what an agent is asked to do or how a flight is scored
# changes so that scores from before and after cannot be compared: every run records the version it
# was made under, and runs of an older version stay viewable as an archive. Runs that recorded none
# are version 1. Version 2: design v2 construction classes and the corrected v2 aerodynamics.
# Version 3: a rewritten design reference and validator messages, which change how often an agent gets
# a valid design at all. Scoring and flight are those of version 2.
# Version 4: the mean wind of the held-out seeds and practice profiles is at most 3 m/s (it was up to
# 6.4 m/s), and the storm track is gone.
BENCHMARK_VERSION = 4

# The first version scored by today's rules, aerodynamics and winds. The class reference gliders were measured under
# them, so they stay valid beside any run from this version on, archived or not.
SCORING_SINCE_VERSION = 4


class ConfigError(ValueError):
    """A run configuration that contradicts itself or names something unknown."""


@dataclass(frozen=True)
class RunConfig:
    """Fully resolved conditions of one agent run."""

    mode: str
    flight_budget: int
    track: str
    split: str
    noisy_sensors: bool
    construction_class: str
    allow_python: bool
    max_turns: int
    starting_design: str = "starter"
    design_version: int = 2
    benchmark_version: int = BENCHMARK_VERSION

    @property
    def flights_enabled(self) -> bool:
        return self.flight_budget > 0

    @property
    def allowed_construction(self) -> str | None:
        """The value `evaluate_design` expects (None means the open class)."""
        return None if self.construction_class == "open" else self.construction_class

    def conditions(self) -> dict[str, Any]:
        """The experimental conditions that must match for two runs to share a ranking."""
        return asdict(self)

    def condition_key(self) -> str:
        return condition_key(self.conditions())


def condition_key(conditions: dict[str, Any]) -> str:
    """Canonical string for a conditions dict (stable across key order)."""
    return json.dumps(conditions, sort_keys=True, separators=(",", ":"))


def condition_label(conditions: dict[str, Any]) -> str:
    """Short human-readable description of a conditions dict."""
    c = conditions
    budget = c.get("flight_budget")
    parts = [
        f"design v{c.get('design_version', 1)}",
        f"{c.get('track', '?')} track",
        f"{c.get('split', '?')} split",
        f"{c.get('mode', '?')} ({budget} flight{'s' if budget != 1 else ''})",
    ]
    if c.get("construction_class") not in (None, "open"):
        parts.append(f"{c['construction_class']} class")
    if c.get("noisy_sensors"):
        parts.append("noisy sensors")
    if c.get("allow_python") is False:
        parts.append("no Python tool")
    if c.get("max_turns") is not None:
        parts.append(f"{c['max_turns']} turns max")
    if c.get("starting_design") == "blank":
        parts.append("blank-slate start")
    return " · ".join(parts)


def _as_int(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or (isinstance(value, float) and not value.is_integer()):
        raise ConfigError(f"{name} must be an integer, got {value!r}")
    return int(value)


def resolve_run_config(
    *,
    mode: str = "iterative",
    flight_budget: int | None = None,
    track: str = "standard",
    split: str = "val",
    noisy_sensors: bool = False,
    construction_class: str | None = "open",
    allow_python: bool = True,
    max_turns: int = 100,
    starting_design: str = "starter",
    design_version: int = 2,
) -> RunConfig:
    """Resolve defaults and refuse contradictory settings.

    Rules
    -----
    * ``mode`` fixes whether test flights exist: ``one_shot`` means none, the other two mean
      at least one. A budget override must agree with the mode; it can change how many flights
      an iterative or sample-efficient run gets, never whether there are any.
    * The private ``test`` split exists for the ``standard`` track only.
    * ``construction_class`` None is the open class. A v2 run takes `open`, `chuck`, `built_up`, `foamie` or
      `printed`, a v1 run `open`, `balsa_rib`, `foamboard` or `printed_pla`.
    * ``starting_design`` is independent of ``mode``: ``starter`` provisions the reference
      starter glider, ``blank`` provisions no ``design.yaml`` at all.
    """
    if mode not in MODES:
        raise ConfigError(f"mode must be one of {', '.join(MODES)}; got {mode!r}")
    if track not in TRACKS:
        raise ConfigError(f"track must be one of {', '.join(TRACKS)}; got {track!r}")
    if split not in SPLITS:
        raise ConfigError(f"split must be one of {', '.join(SPLITS)}; got {split!r}")
    if split == "test" and track != "standard":
        raise ConfigError(f"The {track!r} track has no private test split; use split='val'.")
    if type(design_version) is not int or design_version not in (1, 2):
        raise ConfigError("design_version must be 1 or 2")
    if starting_design not in STARTING_DESIGNS:
        raise ConfigError(
            f"starting_design must be one of {', '.join(STARTING_DESIGNS)}; got {starting_design!r}"
        )

    cls = "open" if construction_class in (None, "") else str(construction_class)
    if cls not in CLASSES_BY_VERSION[design_version]:
        raise ConfigError(
            f"a design v{design_version} run takes the construction class "
            f"{', '.join(CLASSES_BY_VERSION[design_version])}; got {cls!r}"
        )

    default_budget = DEFAULT_BUDGET_BY_MODE[mode]
    budget = default_budget if flight_budget is None else _as_int("flight_budget", flight_budget)
    if budget < 0:
        raise ConfigError(f"flight_budget must be >= 0, got {budget}")
    if budget > MAX_FLIGHT_BUDGET:
        raise ConfigError(f"flight_budget must be <= {MAX_FLIGHT_BUDGET}, got {budget}")
    if mode == "one_shot" and budget != 0:
        raise ConfigError(
            f"mode 'one_shot' means no test flights, but flight_budget={budget} was given. "
            "Drop the budget, or use mode 'iterative' or 'sample_efficient'."
        )
    if mode != "one_shot" and budget == 0:
        raise ConfigError(
            f"mode {mode!r} needs at least one test flight, but flight_budget=0 was given. "
            "Use mode 'one_shot' for a run without test flights."
        )

    turns = _as_int("max_turns", max_turns)
    if turns < 1:
        raise ConfigError(f"max_turns must be >= 1, got {turns}")
    for name, val in (("noisy_sensors", noisy_sensors), ("allow_python", allow_python)):
        if not isinstance(val, bool):
            raise ConfigError(f"{name} must be true or false, got {val!r}")

    return RunConfig(
        mode=mode,
        flight_budget=budget,
        track=track,
        split=split,
        noisy_sensors=noisy_sensors,
        construction_class=cls,
        allow_python=allow_python,
        max_turns=turns,
        starting_design=starting_design,
        design_version=design_version,
    )


# ---------------------------------------------------------------------------
# Fingerprints: what a saved result was produced with
# ---------------------------------------------------------------------------

def _hash_files(paths: list[Path], root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(str(p.relative_to(root)).replace("\\", "/").encode("utf-8"))
        h.update(b"\0")
        # Normalize line endings so a checkout on another OS hashes the same.
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))
        h.update(b"\0")
    return h.hexdigest()[:16]


@lru_cache(maxsize=1)
def simulator_fingerprint() -> str:
    """Hash of the simulator and scoring source: changes whenever flight results could."""
    import soarsim

    sim_root = Path(soarsim.__file__).resolve().parent
    files = [p for p in sim_root.rglob("*.py") if "__pycache__" not in p.parts]
    here = Path(__file__).resolve().parent
    files.append(here / "scoring.py")
    return _hash_files(files, sim_root.parent)


def evaluation_fingerprint(track: str, split: str) -> str:
    """Simulator fingerprint plus the exact seed set a (track, split) evaluates on."""
    from gliderbench.seeds import get_eval_seeds, seed_set_fingerprint

    seeds_fp = seed_set_fingerprint(get_eval_seeds(track=track, split=split))  # type: ignore[arg-type]
    return hashlib.sha256(f"{simulator_fingerprint()}:{seeds_fp}".encode("utf-8")).hexdigest()[:16]


def run_fingerprint(
    config: RunConfig,
    *,
    model: str | None,
    base_url: str,
    temperature: float,
    max_tokens: int,
    prompt_fingerprint: str,
    model_config: dict[str, Any] | None = None,
) -> str:
    """Hash of everything that defines a run besides the simulator: used to decide whether a
    saved result answers the question a sweep is asking."""
    payload = {
        "protocol": HARNESS_PROTOCOL_VERSION,
        "conditions": config.conditions(),
        "model": model,
        "base_url": base_url.strip().rstrip("/"),
        "temperature": round(float(temperature), 6),
        "max_tokens": int(max_tokens),
        "prompt": prompt_fingerprint,
    }
    if model_config:  # absent when unset, so runs saved before model configs keep their fingerprint
        payload["model_config"] = model_config
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def infer_conditions(summary: dict[str, Any], scorecard: dict[str, Any] | None = None) -> dict[str, Any]:
    """Conditions of a saved run. Runs saved before conditions were recorded are reconstructed
    from what they did record (mode, budget, and the seed ids of the scorecard)."""
    cond = summary.get("conditions")
    if isinstance(cond, dict) and cond:
        return dict(cond)
    sc = scorecard or summary.get("scorecard") or {}
    ids = [int(s.get("seed_id", 0)) for s in (sc.get("seed_results") or []) if isinstance(s, dict)]
    track, split = "standard", "val"
    if ids:
        lo = min(ids)
        if lo >= 201:
            track = "thermal"
        elif lo >= 101:
            split = "test"
    mode = summary.get("mode") or "iterative"
    budget = summary.get("flight_budget")
    return {
        "mode": mode,
        "flight_budget": budget if budget is not None else DEFAULT_BUDGET_BY_MODE.get(str(mode)),
        "track": track,
        "split": split,
        "noisy_sensors": None,
        "construction_class": None,
        "allow_python": None,
        "max_turns": None,
        "starting_design": "starter",
        "_legacy": True,
    }
