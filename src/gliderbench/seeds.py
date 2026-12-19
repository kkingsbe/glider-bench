"""Deterministic held-out evaluation wind seeds for GliderBench.

The public validation split below ships with the package. The private test split does not:
it is read from an evaluator-side file (see ``load_private_test_seeds``).

Defines 20 diverse public wind environments across four aerodynamic challenge regimes:
- calm (2 seeds): near-still air to test baseline trim and glide efficiency
- mild_axial (4 seeds): mild headwinds and tailwinds along the launch axis
- crosswind (6 seeds): beam and quartering crosswinds testing lateral-directional stability
- gusty_turbulence (8 seeds): moderate-to-strong winds with turbulence intensity up to 0.25 and vertical shear

Standard-track turbulence intensity is capped at 0.25: above that, landing distance is set by
the gust at the moment of release more than by the design. Harsher air belongs to the storm track.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import secrets
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Sequence

if TYPE_CHECKING:
    from soarsim.wind import WindField

RegimeType = Literal["calm", "mild_axial", "crosswind", "gusty_turbulence", "thermal_soaring", "storm_headwind"]
TrackType = Literal["standard", "thermal", "storm"]
SplitType = Literal["val", "test"]


@dataclass(frozen=True, slots=True)
class WindSeed:
    """Specification for one deterministic held-out evaluation wind environment."""

    seed_id: int
    name: str
    regime: RegimeType
    seed: int
    mean_speed_mps: float
    heading_deg: float
    turbulence_intensity: float
    shear_exp: float = 0.16
    ref_height_m: float = 10.0
    thermal_strength_mps: float = 0.0
    thermal_count: int = 0
    thermal_radius_m: float = 9.0
    description: str = ""

    def to_wind_field(self) -> WindField:
        """Instantiate the corresponding ``soarsim.wind.WindField``."""
        from soarsim.wind import WindField

        return WindField(
            seed=self.seed,
            mean_speed_mps=self.mean_speed_mps,
            heading_deg=self.heading_deg,
            turbulence_intensity=self.turbulence_intensity,
            shear_exp=self.shear_exp,
            ref_height_m=self.ref_height_m,
            thermal_strength_mps=self.thermal_strength_mps,
            thermal_count=self.thermal_count,
            thermal_radius_m=self.thermal_radius_m,
        )

    def to_dict(self) -> dict:
        """Serialize seed metadata as a plain dictionary."""
        return asdict(self)


# NOTE: heading_deg follows the wind-vector convention used by soarsim.wind.WindField
# (verify alignment once wind.py is published: 0 deg = +x, 90 deg = +y, 180 deg = -x).
HELD_OUT_SEEDS: tuple[WindSeed, ...] = (
    # --- Regime 1: Calm (2) ---
    WindSeed(
        seed_id=1,
        name="calm_dead_air",
        regime="calm",
        seed=41001,
        mean_speed_mps=0.25,
        heading_deg=0.0,
        turbulence_intensity=0.02,
        shear_exp=0.12,
        description="Near-dead calm morning air with minimal background drift.",
    ),
    WindSeed(
        seed_id=2,
        name="calm_light_drift",
        regime="calm",
        seed=41002,
        mean_speed_mps=0.65,
        heading_deg=40.0,
        turbulence_intensity=0.04,
        shear_exp=0.14,
        description="Very light quartering air movement for trim verification.",
    ),
    # --- Regime 2: Mild Headwind / Tailwind (4) ---
    WindSeed(
        seed_id=3,
        name="mild_headwind_steady",
        regime="mild_axial",
        seed=42001,
        mean_speed_mps=2.0,
        heading_deg=180.0,
        turbulence_intensity=0.06,
        shear_exp=0.16,
        description="Steady 2 m/s headwind opposing the +x launch axis.",
    ),
    WindSeed(
        seed_id=4,
        name="mild_headwind_choppy",
        regime="mild_axial",
        seed=42002,
        mean_speed_mps=3.0,
        heading_deg=170.0,
        turbulence_intensity=0.11,
        shear_exp=0.16,
        description="3 m/s slightly quartering headwind with light eddies.",
    ),
    WindSeed(
        seed_id=5,
        name="mild_tailwind_steady",
        regime="mild_axial",
        seed=42003,
        mean_speed_mps=2.0,
        heading_deg=0.0,
        turbulence_intensity=0.06,
        shear_exp=0.15,
        description="Steady 2 m/s tailwind assisting downrange ground speed.",
    ),
    WindSeed(
        seed_id=6,
        name="mild_tailwind_drifting",
        regime="mild_axial",
        seed=42004,
        mean_speed_mps=2.9,
        heading_deg=15.0,
        turbulence_intensity=0.10,
        shear_exp=0.16,
        description="2.9 m/s light tailwind with minor thermal drift.",
    ),
    # --- Regime 3: Crosswinds (6) ---
    WindSeed(
        seed_id=7,
        name="crosswind_right_mild",
        regime="crosswind",
        seed=43001,
        mean_speed_mps=2.5,
        heading_deg=90.0,
        turbulence_intensity=0.08,
        shear_exp=0.16,
        description="Direct +y beam crosswind at 2.5 m/s.",
    ),
    WindSeed(
        seed_id=8,
        name="crosswind_left_mild",
        regime="crosswind",
        seed=43002,
        mean_speed_mps=2.5,
        heading_deg=270.0,
        turbulence_intensity=0.08,
        shear_exp=0.16,
        description="Direct -y beam crosswind at 2.5 m/s.",
    ),
    WindSeed(
        seed_id=9,
        name="crosswind_quartering_head_right",
        regime="crosswind",
        seed=43003,
        mean_speed_mps=3.4,
        heading_deg=135.0,
        turbulence_intensity=0.12,
        shear_exp=0.17,
        description="Quartering head-crosswind from front-left (+y, -x).",
    ),
    WindSeed(
        seed_id=10,
        name="crosswind_quartering_head_left",
        regime="crosswind",
        seed=43004,
        mean_speed_mps=3.4,
        heading_deg=225.0,
        turbulence_intensity=0.12,
        shear_exp=0.17,
        description="Quartering head-crosswind from front-right (-y, -x).",
    ),
    WindSeed(
        seed_id=11,
        name="crosswind_quartering_tail",
        regime="crosswind",
        seed=43005,
        mean_speed_mps=3.2,
        heading_deg=50.0,
        turbulence_intensity=0.12,
        shear_exp=0.16,
        description="Quartering tail-crosswind testing weathercock stability.",
    ),
    WindSeed(
        seed_id=12,
        name="crosswind_strong_beam",
        regime="crosswind",
        seed=43006,
        mean_speed_mps=4.5,
        heading_deg=280.0,
        turbulence_intensity=0.14,
        shear_exp=0.18,
        description="Strong 4.5 m/s beam crosswind testing roll/yaw coupling.",
    ),
    # --- Regime 4: Moderate-to-Strong Gusty Turbulence & Shear (8) ---
    WindSeed(
        seed_id=13,
        name="gusty_head_moderate",
        regime="gusty_turbulence",
        seed=44001,
        mean_speed_mps=4.0,
        heading_deg=185.0,
        turbulence_intensity=0.22,
        shear_exp=0.20,
        description="Gusty 4 m/s headwind with strong longitudinal shear.",
    ),
    WindSeed(
        seed_id=14,
        name="gusty_tail_moderate",
        regime="gusty_turbulence",
        seed=44002,
        mean_speed_mps=4.0,
        heading_deg=350.0,
        turbulence_intensity=0.22,
        shear_exp=0.19,
        description="Gusty 4 m/s tailwind creating airspeed drops during climb.",
    ),
    WindSeed(
        seed_id=15,
        name="gusty_cross_left_strong",
        regime="gusty_turbulence",
        seed=44003,
        mean_speed_mps=5.0,
        heading_deg=260.0,
        turbulence_intensity=0.25,
        shear_exp=0.21,
        description="Strong 5 m/s gusty crosswind with asymmetric spanwise gusts.",
    ),
    WindSeed(
        seed_id=16,
        name="gusty_cross_right_strong",
        regime="gusty_turbulence",
        seed=44004,
        mean_speed_mps=5.2,
        heading_deg=100.0,
        turbulence_intensity=0.25,
        shear_exp=0.22,
        description="Strong 5.2 m/s gusty crosswind from opposite flank.",
    ),
    WindSeed(
        seed_id=17,
        name="gusty_quartering_high_shear",
        regime="gusty_turbulence",
        seed=44005,
        mean_speed_mps=5.5,
        heading_deg=145.0,
        turbulence_intensity=0.24,
        shear_exp=0.26,
        description="High vertical shear quartering headwind with sharp gusts.",
    ),
    WindSeed(
        seed_id=18,
        name="gusty_convective_churn",
        regime="gusty_turbulence",
        seed=44006,
        mean_speed_mps=3.5,
        heading_deg=205.0,
        turbulence_intensity=0.25,
        shear_exp=0.16,
        description="High-turbulence convective field with vertical up/downdrafts.",
    ),
    WindSeed(
        seed_id=19,
        name="gusty_squall_head",
        regime="gusty_turbulence",
        seed=44007,
        mean_speed_mps=6.2,
        heading_deg=175.0,
        turbulence_intensity=0.24,
        shear_exp=0.24,
        description="Squally 6.2 m/s gusting headwind testing structural margins.",
    ),
    WindSeed(
        seed_id=20,
        name="gusty_squall_cross",
        regime="gusty_turbulence",
        seed=44008,
        mean_speed_mps=6.0,
        heading_deg=300.0,
        turbulence_intensity=0.25,
        shear_exp=0.24,
        description="Squally 6.0 m/s oblique crosswind with severe roll gusts.",
    ),
)


# ---------------------------------------------------------------------------
# Private Test Split (evaluator-side only)
# ---------------------------------------------------------------------------
#
# The official test environments are NOT part of this package. They live in a JSON file
# that only the evaluator holds:
#
#   * the path in the GLIDERBENCH_PRIVATE_SEEDS environment variable, or
#   * <evaluator dir>/private_test_seeds.json, where the evaluator dir is
#     GLIDERBENCH_EVALUATOR_DIR or ./.evaluator (gitignored, dockerignored).
#
# `gliderbench private-seeds init` writes a fresh set. Nothing an agent can import or read
# from its workspace contains them.

PRIVATE_SEEDS_ENV = "GLIDERBENCH_PRIVATE_SEEDS"
EVALUATOR_DIR_ENV = "GLIDERBENCH_EVALUATOR_DIR"
PRIVATE_SEEDS_FILENAME = "private_test_seeds.json"

# Regime mix of the private test split: (regime, count).
PRIVATE_SPLIT_MIX: tuple[tuple[RegimeType, int], ...] = (
    ("calm", 3),
    ("mild_axial", 6),
    ("crosswind", 9),
    ("gusty_turbulence", 12),
)


class PrivateSeedsUnavailable(RuntimeError):
    """The private test split was requested but no evaluator-side seed file is configured."""


def evaluator_dir() -> Path:
    """Directory holding evaluator-only material (private seeds, baseline caches)."""
    env = os.environ.get(EVALUATOR_DIR_ENV)
    return Path(env).expanduser() if env else Path.cwd() / ".evaluator"


def private_seeds_path() -> Path:
    env = os.environ.get(PRIVATE_SEEDS_ENV)
    return Path(env).expanduser() if env else evaluator_dir() / PRIVATE_SEEDS_FILENAME


_PRIVATE_CACHE: dict[str, tuple[tuple[int, int], tuple[WindSeed, ...]]] = {}


def load_private_test_seeds(path: str | Path | None = None) -> tuple[WindSeed, ...]:
    """Load the private test split from the evaluator-side seed file."""
    p = Path(path) if path is not None else private_seeds_path()
    try:
        st = p.stat()
    except OSError:
        raise PrivateSeedsUnavailable(
            f"The private test split is not available: no seed file at {p}. "
            f"The official test environments are held by the evaluator only. Point {PRIVATE_SEEDS_ENV} at the "
            "evaluator's seed file, or create a local set with `gliderbench private-seeds init`."
        ) from None
    sig = (st.st_mtime_ns, st.st_size)
    key = str(p.resolve())
    cached = _PRIVATE_CACHE.get(key)
    if cached is not None and cached[0] == sig:
        return cached[1]
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        rows = raw["seeds"] if isinstance(raw, dict) else raw
        known = set(WindSeed.__dataclass_fields__)
        seeds = tuple(WindSeed(**{k: v for k, v in row.items() if k in known}) for row in rows)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PrivateSeedsUnavailable(f"Could not read the private test seed file {p}: {exc}") from exc
    if not seeds:
        raise PrivateSeedsUnavailable(f"The private test seed file {p} contains no seeds.")
    public_ids = {s.seed_id for s in HELD_OUT_SEEDS}
    public_rng = {s.seed for s in HELD_OUT_SEEDS}
    if len({s.seed_id for s in seeds}) != len(seeds):
        raise PrivateSeedsUnavailable(f"The private test seed file {p} has duplicate seed_id values.")
    if any(s.seed_id in public_ids or s.seed in public_rng for s in seeds):
        raise PrivateSeedsUnavailable(f"The private test seed file {p} overlaps the public validation seeds.")
    _PRIVATE_CACHE[key] = (sig, seeds)
    return seeds


def generate_private_test_seeds(entropy: int | None = None) -> tuple[WindSeed, ...]:
    """Draw a fresh private test split (30 seeds, same regime mix as documented).

    ``entropy`` seeds the draw; leave it None to use OS randomness (the normal case, so the
    result cannot be reproduced from anything in this repository).
    """
    rng = random.Random(entropy if entropy is not None else secrets.randbits(128))
    public_rng = {s.seed for s in HELD_OUT_SEEDS}
    used: set[int] = set()

    def fresh_seed() -> int:
        while True:
            v = rng.randrange(100_000, 2**31 - 1)
            if v not in public_rng and v not in used:
                used.add(v)
                return v

    def around(center: float, spread: float) -> float:
        return round((center + rng.uniform(-spread, spread)) % 360.0, 1)

    out: list[WindSeed] = []
    for regime, count in PRIVATE_SPLIT_MIX:
        for i in range(count):
            if regime == "calm":
                spd, hdg = rng.uniform(0.1, 0.9), round(rng.uniform(0.0, 360.0), 1)
                turb, shear = rng.uniform(0.01, 0.05), rng.uniform(0.12, 0.14)
            elif regime == "mild_axial":
                spd, hdg = rng.uniform(1.6, 3.4), around(180.0 if i % 2 == 0 else 0.0, 15.0)
                turb, shear = rng.uniform(0.05, 0.12), rng.uniform(0.15, 0.17)
            elif regime == "crosswind":
                spd = rng.uniform(2.0, 4.7)
                hdg = around((90.0, 270.0, 135.0, 225.0, 45.0, 315.0)[i % 6], 12.0)
                turb, shear = rng.uniform(0.07, 0.15), rng.uniform(0.16, 0.19)
            else:
                spd = rng.uniform(3.5, 6.5)
                hdg = around((180.0, 0.0, 90.0, 270.0, 135.0, 225.0, 45.0, 315.0)[i % 8], 15.0)
                turb, shear = rng.uniform(0.18, 0.25), rng.uniform(0.16, 0.26)
            idx = len(out)
            out.append(
                WindSeed(
                    seed_id=101 + idx,
                    name=f"test_{regime}_{i + 1:02d}",
                    regime=regime,
                    seed=fresh_seed(),
                    mean_speed_mps=round(spd, 2),
                    heading_deg=hdg,
                    turbulence_intensity=round(turb, 3),
                    shear_exp=round(shear, 3),
                    description=f"Private test seed ({regime}).",
                )
            )
    return tuple(out)


def write_private_test_seeds(
    path: str | Path, seeds: Sequence[WindSeed], *, origin: str = "gliderbench private-seeds init"
) -> Path:
    """Write a private test split to an evaluator-side JSON file."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "origin": origin,
        "seeds": [s.to_dict() for s in seeds],
    }
    p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return p


def seed_set_fingerprint(seeds: Sequence[WindSeed]) -> str:
    """Stable hash of the physical definition of a seed set (names and descriptions excluded)."""
    rows = [
        [s.seed_id, s.seed, s.mean_speed_mps, s.heading_deg, s.turbulence_intensity, s.shear_exp, s.ref_height_m,
         s.thermal_strength_mps, s.thermal_count, s.thermal_radius_m]
        for s in seeds
    ]
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Specialized Track 1: Thermal / Soaring Track (12 seeds)
# ---------------------------------------------------------------------------

THERMAL_TRACK_SEEDS: tuple[WindSeed, ...] = tuple(
    WindSeed(
        seed_id=201 + i,
        name=f"thermal_soar_{i + 1:02d}",
        regime="thermal_soaring",
        seed=61001 + i * 53,
        mean_speed_mps=spd,
        heading_deg=hdg,
        turbulence_intensity=turb,
        shear_exp=0.14,
        thermal_strength_mps=w0,
        thermal_count=cnt,
        thermal_radius_m=rad,
        description=f"Convective soaring field with {cnt} thermals (W0={w0:.1f} m/s, R={rad:.0f} m).",
    )
    for i, (spd, hdg, turb, w0, cnt, rad) in enumerate(
        [
            (0.8, 0.0, 0.08, 1.8, 5, 9.0),
            (1.2, 45.0, 0.10, 2.2, 6, 10.0),
            (1.5, 90.0, 0.12, 2.5, 7, 9.5),
            (1.4, 270.0, 0.12, 2.4, 6, 11.0),
            (2.0, 150.0, 0.14, 2.8, 7, 10.0),
            (1.8, 210.0, 0.14, 2.6, 6, 8.5),
            (1.0, 30.0, 0.11, 3.0, 8, 10.5),
            (2.2, 115.0, 0.15, 2.3, 6, 9.0),
            (2.5, 245.0, 0.16, 2.9, 7, 10.0),
            (1.6, 180.0, 0.13, 3.2, 8, 9.5),
            (0.6, 320.0, 0.09, 2.0, 5, 11.0),
            (2.4, 70.0, 0.16, 2.7, 7, 10.0),
        ]
    )
)


# ---------------------------------------------------------------------------
# Specialized Track 2: Storm / Headwind Penetration Track (12 seeds)
# ---------------------------------------------------------------------------

STORM_TRACK_SEEDS: tuple[WindSeed, ...] = tuple(
    WindSeed(
        seed_id=301 + i,
        name=f"storm_headwind_{i + 1:02d}",
        regime="storm_headwind",
        seed=71001 + i * 61,
        mean_speed_mps=spd,
        heading_deg=hdg,
        turbulence_intensity=turb,
        shear_exp=shear,
        description=f"Storm penetration headwind {spd:.1f} m/s @ {hdg:.0f} deg, turb={turb:.2f}, shear={shear:.2f}.",
    )
    for i, (spd, hdg, turb, shear) in enumerate(
        [
            (5.5, 180.0, 0.26, 0.22),
            (6.0, 172.0, 0.28, 0.24),
            (6.2, 188.0, 0.29, 0.24),
            (6.5, 165.0, 0.30, 0.25),
            (6.8, 195.0, 0.31, 0.26),
            (7.0, 180.0, 0.32, 0.26),
            (7.2, 155.0, 0.33, 0.27),
            (7.4, 205.0, 0.34, 0.27),
            (7.6, 176.0, 0.35, 0.28),
            (8.0, 184.0, 0.36, 0.29),
            (8.2, 168.0, 0.38, 0.29),
            (8.5, 190.0, 0.40, 0.30),
        ]
    )
)


def get_eval_seeds(
    regime: RegimeType | None = None,
    *,
    track: TrackType = "standard",
    split: SplitType = "val",
) -> list[WindSeed]:
    """Return held-out evaluation seeds for the chosen track (`standard`, `thermal`, `storm`) and split (`val`, `test`).

    The `test` split exists for the `standard` track only and is read from the evaluator-side
    seed file (see ``load_private_test_seeds``); it raises ``PrivateSeedsUnavailable`` without one.
    """
    if split not in ("val", "test"):
        raise ValueError(f"Unknown split {split!r}; expected 'val' or 'test'")
    if track not in ("standard", "thermal", "storm"):
        raise ValueError(f"Unknown track {track!r}; expected 'standard', 'thermal', or 'storm'")
    if split == "test" and track != "standard":
        raise ValueError(f"The '{track}' track has no private test split; use split='val'.")
    if track == "thermal":
        pool = list(THERMAL_TRACK_SEEDS)
    elif track == "storm":
        pool = list(STORM_TRACK_SEEDS)
    else:
        pool = list(HELD_OUT_SEEDS) if split == "val" else list(load_private_test_seeds())

    if regime is None:
        return pool
    return [s for s in pool if s.regime == regime]
