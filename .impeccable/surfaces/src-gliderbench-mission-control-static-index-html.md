---
version: 1
slug: "src-gliderbench-mission-control-static-index-html"
primary_target: "src/gliderbench/mission_control/static/index.html"
related_targets: []
---

# Mission Control (runs home, run detail, compare)

**Mode:** Operate. **Audience:** people benchmarking their own models locally; full-monitor use;
sessions left unattended for hours. **Job:** operate sweeps, watch a run live, compare models.
**Constraints:** dense (owner: less dense than today = wrong), dark by default plus a light
print theme (light-only = wrong), not a generic SaaS dashboard, not themed or costume-like (must
screenshot cleanly for a benchmark report). The big 3D viewport, the full reasoning trace,
synced telemetry charts and flight-by-flight progression all keep their weight.

## Direction contract

**THESIS:** Every score is shown as the flights that produced it. Mission Control is a
long-exposure record of each run: paths actually flown, landings actually measured, against one
shared metre scale. It refuses the category default of status pills, sparklines and score cards
that hide the flights behind a number.

**OWN-WORLD:** Marey's chronophotographs of flight. Near-black plate ground (#0a0908) inside a
warm-black shell (#161412), bone-white ink (#ece5d6) for paths and type, warm grey secondaries
(#a59d8e, #8a8377), one amber (#f2a13a) that belongs only to whatever is live, red (#e5484d) only
for breaks and failures, green (#8fc98a) only for a passed check. An alternating black and white
metre rule under every plate. Flat colour, 1px rules, 3px radii, no glows, gradients or soft
shadows. Atkinson Hyperlegible Next for UI, Atkinson Hyperlegible Mono for run ids, measurements,
tool calls and code. The light print theme inverts to bone paper with dark ink and keeps the
same roles.

**STORY:** The visitor sees at once which run is live and what it is doing now, what it has
spent (turns, flights), and where its flights are landing against the reference. They see the
queue that follows. They scan every past run's flights and held-out landings on one shared
scale, select runs to compare, start a new run or batch, and stop or remove runs. Opening a run
gives the full trace, the 3D model and replay, telemetry, progression and scorecard.

**FIRST VIEWPORT:** App bar (wordmark, Runs / Compare / Endpoints tabs, endpoint status, New
run). Then the in-flight panel, the one amber-banded element on the screen: an amber strip
with run id, model, mode, live activity, elapsed time, Stop and Open run. Under the strip, a
3D long-exposure plate at left (~62% width): all test-flight paths as bone trails at true scale
over a metre-ruled ground, the latest flight replaying as a glider strobed every 0.4 s, breaks in
red. At right: turn, flights (20 slots), best and latest flight, current design, then the queue
("Up next"). Below, the runs table, whose signature column draws each run's flight paths and its
20 held-out landing ticks on one shared 0-50 m rule, with the primary-score marker and the
classic_balsa reference line.

**FORM:** A fourth approach the user asked for after the rolled hand. It was added outside the
roll's grounded list and chosen by the user ("lets go with that one ... it'll be a 3d view of
course"). seed:522b809d47fde7df (round's roll, not this form's source). Signature move: flights
as long-exposure trails on one shared metre scale, in 3D in the plates and in 2D in the table
column.

**FINISH:** "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"

## Compare page structure
Decided 2026-12-24 (`docs/plans/2026-12-24-compare-landing-field`). The page opens on a full-width
landing field: one class's scored flights from above at true scale, with one marked model's tracks,
its distance as the largest thing on the page, and every other model's landings in grey. Below it
stand the table with its strips and two charts, on the same metre scale and with the same model
marked.

## Open decisions
- Whether the in-flight plate on the runs home is interactive (orbit) or fixed camera: the
  builder decides by performance; the fixed side-on camera is the default.
