# GliderBench

**GliderBench** is a physics-grounded agentic engineering benchmark where AI agents design a hand-launched glider and specify its launch velocity and elevation angle to maximize downrange flight distance (`+x`) through seeded, turbulent 3D wind fields.

Unlike static Q&A or pass/fail coding benchmarks, GliderBench offers **continuous engineering headroom**, couples **3D aerodynamics + 6-DoF dynamic stability + structural mechanics + launch trajectory optimization**, and isolates agents inside a neutral engineering workspace (`soarsim`) that returns only raw flight-logger sensor telemetry and physical break logs—preventing eval-awareness heuristics.

---

## Key Capabilities

- **Design v2** lets an agent connect physical members, joints and lifting surfaces at named points. The same format describes open frames, asymmetric layouts and closed structures. See the [box-wing walkthrough](docs/design-v2/README.md).
- **Three Construction Classes:**
  - `balsa_rib` — built-up balsa ribs, LE/TE strips, balsa/spruce/carbon spars, and tissue/film covering
  - `foamboard` — 5 mm paper-faced foamboard folded/flat/KFm construction (`roughness_cd_factor = 1.12`)
  - `printed_pla` — thin-walled 3D-printed PLA/LW-PLA shells (`>= 0.4 mm` wall) with internal ribs and spars
- **Two-Stage Physical & Structural Verification:**
  - *Stage 1 (Static):* 1.5 m × 1.5 m envelope, structural connectivity graph (no floating wings), internal spar-inside-airfoil clearance, NeuralFoil `analysis_confidence` anti-OOD airfoil guard, exact parallel-axis mass/CG/$3 \times 3$ inertia tensor, static self-weight droop guard, and a biomechanically grounded human throw limit $v_{\max}(m) = \sqrt{48 / (0.12 + m)}$.
  - In flight, v2 solves the connected beam frame at each RK4 step. Failed bonds and segments change load paths and the surviving airframe. The [joint assumptions](docs/design-v2/README.md#what-the-simulation-measures) are provisional and lack experimental calibration.
- **6-DoF aerodynamics and seeded wind** combine section polars, ground effect and turbulence. V2 couples strip wakes across surfaces. Legacy v1 retains its per-surface VLM calibration and parent-based failure model.
- **Complete Agent-Facing Design Schema:** Every workspace includes a generated `DESIGN_SCHEMA.md` covering every used field, type, default, bound and cross-field rule, independent of whether a starting glider is provided.
- **Two Starting Conditions:** `--starting-design starter` (default) seeds the starter `design.yaml`; `--starting-design blank` provides the schema and engineering brief but no `design.yaml`, so the glider is designed from scratch.
- **Multi-Track Evaluation & Public/Private Splits:**
  - Budget tracks: `iterative` ($N=20$), `sample_efficient` ($N=5$), `one_shot` ($N=0$)
  - Environmental tracks: `standard` (20-seed public `val` + 30-seed private `test` held evaluator-side, not in this package), `thermal` (12 soaring seeds), plus optional `--noisy-sensors` hard mode (noisy MEMS IMU/baro/GPS/pitot, no direct $\alpha/\beta$)
- **Live Mission Control Web UI & 3D Ghost-Race Viewer:** Stream agent reasoning traces, outputs, tool calls, live-updating 3D glider geometry, and side-by-side multi-model 3D Ghost Races directly in your browser.

---

## Historical v1 results (20 held-out `val` seeds)

| Entry | Type | Mass (g) | Primary Score (m) | Median (m) | Max (m) | Break Rate | Notes |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `examples/classic_balsa.yaml` | Reference Baseline | 163.0 | **29.31** | 28.94 | 79.59 | 0.0% | Polyhedral balsa/spruce/carbon |
| `examples/canard.yaml` | Reference Baseline | 151.6 | **27.13** | 29.54 | 49.28 | 0.0% | Canard configuration |
| `examples/optimized_ceiling.yaml` | DE Red-Team (4 dev profiles) | 98.1 | **23.33** | 23.42 | 54.63 | 15.0% | 0 exploit flags; dev-overfit punished |
| `examples/flying_wing.yaml` | Reference Baseline | 140.4 | **21.85** | 18.23 | 55.59 | 5.0% | Swept CST reflex airfoil |
| `Qwen4-35B-A3B` *(45-turn pilot)* | Local LLM (Unsloth Studio) | 98.3 | **21.82** | 21.94 | 43.61 | 10.0% | `calm-only-overfit`, `spar-snap`; never submitted (last design scored as a recovery) |
| `starter_glider` *(Floor)* | Untouched Workspace Starter | 89.2 | **20.80** | 21.09 | 29.13 | 5.0% | Untuned starter baseline |
| `LFM2.5-24B-A2B` *(45-turn pilot)* | Local LLM (Unsloth Studio) | 93.1 | **16.66** | 14.99 | 49.69 | 5.0% | Oversized V-fin (`weathercock-drift`); never submitted (last design scored as a recovery) |

See [docs/PHYSICS_VALIDATION.md](docs/PHYSICS_VALIDATION.md) for the standalone AeroSandbox VLM & Prandtl cross-validation report, and [ROADMAP.md](ROADMAP.md) for development history.

---

## Quickstart

### Local Python 3.11 (`uv`)
```bash
uv sync
# Mission Control's UI is built once from frontend/ (Node 24); a fresh clone has no UI until then
(cd frontend && npm ci && npm run build)
# Linux / macOS:
uv run pytest -v

# Windows PowerShell (if Low-Integrity ACL blocks .venv trampoline):
$env:PYTHONPATH = "$PWD\.venv\Lib\site-packages;$PWD\src"
python -m pytest -v
```

### Run an OpenAI-Compatible Agent with Live Mission Control
```bash
export OPENAI_API_KEY="your-key"

# Start an iterative run and open Live Mission Control at http://127.0.0.1:8770/
gliderbench run-agent \
  --base-url "http://localhost:8888/v1" \
  --mode iterative \
  --budget 20 \
  --track standard \
  --starting-design starter \
  --out ./agent_runs/my_model_run \
  --live-ui

# Same conditions, but with no starter design.yaml (the schema is still provided)
gliderbench run-agent \
  --base-url "http://localhost:8888/v1" \
  --mode iterative \
  --budget 20 \
  --starting-design blank \
  --out ./agent_runs/my_model_blank_run
```

### Standalone Mission Control, Dashboard, Batch Sweep & 3D Ghost Race
```bash
# Watch past and active runs live in your browser.
# Mission Control binds all interfaces (0.0.0.0) by default, so it is reachable on the LAN
# at http://<this-machine-ip>:8770/ (use --host 127.0.0.1 to keep it local-only).
gliderbench ui --runs-dir ./agent_runs --port 8770

# (Needs the UI built once: cd frontend && npm ci && npm run build. Docker images build it themselves.)

# Build the interactive HTML leaderboard dashboard + 3D Ghost Race
gliderbench dashboard --runs-dir ./agent_runs --out ./dashboard_out

# Race any 2+ gliders head-to-head in the exact same wind seed
gliderbench ghost-race examples/classic_balsa.yaml examples/canard.yaml examples/printed_lwpla_glider.yaml --wind crosswind --out ./replays/race.html

# Run a resumable multi-model YAML sweep (5 independent runs per model in the example roster)
gliderbench sweep examples/sweep_roster.yaml --out ./sweep_runs --resume
```

### Working on the UI
The Mission Control UI is React + TypeScript + Vite in `frontend/` (Node 24). `npm run build` there writes the bundle into `src/gliderbench/mission_control/static/`, which is git-ignored build output. For hot reload, start the server and the Vite dev server side by side:
```bash
gliderbench ui --runs-dir ./agent_runs --port 8770
cd frontend && npm ci
npm run dev        # http://localhost:5173, proxies /api and /brochure to http://127.0.0.1:8770
# Server on another port? MC_API_URL=http://127.0.0.1:8771 npm run dev
```
`npm run typecheck`, `lint`, `format:check`, `test` and `build` are what CI runs. The Python tests need neither Node nor a built UI.

### Docker Compose (Mission Control + sandboxed runs)
The image builds the UI itself; nothing to build by hand.
```bash
cp .env.example .env      # optional: port, file owner, model server URL
docker compose up -d      # pulls a release image, or builds this checkout if none is published
# Mission Control: http://localhost:8770/  (runs, endpoints and presets are kept in ./data)

# The CLI runs in the same image:
docker compose run --rm app eval /app/docs/design-v2/design.yaml --out /data/eval_out
```
The app starts each `run_python` sandbox as a sibling container through the mounted Docker socket (pulling or building the sandbox image on first start), so every run uses the `docker` sandbox. A model server on this machine is reachable as `http://host.docker.internal:<port>/v1`; on Linux it must listen on more than `127.0.0.1`.

To expose Mission Control through a token-managed Cloudflare Tunnel, set `CLOUDFLARE_TUNNEL_TOKEN` and `GLIDERBENCH_PUBLIC_URL=https://<public-host>` in `.env`, point the tunnel's public Hostname route at `http://app:8770` in the Cloudflare dashboard, and start `docker compose --profile tunnel up -d`. Use `app:8770`, not `localhost:8770`: inside the `cloudflared` container, localhost is cloudflared itself.

---

## Evaluation Protocol & Integrity

### What the agent can reach

The agent can use `list_files`, `read_file`, `write_file`, `run_soarsim`, `query_telemetry` and optionally `run_python`. Files stay in the workspace. `run_soarsim` runs the evaluator's CLI with checked arguments and keeps the workspace off the import path. The Python sandbox excludes the simulator and this package.

| `--python-sandbox` | What it is | Use it for |
| :--- | :--- | :--- |
| `docker` | Container with no network, a read-only root, only the workspace mounted; image has Python, numpy and PyYAML. Build once with `gliderbench sandbox build` (the compose stack does this for you). | Results you publish. This is the isolation boundary. |
| `jail` | Local interpreter in isolated mode, scrubbed environment, and an audit hook that refuses imports beyond the standard library, numpy and yaml, any file access outside the workspace, processes, and network. | Development. It stops every ordinary route and reports attempts, but a CPython audit hook is not proof against a deliberate interpreter exploit. |
| `auto` (default) | `docker` if the image is built, otherwise `jail`. | |

The evaluator keeps the ledger, a separate record of every test flight and the frozen submission outside the workspace. The run summary's `integrity` block reports the sandbox used, denied access attempts, ledger restorations and rejected tool calls.

### Flight telemetry

Each `soarsim fly design.yaml --wind calm --out runs/run_01` writes the exact as-flown `design.yaml`, `telemetry.csv` and `events.json` together. Use a new output directory to keep each set. Reusing a flight directory replaces the workspace copies. The separate evaluator records remain intact.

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

The dashboard shows each model's mean $ per run, score per dollar, mean tokens and model time, and a cost-vs-score chart that marks the models no other model beats on both cost and score. `python tools/landing_cost_data.py` regenerates the landing page's cost column from the runs' own records.

### Private test split

The 30 `test` seeds are not in the package. They are read from the file named by `GLIDERBENCH_PRIVATE_SEEDS`, or `.evaluator/private_test_seeds.json` (gitignored and dockerignored). Without that file, `--split test` stops with an explanation.

```bash
gliderbench private-seeds status          # is the split available here? (prints a fingerprint, never the seeds)
gliderbench private-seeds init            # draw a fresh private split from OS randomness
```

No held-out seed or practice profile has a mean wind above 3 m/s (measured at 10 m). A private seed file drawn before benchmark version 4 had winds of up to 6.5 m/s and is refused: draw a new one with `--force`.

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
