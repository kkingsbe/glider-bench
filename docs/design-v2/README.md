# Design v2 · A box wing

[Open the example design.yaml](design.yaml). New runs use this format. The
[loader](../../src/soarsim/schema.py) also accepts legacy unversioned v1 files.
Use these commands from the repository root to inspect this design.

```bash
soarsim validate docs/design-v2/design.yaml
soarsim fly docs/design-v2/design.yaml --wind calm --out eval_out/box-wing
gliderbench eval docs/design-v2/design.yaml --out eval_out/box-wing-score
```

The glider spans 1.20 m. The upper spar sits 180 mm above the lower one.
At the centreline, the lower spar is 240 mm forward of the upper spar. The
two spars converge in plan view at each tip, where a short vertical panel
joins them. A central mast connects the upper spar to the keel.

The important design choice is to **locate the spar first**. A beam, an
airfoil section and a joint can refer to the same location. Moving that
point changes every part that uses it. The names carry no aerodynamic
meaning. There is no aircraft type, wing role or implicit mirror operation.

## Follow the right tip

1. `points_m.upper_right` fixes one position at `[0.30, 0.60, 0.18]`.
2. `upper_spar` ends there and `right_post` starts there. The post runs down
   to `lower_right`. Their material and cross section come from `stock`.
3. `joints.upper_right` bonds the incident beam segments. Its optional
   `seam` also requires the end chords of `upper_wing` and `right_panel`
   to coincide.
4. Both surfaces use the `corner` section there. The spar lies 30% of
   90 mm behind the leading edge, so the chord runs from x = 273 mm at
   the leading edge to x = 363 mm at the trailing edge. At zero incidence
   those positions agree even though the surfaces meet at a right angle.

Changing `sections.corner.chord_m` once changes both sides of all four
seams. To test a bare right strut, remove `right_panel` and the two
right-hand `seam` fields. Keep `right_post` and its bonds. The structural
loop remains, while the panel's ribs, covering and lifting area disappear.
The exposed post still contributes mass and drag.

## Field contract

Coordinates use the station frame in metres: x is measured aft from a
datum the designer picks (the nose in this example), +y is right and +z is
up. This is the same frame a v1 file declares with `frame: station`. A v2
file is always in it, so the `frame: station` key is optional. The loader
converts to the simulator's body axes (+x forward, +z down) once, and
`soarsim validate` reports positions back in the station frame.
Angles are degrees, mass is kg and speed is m/s.
Maps use unique, case-sensitive IDs. References resolve within the named
collection regardless of declaration order. Only `path` order is geometric.

| Field | Meaning |
| --- | --- |
| `schema_version`, `name`, `construction` | Required. Integer 2, a nonempty label and the construction class. This example covers `balsa_rib`. |
| `frame` | Optional. Only `station` is accepted. |
| `reference_member` | Required member ID, or spar-less surface ID, for connectivity checks and tracking the surviving airframe. It confers no special support or stiffness. |
| `points_m` | Named finite [x, y, z] positions in the station frame. A point alone contributes no material. |
| `stock` | Named beam cross sections using the existing boom materials, shapes and wall rules. Circular width is outside diameter. The rectangular stock here is square. |
| `sections` | Named chord, spar fraction, absolute incidence and inline [airfoil](../../src/soarsim/schema.py) definition. Require positive chord, 0.08 < spar fraction < 0.75 and incidence from −30° to +30°. |
| `members` | Each references one stock and an ordered path of at least two point IDs. Consecutive points define straight beam segments. May be empty when a spar-less surface exists. |
| `joints` | Keyed by point ID. A `bonded` joint connects all incident segments there. A `seam`, if present, names two distinct surfaces ending there. |
| `surfaces` | Either a `spar` member or a spar-less `path` of at least two point IDs (exactly one of the two), a point-to-section `stations` map and construction details. Stations exactly cover the spar or path. Each member carries at most one surface. A `path` surface must not share a name with a member. |
| `bodies` | Optional. An ellipsoidal shell centres on a named point along a straight portion of its member. The long axis follows the member. This retains the current pod model. |
| `masses` | Optional. A positive, concentrated mass at a connected point. The ballast and shell in this example share a location and have separate masses. |
| `launch` | Existing speed and elevation fields. Apply the existing mass-dependent speed limit after assembly. |

A surface's `structure` also takes `covering` (default `film_light`) and `balsa_grade`
(`balsa_light`, `balsa` or `balsa_hard`, default `balsa`). Both apply to `balsa_rib` surfaces only
and are errors on a `foamboard`, `printed_pla` or `plate` surface (see Build methods below).

### From points to surfaces

For each spar segment, project its ordered direction into the y–z plane
and normalize it to obtain the local span direction **s**. Reject zero
projected length on a surface. A longitudinal keel is fine as a bare member.
At an interior station use the normalized sum of the two adjacent unit
span directions. Reject a reversal that leaves the direction undefined.

Let **x** be the aft unit vector (+x). The upper-face direction at zero
incidence is **n** = **x** × **s**. Both main spars run left to right so
their upper faces point up. The two posts run in opposite directions so
their upper faces point outboard. This ordering matters for cambered
sections. Mission Control's model view draws arrows toward the upper face.

For station position **P**, chord length *c*, spar fraction *f* and
incidence *i*, resolve the chord as follows.

```text
forward along chord = −cos(i) x + sin(i) n
leading edge        = P + f c (forward along chord)
trailing edge       = P − (1 − f) c (forward along chord)
```

Interpolate leading and trailing edges between stations. Sweep and
dihedral follow from the resulting geometry. Twist is the change in
incidence between stations. These quantities have no second input fields.

### Spar-less surfaces and section layers

A solid balsa sheet, a foamboard plate or a printed shell has no spar. Give
the surface a `path` instead of a `spar`. The surface then acts as an
implicit member named after itself, with segments `segment:<surface>:<i>`.
Its structure is only the layers its construction provides. Joints, seams,
bodies, masses and `reference_member` treat it like any other member, and the
spar checks (size, fit inside the airfoil) are skipped.

Every beam section is a stack of layers, each with its own material:

| Construction | Layers beside the spar |
| --- | --- |
| `balsa_rib` | `le_strip` and `te_strip`, centred on the leading and trailing edges. Ribs and film carry no spanwise load. |
| `foamboard` | `sheet`, one 5 mm layer (7.5 mm for two) across the mean chord. An open section. |
| `printed_pla` | `shell`, a closed thin-walled airfoil shell. |
| `plate` | `sheet`, one layer of the plate's own material and thickness across the mean chord. An open section. |

Each layer adds to the section's EA, flap and chord bending stiffness and
torsion stiffness, using the mean of a segment's two end stations. All layers
share one strain field, so each carries stress in proportion to its modulus.
Each is checked against its own material's yield and shear strength, and the
segment fails at its most stressed layer. Open layers resist torsion as
b·t³/3. A closed shell uses the Bredt thin-wall formula. Chordwise bending is
taken about the section's stiffness-weighted centroid, with ribs and covering
assumed to tie the layers into one section. Axial force and torque act at the
member line, so no shear-centre offset is modelled. A failure
event names the governing layer. The stiffness a covering skin or D-box adds
is not modelled.

### Build methods

A surface is built by one of four methods: `balsa_rib`, `foamboard`, `printed_pla` or `plate`.
`structure.method` names it. When omitted the surface uses the design's `construction`, which stays
required and is the default method. Everything that depends on how a surface is made follows its own
method: its mass and layers, its construction checks, the `covering` and `balsa_grade` rules (only a
`balsa_rib` surface takes them, except that a `plate` takes neither) and the roughness factor on its
profile drag, which is applied strip by strip. One glider can therefore mix methods, for example a
foamboard wing and a balsa_rib tail on a carbon boom. When a run restricts the construction class,
every surface's method must equal that class, and the error names the surface that does not.

A `plate` surface is a flat or circular-arc cambered sheet of one material and constant thickness as
the whole surface: chuck glider wings and tails, extruded polystyrene sheet, paper-faced foamboard.

| Field | Meaning |
| --- | --- |
| `plate_material` | Required. `balsa_light`, `balsa`, `balsa_hard`, `basswood`, `xps` or `foamboard`. |
| `plate_thickness_m` | Required, 0.0008 to 0.012 m. `foamboard` is one sheet and must be 0.005. |
| `plate_camber_frac` | Maximum camber over chord, default 0, at most 0.08. |

Every station of a plate surface uses the airfoil `{name: plate}`, and no other surface may. The
thickness over chord at each station, `plate_thickness_m / chord_m`, must be 0.01 to 0.10. The
`plate_*` fields are errors on any other method, and a plate takes no `covering`. A plate may be
spar-less (`path`) or carry a `spar` member such as a taped-on carbon rod. The rod keeps its size
checks, and its fit inside the airfoil is not checked because the rod sits on the sheet.

The sheet's mass is density × thickness × planform area × (1 + 8/3 camber²), the arc-length factor of
a circular arc. It has one `sheet` layer from the mean of a segment's two stations, built like the
foamboard sheet. **Camber adds no structural depth**: a thin curved sheet flattens under load, so only
the sheet thickness counts. Local buckling is not modelled. The plate's lift, drag and moment come
from the polar in [plate-polar.md](plate-polar.md), which also records the assumptions in it and why
no KFm stepped section is offered. Two worked examples are
[examples/chuck_glider_v2.yaml](../../examples/chuck_glider_v2.yaml) and
[examples/foam_plate_v2.yaml](../../examples/foam_plate_v2.yaml).

### Materials and coverings

Stock, bodies and printed shells name a material from one table of eleven sourced rows, and a
`balsa_rib` surface names its covering from a table of eight. Each covering is applied on both
sides, so its mass is twice the areal density times the surface area. `balsa_grade` sets the wood of
that surface's ribs and leading and trailing edge strips. All values are fixed nominal values.
[materials.md](materials.md) lists every value with its source, and the materials the roadmap
names that have no row, with the reason.

### Validation and scoring boundaries

- Reject duplicate YAML keys, unknown fields, unresolved references,
  nonfinite numbers, zero-length segments and duplicate beam segments.
  Preserve the v1 parser for unversioned files and reject unknown versions.
- Every shared point and every bend in a member needs a joint. A straight
  subdivision within one member, such as `trim`, stays continuous.
  Crossing paths or coincident coordinates alone create no bond.
- Check reachability from the reference member. Cycles are legal.
  This fixture has 9 points, 10 segments and 2 independent cycles. With
  either tip post removed, the remainder still connects through the mast.
- Check both endpoints of every declared seam in 3D within 0.1 mm.
  Reject incident panels leaving in the same projected direction.
  This tests chord alignment. Skin offset, corner mitres and
  adhesive geometry still need a manufacturing model.
- Count beam mass and stiffness once, even when a surface uses that beam.
  A balsa surface adds ribs, leading and trailing strips and covering.
  Retain the existing strip defaults, spar clearance, rib, envelope and
  launch checks. The model also supports foamboard and printed PLA.

## What the simulation measures

[Assembly](../../src/soarsim/assembly.py) resolves spar stations and computes
distributed mass, CG and inertia. [The frame solver](../../src/soarsim/frame.py)
uses two 3D Euler–Bernoulli elements per segment with six degrees of freedom
per node. It accounts for axial, bending, torsional and shear loads. The 1g
bench check holds the node nearest the CG. In flight, inertial relief and
six rigid-motion constraints give the free frame a unique displacement.
The reference member never acts as a support.

Each incident end at a joint gets a modelled pad. Its gauge is the larger
stock dimension, or for a spar-less beam twice the section thickness. It adds 10% of the mass of one gauge length of section and
spring compliance equivalent to half a gauge length in each axial, shear,
bending and torsional mode. Its failure load is 80% of the incident stock
capacity under the same combination of loads. The material model uses
G = E / 2.6 and polar area moment as the torsion approximation.
[Analytical tests](../../tests/test_design_v2.py) check the compliance against
beam solutions and check load redistribution after a break.

These pad ratios are **provisional benchmark assumptions**. They have no
experimental adhesive calibration. Treat v2 scores as simulation results.
Real joint strength, local buckling and flexible aerodynamic feedback need
physical validation before drawing conclusions about a built glider.

The most overloaded segment or bond fails first. A failed bond frees all
incident ends. The simulation recomputes reachability, mass, CG, inertia
and active aerodynamic strips. It solves the remaining network on the next
load evaluation. If the reference member splits, the connected component
with the most surviving reference length remains. Losing the entire
reference member ends the flight.

[Aerodynamics](../../src/soarsim/aero.py) couples the ordered quarter-chord
edges of all panels through a linearized lifting-line solve. Shared trailing
vortices cancel for equal circulation. The solver uses a finite vortex
core of 2% of local chord and caps the linear response gain at two near
coincident wakes. Section polars supply nonlinear lift, drag and pitching
moment. This remains an approximation at high incidence and in separated flow.

## Agent delivery requirements for v2

The [delivery guarantee](../../README.md#design-schema-and-starting-design)
applies to both formats. Use the following checks when changing the schema.

1. Select the design version before provisioning. Generate the reference from
   the same models used by the selected loader and validator. A v2 run must
   describe `schema_version: 2` and use a v2 starter when one is requested.
   Preserve the unversioned v1 reference for v1 runs.
2. Cover every field and nested type, required and optional keys, defaults,
   units, bounds, enums, ID namespaces and reference targets. Include rules
   for path order, incidence, station coverage, joints, seam tolerances,
   connectivity, materials, construction classes and launch limits. State
   the run's construction restriction separately.
3. Include the full reference once in the first model request for both
   starting conditions. Write identical text to `DESIGN_SCHEMA.md`. A default
   `read_file` must return all of it, including the middle, as the schema
   grows. Preserve explicit line ranges and normal limits for other content.
   No tool call or flight credit is needed to obtain the schema.
4. Keep the box wing as a validator fixture. A blank run receives no example
   airframe, starter file, suggested layout or evaluation data.
5. Include the selected version and reference in the prompt fingerprint
   used for sweep resume. Reject stale references. Test field coverage
   against the selected models and compare the first request, workspace
   copy and tool result with the generated text for both starting conditions,
   including a document larger than both tool limits.
