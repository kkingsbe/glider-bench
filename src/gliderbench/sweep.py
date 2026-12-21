"""Batch multi-model sweep runner (`gliderbench sweep`) with fingerprint-checked resume.

A finished run is reused only when it answers the question the sweep is asking now: its
configuration fingerprint (model, endpoint, mode, budget, track, split, sensors, class, tools,
turn and token limits, temperature, starting design and the prompts) and its simulator and
seed-set fingerprint must both match. Anything else is a result for a different experiment.

Cost: an entry (or `defaults`) can name a Mission Control endpoint profile with `endpoint:`
and/or carry an inline `cost:` block; see gliderbench.cost. Cost settings are not part of the
fingerprint, and a reused run keeps the cost it recorded.

`repeats: N` (in `defaults` or per model) runs a model N independent times, so the dashboard
can report run-to-run variation. Five or more is the recommendation for a published ranking.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import yaml

from gliderbench.agent_runner import _normalize_base_url, prompt_fingerprint, run_openai_agent
from gliderbench.config import RunConfig, evaluation_fingerprint, resolve_run_config, run_fingerprint, simulator_fingerprint
from gliderbench.cost import CostConfigError, cost_config_for
from gliderbench.dashboard import generate_leaderboard_dashboard

RECOMMENDED_REPEATS = 5


def _entry_config(merged: dict[str, Any]) -> RunConfig:
    return resolve_run_config(
        mode=merged.get("mode", "iterative"),
        flight_budget=merged.get("budget"),
        track=merged.get("track", "standard"),
        split=merged.get("split", "val"),
        noisy_sensors=bool(merged.get("noisy_sensors", False)),
        construction_class=merged.get("construction_class"),
        allow_python=not bool(merged.get("no_python", False)),
        max_turns=int(merged.get("max_turns", 100)),
        starting_design=str(merged.get("starting_design", "starter")),
        design_version=merged.get("design_version", 2),
    )


def _model_config(merged: dict[str, Any]) -> dict[str, Any] | None:
    """The roster entry's `model_config` (see gliderbench.model_config), validated; None when unset."""
    from gliderbench.model_config import normalize_model_config

    raw = merged.get("model_config")
    return normalize_model_config(raw) if raw is not None else None


def _cost_config(merged: dict[str, Any]) -> dict[str, Any] | None:
    """The entry's cost settings, frozen now: its `endpoint:` profile and/or inline `cost:` block."""
    return cost_config_for(merged.get("endpoint"), merged.get("cost"))


def _temperature(merged: dict[str, Any]) -> float:
    sampling = (_model_config(merged) or {}).get("sampling") or {}
    return float(sampling.get("temperature", merged.get("temperature", 0.6)))


def expected_fingerprints(merged: dict[str, Any], cfg: RunConfig) -> dict[str, str]:
    """The fingerprints a run of this roster entry would record, computed without running it."""
    from gliderbench.workspace import _build_readme, generate_task_prompt, starter_for
    from soarsim.schema_docs import schema_markdown

    task_prompt = generate_task_prompt(
        "<workspace>",
        flight_budget=cfg.flight_budget,
        mode=cfg.mode,  # type: ignore[arg-type]
        track=cfg.track,  # type: ignore[arg-type]
        noisy_sensors=cfg.noisy_sensors,
        starting_design=cfg.starting_design,
        design_version=cfg.design_version,
        construction_class=cfg.construction_class,
    )
    readme = _build_readme(
        cfg.flight_budget,
        track=cfg.track,  # type: ignore[arg-type]
        noisy_sensors=cfg.noisy_sensors,
        starting_design=cfg.starting_design,
        design_version=cfg.design_version,
        construction_class=cfg.construction_class,
    )
    prompt_fp = prompt_fingerprint(
        allow_python=cfg.allow_python,
        task_prompt=task_prompt,
        readme_text=readme,
        schema_text=schema_markdown(cfg.design_version),
        starter_text=starter_for(cfg.design_version, cfg.allowed_construction) if cfg.starting_design == "starter" else "",
    )
    return {
        "run": run_fingerprint(
            cfg,
            model=merged.get("model"),
            base_url=_normalize_base_url(str(merged["base_url"])),
            temperature=_temperature(merged),
            max_tokens=int(merged.get("max_tokens", 4096)),
            prompt_fingerprint=prompt_fp,
            model_config=_model_config(merged),
        ),
        "simulator": simulator_fingerprint(),
        "evaluation": evaluation_fingerprint(cfg.track, cfg.split),
        "prompt": prompt_fp,
    }


def resume_mismatch(summary: dict[str, Any], expected: dict[str, str]) -> str | None:
    """Why a saved run cannot stand in for the requested one, or None when it can."""
    saved = summary.get("fingerprints")
    if not isinstance(saved, dict) or not saved:
        return "the saved run has no configuration fingerprint (it predates fingerprinting)"
    reasons = []
    if saved.get("run") != expected["run"]:
        reasons.append("the run configuration differs")
    if saved.get("simulator") != expected["simulator"]:
        reasons.append("the simulator or scoring code differs")
    elif saved.get("evaluation") != expected["evaluation"]:
        reasons.append("the evaluation seed set differs")
    return "; ".join(reasons) or None


def run_model_sweep(
    config_path: str | Path,
    *,
    out_dir: str | Path = "sweep_runs",
    resume: bool = True,
    on_mismatch: str = "rerun",
    verbose: bool = True,
) -> Path:
    """Execute a YAML roster of local/API models sequentially with resume support and compile dashboard.

    ``on_mismatch`` decides what happens to a finished run whose fingerprints do not match the
    roster: ``rerun`` moves it aside under ``<name>__stale_<time>`` and runs again, ``error``
    stops the sweep, ``skip`` leaves it alone and out of this sweep's results.
    """
    if on_mismatch not in ("rerun", "error", "skip"):
        raise ValueError(f"on_mismatch must be 'rerun', 'error' or 'skip', got {on_mismatch!r}")
    cfg_doc = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    if not isinstance(cfg_doc, dict) or not isinstance(cfg_doc.get("models"), list):
        raise ValueError("Sweep config YAML must contain a `models` list.")

    defaults: dict[str, Any] = cfg_doc.get("defaults") or {}
    root = Path(out_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)

    # Resolve and validate the whole roster before the first model call: a contradiction in
    # the last entry should not surface after hours of earlier runs.
    plan: list[tuple[str, dict[str, Any], RunConfig]] = []
    for entry in cfg_doc["models"]:
        merged = {**defaults, **entry}
        name = str(entry["name"])
        cfg = _entry_config(merged)
        try:
            _cost_config(merged)  # an unknown profile or a bad price fails now, not mid-sweep
        except CostConfigError as exc:
            raise ValueError(f"'{name}': {exc}") from None
        repeats = int(merged.get("repeats", 1))
        if repeats < 1:
            raise ValueError(f"'repeats' must be >= 1 for '{name}', got {repeats}")
        if repeats == 1:
            plan.append((name, merged, cfg))
        else:
            plan.extend((f"{name}__r{i:02d}", merged, cfg) for i in range(1, repeats + 1))
        if verbose and repeats < RECOMMENDED_REPEATS:
            print(
                f"[sweep] '{name}': {repeats} run(s). Run-to-run variation needs repeats; "
                f"use `repeats: {RECOMMENDED_REPEATS}` or more for a ranking you publish.",
                flush=True,
            )

    skipped_stale: list[str] = []
    for run_name, merged, cfg in plan:
        run_out = root / run_name
        summary_file = run_out / "run_summary.json"

        if resume and summary_file.exists():
            try:
                saved = json.loads(summary_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                saved = {}
            why = resume_mismatch(saved if isinstance(saved, dict) else {}, expected_fingerprints(merged, cfg))
            if why is None:
                if verbose:
                    print(f"[sweep] Reusing '{run_name}' (configuration and simulator fingerprints match)", flush=True)
                continue
            if on_mismatch == "error":
                raise RuntimeError(
                    f"Saved run '{run_name}' does not match this sweep: {why}. "
                    "Use --on-mismatch rerun to run it again, or --on-mismatch skip to leave it out."
                )
            if on_mismatch == "skip":
                if verbose:
                    print(f"[sweep] Leaving out '{run_name}': {why}", flush=True)
                skipped_stale.append(run_name)
                continue
            stale = root / f"_stale_{run_name}_{time.strftime('%Y%m%d_%H%M%S')}"
            run_out.rename(stale)
            if verbose:
                print(f"[sweep] '{run_name}' is stale ({why}); kept as {stale.name}, running again", flush=True)

        api_key = merged.get("api_key")
        if not api_key and merged.get("api_key_env"):
            api_key = os.environ.get(str(merged["api_key_env"]))

        if verbose:
            print(f"[sweep] Starting '{run_name}' ({merged.get('model')} @ {merged.get('base_url')})", flush=True)

        run_openai_agent(
            base_url=str(merged["base_url"]),
            api_key=api_key,
            model=merged.get("model"),
            out_dir=run_out,
            mode=cfg.mode,  # type: ignore[arg-type]
            flight_budget=cfg.flight_budget,
            track=cfg.track,  # type: ignore[arg-type]
            split=cfg.split,  # type: ignore[arg-type]
            noisy_sensors=cfg.noisy_sensors,
            allowed_construction=cfg.allowed_construction,
            starting_design=cfg.starting_design,
            design_version=cfg.design_version,
            max_turns=cfg.max_turns,
            temperature=float(merged.get("temperature", 0.6)),
            max_tokens=int(merged.get("max_tokens", 4096)),
            allow_python=cfg.allow_python,
            stream=not bool(merged.get("no_stream", False)),
            verbose=verbose,
            python_sandbox=str(merged.get("python_sandbox", os.environ.get("GLIDERBENCH_PYTHON_SANDBOX", "auto"))),
            efficiency=bool(merged.get("efficiency", True)),
            model_config=_model_config(merged),
            cost_config=_cost_config(merged),
        )

    dash_path = generate_leaderboard_dashboard(root, root / "_dashboard", exclude=skipped_stale)
    if verbose:
        print(f"[sweep] Leaderboard dashboard written to {dash_path}", flush=True)
    return dash_path
