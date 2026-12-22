# Phase 2: Inside structure and X-ray

Part of [Draw gliders as they are built](README.md). Read that first.

**Goal:** Ribs, spars, edge strips, D-boxes, foam cores, ballast and joints are drawn where the simulator puts them. They show through film coverings, and an X-ray button in the Model view shows them inside every other skin. A failed joint is marked in Replay.

**Starts from:** Phase 1 done. The part contract is in [phase 1, task 2](phase-1-real-shapes-and-colours.md#2-the-server-describes-the-outside-of-the-airframe-as-parts); `describe_airframe` returns the outside parts, and `buildGlider` draws lofts, bars and ellipsoids. The preview folder and its `mission-control-viewer` launch config exist.

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. The server describes the inside parts

- [x] Done

`describe_airframe` also returns these parts, with `layer: "inside"`:

- **Ribs** for `balsa_rib` and `printed_pla` surfaces, in the rib wood or the shell plastic. The number and positions follow the simulator's rule in `_build_surface_side_model` (`src/soarsim/structure.py`): evenly spaced, no further apart than `rib_spacing_m`, with the rib at a shared station counted once.
- **Leading and trailing edge strips** for `balsa_rib`: a loft over the first and last `le_width_m` and `te_width_m` of the chord, so they take the airfoil's shape as a sanded strip does. Their height is not drawn.
- **Spars**: a bar with the member's real section along the surface's spar line, for every surface that has one. A rod on a `plate` surface lies on the sheet, not inside it, so it is `layer: "outside"`.
- **D-box** (`dbox_sheet_thickness_m`): a loft from the leading edge to the spar line in the surface's wood grade. Its closed rear face is the shear web.
- **Foam core** under sheeting or a covering, and sheeting under a covering.
- **Ballast**: a sphere of the lead's true volume at its position. Masses at the same point become one sphere with their combined volume, because they always come off together.
- **Joints**: a sphere of 3 mm radius at each bonded point (v2 only; v1 has none).

Layers never lie on the same surface: `inset_m` moves each one inward by the thickness of what covers it, and by at least 0.3 mm, so they don't flicker against each other.

- **Files:** modify `src/gliderbench/mission_control/airframe.py`, `tests/test_airframe.py`.
- **Tests:** for every `balsa_rib` and `printed_pla` segment in `examples/`, the rib count equals the number of rib mass elements the simulator made for it; a spar-less surface has no spar part; the D-box ends at the spar line at both stations of a tapered wing; bare foam cores aren't duplicated inside; every `mass:`, `ballast:` and `joint:` component has a part, or shares the sphere at its point; two masses at one point give one sphere of the summed volume.
- **Done when:** `tests/test_airframe.py` passes.

### 2. Ribs and spheres can be drawn

- [x] Done

The geometry functions also handle ribs and spheres. A rib part produces every slice in its `at` list as one piece of geometry. Each slice is the outline interpolated between the two stations, with its thickness running along the span and centred on its position. The end ribs are moved inward so they don't stick out past the segment. `inset_m` moves an outline inward from both faces, and a region thinner than twice the inset closes up instead of turning inside out.

- **Files:** modify `frontend/src/plate/partGeometry.ts`, `frontend/src/plate/partGeometry.test.ts`.
- **Tests:** a rib set has one closed slice per position; slices stay within the segment; the chord of a middle rib on a tapered wing is interpolated; an inset loft lies inside the original everywhere; a large inset on a thin trailing edge never crosses over.
- **Done when:** `partGeometry.test.ts` passes.

### 3. Structure shows through film

- [x] Done

Inside parts are drawn in Model and Replay and can be seen through see-through skins. Opaque skins hide them, as on the real thing. The ink edges of ribs are thinner than those of the skin, so a wing with 50 ribs doesn't turn into a block of lines. Joints are drawn only in X-ray (task 4) or when they have failed (task 5).

- **Files:** modify `frontend/src/plate/build.ts`.
- **Done when:** in the preview, `reference_built_up_v2` shows its ribs, spar and D-box through the film from above and below, with no flicker while it rotates.

### 4. The X-ray button

- [x] Done

A toggle labelled X-ray sits next to Auto-rotate in the Model view's tools, using the same button style and pressed state. When on:

- outside skins and pods fade to a faint shell with their edges still visible;
- foam cores, sheeting, D-boxes and one-piece sheets turn partly see-through, so the spar in or on them shows;
- ribs, strips, spars, booms and ballast stay solid;
- joints, spar lines and upper-face arrows appear. The last two are always on today; from now on they show only here.

It starts off, applies only to the Model view, and keeps its setting when you switch to Replay and back. Switching it does not rebuild the glider.

- **Files:** modify `frontend/src/plate/types.ts`, `frontend/src/plate/controller.ts`, `frontend/src/plate/build.ts`, `frontend/src/plate/Glider.tsx`, `frontend/src/run/plateStore.ts`, `frontend/src/run/Viewport.tsx`, `frontend/src/run/icons.tsx`.
- **Interfaces:** `PlateState.xray: boolean` and `Plate.setXray(on: boolean): void`, notified the same way as `autoRotate`.
- **Tests:** the setting survives a change of view and back; it has no effect on opacity outside the Model view; turning it off restores each material's own opacity.
- **Done when:** the tests pass, and the button works by mouse and keyboard in the preview.

### 5. Failed joints and lost ballast are marked

- [x] Done

In Replay, a failed joint shows as a red dot at its point from the moment it fails, large enough to see from the chase camera. Inside parts of a broken segment, and ballast that came off, turn red with the rest.

- **Files:** modify `frontend/src/plate/build.ts`, `frontend/src/plate/broken.test.ts`.
- **Tests:** a `joint:` event shows that joint and no other; seeking back hides it again; ballast in a break's `detached` list is marked.
- **Done when:** the tests pass, and flight 3 of the `deepseek_flash_iter_08` copy shows a red dot at the tail joint when it fails.

### 6. The frontend README covers structure and X-ray

- [x] Done

The 3D view section says what is drawn inside a surface, what X-ray changes, and that rib counts follow the simulator's rule and are checked by `tests/test_airframe.py`.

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

- Open every design in the Model view and switch X-ray on and off. The structure matches the design file: rib spacing, spar position and size, D-box where given.
- With X-ray on, the pod of `deepseek_flash_iter_10` shows its lead.
- With X-ray off, a printed wing shows no ribs.
- Rotate the design with the most ribs. It turns smoothly.
- The home panel and the strobes in Long exposure look as they did before phase 1.

When it passes: set this phase to `done` in the README's table and make one commit with the code and the updated plan files.

## Deviations

- While every skin of a component is opaque, `build.ts` hides that component's inside parts instead of leaving it to the depth test. Printed ribs lie 0.4 mm under the shell, and their lines showed through it. Film, X-ray and a break all make the skin see-through, which brings them back.
- Pods fade less than skins in X-ray (30% against 10%). They have no drawn edges, so at 10% they disappeared.
- Inset parts also stop short of a panel's free ends by the inset, so their end faces are not in the plane of the skin's.
- On surfaces with a trim tab, the core and sheeting are split at the hinge like the skin, and the trailing edge strip bends with the tab. Ribs stop at the hinge.
- Joints use a new material name, `glue`, drawn in the ink colour.
- The narrow toolbar drops the words Reset view and Auto-rotate at wider widths than before, to make room for X-ray.
