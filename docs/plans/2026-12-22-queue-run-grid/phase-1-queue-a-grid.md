# Phase 1: Queue a grid

Part of [Queue a grid of runs from one dialog](README.md). Read that first.

**Goal:** One submission of the New run dialog queues any set of class × mode × starting design combinations for the chosen models, in the agreed order, and each run's name says its class and whether it started blank.

**Starts from:** The codebase as it stands. The dialog is `frontend/src/dialogs/NewRunDialog.tsx`, with its DOM-free logic in `newRunLogic.ts`. The server side is `RunLauncher.create_runs` in `src/gliderbench/mission_control/launcher.py`, which already creates models × repeats all-or-nothing under the scheduler's lock. Frontend tests run without a DOM (`src/**/*.test.ts` only), so rules worth testing belong in plain modules, not components.

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. A preview with a slow stand-in model

- [x] Done

There is a Mission Control to try the dialog against that never touches Kyle's runs or model server. It has its own runs folder and `GLIDERBENCH_HOME` under `.pytest_tmp_claude/grid/`, both empty at the start, and its default endpoint is the existing `stub-model` config (port 8773). That stub answers slowly, so the first run stays in flight while the rest wait in the queue. A Vite dev server points at it, so nothing has to be built while working.

Workers outlive the server that started them. When finished with the preview, remove its queued runs and stop its run in flight from the page before stopping the servers.

- **Files:** modify `.claude/launch.json` (add `mission-control-grid` on port 8813 with `GLIDERBENCH_DEFAULT_BASE_URL` set to `http://127.0.0.1:8773/v1`, and `frontend-grid` on port 5175 with `MC_API_URL` set to `http://127.0.0.1:8813`).
- **Done when:** with `stub-model`, `mission-control-grid` and `frontend-grid` running, the New run dialog lists `stub/glider-stub`, and two repeats of it give one run in flight and one queued.

### 2. The server accepts a grid

- [x] Done

`POST /api/runs` takes the `grid` list described under "The request" in the README and creates every run or none.

- Each entry goes through the same check as a single run (`resolve_run_config`), with the request's budget, design version and inherited settings. A one-shot entry is checked and recorded with budget 0 whatever the request's budget is.
- A refused entry gives a 400 whose message says which entry it was, by position and by its three values, followed by the existing reason.
- An empty list, something that isn't a list of objects with exactly the three text fields, a repeated entry, or `grid` together with a top-level `construction_class`, `mode` or `starting_design` is a 400. Nothing is created.
- Runs are created and queued for each model, then each repeat, then each entry in the order the list gives them. `queued_at` rises in that order, because the scheduler goes by it.
- All runs of a submission of more than one share one `batch_id`. A custom `name` is allowed only when models × repeats × entries is one.
- Every run records its own class, mode and starting design in `run.json`, under the same `params` keys as today. Nothing downstream needs to know a grid was used.
- Without `grid`, requests behave as they do now.

- **Files:** modify `src/gliderbench/mission_control/launcher.py`, `tests/test_mission_control.py`.
- **Interfaces:** the `grid` field as given in the README. The response stays `{ "run_ids": string[] }`, in queue order.
- **Tests:** two models × two repeats × three entries come out in the agreed order, with rising `queued_at`, one `batch_id` and the right params on each; the scheduler runs a grid in that order; a grid mixing iterative and one-shot with a budget records 0 for one-shot and the budget for the rest; with no budget, one-shot records 0 and iterative records none; each malformed grid above is refused and leaves the runs folder empty; one bad entry among good ones creates nothing and is named in the message; a v1 class in a v2 request is refused; a name with a one-entry grid works and with a two-entry grid is refused; requests without `grid` are unchanged.
- **Done when:** `tests/test_mission_control.py` passes.

### 3. Names say the class and blank

- [x] Done

Every name Mission Control generates follows `<model>[_<class>]_<mode>[_blank]_<nn>`, whether or not the request used `grid`. Open and starter are left out. The number is the lowest free one for that exact combination. If the name would be longer than 64 characters, the model part is shortened until it fits, and it never ends in an underscore. Otherwise the model part keeps today's limit of 40.

The dialog suggests a name when exactly one run will be queued, so it has the same rule in TypeScript. The two must agree. These cases go into both test files:

| Model | Class | Mode | Start | Already there | Name |
| --- | --- | --- | --- | --- | --- |
| `a/m` | open | iterative | starter | | `m_iter_01` |
| `a/m` | open | iterative | blank | `m_iter_01` | `m_iter_blank_01` |
| `a/m` | foamie | iterative | blank | `m_foamie_iter_blank_01` | `m_foamie_iter_blank_02` |
| `a/m` | built_up | one_shot | starter | | `m_built_up_oneshot_01` |
| `a/m` | printed_pla | sample_efficient | blank | | `m_printed_pla_sampleeff_blank_01` |
| none | chuck | iterative | blank | | `auto_chuck_iter_blank_01` |
| `x/` + 80 × `A` | open | iterative | starter | | 40 × `a` + `_iter_01` |
| `x/` + 80 × `A` | printed_pla | sample_efficient | blank | | 33 × `a` + `_printed_pla_sampleeff_blank_01` (64 characters) |

`test_run_again_records_source_and_inherited_settings` expects `auto_sampleeff_01` for a `balsa_rib` run. It becomes `auto_balsa_rib_sampleeff_01`. The end-to-end test's names don't change, because it uses Open and starter.

- **Files:** modify `src/gliderbench/mission_control/launcher.py`, `tests/test_mission_control.py`, `frontend/src/dialogs/newRunLogic.ts`, `frontend/src/dialogs/newRunLogic.test.ts`; create `frontend/src/dialogs/runGrid.ts` (for now only the type below).
- **Interfaces:** in the frontend, `GridEntry` lives in `runGrid.ts` and `nextName` in `newRunLogic.ts`:

  ```ts
  /** One combination, as the server takes it. */
  interface GridEntry { construction_class: string; mode: string; starting_design: string }

  function nextName(model: string | null | undefined, entry: GridEntry, existing: ReadonlySet<string>): string;
  ```
- **Tests:** the table above on both sides; two entries of one grid that differ only in start get separate numbering; a three-digit number still fits in 64 characters.
- **Done when:** `tests/test_mission_control.py` and `newRunLogic.test.ts` pass.

### 4. The grid's rules, without a page

- [x] Done

A plain module holds what the rows can do, and the form's remembered settings, request body and summary use it. The rules are those under "The dialog" in the README:

- Ticking a class adds a row at iterative + blank, always. Unticking removes it, except the last one.
- Switching a mode or start changes that row only. A row's last mode or last start stays on.
- Changing the format, or the server's class list arriving, drops rows whose class isn't offered. If none are left, the result is Open, iterative + blank. Until the class list has arrived, remembered rows stand as they are.
- Entries come out by class in display order (`classRank`), then iterative, sample-efficient, one-shot, then starter, blank, whatever order things were clicked in.

The remembered form (`mc-newrun` in localStorage) stores the rows in a `grid` field in place of `mode`, `starting_design` and `construction_class`. A form saved by today's version, which has those three and no `grid`, becomes one row. Unusable stored rows are dropped one by one, and an unusable or missing `grid` with no old fields gives the default row. Sample-efficient in a remembered row becomes iterative, since New run doesn't offer it.

The request body sends `grid` and never the three old fields. The budget is sent as typed when any entry has test flights, and as null when every entry is one-shot.

The summary line keeps today's wording when there is one combination. With more, it counts combinations: *Queues 20 runs: 10 combinations × 2 repeats of 1 model, one at a time*, *Queues 10 runs: 10 combinations on 1 model, one at a time*, *Queues 40 runs: 2 models × 10 combinations × 2 repeats, one at a time*.

- **Files:** create `frontend/src/dialogs/runGrid.test.ts`; modify `frontend/src/dialogs/runGrid.ts`, `frontend/src/dialogs/newRunLogic.ts`, `frontend/src/dialogs/newRunLogic.test.ts`. `classAfterVersionChange` in `frontend/src/lib/classes.ts` goes, with its tests, once nothing uses it.
- **Interfaces:**

  ```ts
  /** A ticked class. Classes that aren't ticked have no row. */
  interface GridRow { construction_class: string; modes: string[]; starts: string[] }

  const DEFAULT_ROW: GridRow; // Open, iterative, blank
  function toggleClass(rows: readonly GridRow[], id: string): GridRow[];
  function toggleMode(rows: readonly GridRow[], id: string, mode: string): GridRow[];
  function toggleStart(rows: readonly GridRow[], id: string, start: string): GridRow[];
  /** `offered` is null while the class list hasn't arrived. */
  function rowsForClasses(rows: readonly GridRow[], offered: readonly ClassInfo[] | null): GridRow[];
  function gridEntries(rows: readonly GridRow[]): GridEntry[];
  ```

  `Saved` and `NewRunValues` each carry `grid: GridRow[]` in place of their three old fields.
- **Tests:** each rule above; unticking and reticking a customised row resets it; two rows with different settings give exactly their own combinations; a format change keeps Open's settings; an old remembered form becomes one row; a corrupt one becomes the default row; saving and loading a five-class grid gives it back unchanged; the body for a single run, a grid and an all-one-shot grid; the summary wordings above and today's for one combination.
- **Done when:** the tests in `frontend/src/dialogs/` pass.

### 5. The dialog shows one row per class

- [x] Done

The Mode, Class and Starting design controls are replaced by the rows shown in the README. Each row has a tick box with the class label, the Mode toggles, the Starting design toggles and the number of combinations it adds (a dash when unticked). The rows sit under Design format, which decides which classes there are.

- Toggles look like today's segmented buttons, but each is a checkbox. A screen reader hears the class along with the value, for example "Foamie, Blank".
- An unticked row's toggles are greyed out, disabled and shown at iterative + blank.
- Clicking the last value that is on leaves it on, and its tooltip says at least one is needed. The same goes for the last ticked class.
- Below the rows, the hint shows the intent and rules of the class last ticked or changed, or of the first ticked one when the dialog opens. Each row's tooltip has its own class's text.
- Repeats and Flight budget stay side by side. Flight budget is disabled and empty when every combination is one-shot, and what was typed comes back when that changes.
- The button and the summary line count models × repeats × combinations. The Run name field shows only for a total of one, with a suggested name that follows the row.
- Server errors about a grid entry show in the banner at the top.
- In a narrow window a row wraps to two lines instead of overflowing the sheet.

- **Files:** modify `frontend/src/dialogs/NewRunDialog.tsx`, `frontend/src/dialogs/NewRun.module.css`; create `frontend/src/dialogs/ClassRows.tsx` for the rows (not `RunGrid.tsx`: Windows would confuse it with `runGrid.ts`). Remove styles in `Sheet.module.css` that nothing uses any more.
- **Done when:** in the preview, ticking all five classes and switching Starter on in each queues ten runs in one submission, in the order open to printed with starter before blank. Reopening the dialog shows the same ten combinations.

### 6. Run again opens with one combination

- [x] Done

Run again shows the same rows with only the source run's class, mode and start on. Queueing straight away gives one run with the source's settings, as today, and more rows can be ticked first. Everything else it carries over (model settings, inherited settings, the link back to the source) applies to every run queued.

The Sample-eff. toggle appears in every row, and only when the source run is sample-efficient. A newly ticked row is still iterative + blank.

Queueing from Run again leaves New run's remembered form as it was.

- **Files:** modify `frontend/src/dialogs/newRunLogic.ts`, `frontend/src/dialogs/NewRunDialog.tsx`, `frontend/src/dialogs/newRunLogic.test.ts`.
- **Interfaces:** `SourceSettings` carries `grid: GridRow[]` (one row) in place of `mode`, `starting_design` and `construction_class`.
- **Tests:** the source's combination comes from its params first and from what the run page knows second, as today; a source whose class its format doesn't offer opens on Open; a sample-efficient source keeps that mode.
- **Done when:** the tests pass. In the preview, queue a five-class grid from New run, then use Run again on one of its runs: it opens with one row on, and New run still opens with five.

### 7. The queue shows whole names

- [x] Done

In "Up next", a run's name is shown in full and the description beside it gives way first. Today the name is cut at 176 px, which hides the class, `blank` and number. This holds in the idle panel and beside a run in flight. Where even the name alone doesn't fit, it is cut, and the tooltip still has it all.

- **Files:** modify `frontend/src/home/Panels.module.css`, and `frontend/src/home/Queue.tsx` if the markup has to change.
- **Done when:** in the preview, a queued `glider_stub_built_up_iter_blank_01` can be read in full in the idle panel and beside a run in flight at a 1400 px window. The in-flight strip and the runs table don't overlap or widen the page with that name or with a 64-character one.

### 8. The docs describe the grid

- [x] Done

`README.md` says the starting design is set with "the Starting design control in Mission Control". It now says that the New run dialog has a row per class with its own modes and starting designs, that one submission queues every combination, and how generated names are built. `ROADMAP_V2.md`, under "Mission Control", describes the Class field that this replaces, so that point is updated.

- **Files:** modify `README.md`, `ROADMAP_V2.md`.
- **Done when:** neither file mentions a single Class or Starting design control in the New run dialog.

## Exit check

Run once, when every task above is done:

```bash
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=.pytest_tmp_claude/grid_a tests/test_mission_control.py
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=.pytest_tmp_claude/grid_b tests/test_e2e_ui_run.py
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run format:check
npm --prefix frontend test
npm --prefix frontend run build
```

The two pytest commands don't depend on each other, so run them side by side. The second scores real runs and can hit its own time limit on a busy machine. If it does, re-run it alone before treating it as a regression. See "Do not disturb a live benchmark" in the README before building.

By hand, in the preview, in both themes:

- Queue Open as iterative + blank and Foamie as iterative + starter + blank, with two repeats. Six runs are queued: the three combinations, then the same three again. Each run's page shows the class, mode and start its name says.
- Add one-shot to a row with a flight budget of 5 typed in. The iterative runs show 5 flights and the one-shot runs none.
- Switch to v1 and back with several rows ticked. The rows change as the README says, and the count follows.
- Put a form saved by the old version into `mc-newrun` (`mode`, `starting_design` and `construction_class`, no `grid`) and open the dialog. It shows that one combination.
- Go through the rows with the keyboard only. Every toggle can be reached and shows its focus ring.
- Narrow the window to 480 px. Nothing in the dialog overflows.

When it passes: set this phase to `done` in the README's table and make one commit with the code and the updated plan files.

## Deviations

- Both phases were built in one session, on top of another session's uncommitted changes to `launcher.py`, `runs.py` and `server.py` (an in-memory run index). Those changes are left alone and are not in these commits.
- The Run name field stays in place, switched off and empty, when several runs will be queued. The plan had it disappear, as before. The dialog is centred in the window, so it shrank and moved the rows about 27 px down on the second tick, and the next click landed on the row just ticked and unticked it. For the same reason the dialog's top edge is now fixed, so a hint or an error that comes and goes doesn't move the rows either.
- A switched-on toggle's focus ring is drawn in the page colour, because the usual ring has the same colour as the fill.
