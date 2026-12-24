# Redesign the Compare page

**Status:** ready <!-- draft → design approved → ready. After that, progress is tracked in the Phases table. -->
**Written:** 2026-12-22
**Built on by:** [A landing field and fuller charts for Compare](../2026-12-24-compare-landing-field/README.md), which replaces three decisions made here: the best-value line is back on the distance chart, single runs are drawn, and the spread of landings is on the page again.

## Problem

The Compare page draws every chart once for each set of conditions. It was designed for many models under a few conditions, but one submission of the New run dialog now queues a model under twelve: three classes, two modes and two starting designs.

Counted on Kyle's runs on 2026-12-22, in a window 768 px high:

| | Current tab | Archive tab |
| --- | --- | --- |
| Scored runs | 11 | 42 |
| Sets of conditions | 11 | 18 |
| Page height | 13,201 px | 26,075 px |
| Separate SVGs | 157 | 516 |

On the Current tab every panel holds one run, so nothing on the page is compared with anything. Another 72 runs are queued: six more models under the same twelve combinations.

Three things on it also mislead:

- **Improvement curves end on the wrong number.** They stop at the last fixed checkpoint (1, 5, 10 or 20 flights), not at the run's score. For 9 runs the two differ: `qwen4_35b_a3b_gguf_iter_09` ends at 19.2 m and scored 25.9 m.
- **Handing back the starter looks like a result.** Of the 15 runs in versions 2 and 3 that began from the starter, 4 scored exactly the starter's distance.
- **The Archive tab stacks benchmark versions 1 and 2**, whose scores can't be compared, on one page.

## Goals

- For a chosen version, mode and starting design, every model is in one table with one row each, and every class is a column.
- The best model in a class can be found by clicking that class, without scrolling between panels.
- The page stays one table and at most two charts, however many conditions have been run.
- Every line in the improvement chart ends at the number shown in the table.
- A score from one or two runs, an invalid design and an unchanged starter can each be told apart from an ordinary score in the table.
- What a model built can be seen without leaving the page.
- Nothing scrolls sideways at any width from 360 px up.

## Non-goals

- An overall score across classes. `ROADMAP_V2.md` rules it out, and that stays.
- Who may open Mission Control, a read-only mode, or a published copy. Kyle set this aside for now.
- Explaining the benchmark on the page. The brochure in the header does that.
- A new visual style. Colours, fonts and the header stay as they are on the other pages.
- Making Compare load faster. It takes about 2 seconds in Docker today, and [Keep finished runs in Mongo](../2026-12-22-runs-in-mongo/README.md) deals with that afterwards.
- Changing `gliderbench compare`, `gliderbench dashboard`, or anything about how runs are scored.

## Design

### The page

```
Compare              [Iterative|One-shot]  [Blank|Starter]  Benchmark [v2 ▾]

Model               OPEN ▾  CHUCK  BUILT-UP  FOAMIE  PRINTED │ 0    10    20    30    40    50 m
Reference glider    46.9    32.0   38.2      32.5    36.2    │                             ▼
─────────────────────────────────────────────────────────────│                             ┊
▸ deepseek-flash    31.4    –      –         –       32.1    │ ~~~~~~~flights~~~~~✈~~~~~~~~┊~~
                    1 run                            1 run   │ ───────────────────┃────────┊──
▸ Tiel-Coder-35B…   3.5     –      –         –       –       │  ✈                          ┊
                    1 run                                    │ ─┃──────────────────────────┊──
▸ Nemotron-3.5…     0       –      –         –       –       │                             ┊
                    no valid design                          │ ✕───────────────────────────┊──
▾ Qwen4-35B-A3B     –       25.9   17.4      24.6    25.0    │                             ┊
  full model id      Chuck      Built-up   Foamie     Printed
  its settings       [drawing]  [drawing]  [drawing]  [drawing]
                     25.9 m     17.4 m     24.6 m     25.0 m
                     23 min…    20 min…    19 min…    19 min…
                     Open run   Open run   Open run   Open run

72 runs queued, 1 running

Open: improvement by test flights      Open: distance against [Time|Tokens]
```

- **One table is one version, mode and starting design.** It opens on the current benchmark version, iterative, blank start. The two switches and the version picker change it.
- **Rows** are model setups: a model together with its settings. Runs of one setup are averaged; two setups never are.
- **Columns** are classes. A class appears once the version has a scored run in it under any mode or start, so columns don't move when a switch is used.
- **Sorting** is by one class, Open at first, best first. Models with no score in that class come after those that have one, and models with nothing in the whole table come last, with dashes.
- **Pinned rows** at the top show the reference glider, and the starter design when Starter is selected. They don't take part in sorting.
- **The plate** is the wide dark panel right of the numbers, one strip per row, for the sorted class. It shows the flights behind each score on one metre ruler: every test flight of the setup's runs as a thin line (red when the glider broke), a mark on the ground at the table's number, a bar along the ground for the 95% interval, and above the mark a small top view of the glider from the setup's best run. A setup without a valid design gets a red cross at 0. The reference glider, and the starter under Starter, are vertical dashed lines through every row. One-shot rows have no flight lines. A test flight that goes past the end of the ruler runs off the edge.
- **Changing what the plate shows** (class, mode, start or version) draws the flights again: the lines run out, the gliders travel to their scores and the rows slide to their new order, in under a second. With reduced motion everything is simply in place.
- **The line under the table** counts the version's queued and running runs.
- **The two charts** show the sorted class, with every model in it overlaid and named next to its mark. They stand on the same dark panel with the same striped ruler as their distance axis, in the page's ink and without colours per model: the leader is bright and the rest are grey. One-shot runs have no test flights, so only the second chart is shown for them.
- **Pointing at, focusing or tapping** a model highlights it in the table and both charts.
- **Opening a row** shows, grouped by class, every run of that setup: a top-view drawing of its glider, time, tokens, how many test flights it used, and a link to the run page. A run whose model never submitted says "not submitted, scored the design it left". The row also gives the model's full id and settings.
- **The address** holds the version, mode, start, sorted class and the second chart's measure, so any view can be linked and survives a reload. Values that don't exist fall back to the defaults. Old `?runs=` and `?view=` links open the default table.

### What a cell says

| Case | Number | Under it |
| --- | --- | --- |
| Not run | – | |
| One or two runs | mean | "1 run", "2 runs" |
| Three runs or more | mean | "± 4.5", half the 95% interval |
| Every run invalid | 0 | "no valid design" |
| Some runs invalid | as above, invalid ones counting as 0 | "1 of 3 invalid" |
| Every run scored exactly the starter's distance | mean | "same as starter" |

If several apply, the lowest row in this table wins for the text. The plate's ruler and the charts' distance axis share one scale across every table of the version, ending on a whole 5 m, so distances compare between classes and don't jump when a switch is used.

### Improvement curves

A point is the held-out score of the design the model held after that many test flights. A run that stops early still holds its last design, so from there on its line stays at its final score. Every line therefore ends at the run's score, and the average of several runs ends at the table's number. The part after a model's last run stopped flying is drawn dashed.

### Names

A row shows the last part of the model id without `-GGUF`. If two setups in the version would then read the same, each adds what tells them apart: the publisher, the file variant (`Q6_K`), or the settings. "Default settings" is used for one that has none.

### Phone

Below 760 px, where the header already wraps, the class columns become a picker above a ranked list for one class. The picker is the sort class, so nothing new has to be remembered. Each model has its name and number on one line and its strip of the plate across the full width below, with the ruler once at the top. An opened row shows that class only, and the charts stack below.

### Versions and settings

The picker lists every benchmark version that has a scored run, newest first, and the current one always. Version 1 has runs in both design formats, which are different tasks for the model, so it gets two entries.

Within a version, runs can also differ in track, seed split, sensor noise, Python tool, turn limit or flight budget. Those are never averaged or put in one table. When a version has more than one such combination, a settings menu appears beside the version picker. No version has one today.

### The server

```mermaid
flowchart LR
  F[("Run folders")] --> G["run_groups.py<br/><i>unchanged</i>: grouping,<br/>averages, intervals"]
  G --> C["compare.py<br/>one column per class,<br/>mode, start and settings"]
  C -->|"GET /api/compare<br/>every version at once"| P["pivot in the browser<br/>version, mode, start → table"]
  P --> T["Table"]
  P --> H["Two charts"]
  F --> D["Scored design<br/>→ top-view outline"]
  D -->|"GET /api/compare/gliders?runs=…<br/>the best run of each row, and<br/>all of a row when it is opened"| R["Plate and open row"]
  F -->|"GET /api/run/‹id›/paths<br/><i>unchanged</i>, one per run shown"| R
```

`gliderbench dashboard` uses the same `run_groups.py`, which is why that file stays as it is. One response covers every version, so the switches work without a request. It drops what the page no longer shows: per-seed landings, wind regimes, Pareto lists, the pair readout and the `runs=` parameter.

```ts
interface CompareResponse {
  benchmark_version: number;
  generated_at: number;
  editions: Edition[]; // newest first; the current version is always present
}
/** One entry of the version picker. */
interface Edition {
  id: string; // "3"; "1-d1" and "1-d2" when a version has two design formats
  label: string; // "v3", "v1, design format 2"
  current: boolean;
  waiting: { queued: number; running: number };
  setups: { id: string; model: string; model_config: Record<string, unknown> | null }[];
  columns: Column[];
}
/** One class under one mode, starting design and settings. */
interface Column {
  class_id: string;
  class_label: string;
  mode: "iterative" | "one_shot" | "sample_efficient";
  start: "starter" | "blank";
  settings: string; // what differs from the defaults in config.py, "" when nothing does
  reference: { name: string; score_m: number } | null;
  starter_m: number | null;
  cells: Cell[];
}
interface Cell {
  setup: string;
  mean_m: number;
  plus_minus_m: number | null; // null below three runs
  n_invalid: number;
  same_as_starter: boolean;
  wall_s: number | null;
  tokens: number | null;
  usd: number | null;
  curve: { flights: number; score_m: number; flying: boolean }[] | null; // null for one-shot
  runs: CellRun[];
}
interface CellRun {
  run_id: string;
  score_m: number; // 0 when invalid
  valid: boolean;
  submission_kind: "explicit" | "recovered" | "none" | "unknown";
  wall_s: number | null;
  tokens: number | null;
  usd: number | null;
  flights_used: number | null;
  flight_budget: number | null;
}

interface GlidersResponse {
  gliders: Record<string, Glider>; // by run id
}
type Glider =
  | { span_m: number; length_m: number; shapes: { kind: "surface" | "member" | "pod"; points: [number, number][] }[] }
  | { missing: string }; // why there is no drawing, in words for the page
```

The flight lines come from `GET /api/run/<id>/paths`, which the home page already uses: 6 to 15 KB per run, answered in 0.03 to 0.65 seconds when tried. Only iterative runs in the sorted class are asked for, the table doesn't wait for them, and a finished run's answer is kept.

The outline comes from the airframe parts the 3D view already uses (`mission_control/airframe.py`), seen from above with the nose up. Tried on 9 runs, building those parts took 0.04 seconds or less each. On 22 designs, the outline's width and length came within 8 mm of the design's span and length. It must be drawn from the frozen submission that was scored, not from the workspace, which `_scored_design` in `mission_control/held_out.py` already finds. Four of the five invalid designs tried have no geometry at all, so those runs get a sentence instead of a drawing.

## Decisions

| Decision | Chosen | Rejected, and why | Decided by |
| --- | --- | --- | --- |
| What the page is for | Which model is best | One model's strengths, head to head, or what conditions change: each can still be read from the table | User |
| Overall score | None | Share of the reference glider, or a count of first places: both reopen a rule the roadmap settled | User |
| Readers | Kyle and visitors | Kyle only | User |
| Explanations | None on the page | Two sentences and hover help, or a "How to read this" section. Visitors use the brochure | User |
| First screen | Classes as columns, after looking at ARC Prize, LiveBench, BALROG, SWE-bench, Aider and Vending-Bench | A tab per class: only one class visible. Charts first: slow to look something up | User |
| Opens on | Iterative, blank start | Iterative and starter: not what the roadmap ranks on. Whatever has most runs: changes by itself | User |
| Same model, different settings | A row each | Best setup only: flatters models tried more often. All pooled: a bad setup hides a good one | User |
| Fewer than three runs | Shown, sorted and labelled; no rank numbers | Rank numbers: single runs can't support them. Hold back until three: today every model would be held back | User |
| Unchanged starter | Starter row, and "same as starter" in the cell | Starter row only. Metres gained: no longer matches the run pages | User |
| Evidence kept | Improvement by test flights, time and tokens | Landing spread and wind conditions: dropped from Compare; the run page has them | User |
| Where it goes | Two charts for the sorted class, and rows that open | Only in the rows: curves can't be laid over each other. A switch for what cells show: never distance and time together | User |
| Time | The whole run, start to finish | The model's own time: most version 1 runs didn't record it | User |
| Old versions | A version picker | Current only: the old class results couldn't be compared. Current / Archive: stacks two versions again | User |
| Choosing runs or models | Dropped, with the head-to-head readout and the home page's Compare button | Ticking models on Compare: not needed at this number. Ticking runs: they may not fit one table. `gliderbench compare` still does pairs | User |
| Phone | One class at a time | Scrolling the table sideways, or no phone layout | User |
| Gaps | Hide classes without runs, keep models | All five classes: two columns of dashes today. Hide every gap: rows and columns come and go | User |
| Never submitted | Said in the open row | A mark in the table: 16 of 53 runs would carry it. Not at all | User |
| Whose glider | Every run's, small, in the opened row; the best run's on the plate | The typical run or the best run | User |
| The table's right side | The plate: real test flights, landings and gliders for the sorted class | A bar in every cell, as first designed: it looked like any dashboard and left out what the other pages show | User, from the mockup |
| Chart colours | Ink only, leader bright | A colour per model: repeats after eight models, and no other page uses colour that way | User, from the mockup |
| Look | The current style, with a mockup approved first | A new style for Compare, or for every page | User |
| Order | Before Mongo | Mongo first: three phases with the current page. Side by side: both change `compare.py` | User |
| Improvement after the last flight | The line stays at the final score | Stop at the last checkpoint, as today: ends on a different number from the table | Claude's call |
| Charts with repeats | One line and one point per setup, the averages in the table | Every run drawn too: seven models with three runs each is 21 lines | Claude's call |
| Best-value line in the time chart | Dropped | Keep it: one more thing to explain on a page without explanations | Claude's call |
| Cost in USD | A third measure, offered only when a run in the table has a price | Always offered: none of the 53 runs has one. Never: people using a paid API do have prices | Claude's call |
| Stopped and failed runs | Not mentioned | Count them in the row: most were stopped by hand, which says nothing about the model | Claude's call |
| Drawing size | One scale within an opened row, with the span written below | Each fitted to its box: a 0.8 m and a 3.6 m glider would look the same size | Claude's call |
| Switching | In the browser, from one response | A request per switch: a wait of about 2 seconds in Docker each time | Claude's call |
| The mockup | A page under `frontend/`, served only by the dev server and reading Kyle's running Mission Control | Pictures: can't show sorting, opening or a phone. Straight into React: the look would be settled after the work | Claude's call |

## Risks

- **Other sessions are working in the main checkout.** On 2026-12-22, uncommitted work on held-out flight replays touched `server.py` and `runs.py` and added `held_out.py`, which phase 3 needs. Phases 2 and 3 start from a `main` that has it.
- **The current version had one scored model on 2026-12-22.** Until the queue moves on, the default view is a table with one row. The mockup therefore also covers version 2 and a full made-up grid.

## Phases

| # | Phase | Goal | Exit check | Status |
| --- | --- | --- | --- | --- |
| 1 | [Mockup](phase-1-mockup.md) | Kyle has approved how the page looks and behaves, on real runs, in dark and light and on a phone | Kyle's approval, recorded in the phase doc | done |
| 2 | [The table](phase-2-table.md) | The new table replaces the old page: switches, version picker, sorting, names, gaps and the phone list | `tests/test_compare.py`, the frontend checks, and the page compared with the mockup | done |
| 3 | [Charts and open rows](phase-3-evidence.md) | The two charts, and rows that open to show each run's glider. The mockup is deleted and the other docs match | The same, with `tests/test_gliders.py`, `tests/test_held_out_replays.py` and `tests/test_airframe.py` | done |

<!-- Status is one of: not started, in progress, done. -->

After phase 2 the page works but has no charts yet.

## Working this plan

This directory is the whole plan. This README is the design and the index; each `phase-N-<name>.md` holds the tasks for one phase.

- **One phase per fresh session.** Read this README and the phase doc, then do that phase and nothing beyond it. The session orchestrates subagents however suits the work; tasks are listed in order, and one subagent may take several.
- **Tasks say what to build, not how to type it.** The code is yours to write. An interface given in a task is a contract other tasks rely on, so keep to it or record a deviation.
- **Check cheaply as you go, fully at the end.** Each task has its own "done when". Run the phase's full exit check once, when all its tasks are done.
- **Do not disturb a live benchmark.** Kyle's real runs are in `data/runs`, served by Docker on port 8770, with a long queue. A Mission Control server starts any queued run it finds, so never point one at that folder or at a full copy of it. Previews read port 8770 with GET requests only, or serve a copy that holds only scored runs. Restarting or rebuilding the container ends the run in flight, so leave that to Kyle.
- **Stop only what you started.** Other sessions run servers on this machine. Stop a server by its own id, never by process name.
- **Keep the plan true.** Tick each task when it is done. Set the phase's status in the table above when you start and when you finish. If what you built differs from what the plan said, add a line under Deviations in the phase doc. If that difference invalidates a later phase, amend that phase doc and note it.
- **Finish with one commit** once the exit check passes, covering the code and the updated plan files. Run `git status` before starting. If files you need already have changes that aren't yours, ask Kyle how to handle them, so your commit doesn't sweep up other work.
- **In a worktree,** `preview_start` still reads the main checkout's `.claude/launch.json`, and the `.venv` still imports `gliderbench` from the main checkout. Set `PYTHONPATH` to the worktree's `src` in the launch entry, or the preview serves the wrong code.
