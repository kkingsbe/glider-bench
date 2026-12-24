"""Data for the Compare mockup (docs/plans/2026-12-24-compare-landing-field). Throwaway.

Run from the repository root: .venv/Scripts/python frontend/mockup/make_data.py

Only reads data/runs. Writes frontend/mockup/data/{real,full,bare,empty}.jsondata (JSON; the odd extension keeps
Prettier off them), each {compare, tracks, gliders, paths}.
"""

from __future__ import annotations

import csv
import json
import math
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from gliderbench.config import BENCHMARK_VERSION, DEFAULT_BUDGET_BY_MODE, EFFICIENCY_CHECKPOINTS  # noqa: E402
from gliderbench.held_out_flights import flights_dir  # noqa: E402
from gliderbench.mission_control import compare as cmp  # noqa: E402
from gliderbench.mission_control.gliders import MAX_RUNS, build_gliders, outline  # noqa: E402
from gliderbench.mission_control.held_out import held_out_flights, read_scorecard  # noqa: E402
from gliderbench.mission_control.runs import _load_design_snapshot, build_paths, resolve_run_dir  # noqa: E402
from gliderbench.run_groups import group_by_conditions, load_run_entry, model_group_id, run_score  # noqa: E402

RUNS = ROOT / "data" / "runs"
OUT = Path(__file__).resolve().parent / "data"
TRACK_POINTS = 48
TRACKS_SINCE = 4


# ---------------------------------------------------------------- shared shapes


def thin(points: list[tuple[float, float]]) -> list[list[float]]:
    """At most TRACK_POINTS points evenly spaced along ground length, the first and last kept."""
    cum = [0.0]
    for a, b in zip(points, points[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    total = cum[-1]
    if len(points) <= TRACK_POINTS or total <= 0:
        keep = list(points)
    else:
        keep, i = [points[0]], 0
        for k in range(1, TRACK_POINTS - 1):
            want = total * k / (TRACK_POINTS - 1)
            while cum[i + 1] < want:
                i += 1
            span = cum[i + 1] - cum[i]
            t = (want - cum[i]) / span if span else 0.0
            a, b = points[i], points[i + 1]
            keep.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        keep.append(points[-1])
    return [[round(x, 3), round(y, 3)] for x, y in keep]


def landings_of(entry: dict) -> list[dict]:
    card = entry.get("_scorecard") or {}
    if not entry["valid"]:
        return []
    rows = [r for r in card.get("seed_results") or [] if isinstance(r, dict)]
    return [
        {
            "seed": int(r.get("seed_id") or i + 1),
            "x_m": round(float(r.get("x_land_m", r.get("score_m")) or 0.0), 3),
            "y_m": round(float(r.get("y_land_m") or 0.0), 3),
            "broke": bool(r.get("structural_failure")),
        }
        for i, r in enumerate(rows)
    ]


def add_run_fields(compare: dict, entries: dict[str, dict]) -> None:
    """Gives every CellRun its `landings` and its own `curve`."""
    for ed in compare["editions"]:
        for col in ed["columns"]:
            for cell in col["cells"]:
                for run in cell["runs"]:
                    e = entries[run["run_id"]]
                    run["landings"] = landings_of(e)
                    run["curve"] = cmp._curve([e], e["_conditions"], run_score(e), col["starter_m"])


def all_runs(compare: dict):
    for ed in compare["editions"]:
        for col in ed["columns"]:
            for cell in col["cells"]:
                yield from cell["runs"]


# ---------------------------------------------------------------- real


def real_tracks(run_dir: Path, version: int, landings: list[dict]) -> dict:
    if not landings:
        return {"missing": "No valid design"}
    if version < TRACKS_SINCE:
        return {"missing": "Flight tracks were first saved in version 4"}
    at = {p["seed"]: p for p in landings}
    flights = []
    # `saved` is true only for a flight that is the one the scorecard counted.
    for f in held_out_flights(run_dir, read_scorecard(run_dir)):
        seed = f["index"]
        if not f["saved"] or seed not in at:
            continue
        try:
            with (flights_dir(run_dir) / f"seed_{seed:02d}" / "telemetry.csv").open(encoding="utf-8", newline="") as fh:
                points = [(float(r["x"]), float(r["y"])) for r in csv.DictReader(fh)]
        except (OSError, KeyError, ValueError):
            continue
        if len(points) < 2:
            continue
        points[-1] = (at[seed]["x_m"], at[seed]["y_m"])
        flights.append({"seed": seed, "points": thin(points)})
    return {"flights": flights} if flights else {"missing": "No flight tracks were saved for this run"}


def real_data() -> dict:
    compare = cmp.build_compare(RUNS)
    ids = [r["run_id"] for r in all_runs(compare)]
    entries = {i: load_run_entry(RUNS / i) for i in ids}
    add_run_fields(compare, entries)
    tracks = {}
    for run in all_runs(compare):
        i = run["run_id"]
        version = entries[i]["_conditions"].get("benchmark_version") or 1
        tracks[i] = real_tracks(resolve_run_dir(RUNS, i), version, run["landings"])
    gliders = {}
    for k in range(0, len(ids), MAX_RUNS):
        gliders.update(build_gliders(RUNS, ids[k : k + MAX_RUNS])["gliders"])
    paths = {}
    for run in all_runs(compare):
        if run["flight_budget"]:
            got = build_paths(RUNS, run["run_id"])
            paths[run["run_id"]] = got["flights"] if got else []
    return {"compare": compare, "tracks": tracks, "gliders": gliders, "paths": paths}


# ---------------------------------------------------------------- made up

CLASSES = ("open", "chuck", "built_up", "foamie", "printed")
MODES = ("iterative", "one_shot")
STARTS = ("blank", "starter")

# name, model id, skill (share of the reference), share of flights that break, seconds, tokens, $ per run
MODELS = {
    "ling": ("unsloth/Ling-3.0-flash-GGUF:Q6_K", 0.72, 0.03, 720, 1_100_000, None),
    "gemma": ("unsloth/gemma-4-26B-A4B-it-GGUF:Q4_K_M", 0.55, 0.05, 1900, 3_400_000, None),
    "long": (
        "bartowski/Mistral-Small-Creative-Writing-Abliterated-Reasoning-Distill-24B-2507-i1-GGUF:IQ4_XS",
        0.34, 0.06, 2600, 2_200_000, None,
    ),
    "qwen": ("qwen/Qwen3.5-35B", 0.55, 0.05, 1200, 2_700_000, 0.42),  # nearly equal to gemma; five runs
    "deepseek": ("deepseek/deepseek-flash", 0.63, 0.04, 410, 640_000, 0.09),  # one invalid run
    "ornith": ("ornith/Ornith-1.5-35B", 0.0, 0.0, 3300, 5_900_000, None),  # no valid design
    "gptoss": ("openai/gpt-oss-20b", 0.42, 0.55, 300, 420_000, 0.05),  # breaks often
}


def seeded(*parts) -> random.Random:
    return random.Random("|".join(map(str, parts)))


def flight_path(rng: random.Random, reach: float, broke: bool, circle: bool) -> list[tuple[float, float]]:
    """A ground track from the throw. Real ones: under 0.5 m off the line at 10 m, about 2 m at 20 m, a few metres
    at the landing, curving smoothly one way; a few turn right round."""
    side = rng.choice((-1, 1))
    if circle:
        # Straight out, then a turn of more than half a circle that brings it down behind or beside its path.
        straight = reach * rng.uniform(0.55, 0.75)
        turn = side * rng.uniform(1.0, 1.7) * math.pi
        radius = reach * rng.uniform(0.16, 0.24)
        length = straight + abs(turn) * radius
        x = y = heading = 0.0
        out, step = [(0.0, 0.0)], length / 160
        lead = side * rng.uniform(0.0, 0.015)
        for k in range(160):
            s = (k + 0.5) * step
            heading = lead if s < straight else lead + side * min(1.0, (s - straight) / (abs(turn) * radius)) * abs(turn)
            x += step * math.cos(heading)
            y += step * math.sin(heading)
            out.append((x, y))
        return out
    end = side * abs(rng.gauss(0, 0.16)) * reach * (reach / 35.0) ** 0.5
    lean = rng.gauss(0, 0.012)  # the throw is never quite straight
    wave, phase = rng.uniform(0.0, 0.012) * reach, rng.uniform(0, math.pi)
    power = rng.uniform(2.0, 2.8)
    out = []
    for k in range(161):
        t = k / 160
        x = reach * t
        y = end * t**power + lean * x * (1 - t) + wave * t * t * math.sin(3 * math.pi * t + phase)
        if broke:
            y += side * 0.06 * reach * max(0.0, t - 0.7) ** 2 * 10
        out.append((x, y))
    return out


def made_flights(key: str, cell: str, run: int, distance: float, spread: float) -> list[dict]:
    rng = seeded("flights", key, cell, run)
    breaks = MODELS[key][2]
    flights = []
    for seed in range(1, 21):
        broke = rng.random() < breaks
        circle = not broke and distance > 12 and rng.random() < 0.06
        reach = max(1.0, distance * math.exp(rng.gauss(0, spread)))
        if broke:
            reach *= rng.uniform(0.2, 0.55)
        flights.append({"seed": seed, "broke": broke, "path": flight_path(rng, reach, broke, circle)})
    return flights


def stretch(flights: list[dict], factor: float) -> None:
    for f in flights:
        f["path"] = [(x * factor, y * factor) for x, y in f["path"]]


def mean_of(flights: list[dict]) -> float:
    return sum(max(0.0, f["path"][-1][0]) for f in flights) / len(flights)


def entry(key: str, cid: str, mode: str, start: str, n: int, flights: list[dict] | None, starter_m: float) -> dict:
    model, _, _, wall, tokens, usd = MODELS[key]
    rng = seeded("run", key, cid, mode, start, n)
    valid = flights is not None
    rows = [
        {
            "seed_id": f["seed"],
            "x_land_m": round(f["path"][-1][0], 3),
            "y_land_m": round(f["path"][-1][1], 3),
            "structural_failure": f["broke"],
        }
        for f in flights or []
    ]
    score = round(sum(max(0.0, r["x_land_m"]) for r in rows) / len(rows), 4) if rows else 0.0
    budget = DEFAULT_BUDGET_BY_MODE[mode]
    used = rng.choice((budget, budget, rng.randint(6, budget))) if budget else 0
    first = starter_m if start == "starter" else score * rng.uniform(0.0, 0.3)
    efficiency = [
        {"flights": k, "score_m": round(first + (score - first) * min(1.0, k / used) ** rng.uniform(0.4, 1.0), 4)}
        for k in EFFICIENCY_CHECKPOINTS
        if k < used
    ]
    efficiency.sort(key=lambda p: p["flights"])
    scale = rng.uniform(0.75, 1.3) * (1.0 if mode == "iterative" else 0.3)
    cost = None if usd is None else round(usd * scale, 4)
    group = model_group_id(model, None)
    return {
        "id": f"made-up_{key}_{cid}_{mode}_{start}_{n}",
        "model": model,
        "model_config": None,
        "model_group": group,
        "valid": valid,
        "primary_score_m": score,
        "intact_score_m": score,
        "elapsed_s": round(wall * scale, 1),
        "tokens": int(tokens * scale),
        "cost_usd": cost,
        "cost_status": "untracked" if cost is None else "complete",
        "cost_basis": None if cost is None else "api",
        "llm_s": None,
        "flights_used": used,
        "flight_budget": budget,
        "submission_kind": "explicit" if valid else "none",
        "vs_starter": None,
        "efficiency": efficiency,
        "_conditions": {
            "benchmark_version": BENCHMARK_VERSION,
            "design_version": 2,
            "construction_class": cid,
            "mode": mode,
            "starting_design": start,
            "track": "standard",
            "flight_budget": budget,
        },
        "_legacy": False,
        "_scorecard": {"seed_results": rows},
    }


def test_flights(run_id: str, score: float, breaks: float) -> list[dict]:
    """Side views of the flights a made-up run tried out, getting longer as it goes."""
    rng = seeded("paths", run_id)
    out = []
    for i in range(1, 13):
        broke = rng.random() < breaks
        reach = max(1.5, score * (0.35 + 0.65 * i / 12) * rng.uniform(0.65, 1.25) * (0.45 if broke else 1.0))
        top = 1.5 + rng.uniform(0.2, 0.12 * reach + 0.3)
        points = []
        for k in range(25):
            t = k / 24
            z = 1.5 + (top - 1.5) * math.sin(math.pi * min(1.0, t * 2.2) / 2) - top * max(0.0, (t - 0.45) / 0.55) ** 1.7
            points.append([round(reach * t, 2), round(max(0.0, z), 2)])
        out.append({"index": i, "structural_failure": broke, "break_index": 20 if broke else None, "points": points})
    return out


def example_outlines() -> dict[str, dict]:
    found = {}
    for p in sorted((ROOT / "examples").glob("*.yaml")):
        design = _load_design_snapshot(p)
        shapes = outline((design.get("mesh") or {}).get("parts") or [])
        if shapes and design["span_m"] and design["length_m"]:
            found[p.stem] = {"span_m": design["span_m"], "length_m": design["length_m"], "shapes": shapes}
    return found


def bundle(entries: list[dict], waiting: list[dict], flights: dict[str, list[dict]], outlines: dict) -> dict:
    """A compare response built by compare.py itself from made-up run entries, with everything beside it."""
    edition = cmp._edition(BENCHMARK_VERSION, None, group_by_conditions(entries), waiting)
    compare = {"benchmark_version": BENCHMARK_VERSION, "generated_at": 0, "editions": [edition]}
    by_id = {e["id"]: e for e in entries}
    add_run_fields(compare, by_id)
    names = sorted(outlines)
    keys = list(MODELS)
    tracks, gliders, paths = {}, {}, {}
    for i, e in by_id.items():
        _, key, *_ = i.split("_", 2)
        cid = e["_conditions"]["construction_class"]
        k = keys.index(key)
        own = [n for n in names if cid in n] or names
        pool = own + [n for n in names if n not in own]
        gliders[i] = outlines[pool[k % len(pool)]] if e["valid"] else {"missing": "The model left no design."}
        if e["valid"]:
            tracks[i] = {"flights": [{"seed": f["seed"], "points": thin(f["path"])} for f in flights[i]]}
        else:
            tracks[i] = {"missing": "No valid design"}
        if e["flight_budget"]:
            paths[i] = test_flights(i, e["primary_score_m"] or 3.0, MODELS[key][2])
    return {"compare": compare, "tracks": tracks, "gliders": gliders, "paths": paths}


def full_data(outlines: dict) -> dict:
    references = cmp.load_class_references()
    entries, flights = [], {}
    for cid in CLASSES:
        ref = references[cid]["reference"]["score_m"]
        starter = references[cid]["starter_score_m"]
        for mode in MODES:
            for start in STARTS:
                cell = f"{cid}/{mode}/{start}"
                level = (1.0 if mode == "iterative" else 0.8) * (1.0 if start == "starter" else 0.85)
                for key, (model, skill, *_) in MODELS.items():
                    n_runs = 5 if key == "qwen" else 3
                    # gemma and qwen are 0.1 m apart in every cell.
                    base = seeded("cell", "gemma" if key == "qwen" else key, cell).uniform(0.9, 1.1)
                    target = ref * skill * level * base + (0.1 if key == "qwen" else 0.0)
                    runs: list[list[dict] | None] = []
                    for n in range(n_runs):
                        if key == "ornith" or (key == "deepseek" and n == 2):
                            runs.append(None)
                            continue
                        near = seeded("run-level", key, cell, n).uniform(0.86, 1.14)
                        runs.append(made_flights(key, cell, n, target * near, 0.34 if key == "gptoss" else 0.22))
                    valid = [r for r in runs if r]
                    if valid:
                        # The cell's mean counts an invalid run as 0.
                        want = target * len(valid) / n_runs
                        now = sum(mean_of(r) for r in valid) / n_runs
                        for r in valid:
                            stretch(r, want / now)
                        if key == "ling":  # one flight far past the ruler's end
                            f = valid[0][6]
                            stretch([f], ref * 1.9 / f["path"][-1][0])
                            f["broke"] = False
                        if key == "deepseek":  # one flight far to the side
                            f = valid[0][11]
                            x, y = f["path"][-1]
                            off = 27.0 if y >= 0 else -27.0
                            f["path"] = [(px, py + (off - y) * (px / x) ** 2) for px, py in f["path"]]
                    for n, run in enumerate(runs):
                        e = entry(key, cid, mode, start, n + 1, run, starter)
                        e["vs_starter"] = {"starter_score_m": starter, "mean_delta_m": e["primary_score_m"] - starter}
                        entries.append(e)
                        if run:
                            flights[e["id"]] = run
    waiting = [{"state": "queued", "version": BENCHMARK_VERSION, "design": 2}] * 6
    waiting.append({"state": "running", "version": BENCHMARK_VERSION, "design": 2})
    out = bundle(entries, waiting, flights, outlines)
    for cid in ("open", "built_up", "printed"):
        for start in STARTS:
            # Tracks missing for six flights of one run, and for all of another.
            partial = out["tracks"][f"made-up_gemma_{cid}_iterative_{start}_2"]
            partial["flights"] = [f for f in partial["flights"] if f["seed"] not in (3, 4, 9, 14, 15, 18)]
            out["tracks"][f"made-up_gptoss_{cid}_iterative_{start}_3"] = {
                "missing": "No flight tracks were saved for this run"
            }
    return out


def one_run(key: str, cid: str, mode: str, start: str, distance: float, flights: dict) -> dict:
    run = made_flights(key, f"{cid}/{mode}/{start}", 0, distance, 0.08)
    for f in run:
        f["broke"] = False
    stretch(run, distance / mean_of(run))
    starter = cmp.load_class_references()[cid]["starter_score_m"]
    e = entry(key, cid, mode, start, 1, run, starter)
    flights[e["id"]] = run
    return e


def bare_data(outlines: dict) -> dict:
    flights: dict = {}
    e = one_run("gemma", "open", "iterative", "blank", 3.4, flights)
    return bundle([e], [{"state": "queued", "version": BENCHMARK_VERSION, "design": 2}], flights, outlines)


def empty_data(outlines: dict) -> dict:
    """Iterative, blank: Open has no runs at all, Built-up has runs but no valid design."""
    flights: dict = {}
    entries = [
        one_run("gemma", "open", "iterative", "starter", 24.0, flights),
        one_run("ling", "open", "one_shot", "blank", 9.0, flights),
        entry("ornith", "built_up", "iterative", "blank", 1, None, 0.0),
        entry("gptoss", "built_up", "iterative", "blank", 1, None, 0.0),
    ]
    return bundle(entries, [], flights, outlines)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    started = time.time()
    outlines = example_outlines()
    sets = {
        "real": real_data,
        "full": lambda: full_data(outlines),
        "bare": lambda: bare_data(outlines),
        "empty": lambda: empty_data(outlines),
    }
    for name, make in sets.items():
        path = OUT / f"{name}.jsondata"
        path.write_text(json.dumps(make(), separators=(",", ":")), encoding="utf-8")
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1e6:.2f} MB")
    print(f"{time.time() - started:.1f} s, outlines from: {', '.join(sorted(outlines))}")


if __name__ == "__main__":
    main()
