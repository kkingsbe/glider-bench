# A landing field and fuller charts for Compare

**Status:** ready <!-- draft → design approved → ready. After that, progress is tracked in the Phases table. -->
**Written:** 2026-12-24
**Builds on:** [Redesign the Compare page](../2026-12-22-compare-redesign/README.md). Everything it settled still holds unless Decisions below says otherwise.

## Problem

Kyle finds the redesigned Compare page a fine first look, but too simple. Three things are behind that:

- **It lost plots people expect.** The Pareto frontier, the dots for single runs and the spread of the scored flights all went in the redesign. Of seven leading benchmark sites looked at on 2026-12-24, four draw a Pareto line on their cost chart (Vending-Bench 3, Artificial Analysis, HAL and Vals AI) and five show how uncertain a score is.
- **The flights behind the score are missing.** The dark panel beside the table draws *test* flights. The 20 held-out flights that make the score are not on the page at all.
- **The panel's ruler has no title.** Kyle read it as having no x axis.

It also opens on a table, which is useful but not something you remember.

## Goals

- The page opens on a view of the scored flights that is striking, and true to scale.
- Which model leads the chosen class, and by how much, can be read without scrolling on a 1280 × 800 window.
- For any model, the spread of its scored flights can be seen, and compared with the other models'.
- The models that nothing else beats on both distance and time (or tokens, or cost) are marked by a line.
- With repeat runs, single runs can be told apart from the average wherever a chart shows one.
- Every distance axis has a title.
- Nothing scrolls sideways at any width from 360 px up.

## Non-goals

- Distance by wind type. Since version 4 no seed has a mean wind above 3 m/s, and Kyle regards wind as a slight source of entropy. The run page still shows the wind of each flight.
- Running the repeats. Kyle does that. The page must look right with one run per model and with many.
- The reference glider's own flights. Only its score is stored, so it stays a line.
- Opening one flight from the field. The run page has no address for a single held-out flight.
- An overall score across classes, a colour per model, or explanations on the page: all settled on 2026-12-22.
- Any change to scoring, seeds, `soarsim` or what a run saves.

## Design

### The page

```
Compare  [Iterative|One-shot] [Blank|Starter] [Open|Built-up|Printed]  Benchmark [v4 ▾]
┌──────────────────────────────────────────────────────────────────────────────────────┐
│ Printed                    ·            ┃ 30.6 m                    ┊                │
│ Ling-3.0-tiny     30.6        ╭──────·  ┃ Ling-3.0-tiny             ┊                │
│ gemma-4-E4B       23.4   ╭────╯  ·      ┃ 20 flights       ·        ┊                │
│ Qwen3.5-4B         8.4 ╭─╯───────────·──✈─────·                     ┊ Reference      │
│ ══════════════════════════════──────────┃──────────·                ┊ glider 44.4    │
│                         ╰──╮  ·   ╰───· ┃                           ┊                │
│                            ╰──────·     ┃        ·                  ┊                │
│ ▀▀▀▀▀▀▀▀▀▀▀▀▀▀           ▀▀▀▀▀▀▀▀▀▀▀▀▀▀           ▀▀▀▀▀▀▀▀▀▀▀▀▀▀                     │
│ 0            10            20            30            40           50   Distance (m) │
└──────────────────────────────────────────────────────────────────────────────────────┘
Model             OPEN  BUILT-UP  PRINTED ▾  Time   Tokens │ test flights, side view
Reference glider  56.1  42.7      44.4                     │                      ▼
▸ Ling-3.0-tiny   22.7  –         30.6       12 min 1.1M   │ ~~~~~~~✈  ' ''|'' ' '
…
┌ Printed: distance against [Time|Tokens] ┐  ┌ Printed: improvement by test flights ┐
│              ┌────────────● Ling        │  │                       ____·····      │
│     ●────────┘   ○ gemma                │  │              ____----'               │
└─────────────────────────────────────────┘  └──────────────────────────────────────┘
```

Order from the top: controls, the landing field, the table, the line about waiting runs, two charts. All of them show the chosen class and share one marked model.

### The landing field

The field is the ground seen from straight above, thrower at the left, distance to the right. It runs from one edge of the window to the other, on the dark plate. **One metre is the same length in both directions**, and gliders are drawn at that scale too, so a 1.7 m wing really is 1.7 m of field.

For the **marked model** it draws, in bright ink:

- the ground track of every scored flight, from throw to landing: 20 per run, fainter as there are more. A flight that broke is red;
- a dot where each one landed;
- a full-height line at the model's score, with the number set very large beside it, then its name and how many flights it averages. From three runs up, a flat band behind the line shows the 95% interval;
- the glider of its best run, on the centre line at its score.

**Every other model** in the class shows only its landings, as small grey dots, so the field stays readable with seven models and three runs each. The reference glider, and the starter under Starter, are dashed lines with their names.

**The standings** sit in the upper left corner: the class's models, best first, each with its distance. Tracks leave the thrower in a narrow bundle and only fan out after about 10 m, so that corner stays clear. It holds eight names; more than that ends in "and 3 more", which leads to the table. A model with no valid design is listed with those words instead of a number.

**Marking a model.** The leader is marked at first. Pointing at or focusing a model anywhere on the page marks it for as long as that lasts. Clicking or tapping its name in the standings keeps it marked until it is clicked again, Escape is pressed, or the class no longer has it. Dots on the field don't react to the pointer: they lie too close together, and the field would flicker.

**Height.** It follows how far flights land to the side, over every class of the table on show, between 4 and 13 m each way. So it stays the same when the class changes. A sketch on real runs showed why it can't be fixed: under Starter, landings reach 18 m sideways, while under Blank in the Open class everything lies within 20 cm of the centre line. A landing further out is a small arrowhead on the edge at its distance.

**The scale** ends on a whole 5 m, past the reference and past the longest landing of the version. One lucky flight can't stretch it beyond 1.25 times the greater of the best score and the reference; a landing further out is an arrowhead on the right edge. The table's panel and both charts use the same end, as they do today.

**Movement.** When the class, mode, start, version or marked model changes, tracks grow from the thrower, the glider travels to its score and the number changes with it, in under 0.8 s. A refresh with the same runs moves nothing. With reduced motion everything is simply in place.

**When something is missing:**

| Case | The field shows |
| --- | --- |
| No model in the class has a valid design | The ruler and the reference line, and "No valid design in Open yet" |
| No run in the class | The same, with "No scored runs in Open yet" |
| Some of the marked model's runs are invalid | The valid runs' flights, and "1 of 3 runs invalid" under the number, which counts those runs as 0 |
| Tracks still loading | Landings, number and line at once; tracks grow in when they arrive |
| A run from before flights were saved (versions 1 to 3) | Landings only, and "Flight tracks were first saved in version 4" |
| A run that has tracks for some flights | Those, and landings for the rest |

A screen reader gets the standings as a list of buttons, and the field as an image with a sentence: the marked model, its score, how many flights, the shortest and longest landing.

### The table

It keeps its layout, with three changes:

- **Time and tokens** of the sorted class get a narrow column each, between the classes and the dark panel. They drop out when the panel would be less than 420 px wide; the chart and the opened row still have them.
- **Each scored landing is a short tick** on the ground line of a model's strip, as on the home page. The strips then compare the spread of all models at once, which the field does for one.
- **The ruler gets a title,** "Distance flown (m)", and its scale is repeated under the last row.

### The charts

**Distance against time, tokens or cost** comes first.

- The **Pareto line** joins the models that no other model beats on both counts. It is drawn as steps: flat at a model's distance until the next one's cost is reached, then up, and on to the right edge. A model that scored 0 is never on it, or failing fast would count as good value.
- Models on the line are bright and named. The others are grey, and named while there is room: names of models on the line are placed first, and a name that would cover another is left out until its model is marked.
- With repeats, each run is a small dot joined to its model's average by a thin line. From three runs up the marked model also gets its 95% interval.

**Improvement by test flights** keeps its form. With repeats, the marked model's single runs are drawn thin behind its average. One-shot has no test flights, so there the first chart takes the full width.

### Phone

Below 760 px the class picker, now part of the controls, sits above the field. The field keeps its equal scale, which makes it a strip about 130 px high at 390 px. The number and name stand above it, and the ranked list right below takes the place of the standings. The charts stack at the end.

### Look

Kyle chose to push the current style, not replace it. The visual contract in `.impeccable/surfaces/src-gliderbench-mission-control-static-index-html.md` applies: Marey's long-exposure photographs of flight, bone ink on a near-black plate, a striped metre ruler, flat colour and 1 px rules. Red only means broken, amber only means live, and there are no glows, gradients or soft shadows. The light theme keeps the same roles on paper.

Three moves make it stronger, and everything else stays quiet so that they count:

1. the field from edge to edge, the only thing on the page that leaves the margins;
2. one very large number, the marked model's score, with about 56 px as the starting point. It is the only new type size;
3. real tracks at true scale, dense at the throw and fanning out.

### Data

```mermaid
flowchart LR
  S[("Run folders<br/>run_summary.json")] --> C["compare.py"]
  C -->|"GET /api/compare<br/>now with every landing"| V["View: version, mode,<br/>start, class"]
  T[("eval/flights/seed_NN/<br/>telemetry.csv")] --> K["tracks.py<br/>at most 48 points a flight,<br/>kept in memory"]
  K -->|"GET /api/compare/tracks?runs=…<br/>only the marked model's runs"| F
  D["GET /api/compare/gliders<br/><i>as today</i>"] --> F
  V --> F["Landing field"]
  V --> B["Table and strips"]
  V --> P["Charts: Pareto line,<br/>improvement"]
  M["Marked model:<br/>leader, pointed at or kept"] --> F & B & P
```

Checked on Kyle's runs on 2026-12-24: all 75 valid scored runs have 20 landings with a sideways position, and all 24 valid version 4 runs have the 20 tracks. Reading one run's tracks took 0.12 to 0.2 s outside Docker. That is why tracks have their own request, and only for the marked model.

`CellRun` and the rest of `/api/compare` keep what they have and gain:

```ts
interface CellRun {
  // … as today
  /** The scored flights in seed order; empty when the design is invalid. */
  landings: { seed: number; x_m: number; y_m: number; broke: boolean }[];
  /** This run's own improvement curve; null where the cell's is. */
  curve: { flights: number; score_m: number; flying: boolean }[] | null;
}

/** GET /api/compare/tracks?runs=a,b — at most 12 runs. */
interface TracksResponse {
  tracks: Record<string, RunTracks>; // by run id
}
type RunTracks =
  | { flights: { seed: number; points: [x_m: number, y_m: number][] }[] }
  | { missing: string }; // why there are none, in words for the page
```

`x_m` is the landing as measured, which can be negative. The score counts such a flight as 0, and also one the simulator ended for a reason that scores nothing (`ZERO_SCORE_TERMINATIONS` in `scoring.py`; none of the 1,500 saved landings is one). The mean of the dots and the line at the score can therefore differ slightly.

## Decisions

| Decision | Chosen | Rejected, and why | Decided by |
| --- | --- | --- | --- |
| What the page opens on | The landing field | Table first: recommended, as it answers "who is best" at once. Pareto chart first, like ARC Prize: puts value before who is best | User |
| Look | Push the current style | A colour per model: reverses the choice of 2026-12-22 and repeats after about eight. A new style: wouldn't match the run page | User |
| Wind | Not a dimension on this page | A grid of flights grouped by wind type, proposed earlier the same day: wind is now only a slight source of entropy | User |
| Repeat runs | Kyle runs them; the page adapts | – | User |
| Who is best, with the table moved down | Standings inside the field | A column beside the field: makes it a quarter narrower. Nothing: the first screen wouldn't rank anyone | Claude's call |
| What the field draws for other models | Landings only | All tracks: about 420 paths with seven models and three runs, and in the sketch the grey ones added clutter, not information | Claude's call |
| Shape of the field | Seen from above, equal scale both ways | The 3D view: loads three.js on this page and puts perspective on distances meant to be compared. Side view: the table's panel already is one | Claude's call |
| Lines across the field | Straight, at each 10 m | Arcs like a javelin sector: the score is distance straight ahead, not from the thrower, so arcs would mislead | Claude's call |
| Height of the field | Follows the data, 4 to 13 m each way | Fixed: mostly empty for the blank start. Following the class: the table would jump at each click | Claude's call |
| Choosing the class | A switch in the controls as well as the column heads | Column heads only: they are now below the field they control | Claude's call |
| Keeping a model marked | A click on its name; not in the address | In the address: setup ids are long, and the leader is what a visitor should see first | Claude's call |
| Order of the charts | Distance against time first | Improvement first, as today: five of the seven sites have a cost chart, and two of them open on it | Claude's call |
| Shape of the Pareto line | Steps | Straight lines between models, as on Vending-Bench and HAL: suggests results between two models that nobody has measured | Claude's call |
| "Efficient" shaded quadrant | None | As on Artificial Analysis and Vals AI: where it starts is arbitrary | Claude's call |
| Which single runs the improvement chart shows | The marked model's | Every model's: seven models with three runs is 21 lines, the reason they were dropped before | Claude's call |
| Where tracks come from | A request of their own, on demand | In `/api/compare`: reading every run's 20 files would add seconds to a page that already takes about 2 in Docker | Claude's call |
| Mockup first | Yes, approved by Kyle before the build | Straight into React: last time the first look was sent back, and this one depends on its look more | Claude's call |

These replace three decisions of 2026-12-22: the best-value line is back, single runs are drawn, and the spread of landings is on the page again.

## Risks

- **Most version 4 results are weak so far.** 25 of 49 scored runs have no valid design, and the default view (Open, iterative, blank) has one model with one, at 3.7 m. The first screen will look bare there until more runs finish. The mockup has to show that case, not only the full one.
- **Overlap with [Keep finished runs in Mongo](../2026-12-22-runs-in-mongo/README.md),** still a draft. Tracks and landings become two more things it has to store. Phase 3 adds them to that plan.
- **Kyle's running container is one commit behind `main`.** It lacks the two charts and the opened rows that this plan builds on. That needs a rebuild whenever suits the queue, and doesn't hold up this plan.

## Phases

| # | Phase | Goal | Exit check | Status |
| --- | --- | --- | --- | --- |
| 1 | [Mockup](phase-1-mockup.md) | Kyle has approved how the field, table and charts look and move, on real runs and on a made-up full grid, in dark, light and on a phone | Kyle's approval, recorded in the phase doc | not started |
| 2 | [The landing field](phase-2-landing-field.md) | Compare opens on the field, with real tracks, standings, the class switch and a model that can be kept marked. Table and charts work as before below it | `tests/test_compare.py`, the new tracks tests, the frontend checks, and the page compared with the mockup | not started |
| 3 | [Table and charts](phase-3-table-and-charts.md) | Landing ticks, time and tokens, axis titles, the Pareto line and single runs are in. An Impeccable review has passed, the mockup is deleted and the documents match | The same, plus the review's findings settled | not started |

<!-- Status is one of: not started, in progress, done. -->

The page works after each phase.

## Working this plan

This directory is the whole plan. This README is the design and the index; each `phase-N-<name>.md` holds the tasks for one phase.

- **One phase per fresh session.** Read this README and the phase doc, then do that phase and nothing beyond it. The session orchestrates subagents however suits the work; tasks are listed in order, and one subagent may take several.
- **Tasks say what to build, not how to type it.** The code is yours to write. An interface given in a task is a contract other tasks rely on, so keep to it or record a deviation.
- **Use the Impeccable skill for anything visible,** within the look described above.
- **Check cheaply as you go, fully at the end.** Each task has its own "done when". Run the phase's full exit check once, when all its tasks are done. Run only the Python test files a phase names: Kyle doesn't want the full suite, which takes 12 to 20 minutes.
- **Do not disturb a live benchmark.** Kyle's real runs are in `data/runs`, served by Docker on port 8770, with a queue. A Mission Control server starts any queued run it finds, so never point one at that folder or at a full copy of it. Previews read port 8770 with GET requests only, or serve a copy that holds only scored runs. Restarting or rebuilding the container ends the run in flight, so leave that to Kyle.
- **Stay out of `soarsim`, `scoring.py` and `seeds.py`.** The simulator and the scoring are fingerprinted, and a change would make finished runs look out of date.
- **Stop only what you started.** Other sessions run servers on this machine. Stop a server by its own id, never by process name.
- **Keep the plan true.** Tick each task when it is done. Set the phase's status in the table above when you start and when you finish. If what you built differs from what the plan said, add a line under Deviations in the phase doc. If that difference invalidates a later phase, amend that phase doc and note it.
- **Finish with one commit** once the exit check passes, covering the code and the updated plan files. Run `git status` before starting. If files you need already have changes that aren't yours, ask Kyle how to handle them.
- **In a worktree,** `preview_start` still reads the main checkout's `.claude/launch.json`, and the `.venv` still imports `gliderbench` from the main checkout. Set `PYTHONPATH` to the worktree's `src` in the launch entry, or the preview serves the wrong code.
