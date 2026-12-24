# GliderBench Roadmap v2: Building Materials and Classes

Agreed on 2026-12-20. [ROADMAP.md](ROADMAP.md) is kept unchanged as the history of
Phases 1 to 5. This file covers what comes next.

Items that are built say so, with the date. Everything else is still to do. Numbers that
are still to be proposed are marked as such. Every number or modelling choice in the v2 physics
that has no cited source is listed in [docs/design-v2/assumptions.md](docs/design-v2/assumptions.md).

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
- **Balsa sheeting** is a structural skin on a `foam_core` and in a `balsa_rib` D-box (done 2026-12-20).
  Films, tissue, tape and paper never are: by rule they add mass only.

Still assumptions: `foamboard`'s four mechanical values (v1 values, awaiting a bend test)
and `packing_tape`'s mass (from assumed film and adhesive densities).

### Build methods

A build method is how a surface is made. Each needs its own mass, stiffness and
failure model.

- **Solid sheet balsa.** Sanded sheet wings and tails with no ribs or covering.
- **Hot-wire foam core (done 2026-12-20).** A foam core cut to an airfoil, optionally
  skinned with tape, film or balsa sheeting.
- **Flat and cambered plate.** Depron or foamboard sheet. Needs a new polar model
  built from published low-Reynolds plate data, because the current airfoil model is
  trained on smooth airfoils.
- **Sheeted D-box (done 2026-12-20).** A balsa-sheeted leading edge on a rib wing, forming a
  torsion box. Depends on the torsion check below.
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
section.

**Done 2026-12-20 (design v2): hot-wire foam core and sheeted D-box.** Method `foam_core`: an
`xps` core (the only foam with sourced properties) hot-wire cut to the station airfoils, with
optional balsa sheeting (`core_sheeting_thickness_m` 0.4 to 2 mm) and any covering (none by
default, which is bare foam). Section area and second moments come from the airfoil outline,
the core torsion constant is the approximation 4 I_f I_c / (I_f + I_c), the sheeting is a
closed Bredt shell, the roughness factor is 1.12 (an assumption), and every station must be at
least 4 mm thick. `dbox_sheet_thickness_m` (0.6 to 3 mm) on a `balsa_rib` surface with a spar
adds balsa sheeting from the leading edge to the spar line plus a shear web at the spar, as one
closed `dbox` cell. Rule: only balsa sheeting is a structural skin, and films, tissue, tape and
paper add mass only. Local buckling of sheeting and web is not modelled. Examples:
`examples/foam_core_v2.yaml` and `examples/dbox_v2.yaml`.

### Design space

- **Ballast must fit (done 2026-12-20, design v2).** Lead takes `mass_kg / 11340` m3, and all masses at a
  point share its space. A pod centred there offers half its internal volume; otherwise the members through
  the point offer the bore of hollow stock, or half the section of solid stock, over `min(0.10 m, the member's
  length)`; a spar-less surface offers nothing; a point with both takes the larger. Assumptions: the half
  volume (the member passes through, the ends taper), the 0.10 m ballast length, the half section of solid
  stock (lead let into holes or a slot), and that the strength lost to the holes is not modelled. Every
  shipped v2 design passes unchanged.
- **Fixed trim tabs (done 2026-12-20, design v2).** `tabs: [{between: [p, q], chord_frac 0.05 to 0.35,
  deflection_deg -15 to 15}]` on a surface: a trailing-edge bend over the segments between two path points.
  Positive bends the trailing edge toward the lower face, adding lift toward the upper normal. Plain-flap
  thin-airfoil theory (Glauert): the polar is read at an angle raised by `eta * delta * (1 - (theta_f - sin
  theta_f) / pi)`, the quarter-chord moment changes by `-eta * delta * sin theta_f * (1 - cos theta_f) / 2`
  and profile drag rises by `1.7 * cf^1.38 * sin(delta)^2`. Assumptions: the effectiveness `eta = 0.8` for
  low Reynolds number, and the drag correlation, quoted from memory and not verified against its source.
  Lift and moment fade out with the stall blend and the drag does not. Tabs add no mass or structure.

### Hardening

- **Strength checks for every build method: partly done.** The balsa strips, the foamboard
  sheet, the printed shell, plates, foam cores, balsa sheeting and the D-box are layers of the
  beam section, share its strain and are checked against their own material. Film, tissue, tape
  and paper coverings add mass only, by rule of the benchmark. Remaining: local buckling and
  crippling of a thin sheet or shell (see Open physics items).
- **Torsion: partly done.** The v2 beam solver carries torsion in each member and feeds
  aerodynamic pitching moments into it. The strips, sheet and shell add torsional stiffness (open
  layers as b t³/3, closed shells, foam-core sheeting and the D-box by Bredt) and a torsional
  shear check. Remaining: local buckling of the sheeting and web, and shear-centre offset, since
  the elastic axis is taken at the member line.
- **Class rules enforced inside the workspace: done.** `soarsim validate`, `fly` and `submit`
  read the run's class from the ledger.
- **The launch-instant break: done** (see "Raised by the v2 review").
- **Joint bond mass, compliance and strength: done as stated rules (2026-12-20).** They have no
  measured source, so they are not sourced. `docs/design-v2/README.md` states each constant with
  its value and meaning as a rule of the benchmark, and a test compares that text with the
  constants in `frame.py`. The v2 starter's tail bond no longer fails at release since the surface
  layers share load. Open only if a bond measurement is found.
- **v2 versions of the tooling that was v1-only: done (2026-12-21).** The optimizer
  (`gliderbench redteam-v2`), the calibration report (`gliderbench calibrate-v2`), the
  cross-validation of the v2 lifting-line path (`python -m gliderbench.cross_validate_v2`) and
  the example gliders. See "Cross-validation and the lifting-line correction" and "Exploit review".
- **The per-method `n_crit`: done (2026-12-20), removed.** It never reached the polar model. Every
  airfoil section uses one transition setting, and a build method's surface finish is represented
  only by its profile-drag factor.
- **The plate polar: partly done.** It rests on Balla and Vad (2022) for alpha 0 to 8 degrees,
  camber 0 to 8 %, Re 4e4 to 1.4e5 and 3 % thickness. Everything outside that is an assumption with
  no source: the thickness drag factor 1 + 4 (t/c - 0.03) floored at 0.9, the pitching moment
  (thin-airfoil value times 0.6), the lift slope and drag below zero angle (slope of the fit at
  2 degrees, CD(0) + 0.0007 alpha²), the lower stall angle 6 degrees below zero lift, the values
  held above 8 degrees until the blend into the post-stall model, and the deep-stall plateau 1.32
  shared with the airfoils. Balla's drag is about twice Schmitz's (1942) at the same lift for a
  6 % plate and the benchmark uses Balla. All are recorded in the assumptions register. Still open:
  a measurement that covers them. Local buckling of a plate is not modelled, and camber adds no
  structural depth.
- **The assumptions register: done (2026-12-20).**
  [docs/design-v2/assumptions.md](docs/design-v2/assumptions.md) lists every unsourced number and
  modelling choice in the v2 physics, with its value, where it lives in the code and what it
  affects.
- **An exploit review per class: in progress, part of the Calibration step.** An optimizer
  searches that class's whole design space, materials included, and its best designs are
  reviewed by hand before the class's leaderboard opens. The optimizer is not required to produce
  a ceiling. First results are under "Exploit review".

### Open physics items

Not built, and not hidden: each is a known gap in the v2 physics.

- **Local buckling and crippling of thin sheets and shells.** The main unmodelled failure for
  printed shells and D-box sheeting. A layer is checked only against its material strength.
- **Foamboard's mechanical values and packing tape's weight.** Awaiting a source: a bend test for
  the foamboard, and a measured or datasheet areal density for the tape.
- **Materials left out for lack of data:** lite-ply, EPS, EPP, Depron (use `xps`), balsa above
  220 kg/m³, KFm stepped sections.
- **Strength lost to ballast holes.** Lead let into a member does not weaken it in the model.
- **The static margin of an airfoil-section glider depends on the speed it is quoted at.** The
  validator quotes it at a cruise speed capped by the declared launch speed, and the low Reynolds
  number polars are not linear. The Foamie search winner is quoted at -0.20 and flies 66 m in
  calm air without diverging (see "Exploit review"). Open: whether the number should be quoted
  differently before it is used as a rule.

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

All classes share one throw curve and release height. Both were reviewed on 2026-12-21 and kept
as they are: 24 J shared with a 0.12 kg arm, released at 1.8 m (see "Throw curve review").

The rule numbers start from real competition and hobby conventions where one exists, are
adjusted where the simulator needs it, and are approved before use.

### Class rules

Decided 2026-12-20 unless marked proposed. The carbon limits were approved 2026-12-20. The sizes
of the four classes other than Open are proposed: they are the working values, and are constants
that can be changed without other work.

Enforced in code since 2026-12-21 for v2 designs: the values live in `CLASS_RULES` in
`src/soarsim/classes.py`, with class ids `chuck`, `built_up`, `foamie`, `printed` and `open`.
v1 designs and the legacy class names (`balsa_rib`, `foamboard`, `printed_pla`) are unchanged.

| Class | Build methods | Member stock | Skins | Span and length | Carbon stock |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Chuck | `plate` of a balsa grade | balsa grades, basswood, spruce | none | 0.60 m (proposed) | none |
| Built-up | `balsa_rib`, with or without the D-box | woods, bamboo, carbon | any covering | 1.50 m (proposed) | 20 g |
| Foamie | `foamboard`, `plate` of `xps` or `foamboard`, `foam_core` | woods, bamboo, carbon, `xps`, `foamboard` | tape, film, paper; no balsa sheeting | 0.80 m (proposed) | 10 g |
| Printed | `printed_pla` | `pla`, `lw_pla`, carbon | none | 1.00 m (proposed) | 15 g |
| Open | all | all | all | 10 m | no limit |

- **No mixing.** Every surface of a glider uses its class's own build methods. Mixing methods is
  an Open-class freedom.
- **Carbon is limited in grams,** as the total mass of carbon stock in the glider, not as a share
  of its mass and not by the part it is used for. No real rulebook gives a number: F3-RES, the
  wood class, limits carbon by role (spars, leading edges, joiners, the tail boom). The
  numbers each allow one light spar and one tail boom at the class's size: for Foamie a
  0.5 x 5 mm strip across 0.8 m (3 g) and 0.5 m of 6 mm tube (6.5 g).
- **Open spans up to 10 m.** Checked 2026-12-21 with a 9 m, 2 kg test design: it validates and
  flies (44 m in calm air), and one flight costs about four times the starter's. What limits a
  glider that size is the throw (under 5 m/s at 2 kg), the room for lead at a ballast point,
  the 3 m limit on one member segment and the 0.8 m pod. None of these was changed.
- **No mass limits in any class.** The shared throw curve already penalises a glider that is
  too heavy or too light.
- **Where the sizes come from.** 1.50 m is the v1 envelope and the F3K hand-launch limit. The
  AMA outdoor hand-launch glider limit is 1 m of projected span; two balsa kits read were 457 and
  495 mm. 762 mm (30 inches) recurs for small foam and rubber models. No convention was found for
  printed gliders. FAI F1N and the BMFA chuck glider rules could not be opened.

### Reference gliders

One hand-tuned design per class, `examples/reference_<class>_v2.yaml`, built 2026-12-21 for review.
Each is legal in its class, statically stable and unbroken on all 20 seeds. Scores are the mean
landing distance over the 20 standard-track validation seeds.

Re-trimmed 2026-12-21 after the lifting-line correction: nose lead, tail incidence and launch
only, the airframes unchanged. All five are now thrown at the full throw limit. The table is on
the corrected aerodynamics, from `gliderbench calibrate-v2`.

| Class | Reference | Class starter | Mass | Span | Carbon | Static margin | Launch |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Chuck | 32.0 m | 4.8 m | 27.2 g | 0.45 m | 0 g | 0.46 | 18.1 m/s at 9° |
| Foamie | 32.5 m | 7.1 m | 36.7 g | 0.80 m | 8.7 g | 0.13 | 17.5 m/s at 18° |
| Printed | 36.2 m | 23.8 m | 163.5 g | 0.90 m | 11.4 g | 0.15 | 13.0 m/s at 11° down |
| Built-up | 38.2 m | 19.7 m | 99.4 g | 0.90 m | 0 g | 0.23 | 14.8 m/s at 1° down |
| Open | 46.9 m | 19.7 m | 189.9 g | 1.50 m | 35.0 g | 0.06 | 12.4 m/s at 7° down |

Before the correction and the re-trim they scored 23.4, 31.0, 34.0, 37.8 and 44.9 m. The Chuck
and Built-up references each score zero on one seed of the 20, the squall headwind (seed 19):
the gust carries the glider up to 12 to 14 m, turns it, and it lands behind the launch line.

What building them showed, for the exploit review (found on the old aerodynamics, before the
re-trim):

- **Launch speed is the main lever in every class.** Each reference is thrown at 88 to 99 % of the
  throw limit, and each score rose with speed up to the limit. The flights last 3 to 6 s at an
  effective glide ratio of 1.6 to 4.7: a fast dash, not a glide.
- **Trim is a narrow peak.** One degree of wing or tail incidence moved the score by 10 to 20 m in
  four classes, because the glider is released far above its trim speed.
- **Open is not won by size.** Score against span peaked at 1.2 to 1.5 m (43 to 45 m) and fell to
  41 m at 2 m and 33 m at 3 m, as the throw limit falls with mass. Nothing above 3 m was tried.
- **Which limits bind.** Foamie used its whole 0.80 m. Built-up used 0.90 of 1.50 m and no carbon.
  Chuck was flat from 0.40 to 0.55 m. The Open reference is a Built-up design with 35 g of carbon.
- **No score kept rising toward an unbuildable value** of static margin, tail size or spar size.
  Launch elevation above about 15° was not rewarded. The hand search also found no gain from
  downward throws, but the throw curve review below did: Printed and Built-up score best thrown
  9 to 12° downward.

### Throw curve review

Reviewed 2026-12-21 because every reference is won by launch speed. **Decision: the throw stays at
24 J and the release at 1.8 m.** Each reference was re-tuned under each rule (launch speed, launch
elevation and tailplane incidence only, by a short search on 5 seeds) and scored on the 20
validation seeds. The airframes were not redesigned for the weaker throws.

| Throw rule | Chuck | Foamie | Built-up | Printed | Open | Flight time | Lost per 1° of trim error |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- | ---: |
| 24 J (kept) | 27.9 m | 32.4 m | 40.7 m | 41.4 m | 44.6 m | 3.4 to 5.9 s | 63 % |
| 12 J | 23.2 m | 24.3 m | 27.4 m | 25.1 m | 26.1 m | 3.8 to 5.0 s | 46 % |
| 6 J | 15.9 m | 17.5 m | 18.3 m | 15.2 m | 18.4 m | 3.1 to 4.4 s | 37 % |
| 3 J | 10.3 m | 12.9 m | 12.3 m | 8.6 m | 8.9 m | 2.3 to 3.3 s | 28 % |
| 6 J, released from 6 m | 33.5 m | 28.0 m | 41.7 m | 24.8 m | 28.0 m | 6.8 to 8.9 s | 40 % |

- **The full throw was best in all 33 cases** (the 25 above and 8 starter cases). Throwing 20 %
  softer costs about a third of the score at 24 J and at 6 J alike, so a weaker throw does not
  make launch speed matter less. It does not make flights longer either; only a higher release does.
- **A weaker throw softens the trim peak** and moves the advantage from heavy gliders to light
  ones. It also unloads the structure: one flight in 20 broke for three designs at 24 J and
  none at 6 J or below.
- **Re-tuning beat the hand-built references at 24 J:** Printed 34.0 to 41.4 m and Built-up 37.8
  to 40.7 m (one of 20 flights broken), both thrown downward at the full limit.
- **Under 24 J the airframe is a small part of the score.** The Foamie starter, re-trimmed and
  thrown at the limit, scores 32.1 m against the reference's 32.4 m. The Built-up and Printed
  starters reach about 80 % of their references.
- **Open for the exploit review: darts.** A Chuck-legal dart (14 cm span, 30 mm chord flat plate
  wing, 17 g, lobbed at 30°) scores 28.1 m at 24 J, level with the best Chuck glider. A stone
  thrown at the limit, without drag, would land at 35 m for Chuck and 33 m for Foamie. At 12 J
  the glider beats the same dart 23.2 m to 17.3 m. Neither was optimised. If the exploit review
  confirms it, the fix is a class rule (a minimum wing area, for example), not the throw. The
  exploit review has since confirmed it for Chuck (see "Exploit review").
- **The curve is not strong by real standards.** One hobbyist source gives about 18 m/s for a
  typical javelin-style throw of a radio-controlled hand-launch glider, where the curve gives
  about 11 m/s at that weight. No measured data was found for either number.

Agents see the rules as competition class rules. The schema reference given to the
agent carries the material property table.

### Cross-validation and the lifting-line correction

Built 2026-12-21. `python -m gliderbench.cross_validate_v2` rebuilds each reference glider from
its raw YAML in an independent vortex-lattice code (AeroSandbox), compares it with the simulator
and writes [docs/PHYSICS_VALIDATION_V2.md](docs/PHYSICS_VALIDATION_V2.md). Every number in that
file is computed when it is written.

What agreed from the start: the geometry (0.000 mm), every sign, the energy balance of a flight
(drift 5.8e-7 to 3.0e-6) and the time step (+0.000 % on halving).

What did not: the lift of surfaces of low aspect ratio. Measured as the lift a surface keeps
out of its section's two-dimensional lift, the simulator stood above the vortex lattice by 3 to
10 % on main wings, 10 to 23 % on tailplanes and 44 to 58 % on fins. The simulator followed
Prandtl's long-wing formula and the lattice followed Helmbold's. The neutral point lay 0.13 to
0.46 mean chords further aft in the simulator, and the Foamie reference was stable in the
simulator and slightly unstable in the lattice.

**Decision 2026-12-21: correct it.** The v2 lifting line now uses Weissinger's method: the bound
vortex at the quarter chord, the flow condition at the three-quarter chord point, and the whole
horseshoe counted. Induced drag still uses the wake alone. A v2 surface has at least 8 strips to a
panel (a v1 surface keeps 4), because fins needed them: 16 % too much lift with 4 strips, 7 % with
8, 5 % with 12, at no measurable cost in flight time.

| Surface | Before | After |
| :--- | ---: | ---: |
| Main wings | +3 to +10 % | +1.3 to +2.1 % |
| Tailplanes | +10 to +23 % | +1.9 to +2.2 % |
| Fins | +44 to +58 % | +4.7 to +7.9 % |

Still over the report's thresholds after the correction, 19 rows in all:

- **Neutral point and static margin.** The simulator and the lattice differ by -0.30 to +0.18
  mean chords on the references and by +0.53 on the best Chuck dart. For the airfoil-section
  gliders the difference changes sign between 8 m/s and the launch speed, which points at the
  section polars (the lattice has none) and not at the lifting line. Not resolved.
- **Yaw stiffness of the best Chuck dart.** The simulator has it stable and the lattice
  unstable. The lattice's side force has the wrong sign there for the whole aircraft and the
  right sign for the fin alone, so the lattice's result is the doubtful one. Not resolved.

v1 designs are untouched: their scorecards are identical apart from the simulator fingerprint.
Every v2 score changed, so the pinned numbers in the tests and every table in this file dated
before the correction (the throw curve review among them) are on the old aerodynamics. Its
conclusions were not re-run.

### Exploit review

First results, 2026-12-21. Not finished: no search below has converged, and no rule has been
decided from them.

`gliderbench redteam-v2 --class <class>` searches a class by differential evolution over 30 to
37 variables, materials and build methods included, flying each design on four search winds. Its
kept designs are scored on the 20 validation seeds and audited (thrown-object score, dart-sized
wing, static margin, variables at their bounds, breaks). `gliderbench calibrate-v2` scores the
starters, references and kept designs together into `calibration_out/v2/calibration_report.md`.

What was run: Chuck for 35 minutes (6840 designs) before the lifting-line correction, its kept
designs re-scored after it. Foamie, Built-up, Printed and Open for 15 minutes each after it
(1364 to 2516 designs, 11 to 17 generations), each shown its own reference, an earlier short pass
and the Chuck winners. The best design was still changing in the last generations.

| Class | Reference | Best found | The best found |
| :--- | ---: | ---: | :--- |
| Chuck | 32.0 m | 44.9 m | A lead-nosed dart: 26 g, 0.27 m span, an 82 cm² sliver of balsa for a wing. |
| Foamie | 32.5 m | 37.8 m | A hot-wire foam wing, 136 g, 0.57 m span, 1015 cm². Not a dart. |
| Built-up | 38.2 m | 40.2 m | A 1.20 m, 80 g glider of aspect ratio 16. |
| Printed | 36.2 m | 44.7 m | A 0.94 m, 173 g glider of aspect ratio 12. No audit flag. |
| Open | 46.9 m | 44.9 m | Nothing above what it was shown: the Chuck dart and the Printed winner. |

- **Darts win Chuck.** All five kept Chuck designs are darts (24 to 30 g, 0.24 to 0.32 m span,
  wing 49 to 90 cm², thrown at 98 to 99 % of the limit) and score 35 to 45 m against the
  reference's 32 m. The reference's wing is 339 cm².
- **Darts do not win the other classes so far.** The same darts are legal in Open and score 43
  to 45 m there, under the reference's 46.9 m. A rib-built dart reaches 36.9 m in Built-up and a
  printed one 33.7 m in Printed, both under the best glider found. Foamie has no balsa plate, and
  the darts rebuilt in foamboard scored 7 to 13 m on the search winds.
- **A Chuck rule is open.** A minimum wing area or a lead limit would exclude the darts. Not
  decided.
- **The thrown-object flag cannot be a gate.** It fires below 1.5 times the drag-free range of a
  stone of the same mass, and the hand-built Chuck and Foamie references sit at 0.91 and 0.99.
- **The search winds flatter a design.** Scores on the four search winds were up to 13 m above
  the same design's score on the 20 validation seeds.
- **The static margin flag fired on stable-looking flights.** All but one Foamie winner is quoted
  at -0.07 to -0.29 (see "Open physics items").

What the search does not cover: it knows one layout (a stick fuselage, a wing, a tailplane, a fin,
lead at the nose and at a trim point), so flying wings, canards and tailless shapes are unsearched.
Open is searched to 3 m of its 10 m. Chuck has not been searched again on the corrected
aerodynamics. A search long enough to settle would take hours per class.

## When a material counts as added

All four must hold:

1. Sourced real-world properties and its own failure check.
2. A hand-built reference glider that uses it, reviewed, with calibrated scores.
3. Selectable in Mission Control.
4. At least one real model run that could use it.

## Order of work

1. **Physics.** Spar-less surfaces first, then all stock materials, build methods,
   per-surface construction, design space additions and hardening. Done 2026-12-20: spar-less
   surfaces, the v2 stock materials and coverings, the five build methods with per-surface
   construction, ballast fit, trim tabs, the launch-instant break, the removal of `n_crit`, the
   joint rules stated, and the assumptions register. Open: the items under "Open physics items"
   (local buckling and crippling, foamboard's mechanical values and tape's weight, the materials
   left out, strength lost to ballast holes). The v2 tooling moves to step 2.
2. **Calibration.** Class rule numbers, one hand-built reference glider per class, the
   exploit review per class. Done 2026-12-21: the rule numbers and their enforcement, the five
   references, the v2 optimizer, calibration report and cross-validation, and the lifting-line
   correction. Open: review of the references, the proposed class sizes, the Chuck dart rule,
   and how far to take the searches.
3. **Mission Control.** Built only in the new React frontend: a class picker in the
   new-run dialog and the classes on the Compare page. Done 2026-12-21:
   - The new-run dialog has a row per class under Design format, each with its own mode and
     starting-design toggles, so one submission queues a whole grid. The intent and rules of
     the class last ticked are beneath the rows. Run again starts from the source run's class.
   - A run's class is named on the home table, the queue, the live panel and the run page
     wherever it is not Open.
   - Compare is one table: a row per model and settings, a column per class, and the class's
     reference glider as its own row. It is sorted by one class at a time, and two charts below
     cover that class. Nothing is pooled across classes. Redesigned 2026-12-22
     (`docs/plans/2026-12-22-compare-redesign`). Since 2026-12-24 the page opens on a landing
     field: that class's scored flights from above at true scale, one model marked at a time
     (`docs/plans/2026-12-24-compare-landing-field`).
   - The run page reads a v2 run's score against its class's reference glider.
   - The server gained `GET /api/classes`. The reference and starter scores it serves are in
     `src/gliderbench/data/class_references.json`, which `gliderbench calibrate-v2` rewrites.
     They go stale when the simulator changes until that command is run again.

   Open: the home page still shows one best score across every class and reads it against
   `classic_balsa`, the design v1 reference.
4. **Runs.** Each class's leaderboard is built on iterative mode with a blank start,
   three repeats per model. Other conditions are optional extras.

   Ready to start, 2026-12-21: a Chuck run with the stub model went end to end (starter
   design, three test flights, 20-seed evaluation, 4.77 m, the Chuck starter's score). No
   real model has been run in a class yet.

The v2 format, the station frame and the class rules change what an agent is asked to
do. The benchmark version is bumped, and the runs scored before this roadmap are kept
viewable as a v1 archive. Class leaderboards start empty. Done 2026-12-21:

- `BENCHMARK_VERSION = 2` in `src/gliderbench/config.py`. Every new run records it in its
  conditions. A run that recorded none is version 1, so nothing on disk was moved or rewritten.
- Mission Control shows current runs by default. The home page has a Current / Archive switch
  once an archived run exists, and an archived run says so on its page. Compare picks the
  benchmark version instead, and shows one version at a time.
- An archived run is never grouped with a current one, and a sweep never reuses its result.
- The class reference gliders are shown only against runs scored by the current rules, which
  is every run since version 2. They were measured under those rules.

`BENCHMARK_VERSION = 3` since 2026-12-22. An audit found that the design reference and the
validator's messages kept some agents from any valid design: one run made 42 simulator calls
and all of them failed. The reference now says which kind of ID each field takes, shows an
example file and lists the real limits. The validator reports every problem at once, in the
file's own terms, and warns about wings drawn upside down and ignored fields. Scoring, flight
physics and which designs are valid did not change, but the instructions did, so version 2
runs are in the archive.

`BENCHMARK_VERSION = 4` since 2026-12-22. The wind was too strong for these gliders. Once the
throw wears off they fly at 6 to 8 m/s, and in the 6.2 m/s headwind (seed 19) 13 of the 27
gliders tested landed behind the thrower.

- No mean wind is above 3 m/s, measured at 10 m. The limit is `MAX_MEAN_WIND_MPS` in
  `src/gliderbench/seeds.py`. Public seeds at or under it kept their speed. The 12 above it were
  slowed: the crosswinds to 2.6 to 3.0 m/s and the gusty seeds to 1.7 to 3.0 m/s. Headings,
  turbulence intensity and shear are unchanged.
- The private seed generator has the same limit, and a private seed file that exceeds it is refused.
- The practice profiles came down too: `crosswind` from 3.5 to 2.5 m/s, `gusty` from 5.5 to 2.7 m/s.
- The storm track and its practice profile are gone.
- The class references were measured again, so `SCORING_SINCE_VERSION` is 4: archived runs have no
  class reference. The older tables in this file are from the stronger winds.

## Parked

Revisit once the class leaderboards are live.

- Composites: carbon and glass cloth skins, carbon tow spar caps, Kevlar.
- The thermal track. The storm track was removed in benchmark version 4.
- Noisy sensors and the 5-flight mode.
- Public release paperwork: LICENSE, refreshed README results, private test seeds in
  the Docker deployment, a release tag.
