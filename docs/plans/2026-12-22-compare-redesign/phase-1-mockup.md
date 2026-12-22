# Phase 1: Mockup

Part of [Redesign the Compare page](README.md). Read that first.

**Goal:** Kyle has approved how the new page looks and behaves, on his real runs, in dark and light and on a phone.

**Starts from:** The codebase as it stands. Nothing in the app changes in this phase. Kyle's Mission Control runs in Docker on port 8770, and the Vite dev server can pass `/api` on to it. Its present `/api/compare` already has everything the table and the time chart need. The glider's shape is in `design.mesh` of `/api/run/<id>/state` (`panels[].quad`, `booms`, `pods`, in the body frame: x forward, y right, metres).

The mockup may only read from port 8770. It must never send a POST or DELETE there: a benchmark is running.

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. A page to work on

- [x] Done

The dev server serves a standalone page at `/mockup/compare.html` that uses the app's fonts, `tokens.css` and `shell.css`, so what Kyle approves has the real colours and type. It isn't part of the production build, because only `frontend/index.html` is. It shows the app's header as a static copy, so the page is judged in its real frame.

A bar at the very top, clearly not part of the design, picks the data:

- **Real:** what port 8770 returns now, every version.
- **Full grid (made up):** seven models, three classes, both modes and both starts, three runs each. Its numbers are invented and the bar says so. It has to include a long model name, two setups of one model, a model with nothing in the chosen table, and every case under "What a cell says" in the README.
- **Empty:** no scored runs in the current version, some queued.

- **Files:** create `frontend/mockup/compare.html`, `frontend/mockup/compare.ts`, `frontend/mockup/data.ts` (the made-up grid; TypeScript because the lint rules only know browser globals there); modify `.claude/launch.json` (add `frontend-compare-mockup`, port 5176, `MC_API_URL` `http://127.0.0.1:8770`, in the style of `frontend-grid`).
- **Done when:** with `frontend-compare-mockup` running, `http://localhost:5176/mockup/compare.html` shows the header and lists the real model names, and the browser's network log has only GET requests.

### 2. The table

- [x] Done

The table from the README works on all three data sets: switches, version picker, sorting by class, pinned rows, cells with bars, names, gaps, the line about waiting runs. Design it with the Impeccable skill, inside the current style: same tokens, type sizes and controls as the home page. No new colours for the table; the red `--break` token already means a failure and suits "no valid design".

The address doesn't have to change with the view here, and the code is thrown away in phase 3, so keep it plain.

- **Files:** modify the files from task 1.
- **Done when:** every row of "What a cell says" can be found in the made-up grid, and version 2 of the real data shows the numbers in the README's sketch.

### 3. Charts and open rows

- [x] Done

Both charts and the opened row work as the README describes. Points to settle here, because they can only be judged by looking:

- how seven overlaid lines stay readable, and how each is named beside its end without the names colliding;
- how the dashed part after the last flight reads;
- how large the glider drawings are when a class has three runs, with all of a row's drawings on one scale;
- what stands where a run has no drawing.

- **Files:** modify the files from task 1.
- **Done when:** in version 2 of the real data, opening Qwen4-35B-A3B shows four gliders with their time, tokens and links; pointing at a model in either chart highlights it in the table and the other chart.

### 4. The phone

- [x] Done

Below 760 px the page is the ranked list for one class, with the class picker above it and the charts stacked below. Rows open by tapping.

- **Files:** modify the files from task 1.
- **Done when:** at 360 and 390 px wide, all three data sets can be read and used without sideways scrolling.

### 5. Kyle approves

- [x] Done

Kyle looks at the page in the browser pane. Show the full made-up grid and version 2 of the real data, in dark, light and at 390 px. Ask what to change, change it, and show it again until Kyle says it is right. Then write what was settled under **Approved** below: sizes, anything that differs from the README, and the answers to the points in task 3. Save one screenshot of each of those six views next to this file for the later phases to compare against.

If something Kyle asks for changes the design in the README, change the README too.

- **Files:** modify this file; create `docs/plans/2026-12-22-compare-redesign/approved/*.png`.
- **Done when:** Kyle has said so in their own words, and this file records it.

## Approved

Kyle approved the second version on 2026-12-22 ("Looks good"). The first, with bars in the cells and a colour per model, was sent back to be made more striking. The code in `frontend/mockup/` is the reference for anything not written here.

| | Full grid, made up | Version 2, real runs |
| --- | --- | --- |
| Dark | [full-dark.png](approved/full-dark.png) | [v2-dark.png](approved/v2-dark.png) |
| Light | [full-light.png](approved/full-light.png) | [v2-light.png](approved/v2-light.png) |
| 390 px | [full-phone.png](approved/full-phone.png) | [v2-phone.png](approved/v2-phone.png) |

The real runs were read on the day, so scores there can have changed since.

**Changed from the design Kyle first approved,** and now in the README: the plate instead of bars, gliders on the plate as well as in opened rows, no colours per model in the charts, and one extra request per run for its flights.

**Sizes on a desktop**

- Name column 250 px, class columns 118 px, or 100 px with more than three classes; the plate takes the rest. Below 1,000 px: 176, 80 and 66 px.
- Model rows 68 px, pinned rows 38 px, the ruler's row 40 px, which stays in view while scrolling. On a phone the strip is 58 px high.
- The sorted number is 22 px bold, the others 17 px in the quieter ink.
- Altitude is drawn at 5.4 px per metre. Flight lines are 1 px wide and get fainter as a row has more of them (opacity 0.16 to 0.5). Pointing at a row brightens its lines.
- Gliders on the plate share one scale per class: the largest best-run glider is 44 px. They are filled, seen from above, nose to the right.

**Points left open in task 3**

- *Overlaid lines:* the leader is bright and thicker, the others grey. Names stand at the line ends, moved apart where they would collide and joined to their line by a thin stroke. Long names wrap. Pointing at a model brightens it and dims the rest.
- *After the last flight:* a dotted line at the final score reads clearly.
- *Drawings in an opened row:* one scale per row, the widest 150 px, or 120 px long if that is reached first. Runs are grouped under their class and wrap.
- *No drawing:* a short sentence stands in its place.

**Known faults, to be put right when building**

- The "Starter design" label in the time chart can run into a point that lies on that line.
- Highlighting by keyboard focus was never confirmed in the mockup, and neither was the reduced-motion setting.

## Exit check

Run once, when every task above is done.

```bash
npm --prefix frontend run lint
npm --prefix frontend run format:check
npm --prefix frontend run build
```

The build passes, and `src/gliderbench/mission_control/static/` contains nothing from the mockup. Kyle's approval is recorded above. Python tests and Vitest aren't needed: no app code changed.

When it passes: set this phase to `done` in the README's table and make one commit with the mockup, the launch entry and the updated plan files.

## Deviations

- The design changed in task 5: see Approved. The README and phases 2 and 3 were amended to match.
- The exit check's build went to a scratch folder (`tsc --noEmit`, then `vite build --outDir`), because another session was running browser tests against this checkout's `static/`. The build passed and held nothing from the mockup.
- Kyle saw the mockup as screenshots and could open it on port 5176, instead of in the browser pane, which wasn't open.
