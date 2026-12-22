# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

People who install GliderBench to benchmark their own language models on their own machine,
against a local OpenAI-compatible server (Unsloth Studio, vLLM, llama.cpp; an API key is
sometimes required even locally) or a hosted API. The benchmark's author is the first such
user. They are technical, comfortable with a CLI, and usually running on one machine with
one GPU.

The Compare page has a second reader: a visitor who wants to know which model designs the
best glider and has never run the benchmark. It has to make sense without knowing how runs
are made or stored.

## Product Purpose

GliderBench has an LLM agent design a hand-launched glider in a sandboxed `soarsim`
workspace, with a limited budget of simulated test flights, then scores the submitted design
by mean landing distance over 20 held-out wind seeds.

Mission Control is GliderBench's local web UI. It serves three jobs:

1. **Operating sweeps:** launch and queue runs across models, leave them unattended, check in.
2. **Watching a run live:** follow the agent's reasoning, tool calls, design edits and test
   flights as they happen.
3. **Comparing models:** see which model is best in each design class, and why, for the
   person who ran them and for visitors.

Success: a user can start a sweep, walk away, and come back to results they can trust and
trace.

## Positioning

Every score is backed by something you can watch: the agent's reasoning, the airframe it
built in 3D, and the simulated flights it ran, on one screen.

## Operating Context

- One person, one machine, usually one GPU. Runs take ten minutes to hours.
- Sweeps are left unattended; state must survive closing or restarting the UI.
- The `gliderbench` CLI (`run-agent`, `eval`, `compare`, `ui`) stays fully usable alongside
  the UI; runs started from either place are the same kind of run.
- Run data lives on disk in `agent_runs/<run_id>/` (workspace, transcript, ledger, eval).

## Capabilities and Constraints

- **Local single-user only:** bound to 127.0.0.1, no accounts, no multi-user or hosted
  deployment.
- **No eval leakage:** nothing about the benchmark (its name, held-out seeds, scoring) may
  reach the agent's workspace or prompt.
- **Terminology:** run, turn, test flight, flight budget, iterative / one-shot mode,
  held-out seeds, scorecard, primary score, break (structural failure), endpoint, model.
- Not firm constraints: fully offline operation was considered and not required. The
  frontend has a build step (React + TypeScript + Vite).

## Brand Commitments

Names: GliderBench, Mission Control, `soarsim`. The current Mission Control look is not a
commitment; a full visual redesign was requested.

## Evidence on Hand

- Two real runs in `agent_runs/` (`qwen4_35b_a3b_iter`, `lfm2_5_24b_a2b_iter`) with
  transcripts, flights and 20-seed scorecards.
- Six reference designs in `examples/`, calibration output in `calibration_out/`, replays in
  `replays/`.
- No users, testimonials or published results to cite yet.

## Product Principles

1. A live run must be followable at a glance: what the agent is doing now, and what it has
   spent.
2. Every score traces back to the flights and the design that produced it.
3. Unattended by default: the queue and every run's state survive a UI restart.
4. The UI observes and controls the benchmark; it never leaks into it.
5. Local and single-user: no ceremony that only a hosted product would need.
