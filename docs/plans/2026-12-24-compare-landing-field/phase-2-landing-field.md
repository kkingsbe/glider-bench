# Phase 2: The landing field

Part of [A landing field and fuller charts for Compare](README.md). Read that first.

**Goal:** Compare opens on the landing field, with real tracks, standings, a class switch and a model that can be kept marked. The table and the two charts stand below it and work as before.

**Starts from:** Phase 1 done. The approved look is in `frontend/mockup/`, `approved/` and [phase 1's Approved section](phase-1-mockup.md#approved). `frontend/README.md` explains how Compare is put together.

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. Previews with real and made-up runs

- [x] Done

The launch entries `mission-control-compare` (8814), `mission-control-compare-demo` (8815) and `frontend-compare` (5177) exist, but their folders under `.pytest_tmp_claude/compare/` are gone. Fill them again:

- `runs/`: a copy of the runs in `data/runs` that have a `run_summary.json`, and nothing else. A queued run in that folder would be started by the preview.
- `demo/`: what `tests/compare_fixtures.py` writes.

The made-up runs get what the field needs: a sideways landing position for every flight, including some far out and one behind the thrower, and saved tracks for some runs, with a few flights missing from one of them. Other runs stay without tracks, as in versions 1 to 3. The fixtures write only the files the readers use.

- **Files:** modify `tests/compare_fixtures.py`.
- **Done when:** both servers start, neither launches a run, and `http://127.0.0.1:8814/api/compare` lists the version 4 models.

### 2. Landings and single-run curves in the response

- [x] Done

Every run in `/api/compare` carries its `landings` and its own `curve`, as in the README. Landings come from the scorecard's `seed_results`, which is already loaded, so the response needs no further files. A result without a sideways position (a hand-made or very old scorecard) counts as 0 m to the side. An invalid run has no landings.

A single run's curve follows the same rules as the cell's: it ends at the run's score, and is null for one-shot and where flights weren't recorded.

- **Files:** modify `src/gliderbench/mission_control/compare.py`, `tests/test_compare.py`, `frontend/src/compare/types.ts`, `frontend/src/compare/fixtures/sample.ts`.
- **Interfaces:** `CellRun.landings` and `CellRun.curve` as in the README.
- **Tests:** landings come in seed order with distance, side and break; a landing behind the thrower stays negative; an invalid run has none; a scorecard without `y_land_m` gives 0; a cell with one run has the same curve as that run; with several runs each keeps its own.
- **Done when:** `tests/test_compare.py` passes.

### 3. Ground tracks on request

- [x] Done

`GET /api/compare/tracks?runs=a,b` returns a `TracksResponse` (README) for up to 12 runs, read from `eval/flights/seed_NN/telemetry.csv`. Each track has at most 48 points, spread evenly along its length on the ground, and always keeps the first and the last. The last point is where the scorecard says the flight landed.

A run's tracks are read once and kept in memory, with a limit on how many runs are kept, because a finished run's files never change. A run without saved flights gets a `missing` sentence a visitor can read, and a flight whose file is absent or unreadable is left out. No flight is ever flown again for this: that takes seconds each. The checks on run ids are the ones `build_gliders` makes, shared rather than copied.

- **Files:** create `src/gliderbench/mission_control/tracks.py`, `tests/test_tracks.py`; modify `src/gliderbench/mission_control/server.py`, `src/gliderbench/mission_control/gliders.py` (the shared id check).
- **Interfaces:** `TracksResponse` as in the README; `build_tracks(runs_dir: Path, run_ids: list[str]) -> dict[str, Any]`.
- **Tests:** a track starts at the throw and ends at the scorecard's landing; it never has more than 48 points; a flight that circles back keeps its shape; a missing file leaves out one flight and not the run; a run without saved flights and a run that doesn't exist each say so; no ids, 13 ids and an id with a path in it are refused; a second request reads no files.
- **Done when:** `tests/test_tracks.py` and `tests/test_gliders.py` pass.

### 4. The rules of the field, without the field

- [x] Done

A plain module works out what the field shows, so it can be tested without a browser:

- the end of the scale, now counting landings, with the limit for one lucky flight. `rulerEnd` in `table.ts` changes for the whole page, so the field, the strips and the charts still agree;
- how far the field reaches to each side: enough for 95% of the landings in the table on show, over all its classes, and between 4 and 13 m;
- where each landing goes, or on which edge its arrowhead stands;
- the standings: order, number or "no valid design", and what the "and 3 more" line says;
- which model is marked: the one pointed at, else the one kept, else the leader, and never one the class doesn't have.

- **Files:** create `frontend/src/compare/field.ts`, `field.test.ts`; modify `table.ts`, `table.test.ts`.
- **Interfaces:**
  - `fieldReach(rows: readonly TableRow[]): number` (metres to each side)
  - `standings(rows: readonly TableRow[], column: number, limit: number): { shown: Standing[]; more: number }`
  - `markedSetup(rows: readonly TableRow[], column: number, pointed: string | null, kept: string | null): string | null`
- **Tests:** each rule above; one landing at 140 m doesn't stretch the scale past the limit; landings all within 20 cm give a reach of 4 m; the reach is the same whichever class is chosen; a kept model that is missing from the new class gives way to the leader and is marked again on return.
- **Done when:** `field.test.ts` and `table.test.ts` pass.

### 5. Marking a model, and choosing the class

- [x] Done

Marking follows the README: pointing at or focusing a model lasts as long as that does, and clicking its name in the standings keeps it. Another click on it, or Escape, lets it go. Today a click anywhere clears the mark; that stays for the passing mark and no longer touches a kept one.

The class switch joins the controls and sets the same `class` in the address as the column heads. On a phone it replaces the picker inside `ClassList`.

- **Files:** modify `frontend/src/compare/highlight.ts`, `ViewControls.tsx`, `ViewControls.module.css`, `ComparePage.tsx`, `ClassList.tsx`, `ClassList.module.css`.
- **Interfaces:** `useMarked(): { pointed: string | null; kept: string | null; keep(setup: string | null): void }` replaces `useLitSetup`.
- **Tests:** none beyond task 4; the rules live there.
- **Done when:** in the demo preview the class can be changed from the switch and from a column head, each follows the other, and the Back button undoes it.

### 6. The field on screen

- [x] Done

The field as approved, above the table, from edge to edge of the window while the rest of the page keeps its margins. It is SVG drawn in React, like the strips and the charts, in the theme's colours. Tracks are fetched for the marked model only, once the pointer has rested on it for about an eighth of a second, and kept after that. More than 12 runs are asked for in several requests.

The glider comes from `useGliders`, at the field's own scale. Every case under "When something is missing" is handled, including a request for tracks that fails: the landings stay and nothing else on the page is affected. The standings are buttons in a list; the drawing is one image with the sentence described in the README.

- **Files:** create `frontend/src/compare/LandingField.tsx`, `LandingField.module.css`, `Standings.tsx`, `Standings.module.css`; modify `api.ts` (add `useTracks`, on the pattern of `useGliders`), `ComparePage.tsx`, `ComparePage.module.css`, `frontend/src/styles/tokens.css` (the one new type size).
- **Done when:** in the real preview, version 4, Printed, iterative, starter shows the same picture as the mockup; version 2 shows landings and the sentence about tracks.

### 7. Movement and the phone

- [x] Done

The approved movement when the scene or the marked model changes, using the timing and easing already in `Strips.module.css`. A refresh every 15 seconds with the same runs moves nothing. When a new run finishes, its flights join without the rest being drawn again. Reduced motion shows the end state at once, including the number.

Below 760 px the field is the strip described in the README, with the number and name above it and no standings.

- **Files:** modify the files from task 6 and `ClassList.tsx`.
- **Done when:** with the network slowed in the browser's tools, switching class three times quickly ends on the last one with only its tracks; at 360 px the document is no wider than the window.

## Exit check

Run once, when every task above is done. The two pytest commands don't depend on each other, so run them side by side.

```bash
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=.pytest_tmp_claude/field_p2a tests/test_compare.py
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=.pytest_tmp_claude/field_p2b tests/test_tracks.py tests/test_gliders.py tests/test_held_out_replays.py
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run format:check
npm --prefix frontend test
npm --prefix frontend run build
```

By hand, in the previews, in both themes:

- The field beside the approved screenshots, at desktop width and at 390 px, with the demo and with the real runs. Show Kyle the pairs.
- At 1280 × 800 the leader and its score can be read without scrolling.
- Change class, mode, start and version, then go back step by step with the browser's Back button. Open rows stay open.
- Keep a model with the keyboard only, move through the page, and let it go with Escape.
- The table and both charts look and work as they did before this phase, apart from the longer scale and, on a phone, the moved class picker.
- The browser's network log shows tracks requested only for models that were marked, and each run once.

When it passes: set this phase to `done` in the README's table and make one commit with the code and the updated plan files.

## Deviations

- The rules are split over more modules than task 4 lists: `fieldPlace.ts` places the large number, `fieldText.ts` holds the facts, notes and the sentence for screen readers. The drawing is `LandingField.tsx` with `FieldGround.tsx` and `FieldMarks.tsx`, and the movement is `useFieldMotion.ts`, `fieldLayout.ts`, `fieldMotion.ts` and `useStage.ts`, which write to the drawing outside React's render.
- The scale also counts the starter's distance and never ends before 10 m.
- A run's `curve` is null whenever its cell's is, even if that run alone recorded its flights.
- A saved flight that doesn't match the scorecard, left over from another evaluation, is left out of the tracks. The kept tracks of a run are checked against its files' times, so that a run deleted and made again under the same name isn't shown with old tracks.
- "and 3 more" is a button that scrolls to the table: the router would read a link to `#table` as a page.
- A version without any run shows no field, only the line that was there before.
- Tracks that arrive late grow in a movement of their own, and the number may move aside for them.
- The demo's full grid stands under Starter, not Blank. Its valid runs also have a design, so that there are gliders to draw.
- The pictures for Kyle are shown together with phase 3's, not separately.
