# GliderBench v1 roadmap (archived)

This document records the original experiments. See the [current README](README.md)
for installation, scoring and private seed handling, and the [v2 roadmap](ROADMAP_V2.md)
for later changes.

## Current Status (v1 Complete & Verified)

- [x] Core physics engine (`soarsim`): built-up balsa multi-surface schema, arbitrary raw/CST/NACA airfoils with NeuralFoil confidence guard + $360^\circ$ Viterna polars, hybrid AeroSandbox 3D VLM pre-pass + vectorized 6-DoF quaternion RK4 strip theory.
- [x] Two-stage verification: Stage 1 static verifier (1.5 m × 1.5 m envelope, connectivity graph, internal spar fit, exact mass/CG/inertia tensor, mass-coupled human throw curve) + Stage 2 dynamic tip-to-root bending stress monitor with mid-flight panel detachment.
- [x] Seeded 3D wind field: mean wind + power-law boundary-layer shear + coherent 3D Dryden/Fourier turbulence.
- [x] Standalone interactive 3D Three.js replay viewer (`soarsim.viewer`) with synced telemetry charts and live 3D wind vectors.
- [x] Anti-eval-awareness engineering workspace & CLI (`soarsim`) + outer 20-seed harness (`gliderbench`) supporting iterative (`N=20`, default 100 max turns) and one-shot (`N=0`) modes.
- [x] OpenAI-compatible LLM agent runner (`gliderbench run-agent`) validated live against Unsloth Studio (`Qwen4-35B-A3B`: 21.82 m, `LFM2.5-24B-A2B`: 16.66 m; reference `examples/classic_balsa.yaml`: 29.33 m).
- [x] Full verification suite: 32/32 `pytest` checks passing.

---

## Phase 1 — Physics Hardening, Red-Teaming & Ceilings

*Highest ROI next step: close simulator loopholes before scaling up model evaluations.*

- [x] **Black-box optimizer red-teaming (CMA-ES / differential evolution):** Hammer the design space with automated evaluations (`gliderbench redteam`) to surface any physics or verifier exploits and patch them.
- [x] **Aeroelastic deflection & torsional stiffness check:** Enforce a static self-weight droop bound in Stage 1 and dynamic Euler-Bernoulli tip-deflection check in Stage 2.
- [x] **Ground-effect modeling:** Add near-ground induced-drag reduction and lift boost ($z < b/2$) for realistic low-altitude final glides.
- [x] **Glide efficiency metrics:** Separate clean steady-glide $L/D$ from energy-normalized range in scorecards.
- [x] **Reference floor & ceiling calibration:** Record canonical scores for the untouched `starter_glider` (floor), hand-tuned expert designs, and the differential-evolution optimized glider (`examples/optimized_ceiling.yaml`).

---

## Phase 2 — Multi-Construction Materials & Richer Design Space

*Introduce real material-selection and airframe trade-offs.*

- [x] **5 mm Foamboard construction:** Folded/flat-plate/KFm airfoils, higher surface roughness (`roughness_cd_factor = 1.12`), foamboard density & yield properties (`examples/foamboard_glider.yaml`).
- [x] **3D-printed PLA / LW-PLA construction:** Thin-walled shell mass model, minimum 0.4 mm print wall-thickness rules, smooth arbitrary airfoils, higher wing loading for wind penetration (`examples/printed_lwpla_glider.yaml`).
- [x] **Multi-class & open-class evaluation:** Allow agents to select construction type per glider (`construction: balsa_rib | foamboard | printed_pla`) or enforce per-material classes (`gliderbench eval --class ...`).
- [x] **Streamlined fuselage pods:** Optional hollow prolate ellipsoid pods (`pods`) trading Hoerner wetted-area parasitic drag and shell inertia against internal ballast volume, rendered in 3D viewers.

---

## Phase 3 — Multi-Track Evaluation & Harder Environmental Regimes

*Expand GliderBench into a multi-axis engineering benchmark suite.*

- [x] **Flight-budget tracks:**
  - `one_shot` ($N = 0$ flights): pure first-principles aerospace design.
  - `sample_efficient` ($N = 5$ flights): surgical diagnostic testing.
  - `iterative` ($N = 20$ flights): full scientific debugging loop.
- [x] **Environmental challenge tracks:**
  - *Thermal / Soaring track:* Localized Mexican-hat updrafts & compensating sink rings (`--track thermal`, 12 seeds + `thermal` dev profile).
  - *Storm / Headwind Penetration track:* removed in benchmark version 4, with every other wind above 3 m/s.
  - *Noisy-sensor hard mode (optional):* Simulated MEMS IMU + pitot + baro + GPS noise/bias with blanked direct $\alpha/\beta$ (`--noisy-sensors`).
- [x] **Public vs. private seed split:** Separate 20-seed `val` suite (`HELD_OUT_SEEDS`) from a 30-seed private `test` suite (`PRIVATE_TEST_SEEDS`, `--split test`).
- [x] **Agent-facing schema and blank-slate runs:** Every workspace receives a generated `DESIGN_SCHEMA.md`; `--starting-design blank` runs the same benchmark without a pre-seeded `design.yaml`, kept as a separate experimental condition and leaderboard.

---

## Phase 4 — Live Mission Control Web UI, Multi-Model Sweep Runner & Ghost-Race Leaderboard

*Make watching live runs and comparing models effortless and visually compelling.*

- [x] **Live Run Mission Control Web UI (`gliderbench ui` / `--live-ui`):** Real-time browser dashboard connected via SSE/WebSocket to watch an agent run as it happens:
  - Live stream of agent **reasoning traces** (`reasoning_content`), assistant responses, and expandable **tool calls & outputs** (`read_file`, `write_file`, `run_soarsim`, `run_python`).
  - Live **3D Three.js glider viewport** that updates automatically whenever the agent modifies `design.yaml` (showing CG marker, mass, `v_max`, and static validation status) and switches seamlessly into interactive **3D flight replay** whenever a `soarsim fly` test flight finishes.
  - Live flight-credit meter, turn counter, synced telemetry plots, and flight-by-flight distance progression chart.
- [x] **Batch sweep runner (`gliderbench sweep`):** YAML roster of local (Unsloth Studio / vLLM / Ollama) and frontier API models (OpenAI / Anthropic / Gemini) with resume support, elapsed/flight-credit tracking, and score-vs-flight learning curves (`examples/sweep_roster.yaml`).
- [x] **3D Multi-Glider Ghost-Race Replay Viewer (`gliderbench ghost-race`):** Render multiple models' gliders launching simultaneously into the exact same wind seed with live distance standings and structural-snap indicators (`src/soarsim/ghost_race.py`).
- [x] **Interactive HTML Leaderboard Dashboard (`gliderbench dashboard`):** Per-regime breakdowns (`calm`, `mild_axial`, `crosswind`, `gusty_turbulence`), automated failure-mode tags (`calm-only-overfit`, `spar-snap`, `weathercock-drift`, `headwind-blowback`, `no-submit`), learning curves, and one-click 3D Ghost Race launch (`src/gliderbench/dashboard.py`).

---

## Phase 5 — Packaging, Cross-Validation & Public Release

*Polish for reproducibility and community release.*

- [x] **Cross-platform reproducibility:** Clean `Dockerfile`, `.dockerignore`, `.gitignore`, pinned `uv.lock`, and deterministic env vars (`PYTHONHASHSEED=0`, single-threaded BLAS) for reproducible execution across Linux, macOS, and Windows.
- [x] **External physics cross-validation:** Automated cross-validation script (`src/gliderbench/cross_validate.py`) comparing SoarSim against standalone AeroSandbox 3D VLM, analytic Prandtl lifting-line theory, and zero-drag RK4 conservation (`docs/PHYSICS_VALIDATION.md`).
- [x] **Public benchmark report:** Complete publication-ready `README.md` documenting architecture, canonical calibration, live model results, failure-mode taxonomy, and Docker/CLI quickstarts.
