"""Outer GliderBench evaluation, workspace provisioning, and comparison CLI."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Optional

import typer

from gliderbench.agent_runner import run_openai_agent
from gliderbench.config import CONSTRUCTION_CLASSES, PYTHON_SANDBOXES, ConfigError, resolve_run_config
from gliderbench.dashboard import generate_leaderboard_dashboard
from gliderbench.mission_control import serve_mission_control
from gliderbench.redteam import calibrate_canonical_baselines, run_redteam_optimization
from gliderbench.redteam_v2 import DEFAULT_OUT as REDTEAM_V2_OUT, run_calibration, run_class, seeds_from_report
from gliderbench.scoring import (
    EvalScorecard,
    evaluate_design,
    save_scorecard_json,
    save_scorecard_markdown,
)
from gliderbench.seeds import (
    PrivateSeedsUnavailable,
    SplitType,
    TrackType,
    generate_private_test_seeds,
    get_eval_seeds,
    private_seeds_path,
    write_private_test_seeds,
)
from gliderbench.sweep import run_model_sweep
from gliderbench.workspace import ModeType, provision_workspace
from soarsim.classes import LEGACY_CLASSES, V2_CLASSES
from soarsim.ghost_race import generate_ghost_race_html
from soarsim.schema import load_design
from soarsim.viewer import generate_replay_html
from soarsim.wind import DEV_WIND_PROFILES, get_wind_profile

app = typer.Typer(
    name="gliderbench",
    help="GliderBench outer evaluation harness, workspace provisioner, and leaderboard reporter.",
    no_args_is_help=True,
)


def _checked_config(**kwargs):
    """Resolve a run configuration, turning a contradiction into a CLI usage error."""
    try:
        return resolve_run_config(**kwargs)
    except ConfigError as exc:
        raise typer.BadParameter(str(exc)) from None


def _checked_eval_config(*, construction_class: str, **kwargs):
    """`eval` and `compare` read the design format from each design file, so the class is not paired
    with a version here: `validate_design` does that, and says so in the scorecard."""
    version = 1 if construction_class in LEGACY_CLASSES else 2
    return _checked_config(construction_class=construction_class, design_version=version, **kwargs)


def _eval_seeds_or_exit(track: str, split: str) -> None:
    """Stop with a clear message when the private test split is asked for but not available."""
    try:
        get_eval_seeds(track=track, split=split)  # type: ignore[arg-type]
    except PrivateSeedsUnavailable as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=2) from None


def _resolve_design_path(target: Path) -> Path:
    """Resolve a design YAML path from a file or a workspace/submission directory."""
    if target.is_file():
        if target.suffix.lower() == ".json":
            data = json.loads(target.read_text(encoding="utf-8"))
            dp = data.get("design_path")
            if dp:
                cand = Path(dp)
                return cand if cand.is_absolute() else (target.parent / cand)
        return target
    if target.is_dir():
        sub = target / "submission.json"
        if sub.exists():
            data = json.loads(sub.read_text(encoding="utf-8"))
            dp = data.get("design_path")
            if dp:
                cand = Path(dp)
                return cand if cand.is_absolute() else (target / cand)
        dy = target / "design.yaml"
        if dy.exists():
            return dy
    raise typer.BadParameter(f"Could not find a design YAML at {target}")


def _generate_key_replays(
    design_path: Path,
    card: EvalScorecard,
    sim_artifacts: dict,
    out_dir: Path,
) -> dict[str, Path]:
    """Generate interactive 3D HTML replays for best, median, and worst seed runs."""
    replays: dict[str, Path] = {}
    if not card.valid or not card.seed_results:
        return replays

    design = load_design(design_path)
    replay_dir = out_dir / "replays"
    replay_dir.mkdir(parents=True, exist_ok=True)

    name_to_result = {r.name: r for r in card.seed_results}
    picks = [
        ("best", card.best_seed_name),
        ("median", card.median_seed_name),
        ("worst", card.worst_seed_name),
    ]
    seen_ids: set[int] = set()
    for tag, seed_name in picks:
        if not seed_name or seed_name not in name_to_result:
            continue
        sr = name_to_result[seed_name]
        if sr.seed_id not in sim_artifacts:
            continue
        seed_spec, sim_res = sim_artifacts[sr.seed_id]
        wf = seed_spec.to_wind_field()
        html_path = replay_dir / f"{tag}_{sr.seed_id:02d}_{sr.name}.html"
        generate_replay_html(
            design,
            sim_res,
            wf,
            html_path,
            title=f"{card.design_name} — {tag.upper()} ({sr.name}, x={sr.x_land_m:.2f}m)",
        )
        replays[tag] = html_path
        seen_ids.add(sr.seed_id)
    return replays


@app.command("eval")
def eval_cmd(
    design_path: Path = typer.Argument(..., help="Path to design.yaml or submitted workspace."),
    out: Path = typer.Option(Path("eval_out"), "--out", "-o", help="Output directory for scorecards & replays."),
    track: str = typer.Option("standard", "--track", help="Environmental track: standard, thermal, or storm."),
    split: str = typer.Option("val", "--split", help="Seed split for standard track: val (20) or test (30)."),
    construction_class: str = typer.Option("open", "--class", help="Construction class. Design v2: open, chuck, built_up, foamie, or printed. Design v1: open, balsa_rib, foamboard, or printed_pla."),
    no_replays: bool = typer.Option(False, "--no-replays", help="Skip 3D HTML replay generation."),
    vs_starter: bool = typer.Option(True, "--vs-starter/--no-vs-starter", help="Report the paired improvement over the starter design on the same seeds."),
) -> None:
    """Evaluate a glider design across held-out wind seeds."""
    cfg = _checked_eval_config(track=track, split=split, construction_class=construction_class)
    _eval_seeds_or_exit(cfg.track, cfg.split)
    resolved = _resolve_design_path(design_path)
    out.mkdir(parents=True, exist_ok=True)

    allowed = cfg.allowed_construction
    typed_track: TrackType = cfg.track  # type: ignore[assignment]
    typed_split: SplitType = cfg.split  # type: ignore[assignment]
    card, sim_artifacts = evaluate_design(
        resolved,
        track=typed_track,
        split=typed_split,
        allowed_construction=allowed,
        return_sim_results=True,
    )
    if vs_starter:
        from gliderbench.stats import attach_starter_comparison

        attach_starter_comparison(card, track=cfg.track, split=cfg.split, allowed_construction=allowed)
    json_path = save_scorecard_json(card, out / "scorecard.json")
    md_path = save_scorecard_markdown(card, out / "scorecard.md")

    replays: dict[str, Path] = {}
    if not no_replays and card.valid:
        replays = _generate_key_replays(resolved, card, sim_artifacts, out)

    if not card.valid:
        typer.echo(f"INVALID DESIGN: {card.design_name}")
        for err in card.validation_errors:
            typer.echo(f"  - {err}")
        typer.echo(f"Scorecard written to {json_path}")
        raise typer.Exit(code=1)

    typer.echo(f"=== GliderBench Eval: {card.design_name} ===")
    typer.echo(f"Primary Score (mean max(0, x_land)): {card.primary_score_m:.2f} m")
    typer.echo(
        f"Median: {card.median_distance_m:.2f} m | Std: {card.std_distance_m:.2f} m | "
        f"Min: {card.min_distance_m:.2f} m ({card.worst_seed_name}) | "
        f"Max: {card.max_distance_m:.2f} m ({card.best_seed_name})"
    )
    typer.echo(
        f"Break Rate: {card.structural_failure_rate * 100:.1f}% | "
        f"Mean Time: {card.mean_flight_time_s:.2f} s | "
        f"Mean L/D_eff: {card.mean_effective_glide_ratio:.2f} | "
        f"RMS |y|: {card.rms_lateral_drift_m:.2f} m"
    )
    typer.echo(f"Intact landing distance (broken flights count as 0): {card.intact_score_m:.2f} m")
    if card.vs_starter:
        vs = card.vs_starter
        typer.echo(
            f"Improvement over starter (paired, {vs['n_seeds']} seeds): {vs['mean_delta_m']:+.2f} m "
            f"(95% CI {vs['ci95_low_m']:+.2f} to {vs['ci95_high_m']:+.2f}); "
            f"better on {vs['wins']}, worse on {vs['losses']}"
        )
    not_landed = {k: v for k, v in card.termination_counts.items() if k != "ground_contact"}
    if not_landed:
        typer.echo("Flights that did not end in a landing: " + ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in not_landed.items()))
    typer.echo(f"Scorecard JSON: {json_path}")
    typer.echo(f"Scorecard MD:   {md_path}")
    for tag, rp in replays.items():
        typer.echo(f"Replay ({tag}): {rp}")


@app.command("provision")
def provision_cmd(
    workspace_dir: Path = typer.Argument(..., help="Target directory for the agent workspace."),
    mode: str = typer.Option("iterative", "--mode", "-m", help="Budget track: iterative (20), sample_efficient (5), or one_shot (0)."),
    budget: Optional[int] = typer.Option(None, "--budget", "-b", help="Override test-flight budget."),
    track: str = typer.Option("standard", "--track", help="Environmental track: standard, thermal, or storm."),
    noisy_sensors: bool = typer.Option(False, "--noisy-sensors", help="Enable noisy IMU/baro/GPS/pitot logger hard mode."),
    ledger_dir: Optional[Path] = typer.Option(None, "--ledger-dir", help="External directory for budget ledger."),
    starter: Optional[Path] = typer.Option(None, "--starter", help="Optional starter design.yaml path."),
    design_version: int = typer.Option(2, "--design-version", help="Design format, 2 or legacy 1."),
    starting_design: str = typer.Option(
        "starter", "--starting-design", help="Starting workspace: starter (default) or blank (no design.yaml)."
    ),
    overwrite: bool = typer.Option(False, "--overwrite", help="Overwrite existing workspace files."),
) -> None:
    """Provision an isolated agent workspace with externalized flight budget ledger."""
    cfg = _checked_config(
        mode=mode,
        flight_budget=budget,
        track=track,
        noisy_sensors=noisy_sensors,
        starting_design=starting_design,
        design_version=design_version,
    )
    if starter is not None and cfg.starting_design == "blank":
        raise typer.BadParameter("--starter cannot be used with --starting-design blank")

    try:
        ws = provision_workspace(
            workspace_dir,
            config=cfg,
            ledger_dir=ledger_dir,
            starter_yaml=starter,
            overwrite=overwrite,
        )
    except ConfigError as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo(f"Workspace provisioned: {ws.workspace_dir}")
    typer.echo(f"Mode: {ws.mode} | Flight budget: {ws.flight_budget}")
    typer.echo(f"SOARSIM_LEDGER_PATH={ws.ledger_path}")
    typer.echo("\n--- Task Prompt ---")
    typer.echo(ws.prompt_text)


@app.command("compare")
def compare_cmd(
    targets: list[Path] = typer.Argument(..., help="Two or more design.yaml files or workspace directories."),
    out: Path = typer.Option(Path("compare_out"), "--out", "-o", help="Output directory for leaderboard report."),
    track: str = typer.Option("standard", "--track", help="Environmental track: standard, thermal, or storm."),
    split: str = typer.Option("val", "--split", help="Seed split for standard track: val (20) or test (30)."),
    construction_class: str = typer.Option("open", "--class", help="Construction class. Design v2: open, chuck, built_up, foamie, or printed. Design v1: open, balsa_rib, foamboard, or printed_pla."),
) -> None:
    """Evaluate and compare multiple glider designs on the same held-out wind seeds.

    Every design is flown on identical seeds, so the report includes paired differences with
    bootstrap 95% confidence intervals: against the starter design and against the leader.
    """
    from gliderbench.stats import attach_starter_comparison, paired_comparison

    cfg = _checked_eval_config(track=track, split=split, construction_class=construction_class)
    _eval_seeds_or_exit(cfg.track, cfg.split)
    out.mkdir(parents=True, exist_ok=True)
    cards: list[EvalScorecard] = []

    for tgt in targets:
        resolved = _resolve_design_path(tgt)
        sub_out = out / resolved.stem
        card, sim_artifacts = evaluate_design(
            resolved,
            track=cfg.track,  # type: ignore[arg-type]
            split=cfg.split,  # type: ignore[arg-type]
            allowed_construction=cfg.allowed_construction,
            return_sim_results=True,
        )
        attach_starter_comparison(card, track=cfg.track, split=cfg.split, allowed_construction=cfg.allowed_construction)
        save_scorecard_json(card, sub_out / "scorecard.json")
        save_scorecard_markdown(card, sub_out / "scorecard.md")
        if card.valid:
            _generate_key_replays(resolved, card, sim_artifacts, sub_out)
        cards.append(card)

    cards.sort(key=lambda c: (c.valid, c.primary_score_m), reverse=True)

    def _ci(cmp: dict | None) -> str:
        if not cmp:
            return "n/a"
        return f"{cmp['mean_delta_m']:+.2f} ({cmp['ci95_low_m']:+.2f} to {cmp['ci95_high_m']:+.2f})"

    leader = cards[0] if cards and cards[0].valid else None
    vs_leader: list[dict | None] = [
        paired_comparison(c, leader) if (leader is not None and c.valid and c is not leader) else None for c in cards
    ]

    summary_json = [
        {**c.to_dict(), "vs_leader": cmp} for c, cmp in zip(cards, vs_leader)
    ]
    (out / "leaderboard.json").write_text(json.dumps(summary_json, indent=2), encoding="utf-8")

    md_lines = [
        "# GliderBench Leaderboard Comparison",
        "",
        f"Conditions: {cfg.track} track, {cfg.split} split, {cfg.construction_class} class, "
        f"{cards[0].n_seeds if cards else 0} seeds. Differences are paired on identical seeds; "
        "brackets are bootstrap 95% confidence intervals. An interval that includes zero means the "
        "two designs are not distinguishable on this seed set.",
        "",
        "| Rank | Design | Valid | Primary Score (m) | Intact (m) | vs Starter (m) | vs Leader (m) | Median (m) | Min (m) | Max (m) | Break Rate | Mean L/D_eff | RMS \\|y\\| (m) |",
        "| ---: | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for rank, (c, cmp) in enumerate(zip(cards, vs_leader), start=1):
        md_lines.append(
            f"| {rank} | `{c.design_name}` | {'Yes' if c.valid else 'No'} | "
            f"**{c.primary_score_m:.2f}** | {c.intact_score_m:.2f} | {_ci(c.vs_starter)} | "
            f"{'leader' if c is leader else _ci(cmp)} | {c.median_distance_m:.2f} | "
            f"{c.min_distance_m:.2f} | {c.max_distance_m:.2f} | "
            f"{c.structural_failure_rate * 100:.1f}% | {c.mean_effective_glide_ratio:.2f} | "
            f"{c.rms_lateral_drift_m:.2f} |"
        )
    md_text = "\n".join(md_lines) + "\n"
    (out / "leaderboard.md").write_text(md_text, encoding="utf-8")

    html_path = _write_comparison_html(cards, out / "comparison.html")
    typer.echo(md_text)
    typer.echo(f"Comparison HTML: {html_path}")


@app.command("run-agent")
def run_agent_cmd(
    base_url: str = typer.Option(
        "http://localhost:8888/v1", "--base-url", envvar="GLIDERBENCH_DEFAULT_BASE_URL", help="OpenAI-compatible API base URL."
    ),
    api_key: Optional[str] = typer.Option(None, "--api-key", envvar="OPENAI_API_KEY", help="API key (or OPENAI_API_KEY env var)."),
    model: Optional[str] = typer.Option(None, "--model", help="Model ID (auto-detects loaded model if omitted)."),
    out: Path = typer.Option(Path("agent_runs/run_01"), "--out", "-o", help="Output directory for workspace, transcript, and 20-seed eval."),
    mode: str = typer.Option("iterative", "--mode", "-m", help="Budget track: iterative (20), sample_efficient (5), or one_shot (0)."),
    budget: Optional[int] = typer.Option(None, "--budget", "-b", help="Override test-flight budget."),
    track: str = typer.Option("standard", "--track", help="Environmental track: standard, thermal, or storm."),
    split: str = typer.Option("val", "--split", help="Seed split for standard track: val (20) or test (30)."),
    noisy_sensors: bool = typer.Option(False, "--noisy-sensors", help="Enable noisy IMU/baro/GPS/pitot logger hard mode."),
    construction_class: str = typer.Option("open", "--class", help="Construction class. Design v2: open, chuck, built_up, foamie, or printed. Design v1: open, balsa_rib, foamboard, or printed_pla."),
    starting_design: str = typer.Option(
        "starter", "--starting-design", help="Starting workspace: starter (default) or blank (no design.yaml)."
    ),
    max_turns: int = typer.Option(100, "--max-turns", help="Maximum assistant turns."),
    temperature: float = typer.Option(0.6, "--temperature", help="Sampling temperature."),
    max_tokens: int = typer.Option(4096, "--max-tokens", help="Max tokens per assistant completion."),
    no_python: bool = typer.Option(False, "--no-python", help="Disable workspace run_python analysis tool."),
    design_version: int = typer.Option(2, "--design-version", help="Design format, 2 or legacy 1."),
    no_stream: bool = typer.Option(False, "--no-stream", help="Disable SSE token streaming from API."),
    python_sandbox: str = typer.Option(
        "auto", "--python-sandbox", envvar="GLIDERBENCH_PYTHON_SANDBOX", help="Where the agent's run_python code runs: auto, docker, or jail."
    ),
    efficiency: bool = typer.Option(True, "--efficiency/--no-efficiency", help="Also score the designs held after 1, 5, 10 and 20 test flights."),
    model_config: Optional[Path] = typer.Option(
        None,
        "--model-config",
        help="JSON file saying how the model is loaded and sampled (context, KV cache, speculative decoding, "
        "extra llama-server arguments, sampling...). Load settings need an Unsloth Studio endpoint. "
        "A run.json works too: its params.model_config is used.",
    ),
    endpoint: Optional[str] = typer.Option(
        None,
        "--endpoint",
        help="Mission Control endpoint profile whose cost settings (prices, watts, $/kWh) this run is charged at. "
        "Does not change --base-url or --api-key.",
    ),
    cost: Optional[Path] = typer.Option(
        None,
        "--cost",
        help="JSON or YAML file of cost settings ({mode: tokens, input: 0.27, output: 1.1, cache_read: 0.07} "
        "in $ per 1M tokens, or {mode: energy, watts: 450, usd_per_kwh: 0.15}); applied on top of --endpoint.",
    ),
    live_ui: bool = typer.Option(False, "--live-ui", help="Print the Mission Control link for this run."),
    ui_port: int = typer.Option(8770, "--ui-port", help="Port of the Mission Control server (`gliderbench ui`)."),
) -> None:
    """Run an OpenAI-compatible LLM agent end-to-end on GliderBench and score across held-out seeds."""
    if python_sandbox not in PYTHON_SANDBOXES:
        raise typer.BadParameter(f"--python-sandbox must be one of {', '.join(PYTHON_SANDBOXES)}")
    cfg = _checked_config(
        mode=mode,
        flight_budget=budget,
        track=track,
        split=split,
        noisy_sensors=noisy_sensors,
        construction_class=construction_class,
        allow_python=not no_python,
        max_turns=max_turns,
        starting_design=starting_design,
        design_version=design_version,
    )
    _eval_seeds_or_exit(cfg.track, cfg.split)
    typed_mode: ModeType = cfg.mode  # type: ignore[assignment]
    typed_track: TrackType = cfg.track  # type: ignore[assignment]
    typed_split: SplitType = cfg.split  # type: ignore[assignment]
    allowed = cfg.allowed_construction
    loaded_model_config = None
    if model_config is not None:
        from gliderbench.model_config import read_model_config_file

        try:
            loaded_model_config = read_model_config_file(model_config)
        except (OSError, ValueError) as exc:
            raise typer.BadParameter(f"--model-config {model_config}: {exc}") from None
    from gliderbench.cost import CostConfigError, cost_config_for, read_cost_file

    try:
        inline_cost = read_cost_file(cost) if cost is not None else None
        frozen_cost = cost_config_for(endpoint, inline_cost)
    except (OSError, CostConfigError) as exc:
        raise typer.BadParameter(f"cost settings: {exc}") from None
    if live_ui:
        import socket

        typer.echo(f"Mission Control: http://127.0.0.1:{ui_port}/#/run/{out.resolve().name}")
        try:
            socket.create_connection(("127.0.0.1", ui_port), timeout=0.5).close()
        except OSError:
            typer.echo(f"(nothing is listening on port {ui_port}; start Mission Control with `gliderbench ui --port {ui_port}`)")
    run_openai_agent(
        base_url=base_url,
        api_key=api_key,
        model=model,
        out_dir=out,
        mode=typed_mode,
        flight_budget=budget,
        track=typed_track,
        split=typed_split,
        noisy_sensors=noisy_sensors,
        allowed_construction=allowed,
        starting_design=cfg.starting_design,
        design_version=cfg.design_version,
        max_turns=max_turns,
        temperature=temperature,
        max_tokens=max_tokens,
        allow_python=not no_python,
        stream=not no_stream,
        verbose=True,
        python_sandbox=python_sandbox,
        efficiency=efficiency,
        model_config=loaded_model_config,
        cost_config=frozen_cost,
    )


@app.command("ui")
def ui_cmd(
    runs_dir: Path = typer.Option(Path("agent_runs"), "--runs-dir", "-r", help="Directory containing agent run folders."),
    host: str = typer.Option("0.0.0.0", "--host", help="Bind address (default: all interfaces, reachable on the LAN)."),
    port: int = typer.Option(8770, "--port", "-p", help="HTTP port for Mission Control."),
    ensure_sandbox: bool = typer.Option(
        False,
        "--ensure-sandbox/--no-ensure-sandbox",
        envvar="GLIDERBENCH_ENSURE_SANDBOX",
        help="Pull or build the run_python sandbox image in the background while Mission Control starts.",
    ),
) -> None:
    """Launch the standalone GliderBench Mission Control Web UI."""
    if ensure_sandbox:
        import threading

        threading.Thread(target=_ensure_sandbox_logged, daemon=True, name="ensure-sandbox").start()
    serve_mission_control(runs_dir=runs_dir, host=host, port=port)


def _ensure_sandbox_logged() -> None:
    from gliderbench.sandbox import DOCKER_IMAGE, SandboxUnavailable, ensure_docker_image

    typer.echo(f"Sandbox image {DOCKER_IMAGE}: checking...")
    try:
        outcome = ensure_docker_image()
    except SandboxUnavailable as exc:
        typer.echo(f"Sandbox image {DOCKER_IMAGE}: unavailable ({exc}). Runs that need the docker sandbox will refuse to start.", err=True)
        return
    typer.echo(f"Sandbox image {DOCKER_IMAGE}: {outcome}.")


@app.command("redteam")
def redteam_cmd(
    maxiter: int = typer.Option(12, "--maxiter", help="Differential evolution generations."),
    popsize: int = typer.Option(8, "--popsize", help="Population sizing factor."),
    seed: int = typer.Option(42, "--seed", help="Optimizer RNG seed."),
    out_design: Path = typer.Option(Path("examples/optimized_ceiling.yaml"), "--out-design", help="Where to save optimized ceiling glider."),
    out_dir: Path = typer.Option(Path("calibration_out"), "--out", "-o", help="Output directory for red-team & calibration reports."),
    calibrate: bool = typer.Option(True, "--calibrate/--no-calibrate", help="Run canonical 20-seed calibration report afterward."),
) -> None:
    """Run differential-evolution red-team optimization & exploit audit, plus canonical ceiling calibration."""
    rt = run_redteam_optimization(
        maxiter=maxiter,
        popsize=popsize,
        seed=seed,
        out_design=out_design,
        out_dir=out_dir,
        verbose=True,
    )
    if rt.exploit_flags:
        typer.echo("EXPLOIT AUDIT FLAGS:")
        for fl in rt.exploit_flags:
            typer.echo(f"  [!] {fl}")
    else:
        typer.echo("Exploit audit: CLEAN (0 flags).")
    if calibrate:
        typer.echo("Running 20-seed canonical baseline calibration...")
        calibrate_canonical_baselines(ceiling_path=out_design, out_dir=out_dir)
        typer.echo(f"Calibration report written to {out_dir / 'calibration_report.md'}")


@app.command("redteam-v2")
def redteam_v2_cmd(
    construction_class: str = typer.Option(..., "--class", "-c", help=f"Class to search: {', '.join(V2_CLASSES)}."),
    maxiter: int = typer.Option(20, "--maxiter", help="Differential evolution generations after the initial population."),
    popsize: int = typer.Option(4, "--popsize", help="Population size as a multiple of the number of variables."),
    workers: int = typer.Option(8, "--workers", help="Worker processes (at most 14)."),
    seed: int = typer.Option(0, "--seed", help="Optimizer RNG seed."),
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="Output directory (default calibration_out/v2/<class>)."),
    max_minutes: float = typer.Option(0.0, "--max-minutes", help="Stop after the generation in which this wall time is used up (0: no limit)."),
    keep: int = typer.Option(5, "--keep", help="How many designs to keep: the best, then the best that differ clearly from it."),
    min_distance: float = typer.Option(0.3, "--min-distance", help="Least distance between kept designs (0 to 1, RMS over the variables)."),
    seed_from: list[Path] = typer.Option([], "--seed-from", help="report.json of an earlier search, of this class or another; its kept designs join the initial population. Repeatable."),
) -> None:
    """Search one v2 class for its best designs and audit them for exploits (dev profiles, then 20 validation seeds)."""
    if construction_class not in V2_CLASSES:
        raise typer.BadParameter(f"Unknown class {construction_class!r}; the classes are {', '.join(V2_CLASSES)}", param_hint="--class")
    if not 1 <= workers <= 14:
        raise typer.BadParameter("Use between 1 and 14 workers", param_hint="--workers")
    extra = [vec for path in seed_from for vec in seeds_from_report(construction_class, path)]
    report = run_class(construction_class, out=out, workers=workers, maxiter=maxiter, popsize=popsize, seed=seed,
                       max_minutes=max_minutes, keep=keep, min_distance=min_distance, extra_seeds=extra)
    for e in report["kept"]:
        typer.echo(f"#{e['rank']} 20-seed score {e.get('score_20_m', 0.0):.2f} m (dev {e['dev_score_m']:.2f} m), {len(e['flags'])} flags: {e['design']}")
        for fl in e["flags"]:
            typer.echo(f"  [!] {fl}")


@app.command("calibrate-v2")
def calibrate_v2_cmd(
    classes: Optional[list[str]] = typer.Option(None, "--class", "-c", help="Class to score (repeat for several; default all)."),
    out: Path = typer.Option(REDTEAM_V2_OUT, "--out", "-o", help="Directory holding the per-class search output; the report goes here."),
    workers: int = typer.Option(1, "--workers", help="Designs scored in parallel (at most 14)."),
) -> None:
    """Score each class's starter, reference and optimizer-kept designs on the 20 validation seeds, one table per class."""
    chosen = list(classes) if classes else list(V2_CLASSES)
    for c in chosen:
        if c not in V2_CLASSES:
            raise typer.BadParameter(f"Unknown class {c!r}; the classes are {', '.join(V2_CLASSES)}", param_hint="--class")
    if not 1 <= workers <= 14:
        raise typer.BadParameter("Use between 1 and 14 workers", param_hint="--workers")
    run_calibration(chosen, out, workers=workers)


@app.command("ghost-race")
def ghost_race_cmd(
    targets: list[Path] = typer.Argument(..., help="Two or more design.yaml files or workspace directories."),
    wind: str = typer.Option("crosswind", "--wind", "-w", help="Dev wind profile name OR held-out seed name/id."),
    out: Path = typer.Option(Path("replays/ghost_race.html"), "--out", "-o", help="Output standalone 3D Ghost-Race HTML file."),
) -> None:
    """Launch multiple gliders simultaneously in the exact same wind field and emit a 3D Ghost-Race HTML."""
    entrants: list[tuple[str, Path]] = []
    for tgt in targets:
        resolved = _resolve_design_path(tgt)
        label = tgt.name if tgt.is_dir() else resolved.stem
        entrants.append((label, resolved))

    if wind in DEV_WIND_PROFILES:
        wf = get_wind_profile(wind)
        wlabel = wind
    else:
        all_seeds = get_eval_seeds(track="standard", split="val") + get_eval_seeds(track="thermal") + get_eval_seeds(track="storm")
        try:
            # Private test seeds can be raced only where the evaluator-side seed file exists.
            all_seeds += get_eval_seeds(track="standard", split="test")
        except PrivateSeedsUnavailable:
            pass
        matched = next((s for s in all_seeds if s.name == wind or str(s.seed_id) == wind), None)
        if matched is None:
            raise typer.BadParameter(f"Unknown wind profile or seed: {wind!r}")
        wf = matched.to_wind_field()
        wlabel = f"{matched.name} ({matched.mean_speed_mps:.1f}m/s @ {matched.heading_deg:.0f}deg)"

    html_path = generate_ghost_race_html(entrants, wf, out, title=f"GliderBench 3D Ghost Race — {wlabel}", wind_label=wlabel)
    typer.echo(f"3D Ghost Race written to {html_path}")


@app.command("dashboard")
def dashboard_cmd(
    runs_dir: Path = typer.Option(Path("agent_runs"), "--runs-dir", "-r", help="Directory containing evaluated agent runs."),
    out: Path = typer.Option(Path("dashboard_out"), "--out", "-o", help="Output directory for dashboard.html and ghost race."),
    seed_id: int = typer.Option(12, "--seed-id", help="Held-out seed ID for auto-generated 3D Ghost Race."),
    include_baseline: bool = typer.Option(True, "--include-baseline/--no-baseline", help="Include examples/classic_balsa.yaml in the Ghost Race."),
) -> None:
    """Build an interactive HTML Leaderboard Dashboard with failure-mode tags, learning curves, and 3D Ghost Race."""
    extras = [("classic_balsa (ref)", Path("examples/classic_balsa.yaml"))] if include_baseline else []
    dash_path = generate_leaderboard_dashboard(runs_dir, out, ghost_race_seed_id=seed_id, extra_designs=extras)
    typer.echo(f"Leaderboard Dashboard written to {dash_path}")


@app.command("sweep")
def sweep_cmd(
    config: Path = typer.Argument(..., exists=True, readable=True, help="YAML model sweep roster (see examples/sweep_roster.yaml)."),
    out: Path = typer.Option(Path("sweep_runs"), "--out", "-o", help="Output directory for sweep runs & dashboard."),
    resume: bool = typer.Option(True, "--resume/--no-resume", help="Reuse a finished run only if it was produced by this exact configuration and simulator."),
    on_mismatch: str = typer.Option("rerun", "--on-mismatch", help="What to do with a finished run whose configuration or simulator fingerprint differs: rerun (keep the old one under a _stale name), error, or skip (leave it out of this sweep)."),
) -> None:
    """Run a batch multi-model GliderBench sweep from YAML config and compile the leaderboard dashboard."""
    if on_mismatch not in ("rerun", "error", "skip"):
        raise typer.BadParameter("--on-mismatch must be 'rerun', 'error', or 'skip'")
    try:
        dash = run_model_sweep(config, out_dir=out, resume=resume, on_mismatch=on_mismatch, verbose=True)
    except (ConfigError, PrivateSeedsUnavailable) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=2) from None
    typer.echo(f"Sweep complete. Dashboard: {dash}")


private_seeds_app = typer.Typer(help="Manage the evaluator-side private test seeds.", no_args_is_help=True)
app.add_typer(private_seeds_app, name="private-seeds")


@private_seeds_app.command("init")
def private_seeds_init_cmd(
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="Where to write the seed file (default: the evaluator directory)."),
    force: bool = typer.Option(False, "--force", help="Replace an existing seed file. Earlier test-split results stop being comparable."),
) -> None:
    """Draw a fresh private test split from OS randomness and store it evaluator-side.

    The file never belongs in the repository or in an image: keep it with whoever runs the
    official evaluation.
    """
    target = out or private_seeds_path()
    if target.exists() and not force:
        typer.echo(f"{target} already exists. Pass --force to replace it (earlier test-split results stop being comparable).", err=True)
        raise typer.Exit(code=1)
    write_private_test_seeds(target, generate_private_test_seeds())
    typer.echo(f"Wrote 30 private test seeds to {target}")


@private_seeds_app.command("status")
def private_seeds_status_cmd() -> None:
    """Say whether the private test split is available here, without printing the seeds."""
    from gliderbench.seeds import seed_set_fingerprint

    try:
        seeds = get_eval_seeds(track="standard", split="test")
    except PrivateSeedsUnavailable as exc:
        typer.echo(str(exc))
        raise typer.Exit(code=1) from None
    typer.echo(f"{len(seeds)} private test seeds at {private_seeds_path()} (fingerprint {seed_set_fingerprint(seeds)})")


sandbox_app = typer.Typer(help="Manage the sandbox the agent's run_python code runs in.", no_args_is_help=True)
app.add_typer(sandbox_app, name="sandbox")


@sandbox_app.command("build")
def sandbox_build_cmd() -> None:
    """Build the Docker image for the `docker` Python sandbox (Python, numpy and PyYAML only)."""
    from gliderbench.sandbox import DOCKER_IMAGE, SandboxUnavailable, build_docker_image

    try:
        build_docker_image()
    except SandboxUnavailable as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"Built {DOCKER_IMAGE}. Runs with --python-sandbox auto will now use it.")


@sandbox_app.command("ensure")
def sandbox_ensure_cmd() -> None:
    """Make the sandbox image present: keep it, pull it, or build it (GLIDERBENCH_SANDBOX_IMAGE names it)."""
    from gliderbench.sandbox import DOCKER_IMAGE, SandboxUnavailable, ensure_docker_image

    try:
        outcome = ensure_docker_image()
    except SandboxUnavailable as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"{DOCKER_IMAGE}: {outcome}.")


@sandbox_app.command("status")
def sandbox_status_cmd() -> None:
    """Show which Python sandbox `--python-sandbox auto` would use on this machine."""
    from gliderbench.sandbox import DOCKER_IMAGE, docker_image_available, resolve_backend

    typer.echo(f"Docker image {DOCKER_IMAGE}: {'available' if docker_image_available() else 'not built'}")
    typer.echo(f"auto -> {resolve_backend('auto')}")


def _write_comparison_html(cards: list[EvalScorecard], out_path: Path) -> Path:
    """Write a clean standalone HTML leaderboard comparison table."""
    rows_html = []
    for rank, c in enumerate(cards, start=1):
        rows_html.append(
            "<tr>"
            f"<td>{rank}</td>"
            f"<td><strong>{html.escape(c.design_name)}</strong></td>"
            f"<td>{'PASS' if c.valid else 'FAIL'}</td>"
            f"<td><strong>{c.primary_score_m:.2f} m</strong></td>"
            f"<td>{c.median_distance_m:.2f} m</td>"
            f"<td>{c.std_distance_m:.2f} m</td>"
            f"<td>{c.min_distance_m:.2f} m</td>"
            f"<td>{c.max_distance_m:.2f} m</td>"
            f"<td>{c.structural_failure_rate * 100:.1f}%</td>"
            f"<td>{c.mean_effective_glide_ratio:.2f}</td>"
            f"<td>{c.rms_lateral_drift_m:.2f} m</td>"
            "</tr>"
        )
    first = cards[0] if cards else None
    heading = f"{first.n_seeds} seeds, {first.track} track, {first.split} split" if first else "no designs"
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>GliderBench Leaderboard Comparison</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: #0b1017; color: #e6edf5; margin: 28px; }}
  h1 {{ font-size: 20px; margin-bottom: 16px; }}
  table {{ width: 100%; border-collapse: collapse; background: #131b26; border: 1px solid #243246; border-radius: 8px; overflow: hidden; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #243246; text-align: right; font-size: 13px; }}
  th:nth-child(2), td:nth-child(2) {{ text-align: left; }}
  th {{ background: #1a2433; color: #8b9bb0; font-weight: 600; }}
  tr:hover {{ background: rgba(56, 189, 248, 0.08); }}
</style>
</head>
<body>
<h1>GliderBench — Multi-Seed Leaderboard Comparison ({html.escape(heading)})</h1>
<table>
  <thead>
    <tr>
      <th>#</th><th>Design</th><th>Valid</th><th>Mean Score</th><th>Median</th>
      <th>Std</th><th>Min</th><th>Max</th><th>Break Rate</th><th>Mean L/D_eff</th><th>RMS |y|</th>
    </tr>
  </thead>
  <tbody>
    {"".join(rows_html)}
  </tbody>
</table>
</body>
</html>
"""
    out_path.write_text(doc, encoding="utf-8")
    return out_path


if __name__ == "__main__":
    app()
