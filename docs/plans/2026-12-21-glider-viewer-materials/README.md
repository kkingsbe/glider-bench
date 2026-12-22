# Draw gliders as they are built

**Status:** ready <!-- draft → design approved → ready. After that, progress is tracked in the Phases table. -->
**Written:** 2026-12-21

## Problem

The 3D view on the run page draws every glider the same way: flat, see-through, bone-grey panels on round sticks. A printed LW-PLA glider looks like a tissue-covered balsa one. This became obvious with the first Printed-class run (`deepseek_flash_iter_10`), where about 92 g of the 112 g airframe is printed shell and nothing on screen says so.

The simulator knows far more than the viewer is told. What is lost today:

| Part | What the simulator has | What the viewer draws |
| --- | --- | --- |
| Wing and tail surfaces | Airfoil at every station, build method, skin, wall thickness | One flat quad per segment |
| Plates (chuck and foam gliders) | Material, thickness, camber | The same flat quad |
| Ribs, edge strips, D-box, foam core, sheeting | Sizes, spacing, wood grade | Nothing |
| Spar inside a surface | Material, shape, width, height, wall | A line, Model view only |
| Booms and bare members | Rectangular or round, solid or hollow | Always round, at least 8 mm across (a 3 mm carbon tube looks almost three times too thick) |
| Trim tabs | Span, chord fraction, deflection | Nothing |
| Ballast | Position and mass | Nothing |
| Pods | Material, wall, size | Correct shape, always grey |
| Joints | Position, mass | A dot, Model view only |
| Breaks | Any segment, joint, pod or mass can break or come off | Only surfaces turn red; a broken boom, joint or pod shows nothing |

## Goals

- Every part in the simulator's mass model is drawn at its true size and position, from its real airfoil or cross section.
- Someone can tell a printed, foam, built-up balsa and sheet-balsa glider apart at a glance in the Model and Replay views, in both themes.
- An X-ray button on the Model view shows the structure inside the skins.
- A parts list on the Model view names each part with its material, key size and mass. The masses add up to the mass shown in the HUD.
- Every component that breaks or comes off turns red in Replay, not only surfaces.
- Old runs work without being re-run, including design v1 ones, because the drawing is made from the recorded `design.yaml`.

## Non-goals

- The standalone HTML replay and the ghost race (`soarsim/viewer.py`, `soarsim/ghost_race.py`). They keep their current drawing.
- The strobed silhouettes on the home panel and in Long exposure. They show motion and stay bone-coloured.
- Bending wings in flight, or pieces flying off separately after a break. The recorded telemetry has neither.
- Any change to physics, scoring, the design format or what the agent sees.
- Photorealism: no shadows, reflections or environment maps.

## Constraints

- **Nothing under `src/soarsim/` and nothing in `src/gliderbench/scoring.py` may change.** `simulator_fingerprint()` in `src/gliderbench/config.py` hashes those files, and a sweep re-runs finished runs whose fingerprint differs. A drawing change there would mark every existing result as stale.
- `three` stays at 0.160.0, and the canvas keeps drawing on demand only.
- Amber (`--live`), red (`--break`) and green (`--ok`) keep their meanings. No material may be mistaken for them.

## Design

**The server says what parts exist; the browser only knows how to draw shapes.** A new Mission Control module, `src/gliderbench/mission_control/airframe.py`, takes the loaded design and its validation result and returns a list of parts. It is the only place that knows what "printed PLA" or "foam core" means. Each part has a material and one of five simple shapes:

| Shape | Used for |
| --- | --- |
| Loft: an airfoil outline swept between two stations, optionally over part of the chord | Printed shells, film covering, foam cores and sheeting, foamboard, cambered plates, D-box sheeting, leading and trailing edge strips, trim tabs (hinged down or up) |
| Rib: a thin slice of a loft | Balsa and printed ribs |
| Bar: a rectangular or round section, solid or hollow, between two points | Booms, bare members, spars |
| Ellipsoid | Pods |
| Sphere | Lead ballast (at its true volume) and joints |

A new build method later means a new translation on the server and no new drawing code.

The parts travel inside the existing `mesh` object as a new `parts` list, plus a shared table of airfoil outlines so a repeated section is sent once. The existing `booms`, `panels` and `pods` fields stay, because the strobes and the camera framing use them. If `parts` is missing, the viewer falls back to today's drawing.

```mermaid
flowchart LR
  Y[design.yaml<br/>current or as flown] --> S[soarsim<br/>load + validate<br/><i>unchanged</i>]
  S --> R[runs.py<br/>design snapshot]
  R --> A[airframe.py<br/><b>new</b><br/>build method → parts]
  A --> M["mesh.parts + mesh.outlines"]
  R --> O["mesh.booms / panels / pods<br/><i>unchanged</i>"]
  M --> B[parts builder<br/><b>new</b><br/>5 shapes]
  T[material table<br/><b>new</b><br/>colour + texture] --> B
  B --> V1[Model view<br/>+ X-ray + parts list]
  B --> V2[Replay<br/>+ breaks on every part]
  O --> V3[Strobes, home panel]
```

### Materials

Colour and texture come from the material, and the shape and surface come from the build method. So balsa sheet and a balsa rib share a colour but don't look alike.

| Material | Colour | Texture |
| --- | --- | --- |
| Balsa (light, medium, hard) | Pale cream-tan, darker with hardness | Fine grain along the part |
| Basswood | Pale beige, cooler than balsa | Very faint grain |
| Spruce | Warm honey-brown | Strong straight grain |
| Bamboo | Yellow-olive | Fibres with occasional nodes |
| Carbon | Graphite, light enough to see on the dark background | Fine lengthwise fibre |
| XPS foam | Light blue | Fine speckle |
| Foamboard | Paper white, foam visible at the cut edge | None |
| PLA | Strong violet, solid | Fine print-layer lines |
| LW-PLA | Lighter lilac, matte | Coarser print-layer lines |
| Lead | Dark blue-grey | None |
| Film and Mylar | Clear with a cool tint, stronger for the heavier films | None, slight sheen |
| Tissue, paper, card | White, from quite see-through (tissue) to opaque (card) | Faint fibre |
| Packing tape | Clear with a brown tint | None |

Violet is an assigned colour, since filament has no natural one. It is far from wood, foam and the three reserved colours. Textures are generated in code, so there are no image files, and they are scaled in millimetres so grain is the same size on a 30 cm chuck glider and a 1.5 m floater. Print lines are drawn wider than real 0.2 mm layers so they can be seen; they carry no information.

Outlines around each part stay in the ink colour. They keep carbon and lead readable on the dark background and pale parts readable on the light one.

### What each view shows

- **Model:** the real outside of the glider. Printed, foam and sheet surfaces are opaque. Film and tissue are see-through, so ribs, spar and D-box show. You can zoom much closer than today (the limit is now 0.6 m) to look at an airfoil. **X-ray** fades every skin and pod to a faint shell, and shows the spar lines and upper-face arrows that are always on today.
- **Replay:** the same glider as Model without X-ray. A thin line of constant width stays along each boom so a 3 mm tube is still visible from the chase camera.
- **Breaks:** a broken or detached part keeps its shape, turns red and fades, whatever kind of part it is. A failed joint is marked with a red dot.
- **Long exposure:** the glider at the current moment is drawn in full, and the strobes stay as silhouettes.

### Parts list

A panel in the Model view with one row per surface, member, pod and ballast mass, plus one row for all glue joints. For example: *Main wing · LW-PLA shell 0.4 mm, 11 ribs · 78.1 g*. Each row has a swatch of its material. Pointing at a row, or focusing it with the keyboard, highlights that part in 3D and dims the rest.

Masses are the simulator's own per-component masses, added up per row. A surface's row includes its spar, because the simulator counts them together; the list names the spar's material and size but doesn't split its mass out.

## Decisions

| Decision | Chosen | Rejected, and why | Decided by |
| --- | --- | --- | --- |
| What colour means | Material, with a texture for each | Part role (wing, tail, boom): printed and balsa gliders would still share colours. Colour by material without textures: you asked for texture, and grain and print lines separate similar colours | User |
| Airfoils | Drawn from the real section outlines | Flat quads, as today | User |
| Hidden structure | Realistic skin, with an X-ray button | Always see-through: a printed shell would never look solid. Outside only: ribs and spars could never be checked | User |
| Naming parts | Parts list with masses and highlighting | Colour legend only, or nothing | User |
| Where the parts are worked out | On the server, in a new Mission Control module | In `soarsim/viewer.py`: changes the simulator fingerprint and makes every result look stale. In the browser: would repeat the design rules in TypeScript | Claude's call |
| How parts are described | Five general shapes | One drawing routine per build method: there are five today, and each new one would need browser code | Claude's call |
| Colour choice | Natural colours, with violet for printed plastic | A bold diagram palette: easier to separate, but less like a real glider, and texture already helps | Claude's call |
| Foamboard surfaces | Drawn as the airfoil shape, because that is what the aerodynamics uses | A flat 5 mm sheet, which is how the simulator counts its mass: it would hide the section that is actually flown | Claude's call |
| Mass per row | The simulator's component totals | Splitting shell, ribs and spar: the simulator doesn't report that, so the viewer would need its own copy of the mass formulas, which could drift | Claude's call |
| Design v1 | Supported, using the same shapes | v2 only: v1 can still be selected for new runs, and many recorded runs use it | Claude's call |
| Ends of angled panels | Neighbouring panels of one surface share a mitred section, so a dihedral joint closes neatly | Square ends: leaves a wedge-shaped gap at the wing centre | Claude's call |
| Spar lines and face arrows | Moved into X-ray | Always on: they cover the new surfaces | Claude's call |

## Phases

| # | Phase | Goal | Exit check | Status |
| --- | --- | --- | --- | --- |
| 1 | [Real shapes and colours](phase-1-real-shapes-and-colours.md) | Everything visible from outside (skins with real airfoils, plates, booms, pods, tabs) has its true shape and a flat material colour in Model and Replay, and breaks show on all of it | Targeted Python tests, frontend type-check, lint, format, tests and build; one glider per class checked by eye in both themes | done |
| 2 | [Inside structure and X-ray](phase-2-structure-and-xray.md) | Ribs, spars, edge strips, D-boxes, cores, ballast and joints are drawn; film is see-through; the X-ray button works | As phase 1, plus X-ray on and off for one glider per build method | not started |
| 3 | [Textures and parts list](phase-3-textures-and-parts-list.md) | Each material has its texture, and the parts list shows materials, sizes and masses and highlights parts | As phase 1, plus a check that the list's masses add up to the HUD mass for every example design | not started |

## Working this plan

This directory is the whole plan. This README is the design and the index; each `phase-N-<name>.md` holds the tasks for one phase.

- **One phase per fresh session.** Read this README and the phase doc, then do that phase and nothing beyond it. The session orchestrates subagents however suits the work; tasks are listed in order, and one subagent may take several.
- **Tasks say what to build, not how to type it.** The code is yours to write. An interface given in a task is a contract other tasks rely on, so keep to it or record a deviation.
- **Check cheaply as you go, fully at the end.** Each task has its own "done when". Run the phase's full exit check once, when all its tasks are done. The exit check names the Python test files to run; do not run the whole Python suite unless Kyle asks.
- **Do not disturb a live benchmark.** Preview against a copy of finished runs, not the live runs folder: a Mission Control server starts any queued run it finds. `npm run build` replaces the files a server running from this checkout is serving, so check with Kyle first if one is in use. A server running in Docker has its own copy and shows the change only after `docker compose up --build`.
- **Keep the plan true.** Tick each task when it is done. Set the phase's status in the table above when you start and when you finish. If what you built differs from what the plan said, add a line under Deviations in the phase doc. If that difference invalidates a later phase, amend that phase doc and note it.
- **Finish with one commit** once the exit check passes, covering the code and the updated plan files. When this plan was written, the checkout had uncommitted changes of Kyle's, including in `runs.py`, `tests/test_mission_control.py` and `.claude/launch.json`. Run `git status` before starting. If files you need already have changes, ask Kyle how to handle them, so your commit doesn't sweep up other work.
