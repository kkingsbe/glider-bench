# Phase 3: Charts and open rows

Part of [Redesign the Compare page](README.md). Read that first.

**Goal:** Each row's best glider stands on the plate at its score. Below the table, two charts compare every model in the sorted class. Opening a row shows each run's glider, time, tokens and a link. The mockup is gone and the other documents describe the new page.

**Starts from:** Phase 2 done. The response already carries `curve`, `wall_s`, `tokens`, `usd` and `runs` for every cell. The approved look is in `frontend/mockup/`, `approved/` and [phase 1's Approved section](phase-1-mockup.md#approved). The previews `mission-control-compare`, `mission-control-compare-demo` and `frontend-compare` exist; the demo runs have no design files, so gliders can only be seen in the real one.

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. A glider from above

- [x] Done

`GET /api/compare/gliders?runs=a,b,c` returns a `GlidersResponse` (README) for up to 60 runs. One request serves a whole opened row, and one serves the best run of every row on the plate.

- The outline is the airframe's outside parts seen from above: surfaces, members and pods. Inside parts, ballast and joints are left out. Points are metres, x to the glider's right and y toward its nose.
- It is drawn from the design that was scored. `_scored_design` in `held_out.py` finds that file from the scorecard's `design_sha256`; it becomes a public function that both use.
- A run without a drawing gets a `missing` sentence that a visitor can read: one for no design file, one for a design that can't be built, one for a run that doesn't exist. The validator's own messages are long and technical, and stay on the run page.
- An invalid design that can still be built, such as one thrown too fast, is drawn.
- More than 60 ids, or none, is a 400. Ids are checked the way other run endpoints check them, so a path can't be passed in.

The drawing code stays in `mission_control/`. `soarsim` is fingerprinted, and a change there would make every finished run look out of date.

- **Files:** create `src/gliderbench/mission_control/gliders.py`, `tests/test_gliders.py`; modify `src/gliderbench/mission_control/server.py`, `src/gliderbench/mission_control/held_out.py`.
- **Interfaces:** `GlidersResponse` as in the README; `scored_design(run_dir: Path, digest: str | None) -> Path | None`; `build_gliders(runs_dir: Path, run_ids: list[str]) -> dict[str, Any]`.
- **Tests:** every design in `examples/` gives an outline whose width matches its span and whose length matches its length, within a centimetre; it is symmetric for a symmetric design, and the nose is at the top; the frozen submission is drawn when the workspace file was changed afterwards; each kind of missing drawing; an invalid but buildable design is drawn; too many ids, no ids and an id with a path in it are refused.
- **Done when:** `tests/test_gliders.py` and `tests/test_held_out_replays.py` pass.

### 2. Rows that open

- [x] Done

A row opens and closes with a button that works by mouse, touch and keyboard (`aria-expanded`). Several can be open at once, and they stay open while data refreshes or the view changes. Open rows aren't kept in the address.

Under each class the row lists that setup's runs, best first, each with its drawing, score, time, tokens, test flights used out of the budget, and a link to its run page. "Not submitted, scored the design it left" appears for `recovered` and `none`. Above them stand the model's full id and its settings, one line each, from `modelConfigLines`. On a phone only the chosen class is shown.

All drawings in a row share one scale, with the span written under each. They use the theme's line colours, not the material colours of the 3D view. A drawing has a text alternative with the span and length. They are fetched when the row opens and kept: a finished run's design never changes.

The same outlines go on the plate: for each setup, the glider of its best valid run in the sorted class, filled, nose to the right, above the landing mark. All gliders of a class share one scale. When the plate redraws, they travel to their scores with the lines.

- **Files:** create `frontend/src/compare/OpenRow.tsx`, `GliderOutline.tsx` with CSS modules, `outline.ts` and `outline.test.ts`; modify `CompareTable.tsx`, `ClassList.tsx`, `Strips.tsx`, `plate.ts`, `plate.test.ts`, `api.ts`, `types.ts`.
- **Tests:** a row's scale fits its largest glider and is the same for all of them; a row with no drawings at all still lays out; the plate's scale is set by the largest best-run glider in the class, and a setup without a valid run has none; the "not submitted" text appears for the right kinds only.
- **Done when:** in the real preview, version 2, opening Qwen4-35B-A3B shows its four gliders, and opening LFM3-1.7B shows the sentence for a design that can't be built.

### 3. Improvement by test flights

- [x] Done

One line per setup in the sorted class, from `curve`: solid while `flying`, dashed after. With one run the change falls at its last flight, `flights_used`; with several, at the last flight of the run that flew longest. Lines end at the table's number and are named there, with names moved apart where they would collide. The reference glider and, for Starter, the starter's score are thin labelled lines. The distance axis ends at the table's `maxM`, with the same striped ruler, so the chart and the plate agree.

The chart isn't shown for one-shot. A setup whose curve is null isn't drawn, and a line under the chart says how many are missing and that their runs didn't record test flights.

- **Files:** create `frontend/src/compare/ImprovementChart.tsx`, `chartData.ts`, `chartData.test.ts`; modify `ComparePage.tsx`, and `usePlot.ts` if the shared drawing hook needs it.
- **Tests:** a line's last point equals the cell's `mean_m`; the split between solid and dashed falls at the last flight, including for a run that never flew and one that used every flight; missing curves are counted.
- **Done when:** in the real preview, version 2, Built-up, starter, the Qwen4 line is solid to its 16th flight and ends at 18.5 m. Its last checkpoint, where the old chart stopped, is 13.2 m.

### 4. Distance against time, tokens or cost

- [x] Done

One named point per setup in the sorted class: its mean distance against its average time, on a log axis. A switch changes the axis to tokens, and to USD when a run in this table has a price. The choice is `x` in the address. Time reads as minutes and hours, and tokens as 0.2M, 15.8M. Setups without the chosen figure aren't drawn, and a line under the chart says how many. The labels of the reference and starter lines keep clear of points that lie on those lines, which the mockup didn't manage.

On wide windows the two charts sit side by side. When only this one is shown, it doesn't stretch to the full width.

- **Files:** create `frontend/src/compare/CostChart.tsx`; modify `chartData.ts`, `chartData.test.ts`, `ComparePage.tsx`.
- **Tests:** USD is offered only when a run in the table has a price; an address asking for USD without one falls back to time; setups without a figure are counted; one single point, and several with the same value, give a usable axis.
- **Done when:** in version 1 of the real preview, switching to tokens draws the setups that recorded them and counts the rest.

### 5. One highlight everywhere

- [x] Done

Pointing at, focusing or tapping a setup in the table, the list or either chart marks it in all of them and dims the others. A tap elsewhere clears it. No setup has a colour of its own: the leader of the sorted class is bright, the others are grey, and the marked one becomes bright. On the plate, the marked row's flight lines get stronger.

- **Files:** modify `frontend/src/compare/highlight.ts`, `ComparePage.tsx`, `Strips.tsx`, the chart components.
- **Done when:** with the demo's largest class, each setup can be followed from the table to both charts by mouse, by keyboard and by tapping at 390 px.

### 6. The other documents, and the mockup

- [x] Done

- `PRODUCT.md`: comparing models is for visitors as well as for the person running the benchmark. The app itself stays local and single-user.
- `ROADMAP_V2.md`: the Mission Control entries that describe Compare's panels per class and its Current / Archive switch describe the new page.
- `docs/plans/2026-12-22-runs-in-mongo/README.md`: it relies on picking runs for Compare and on an archive view there. Now Compare leaves out runs archived by hand and nothing else, because older versions are reached through the version picker, and ticked runs are never compared. If that plan has started by then, amend its phase docs as well.
- `frontend/README.md`: a short section on how Compare is put together: one response, the pivot in the browser, where the rules and the drawings are.
- The mockup and its launch entry are deleted. The screenshots in `approved/` stay.

- **Files:** modify the four documents and `.claude/launch.json`; delete `frontend/mockup/`.
- **Done when:** searching those documents for "Compare" finds nothing that the page no longer does.

## Exit check

Run once, when every task above is done. The two pytest commands don't depend on each other, so run them side by side.

```bash
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=.pytest_tmp_claude/compare_p3a tests/test_compare.py tests/test_gliders.py
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=.pytest_tmp_claude/compare_p3b tests/test_held_out_replays.py tests/test_airframe.py
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run format:check
npm --prefix frontend test
npm --prefix frontend run build
```

By hand, in the previews, in both themes:

- The whole page beside the approved screenshots, at desktop width and at 390 px, with the demo and with version 2 of the real runs. Show Kyle the pairs.
- Open three rows, sort by another class and switch to one-shot. The rows stay open, the improvement chart goes, and nothing jumps back to the top.
- With rows open, the document is no wider than the window at the widths listed in phase 2, task 6.
- Follow a run's link and come back. The view is as it was.

When it passes: set this phase to `done` in the README's table and make one commit with the code and the updated plan files.

## Deviations

- **Charts are SVG drawn in React, like the plate, not Observable Plot.** Names that keep clear of points and of each other, and marks that light up together with the table, needed control over every element. `usePlot.ts` and the helpers only it used are gone. `plotCommon.ts` stays, because the run page's charts use it.
- **More, smaller files:** `frame.ts`, `ChartFrame.tsx`, `labels.ts` (with tests), `units.ts`, `Switch.tsx` and `OpenButton.tsx`.
- **Marking:** in the table the marked row is raised and its flights get stronger, but the other rows aren't dimmed; only the charts dim the rest. The approved mockup does the same. Marks in the charts take no keyboard focus: focusing a row's button marks its setup in both charts.
- **Open rows are remembered while the app is open,** so they are still open on the way back from a run.
- **Two sentences for a missing design instead of one:** "The model left no design." where it never wrote one (5 of the 62 real runs), and another where the scored file wasn't kept.
- **`scored_design` skips a file that doesn't exist,** also when the scorecard has no digest.
- **The page body grows with its content (`tokens.css`).** It was one window high, so on a long page the header scrolled away and rows showed above the table's own header. This changes every page: the header now stays in view above 760 px. On phones it is three lines high, so there it scrolls away (`shell.css`).
