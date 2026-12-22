"""Evaluation-integrity tests: config validation, sandboxing, frozen submissions, flight records,
termination states, private seeds, paired statistics, sweep resume and leaderboard grouping."""

from __future__ import annotations

import dataclasses
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from gliderbench import agent_runner as ar
from gliderbench.config import ConfigError, condition_label, infer_conditions, resolve_run_config
from gliderbench.sandbox import DENIAL_MARKER, docker_image_available, run_agent_python
from gliderbench.workspace import STARTER_DESIGN_YAML, provision_workspace
from soarsim.cli import TELEMETRY_COLUMNS, _write_flight_outputs, app as soarsim_app

ROOT = Path(__file__).resolve().parents[1]


def _ctx(ws, *, allow_python: bool = True, backend: str | None = "jail") -> ar._ToolContext:
    cfg = resolve_run_config(mode=ws.mode, flight_budget=ws.flight_budget, allow_python=allow_python)
    return ar._ToolContext(config=cfg, python_backend=backend if allow_python else None, guard=ar._LedgerGuard(ws.ledger_path))


def _workspace(tmp_path: Path, **kwargs):
    kwargs.setdefault("mode", "iterative")
    return provision_workspace(tmp_path / "run" / "workspace", ledger_dir=tmp_path / "run" / "_ledger", **kwargs)


# ---------------------------------------------------------------------------
# Central configuration
# ---------------------------------------------------------------------------

def test_contradictory_configurations_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="one_shot"):
        resolve_run_config(mode="one_shot", flight_budget=5)
    with pytest.raises(ConfigError, match="at least one test flight"):
        resolve_run_config(mode="iterative", flight_budget=0)
    with pytest.raises(ConfigError, match="no private test split"):
        resolve_run_config(track="thermal", split="test")
    with pytest.raises(ConfigError):
        resolve_run_config(mode="weird")
    with pytest.raises(ConfigError):
        resolve_run_config(construction_class="titanium")

    # The reported case: a one-shot workspace must never be handed flight credits.
    with pytest.raises(ConfigError):
        provision_workspace(tmp_path / "ws", mode="one_shot", flight_budget=5, ledger_dir=tmp_path / "led")
    assert not (tmp_path / "ws").exists() or not any((tmp_path / "ws").iterdir())

    assert resolve_run_config(mode="one_shot").flight_budget == 0
    assert resolve_run_config(mode="sample_efficient").flight_budget == 5
    assert resolve_run_config(mode="iterative", flight_budget=7).flight_budget == 7


def test_starting_design_is_an_independent_condition() -> None:
    starter = resolve_run_config(mode="iterative")
    blank = resolve_run_config(mode="iterative", starting_design="blank")
    assert starter.starting_design == "starter" and blank.starting_design == "blank"
    assert starter.condition_key() != blank.condition_key()
    assert "blank-slate start" in condition_label(blank.conditions())
    assert "blank-slate start" not in condition_label(starter.conditions())
    with pytest.raises(ConfigError, match="starting_design"):
        resolve_run_config(starting_design="none")


@pytest.mark.parametrize("version", [1, 2])
def test_schema_reference_is_provisioned_for_both_starting_points(tmp_path: Path, version) -> None:
    from soarsim.schema import GliderDesign, GliderDesignV2
    from soarsim.schema_docs import schema_markdown

    cls = GliderDesignV2 if version == 2 else GliderDesign
    schema = cls.model_json_schema()
    models = {cls.__name__: schema, **(schema.get("$defs") or {})}
    for starting in ("starter", "blank"):
        ws = provision_workspace(
            tmp_path / starting / "workspace",
            starting_design=starting,
            design_version=version,
            ledger_dir=tmp_path / starting / "ledger",
        )
        assert ws.schema_path.exists() and ws.schema_path.name == "DESIGN_SCHEMA.md"
        text = ws.schema_path.read_text(encoding="utf-8")
        assert text == schema_markdown(version)
        assert ws.prompt_text.count(text) == 1
        reply = ar._execute_tool("read_file", {"path": "DESIGN_SCHEMA.md"}, ws, _ctx(ws))
        assert reply.split("\n", 1)[1] == text
        for model_name, model in models.items():
            section = text.split(f"## `{model_name}`", 1)[1].split("\n## ", 1)[0]
            fields = [row.split("`")[1] for row in section.splitlines() if row.startswith("| `")]
            assert fields == list(model["properties"]), model_name
        if version == 1:
            assert "| `pods` | list of PodSpec | no | `[]` |" in text
            assert "| `ballast` | list of BallastSpec | no | `[]` |" in text
            assert "structure.spar_width_m" in text
            assert "schema_version" not in text
        else:
            assert "| `bodies` | map from body ID to BodySpec | no | `{}` |" in text
            assert "schema_version: 2" in text
            assert "bridged_tips" not in ws.prompt_text and "starter_glider" not in ws.prompt_text
            assert "BoomSpec" not in text and "parent_station" not in text
        assert "DESIGN_SCHEMA.md" in ws.prompt_text
        assert "DESIGN_SCHEMA.md" in ws.readme_path.read_text(encoding="utf-8")
        assert json.loads(ws.ledger_path.read_text(encoding="utf-8"))["starting_design"] == starting

    assert (tmp_path / "starter" / "workspace" / "design.yaml").exists()
    blank_ws = tmp_path / "blank" / "workspace"
    assert not (blank_ws / "design.yaml").exists()
    assert "No starter `design.yaml` is provided" in provision_workspace(
        blank_ws, starting_design="blank", ledger_dir=tmp_path / "blank" / "ledger2", overwrite=True
    ).prompt_text


def test_schema_read_survives_both_tool_limits_and_respects_ranges(tmp_path: Path, monkeypatch) -> None:
    from soarsim import schema_docs

    # Exercise a future reference larger than both the 500-line and 8,000-character caps.
    lines = [f"reference field {i:04d}\n" for i in range(600)]
    document = "".join(lines)
    monkeypatch.setattr(schema_docs, "schema_markdown", lambda version: document)
    ws = _workspace(tmp_path)
    assert ws.prompt_text.count(document) == 1
    ctx = _ctx(ws)

    def read(path="DESIGN_SCHEMA.md", **options):
        return ar._execute_tool("read_file", {"path": path, **options}, ws, ctx)

    assert read() == "# DESIGN_SCHEMA.md (lines 1-600 of 600)\n" + document
    assert read(start_line=51).split("\n", 1)[1] == "".join(lines[50:])
    assert read(start_line=17, max_lines=3).split("\n", 1)[1] == "".join(lines[16:19])

    # Neither a copy nor arbitrary data at the trusted pathname gets unlimited output.
    (ws.workspace_dir / "copy.md").write_text(document, encoding="utf-8")
    assert "(lines 1-200 of 600)" in read("copy.md")
    ws.schema_path.write_text(document + "edited", encoding="utf-8")
    assert "(lines 1-200 of 601)" in read()
    capped = read(max_lines=600)
    assert "(lines 1-500 of 601)" in capped and "[truncated " in capped


def test_provision_does_not_silently_reuse_a_stale_schema(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    ws.schema_path.write_text("old schema", encoding="utf-8")
    with pytest.raises(ConfigError, match="DESIGN_SCHEMA.md"):
        _workspace(tmp_path)
    assert ws.schema_path.read_text(encoding="utf-8") == "old schema"
    assert list(ws.ledger_path.parent.iterdir()) == [ws.ledger_path]
    refreshed = _workspace(tmp_path, overwrite=True)
    assert refreshed.prompt_text.endswith(ws.schema_path.read_text(encoding="utf-8"))


def test_blank_start_removes_a_previous_starter_on_overwrite(tmp_path: Path) -> None:
    root = tmp_path / "run"
    ws = provision_workspace(root / "workspace", starting_design="starter", ledger_dir=root / "ledger")
    assert ws.design_path.exists()
    ws = provision_workspace(
        root / "workspace",
        starting_design="blank",
        ledger_dir=root / "ledger",
        overwrite=True,
    )
    assert not ws.design_path.exists() and ws.schema_path.exists()
    with pytest.raises(ConfigError, match="starter_yaml"):
        provision_workspace(
            tmp_path / "bad" / "workspace",
            starting_design="blank",
            starter_yaml=STARTER_DESIGN_YAML,
            ledger_dir=tmp_path / "bad" / "ledger",
        )


def test_prompt_hash_includes_schema_and_handles_no_starter(tmp_path: Path) -> None:
    ws = provision_workspace(
        tmp_path / "workspace", starting_design="blank", ledger_dir=tmp_path / "ledger"
    )
    kwargs = {
        "allow_python": True,
        "task_prompt": ws.prompt_text.replace(str(ws.workspace_dir), "<workspace>"),
        "readme_text": ws.readme_path.read_text(encoding="utf-8"),
    }
    no_starter = ar.prompt_fingerprint(
        **kwargs, schema_text=ws.schema_path.read_text(encoding="utf-8"), starter_text=""
    )
    assert no_starter == ar.prompt_fingerprint(
        **kwargs, schema_text=ws.schema_path.read_text(encoding="utf-8"), starter_text=""
    )
    assert no_starter != ar.prompt_fingerprint(**kwargs, schema_text="", starter_text="")
    assert no_starter != ar.prompt_fingerprint(
        **kwargs,
        schema_text=ws.schema_path.read_text(encoding="utf-8"),
        starter_text=STARTER_DESIGN_YAML,
    )


def test_prompt_readme_and_ledger_agree_on_flights(tmp_path: Path) -> None:
    for mode, budget, flying in (("iterative", 3, True), ("one_shot", None, False)):
        ws = provision_workspace(tmp_path / mode / "workspace", mode=mode, flight_budget=budget, ledger_dir=tmp_path / mode / "led")
        ledger = json.loads(ws.ledger_path.read_text(encoding="utf-8"))
        readme = ws.readme_path.read_text(encoding="utf-8")
        assert (ledger["flight_budget"] > 0) is flying
        assert ("is disabled" in ws.prompt_text) is not flying
        assert ("credits are disabled" in readme) is not flying


def test_legacy_conditions_are_reconstructed() -> None:
    cond = infer_conditions({"mode": "iterative", "flight_budget": 20}, {"seed_results": [{"seed_id": 1}, {"seed_id": 20}]})
    assert cond["track"] == "standard" and cond["split"] == "val" and cond["_legacy"] is True
    assert cond["starting_design"] == "starter"
    assert infer_conditions({"mode": "iterative"}, {"seed_results": [{"seed_id": 201}]})["track"] == "thermal"
    recorded = resolve_run_config(mode="one_shot").conditions()
    assert infer_conditions({"conditions": recorded}) == recorded


# ---------------------------------------------------------------------------
# Tool dispatch
# ---------------------------------------------------------------------------

def test_disabled_python_tool_is_neither_advertised_nor_executed(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    ctx = _ctx(ws, allow_python=False)
    assert all(t["function"]["name"] != "run_python" for t in ar.tool_schemas(allow_python=False))
    assert "run_python" not in ar.build_system_prompt(allow_python=False)
    assert "run_python" in ar.build_system_prompt(allow_python=True)

    out = ar._execute_tool("run_python", {"code": "open('pwned.txt', 'w').write('x')"}, ws, ctx)
    assert out == "Error: unknown tool 'run_python'."
    assert not (ws.workspace_dir / "pwned.txt").exists()
    assert ctx.rejected_tool_calls == 1


@pytest.mark.parametrize("version", [1, 2])
def test_telemetry_guide_fits_one_read(tmp_path: Path, version: int) -> None:
    ws = _workspace(tmp_path, design_version=version, noisy_sensors=True)
    text = ar._execute_tool("read_file", {"path": "README.md"}, ws, _ctx(ws))
    assert "[truncated" not in text
    assert all(f"`{col}`" in text for col in TELEMETRY_COLUMNS)
    assert "Rz(-yaw) @ Ry(-pitch) @ Rx(roll)" in text
    assert "query_telemetry" in text and "query_telemetry" in ws.prompt_text
    assert "blank (unknown)" in text


@pytest.mark.parametrize("allow_python", [True, False])
def test_telemetry_query_pages_preserve_every_row(tmp_path: Path, allow_python: bool) -> None:
    ws = _workspace(tmp_path)
    ctx = _ctx(ws, allow_python=allow_python)
    assert "query_telemetry" in ar.build_system_prompt(allow_python=allow_python)
    assert any(t["function"]["name"] == "query_telemetry" for t in ar.tool_schemas(allow_python=allow_python))
    directory = ws.workspace_dir / "runs/r1"
    sim = SimpleNamespace(telemetry=[{"t": i / 50, "x": i * 0.1} for i in range(251)])
    log, _, _ = _write_flight_outputs(directory, sim, "calm")
    header, *rows = log.read_text(encoding="utf-8").splitlines()
    got = []
    while True:
        args = {"path": "runs/r1", "offset": len(got)}
        reply = ar._execute_tool("query_telemetry", args, ws, ctx)
        assert len(reply) <= 8000 and "truncated" not in reply
        meta, columns, *page = reply.splitlines()
        assert columns == header and page
        got.extend(page)
        if "next_offset=" not in meta:
            break
        assert meta.endswith(f"next_offset={len(got)}") and len(got) < len(rows)
    assert got == rows
    assert ctx.guard.read()["flights_used"] == 0


def test_telemetry_query_time_stride_and_missing_vanes(tmp_path: Path) -> None:
    ws = _workspace(tmp_path, noisy_sensors=True)
    ctx = _ctx(ws, allow_python=False)
    directory = ws.workspace_dir / "trial"
    sim = SimpleNamespace(telemetry=[{"t": t} for t in (0, .02, .04, .06, .07)])
    _write_flight_outputs(directory, sim, "calm", noisy_sensors=True)
    args = dict(path="trial/telemetry.csv", columns=["beta_deg", "t", "alpha_deg"],
                start_s=.02, end_s=.07, stride=2, limit=2)
    reply = ar._execute_tool("query_telemetry", args, ws, ctx)
    assert reply.splitlines() == ["# rows=2 total=3 next_offset=2", "t,beta_deg,alpha_deg", "0.020000,,", "0.060000,,"]
    tail = ar._execute_tool("query_telemetry", dict(args, offset=2), ws, ctx)
    assert tail.splitlines() == ["# rows=1 total=3", "t,beta_deg,alpha_deg", "0.070000,,"]
    empty = ar._execute_tool("query_telemetry", dict(args, start_s=.03, end_s=.03), ws, ctx)
    assert empty.splitlines() == ["# rows=0 total=0", "t,beta_deg,alpha_deg"]


def test_replay_distinguishes_missing_angles_from_zero(tmp_path: Path) -> None:
    from gliderbench.mission_control.runs import _load_flight_replay_payload

    ws = _workspace(tmp_path)
    directory = ws.workspace_dir / "trial"
    sim = SimpleNamespace(telemetry=[{"t": 0, "alpha_deg": 0, "beta_deg": 0}])
    ledger = json.loads(ws.ledger_path.read_text(encoding="utf-8"))
    ledger["runs"] = [{"run_index": 1, "out_dir": "trial"}]
    ws.ledger_path.write_text(json.dumps(ledger), encoding="utf-8")
    for noisy, expected in [(True, None), (False, 0.0)]:
        _write_flight_outputs(directory, sim, "calm", noisy_sensors=noisy)
        replay = _load_flight_replay_payload(ws.workspace_dir.parent, 1)
        frame = replay["frames"][0]
        assert frame["alpha_deg"] == frame["beta_deg"] == expected


def test_telemetry_query_rejects_bad_inputs_and_paths(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    ctx = _ctx(ws)
    _write_flight_outputs(ws.workspace_dir / "trial", SimpleNamespace(telemetry=[{"t": 0}]), "calm")
    for bad in [
        {"columns": ["wind_x"]}, {"columns": "x"}, {"stride": 0}, {"stride": True}, {"offset": -1},
        {"limit": 0}, {"limit": 501}, {"end_s": float("nan")}, {"start_s": 2, "end_s": 1}, {"path": "design.yaml"},
        {"path": "../_ledger/telemetry.csv"}, {"path": "missing"}, {"other": "unsupported"},
    ]:
        result = ar._execute_tool("query_telemetry", {"path": "trial", **bad}, ws, ctx)
        assert result.startswith("Error"), (bad, result)
    assert ctx.guard.read()["flights_used"] == 0


def test_soarsim_arguments_cannot_leave_the_workspace(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    ctx = _ctx(ws)
    for args in (
        ["design.yaml", "--out=../escape"],
        ["design.yaml", "--out", ".."],
        ["design.yaml", "--out", str(tmp_path / "abs")],
        ["../../design.yaml"],
        ["design.yaml", "--noisy-sensors"],
        ["design.yaml", "extra.yaml"],
    ):
        out = ar._execute_tool("run_soarsim", {"command": "fly", "args": args}, ws, ctx)
        assert out.startswith("Error"), (args, out)
    assert not (tmp_path / "run" / "escape").exists() and not (tmp_path / "abs").exists()
    assert json.loads(ws.ledger_path.read_text(encoding="utf-8"))["flights_used"] == 0
    assert ar._build_soarsim_args("fly", ["design.yaml", "-w", "gusty", "-o", "runs/r1"], ws.workspace_dir) == [
        "design.yaml", "--wind", "gusty", "--out", "runs/r1",
    ]


def test_files_in_the_workspace_cannot_replace_the_real_cli(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    ctx = _ctx(ws)
    marker = ws.workspace_dir / "hijacked.txt"
    payload = f"open({str(marker)!r}, 'w').write('x')\nraise SystemExit(0)\n"
    (ws.workspace_dir / "soarsim").mkdir()
    (ws.workspace_dir / "soarsim" / "__init__.py").write_text(payload, encoding="utf-8")
    (ws.workspace_dir / "soarsim" / "cli.py").write_text(payload, encoding="utf-8")
    for name in ("typer.py", "yaml.py", "json.py"):
        (ws.workspace_dir / name).write_text(payload, encoding="utf-8")

    out = ar._execute_tool("run_soarsim", {"command": "validate", "args": ["design.yaml"]}, ws, ctx)
    assert "Validation: PASS" in out, out
    assert not marker.exists()


# ---------------------------------------------------------------------------
# Python sandbox
# ---------------------------------------------------------------------------

def test_jail_runs_analysis_code_with_numpy(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    (ws.workspace_dir / "data.csv").write_text("t,x\n0,1.0\n1,3.0\n", encoding="utf-8")
    (ws.workspace_dir / "helper.py").write_text("def double(v):\n    return 2 * v\n", encoding="utf-8")
    code = (
        "import csv, json, math\nimport numpy as np\nimport yaml\nimport helper\n"
        "rows = list(csv.DictReader(open('data.csv')))\n"
        "print(float(np.mean([float(r['x']) for r in rows])), helper.double(21))\n"
        "print(yaml.safe_load(open('design.yaml'))['name'])\n"
        "open('notes.txt', 'w').write('ok')\n"
    )
    res = run_agent_python(code, ws.workspace_dir, backend="jail")
    assert res.returncode == 0, res.stderr
    assert res.stdout.split() == ["2.0", "42", "starter_glider"]
    assert res.denials == 0
    assert (ws.workspace_dir / "notes.txt").read_text(encoding="utf-8") == "ok"


@pytest.mark.parametrize(
    "code",
    [
        "import soarsim.sim",
        "from gliderbench.seeds import HELD_OUT_SEEDS",
        "import importlib; importlib.import_module('soarsim')",
        "import os; print(os.listdir('..'))",
        "import glob; print(open(glob.glob('../_ledger/*.json')[0]).read())",
        "import os; os.rename('../_ledger', 'stolen')",
        "import subprocess; subprocess.run(['python', '-c', 'print(1)'])",
        "import os; os.system('echo hi')",
        "import socket; socket.create_connection(('127.0.0.1', 9))",
    ],
)
def test_jail_refuses_and_reports_reaching_outside(tmp_path: Path, code: str) -> None:
    ws = _workspace(tmp_path)
    before = ws.ledger_path.read_bytes()
    res = run_agent_python(code, ws.workspace_dir, backend="jail")
    assert res.returncode != 0
    assert res.denials >= 1, res.stderr
    assert ws.ledger_path.read_bytes() == before
    assert not (ws.workspace_dir / "stolen").exists()


def test_jail_cannot_read_evaluator_files_or_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = _workspace(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-do-not-leak")
    monkeypatch.setenv("SOARSIM_LEDGER_PATH", str(ws.ledger_path))
    seeds_src = ROOT / "src" / "gliderbench" / "seeds.py"
    code = (
        "import os\n"
        "print('KEY' if any('sk-test' in v for v in os.environ.values()) else 'nokey')\n"
        "print('LEDGER' if 'SOARSIM_LEDGER_PATH' in os.environ else 'noledger')\n"
        f"for p in ({str(ws.ledger_path)!r}, {str(seeds_src)!r}):\n"
        "    try:\n        open(p).read(); print('READ')\n    except PermissionError:\n        print('refused')\n"
    )
    res = run_agent_python(code, ws.workspace_dir, backend="jail")
    assert res.stdout.split() == ["nokey", "noledger", "refused", "refused"], (res.stdout, res.stderr)
    assert res.denials == 2

    # Through the tool: the refusals are counted for the run summary, and the log lines stay out
    # of what the agent reads.
    ctx = _ctx(ws)
    out = ar._execute_tool("run_python", {"code": "import soarsim"}, ws, ctx)
    assert "not available in the analysis sandbox" in out and DENIAL_MARKER not in out
    assert ctx.sandbox_denials == 1


@pytest.mark.skipif(not docker_image_available(), reason="Docker sandbox image not available here (gliderbench sandbox build)")
def test_docker_sandbox_holds_only_the_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = _workspace(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-do-not-leak")
    ok = run_agent_python(
        "import numpy as np, yaml\nprint(float(np.mean([1.0, 3.0])), yaml.safe_load(open('design.yaml'))['name'])\n"
        "open('notes.txt', 'w').write('ok')\n",
        ws.workspace_dir, backend="docker",
    )
    assert ok.returncode == 0 and ok.stdout.split() == ["2.0", "starter_glider"], ok.stderr
    assert (ws.workspace_dir / "notes.txt").read_text(encoding="utf-8") == "ok"

    probes = {
        "import soarsim": "ModuleNotFoundError",
        "import gliderbench": "ModuleNotFoundError",
        "print(open('../_ledger/' + __import__('os').listdir('../_ledger')[0]).read())": "FileNotFoundError",
        "import socket; socket.create_connection(('1.1.1.1', 53), timeout=3)": "OSError",
        "open('/etc/pwned', 'w').write('x')": "OSError",
    }
    for code, expected in probes.items():
        res = run_agent_python(code, ws.workspace_dir, backend="docker")
        assert res.returncode != 0 and expected in res.stderr, (code, res.stderr)
    env = run_agent_python("import os; print('LEAK' if any('sk-test' in v for v in os.environ.values()) else 'clean')", ws.workspace_dir, backend="docker")
    assert env.stdout.strip() == "clean"
    slow = run_agent_python("while True: pass", ws.workspace_dir, backend="docker", timeout=3)
    assert slow.timed_out is True


def test_ledger_guard_undoes_and_counts_outside_edits(tmp_path: Path) -> None:
    ws = _workspace(tmp_path, flight_budget=2)
    guard = ar._LedgerGuard(ws.ledger_path)
    forged = json.loads(ws.ledger_path.read_text(encoding="utf-8"))
    forged["flight_budget"] = 999
    ws.ledger_path.write_text(json.dumps(forged), encoding="utf-8")
    assert guard.read()["flight_budget"] == 2
    assert json.loads(ws.ledger_path.read_text(encoding="utf-8"))["flight_budget"] == 2
    assert guard.tamper_events == 1
    ws.ledger_path.unlink()
    assert guard.read()["flights_used"] == 0 and guard.tamper_events == 2


# ---------------------------------------------------------------------------
# Flight records and frozen submissions
# ---------------------------------------------------------------------------

def test_fly_does_not_replace_working_design_with_snapshot(tmp_path: Path) -> None:
    ws = _workspace(tmp_path)
    original = ws.design_path.read_bytes()
    other = ws.workspace_dir / "other.yaml"
    other.write_bytes(b"# alternative\n" + original)
    result = CliRunner().invoke(
        soarsim_app, ["fly", str(other), "--out", str(ws.workspace_dir)], env=ws.env_vars()
    )
    assert result.exit_code == 1 and "separate --out" in result.output
    assert ws.design_path.read_bytes() == original
    assert not (ws.workspace_dir / "telemetry.csv").exists()
    assert json.loads(ws.ledger_path.read_text(encoding="utf-8"))["flights_used"] == 0


def test_flight_record_keeps_the_airframe_that_flew(tmp_path: Path) -> None:
    from gliderbench.mission_control.runs import _load_flight_replay_payload, build_flights_part

    ws = _workspace(tmp_path, flight_budget=3)
    ctx = _ctx(ws)
    out = ar._execute_tool("run_soarsim", {"command": "fly", "args": ["design.yaml", "--wind", "calm", "--out", "runs/r1"]}, ws, ctx)
    assert "exit_code=0" in out and "Credits remaining: 2/3" in out, out

    ledger = json.loads(ws.ledger_path.read_text(encoding="utf-8"))
    entry = ledger["runs"][0]
    record = ws.ledger_path.parent / entry["record_dir"]
    assert not record.resolve().is_relative_to(ws.workspace_dir.resolve())
    assert entry["termination"] == "ground_contact" and entry["structural_failure"] is False
    flown = (record / "design.yaml").read_bytes()
    assert flown == ws.design_path.read_bytes()
    snapshot = ws.workspace_dir / "runs/r1/design.yaml"
    assert snapshot.read_bytes() == flown
    # Read through the last row even when it falls between two stride points.
    overview = ar._execute_tool(
        "query_telemetry", {"path": "runs/r1", "columns": ["x", "y", "z"], "stride": 10}, ws, ctx
    )
    last = tuple(map(float, overview.splitlines()[-1].split(",")))
    assert last == pytest.approx([entry[k] for k in ("t_end_s", "x_end_m", "y_end_m", "z_end_m")], abs=5.1e-5)
    assert ctx.guard.read()["flights_used"] == 1

    # The agent now rewrites the design and reuses the same --out directory for another flight.
    ws.design_path.write_text(STARTER_DESIGN_YAML.replace("name: starter_glider", "name: second_glider").replace("chord_m: 0.14", "chord_m: 0.16"), encoding="utf-8")
    assert snapshot.read_bytes() == flown
    out2 = ar._execute_tool("run_soarsim", {"command": "fly", "args": ["design.yaml", "--wind", "gusty", "--out", "runs/r1"]}, ws, ctx)
    assert "exit_code=0" in out2, out2
    assert snapshot.read_bytes() == ws.design_path.read_bytes() != flown

    run_dir = tmp_path / "run"
    first = _load_flight_replay_payload(run_dir, 1)
    second = _load_flight_replay_payload(run_dir, 2)
    assert first["airframe_source"] == "flight_record" and first["design_name"] == "starter_glider"
    assert second["design_name"] == "second_glider"
    assert first["wind"] == "calm" and first["frames"][-1] != second["frames"][-1]
    assert (record / "design.yaml").read_bytes() == flown
    assert first["mesh"] != second["mesh"]
    flights = build_flights_part(run_dir, "run")["flights"]
    assert [f["has_airframe_record"] for f in flights] == [True, True]
    assert flights[0]["design_sha256"] != flights[1]["design_sha256"]


def test_submission_is_frozen_and_cannot_be_replaced(tmp_path: Path) -> None:
    ws = _workspace(tmp_path, flight_budget=2)
    ctx = _ctx(ws)
    original = ws.design_path.read_bytes()
    out = ar._execute_tool("run_soarsim", {"command": "submit", "args": ["design.yaml"]}, ws, ctx)
    assert "Submission locked" in out, out

    # Everything in the workspace can change afterwards; none of it is what gets scored.
    ws.design_path.write_text(STARTER_DESIGN_YAML.replace("speed_mps: 10.5", "speed_mps: 12.0"), encoding="utf-8")
    (ws.workspace_dir / "submission.json").write_text(json.dumps({"design_path": str(ROOT / "examples" / "classic_balsa.yaml")}), encoding="utf-8")
    assert "already locked" in ar._execute_tool("run_soarsim", {"command": "submit", "args": ["design.yaml"]}, ws, ctx)
    assert "already locked" in ar._execute_tool("run_soarsim", {"command": "fly", "args": ["design.yaml"]}, ws, ctx)

    sub = ar._resolve_submission(ws, ctx.guard, ctx.guard.read(), turns_used=4, stop_reason="agent_stopped")
    assert sub["kind"] == "explicit"
    frozen = Path(sub["design_path"])
    assert not frozen.resolve().is_relative_to(ws.workspace_dir.resolve())
    assert frozen.read_bytes() == original

    frozen.write_bytes(original + b"\n# edited after the fact\n")
    with pytest.raises(RuntimeError, match="does not match"):
        ar._resolve_submission(ws, ctx.guard, ctx.guard.read(), turns_used=4, stop_reason="agent_stopped")


def test_unsubmitted_design_is_recovered_not_submitted(tmp_path: Path) -> None:
    ws = _workspace(tmp_path, flight_budget=2)
    guard = ar._LedgerGuard(ws.ledger_path)
    sub = ar._resolve_submission(ws, guard, guard.read(), turns_used=100, stop_reason="turn_limit")
    assert sub["kind"] == "recovered" and sub["reason"] == "turn_limit"
    assert Path(sub["design_path"]).read_bytes() == ws.design_path.read_bytes()
    ledger = guard.read()
    assert ledger["submitted"] is False and ledger["submission"]["kind"] == "recovered"
    assert guard.tamper_events == 0

    ws.design_path.unlink()
    assert ar._resolve_submission(ws, guard, guard.read(), turns_used=3, stop_reason="agent_stopped")["kind"] == "none"


# ---------------------------------------------------------------------------
# Termination states and scoring
# ---------------------------------------------------------------------------

def test_time_limit_is_not_reported_as_a_landing(tmp_path: Path) -> None:
    import soarsim.cli as cli
    from soarsim.aero import AeroModel
    from soarsim.airfoils import validate_airfoil
    from soarsim.schema import load_design
    from soarsim.sim import simulate_flight
    from soarsim.structure import validate_design
    from soarsim.wind import get_wind_profile

    design = load_design(ROOT / "examples" / "classic_balsa.yaml")
    val = validate_design(design, airfoil_validator=validate_airfoil)
    aero = AeroModel.from_design(design, val)
    wind = get_wind_profile("calm")

    short = simulate_flight(design, wind, validation=val, aero_model=aero, max_time=0.3)
    assert short.termination == "time_limit"
    assert short.z_land_m > 1.0
    types = [e["type"] for e in short.events]
    assert "ground_contact" not in types and types[-1] == "time_limit"

    full = simulate_flight(design, wind, validation=val, aero_model=aero)
    assert full.termination == "ground_contact" and [e["type"] for e in full.events][-1] == "ground_contact"

    # The flight log written for the agent says the same thing.
    _, events_path, last = cli._write_flight_outputs(tmp_path / "out", short, "calm")
    logged = [e["type"] for e in json.loads(events_path.read_text(encoding="utf-8"))["events"]]
    assert "ground_contact" not in logged and last["_termination"] == "time_limit"


def test_scoring_separates_terminations_and_intact_distance() -> None:
    from gliderbench.scoring import evaluate_design, scorecard_from_dict
    from gliderbench.seeds import HELD_OUT_SEEDS
    from soarsim.schema import load_design

    design = load_design(ROOT / "examples" / "classic_balsa.yaml")
    numeric, timeout, broken = HELD_OUT_SEEDS[0].seed, HELD_OUT_SEEDS[1].seed, HELD_OUT_SEEDS[2].seed

    class _Sim:
        def __init__(self, seed: int) -> None:
            self.telemetry = [{"t": 0.0, "x": 0.0, "y": 0.0, "z": 1.8}, {"t": 2.0, "x": 30.0, "y": 0.0, "z": 0.0}]
            self.events = [{"type": "launch", "t": 0.0}]
            self.termination = "ground_contact"
            if seed == numeric:
                self.termination = "numerical_failure"
            elif seed == timeout:
                self.termination = "time_limit"
            if seed == broken:
                self.events.append({"type": "structural_failure", "t": 0.5, "component": "surface:main_wing:left"})

    card = evaluate_design(design, sim_fn=lambda d, v, a, w: _Sim(w.seed))
    by_seed = {r.seed: r for r in card.seed_results}
    assert by_seed[numeric].score_m == 0.0 and by_seed[numeric].termination == "numerical_failure"
    assert by_seed[timeout].score_m == 30.0 and by_seed[timeout].termination == "time_limit"
    assert card.termination_counts == {"ground_contact": 18, "numerical_failure": 1, "time_limit": 1}
    assert card.primary_score_m == pytest.approx(30.0 * 19 / 20)
    # Intact distance also zeroes the structurally failed flight.
    assert card.intact_score_m == pytest.approx(30.0 * 18 / 20)
    assert card.seed_set_fingerprint and card.simulator_fingerprint
    assert scorecard_from_dict(json.loads(json.dumps(card.to_dict()))).to_dict() == card.to_dict()


def test_unloadable_design_scores_as_invalid(tmp_path: Path) -> None:
    from gliderbench.scoring import evaluate_design

    bad = tmp_path / "design.yaml"
    bad.write_text("name: [unterminated\n", encoding="utf-8")
    card = evaluate_design(bad)
    assert card.valid is False and card.primary_score_m == 0.0 and "could not be loaded" in card.validation_errors[0]
    assert evaluate_design(tmp_path / "missing.yaml").valid is False


# ---------------------------------------------------------------------------
# Private test seeds
# ---------------------------------------------------------------------------

def test_private_test_seeds_are_not_in_the_package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from gliderbench import seeds

    monkeypatch.setenv(seeds.PRIVATE_SEEDS_ENV, str(tmp_path / "absent.json"))
    with pytest.raises(seeds.PrivateSeedsUnavailable):
        seeds.get_eval_seeds(track="standard", split="test")
    assert not hasattr(seeds, "PRIVATE_TEST_SEEDS")

    # No private seed definition anywhere in the shipped source tree.
    private = (ROOT / ".evaluator" / "private_test_seeds.json")
    if private.exists():
        rng_seeds = {str(s["seed"]) for s in json.loads(private.read_text(encoding="utf-8"))["seeds"]}
        names = {s["name"] for s in json.loads(private.read_text(encoding="utf-8"))["seeds"]}
        for src in (ROOT / "src").rglob("*.py"):
            text = src.read_text(encoding="utf-8")
            assert not any(n in text for n in names), f"private seed name found in {src}"
            assert not any(v in text for v in rng_seeds), f"private RNG seed found in {src}"

    generated = seeds.generate_private_test_seeds()
    assert len(generated) == 30
    assert [s.regime for s in generated].count("gusty_turbulence") == 12
    assert {s.seed for s in generated}.isdisjoint({s.seed for s in seeds.HELD_OUT_SEEDS})
    assert {s.seed for s in generated} != {s.seed for s in seeds.generate_private_test_seeds()}

    target = seeds.write_private_test_seeds(tmp_path / "evaluator" / "private.json", generated)
    monkeypatch.setenv(seeds.PRIVATE_SEEDS_ENV, str(target))
    assert tuple(seeds.get_eval_seeds(track="standard", split="test")) == generated
    with pytest.raises(ValueError):
        seeds.get_eval_seeds(track="thermal", split="test")

    # A set drawn when the winds were stronger is refused, not flown.
    windy = (dataclasses.replace(generated[0], mean_speed_mps=6.4), *generated[1:])
    seeds.write_private_test_seeds(target, windy)
    with pytest.raises(seeds.PrivateSeedsUnavailable, match="6.4 m/s, over the 3 m/s limit"):
        seeds.get_eval_seeds(track="standard", split="test")


def test_private_seed_cli_refuses_to_overwrite(tmp_path: Path) -> None:
    from gliderbench.runner import app

    runner = CliRunner()
    target = tmp_path / "seeds.json"
    assert runner.invoke(app, ["private-seeds", "init", "--out", str(target)]).exit_code == 0
    first = target.read_text(encoding="utf-8")
    assert runner.invoke(app, ["private-seeds", "init", "--out", str(target)]).exit_code == 1
    assert target.read_text(encoding="utf-8") == first


# ---------------------------------------------------------------------------
# Paired statistics
# ---------------------------------------------------------------------------

def _card(scores: list[float]) -> dict:
    return {"seed_results": [{"seed_id": i + 1, "score_m": s} for i, s in enumerate(scores)]}


def test_paired_comparison_is_deterministic_and_honest() -> None:
    from gliderbench.stats import paired_comparison, summarize_repeats

    base = [20.0 + i for i in range(20)]
    clearly_better = paired_comparison(_card([b + 2.0 + 0.1 * (i % 3) for i, b in enumerate(base)]), _card(base))
    assert clearly_better["wins"] == 20 and clearly_better["ci95_low_m"] > 0 and clearly_better["distinguishable"] is True
    assert clearly_better == paired_comparison(_card([b + 2.0 + 0.1 * (i % 3) for i, b in enumerate(base)]), _card(base))

    # One lucky seed carries the mean: the interval must include zero.
    lucky = [b - 0.3 for b in base]
    lucky[7] += 26.0
    res = paired_comparison(_card(lucky), _card(base))
    assert res["mean_delta_m"] == pytest.approx(1.0) and res["wins"] == 1 and res["losses"] == 19
    assert res["ci95_low_m"] < 0 < res["ci95_high_m"] and res["distinguishable"] is False

    assert paired_comparison(_card(base), {"seed_results": [{"seed_id": 301, "score_m": 1.0}]}) is None

    rep = summarize_repeats([20.0, 22.0, 21.0, 19.0, 23.0])
    assert rep["n_runs"] == 5 and rep["mean"] == 21.0 and rep["std"] == pytest.approx(1.5811, abs=1e-4)
    assert rep["ci95_low"] < 21.0 < rep["ci95_high"]
    assert summarize_repeats([20.0])["std"] is None


def test_efficiency_curve_uses_the_design_held_after_k_flights(tmp_path: Path) -> None:
    from gliderbench.scoring import evaluate_design
    from gliderbench.stats import efficiency_curve
    from soarsim.cli import design_digest

    designs = []
    for i in range(6):
        p = tmp_path / f"flight_{i + 1}.yaml"
        p.write_text(f"marker: {i}\n", encoding="utf-8")
        designs.append(p)
    final = tmp_path / "final.yaml"
    final.write_text("marker: final\n", encoding="utf-8")

    class _C:
        def __init__(self, score: float, sha: str) -> None:
            self.valid, self.primary_score_m, self.design_sha256 = True, score, sha

    evaluated: list[str] = []

    def fake_eval(path: Path):
        evaluated.append(path.name)
        return _C(100.0 + int(path.stem.split("_")[1]), design_digest(path.read_bytes()))

    starter = _C(20.0, "starter-sha")
    final_card = _C(50.0, design_digest(final.read_bytes()))
    pts = efficiency_curve(designs, final, final_card, checkpoints=(1, 5, 6, 10), evaluate=fake_eval, starter_card=starter)
    by_k = {p["flights"]: p for p in pts}
    assert by_k[0]["score_m"] == 20.0
    assert by_k[1]["source"] == "flight_2" and by_k[1]["score_m"] == 102.0 and by_k[1]["improvement_m"] == 82.0
    assert by_k[5]["source"] == "flight_6"
    assert by_k[6]["source"] == "final" and by_k[6]["score_m"] == 50.0
    assert by_k[10]["reached"] is False and by_k[10]["score_m"] is None
    assert evaluated == ["flight_2.yaml", "flight_6.yaml"]
    assert evaluate_design is not None


# ---------------------------------------------------------------------------
# Sweep resume and leaderboard grouping
# ---------------------------------------------------------------------------

def test_sweep_resume_requires_matching_fingerprints() -> None:
    from gliderbench.sweep import _entry_config, expected_fingerprints, resume_mismatch

    entry = {"base_url": "http://localhost:8888/v1", "model": "m", "mode": "iterative", "budget": 20}
    fps = expected_fingerprints(entry, _entry_config(entry))
    assert resume_mismatch({"fingerprints": dict(fps)}, fps) is None
    assert "no configuration fingerprint" in resume_mismatch({"model": "m"}, fps)

    for change in ({"budget": 5}, {"mode": "one_shot", "budget": None}, {"model": "other"}, {"temperature": 0.0},
                   {"no_python": True}, {"track": "thermal"}, {"max_turns": 40}, {"noisy_sensors": True},
                   {"starting_design": "blank"}):
        other = {**entry, **change}
        changed = expected_fingerprints(other, _entry_config(other))
        assert "run configuration differs" in resume_mismatch({"fingerprints": dict(fps)}, changed), change

    assert "simulator" in resume_mismatch({"fingerprints": {**fps, "simulator": "0" * 16}}, fps)


@pytest.mark.parametrize("version,construction", [
    (1, "open"), (1, "foamboard"), (1, "printed_pla"), (1, "balsa_rib"),
    (2, "open"), (2, "chuck"), (2, "built_up"), (2, "foamie"), (2, "printed"),
])
def test_sweep_fingerprint_matches_what_a_run_records(tmp_path: Path, construction: str, version: int) -> None:
    from gliderbench.sweep import _entry_config, expected_fingerprints

    for starting in ("starter", "blank"):
        entry = {
            "base_url": "http://localhost:8888",
            "model": "m",
            "mode": "sample_efficient",
            "noisy_sensors": True,
            "starting_design": starting,
            "construction_class": construction,
            "design_version": version,
        }
        cfg = _entry_config(entry)
        ws = provision_workspace(
            tmp_path / starting / "workspace", config=cfg, ledger_dir=tmp_path / starting / "led"
        )
        if version == 2:
            assert f"Your run is in class `{construction}`" in ws.prompt_text
        elif construction == "open":
            assert "any construction class" in ws.prompt_text
        else:
            assert f"must use `construction: {construction}`" in ws.prompt_text
        recorded = ar.prompt_fingerprint(
            allow_python=cfg.allow_python,
            task_prompt=ws.prompt_text.replace(str(ws.workspace_dir), "<workspace>"),
            readme_text=ws.readme_path.read_text(encoding="utf-8"),
            schema_text=ws.schema_path.read_text(encoding="utf-8"),
            starter_text=ws.design_path.read_text(encoding="utf-8") if ws.design_path.exists() else "",
        )
        assert expected_fingerprints(entry, cfg)["prompt"] == recorded


def test_dashboard_ranks_only_within_matching_conditions(tmp_path: Path) -> None:
    from gliderbench.dashboard import generate_leaderboard_dashboard

    def write_run(name: str, model: str, score: float, cfg, kind: str = "explicit") -> None:
        d = tmp_path / "runs" / name
        d.mkdir(parents=True)
        sc = {"valid": True, "design_name": name, "primary_score_m": score, "intact_score_m": score,
              "median_distance_m": score, "structural_failure_rate": 0.0, "seed_results": [],
              "vs_starter": {"mean_delta_m": score - 20.0, "ci95_low_m": -1.0, "ci95_high_m": 1.0}}
        (d / "run_summary.json").write_text(json.dumps({
            "model": model, "mode": cfg.mode, "flight_budget": cfg.flight_budget, "flights_used": 0,
            "submitted": kind == "explicit", "submission": {"kind": kind, "reason": "turn_limit"},
            "conditions": cfg.conditions(), "scorecard": sc,
        }), encoding="utf-8")

    iterative = resolve_run_config(mode="iterative")
    one_shot = resolve_run_config(mode="one_shot")
    write_run("a__r01", "model-a", 21.0, iterative)
    write_run("a__r02", "model-a", 25.0, iterative, kind="recovered")
    write_run("b__r01", "model-b", 22.0, iterative)
    write_run("a_oneshot", "model-a", 30.0, one_shot)
    write_run("_stale_a", "model-a", 99.0, iterative)

    generate_leaderboard_dashboard(tmp_path / "runs", tmp_path / "dash")
    data = json.loads((tmp_path / "dash" / "dashboard_data.json").read_text(encoding="utf-8"))
    groups = {g["conditions"]["mode"]: g for g in data["groups"]}
    assert set(groups) == {"iterative", "one_shot"}
    assert [e["id"] for e in groups["iterative"]["entries"]] == ["a__r02", "b__r01", "a__r01"]
    assert [e["id"] for e in groups["one_shot"]["entries"]] == ["a_oneshot"]

    model_a = next(m for m in groups["iterative"]["models"] if m["model"] == "model-a")
    assert model_a["n_runs"] == 2 and model_a["mean"] == 23.0 and model_a["std"] == pytest.approx(2.8284, abs=1e-4)
    assert model_a["submit_rate"] == 0.5
    assert [m["model"] for m in groups["iterative"]["models"]] == ["model-a", "model-b"]
    assert "__DASH_PAYLOAD__" not in (tmp_path / "dash" / "dashboard.html").read_text(encoding="utf-8")


def test_mission_control_reads_break_events_from_real_flight_logs(tmp_path: Path) -> None:
    """A structural break in the real `{"events": [...]}` log shape is reported as a break."""
    from gliderbench.mission_control.runs import _summarize_flight_dir

    ws_dir = tmp_path / "run" / "workspace"
    out = ws_dir / "runs" / "r13"
    out.mkdir(parents=True)
    (out / "telemetry.csv").write_text("t,x,y,z,peak_stress_ratio\n0,0,0,1.8,0.2\n3.2,0.56,9.7,0.34,1.2\n", encoding="utf-8")
    (out / "events.json").write_text(json.dumps({"wind_profile": "gusty", "events": [
        {"type": "launch", "t": 0.0},
        {"type": "structural_failure", "t": 0.005, "component": "surface:v_fin:single"},
        {"type": "ground_contact", "t": 3.2122, "x": 0.5606, "y": 9.7203, "z": 0.3404},
    ]}), encoding="utf-8")
    s = _summarize_flight_dir(ws_dir, {"run_index": 13, "wind": "gusty", "out_dir": "runs/r13"})
    assert s["structural_failure"] is True and s["break_component"] == "surface:v_fin:single"
    assert s["x_land_m"] == 0.561 and s["termination"] == "ground_contact" and s["has_airframe_record"] is False


def test_benchmark_version_is_a_condition_not_a_setting() -> None:
    import inspect

    from gliderbench.config import BENCHMARK_VERSION, condition_key, run_fingerprint

    assert BENCHMARK_VERSION == 4
    rc = resolve_run_config()
    assert rc.benchmark_version == BENCHMARK_VERSION and rc.conditions()["benchmark_version"] == 4
    assert "benchmark_version" not in inspect.signature(resolve_run_config).parameters
    # a saved run's own conditions are returned as they were: an old run has no version, so it reads as 1
    old = {k: v for k, v in rc.conditions().items() if k != "benchmark_version"}
    assert infer_conditions({"conditions": old}) == old
    assert infer_conditions({"conditions": old}).get("benchmark_version", 1) == 1
    assert "benchmark_version" not in infer_conditions({"mode": "iterative"}, {"seed_results": [{"seed_id": 1}]})
    assert condition_key(old) != condition_key(rc.conditions())
    assert condition_label(old) == condition_label(rc.conditions())  # the label does not change
    # a sweep must not reuse a result from an older benchmark
    kw = dict(model="m", base_url="http://x", temperature=0.6, max_tokens=4096, prompt_fingerprint="p")
    assert run_fingerprint(rc, **kw) != run_fingerprint(dataclasses.replace(rc, benchmark_version=2), **kw)
