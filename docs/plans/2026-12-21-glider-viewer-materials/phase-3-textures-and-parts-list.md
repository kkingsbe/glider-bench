# Phase 3: Textures and parts list

Part of [Draw gliders as they are built](README.md). Read that first.

**Goal:** Each material has its own texture as well as its colour, and the Model view has a parts list with materials, sizes and masses that highlights parts in 3D.

**Starts from:** Phases 1 and 2 done. Parts, material colours (`frontend/src/plate/materials.ts`), geometry (`frontend/src/plate/partGeometry.ts`) and X-ray exist, and every part names the simulator component it belongs to. The preview folder and its `mission-control-viewer` launch config exist.

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. Geometry carries texture coordinates in metres

- [x] Done

Every shape's geometry includes texture coordinates measured in metres: the first along the part's length (the span for lofts, the axis for bars and pods, the chord for ribs), the second around or across it. A texture is therefore the same real size on every glider and doesn't stretch on a tapered wing.

- **Files:** modify `frontend/src/plate/partGeometry.ts`, `frontend/src/plate/partGeometry.test.ts`.
- **Interfaces:** `partGeometry` also returns `uvs: Float32Array`.
- **Tests:** along a loft the first coordinate spans the segment's length in metres; around it the second spans the length of the outline; both are finite for every shape.
- **Done when:** `partGeometry.test.ts` passes.

### 2. Every material has a texture

- [x] Done

Textures are generated in code as greyscale patterns that lighten or darken the material's colour, so they follow the theme and the break colour without being remade. They match the Materials table in the README:

| Pattern | Materials | Scale |
| --- | --- | --- |
| Wood grain: fine irregular lines along the part | Balsa, basswood, spruce, from strong (spruce) to barely visible (basswood) | Lines about 1 mm apart |
| Fibres with nodes | Bamboo | A node about every 80 mm |
| Lengthwise fibre | Carbon | Under 1 mm |
| Speckle | XPS | Beads about 1.5 mm |
| Layer lines across the span | PLA, LW-PLA (coarser) | About 1 mm for PLA and 1.5 mm for LW-PLA, wider than real layers so they can be seen |
| Faint random fibres | Tissue, paper, card | About 10 mm long |

Foamboard, lead, film and tape have none. A pattern changes brightness by at most about 15% either way, so the colour stays recognisable. Far away, it blurs into the plain colour instead of shimmering. Each pattern is made once per view and freed with it. It is generated from a fixed seed, so screenshots are repeatable.

- **Files:** create `frontend/src/plate/textures.ts` and `frontend/src/plate/textures.test.ts`; modify `frontend/src/plate/materials.ts`, `frontend/src/plate/kit.ts`, `frontend/src/plate/build.ts`.
- **Interfaces:** `materialLook` also returns `pattern: Pattern | null`, where `Pattern` is a string union of the patterns above.
- **Tests:** every opaque wood, foam and plastic except foamboard has a pattern; a pattern is identical each time it is generated, averages to no change in brightness, stays within its limit and tiles without a seam.
- **Done when:** the tests pass, and in the preview a printed, a sheet-balsa and a foam wing can be told apart in a greyscale screenshot.

### 3. The server lists the parts with their masses

- [x] Done

`describe_airframe` also returns `rows`, one for each surface, bare member, pod and point with ballast, and one for all glue joints together. A row's mass is the sum of the simulator's own `component_masses` for its components, and every component belongs to exactly one row, so the rows add up to the design's mass. A surface row includes its spar.

The detail text is written on the server, where the build methods are known. It gives the material and the size that matters, in millimetres:

- *LW-PLA shell 0.4 mm, 11 ribs*
- *12 µm Mylar over balsa, 16 ribs, 1 mm D-box, spruce spar 4 × 6 mm*
- *Medium balsa sheet 3 mm, 4% camber*
- *Carbon tube 3 mm, 0.4 mm wall*

Labels come from the design's own names, with underscores turned into spaces and the first letter capitalised. Rows are ordered by kind (surfaces, members, pods, ballast, joints) and then by mass, heaviest first.

- **Files:** modify `src/gliderbench/mission_control/airframe.py`, `tests/test_airframe.py`, `frontend/src/plate/types.ts`.
- **Interfaces:** sent as `mesh.rows`:

  ```ts
  interface PartRow {
    id: string;
    label: string;
    kind: "surface" | "member" | "pod" | "ballast" | "joints";
    detail: string;
    materials: string[];     // main material first
    mass_kg: number;
    components: string[];    // simulator component ids
  }
  ```

- **Tests:** for every design in `examples/`, the rows add up to `mass_kg` within 0.001 g and no component is missing or repeated; a wing's row covers all its segments; the detail text for one design per build method is as expected; v1 and v2 designs both give rows.
- **Done when:** `tests/test_airframe.py` passes.

### 4. The 3D view can highlight a row

- [x] Done

The page can ask the view to highlight a set of components. Those parts keep their colours and get heavier edges, inside parts included, and everything else fades. If the highlighted part is hidden inside a skin, such as ballast in a pod, the skin fades enough to show it. Clearing the highlight restores the previous look, whether X-ray is on or off. Highlighting applies only to the Model view, and doesn't rebuild the glider.

- **Files:** modify `frontend/src/plate/types.ts`, `frontend/src/plate/controller.ts`, `frontend/src/plate/build.ts`, `frontend/src/plate/Glider.tsx`.
- **Interfaces:** `Plate.highlight(components: readonly string[] | null): void`.
- **Tests:** clearing a highlight restores opacities with X-ray on and with it off; a highlight naming an unknown component changes nothing; a rebuilt glider starts with no highlight.
- **Done when:** the tests pass.

### 5. The parts list panel

- [x] Done

The Model view has a panel in its top right corner, styled like the HUD. Each row shows a swatch of its main material, the label, the detail text and the mass in grams. The last line is the total, which matches the HUD's Mass to the digit shown. Pointing at a row or focusing it highlights its parts; leaving it clears the highlight.

A Parts button in the Model view's tools shows and hides the panel. It is open by default on a normal stage and closed on a small one (`hudCompact`), and it never covers the HUD. A long list scrolls inside the panel. The panel isn't shown when the mesh has no rows, or in the other views.

Swatches use the same colour tokens as the 3D view and are decorative: the material's name is always in the text.

- **Files:** create `frontend/src/run/PartsList.tsx`, `frontend/src/run/PartsList.module.css`, `frontend/src/run/partsRows.ts` and `frontend/src/run/partsRows.test.ts`; modify `frontend/src/run/Viewport.tsx`, `frontend/src/run/icons.tsx`.
- **Tests:** masses are formatted to 0.1 g; the total line uses the design's mass, not the sum of rounded rows; a mesh without rows gives no panel; an unknown material gets the fallback swatch.
- **Done when:** the tests pass, and in the preview you can go through the list with the Tab key and see each part light up.

### 6. The frontend README covers textures and the parts list

- [x] Done

The section explains how to add a material: its colour token, its entry in the material table, and its pattern. It also says that masses come from the simulator and are never worked out in the viewer.

- **Files:** modify `frontend/README.md`.
- **Done when:** the section matches what was built.

## Exit check

Before task 1, print the simulator fingerprint and keep it. Then run once, when every task above is done:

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

The fingerprint must be the same as before task 1, unless Kyle changed `src/soarsim/` in the meantime. See "Do not disturb a live benchmark" in the README before building.

By hand, against the preview folder, in both themes:

- Open every design in the Model view. Textures run the right way (grain along the span, print lines across it), don't stretch on tapered wings and don't shimmer while rotating.
- For the `deepseek_flash_iter_10` copy, the list names the LW-PLA wing and the carbon boom, and its total matches the HUD.
- Go through the list by mouse and by keyboard, with X-ray on and off.
- Narrow the window until the HUD turns compact. The list closes and nothing overlaps.
- Check the README's goals one by one and note any that aren't met under Deviations.

When it passes: set this phase to `done` in the README's table and make one commit with the code and the updated plan files.

## Deviations

- The balance marker is hidden while a row is highlighted. It sits where the ballast and glue joints often are, and covered them.
- Joint and spar marks from X-ray are hidden while a row is highlighted too, and highlighted joints are drawn larger than life (8 mm) and on top, or they couldn't be found.
- Ballast rows give the size of the ball that is drawn (*Lead, 27.6 mm across*), and pod rows give wall, length and diameter. The plan had no example for either.
- A v1 design's film covering is named *light iron-on film*, the simulator's default. v1 has no covering choice.
- A mass under 0.05 g is written *<0.1 g* instead of *0.0 g*.
- When the list is opened by hand on a small stage, it goes under the HUD, so the two still don't overlap. The choice holds until the stage goes from small to normal or back.
- On a run page about 1400 px wide, the open list covers one wing tip at the default camera. Hiding the list, Expand or turning the glider shows it.
- The narrow toolbar's breakpoints moved again to make room for the Parts button, and below 445 px its icons sit closer together.
