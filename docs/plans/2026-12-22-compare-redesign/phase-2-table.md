# Phase 2: The table

Part of [Redesign the Compare page](README.md). Read that first.

**Goal:** The new table replaces the old Compare page, with its switches, version picker, sorting, names, gaps, phone list and the plate with every setup's flights. The gliders, the charts and open rows come in phase 3.

**Starts from:** Phase 1 done: the approved look is in `frontend/mockup/`, the screenshots in `approved/`, and any changes to the design in [phase 1's Approved section](phase-1-mockup.md#approved). `main` contains the held-out flight replays (`src/gliderbench/mission_control/held_out.py`), which were uncommitted when this plan was written. The same goes for the move to benchmark version 4, which edits `compare.py` and `tests/test_compare.py`: it has to be committed before this phase rewrites them.

The old page is all of `frontend/src/compare/`. The server side is `src/gliderbench/mission_control/compare.py`, which gets its groups and averages from `src/gliderbench/run_groups.py`. A condition group there is already one class under one mode, starting design and settings, so it becomes one column. Frontend tests run without a DOM (`src/**/*.test.ts` only), so rules worth testing belong in plain modules.

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. Previews with real and made-up runs

- [x] Done

Two Mission Controls run from this checkout's code, neither able to start a run or reach a model server:

- **Real:** `.pytest_tmp_claude/compare/runs` holds a copy of only those folders in `data/runs` that have a scorecard. Leave everything else out: a queued run in the copy would be started.
- **Demo:** `.pytest_tmp_claude/compare/demo` is written by `tests/compare_fixtures.py`. Its data set grows to cover what the page now has to show: several classes, both modes and both starts, setups with one, two and three or more runs, all invalid, some invalid, one that equals the starter, two setups of one model, and an older benchmark version. It must not contain a queued run, because serving it would start that run; waiting runs are covered by the tests in task 2.

- **Files:** modify `tests/compare_fixtures.py`, `.claude/launch.json` (add `mission-control-compare` on port 8814, `mission-control-compare-demo` on 8815, each with its own `GLIDERBENCH_HOME` beside its runs and `GLIDERBENCH_DEFAULT_BASE_URL` `http://127.0.0.1:9/v1`; and `frontend-compare` on 5177 with `MC_API_URL` `http://127.0.0.1:8814`).
- **Done when:** both servers list their runs on the home page, all of them finished, and the queue is empty.

### 2. The new response

- [x] Done

`GET /api/compare` returns the `CompareResponse` in the README and ignores any query. The rules that aren't obvious from the types:

- **Editions** are ordered newest first. The current version is always there, even with no runs. A version whose runs use two design formats gives one edition per format, with ids like `1-d1` and `1-d2`; otherwise the id is the version alone.
- **Setups** are listed once per edition, by model id and then setup id, so their order doesn't change with the scores.
- **`settings`** names what differs from the defaults in `config.py` (track, split, noisy sensors, Python tool, turn limit, and the flight budget compared with its mode's default), in the words `condition_label` uses. It is `""` when nothing does. A group whose conditions were inferred says so here, because it is a group of its own.
- **`starter_m`** is null for blank-start columns. For starter columns it comes from where `_build_group` gets it today, as does `reference`.
- **`same_as_starter`** is true when every run in the cell is valid and scored within 0.001 m of `starter_m`.
- **`plus_minus_m`** is half the 95% interval, from three runs on.
- **`curve`** has a point for each of `EFFICIENCY_CHECKPOINTS` up to the flight budget, and for the budget itself. Starter columns also have a point at 0 flights, the starter's score. A run counts with its recorded score at a checkpoint it reached before its last flight, and with its final score from its last flight on (0 if invalid). A point is left out if any run in the cell has no score for it. `flying` is true while at least one run had not stopped. The curve is null for one-shot, and when a run doesn't say how many flights it used.
- **`waiting`** counts queued runs, and starting or running ones as `running`, under the version they were queued for. Stopped, failed and interrupted runs are counted nowhere.

`run_groups.py` doesn't change: `gliderbench dashboard` uses it. Everything the response no longer needs goes from `compare.py`, including the pair readout, Pareto lists, seeds, regimes, colours and the `runs=` selection.

- **Files:** modify `src/gliderbench/mission_control/compare.py`, `src/gliderbench/mission_control/server.py`, `tests/test_compare.py`.
- **Interfaces:** `CompareResponse` as in the README; `build_compare(runs_dir: Path, now: float | None = None) -> dict[str, Any]`.
- **Tests:** two settings of one model are two setups; classes, modes, starts, settings and versions each end up in separate columns or editions; the current version is present in an empty folder; version 1 with both design formats gives two editions, and one format gives one; an invalid run counts as 0 and is counted in `n_invalid`; no interval at two runs, one at three; `same_as_starter` true, false, and false when one of the runs is invalid; a curve ends at `mean_m` for a run that stopped between checkpoints, for one that never flew, for an invalid one and for an average of three; `flying` turns false after the last flight; a blank-start curve has no point at 0; a queued, a running, a stopped and an interrupted run are counted as described; a different turn limit and a different budget show in `settings`; the class references appear as they do today. `test_dashboard_splits_settings_variants` checks that the dashboard and Compare agree on groups and setups, through fields that are going; keep that check against the new fields. Tests of removed features are removed.
- **Done when:** `tests/test_compare.py` passes.

### 3. The rules of the page, without the page

- [x] Done

Everything the page decides is in plain modules with tests:

- **The view** and the address are the same thing: `version` (an edition's id), `mode`, `start`, `settings`, `class` (sorted by), `x` (the second chart's measure). Defaults are left out of the address. A value that doesn't exist in the data falls back to its default. `runs=` and `view=` are ignored.
- **The table** for a view: which columns, which rows in which order, the pinned rows, the metre scale, and each cell's text, following the README. Classes keep the order in `lib/classes.ts`. Equal scores are ordered by name. If no model has a score in the sorted class under this view, the rows are ordered by name.
- **The switches** offer the modes that exist in the edition, always with iterative and one-shot, and both starts.
- **Names** follow "Names" in the README.

- **Files:** create `frontend/src/compare/view.ts`, `table.ts`, `names.ts` and their `.test.ts` files; rewrite `types.ts` and `api.ts`; replace `fixtures/sample.ts` with a small response in the new shape.
- **Interfaces:**

  ```ts
  type Measure = "time" | "tokens" | "usd";
  interface View {
    edition: string;
    mode: Column["mode"];
    start: Column["start"];
    settings: string;
    classId: string;
    x: Measure;
  }
  function readView(params: URLSearchParams, data: CompareResponse): View;
  function writeView(view: View, data: CompareResponse): URLSearchParams;

  interface TableModel {
    columns: { classId: string; label: string; reference: number | null; starter: number | null }[];
    rows: { setup: string; name: string; cells: (Cell | null)[] }[];
    maxM: number; // the end of the plate's ruler, a whole 5 m, the same for the whole edition
  }
  function tableModel(data: CompareResponse, view: View): TableModel;
  function cellText(cell: Cell): { value: string; note: string };
  function setupNames(setups: Edition["setups"]): Map<string, string>;
  ```

- **Tests:** a view survives being written and read back; unknown values fall back; old links open the default view; a class with runs only in another mode is still a column, and one with none in the edition is not; sorting puts scored rows first, then rows scored elsewhere in the table, then empty ones; every case in "What a cell says", including a cell that fits several; `maxM` is a whole 5 m, past the farthest score, reference and starter, and the same for every mode and start of an edition; two publishers, two file variants, two settings, and settings against defaults each give distinct names, and a setup that is alone gets the plain name.
- **Done when:** `npm --prefix frontend test -- src/compare` passes.

### 4. The table on screen

- [x] Done

The page matches the approved mockup's table: header with switches and pickers, the table, the line about waiting runs, and the ranked list below 760 px. The settings menu shows only when the edition has more than one `settings` value.

- Column headers are buttons that sort, and say so to a screen reader (`aria-sort`).
- Changing the view changes the address, so Back returns to the previous view.
- Pointing at or focusing a model's row marks it. The existing `highlight.ts` does this for elements tagged with a model group, and phase 3 joins the charts to it.
- With no scored runs in the version, the page says so in one line with the count of waiting runs, and the version picker still works.
- Loading and failing to load look as they do now, and data still refreshes every 15 seconds without losing the view.
- Rows don't open yet, so they have no opening arrow in this phase.

- **Files:** rewrite `frontend/src/compare/ComparePage.tsx` and its CSS module; create `CompareTable.tsx`, `ClassList.tsx`, `ViewControls.tsx` with CSS modules.
- **Done when:** in the demo preview, all cell cases show as in the mockup; in the real preview, version 2 with iterative and blank shows the scores in the README's sketch.

### 5. The plate

- [x] Done

Right of the numbers, and under each name on a phone, the plate shows the sorted class as described in the README and [phase 1's Approved section](phase-1-mockup.md#approved): the striped ruler, the reference and starter lines through every row, each setup's test flights, the landing mark, the interval and the cross for no valid design. The gliders follow in phase 3, when the server can send their outlines.

- Flights come from `GET /api/run/<id>/paths`, for iterative runs in the sorted class only, and are kept once a run is finished. The table is complete and usable before they arrive, and a run whose request fails simply has no lines.
- Changing class, mode, start or version draws the lines out and slides the rows to their new places. A refresh every 15 seconds doesn't. With `prefers-reduced-motion` nothing moves.
- The plate repeats what the numbers say, so it is hidden from screen readers.

- **Files:** create `frontend/src/compare/Plate.tsx` with a CSS module, `plate.ts` and `plate.test.ts`; modify `CompareTable.tsx`, `ClassList.tsx`, `api.ts`.
- **Tests:** a distance lands at the right place on the ruler at a narrow and a wide width; opacity stays within its limits for one flight and for sixty; broken flights are told apart; an invalid cell gives a cross and no landing mark; the runs asked for are those of the sorted class with a flight budget, each once.
- **Done when:** in the real preview, version 2, iterative and blank, deepseek-flash shows its flights with the mark at 31.4 m, and three setups show a cross.

### 6. What the new page replaces is gone

- [x] Done

No code from the old page is left unused. The home page has no Compare button, and ticking runs there is only for deleting. `hashWithView` goes too, as nothing else uses it.

Three files under `frontend/src/run/charts/` import `plotStyle` from `compare/plotCommon.ts`, so that export stays where it is. Phase 3 needs `usePlot.ts`, `highlight.ts`, and the helpers `spreadLabels` (`runs.ts`) and `logTicks` (`scale.ts`); keep those with their tests.

- **Files:** delete the rest of the old `frontend/src/compare/`: `Charts.module.css`, `Cost.tsx`, `Farthest.*`, `Improvement.tsx`, `ModelTable.*`, `Numbers.*`, `Pair.*`, `Readout.*`, `RegimeGrid.*`, `parts.*`, `format.ts`, `labels.ts`, `measures.ts`, `panels.ts`, `pareto.ts`, `select.ts`; trim `compare.test.ts`, `runs.ts`, `scale.ts`, `plotCommon.ts`; delete `palette.ts`, as no model has a colour any more; modify `frontend/src/home/RunsSection.tsx`, `frontend/src/lib/benchmark.ts`, `frontend/src/lib/benchmark.test.ts`.
- **Done when:** type-check and lint pass, and searching `frontend/src` for `compare?runs`, `hashWithView` and `pareto` finds nothing.

### 7. Nothing sticks out sideways

- [x] Done

The app's header needs 1,046 px with a typical endpoint name but stays on one unshrinkable line from 914 px up, so between those widths New run is cut off and every page scrolls sideways. The endpoint status, the longest item, gives way there instead, as it already does below 914 px.

- **Files:** modify `frontend/src/styles/shell.css`.
- **Done when:** on the Compare page and the home page, the document is no wider than the window at 360, 480, 760, 914, 940, 1024, 1280 and 1440 px.

## Exit check

Run once, when every task above is done.

```bash
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=.pytest_tmp_claude/compare_p2 tests/test_compare.py
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run format:check
npm --prefix frontend test
npm --prefix frontend run build
```

By hand, in the previews, in both themes:

- The table beside the approved screenshots, at desktop width and at 390 px. Show Kyle the pair.
- Sort by each class, switch mode, start and version, then go back step by step with the browser's Back button. Reload in between: the view stays.
- Open `#/compare?runs=a,b` and `#/compare?view=archive`. Both show the default table.
- Reach and use every control with the keyboard only.

When it passes: set this phase to `done` in the README's table and make one commit with the code and the updated plan files.

## Deviations

- Built in a worktree (`compare-redesign/table`) on a temporary commit of the version 4 work, which was staged in the main checkout but not committed yet. The branch is rebased once that commit exists.
- `Plate.tsx` is `Strips.tsx`: Windows treats `Plate.tsx` and `plate.ts` as one file. Phase 3 is amended. The number under a class is its own small component, `Value.tsx`, shared by the table and the phone list; `board.ts`, `useSlide.ts` and `useMedia.ts` are new helpers.
- Versions 2 and 3 keep the reference and starter scores measured in their own winds. `class_references.json` only holds version 4's now, so the old ones are in `compare.py`.
- A class without runs in the chosen table still shows its reference, and its starter under Starter, when another table of the version has it.
- Setups whose short settings read the same ("1 setting") have them written out, and as a last resort the whole model id is the name.
- Rows have nothing to focus until they open in phase 3, so only the pointer marks them for now. The focus handler is in place.
- The demo runs have no test flights, so flights were checked on the real copy. The demo also has a second set of settings, to show the settings menu. It is served from the built UI on 8815, because Vite runs one dev server per folder.
- `ViewSwitch`'s `label` and the `--cat-*` colours went too, as only the old page used them.
- Reduced motion was checked by making the page believe the setting was on: no row slides. The stylesheet's rule for it is the app's existing one.
