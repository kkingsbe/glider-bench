# Phase 1: Real shapes and colours

Part of [Draw gliders as they are built](README.md). Read that first.

**Goal:** In the Model and Replay views, everything you could see from outside a real glider has its true shape, size and position, and a flat colour for its material. When any of it breaks or comes off, it turns red.

**Starts from:** The codebase as it stands. The server builds the mesh in `_load_design_snapshot` (`src/gliderbench/mission_control/runs.py`), and that one function feeds both the current design and every recorded flight. The browser draws it in `buildGlider` (`frontend/src/plate/build.ts`), which also draws the strobes (`ghost: true`).

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. A preview folder with one glider per build method

- [x] Done

There is a folder of finished runs to look at while working, separate from the live runs folder. It holds one run per design listed below, each with that design as `workspace/design.yaml`, plus copies of two recorded runs that have flights. No run in it is queued or running, because a Mission Control server starts any queued run it finds. A launch config serves it on its own port, with its own `GLIDERBENCH_HOME` and `GLIDERBENCH_DEFAULT_BASE_URL` set to `http://127.0.0.1:9/v1`, so it never contacts the local model server.

| Design | What it covers |
| --- | --- |
| `examples/reference_printed_v2.yaml` | Printed shell on a printed spar |
| `examples/reference_built_up_v2.yaml` | Mylar over balsa ribs, D-box, rectangular balsa boom |
| `examples/reference_chuck_v2.yaml` | Sheet-balsa plates |
| `examples/foam_plate_v2.yaml`, `examples/reference_foamie_v2.yaml` | Foam |
| `examples/foam_core_v2.yaml` | Foam core |
| `docs/design-v2/design.yaml` | Box wing with vertical panels and seams |
| `examples/classic_balsa.yaml`, `examples/foamboard_glider.yaml`, `examples/printed_lwpla_glider.yaml` | Design v1 |
| `data/runs/deepseek_flash_iter_10` (copy) | The printed run that started this, with a pod |
| `data/runs/deepseek_flash_iter_08` (copy) | Flight 3 breaks at `joint:rear` |

- **Files:** create the runs under `.pytest_tmp_claude/viewer/` (git-ignored); modify `.claude/launch.json` (add `mission-control-viewer`).
- **Done when:** the server starts, the home page lists every run as finished, and each opens in the Model view with today's drawing.

### 2. The server describes the outside of the airframe as parts

- [x] Done

A new module turns a design and its validation result into a list of parts, following the contract below. It covers design v1 and v2 and these outside parts:

- **Skins**, one per surface segment: the printed shell, the film or other covering of a `balsa_rib` surface (`film_light` when none is named, as in the simulator), the foamboard, the foam core's outermost layer (covering if named, else sheeting, else the bare core), and the sheet of a `plate`.
- **Plates** get a generated outline: constant thickness with square edges, following the same parabolic camber line the simulator's arc-length factor assumes. Every other surface uses the outline of its own airfoil.
- **Trim tabs** (v2): the skin stops at the hinge line and a second loft, turned about the hinge by the deflection, covers the rest of the chord. Positive deflection moves the trailing edge toward the lower face.
- **Booms and members that carry no surface**, with their real cross section and orientation.
- **Pods**, with their material.

Where two segments of one surface meet, both use the same station, with `up` averaged between them, so they join without a gap. This includes the two halves of a mirrored v1 surface whose roots coincide.

The module lives in Mission Control because nothing under `src/soarsim/` may change (see Constraints in the README). It may read from `soarsim`, including the private airfoil helpers, as `runs.py` already does.

- **Files:** create `src/gliderbench/mission_control/airframe.py`; create `tests/test_airframe.py`.
- **Interfaces:** `describe_airframe(design, validation) -> dict` returns `{"outlines": {...}, "parts": [...]}` in this shape. Points are metres in the body frame the mesh already uses (+x forward, +y right, +z down). Coordinates are rounded to 0.01 mm.

  ```ts
  type Vec3 = [number, number, number];

  /** Unit chord. x runs 0 (leading edge) to 1. At most 41 points. Ends may be blunt. */
  interface Outline { x: number[]; upper: number[]; lower: number[] }

  interface Station {
    le: Vec3;
    te: Vec3;
    /** Toward the upper face, perpendicular to the chord. Longer than 1 at a mitred
        joint so the skin keeps its thickness; never longer than 2. */
    up: Vec3;
    outline: string;      // key into outlines
    x0?: number;          // chord range covered here, default 0 to 1
    x1?: number;
  }

  type Geometry =
    | { shape: "loft"; a: Station; b: Station;
        inset_m?: number;                              // moved inward from the outline
        hinge?: { x: number; deflection_deg: number } }
    | { shape: "rib"; a: Station; b: Station;
        at: number[]; thickness_m: number; inset_m?: number }   // at: 0 to 1 from a to b
    | { shape: "bar"; start: Vec3; end: Vec3; up: Vec3;
        section: "rect" | "round";
        width_m: number; height_m: number;             // height is measured along up
        wall_thickness_m: number | null }              // null: solid
    | { shape: "ellipsoid"; center: Vec3; axis: Vec3; length_m: number; diameter_m: number }
    | { shape: "sphere"; center: Vec3; radius_m: number };

  type Role =
    | "shell" | "covering" | "core" | "sheeting" | "sheet" | "tab"     // skins
    | "member" | "pod"
    | "rib" | "strip" | "spar" | "dbox" | "ballast" | "joint";         // added in phase 2

  interface Part {
    id: string;           // unique within the airframe
    component: string;    // the simulator's component id, as used in break events
    role: Role;
    /** Visible from outside, or only inside another part. */
    layer: "outside" | "inside";
    material: string;     // stock, shell or covering name as in the design file
    geometry: Geometry;
  }
  ```

- **Tests:** every design in `examples/` that validates produces at least one part for each segment, boom and pod component in `component_masses`; every `outline` key used exists; stations lie on the simulator's own leading and trailing edges; a printed wing is `lw_pla` with its NACA 2410 thickness; an uncovered `foam_core` shows its core; a plate's outline has the given thickness and camber; a positive tab moves the trailing edge toward the lower face, and a negative one away from it; a rectangular member keeps its width and height; neighbouring segments share their station, and `up` never exceeds length 2.
- **Done when:** `tests/test_airframe.py` passes.

### 3. The parts reach the browser

- [x] Done

The mesh in a design snapshot carries `outlines` and `parts` next to the existing `booms`, `panels`, `pods` and `cg_m`, for the current design and for recorded flights. If describing the parts fails for any reason, the mesh is sent without them and the error is logged, so a drawing bug can never hide a design or its validation result.

- **Files:** modify `src/gliderbench/mission_control/runs.py`; modify `tests/test_mission_control.py`; modify `frontend/src/plate/types.ts` (the contract from task 2, both fields optional on `MeshSpec`).
- **Tests:** a v1 and a v2 snapshot both carry parts and still carry the old fields; a snapshot whose description raises still has its mesh, mass and validity.
- **Done when:** the new tests pass, and the mesh for `reference_built_up_v2.yaml` is under 60 kB as JSON.

### 4. Material colours that follow the theme

- [x] Done

Every material the simulator knows has a colour token, and the 3D view reads them the way it reads its other colours, so switching theme recolours the glider at once. Starting values, for both themes unless the light one needs adjusting:

| Token | Start | Token | Start |
| --- | --- | --- | --- |
| `--mat-balsa-light` | `#e8d6b0` | `--mat-foamboard` | `#f2f1ec` |
| `--mat-balsa` | `#d9bf92` | `--mat-pla` | `#8a4fd0` |
| `--mat-balsa-hard` | `#c4a274` | `--mat-lw-pla` | `#b9a2e6` |
| `--mat-basswood` | `#d5cbb8` | `--mat-lead` | `#4f6079` |
| `--mat-spruce` | `#a8704a` | `--mat-film` | `#cfe0ea` |
| `--mat-bamboo` | `#aaa04e` | `--mat-paper` | `#f2f1ec` |
| `--mat-carbon` | `#5b6066` | `--mat-tape` | `#b89a78` |
| `--mat-xps` | `#8fc3e6` | | |

One table maps each material name to its token and its opacity. Wood, foam, plastic and lead are opaque, and so is `card`. `paper`, `tissue`, `packing_tape`, the Mylars and the films are see-through, with heavier ones less so. A name the table doesn't know is drawn in the secondary ink colour.

The scene's lights are bright enough today to wash out pale colours. The lit face of a part should look like its token, not white.

- **Files:** modify `frontend/src/styles/tokens.css`, `frontend/src/plate/palette.ts`, `frontend/src/plate/kit.ts`, `frontend/src/plate/Scene.tsx`; create `frontend/src/plate/materials.ts` and `frontend/src/plate/materials.test.ts`; modify `tests/test_airframe.py`.
- **Interfaces:** `materialLook(name: string): { token: MaterialRole; opacity: number }`. The kit can turn any part's material red and back again without losing its own colour.
- **Tests:** in both themes each material colour is at least 0.08 (OKLab distance) from `--live`, `--break` and `--ok`; an unknown name gets the fallback. In `tests/test_airframe.py`: every name in `STOCK_MATERIALS` and `COVERINGS` (`src/soarsim/materials.py`), plus `lead`, has an entry in `materials.ts`, so a new material can't be added without a colour.
- **Done when:** `materials.test.ts` and the new check in `tests/test_airframe.py` pass.

### 5. Geometry for lofts, bars and ellipsoids

- [x] Done

Pure functions turn a part's geometry into triangles and into the outline edges drawn over them, with no scene or browser needed. A loft is closed at both ends and wherever the outline is blunt or cut short by `x0` or `x1`. A round bar has enough sides to look round close up, and a hollow bar shows its wall at the ends. Edges are the section outline at each end plus the leading and trailing edges for a loft, and the box edges for a rectangular bar. Round bars and ellipsoids have none.

- **Files:** create `frontend/src/plate/partGeometry.ts` and `frontend/src/plate/partGeometry.test.ts`.
- **Interfaces:** `partGeometry(g: Geometry, outlines: Record<string, Outline>): { positions: Float32Array; normals: Float32Array; index: Uint32Array; edges: Float32Array }`, in the three.js frame (`b2t` in `frames.ts`).
- **Tests:** a loft's largest thickness matches chord times the outline's thickness; its faces point outward for a right-hand, a left-hand and a vertical panel; `x0` and `x1` cut it at the right chord; a hinged loft turns about the hinge line, which does not move; a rectangular bar's extents match its width and height along `up`; bad input (zero chord, zero length) gives empty geometry, not NaN.
- **Done when:** `partGeometry.test.ts` passes.

### 6. The glider is drawn from its parts

- [x] Done

When a mesh has parts, the Model view, Replay and the glider in Long exposure draw them. Parts that share a component and a material are merged into one object, so a glider stays at a few dozen draw calls. See-through skins are drawn after opaque ones and don't hide what is behind them. Edges are in the ink colour. In flight views, each boom also gets a thin line of constant width, so it can be seen from the chase camera. In the Model view it doesn't, so a 3 mm tube looks 3 mm wide.

Strobes, the home panel, and any mesh without parts keep today's drawing, unchanged. The CG marker, spar lines and face arrows also stay as they are; phase 2 moves the last two.

The Model view's closest zoom goes from 0.6 m to 0.15 m, so an airfoil can fill the view.

- **Files:** modify `frontend/src/plate/build.ts`, `frontend/src/plate/Glider.tsx`, `frontend/src/plate/orbit.ts`; modify `frontend/src/plate/plateMath.test.ts` (zoom range).
- **Done when:** in the preview, `reference_printed_v2` shows a solid lilac wing with a visible airfoil at the tip and a graphite boom, and `reference_chuck_v2` shows a thin tan sheet.

### 7. Breaks show on every outside part

- [x] Done

In Replay, a component that has broken or come off turns red and fades from the moment it breaks, whether it is a surface, a boom or a pod. Seeking back before the break restores its colours. Both forms of component name used by recorded flights are matched: with and without the `surface:` prefix.

- **Files:** modify `frontend/src/plate/build.ts`; create `frontend/src/plate/broken.test.ts`.
- **Tests:** a broken boom, a detached pod and a surface in either name form are all matched; clearing the set restores the material's own colour and opacity.
- **Done when:** the test passes, and flight 3 of the `deepseek_flash_iter_08` copy turns red behind the failed joint. The joint itself is marked in phase 2.

### 8. The frontend README describes the new drawing

- [x] Done

The 3D view section explains parts, the five shapes, where material colours live, and which views still use the old panels.

- **Files:** modify `frontend/README.md`.
- **Done when:** the section matches what was built.

## Exit check

Before task 2, print the simulator fingerprint and keep it. Then run once, when every task above is done:

```bash
.venv/Scripts/python -c "from gliderbench.config import simulator_fingerprint; print(simulator_fingerprint())"
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=.pytest_tmp_claude/viewer_a tests/test_airframe.py tests/test_mission_control.py
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=.pytest_tmp_claude/viewer_b tests/test_integrity.py
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run format:check
npm --prefix frontend test
npm --prefix frontend run build
```

The two pytest commands don't depend on each other, so run them side by side. `test_post_guard` failed once with a dropped connection on a busy machine while this plan was written, then passed three times alone. If it fails, re-run it alone before treating it as a regression.

The fingerprint must be the same as before task 2, unless Kyle changed `src/soarsim/` in the meantime. `npm run build` replaces the files served from this checkout: see "Do not disturb a live benchmark" in the README.

By hand, against the preview folder, in both themes:

- Open every design in the Model view. Shapes, proportions and colours fit the build method, dihedral joints close, and nothing is see-through that shouldn't be.
- On the box wing, the vertical end panels meet the wings.
- Play a flight of the `deepseek_flash_iter_10` copy in Replay with each camera. The glider is easy to see against the background.
- Leave the Model view idle with Auto-rotate off. It stops drawing frames.

Expected at this point: film-covered wings look empty inside. Phase 2 adds their ribs and spars.

When it passes: set this phase to `done` in the README's table and make one commit with the code and the updated plan files.

## Deviations

- `Station` has one more optional field, `joined: true`, where the surface runs on into the next panel. The browser leaves out the end face there, which would otherwise show as a wall inside see-through wings.
- The scene's lights are unchanged, because the strobes and the home panel share them. Part colours are dimmed by a fixed factor before lighting instead (`PART_GAIN` in `build.ts`), so they don't wash out.
- Foamboard and paper have a dimmer value on the dark theme (`#c2c0b9`). At `#f2f1ec` the cream outlines and CG marker vanished on them.
- The two halves of a mirrored v1 wing count as joined when their root edges are within 2 mm. Incidence is applied along the dihedral there, so the trailing edges are up to 0.4 mm apart.
- A second launch entry, `frontend-viewer` (port 5174), runs the Vite dev server against the preview server, so changes can be seen without a build. `make_runs.py` in the preview folder rebuilds its runs.
- Flight 3 of `deepseek_flash_iter_08` breaks at t = 0, so its tail is red from the first frame. Restoring colours on seeking back is covered by `broken.test.ts` only.
