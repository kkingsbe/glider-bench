# Contributing to GliderBench

Start with the [first flight](README.md#first-flight) to check your environment.
For a bug report, include the commit, OS, command, expected and observed result,
and the smallest design or synthetic run that reproduces it. Report security
problems [privately](SECURITY.md#report-a-vulnerability).

## Where to work

| Area | Source | Useful checks |
| --- | --- | --- |
| Design schema, aerodynamics, structure and flight | `src/soarsim/` | [Design walkthrough](docs/design-v2/README.md), [physics checks](docs/PHYSICS_VALIDATION_V2.md) |
| Agent tools, scoring and sweeps | `src/gliderbench/` | `tests/test_integrity.py`, `tests/stub_openai_server.py` |
| Mission Control API and run queue | `src/gliderbench/mission_control/` | `tests/test_mission_control.py` |
| UI and brochure | `frontend/`, `landing/` | [UI guide](frontend/README.md) |

## Run the checks

From the repository root with uv and Python 3.11, run the same Python suite as CI.
Tests use local stub model servers. No paid API account or private split is needed.

```sh
uv sync --locked
uv run --locked pytest -q -p no:cacheprovider
```

For a faster loop, pass a file or a test name to pytest. The full suite simulates
many flights. CI runs it on Linux and Windows. For the UI, use Node.js 24.

```sh
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run format:check
npm --prefix frontend test
npm --prefix frontend run build
```

For a model-free demo, run `uv run python tests/stub_openai_server.py --delay 0` in
one terminal. In another, use the following command with `OPENAI_API_KEY` unset.
The stub follows a script and is useful for testing the run pipeline.

```sh
uv run gliderbench run-agent --base-url http://127.0.0.1:8899/v1 --no-python --out agent_runs/demo
```

For container changes, run `python tests/docker_smoke.py` with Docker and Compose v2.
The test starts a separate project with temporary data, a local stub and disposable
images. It exercises an actual sandbox job and the private split commands. Read
[the Docker trust assumptions](SECURITY.md#running-model-generated-code) first.

## Changes to benchmark results

- Keep design rules, generated schema, examples and tests in sync. Document new
  physical assumptions and their units in the [assumptions register](docs/design-v2/assumptions.md).
- Keep evaluation details out of the agent's prompt and workspace. Test changes
  against public validation winds or temporary synthetic seeds.
- If a change alters tasks or score comparability, explain the impact on
  `BENCHMARK_VERSION` and `SCORING_SINCE_VERSION` in `src/gliderbench/config.py`.
  For scoring changes, rerun `uv run gliderbench calibrate-v2` and review the
  [calibration report](calibration_out/v2/calibration_report.md), packaged scores
  and README together. `uv run python -m gliderbench.cross_validate_v2` regenerates
  the v2 physics report.

## Pull requests

Keep the change focused, include regression tests, and list the checks you ran.
Use synthetic data for screenshots. Review `git diff --cached` before committing.
Keep generated UI bundles, local run directories, credentials and evaluator files
out of Git. Update the relevant lockfile when changing dependencies.

## Release checks

1. Review the source tree **and the history that will be public** for secrets,
   personal data, private runs and third-party material. Check every published ref.
   Use a new repository initialized from a reviewed source snapshot if earlier
   history must stay private. Enable private vulnerability reporting on the public
   repository and check the reporting link.
2. Verify the quickstart from a clean checkout. Run the checks above. To build a
   Python distribution with Mission Control, run the frontend build first, then
   `uv build` and `python tests/check_distribution.py` in a clean checkout.
   The check expects one source distribution and one wheel in `dist/`.
   A CLI-only build omits the web bundle.
3. Check the image owner in `compose.yaml` and `.env.example` for forks. When
   changing the sandbox image, bump its version in `sandbox.py`, the Compose
   default, the example environment and the release workflow together.
4. Confirm the version in `pyproject.toml`. Pushing its matching `vX.Y.Z` tag
   triggers [image publication](.github/workflows/release.yml) after CI. Verify
   anonymous pulls of both images before advertising the registry install.
   Initialize private winds only on the evaluator after deployment.
