# GliderBench Roadmap v2: Building Materials and Classes

Agreed on 2026-12-20. [ROADMAP.md](ROADMAP.md) is kept unchanged as the history of
Phases 1 to 5. This file covers what comes next.

Items that are built say so, with the date. Everything else is still to do. Numbers that
are still to be proposed are marked as such.

## Why a second roadmap

The first roadmap marks every phase as done. An audit of the code and of the recorded
runs on 2026-12-20 found that the phases exist in code, but several items are thinner
than their checkbox says, and real model runs have only used a small part of them.

### What the audit found

| Roadmap claim | What the code does |
| :--- | :--- |
| Foamboard with folded, flat-plate and KFm airfoils | No such airfoils exist. The foamboard example uses a NACA section. |
| Material yield properties for foamboard and printed shells | Only the spar is checked for stress. The foam sheet and printed shell can never break. |
| Per-construction transition (`n_crit`) | Defined per construction but never passed to the polar model. Every class gets the same value. |
| Pods trade drag against ballast volume | Pod mass and drag are modelled. There is no ballast volume. |
| Per-class evaluation (`--class`) | Works at final scoring. Not enforced by `soarsim validate`, `fly` or `submit` inside the workspace. Non-balsa classes still receive the balsa starter. |
| CMA-ES red-teaming | Differential evolution only, 216 evaluations, searching a balsa-only design vector. No tests. |
| Calibrated ceiling | `examples/optimized_ceiling.yaml` scores below the hand-built reference designs. |
| Torsional stiffness check | Absent. |
| External cross-validation | Compares against standalone AeroSandbox and lifting-line theory. Some lines in the report are fixed strings, not measurements. |

### What real runs have exercised

All 15 scored runs in `data/runs` used balsa rib construction, the standard track, the
val split and clean sensors, and were launched from Mission Control.

Never exercised by a model run: foamboard, printed PLA, the thermal and storm tracks,
the 5-flight mode, noisy sensors, the private test split, sweeps. Mission Control's
New run form has no field for construction class, track, split or noisy sensors.

### What the original discussion covered

The building materials named in the original design conversation were built-up balsa
with covering, foamboard, 3D printing, a solid-balsa chuck glider, and the supporting
stock (spruce, carbon, tissue or Mylar, lead or clay ballast). Solid sheet balsa is the
only one that never reached the code. The rest of the list below is new.

## Start gate

Work on this roadmap starts when the v2 design loader is merged: designs written in
the v2 format (see [docs/design-v2/README.md](docs/design-v2/README.md)) load, validate
and fly. Scoring closed frames such as the box wing is not required first.

Per-surface construction is added by this roadmap as an optional override on each
surface, so files without it keep loading.

### Raised by the v2 review

v2 merged to main on 2026-12-20. A review of it that day (its tests pass, and its balsa
starter flies within about 4% of the v1 starter) raised three items.

1. **Station frame (done 2026-12-20).** v2 as first built read `points_m` in body axes
   (+x forward, +z down). Design files now use the station frame in both formats: x aft
   from a datum, y right, z up, converted once at load and dump, with everything
   downstream unchanged. This was decided for v1 after a blank-start run built its
   glider tail-first, and blank start is the condition the class leaderboards are
   built on.
   - In v2 only `points_m` holds absolute coordinates, so the conversion is
     (x, y, z) to (−x, y, −z) on that one map. A v2 file is always in the station
     frame: `frame: station` is optional and no other value is accepted.
   - In station terms the upper-face normal of a surface is +x × span direction, so a
     spar ordered left to right has its upper face up.
   - `soarsim validate` reports a v2 design in the station frame too, with the CG on
     the main wing's MAC, the neutral point, pitch static margin and yaw stability
     (`stability.py`).
   - The v2 starter and the box wing example put the nose at x = 0. Their flights are
     unchanged by the conversion.

2. **Spar-less surfaces (done 2026-12-20).** Every v2 surface used to name a spar member
   that fits inside the airfoil. Solid sheet balsa, plates and bare foam cores have no
   spar: the sheet or core is the structure. A surface can now carry its own load.
   - A surface gives either `spar` or a `path` of point IDs, never both. With `path` it is
     an implicit member named after the surface, and the spar size and fit checks are
     skipped. `members` may be empty, and `reference_member` may name such a surface.
   - A beam section is now a stack of layers (spar, `le_strip` and `te_strip`, `sheet`,
     `shell`). Each adds to the section's axial, flap, chord and torsional stiffness, and
     each is checked against its own material, so the sheet or a strip can fail before
     the spar. The failure event names the governing layer.
   - Chordwise bending is taken about the section's stiffness-weighted centroid, with the
     ribs and covering assumed to tie the layers into one section.
   - Consequence: peak stress on the v2 starters dropped. Before, the spar was assumed to
     carry the whole bending moment. On the balsa starter's tail the edge strips are about
     three times as stiff in bending as its 4 by 2 mm spar, so the spar now carries about a
     quarter of the moment and the leading edge strip governs. The `gusty` peak went from
     1.21 to 0.40, and no v2 starter breaks at release any more.
   - Not modelled: local buckling of a thin sheet or shell, which is how a printed shell
     usually fails. Listed under Hardening.

3. **Launch-instant break (done 2026-12-20).** The structural check at t = 0 recorded
   the stress but never applied a break; breaks were only applied from the first
   integration step on. The gap predated v2. v2 exposed it because its solver reports
   stress about 1.3 to 1.9 times higher than v1 for the same glider.
   - The t = 0 figure is a real load, not a release transient. In the `gusty` profile
     the v2 balsa starter is released into a downdraught at 15.7 m/s airspeed and sees
     −4.1 g. The stress falls smoothly (1.21, 0.98, 0.80 over the first 10 ms) as the
     airframe starts to plunge.
   - Before the fix the outcome depended on the timestep: no break at the default
     5 ms step, a break at a 1 ms step. Both now break at release.
   - Consequence: all three v2 starters now lose their tail (`joint:rear`, bond
     failure) at release in the `gusty` dev profile, and each breaks on 1 of the 20
     validation seeds. The v1 starter is unaffected in `gusty` (peak 0.65). Whether
     the starter's tail bond should be stronger belongs with the joint bond
     assumptions under Hardening.
   - Superseded in part by item 2: with the surface layers sharing load, no v2 starter
     breaks in `gusty` or on any of the 20 validation seeds (means 19.96 m balsa, 9.28 m
     foamboard, 8.46 m printed). The v1 starter still breaks on 1 of the 20.

## Scope

### Stock materials

A stock material is a row of properties usable wherever a part names a material.

- **Woods:** balsa in light, medium and hard grades (today there is one grade),
  basswood, lite-ply, bamboo.
- **Foams:** Depron sheet, EPP, hot-wire-cut EPS and XPS, alongside the existing 5 mm
  paper-faced foamboard.
- **Skins and coverings:** tissue, Mylar, iron-on film, packing tape, paper or card,
  balsa sheeting. Today there is one covering at a fixed 25 g/m² per side.

Properties are fixed nominal values, one per material, with the source recorded next
to each value. Grades are separate rows. There is no random variation between builds.

**Done 2026-12-20 for design v2** (design v1 keeps its six frozen rows and its fixed
25 g/m² covering). The v2 table has eleven rows: `balsa_light`, `balsa`, `balsa_hard`,
`basswood`, `spruce`, `bamboo`, `carbon`, `xps`, `foamboard`, `pla`, `lw_pla`. There are
eight coverings, per side: `tissue`, `mylar_12`, `mylar_23`, `film_light` (the default),
`film_standard`, `paper`, `card`, `packing_tape`. A `balsa_rib` surface chooses its
`covering` and `balsa_grade`. Every value, its source and its status (read, derived or
assumption) are in [docs/design-v2/materials.md](docs/design-v2/materials.md), generated from the
tables in `src/soarsim/materials.py`. The agent's schema reference carries the same tables.

Named above but left out, with the reason:

- **lite-ply:** no datasheet for 3 mm light plywood, and no shear strength.
- **EPS:** bending and compressive strength only, no shear strength, and the modulus
  only as a compliance minimum.
- **EPP:** no elastic modulus in the 20-45 kg/m³ range used for models, and no shear strength.
- **Depron:** no manufacturer datasheet could be opened. It is extruded polystyrene, so `xps` stands for it.
- **Balsa above 220 kg/m³:** outside the tested density range of the source.
- **Balsa sheeting** as a covering is left to the build-method work (sheeted D-box).

Still assumptions: `foamboard`'s four mechanical values (v1 values, awaiting a bend test)
and `packing_tape`'s mass (from assumed film and adhesive densities).

### Build methods

A build method is how a surface is made. Each needs its own mass, stiffness and
failure model.

- **Solid sheet balsa.** Sanded sheet wings and tails with no ribs or covering.
- **Hot-wire foam core.** A foam core cut to an airfoil, optionally skinned with tape,
  film or balsa sheeting.
- **Flat and cambered plate.** Depron or foamboard sheet. Needs a new polar model
  built from published low-Reynolds plate data, because the current airfoil model is
  trained on smooth airfoils.
- **Sheeted D-box.** A balsa-sheeted leading edge on a rib wing, forming a torsion box.
  Depends on the torsion check below.
- **KFm stepped sections.** Added only if a credible measured dataset is found.
  Otherwise left out, with the reason stated.

Each surface chooses its own build method and covering, so one glider can mix them
(for example a foam wing, a balsa tail and a carbon boom).

**Done 2026-12-20 (design v2): per-surface build method, solid sheet balsa, flat and
cambered plate.** `structure.method` on a surface is `balsa_rib`, `foamboard`,
`printed_pla` or `plate`, and when omitted it is the design's `construction`, which stays
required and is the default. Mass, layers, the construction checks, the covering and
`balsa_grade` rules, and the profile-drag roughness factor (per strip) all follow the
surface's own method. A class restriction (`allowed_construction`) now requires every
surface's method to equal the class, and names the surface that does not. A `plate`
surface is a constant-thickness sheet of `balsa_light`, `balsa`, `balsa_hard`,
`basswood`, `xps` or `foamboard` (`plate_material`, `plate_thickness_m` 0.8 to 12 mm,
5 mm for foamboard, `plate_camber_frac` 0 to 0.08), with the airfoil name `plate` at
every station and a thickness over chord of 0.01 to 0.10. It may carry a `spar` rod or
be spar-less. Camber adds no structural depth, and the sheet's mass carries the
arc-length factor 1 + 8/3 camber². The plate polar is described in
[docs/design-v2/plate-polar.md](docs/design-v2/plate-polar.md).

**KFm stepped sections: left out.** The only wind-tunnel study that could be opened
(Lumsdaine et al., NASA CR-141282, 1974, Re 60,000 to 135,000) gives scanned plots
without tables and finds lift-to-drag below a flat plate. The favourable claims come
from CFD. A model built on it would be a digitised guess, so a KFm is not a distinct
section. Hot-wire foam core and sheeted D-box are still to do.

### Design space

- **Pod ballast volume.** Ballast must physically fit inside a pod or boom.
- **Fixed trim tabs.** A bent trailing edge or small fixed tab on a surface.

### Hardening

- Strength checks for foam sheets, printed shells and solid sheets, so every build
  method can fail structurally. Done in v2 for the three constructions that exist: the
  balsa strips, the foamboard sheet and the printed shell are layers of the beam
  section, share its strain and are checked against their own material. Still missing:
  local buckling and crippling of a thin sheet, and the strength of a covering skin or
  D-box sheeting, which has no layer yet.
- Torsion. The v2 beam solver carries torsion in each member and feeds aerodynamic
  pitching moments into it. The strips, sheet and shell now add torsional stiffness
  (open layers as b t³/3, a closed shell by Bredt) and a torsional shear check. Still
  missing: the stiffness a covering skin or sheeted D-box adds, which is not part of
  this stage, and shear-centre offset, since the elastic axis is taken at the member
  line.
- Class rules enforced inside the workspace. Done in v2: `soarsim validate`, `fly`
  and `submit` read the run's class from the ledger.
- The launch-instant break. Done (see "Raised by the v2 review").
- Joint bond mass, compliance and strength are engineering assumptions in v2. Source
  them, or state them as rules of the benchmark. The v2 starter's tail bond used to fail
  at release in gusty wind and no longer does since the surface layers share load.
- v2 versions of the tooling that is v1-only today: the red-team optimizer,
  cross-validation of the new v2 lifting-line aero path, calibration, and the example
  gliders.
- The per-method `n_crit` either passed to the polar model or removed.
- The plate polar rests on Balla and Vad (2022) for alpha 0 to 8 degrees, camber 0 to 8 %,
  Re 4e4 to 1.4e5 and 3 % thickness. Assumptions outside that, none with a source: the
  thickness drag factor 1 + 4 (t/c - 0.03) floored at 0.9, the pitching moment (thin-airfoil
  value times 0.6), the lift slope and drag below zero angle (slope of the fit at 2 degrees,
  CD(0) + 0.0007 alpha²), the lower stall angle 6 degrees below zero lift, the values held
  above 8 degrees until the blend into the post-stall model, and the deep-stall plateau 1.32
  shared with the airfoils. Balla's drag is about twice Schmitz's (1942) at the same lift
  for a 6 % plate and the benchmark uses Balla. Local buckling of a plate is not modelled,
  and camber adds no structural depth.
- An exploit review per class: an optimizer searches that class's whole design space,
  materials included, and its best designs are reviewed by hand before the class's
  leaderboard opens. The optimizer is not required to produce a ceiling.

## Classes

A class is a rule set with its own leaderboard. There is no overall score across
classes; classes are shown side by side.

| Class | Intent |
| :--- | :--- |
| Chuck | Solid sheet balsa only, small, no ribs or covering. |
| Built-up | Rib and covering, including the sheeted D-box. Closest to the v1 benchmark. |
| Foamie | Foam sheet, plates and hot-wire cores, with tape or film skins and limited reinforcement. |
| Printed | PLA and LW-PLA shells. |
| Open | Anything allowed. |

A class can set:

- allowed stock materials and build methods,
- a size envelope (span and length),
- reinforcement limits (how much carbon or spruce),
- mass limits.

All classes share one throw curve and release height.

The rule numbers for each class are still to be proposed. They start from real
competition and hobby conventions where one exists, are adjusted where the simulator
needs it, and are approved before use.

Agents see the rules as competition class rules. The schema reference given to the
agent carries the material property table.

## When a material counts as added

All four must hold:

1. Sourced real-world properties and its own failure check.
2. A hand-built reference glider that uses it, reviewed, with calibrated scores.
3. Selectable in Mission Control.
4. At least one real model run that could use it.

## Order of work

1. **Physics.** Spar-less surfaces first, then all stock materials, build methods,
   per-surface construction, design space additions and hardening.
2. **Calibration.** Class rule numbers, one hand-built reference glider per class, the
   exploit review per class.
3. **Mission Control.** Built only in the new React frontend: a class picker in the
   new-run dialog and per-class panels on the Compare page. Until then classes are run
   from the CLI and sweeps.
4. **Runs.** Each class's leaderboard is built on iterative mode with a blank start,
   three repeats per model. Other conditions are optional extras.

The v2 format, the station frame and the class rules change what an agent is asked to
do. The benchmark version is bumped, and the runs scored before this roadmap are kept
viewable as a v1 archive. Class leaderboards start empty.

## Parked

Revisit once the class leaderboards are live.

- Composites: carbon and glass cloth skins, carbon tow spar caps, Kevlar.
- Thermal and storm tracks.
- Noisy sensors and the 5-flight mode.
- Public release paperwork: LICENSE, refreshed README results, private test seeds in
  the Docker deployment, a release tag.
