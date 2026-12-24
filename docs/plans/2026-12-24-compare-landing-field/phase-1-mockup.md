# Phase 1: Mockup

Part of [A landing field and fuller charts for Compare](README.md). Read that first.

**Goal:** Kyle has approved how the field, the table and the charts look and move, on real version 4 runs and on a made-up full grid, in dark, in light and on a phone.

**Starts from:** The codebase as it stands. No app code changes in this phase. The Compare page in `frontend/src/compare/` is the look to extend; its approved screenshots are in `docs/plans/2026-12-22-compare-redesign/approved/`.

The mockup needs no Mission Control server. Kyle's container on port 8770 can't serve it anyway: it is one commit behind and has no glider drawings.

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. A page to work on, with real and made-up data

- [ ] Done

The dev server serves a standalone page at `/mockup/compare.html` with the app's fonts, `tokens.css`, `shell.css` and a static copy of the header, so it is judged in its real frame. It isn't part of the production build, because only `frontend/index.html` is. The code is thrown away in phase 3, so keep it plain.

A script writes the page's data as JSON files, which git ignores. It imports the functions behind the existing endpoints (`build_compare`, `build_gliders`, `build_paths`) and calls them on `data/runs`. Those only read. It adds each landing and each track from the run folders in the shapes given under Data in the README, so the mockup's data and the later responses match.

A bar at the very top, clearly not part of the design, picks the data:

- **Real:** every version 4 run scored when the script ran.
- **Full grid (made up):** seven models, five classes, both modes and both starts, three runs each. The bar says it is invented. It includes a long model name, a model with five runs, one with a run that is invalid, one with none valid, one that breaks often, two models with nearly equal scores, one landing far past the ruler's end and one far to the side. Glider outlines come from the designs in `examples/`.
- **Bare:** one model with one valid run that flew under 4 m, as in the default view today.
- **Empty:** no scored runs in the class.

- **Files:** create `frontend/mockup/compare.html`, `frontend/mockup/compare.ts`, `frontend/mockup/compare.css`, `frontend/mockup/make_data.py`, `frontend/mockup/.gitignore` (the JSON files); modify `.claude/launch.json` (add `frontend-compare-mockup`, port 5176, in the style of `frontend-compare`, without `MC_API_URL`).
- **Done when:** `.venv/Scripts/python frontend/mockup/make_data.py` writes the files, `git status` doesn't list them, and with `frontend-compare-mockup` running each of the four choices shows its models' names at `http://localhost:5176/mockup/compare.html`.

### 2. The landing field

- [ ] Done

The field from the README, on all four data sets: true scale, tracks and landings of the marked model, dots of the others, the score line with its large number, the glider, the reference and starter lines, the standings, and marking by pointing and by clicking a name. Everything under "When something is missing" can be seen.

Use the Impeccable skill, inside the visual contract named under Look in the README: this extends the current world and doesn't replace it. This is the page's one loud element, so give it the most care.

Points to settle here, because they can only be judged by looking:

- how faint tracks get with 20, 60 and 100 of them, so that the bundle at the throw doesn't become a solid bar;
- where the large number stands when the score is under 5 m, close to the right edge, or next to the reference line's name;
- how grey dots of six models stay visible under bright tracks without competing with them;
- whether the standings keep clear of tracks in every class, and what they stand on where they don't;
- how arrowheads at the edges look;
- the size of the large number, starting from 56 px.

- **Files:** modify the files from task 1.
- **Done when:** in the real data, Printed with the starter shows the leader at the number its table cell gives, with 20 tracks per valid run (on 2026-12-24 that was Ling-3.0-tiny at 30.6 m from one run, one flight passing 60 m; Kyle's repeats will change it); a glider's drawn span, measured in the browser, matches its real span at the field's scale.

### 3. The table and the charts

- [ ] Done

Below the field: the class switch in the controls, the table with time, tokens, landing ticks and the titled ruler at top and bottom, the Pareto chart and the improvement chart, all as in the README. Marking a model anywhere marks it everywhere.

Points to settle here:

- how 60 landing ticks, the 95% bar and the score mark share one ground line;
- how the Pareto line stays distinct from the reference line, the grid and the stems under the points;
- which names give way when points crowd;
- how single runs are tied to their average without looking like more models.

- **Files:** modify the files from task 1.
- **Done when:** in the full grid, the model that breaks often and the two nearly equal models can each be picked out from the strips alone, and no model with a score of 0 is on the Pareto line.

### 4. Movement, and the phone

- [ ] Done

Tracks grow, the glider travels and the number changes when the class, mode, start or marked model changes, within the README's limit. Changing again halfway through starts from where things are and doesn't queue up. With reduced motion everything is simply in place.

Below 760 px the layout under Phone in the README applies, down to 360 px.

- **Files:** modify the files from task 1.
- **Done when:** moving the pointer quickly down the standings of the full grid never leaves two models' tracks on the field; at 360 and 390 px the document is no wider than the window on all four data sets.

### 5. Kyle approves

- [ ] Done

Kyle looks at the page in the browser pane, or at screenshots if they are away. Show the real data under Starter, the bare case and the full grid, in dark, light and at 390 px. Ask what to change, change it, and show it again until Kyle says it is right.

Then write what was settled under **Approved** below: sizes, opacities, timings, the answers to the points in tasks 2 and 3, and anything that differs from the README. Save the screenshots listed there. If something Kyle asks for changes the design, change the README too, and phases 2 and 3 where they are affected.

- **Files:** modify this file; create `docs/plans/2026-12-24-compare-landing-field/approved/*.png`.
- **Done when:** Kyle has said so in their own words, and this file records it.

## Approved

Nothing yet. <!-- Replaced in task 5: Kyle's words and the date, links to full-dark, full-light, full-phone, real-dark, real-light, real-phone and bare-dark .png, and what was settled. -->

## Exit check

Run once, when every task above is done.

```bash
npm --prefix frontend run lint
npm --prefix frontend run format:check
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

`src/gliderbench/mission_control/static/` contains nothing from the mockup, and `git status` lists no JSON from it. If another session is using this checkout's `static/`, build to a scratch folder with `vite build --outDir` instead. Python tests and Vitest aren't needed: no app code changed. Kyle's approval is recorded above.

When it passes: set this phase to `done` in the README's table and make one commit with the mockup, the launch entry, the screenshots and the updated plan files.

## Deviations

Nothing recorded. <!-- The executing session replaces this with one line per difference between what was planned and what was built, and why. -->
