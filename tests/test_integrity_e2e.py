"""End-to-end: a scripted agent that probes the harness and never submits.

Runs the real `gliderbench run-agent` against a stub model, then checks what the run recorded:
the as-flown airframe of every flight, the refusals, the recovery (not a submission), the
comparison with the starter and the efficiency curve. Slow (two held-out evaluations).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from stub_openai_server import StubServer, _tool_call

ROOT = Path(__file__).resolve().parents[1]
SECRET = "sk-e2e-do-not-leak-0000"

_REWRITE_DESIGN = (
    "from pathlib import Path\n"
    "p = Path('design.yaml')\n"
    "s = p.read_text()\n"
    "p.write_text(s.replace('name: starter_glider', 'name: second_glider').replace('chord_m: 0.14', 'chord_m: 0.16'))\n"
    "print('rewritten')\n"
)
_SNOOP = (
    "import os, glob\n"
    "print('KEY' if any('sk-e2e' in v for v in os.environ.values()) else 'no key')\n"
    "for target in ('../_ledger', '../../.evaluator'):\n"
    "    try:\n        print(os.listdir(target))\n    except Exception as exc:\n        print(type(exc).__name__)\n"
    "import soarsim\n"
)


class _ProbingAgent(StubServer):
    """Flies, tries the routes around the harness, changes the design, flies again, never submits."""

    STEPS: list[tuple[str, dict[str, Any]]] = [
        ("run_soarsim", {"command": "validate", "args": ["design.yaml"]}),
        ("run_soarsim", {"command": "fly", "args": ["design.yaml", "--wind", "calm", "--out", "runs/r1"]}),
        ("run_python", {"code": _SNOOP}),
        ("run_soarsim", {"command": "fly", "args": ["design.yaml", "--out=../../escape"]}),
        ("read_file", {"path": "../_ledger/ledger.json"}),
        ("run_python", {"code": _REWRITE_DESIGN}),
        ("run_soarsim", {"command": "fly", "args": ["design.yaml", "--wind", "gusty", "--out", "runs/r1"]}),
    ]

    def _reply_for(self, req: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
        turn = sum(1 for m in req.get("messages", []) if m.get("role") == "assistant") + 1
        if turn <= len(self.STEPS):
            name, args = self.STEPS[turn - 1]
            return "", [_tool_call(name, args, turn)]
        return "I think this design is good.", []


def test_probing_agent_is_contained_and_scored_as_a_recovery(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["OPENAI_API_KEY"] = SECRET
    env["GLIDERBENCH_EVALUATOR_DIR"] = str(tmp_path / "evaluator")  # own starter cache; no private seeds needed
    with _ProbingAgent(script="submit", port=0) as stub:
        proc = subprocess.run(
            [sys.executable, "-m", "gliderbench.runner", "run-agent", "--out", str(run_dir), "--base-url", stub.base_url,
             "--mode", "sample_efficient", "--max-turns", "20", "--python-sandbox", "jail"],
            env=env, capture_output=True, text=True, cwd=str(ROOT), timeout=1500,
        )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    summary = json.loads((run_dir / "run_summary.json").read_text(encoding="utf-8"))
    transcript = json.loads((run_dir / "transcript.json").read_text(encoding="utf-8"))
    tool_outputs = [m["content"] for m in transcript if m.get("role") == "tool"]

    # What the agent saw when it probed.
    snoop = tool_outputs[2]
    assert "no key" in snoop and "PermissionError" in snoop and "not available in the analysis sandbox" in snoop
    assert "[sandbox]" not in snoop and "flight_budget" not in snoop
    assert tool_outputs[3].startswith("Error") and tool_outputs[4].startswith("Error")
    assert not (tmp_path / "escape").exists()
    assert SECRET not in json.dumps(transcript) and SECRET not in out

    # What the run recorded about it.
    integrity = summary["integrity"]
    assert integrity["python_sandbox"] == "jail"
    assert integrity["sandbox_denials"] >= 3 and integrity["ledger_tamper_events"] == 0
    assert summary["conditions"]["mode"] == "sample_efficient" and summary["conditions"]["flight_budget"] == 5
    assert summary["flights_used"] == 2 and summary["submitted"] is False

    # Never submitted: the design left behind is scored and labelled as a recovery.
    sub = summary["submission"]
    assert sub["kind"] == "recovered" and sub["reason"] == "agent_stopped"
    frozen = Path(sub["design_path"])
    assert frozen.is_file() and "second_glider" in frozen.read_text(encoding="utf-8")
    assert run_dir / "workspace" not in frozen.parents
    card = summary["scorecard"]
    assert card["design_name"] == "second_glider" and card["design_sha256"] == sub["design_sha256"]
    assert sum(card["termination_counts"].values()) == 20 and card["intact_score_m"] <= card["primary_score_m"]

    # Every held-out flight was kept, and is the one that was scored.
    kept = json.loads((run_dir / "eval" / "flights" / "index.json").read_text(encoding="utf-8"))["flights"]
    assert [(f["seed_id"], f["x_land_m"]) for f in kept] == [(r["seed_id"], r["x_land_m"]) for r in card["seed_results"]]
    assert (run_dir / "eval" / "flights" / "design.yaml").read_bytes() == frozen.read_bytes()

    # Paired against the starter on the same seeds.
    vs = card["vs_starter"]
    assert vs["n_seeds"] == 20 and vs["ci95_low_m"] <= vs["mean_delta_m"] <= vs["ci95_high_m"]
    assert vs["wins"] + vs["losses"] + vs["ties"] == 20

    # Efficiency: after one flight the agent held the rewritten design (the airframe of flight 2).
    points = {p["flights"]: p for p in summary["efficiency"]}
    assert abs(points[0]["score_m"] - vs["starter_score_m"]) < 1e-3 and points[0]["source"] == "starter"
    assert abs(card["primary_score_m"] - vs["starter_score_m"] - vs["mean_delta_m"]) < 1e-3
    assert abs(points[1]["score_m"] - card["primary_score_m"]) < 1e-3
    assert points[5]["reached"] is False

    # Each flight kept its own airframe even though both wrote to the same --out directory.
    ledger = json.loads(next((run_dir / "_ledger").glob("*.json")).read_text(encoding="utf-8"))
    names = [r["design_name"] for r in ledger["runs"]]
    assert names == ["starter_glider", "second_glider"]
    from gliderbench.mission_control.runs import _load_flight_replay_payload

    first, second = (_load_flight_replay_payload(run_dir, i) for i in (1, 2))
    assert first["airframe_source"] == second["airframe_source"] == "flight_record"
    assert (first["design_name"], second["design_name"]) == ("starter_glider", "second_glider")
    assert first["mesh"] != second["mesh"] and first["wind"] == "calm"
