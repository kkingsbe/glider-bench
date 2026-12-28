# GliderBench

How far can an AI agent fly a glider it designed itself? GliderBench gives the agent a
design file, a launch speed and angle to choose, and a limited number of practice throws.
The agent reads telemetry and revises its design. The evaluator then flies the submitted
glider through the same set of winds as its competitors.

**SoarSim** simulates six-degree-of-freedom flight, aerodynamic loads, structural failures
and wind. **Mission Control** queues model runs, shows tool calls and flight replays, and
compares results by class. You can also fly and score a design without a model or a web server.

[First flight](#first-flight) · [Reference scores](#reference-scores) · [Mission Control](#mission-control) · [Run an agent](#run-an-agent) · [Protocol](#evaluation-protocol--integrity) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## First flight

Install [uv](https://docs.astral.sh/uv/) and run these commands from the repository root.
The checkout pins Python 3.11 and locks the Python dependencies. This example needs no
API key, Node.js or Docker.

```sh
uv sync --locked
uv run soarsim validate examples/reference_chuck_v2.yaml
uv run soarsim fly examples/reference_chuck_v2.yaml --wind calm --out runs/first
uv run gliderbench eval examples/reference_chuck_v2.yaml --class chuck --out eval_out/chuck
```

Open `runs/first/telemetry.csv` to inspect the practice flight. The evaluation takes
longer because it flies the glider and its starter through 20 winds. Look for a primary
score of about **33.79 m** in `eval_out/chuck/scorecard.md`. The same directory contains
a JSON scorecard and HTML replays. The replays load Three.js from a CDN.

To change the airframe, copy an [example](examples/) and try changing one dimension or
the launch angle. The [box-wing walkthrough](docs/design-v2/README.md) explains how
points, joints, members and surfaces fit together. See the [physics validation report](docs/PHYSICS_VALIDATION_V2.md)
and [model assumptions](docs/design-v2/assumptions.md) for the limits of the simulation.
Scores describe simulated flights only.

## Reference scores

Benchmark **4** uses design format **2** by default. The table compares each class's
starter with a hand-built reference on the public `standard/val` split. Higher is better.
The primary score averages downrange distance in metres, with negative distances clipped
to zero. The separate intact score counts a flight with a broken airframe as zero.

| Class | Construction | Starter | Reference design |
| --- | --- | ---: | ---: |
| `open` | Any supported method | 23.24 m | [56.14 m](examples/reference_open_v2.yaml) |
| `chuck` | Solid balsa sheet | 5.93 m | [33.79 m](examples/reference_chuck_v2.yaml) |
| `built_up` | Ribs and covering | 23.24 m | [42.73 m](examples/reference_built_up_v2.yaml) |
| `foamie` | Foam sheets, plates or cores | 8.38 m | [34.55 m](examples/reference_foamie_v2.yaml) |
| `printed` | PLA or LW-PLA shells | 29.70 m | [44.44 m](examples/reference_printed_v2.yaml) |

[Class rules](docs/design-v2/README.md#classes) · [Full calibration](calibration_out/v2/calibration_report.md) · [Packaged scores](src/gliderbench/data/class_references.json) · [Version history](ROADMAP_V2.md)

Run `uv run gliderbench calibrate-v2` from a checkout to regenerate the table and
packaged reference scores. Compare agents only within matching versions, classes,
starting conditions, budgets and evaluation splits.

## Mission Control

**Keep the server private.** Anyone with access can operate it, use saved model
credentials and launch jobs. The UI has no login. Both options below publish on
loopback by default. Read [SECURITY.md](SECURITY.md) before opening access to others.

### From source

With Node.js 24 installed, build the interface and start the Python server.

```sh
npm --prefix frontend ci
npm --prefix frontend run build
uv run gliderbench ui --runs-dir agent_runs
```

Open [Mission Control](http://127.0.0.1:8770/) and add an OpenAI-compatible endpoint
under **Endpoints**. Keep this terminal running to watch CLI runs. For hot reload
and the UI test commands see [frontend/README.md](frontend/README.md).

### With Docker Compose

Use Docker with Compose v2. The app builds the UI and uses the Docker socket to start
sibling containers for agent Python. This grants the app control of the Docker daemon.
Use a trusted checkout and a dedicated machine for untrusted workloads.

```sh
docker compose up -d --build
docker compose run --rm app eval /app/examples/reference_chuck_v2.yaml --class chuck --out /data/eval_out/chuck
```

Open [Mission Control](http://127.0.0.1:8770/). The default data directory is `./data`
on the host. Stop the stack with `docker compose down`. Copy [.env.example](.env.example)
to `.env` for optional port, data directory and file ownership settings. A host model
server is reachable from the container at `http://host.docker.internal:8888/v1` if it
listens on an address accessible from the Docker bridge.

## Run an agent

Start a tool-calling model on a trusted OpenAI-compatible server. Set `OPENAI_API_KEY`
in your environment only if that server needs it. The CLI sends any key in that variable
to the selected server. Use `--model` to specify the model if auto-detection is unavailable.

```sh
uv run gliderbench run-agent --base-url http://localhost:8888/v1 --class chuck --mode iterative --starting-design starter --no-python --out agent_runs/chuck_01 --live-ui
```

This gives the agent 20 practice flights and access to the telemetry query tool.
`--live-ui` prints a link to the separately running server. To start from a blank file
set `--starting-design blank` and choose a fresh output directory. To enable Python
analysis, run `uv run gliderbench sandbox build` and replace `--no-python` with
`--python-sandbox docker`.

Other ways to compare designs and runs include a ghost race in one wind, an HTML
dashboard and a resumable [sweep roster](examples/sweep_roster.yaml). Edit the roster
for your servers, credentials and budget before starting a sweep. The example
requires the Docker sandbox image unless you set `no_python: true`.

```sh
uv run gliderbench ghost-race examples/reference_open_v2.yaml examples/reference_built_up_v2.yaml --wind crosswind --out replays/race.html
uv run gliderbench dashboard --runs-dir agent_runs --out dashboard_out
uv run gliderbench sweep examples/sweep_roster.yaml --out sweep_runs --resume
```

## Evaluation Protocol & Integrity

| Mode | Default practice flights |
| --- | ---: |
| `iterative` | 20 |
| `sample_efficient` | 5 |
| `one_shot` | 0 |

The standard track has 20 public validation winds and an optional private test split.
The `thermal` track uses 12 soaring winds. Add `--noisy-sensors` to simulate sensor
noise and withhold direct angle of attack and sideslip. Record these choices when
sharing results.

### What the agent can reach

The agent can use `list_files`, `read_file`, `write_file`, `run_soarsim`, `query_telemetry` and optionally `run_python`. Files stay in the workspace. `run_soarsim` runs the evaluator's CLI with checked arguments and keeps the workspace off the import path. The Python sandbox excludes the simulator and this package.

| `--python-sandbox` | What it is | Use it for |
| :--- | :--- | :--- |
| `docker` | A container with networking disabled, a read-only root and a writable workspace. Includes Python, NumPy and PyYAML. | Runs with Python enabled. Compose selects this backend. |
| `jail` | A local interpreter with a scrubbed environment and an audit hook that restricts imports, files, processes and networking. | Trusted development only. An audit hook provides limited isolation. |
| `auto` (CLI default) | Tries Docker if available and can fall back to `jail`. | Trusted development only. |

The evaluator keeps the ledger, a separate record of every test flight and the frozen submission outside the workspace. The run summary's `integrity` block reports the sandbox used, denied access attempts, ledger restorations and rejected tool calls.

### Flight telemetry

Each `uv run soarsim fly design.yaml --wind calm --out runs/run_01` writes the exact as-flown `design.yaml`, `telemetry.csv` and `events.json` together. Use a new output directory to keep each set. Reusing a flight directory replaces the workspace copies. The separate evaluator records remain intact.

At 50 Hz, `x, y, z` track the center of gravity in metres along fixed field axes (downrange, left, up). `vx, vy, vz` are ground velocities in m/s in those same axes. Roll, pitch and yaw describe attitude in degrees. `p_dps, q_dps, r_dps` are rates about the aircraft's forward, right and down axes. Airspeed, angle of attack and sideslip refer to the air at the CG. Noisy flights leave both air angles blank. The [workspace guide](src/gliderbench/workspace.py) gives the rotation order, sign conventions, loads and event definitions.

The agent can read a flight with `query_telemetry` even when Python is disabled. For example, this request selects every fifth sample in the first two seconds and includes the last sample in that window.

```json
{"path":"runs/run_01","columns":["x","y","z","pitch_deg"],"start_s":0,"end_s":2,"stride":5}
```

The tool reads the workspace CSV without flying again. It returns whole rows with `t` first, preserves blank readings and provides `next_offset` when another page is available. Pass that value as `offset` with the same filters. Wind vectors and diagnostic labels are left for the agent to infer.

### Submissions

`soarsim submit` freezes the submitted bytes outside the workspace and locks the session: no further flights, no second submission. That frozen copy is what gets scored. If the agent never submits, the design it left behind is scored and labelled `recovered` (with the reason: `turn_limit` or `agent_stopped`), never as a submission. Leaderboards report the submission rate next to the scores.

### Conditions and rankings

`gliderbench.config.resolve_run_config` is the single place a mode, budget, track, split, sensor setting, construction class, tool set, turn limit and starting design are resolved. Contradictions are refused before anything runs (for example `one_shot` with a flight budget, or the `test` split on a track that has none). Those resolved conditions are saved with every run, and the dashboard builds one leaderboard per distinct set of conditions. Nothing is ranked across them.

### Design schema and starting design

Every agent receives the complete `design.yaml` reference in the first model request, for both starter and blank runs. The field tables come from the simulator's Pydantic models and include types, defaults and bounds. The reference also explains placement, attachment, construction and launch checks. The task states any construction class required for that run.

The workspace copy in `DESIGN_SCHEMA.md` matches the prompt. A default `read_file` call returns the entire generated reference, even when it exceeds the normal line or character limits. Explicit line ranges still work. Other files and edited copies retain the normal limits. When reusing a workspace, `provision` reports a stale schema before writing a new ledger. Choose a fresh directory to preserve the old files or use `--overwrite` to replace them.

New workspaces use `schema_version: 2`. [The starter](src/gliderbench/starter_v2.yaml) is a conventional glider. The [box wing](docs/design-v2/design.yaml) is a separate test fixture and never appears in the agent brief.

Use `--design-version 1` on `provision` or `run-agent`, `design_version: 1` in a sweep, or **v1 · Legacy** in Mission Control to reproduce a legacy run. Standalone commands recognize unversioned v1 designs automatically. Within a run the selected format is enforced for validation, flight, submission and recovery. Scores, starter comparisons and sweep resume use the selected version. Keep historical results separate from v2.

`starting_design` is independent of the flight-budget mode:

- `starter` (default) — the workspace contains the working `starter_glider` design to inspect and improve.
- `blank` — the workspace has no `design.yaml`; the agent creates the design from `DESIGN_SCHEMA.md`.

The starting condition is part of `conditions` and of the run and prompt fingerprints, so blank and starter-conditioned runs get separate leaderboards and a sweep will not resume across them. Set it with `--starting-design` on `run-agent` or `provision`, `starting_design: blank` in a sweep roster, or a class row's Starting design toggles in Mission Control's New run dialog. A blank run that ends without creating a design is scored as invalid (zero) with submission kind `none`; it is never silently treated as a recovered design.

### Queueing a grid

Mission Control's New run dialog has a row per class. Tick a class and switch on its modes and starting designs: one submission queues every combination, for every model picked. Repeats and the flight budget apply to the whole grid, and one-shot runs always get a budget of 0. Each repeat goes through the whole grid before the next begins, so stopping early leaves complete passes.

Undo on the "Queued" message takes back that submission, and **Clear queue** under "Up next" removes every waiting run. Neither stops a run that has started.

Runs without a name of their own are named `<model>[_<class>]_<mode>[_blank]_<nn>`, for example `qwen4_foamie_iter_blank_01`. The class is left out for Open, and `blank` for the starter design. Names are at most 64 characters, so a long model name is shortened.

### Model settings

A run can say how its model is loaded and sampled. The settings are the ones in the Run settings panel of Unsloth Studio: context length, LoRA adapter, KV cache dtype, GPU memory (default or manual layers), VRAM budget, vision, speculative decoding, parallel slots, batch and micro-batch size, tensor parallelism, reasoning budget and message, chat template, mmap/mlock, checkpoints, cache RAM, extra `llama-server` arguments, plus sampling (temperature, top-p, top-k, min-p, repetition and presence penalty, seed).

- **Mission Control:** each model in the New run dialog has a Settings button. "Start from" lists presets saved in Mission Control and, on an Unsloth Studio endpoint, the settings Studio saved for that model, Studio's own presets, and the settings saved for other models. "Save as preset" keeps a config in `$GLIDERBENCH_HOME/model_presets.json`. Endpoints and their API keys are kept beside it in `endpoints.json`. `GLIDERBENCH_HOME` defaults to `.gliderbench/` in the directory `gliderbench ui` is started from (git-ignored here).
- **CLI:** `gliderbench run-agent --model-config cfg.json` (the file is the config object; see `gliderbench/model_config.py` for the keys).
- **Sweeps:** a `model_config:` mapping under `defaults` or one model in the roster.

A config is sparse: a key that is absent is left to the server. With no load settings the run sends none and the server loads the model its own way (Unsloth Studio then uses the settings saved there). With any load setting the worker calls Studio's `POST /v1/load` before the first turn with exactly that config, and nothing is taken from Studio's saved settings; a refused load fails the run with the server's reason before any turn is taken. Load settings need an Unsloth Studio endpoint. Sampling settings are sent with every request and work on any OpenAI-compatible endpoint; a config's temperature overrides the run-wide one. The VRAM budget is a setting of the whole Studio server, and a run that sets it leaves it set. A non-empty config is recorded in `run.json` and is part of the run fingerprint, so a sweep will not resume across different model settings.

### Cost

Every run records each model call's token usage and the time spent waiting on the model (`usage.json`). If its endpoint has a cost mode set, the run also records a dollar cost (`cost` in `live_state.json` and `run_summary.json`).

- **API tokens** (cloud models): tokens × the endpoint's per-model prices, in $ per 1M tokens. Input, output, cache-read and cache-write prices are set separately; a blank cache price falls back to the input price. When the provider reports its own charge (OpenRouter's `usage.cost`), that number is used, and the price-table figure is kept beside it.
- **Electricity** (local models): seconds the model spent answering × watts × $/kWh. Simulator and evaluation time are not counted. Watts are set per endpoint and can be overridden per model. $/kWh is one app-wide setting that an endpoint can override.

Set these in Mission Control → Manage endpoints → Cost. **Prefill prices** fills empty rows from a bundled snapshot of LiteLLM's price table; check those prices against your provider. When a run starts it copies its endpoint's rates into `run.json` (`cost_config`, `cost_rates`), so a later price edit never changes a past run's cost.

The CLI takes `--endpoint <profile>` and/or `--cost file.json`. A sweep roster entry takes `endpoint:` and/or an inline `cost:` block (see `examples/sweep_roster.yaml`). Cost settings are not part of the fingerprint.

Token counts are only ever what the server reported; nothing is estimated with a tokenizer. Every streamed request asks for usage (`stream_options.include_usage`). A server that rejects that field is asked again without it. The cost is reported as one of these:

- **Unknown (—):** a model has no price, or a call finished without reporting usage. The run shows a warning.
- **Lower bound (≥):** a call was cut off mid-stream (the run was stopped, or the connection dropped). The provider still bills it.
- **Left out of leaderboard costs:** a run with unknown cost is left out of the dashboard's cost figures, not counted as $0. "n/N priced" says how many runs those figures cover.

The dashboard shows each model's mean cost per run, score per dollar, mean tokens and model time. Its cost-vs-score chart marks the models no other model beats on both cost and score. The brochure's historical cost column comes from the two pilot runs listed in `tools/landing_cost_data.py`. Their private run directories are unnecessary for building the UI.

### Private test split

Public validation works immediately. To run a private evaluation, create a split once on
the evaluator and keep using that same file. Each initialization draws 30 new winds, so
two people who initialize separately will get different scores. Compare the fingerprint
printed by `status`. It omits the seeds.

```sh
uv run gliderbench private-seeds init
uv run gliderbench private-seeds status
uv run gliderbench eval examples/reference_chuck_v2.yaml --class chuck --split test --out eval_out/private
```

The CLI uses `.evaluator/private_test_seeds.json` by default. Set
`GLIDERBENCH_PRIVATE_SEEDS` to use an existing evaluator file. For Compose, use the
following commands after building the app. The split persists in
`./data/evaluator/private_test_seeds.json` on the host by default.

```sh
docker compose run --rm app private-seeds init
docker compose run --rm app private-seeds status
```

Keep the split and evaluation outputs private. Scorecards and replays can contain wind
details. A missing split stops `--split test`. Benchmark 4 also rejects older splits
with mean winds above 3 m/s at 10 m. Back up the old file before intentionally replacing
it with `private-seeds init --force`.

### Scores

The primary score is unchanged: mean `max(0, x_land)` over the seeds. Reported alongside it:

- **Improvement over starter**: per-seed difference against the unmodified starter on the same seeds, with a bootstrap 95% confidence interval and a better/worse seed count. An interval that includes zero means the design is not distinguishable from the starter on that seed set.
- **Paired comparisons between designs**: `gliderbench compare` reports each design against the leader the same way.
- **Intact landing distance**: the same mean with every structurally failed flight counted as zero.
- **Optimization efficiency**: the held-out score of the design the agent held after 1, 5, 10 and 20 test flights (`eval/efficiency.json`; skip with `--no-efficiency`).
- **Run-to-run variation**: set `repeats: 5` (or more) in a sweep roster; the dashboard reports each model's mean, standard deviation and range over its runs.

The run page in Mission Control replays all 20 held-out flights: use the Held-out switch under the 3D view, or click a row in the Scorecard tab. A run saves them in `eval/flights/` as they land. Runs from before that are flown again when you open a flight, from the design and seed that were scored. It is shown only if it lands where the scorecard says, because the simulator may have changed since.

Every flight records how it ended: `ground_contact`, `time_limit` (still airborne when the simulation stopped), `numerical_failure` or `airframe_destroyed`. Only a ground contact is logged as one. A flight that reaches the time limit keeps the distance covered by then; a numerical failure scores zero. The scorecard counts each kind.

### Sweeps

`gliderbench sweep --resume` reuses a finished run only if its configuration fingerprint (model, endpoint, conditions, sampling settings, prompts) and its simulator and seed-set fingerprint match what the roster asks for now. A run that no longer matches is kept under `_stale_<name>_<time>` and run again (`--on-mismatch error` or `skip` change that).

## Project resources

- [Contributing and running the tests](CONTRIBUTING.md)
- [Security and deployment](SECURITY.md)
- [Legacy v1 results](docs/results-v1.md) and [v1 physics validation](docs/PHYSICS_VALIDATION.md)
- [MIT license](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md)
