# Phase 3: Table and charts

Part of [A landing field and fuller charts for Compare](README.md). Read that first.

**Goal:** The table shows each model's spread, time and tokens, every distance axis has a title, and the charts have the Pareto line and single runs. An Impeccable review of the whole page has passed, the mockup is gone and the documents match.

**Starts from:** Phase 2 done. Every run in the response has `landings` and its own `curve`, the marked model is shared by the whole page, and the previews on 8814, 8815 and 5177 work. The approved look is in `frontend/mockup/`, `approved/` and [phase 1's Approved section](phase-1-mockup.md#approved).

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. Landings on the strips, and a titled ruler

- [x] Done

On each model's strip, every scored landing of the sorted class is a short tick on the ground line, red where the glider broke, together with the score mark and the 95% bar as approved. One-shot rows, which have no test-flight lines, get ticks too. Landings past an end stand at that end.

The ruler carries the title "Distance flown (m)", and its numbers appear again under the last row. The phone's list has both as well. Strips are decoration for a screen reader, as today: the numbers are in the table.

- **Files:** modify `frontend/src/compare/Strips.tsx`, `Strips.module.css`, `plate.ts`, `plate.test.ts`, `CompareTable.tsx`, `CompareTable.module.css`, `ClassList.tsx`, `ClassList.module.css`.
- **Tests:** a tick per landing of every valid run; ticks past either end stay on the strip; a cell with no valid run has none.
- **Done when:** in the demo preview, a model's ticks lie under the same distances as its landings on the field, compared at three of them.

### 2. Time and tokens in the table

- [x] Done

Two narrow columns between the classes and the dark panel give the sorted class's average time and tokens per run, in the words `units.ts` already uses. A missing figure is a dash. They follow the sorted class, and disappear when the dark panel would be narrower than 420 px. They aren't sortable: the table is ranked by distance.

- **Files:** modify `frontend/src/compare/CompareTable.tsx`, `CompareTable.module.css`.
- **Done when:** in the demo and at 1280 px, sorting by another class changes both columns; with version 2's five classes at 1000 px they are gone and nothing is cut off.

### 3. The Pareto line, and single runs

- [x] Done

The distance chart comes first of the two and draws the line, its named models, single runs and the marked model's interval as in the README. The line follows the measure: time, tokens or cost each have their own.

- **Files:** modify `frontend/src/compare/chartData.ts`, `chartData.test.ts`, `CostChart.tsx`, `Charts.module.css`, `labels.ts`, `labels.test.ts`, `ComparePage.tsx`.
- **Interfaces:** `paretoFront(dots: readonly Dot[]): Dot[]`, cheapest first; `Dot` gains `runs: Point[]` and `plusMinus: number | null`.
- **Tests:** a model beaten on both counts is off the line; of two that cost the same, only the better one is on it; two that are equal in both are both on it; a score of 0 is never on it; one model alone makes a line; no model above 0 makes none; single runs without the chosen figure are left out; names on the line are placed before the others.
- **Done when:** in the demo, the models on the line for tokens match a check by hand of the table's distance and token columns.

### 4. Single runs in the improvement chart

- [x] Done

When the marked model has more than one run, each run's own curve is a thin line behind its average, with the same dashed part after its last flight. The other models keep one line each. A run whose curve is missing is left out.

- **Files:** modify `frontend/src/compare/chartData.ts`, `chartData.test.ts`, `ImprovementChart.tsx`, `Charts.module.css`.
- **Tests:** a run's line ends at that run's score; a model with one run gets no extra line.
- **Done when:** in the demo, marking a model with three runs shows three thin lines, and marking another moves them.

### 5. An Impeccable review of the whole page

- [x] Done

The finished page is reviewed as one piece, from field to charts, by the two reviewers that come with the Impeccable skill: `impeccable-finish-reviewer` against the visual contract, the approved screenshots and this README, and `impeccable-motion-reviewer` for the changes of class and marked model, with and without reduced motion. They look at the demo and at the real runs, in both themes, at 1680, 1280 and 390 px.

Material findings are fixed, and each one that isn't is listed under Deviations with the reason. A finding that would change what Kyle approved goes to Kyle first.

- **Files:** whichever of `frontend/src/compare/` the findings name.
- **Done when:** a second look by the finish reviewer has no material findings left.

### 6. The other documents, and the mockup

- [x] Done

- `frontend/README.md`, the Compare section: the field, where tracks come from and why they have their own request, the marked model, and the new parts of the charts.
- `ROADMAP_V2.md`, the entry on Compare's table: also names the field and this plan.
- `docs/plans/2026-12-22-runs-in-mongo/README.md`: the Compare entry it stores now has landings and single-run curves, and the ground tracks are one more thing worked out from the packed folder. If that plan has started by then, amend its phase docs as well.
- `docs/plans/2026-12-22-compare-redesign/README.md`: one line at the top saying that this plan builds on it and which three decisions it replaces.
- `.impeccable/surfaces/src-gliderbench-mission-control-static-index-html.md`: "Compare page structure" is no longer open; say in two or three sentences what was decided.
- The mockup and its launch entry are deleted. The screenshots in `approved/` stay.

- **Files:** modify the five documents and `.claude/launch.json`; delete `frontend/mockup/`.
- **Done when:** searching the first four documents for "Compare" finds nothing the page no longer does, and `frontend-compare-mockup` appears nowhere outside `docs/plans/`.

## Exit check

Run once, when every task above is done.

```bash
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=.pytest_tmp_claude/field_p3 tests/test_compare.py tests/test_tracks.py
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run format:check
npm --prefix frontend test
npm --prefix frontend run build
```

By hand, in the previews, in both themes:

- The whole page beside the approved screenshots, at desktop width and at 390 px, with the demo and with the real runs. Show Kyle the pairs.
- Mark a model from the standings, the table and each chart in turn. The other places follow each time.
- Switch to one-shot: the improvement chart goes and the distance chart takes the full width.
- Every distance axis on the page has a title.
- With rows open, the document is no wider than the window at 360, 390, 760, 1000, 1280 and 1680 px.
- The home page and a run page look as they did: `tokens.css` is shared with them.

When it passes: set this phase to `done` in the README's table and make one commit with the code and the updated plan files. The page reaches Kyle's own Mission Control only when Kyle rebuilds the container.

## Deviations

- Phase 2's field had a fault that showed only with a page as tall as its window: the scrollbar came and went for ever and the page went blank. `useStage.ts` now keeps the narrower width while the window's size stays the same, with a test, and a sweep of 324 window sizes found no blank page.
- `Dot` also has `invalid`, because `runs: Point[]` can't say which runs get the red cross.
- The time column is 84 px and the tokens column 54 px: "1 h 56 min" ran into the tokens at the mockup's widths. The dark panel may be 400 px wide beside them, not 420, so that five classes still fit at 1280 px with a scrollbar.
- After the review, a grey name in the distance chart may not cover a line, the interval or a single run, and is left out when nothing beside its dot is free. In the crowded demo at 1280 px that leaves out 27% of the names, counted with each model marked in turn, against 10% before. On the real runs it hardly changes. Pointing at a model names it.
- The motion reviewer may not run a browser, so another agent recorded the frames it judged. Before that it named six suspected faults from the code. Five were real when measured and are fixed: the number moved twice, landing dots blinked on a second visit, movement ran past 0.8 s when tracks came late, late strip flights ran a clock of their own, and single runs set out from false places when the measure changed.
- The number's place is now decided when the tracks are known, at the latest after 120 ms. Tracks are asked for at once in a new view and after 50 ms when the pointer moves, not after 120 ms as phase 2 had it. Tracks that come later than that grow in 300 ms.
- The mockup's phone list drew a line under every run of an opened row. The app draws it under model rows only.
- Left as they are, being minor: the strip's test flights can begin slightly left of 0, the Starter label can touch a landing dot in a very low window, and the Starter line is hidden under a score that equals it.
