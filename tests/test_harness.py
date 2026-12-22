"""Verification tests for soarsim CLI budgets, anti-eval-leakage, gliderbench scoring, and 3D viewer."""

from __future__ import annotations

import csv
import json
import math
import re
import statistics
from pathlib import Path

import pytest
from typer.testing import CliRunner

from gliderbench.scoring import evaluate_design, scorecard_to_json, scorecard_to_markdown
from gliderbench.seeds import HELD_OUT_SEEDS
from gliderbench.workspace import provision_workspace
from soarsim.cli import TELEMETRY_COLUMNS, app as soarsim_app
from soarsim.schema import load_design
from soarsim.viewer import generate_replay_html
from soarsim.wind import get_wind_profile

LEAKAGE_TERMS = ("gliderbench", "held-out", "held_out", "benchmark", "eval seed", "eval_seed")
ANALYTICAL_HINTS = ("stall", "apogee", "spiral dive", "spin")


def test_workspace_has_zero_eval_leakage(tmp_path: Path) -> None:
    """Provisioned iterative & one-shot workspaces and soarsim CLI text must have zero eval leakage."""
    runner = CliRunner()

    for mode, budget, starting in (
        ("iterative", 20, "starter"),
        ("one_shot", 0, "starter"),
        ("iterative", 20, "blank"),
    ):
        ws_dir = tmp_path / f"ws_{mode}_{starting}"
        ledger_dir = tmp_path / "ledgers"
        ws = provision_workspace(
            ws_dir, mode=mode, flight_budget=budget, starting_design=starting, ledger_dir=ledger_dir
        )

        # Ledger must be strictly outside workspace_dir
        assert not ws.ledger_path.is_relative_to(ws.workspace_dir)

        # Check all files inside workspace_dir + prompt text
        texts_to_check = [ws.prompt_text]
        for p in ws.workspace_dir.rglob("*"):
            if p.is_file():
                texts_to_check.append(p.read_text(encoding="utf-8"))

        # Check soarsim CLI help and validate output
        help_res = runner.invoke(soarsim_app, ["--help"])
        assert help_res.exit_code == 0
        texts_to_check.append(help_res.output)

        if ws.design_path.exists():
            val_res = runner.invoke(soarsim_app, ["validate", str(ws.design_path)], env=ws.env_vars())
            assert val_res.exit_code == 0, val_res.output
            texts_to_check.append(val_res.output)

        for blob in texts_to_check:
            low = blob.lower()
            for term in LEAKAGE_TERMS:
                assert term not in low, f"Found eval-leakage term {term!r} in workspace ({mode})"


def test_soarsim_fly_budget_and_telemetry_schema(tmp_path: Path) -> None:
    """`soarsim fly` enforces exact N=2 flight budget and writes clean raw telemetry + events."""
    runner = CliRunner()
    ws = provision_workspace(
        tmp_path / "ws_iter",
        mode="iterative",
        flight_budget=2,
        ledger_dir=tmp_path / "ledgers",
    )

    run1 = tmp_path / "ws_iter" / "runs" / "r1"
    res1 = runner.invoke(
        soarsim_app,
        ["fly", str(ws.design_path), "--wind", "calm", "--out", str(run1)],
        env=ws.env_vars(),
    )
    assert res1.exit_code == 0, res1.output

    run2 = tmp_path / "ws_iter" / "runs" / "r2"
    res2 = runner.invoke(
        soarsim_app,
        ["fly", str(ws.design_path), "--wind", "light_breeze", "--out", str(run2)],
        env=ws.env_vars(),
    )
    assert res2.exit_code == 0, res2.output

    # 3rd flight must be rejected
    run3 = tmp_path / "ws_iter" / "runs" / "r3"
    res3 = runner.invoke(
        soarsim_app,
        ["fly", str(ws.design_path), "--wind", "calm", "--out", str(run3)],
        env=ws.env_vars(),
    )
    assert res3.exit_code != 0
    assert not run3.exists()

    # Check telemetry.csv exact columns and absence of analytical hints
    csv_path = run1 / "telemetry.csv"
    events_path = run1 / "events.json"
    assert csv_path.exists()
    assert events_path.exists()

    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)
    assert tuple(header) == TELEMETRY_COLUMNS
    assert len(rows) > 5

    csv_text = csv_path.read_text(encoding="utf-8").lower()
    events_text = events_path.read_text(encoding="utf-8").lower()
    for hint in ANALYTICAL_HINTS:
        assert hint not in csv_text, f"Analytical hint {hint!r} leaked into telemetry.csv"
        assert hint not in events_text, f"Analytical hint {hint!r} leaked into events.json"

    events_data = json.loads(events_path.read_text(encoding="utf-8"))
    assert "events" in events_data and len(events_data["events"]) >= 1


def test_soarsim_oneshot_mode_rejects_fly(tmp_path: Path) -> None:
    """In one-shot mode (N=0), `soarsim fly` rejects immediately while `validate` and `submit` work."""
    runner = CliRunner()
    ws = provision_workspace(
        tmp_path / "ws_oneshot",
        mode="one_shot",
        flight_budget=0,
        ledger_dir=tmp_path / "ledgers",
    )

    fly_res = runner.invoke(
        soarsim_app,
        ["fly", str(ws.design_path), "--wind", "calm", "--out", str(tmp_path / "out")],
        env=ws.env_vars(),
    )
    assert fly_res.exit_code != 0

    val_res = runner.invoke(soarsim_app, ["validate", str(ws.design_path)], env=ws.env_vars())
    assert val_res.exit_code == 0, val_res.output

    sub_out = ws.workspace_dir / "submission.json"
    sub_res = runner.invoke(
        soarsim_app,
        ["submit", str(ws.design_path), "--out", str(sub_out)],
        env=ws.env_vars(),
    )
    assert sub_res.exit_code == 0, sub_res.output
    assert sub_out.exists()


def test_gliderbench_scoring_exact_statistics() -> None:
    """Outer scoring computes exact mean(max(0, x_land)) and secondary statistics across 20 seeds."""
    assert len(HELD_OUT_SEEDS) == 20
    design = load_design(Path("examples/classic_balsa.yaml"))

    # Synthetic deterministic landing distances including a negative x_land and a break event
    break_seed = HELD_OUT_SEEDS[1].seed
    neg_seed = HELD_OUT_SEEDS[0].seed

    def fake_sim(d, val_res, aero_model, wf):
        idx = wf.seed % 100
        x_land = -3.0 if wf.seed == neg_seed else float(10 + idx)
        y_land = (-1.0 if idx % 2 else 1.0) * (0.5 * idx)
        events = [{"type": "launch", "t": 0.0}]
        if wf.seed == break_seed:
            events.append({"type": "structural_failure", "t": 0.8, "component": "surface:main_wing:right", "stress_ratio": 1.25})
        events.append({"type": "ground_contact", "t": 2.0 + 0.1 * idx, "x": x_land, "y": y_land, "z": 0.0})
        return {
            "telemetry": [
                {"t": 0.0, "x": 0.0, "y": 0.0, "z": 1.8, "peak_stress_ratio": 0.2},
                {"t": 2.0 + 0.1 * idx, "x": x_land, "y": y_land, "z": 0.0, "peak_stress_ratio": 1.25 if wf.seed == break_seed else 0.4},
            ],
            "events": events,
        }

    # Wrap dict return as simple object for attribute access in _extract_sim_metrics
    class _SimObj:
        def __init__(self, payload):
            self.telemetry = payload["telemetry"]
            self.events = payload["events"]

    card = evaluate_design(design, sim_fn=lambda d, v, a, w: _SimObj(fake_sim(d, v, a, w)))
    assert card.valid
    assert card.n_seeds == 20

    raw_x = [(-3.0 if s.seed == neg_seed else float(10 + (s.seed % 100))) for s in HELD_OUT_SEEDS]
    scores = [max(0.0, x) for x in raw_x]
    ys = [((-1.0 if (s.seed % 100) % 2 else 1.0) * 0.5 * (s.seed % 100)) for s in HELD_OUT_SEEDS]

    assert card.primary_score_m == pytest.approx(statistics.fmean(scores), abs=1e-4)
    assert card.median_distance_m == pytest.approx(statistics.median(scores), abs=1e-4)
    assert card.std_distance_m == pytest.approx(statistics.pstdev(scores), abs=1e-4)
    assert card.min_distance_m == pytest.approx(min(scores), abs=1e-4)
    assert card.max_distance_m == pytest.approx(max(scores), abs=1e-4)
    assert card.structural_failure_rate == pytest.approx(1.0 / 20.0, abs=1e-4)
    assert card.rms_lateral_drift_m == pytest.approx(math.sqrt(statistics.fmean(y**2 for y in ys)), abs=1e-4)

    # Serialization smoke check
    assert '"primary_score_m"' in scorecard_to_json(card)
    assert "GliderBench Evaluation Scorecard" in scorecard_to_markdown(card)


def test_gliderbench_20_seed_eval_deterministic() -> None:
    """Real 20-seed evaluation on classic_balsa.yaml is deterministic across repeated runs."""
    card1 = evaluate_design(Path("examples/classic_balsa.yaml"))
    card2 = evaluate_design(Path("examples/classic_balsa.yaml"))
    assert card1.valid and card2.valid
    assert card1.n_seeds == 20
    assert card1.primary_score_m == card2.primary_score_m
    assert [r.x_land_m for r in card1.seed_results] == [r.x_land_m for r in card2.seed_results]


def test_3d_html_replay_viewer_generates_valid_payload(tmp_path: Path) -> None:
    """3D HTML replay viewer generates valid self-contained HTML with geometry & trajectory."""
    from soarsim.aero import AeroModel
    from soarsim.airfoils import validate_airfoil
    from soarsim.sim import simulate_flight
    from soarsim.structure import validate_design

    design = load_design(Path("examples/classic_balsa.yaml"))
    val_res = validate_design(design, airfoil_validator=validate_airfoil)
    assert val_res.valid
    aero_model = AeroModel.from_design(design, val_res)
    wf = get_wind_profile("calm")
    sim_res = simulate_flight(design, wf, validation=val_res, aero_model=aero_model)

    out_html = tmp_path / "replay.html"
    generated = generate_replay_html(design, sim_res, wf, out_html)
    assert generated.exists()
    content = generated.read_text(encoding="utf-8")
    assert len(content) > 5000
    assert "<!DOCTYPE html>" in content or "<html" in content
    assert "classic_balsa" in content
    assert "main_wing" in content
    assert "telemetry" in content.lower()
    assert "three" in content.lower()
    assert "b2t" in content and "p2t" in content

    match = re.search(
        r'<script id="flight-data" type="application/json">(.*?)</script>',
        content,
        flags=re.DOTALL,
    )
    assert match is not None, "Missing embedded flight-data JSON payload in HTML"
    payload = json.loads(match.group(1))
    assert len(payload["frames"]) > 5
    assert len(payload["geometry"]["booms"]) >= 1
    assert len(payload["geometry"]["panels"]) >= 1
    # The frames are the CG's path, so the viewer needs the CG to hang the mesh on it.
    assert payload["geometry"]["cg_m"] == pytest.approx([float(c) for c in val_res.cg_m])
    assert "gliderBody.position.set(-cgT[0], -cgT[1], -cgT[2])" in content
    assert payload["summary"]["landing_x"] == pytest.approx(sim_res.x_land_m, abs=1e-2)


def test_soarsim_fly_logs_structural_failure_to_events_json(tmp_path: Path) -> None:
    """`soarsim fly` writes physical structural_failure event to events.json without analytical hints."""
    import copy
    from soarsim.airfoils import validate_airfoil
    from soarsim.schema import save_design
    from soarsim.structure import validate_design

    base = load_design(Path("examples/classic_balsa.yaml"))
    weak = copy.deepcopy(base)
    weak.name = "weak_cli_test"
    weak.surfaces[0].structure.spar_material = "balsa"
    weak.surfaces[0].structure.spar_width_m = 0.0025
    weak.surfaces[0].structure.spar_height_m = 0.0032
    val0 = validate_design(weak, airfoil_validator=validate_airfoil)
    assert val0.valid
    weak.launch.speed_mps = round(val0.max_launch_speed_mps - 0.1, 2)

    design_path = tmp_path / "weak_design.yaml"
    save_design(weak, design_path)
    design_path.write_bytes(b"# Keep this comment and line ending.\r\n" + design_path.read_bytes())
    out_dir = tmp_path / "weak_run"

    runner = CliRunner()
    res = runner.invoke(
        soarsim_app,
        ["fly", str(design_path), "--wind", "calm", "--out", str(out_dir)],
    )
    assert res.exit_code == 0, res.output

    assert (out_dir / "design.yaml").read_bytes() == design_path.read_bytes()
    events_path = out_dir / "events.json"
    assert events_path.exists()
    events_raw = events_path.read_text(encoding="utf-8")
    for hint in ANALYTICAL_HINTS:
        assert hint not in events_raw.lower()

    payload = json.loads(events_raw)
    breaks = [e for e in payload["events"] if e.get("type") == "structural_failure"]
    assert len(breaks) >= 1
    assert "main_wing" in str(breaks[0].get("component", ""))
    assert float(breaks[0]["stress_ratio"]) >= 1.0
    assert "t" in breaks[0] and "failure_mode" in breaks[0]


def test_phase3_tracks_splits_and_thermal_physics(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Val (20) vs Test (30) splits are disjoint; no seed is windier than the limit; the thermal track has updrafts."""
    import numpy as np
    from gliderbench.seeds import (
        MAX_MEAN_WIND_MPS,
        PRIVATE_SEEDS_ENV,
        generate_private_test_seeds,
        get_eval_seeds,
        write_private_test_seeds,
    )
    from soarsim.wind import DEV_WIND_PROFILES

    # The private test split is evaluator-side only: this test brings its own seed file.
    monkeypatch.setenv(PRIVATE_SEEDS_ENV, str(write_private_test_seeds(tmp_path / "private.json", generate_private_test_seeds())))

    val_seeds = get_eval_seeds(track="standard", split="val")
    test_seeds = get_eval_seeds(track="standard", split="test")
    thermal_seeds = get_eval_seeds(track="thermal")

    assert len(val_seeds) == 20
    assert len(test_seeds) == 30
    assert len(thermal_seeds) == 12
    assert MAX_MEAN_WIND_MPS == 3.0
    assert max(s.mean_speed_mps for s in val_seeds) == MAX_MEAN_WIND_MPS
    assert max(s.mean_speed_mps for s in test_seeds + thermal_seeds) <= MAX_MEAN_WIND_MPS
    assert max(w.mean_speed_mps for w in DEV_WIND_PROFILES.values()) <= MAX_MEAN_WIND_MPS
    with pytest.raises(ValueError, match="Unknown track"):
        get_eval_seeds(track="storm")
    assert set(s.seed for s in val_seeds).isdisjoint(set(s.seed for s in test_seeds))
    assert set(s.seed_id for s in val_seeds).isdisjoint(set(s.seed_id for s in test_seeds))

    # Thermal wind field produces strong localized vertical updrafts (positive w) and compensating sink
    th_wf = thermal_seeds[0].to_wind_field()
    grid_x = np.linspace(5.0, 95.0, 45)
    grid_y = np.linspace(-25.0, 25.0, 25)
    xx, yy = np.meshgrid(grid_x, grid_y)
    pts = np.stack([xx.ravel(), yy.ravel(), np.full(xx.size, 8.0)], axis=1)
    w_z = th_wf.sample(pts, t=0.0)[:, 2]
    assert float(np.max(w_z)) > 1.2
    assert float(np.min(w_z)) < -0.2


def test_phase3_sample_efficient_mode_and_noisy_sensors(tmp_path: Path) -> None:
    """`sample_efficient` defaults to 5 flights; `noisy_sensors` blanks alpha/beta and perturbs IMU/GPS/pitot."""
    ws = provision_workspace(
        tmp_path / "ws_noisy",
        mode="sample_efficient",
        track="thermal",
        noisy_sensors=True,
        ledger_dir=tmp_path / "ledgers",
    )
    assert ws.flight_budget == 5
    # Still zero eval leakage in README/prompt
    combined = (ws.readme_path.read_text(encoding="utf-8") + "\n" + ws.prompt_text).lower()
    for forbidden in ("gliderbench", "held-out", "benchmark", "eval seed"):
        assert forbidden not in combined

    out_dir = tmp_path / "noisy_run"
    runner = CliRunner()
    res = runner.invoke(
        soarsim_app,
        ["fly", str(ws.design_path), "--wind", "thermal", "--out", str(out_dir)],
        env=ws.env_vars(),
    )
    assert res.exit_code == 0, res.output

    with (out_dir / "telemetry.csv").open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) > 10
    # Direct alpha_deg / beta_deg must be blank in noisy-sensor mode
    assert all(r["alpha_deg"] == "" and r["beta_deg"] == "" for r in rows)
    # Sensor noise should perturb z away from exact constant 1.800000 at t=0
    assert abs(float(rows[0]["z"]) - 1.8) > 1e-4 or abs(float(rows[0]["x"])) > 1e-4


def test_phase4_ghost_race_and_dashboard_generation(tmp_path: Path) -> None:
    """3D Ghost Race HTML and Interactive Leaderboard Dashboard generate valid payloads."""
    from gliderbench.dashboard import _diagnose_failure_modes
    from soarsim.ghost_race import generate_ghost_race_html

    out_race = tmp_path / "race.html"
    generate_ghost_race_html(
        [
            ("classic_balsa", Path("examples/classic_balsa.yaml")),
            ("canard", Path("examples/canard.yaml")),
        ],
        get_wind_profile("crosswind"),
        out_race,
        wind_label="crosswind",
    )
    assert out_race.exists()
    html_text = out_race.read_text(encoding="utf-8")
    m = re.search(r'<script id="race-data" type="application/json">(.*?)</script>', html_text, flags=re.DOTALL)
    assert m is not None
    payload = json.loads(m.group(1))
    assert len(payload["racers"]) == 2
    assert all(len(r["frames"]) > 5 for r in payload["racers"])

    tags = _diagnose_failure_modes(
        {"submitted": False},
        {"valid": True, "structural_failure_rate": 0.1, "rms_lateral_drift_m": 16.0, "seed_results": [{"x_land_m": -5.0}]},
        {"calm"},
    )
    assert set(tags) >= {"spar-snap", "calm-only-overfit", "weathercock-drift", "no-submit", "headwind-blowback"}
