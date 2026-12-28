"""Extract flight data from the two historical v1 pilot runs for the brochure.

Reads telemetry CSVs from agent_runs/<run>/workspace/runs/<flight>/telemetry.csv
and writes intermediate data to tools/brochure_data.json. The original run
directories are private. The reviewed chart data ships in landing/data.js.
"""
import csv
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS_DIR = os.path.join(ROOT, "agent_runs")

# Test flights actually flown by qwen4_35b_a3b_iter, in flight order.
FLIGHTS = [
    "st_t1", "st_trim", "st_aftcg", "st_cg18", "st_bigtail", "st_13",
    "v2_calm", "v2_calm3", "v2_calm11", "v3_calm",
]
# The two evaluation flights that broke mid-air (from scorecard seed 17 and 19).
# Their telemetry is not kept per-run; we mark them as breaks at their landing x.


def read_telemetry(path):
    """Return (t, x, y, z) arrays at 20 ms steps."""
    t, x, y, z = [], [], [], []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            t.append(float(row["t"]))
            x.append(float(row["x"]))
            y.append(float(row["y"]))
            z.append(float(row["z"]))
    return t, x, y, z


def downsample(t, x, y, z, dt_target=0.2):
    """Keep roughly one sample every dt_target seconds; always keep endpoints."""
    if not t:
        return [], [], [], []
    n = max(2, int(round((t[-1] - t[0]) / dt_target)) + 1)
    idx = [round(i * (len(t) - 1) / (n - 1)) for i in range(n)]
    idx = sorted(set(idx))
    return [t[i] for i in idx], [x[i] for i in idx], [y[i] for i in idx], [z[i] for i in idx]


def flight_stats(t, x, y, z):
    dx = [(x[i + 1] - x[i]) for i in range(len(x) - 1)]
    dz = [(z[i + 1] - z[i]) for i in range(len(z) - 1)]
    ground = any(z[i + 1] <= z[i] - 1e-9 and z[i + 1] < 0.35 for i in range(len(z) - 1))
    return {
        "duration_s": round(t[-1] - t[0], 2),
        "max_x_m": round(max(x), 2),
        "max_z_m": round(max(z), 2),
        "land_x_m": round(x[-1], 2),
        "land_y_m": round(y[-1], 2),
        "glide": round(dx and (x[-1] - x[0]) / max(1e-9, -(z[-1] - z[0])), 2) if dx else None,
        "reached_ground": ground or z[-1] <= 0.35,
    }


def main():
    out = {"runs": {}, "seeds": {}, "flights": {}}
    for run in ["qwen4_35b_a3b_iter", "lfm2_5_24b_a2b_iter"]:
        rdir = os.path.join(RUNS_DIR, run)
        summary = json.load(open(os.path.join(rdir, "run_summary.json"), encoding="utf-8"))
        sc = summary["scorecard"]
        out["runs"][run] = {
            "model": summary["model"],
            "mode": summary["mode"],
            "flights_used": summary["flights_used"],
            "flight_budget": summary["flight_budget"],
            "turns_used": summary["turns_used"],
            "elapsed_s": round(summary["elapsed_s"], 1),
            "primary_score_m": sc["primary_score_m"],
            "median_m": sc["median_distance_m"],
            "max_m": sc["max_distance_m"],
            "min_m": sc["min_distance_m"],
            "std_m": sc["std_distance_m"],
            "break_rate": sc["structural_failure_rate"],
            "mass_g": round(sc["mass_kg"] * 1000, 1),
            "design_name": sc["design_name"],
            "launch_speed_mps": sc["launch_speed_mps"],
            "launch_elevation_deg": sc["launch_elevation_deg"],
            "glide_ratio": sc["mean_effective_glide_ratio"],
            "submitted": summary["submitted"],
            "seeds": [
                {
                    "id": s["seed_id"],
                    "name": s["name"],
                    "regime": s["regime"],
                    "wind_ms": s["mean_speed_mps"],
                    "heading_deg": s["heading_deg"],
                    "turb": s["turbulence_intensity"],
                    "x": round(s["x_land_m"], 2),
                    "y": round(s["y_land_m"], 2),
                    "score": round(s["score_m"], 2),
                    "t": round(s["flight_time_s"], 2),
                    "stress": round(s["peak_stress_ratio"], 2),
                    "broken": s["structural_failure"],
                    "component": s["break_component"],
                }
                for s in sc["seed_results"]
            ],
        }
        # Trails for the test flights actually flown (qwen run only).
        if run == "qwen4_35b_a3b_iter":
            flights = []
            for i, fid in enumerate(FLIGHTS):
                p = os.path.join(rdir, "workspace", "runs", fid, "telemetry.csv")
                if not os.path.exists(p):
                    continue
                t, x, y, z = read_telemetry(p)
                dt, dx, dy, dz = downsample(t, x, y, z, 0.2)
                st = flight_stats(dt, dx, dy, dz)
                flights.append({
                    "id": fid,
                    "n": i + 1,
                    "side": [[round(dx[j], 3), round(dz[j], 3)] for j in range(len(dt))],
                    "top": [[round(dx[j], 3), round(dy[j], 3)] for j in range(len(dt))],
                    "stats": st,
                })
            out["flights"]["qwen4_35b_a3b_iter"] = flights

    with open(os.path.join(ROOT, "tools", "brochure_data.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    print("wrote tools/brochure_data.json")
    for run, r in out["runs"].items():
        print(run, r["primary_score_m"], "m", r["flights_used"], "flights", r["break_rate"], "break rate")
    fl = out["flights"].get("qwen4_35b_a3b_iter", [])
    print("flights:", [(f["id"], f["stats"]["max_x_m"]) for f in fl])


if __name__ == "__main__":
    main()
