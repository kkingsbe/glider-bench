# Queue a grid of runs from one dialog

**Status:** ready <!-- draft → design approved → ready. After that, progress is tracked in the Phases table. -->
**Written:** 2026-12-22

## Problem

The New run dialog takes several models and a repeat count, but only one class, one mode and one starting design. Covering a model means opening the dialog once per combination.

Between the evening of 21 December and the next morning, Kyle queued two such grids by hand: all five classes, each from the starter and from blank, for Qwen4-35B and then for Tiel-Coder-35B. That was twenty trips through the dialog. The roadmap wants every class run for every model with three repeats, so this happens again for each new model.

Two smaller problems get worse once a grid is one click:

- **Names don't tell runs apart.** Those grids are called `tiel_coder_35b_a3b_gguf_iter_02` to `_iter_11`. Nothing in the name says which is Foamie or blank.
- **A mistake is slow to undo.** Queued runs can only be removed one at a time.

## Goals

- All classes × starter and blank for one model can be queued in one submission.
- Each class can have its own modes and starting designs in that submission.
- The same grid can be queued for the next model by reopening the dialog and changing only the model.
- A generated run name says its class and whether it started blank.
- A whole submission can be undone in one click, and the whole queue cleared in two.
- Neither of those ever stops a run that has already started.

## Non-goals

- Grids over flight budget, temperature or model settings. These stay one value per submission (model settings stay one set per model).
- Different repeats or budgets per class.
- Reordering the queue, or running more than one run at a time.
- Renaming existing runs, or changing how `gliderbench sweep` names or orders its runs.
- Any change to the simulator, scoring, prompts or what a run records as its conditions.

## Design

### The dialog

One row per class replaces the separate Mode, Class and Starting design controls:

```
Class          Mode                    Start              Runs
[x] Open       [Iterative] One-shot     Starter [Blank]     1
[ ] Chuck       iterative  one-shot     starter  blank      -
[ ] Built-up    iterative  one-shot     starter  blank      -
[x] Foamie     [Iterative] One-shot    [Starter][Blank]     2
[ ] Printed     iterative  one-shot     starter  blank      -

[Iterative] = switched on    One-shot = off    lower case = greyed out
```

- **Each value is its own on/off toggle.** A row queues every mode × start switched on in it. Its last mode or last start can't be switched off, and neither can the last ticked class.
- **A row that has just been ticked is always iterative + blank**, including one that was unticked and ticked again. The toggles of an unticked row are greyed out and can't be clicked.
- **A dialog with nothing remembered** starts with Open ticked, iterative + blank. Today it starts from the starter design.
- **Repeats, Flight budget, Design format and everything under Advanced** stay one value for the submission. The budget applies to the runs that have test flights. When only one-shot is switched on, the field is disabled.
- **Changing the Design format** changes the rows to that format's classes. Rows the new format also has keep their settings. If none of the ticked ones exist there, Open is ticked, iterative + blank.
- **The class hint** (what the class is for, and its rules) sits under the rows and describes the class last ticked or changed. Each row also has its own as a tooltip.
- **The footer** counts what will be queued, for example *Queues 20 runs: 10 combinations × 2 repeats of 1 model, one at a time*, and the button says *Queue 20 runs*. The Run name field can be filled in only when the total is one.

The dialog still closes after queueing. Next time it opens with the whole last grid, along with the model and settings it already remembers. A form remembered by today's version opens as a grid of one row.

**Run again** uses the same rows. Only the source run's class, mode and start are switched on, so queueing straight away gives one run as today. Sample-efficient mode appears as a third toggle only when the source run used it, as today. Queueing from Run again doesn't change what New run remembers, so repeating one failed run doesn't wipe the grid.

### The request

The dialog sends the grid as one list, and the server creates every run or none, as it already does for models × repeats.

`POST /api/runs` gains one optional field:

```ts
grid?: { construction_class: string; mode: string; starting_design: string }[]
```

- Each entry is one combination, checked by the same rules as a single run today. One bad entry refuses the whole request, and the message names that entry.
- The list can't be empty, can't repeat an entry, and can't be combined with the top-level `construction_class`, `mode` or `starting_design`. Without `grid`, those three work exactly as they do now.
- A one-shot entry is always recorded with a budget of 0. The others get the request's budget, or their mode's default when it is empty.
- The dialog always sends `grid`, even for one run.

### Order and names

For each model, the server runs through the grid once per repeat: models first, then repeats, then grid entries. The dialog lists entries by class in display order, then iterative before one-shot, then starter before blank. Stopping early therefore leaves complete passes over the grid, and one model finishes before the next is loaded.

```mermaid
flowchart LR
  D["New run dialog<br/>rows: class × modes × starts"] -->|"POST /api/runs<br/>models, repeats, grid"| C[launcher.create_runs<br/>check every entry, then<br/>create all or none]
  C --> Q[("Queue<br/>model → repeat → entry")]
  Q --> S[Scheduler<br/><i>unchanged</i>]
  T["Undo on the<br/>'Queued N runs' message"] -->|"POST /api/runs/unqueue<br/>run ids"| U[launcher.unqueue_runs<br/><b>new</b>: only runs<br/>still waiting]
  B["Clear queue and Remove<br/>in 'Up next'"] --> U
  U --> Q
```

Generated names become `<model>[_<class>]_<mode>[_blank]_<nn>`. Open and starter are left out, so those names look like today's:

| Run | Name |
| --- | --- |
| Open, iterative, starter | `deepseek_flash_iter_12` |
| Open, iterative, blank | `deepseek_flash_iter_blank_01` |
| Foamie, iterative, blank | `deepseek_flash_foamie_iter_blank_01` |
| Built-up, one-shot, starter | `deepseek_flash_built_up_oneshot_01` |

The number counts up separately for each combination. Run names are limited to 64 characters, so a long model name is shortened as far as needed to keep the class, mode, `blank` and number whole. This applies to every run Mission Control names.

The queue list cuts names off at 176 px today, which would hide exactly the new part. It has to show the whole name and shorten the description beside it first.

### Taking runs off the queue

A new request, `POST /api/runs/unqueue`, takes a list of run ids and answers in the same shape as deleting does:

```ts
request:  { run_ids: string[] }
response: { removed: string[]; skipped: { run_id: string; reason: string }[] }
```

It removes only runs that are still waiting. It holds the scheduler's lock throughout, so no run can start halfway. Anything else is skipped with a reason.

- **Undo** appears on the *Queued N runs* message for the usual 8 seconds and takes back that submission. If the queue was idle, the first run starts within about a second. It is left running, and the message says so: *Removed 19 runs from the queue. 1 had already started.*
- **Clear queue** sits in the "Up next" heading when two or more runs are waiting. It asks first, the way Delete does on the runs table: *Remove 24 runs?* with a confirm button and Cancel. It removes the runs that were listed when it was confirmed, from any submission.
- **Remove** on a single run uses the new request too. Today it goes through Stop, so a run that starts just before the click is stopped.

## Decisions

| Decision | Chosen | Rejected, and why | Decided by |
| --- | --- | --- | --- |
| Which settings take several values | Mode, starting design, class | Also budget: not something being compared now. Also temperature: clashes with a temperature in a model's own settings. Mode and start only: leaves five trips for five classes | User |
| Shape of the grid | Mode and start belong to each class | One set of modes and starts for all classes: the choice should be per class. Building a list entry by entry: one click per combination | User |
| Layout | One row per class | A table with a tick box per run: more clicks for a full grid. One Mode and Start control that edits the class last clicked: shows one class's settings at a time | User |
| How toggles work | Each click switches one value on or off | Ctrl+click to add: hidden. A Single / Grid switch: one more control | User |
| A newly ticked row | Always iterative + blank, the roadmap's leaderboard condition | Copy the last row edited, or remember each class's last settings | User |
| Repeats and budget | One value for the submission | Per class: a busier dialog, and different budgets make classes harder to compare | User |
| Order | Whole grid, then repeat | Finish each combination first: stopping early leaves combinations with no runs | User |
| After queueing | Close, and reopen with the whole last grid | Stay open, or a second button for it: one submission now covers a model. Reset to a single run: slower for the next model | User |
| Run again | Same rows, with only the source's combination on | Keep single values: both sets of controls would have to be kept | User |
| Names | Add class and `blank` | Class only, or no change: grid runs couldn't be told apart by name | User |
| Taking runs back | Undo and Clear queue, and Clear asks first | Only one of the two, or clearing at once: removal can't be undone | User |
| What the server is sent | A flat list of combinations | One request per combination: not all-or-nothing, and the scheduler could start before the rest arrive. Rows with lists of modes and starts: more to check, and the server would have to decide the order | Claude's call |
| Run again and the remembered form | Run again changes nothing that New run remembers | Remember it, as today: repeating one failed run would wipe the grid | Claude's call |
| Single Remove | Uses the new request | Keep using Stop: can stop a run that has just started | Claude's call |
| When Clear queue shows | Two or more runs waiting | Always: with one run it does the same as Remove | Claude's call |
| Long model names | Shortened to fit | Shorten or drop the class or `blank`: those are what tell the runs apart | Claude's call |
| Size limit | None beyond today's 20 repeats | A cap or a "really queue 60?" question: the button shows the count, and Undo covers mistakes | Claude's call |

## Phases

| # | Phase | Goal | Exit check | Status |
| --- | --- | --- | --- | --- |
| 1 | [Queue a grid](phase-1-queue-a-grid.md) | The dialog queues a grid in one submission, in the agreed order, with names that say class and blank | Mission Control Python tests; frontend type-check, lint, format, tests and build; a five-class grid queued by hand in the preview | done |
| 2 | [Undo and Clear queue](phase-2-undo-and-clear-queue.md) | A submission can be undone and the queue cleared, without touching a run that has started | As phase 1, with Undo, Clear queue and Remove tried by hand while a run is in flight | not started |

## Working this plan

This directory is the whole plan. This README is the design and the index; each `phase-N-<name>.md` holds the tasks for one phase.

- **One phase per fresh session.** Read this README and the phase doc, then do that phase and nothing beyond it. The session orchestrates subagents however suits the work; tasks are listed in order, and one subagent may take several.
- **Tasks say what to build, not how to type it.** The code is yours to write. An interface given in a task is a contract other tasks rely on, so keep to it or record a deviation.
- **Check cheaply as you go, fully at the end.** Each task has its own "done when". Run the phase's full exit check once, when all its tasks are done. The exit check names the Python test files to run; do not run the whole Python suite unless Kyle asks.
- **Do not disturb a live benchmark.** Kyle's real runs are in `data/runs`, served by Docker, and a grid was running there when this plan was written. Never point a preview server at that folder or a copy of it: a Mission Control server starts any queued run it finds. Restarting or rebuilding the container ends the run in flight, so leave `docker compose up --build` to Kyle, once the queue is empty. `npm run build` replaces the files a server running from this checkout is serving, so check with Kyle first if one is in use.
- **Keep the plan true.** Tick each task when it is done. Set the phase's status in the table above when you start and when you finish. If what you built differs from what the plan said, add a line under Deviations in the phase doc. If that difference invalidates a later phase, amend that phase doc and note it.
- **Finish with one commit** once the exit check passes, covering the code and the updated plan files. Run `git status` before starting. If files you need already have changes that aren't yours, ask Kyle how to handle them, so your commit doesn't sweep up other work.
