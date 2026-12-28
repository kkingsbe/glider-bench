# Mission Control frontend

React 19 + TypeScript (strict) + Vite, with charts in Observable Plot and the 3D view in react-three-fiber. Every page is React: the
shell (`src/shell/`), the runs home (`src/home/`), a run (`src/run/`), Compare (`src/compare/`) and
the dialogs (`src/dialogs/`). Shared code is in `src/lib/` (`api.ts`: every request and the live stream; `format.ts`: number and text formatting; `status.ts`: status labels and marks; plus routes, theme and toast helpers) and the global CSS (design tokens and the page shell) in `src/styles/`.

## The 3D view (`src/plate/`)

One implementation serves the run page (`mode="detail"`: model inspector, replay, long exposure) and the home live panel
(`mode="home"`: the fixed side-on frame of every test-flight trail). `PlateMount` lazy-loads `PlateCanvas`, so three.js,
react-three-fiber and everything under `plate/` are a separate chunk that neither page loads until it shows a plate.

- **Controller** (`controller.ts`): a plain class that owns the state (view, camera, playback, flights, trails, orbits), fetches flights
  and notifies. Components read it through version topics (`useTopic`); `run/plateStore.ts` bridges it into React for the page.
- **Two sets of flights** (`FlightSet`): the test flights and the held-out ones the score comes from. The plate shows one set at a time, and
  a flight is named by its set and its index (for a held-out flight, the seed's id). Runs from before held-out flights were saved have no
  paths for them: the server flies one again when it is opened, which takes seconds, so nothing may fetch them without a click.
- **Scene** (`Scene.tsx`, `Ground`, `Trails`, `Strobes`, `Glider`, `Replay`): React components that mount three.js objects built by
  `build.ts` and the `PlateKit` (`kit.ts`: role-coloured, tracked materials and the palette read from CSS variables).
- **The airframe is a list of parts.** The server (`mission_control/airframe.py`) decides what each build method looks like and sends
  `mesh.parts` and `mesh.outlines` (types in `types.ts`): each part has the simulator's component id, a material name and a shape, one of
  `loft`, `rib`, `bar`, `ellipsoid` and `sphere`. `partGeometry.ts` turns a shape into triangles and lines, and knows nothing about gliders.
  `build.ts` merges the parts by component and material.
- **Material colours** are the `--mat-*` tokens in `styles/tokens.css`; `materials.ts` maps every stock, shell and covering name to a token
  and an opacity. They stay clear of `--live`, `--break` and `--ok` (tested), so red on a glider always means broken.
- **Textures** are made in code by `textures.ts`: brightness patterns (at most 15% either way, averaging no change) that tint the material's
  colour, so they follow the theme and the break colour. `partGeometry.ts` gives texture coordinates in metres, first along the part and then
  across it, so grain and print lines are the same real size on every glider. The kit makes each pattern once, on first use.
- **To add a material:** add its `--mat-*` token for both themes in `styles/tokens.css` and its role in `palette.ts`, then its entry in
  `materials.ts` (token, opacity, and a pattern from `textures.ts` or null). A name for the parts list goes in `MATERIAL_NAMES` in
  `airframe.py`; without one the list shows the design file's name. An unknown material still draws, in the fallback colour.
- **Structure:** parts with `layer: "inside"` are ribs, edge strips, spars, D-boxes, cores, sheeting, ballast and joints. The server places them by the
  simulator's own rules (rib counts included), and `tests/test_airframe.py` checks them against the simulator's model. They show wherever the skin
  over them is see-through: film, X-ray, or a broken segment. Under an opaque skin they are not drawn. `inset_m` keeps layers apart, so they don't flicker.
- **X-ray** (Model view only) fades skins and pods to a shell and cores and sheets to half-clear, and shows joints, spar lines and upper-face
  arrows. `applyLook` in `build.ts` sets this and the break colours together, without a rebuild. In Replay a failed joint is a large red dot.
- **The parts list** (`run/PartsList.tsx`, Model view only) shows `mesh.rows`. Labels, details and masses are made on the server; a mass is a
  sum of the simulator's own component masses and is never worked out in the viewer. The total is the design's `mass_kg`, as in the HUD. A row
  names its components, and `plate.highlight(components)` picks them out in 3D through `applyLook`, without a rebuild.
- **Who draws parts:** the Model view, Replay, and the glider in Long exposure. Strobes, the home panel, and any mesh without parts use the older
  `booms`, `pods` and `panels`, which also set the view's centre.
- **Per-frame work stays out of React**: the playback clock, camera easing (`rig.ts`), glider pose, ribbon progress and label projection
  (`labelSet.ts`) run in one `useFrame` driver and write three objects and DOM directly. The canvas uses `frameloop="demand"` and the
  driver asks for another frame only while something moves, so an idle page draws nothing.
- **Pure maths** is in plain modules with tests (`plateMath.test.ts`): `frames` (body FRD, Earth Z-up, three Y-up; the replay quaternion is
  applied as `set(qx, qz, -qy, qw)`), `cameras`, `orbit`, `playback`, `labels`, `trailData`, `palette`, `visibility`; `partGeometry`, `materials`, `textures` and the looks (breaks, X-ray, highlight) have their own test files.
- **Disposal**: mounted objects are removed and disposed by their components (`useMounted`); the kit disposes the rest; the canvas frees
  the renderer and its WebGL context on unmount.
- `three` is pinned at 0.160.0 (an upgrade would change rendering); the fat lines come from `three/addons/lines`.

## Compare (`src/compare/`)

One response, `GET /api/compare`, holds every benchmark version with its models and, per class, mode and starting design, their averages. The
rules are on the server (`mission_control/compare.py`: which runs belong together, what counts as invalid, the averages and the curves). The
browser only chooses and arranges.

- **The address is the view** (`view.ts`): version, mode, start, settings, class and the chart's `x`, with defaults left out.
- **`table.ts` turns the response into rows and columns** for that view, sorted by one class. The table, the phone list (`ClassList`), the
  flights beside them (`Strips`, `plate.ts`) and both charts (`chartData.ts`) all read those rows, so they can't disagree.
- **Glider drawings** come from `GET /api/compare/gliders?runs=`, made by `mission_control/gliders.py` from the design that was scored.
  `api.ts` joins the ids asked for together into one request and keeps the answers, because a finished run's design never changes.
- **Charts are plain SVG in React.** `frame.ts` has their shared scales, and `labels.ts` places names clear of points and of each other.
  The distance chart comes first. Its line joins the models that no other beats on both distance and the chosen measure (`paretoFront` in
  `chartData.ts`). Single runs are small dots tied to their average; the marked model also gets its 95% interval there, and its single runs
  as thin lines in the improvement chart.
- **The strips** beside the table show the best run's glider and test flights, and a tick per scored landing of every valid run. Height over
  7 m is compressed (`plate.ts`), so nothing is cut off. The time and tokens columns go when the strips would be narrower than 400 px.
- **One highlight** (`highlight.ts`): anything with `data-mg` set to a setup marks it everywhere while it is pointed at; a setup can also be
  kept marked, with a click in the standings, until Escape. The marked setup is the one pointed at, else the kept one, else the leader. It is
  bright on the field, in the strips and in both charts, and the rest are grey; no setup has a colour of its own.
- **The landing field's rules** are plain modules with tests: `field.ts` (reach to the sides, the scale's measure, where a landing stands,
  the standings, which setup is marked) and `fieldPlace.ts` (where the large number stands, clear of the flights).
- **The field on screen:** `LandingField.tsx` draws it in SVG (`FieldGround`, `FieldMarks`, `Standings`), with the words and strokes in
  `fieldText.ts`. What needs the drawn text (the number, the names on the lines) and every frame of its one movement are written to the SVG
  by `useFieldMotion.ts` and `fieldLayout.ts`, outside React; those writes are skipped when nothing changes, so a refresh leaves the page
  alone.
- **Ground tracks** come from `GET /api/compare/tracks?runs=`, made by `mission_control/tracks.py` from the scored flights saved since
  version 4. They have a request of their own because reading a run's flight files takes far longer than its scorecard: `useTracks` (`api.ts`)
  asks for the marked model's runs only, once each. The landings themselves are in the main response, so the field never waits for tracks.

Requires Node 22+ (`.nvmrc` pins 24).

```sh
npm ci            # install from the lockfile
npm run dev       # http://localhost:5173, proxies /api and /brochure to the Python server
npm run build     # production build
npm run typecheck && npm run lint && npm run format:check && npm test
```

## Dev server

Start the backend (`gliderbench ui`, default `http://127.0.0.1:8770`), then `npm run dev`. To use
another backend: `MC_API_URL=http://127.0.0.1:9000 npm run dev`. The proxy rewrites the `Origin`
header to the backend's, because the Python server rejects cross-origin requests.

## Build output

`npm run build` replaces `src/gliderbench/mission_control/static/` with the UI, hashed
assets, dependency notices and the public brochure files from `landing/`. The directory
is git-ignored. Build it before running `uv run gliderbench ui` from a checkout or
packaging a wheel. During development the Python server reads the brochure directly from
`landing/`.
