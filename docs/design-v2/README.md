# Design v2 · A box wing

[Open the example design.yaml](design.yaml). New runs use this format. The
[loader](../../src/soarsim/schema.py) also accepts legacy unversioned v1 files.
Use these commands from the repository root to inspect this design.

```bash
uv run soarsim validate docs/design-v2/design.yaml
uv run soarsim fly docs/design-v2/design.yaml --wind calm --out eval_out/box-wing
uv run gliderbench eval docs/design-v2/design.yaml --out eval_out/box-wing-score
```

The glider spans 1.20 m. The upper spar sits 180 mm above the lower one.
At the centreline, the lower spar is 240 mm forward of the upper spar. The
two spars converge in plan view at each tip, where a short vertical panel
joins them. A central mast connects the upper spar to the keel.

The numbers in the physics that have no source are listed in [assumptions.md](assumptions.md).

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
| `stock` | Named beam cross sections in any material of [materials.md](materials.md), with the existing boom shapes and wall rules. Circular width is outside diameter. The rectangular stock here is square. |
| `sections` | Named chord, spar fraction, absolute incidence and inline [airfoil](../../src/soarsim/schema.py) definition. Require positive chord, 0.08 < spar fraction < 0.75 and incidence from −30° to +30°. |
| `members` | Each references one stock and an ordered path of at least two point IDs. Consecutive points define straight beam segments, each at most 3 m long (a longer one needs another point). May be empty when a spar-less surface exists. |
| `joints` | Keyed by point ID. A `bonded` joint connects all incident segments there. A `seam`, if present, names two distinct surfaces ending there. |
| `surfaces` | Either a `spar` member or a spar-less `path` of at least two point IDs (exactly one of the two), a point-to-section `stations` map and construction details. Stations are keyed by point ID and exactly cover the spar or path, which passes each point once: one surface cannot be a closed loop. Each member carries at most one surface. A `path` surface must not share a name with a member. Optional `tabs`: fixed trim tabs, see "Ballast and trim tabs". |
| `bodies` | Optional. An ellipsoidal shell centres on a named point along a straight portion of its member. The long axis follows the member. This retains the current pod model. |
| `masses` | Optional. A positive, concentrated mass at a connected point. The ballast and shell in this example share a location and have separate masses. The lead must fit: see "Ballast and trim tabs". |
| `launch` | Existing speed and elevation fields. Apply the existing mass-dependent speed limit after assembly. |

A surface's `structure` also takes `covering` (default `film_light`) and `balsa_grade`
(`balsa_light`, `balsa` or `balsa_hard`, default `balsa`). Both apply to `balsa_rib` and `foam_core`
surfaces (a bare `foam_core` has no covering, and its grade is that of its sheeting) and are errors on a
`foamboard`, `printed_pla` or `plate` surface (see Build methods below). The ribs, strips, `foam_layers`
and printed shell fields have defaults, so on a method that does not read them they are ignored, with a
warning when they were changed.

### From points to surfaces

For each spar segment, project its ordered direction into the y–z plane
and normalize it to obtain the local span direction **s**. Reject zero
projected length on a surface. A longitudinal keel is fine as a bare member.
At an interior station use the normalized sum of the two adjacent unit
span directions. Reject a reversal that leaves the direction undefined.

Let **x** be the aft unit vector (+x). The upper-face direction at zero
incidence is **n** = **x** × **s**. Draw a wing or tailplane from left to right:
one drawn from right to left is upside down, which is valid, so `soarsim validate`
only warns about it. Both main spars run left to right so their upper faces point up. The two posts run in opposite directions so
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
| `balsa_rib` | `le_strip` and `te_strip`, centred on the leading and trailing edges. With `dbox_sheet_thickness_m`, also `dbox`, a closed single cell. Ribs and film carry no spanwise load. |
| `foamboard` | `sheet`, 5 mm per layer (10 mm for two, laminated full sheets) across the mean chord. An open section. |
| `printed_pla` | `shell`, a closed thin-walled airfoil shell. |
| `plate` | `sheet`, one layer of the plate's own material and thickness across the mean chord. An open section. |
| `foam_core` | `core`, the solid foam section from the airfoil outline, and with `core_sheeting_thickness_m` also `sheeting`, a closed balsa shell around it. |

Each layer adds to the section's EA, flap and chord bending stiffness and
torsion stiffness, using the mean of a segment's two end stations. All layers
share one strain field, so each carries stress in proportion to its modulus.
Each is checked against its own material's yield and shear strength, and the
segment fails at its most stressed layer. Open layers resist torsion as
b·t³/3. A closed shell, sheeting or D-box uses the Bredt thin-wall formula. Chordwise bending is
taken about the section's stiffness-weighted centroid, with ribs and covering
assumed to tie the layers into one section. Axial force and torque act at the
member line, so no shear-centre offset is modelled. A failure
event names the governing layer. **Only balsa sheeting is a structural skin.** A covering (film, tissue,
tape or paper) adds mass and nothing else, on every method: it has no layer, no stiffness and no strength.
This is a rule of the benchmark, not a measurement.

### Build methods

A surface is built by one of five methods: `balsa_rib`, `foamboard`, `printed_pla`, `plate` or `foam_core`.
`structure.method` names it. When omitted the surface uses the design's `construction`, which stays
required and is the default method. Everything that depends on how a surface is made follows its own
method: its mass and layers, its construction checks, the `covering` and `balsa_grade` rules (only a
`balsa_rib` or `foam_core` surface takes them, except that a `plate` takes neither) and the roughness factor on its
profile drag, which is applied strip by strip. All airfoil sections use one transition setting (`n_crit` 5.5 in the polar model), so a build
method's surface finish is represented only by its roughness factor. One glider can therefore mix methods, for example a
foamboard wing and a balsa_rib tail on a carbon boom. A run in a class limits the methods a glider may
use (see [Classes](#classes)), and the error names the surface that uses another.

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

A `foam_core` surface is a foam block hot-wire cut to the station airfoils, optionally sheeted in
balsa and covered. Its sections are ordinary airfoils, so the lift and drag come from the usual polar.

| Field | Meaning |
| --- | --- |
| `core_material` | Required. Only `xps` is accepted: the other foams (EPS, EPP, Depron) have no sourced modulus and strength. |
| `core_sheeting_thickness_m` | Optional, 0.0004 to 0.002 m. Balsa sheeting over the whole core, grain spanwise, of the surface's `balsa_grade`. `balsa_grade` is allowed only together with it. |
| `covering` | Optional, any covering. `None` is bare foam with no covering mass, unlike `balsa_rib`, where it defaults to film. |

The core fields are errors on any other method. A foam core may carry a `spar` member embedded in it
(the usual fit check applies) or be spar-less (`path`). Every station's maximum thickness must be at
least 0.004 m. There are no ribs and no leading or trailing edge strips. Roughness factor: 1.12, the
`foamboard` value, bare or skinned. **That factor is an assumption**, not a measurement.

Mass per segment is the mean of the two end stations times the segment length: the core is density ×
the solid section area, the sheeting balsa density × thickness × the full outline arc length, and the
covering twice its areal density × planform area. The core is not reduced for the volume of an
embedded spar. The `core` layer takes its area and second moments from the airfoil outline (polygon
formulas, about the section centroid) scaled by the mean chord, with a torsion constant
J = 4 I_flap I_chord / (I_flap + I_chord), which is exact for an ellipse and an approximation for any
other outline. The `sheeting` layer is a thin closed shell (Bredt) of the same outline. Local buckling of
the sheeting is not modelled, and neither is the bond between sheeting and core: they share one strain
field. The sheeting's flap inertia is taken about the chord line and does not include the shift for
camber. The trailing edge gap of a blunt section is not sheeted. Worked example:
[examples/foam_core_v2.yaml](../../examples/foam_core_v2.yaml).

A `balsa_rib` surface that has a `spar` member may add `dbox_sheet_thickness_m` (0.0006 to 0.003 m): a
sheeted D-box of the surface's `balsa_grade`, grain spanwise, on the upper and lower face from the
leading edge back to the spar line (`spar_x_frac` at each station), plus a shear web of the same
thickness at the spar, as tall as the section there. It is an error on a spar-less surface or any other
method, because the spar and its web close the box. The covering still wraps the whole surface. Mass
per segment is balsa density × thickness × (upper arc + lower arc ahead of the spar + the section
thickness at the spar). The `dbox` layer is a closed single cell (Bredt, area enclosed ahead of the
spar), with the flap inertia of the sheeting about the chord line plus the web's t h³ / 12. The leading
edge strip stays as it is. **Local buckling of the sheeting and web is not modelled**, and the web is
taken to be continuous between the ribs. Worked example:
[examples/dbox_v2.yaml](../../examples/dbox_v2.yaml).

### Ballast and trim tabs

**Ballast must fit.** A `masses` entry is solid lead, `mass_kg / 11340` m3, and every mass at one point
shares that point's space. The space at a point is:

1. A pod (`bodies`) with that point as its `center`: half its internal volume,
   `0.5 × 4/3 π (L/2 − w)(D/2 − w)²` with L, D, w the pod's length, maximum diameter and wall. Half is a
   rule of the benchmark: the member passes through the pod and the lead cannot fill its tapered ends.
2. Otherwise the members whose path contains the point. Each offers `min(0.10 m, its total length)` times
   the bore area of hollow stock, or half the cross-section area of solid stock (lead let into drilled holes
   or a slot). A member with no stock (a spar-less surface) offers nothing. The members add up.
3. A point with both a pod and members uses the larger of the two, not the sum.

If the lead exceeds the space, validation fails with an error naming the point, the lead volume in cm³, the
space in cm³ and where the space comes from. The strength lost to the holes is **not** modelled, and 0.10 m
and the half section of solid stock are assumptions.

**Trim tabs.** A tab is a fixed bend of the trailing edge, set at build time. `tabs` on a surface lists
`{between: [point, point], chord_frac, deflection_deg}`: the tab covers every segment of the surface's path
between the two points (either order, not necessarily adjacent), `chord_frac` is the tab chord over the local
chord (0.05 to 0.35), `deflection_deg` runs from −15 to 15. Tabs on one surface may not overlap. They work on
every build method and add no mass and no structure.

*Sign.* Positive deflection bends the trailing edge toward the lower face, the side opposite the surface's
upper normal, and adds lift toward the upper normal. A tailplane's upper normal is up, so
`deflection_deg: -5` is trailing edge up: less lift on the tail, a nose-up trim moment. A fin on a path that
runs upward has its upper normal toward −y (port, in the station frame), so `deflection_deg: 5` bends the
trailing edge to starboard, pushes the fin to port and yaws the nose to starboard. Negative reverses it.

*Aerodynamics.* Thin-airfoil theory for a plain flap (Glauert), with `cf` the chord fraction, `δ` the
deflection in radians, `θf = acos(2 cf − 1)` and an effectiveness `η = 0.8`:

- lift: each strip in the tabbed segment reads its polar at an angle of attack raised by
  `Δα = η δ (1 − (θf − sin θf) / π)`; the strip's zero-lift angle shifts by `−Δα`, so the wake coupling sees
  the tab's lift once. The geometric angle that fixes the force directions is unchanged.
- pitching moment about the quarter chord: `ΔCm = −η δ sin θf (1 − cos θf) / 2` (nose down for positive δ).
- profile drag: `ΔCd = 1.7 cf^1.38 sin²δ`.

Lift and moment fade out with the stall blend the strips already use, and the drag increment does not. The
effectiveness 0.8 is an assumption for low Reynolds number, and the drag correlation is a textbook one
quoted from memory, **not verified against its source**. The stability report reads tabs through the flight
model's lift and moment at three angles of attack, so it needs no change; it reports slopes, so a
tab moves the static margin only through the polars' nonlinearity (0.11 to 0.15 of a MAC for 5 degrees on the starter's
whole tailplane), not through the trim moment it adds.

### Materials and coverings

Stock, bodies and printed shells name a material from one table of eleven sourced rows, and a
`balsa_rib` or `foam_core` surface names its covering from a table of eight. Each covering is applied on both
sides, so its mass is twice the areal density times the surface area. `balsa_grade` sets the wood of
that surface's ribs and leading and trailing edge strips. All values are fixed nominal values.
[materials.md](materials.md) lists every value with its source, and the materials the roadmap
names that have no row, with the reason.

### Classes

A class is a rule set with its own leaderboard. A v2 run is in one of five classes, and
`soarsim validate` rejects a design that breaks the rules of the run's class. The table below is
generated from `CLASS_RULES` in [src/soarsim/classes.py](../../src/soarsim/classes.py), and a test
keeps the two equal, so a change to a rule is a change to that table.

| Class | Build methods | Member and body materials | Plate materials | Coverings | Balsa sheeting | Span, height and length | Carbon stock |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `open` | all | all | all | all | allowed | 10 m | no limit |
| `chuck` | `plate` | `balsa_light`, `balsa`, `balsa_hard`, `basswood`, `spruce` | `balsa_light`, `balsa`, `balsa_hard` | none | no `core_sheeting_thickness_m` | 0.6 m | 0 g |
| `built_up` | `balsa_rib` | `balsa_light`, `balsa`, `balsa_hard`, `basswood`, `spruce`, `bamboo`, `carbon` | none | `tissue`, `mylar_12`, `mylar_23`, `film_light`, `film_standard`, `paper`, `card`, `packing_tape` | allowed | 1.5 m | 20 g |
| `foamie` | `foamboard`, `plate`, `foam_core` | `balsa_light`, `balsa`, `balsa_hard`, `basswood`, `spruce`, `bamboo`, `carbon`, `xps`, `foamboard` | `xps`, `foamboard` | `packing_tape`, `mylar_12`, `mylar_23`, `film_light`, `film_standard`, `paper`, `card` | no `core_sheeting_thickness_m` | 0.8 m | 10 g |
| `printed` | `printed_pla` | `pla`, `lw_pla`, `carbon` | none | none | no `core_sheeting_thickness_m` | 1 m | 15 g |

- **No mixing.** The design's `construction` and every surface's method (`structure.method`, else
  `construction`) must be in the class's build methods. `construction` can only name `balsa_rib`,
  `foamboard` or `printed_pla`, so a `chuck` design sets `method: plate` on every surface and
  its `construction` is not checked. Lead `masses` are allowed in every class.
- **Materials.** `stock.material` of every member and `bodies.material` must be in the class's
  list. A `plate` surface's `plate_material` must be in its list. A surface's `covering`, when it
  names one, must be in the class's coverings. A class with no coverings rejects any `covering`.
  `foamie` rejects `core_sheeting_thickness_m`, the balsa sheeting of a `foam_core`.
- **Size.** The assembled airframe's span, height and length are each compared with the class's
  limit, and the error names the measured value, the limit and the class.
- **Carbon.** The carbon stock is the total mass of carbon in the glider: every member whose stock
  is `carbon` (cross-section area × path length × density) and every body made of carbon. Bond pads and
  glue are not counted, and the schema offers no carbon plate. The limit is compared with a tolerance
  of 1e-6 kg. `soarsim validate` prints the carbon stock and, when the class has a limit, the limit.
- **Open and no class.** A v2 design validated with no class, or in `open`, is held to the 10 m
  envelope and nothing else. The schema's own limits (pod length, rib spacing, plate thickness) still apply.
- **Legacy class names.** `balsa_rib`, `foamboard` and `printed_pla` were the classes of earlier
  runs. A v2 design validated under one keeps its one-method check and the 1.5 m envelope, and a v1
  design keeps all of its checks. A v1 design validated under one of the five class ids other than
  `open` is an error that says the class needs `schema_version: 2`. A new run takes the five class
  ids with a v2 design and the legacy ids with a v1 design.

Each class has a starter: `open` and `built_up` use the default starter, and `chuck`, `foamie` and
`printed` have [starter_chuck_v2.yaml](../../examples/starter_chuck_v2.yaml),
[starter_foamie_v2.yaml](../../examples/starter_foamie_v2.yaml) and
[starter_printed_v2.yaml](../../examples/starter_printed_v2.yaml).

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
  launch checks. The model also supports the other four build methods (see Build methods).

## What the simulation measures

[Assembly](../../src/soarsim/assembly.py) resolves spar stations and computes
distributed mass, CG and inertia. [The frame solver](../../src/soarsim/frame.py)
uses two 3D Euler–Bernoulli elements per segment with six degrees of freedom
per node. It accounts for axial, bending, torsional and shear loads. The 1g
bench check holds the node nearest the CG. In flight, inertial relief and
six rigid-motion constraints give the free frame a unique displacement.
The reference member never acts as a support.

Each incident end at a joint gets a modelled pad. Its gauge is the larger
stock dimension, or for a spar-less beam twice the section thickness. The three
numbers below are **rules of the benchmark**, not measurements. They have no
experimental adhesive calibration, and they are set in
[`frame.py`](../../src/soarsim/frame.py) under the names shown.

| Constant | Value | Rule |
| --- | --- | --- |
| `PAD_MASS_FACTOR` | 0.10 | A pad adds 10% of the mass of one gauge length of the incident section. |
| `PAD_COMPLIANCE_FACTOR` | 0.50 | A pad adds spring compliance equal to half a gauge length of the incident section, in each axial, shear, bending and torsional mode. |
| `PAD_STRENGTH_FACTOR` | 0.80 | A bond fails at 80% of the incident section's capacity under the same combination of loads. |

[A test](../../tests/test_stage5_docs.py) compares this table with the constants.
The material model uses G = E / 2.6 and polar area moment as the torsion
approximation. [Analytical tests](../../tests/test_design_v2.py) check the compliance
against beam solutions and check load redistribution after a break. Treat v2 scores as
simulation results. Real joint strength, local buckling and flexible aerodynamic
feedback need physical validation before drawing conclusions about a built glider.

[assumptions.md](assumptions.md) lists every number and modelling choice in the v2
physics that is not read from a cited source, with where it lives in the code.

The most overloaded segment or bond fails first. A failed bond frees all
incident ends. The simulation recomputes reachability, mass, CG, inertia
and active aerodynamic strips. It solves the remaining network on the next
load evaluation. If the reference member splits, the connected component
with the most surviving reference length remains. Losing the entire
reference member ends the flight.

[Aerodynamics](../../src/soarsim/aero.py) couples the ordered quarter-chord
edges of all panels through a linearized lifting-surface solve (Weissinger's
method). Each strip carries a horseshoe vortex: a bound segment along its
quarter-chord edge and two trailing legs along the body axis. Shared trailing
vortices cancel for equal circulation. The flow condition is met at the
three-quarter chord of each strip, where the whole horseshoe of every strip
acts. A strip's own section polar already contains the flow of a two-dimensional
bound vortex, so that value is taken out again and only the angle the finite
wing adds is applied. This lowers the lift slope of a low aspect ratio tail or
fin below the Prandtl lifting-line value. Induced drag is the lift tilted by
the downwash of the trailing wake alone at the quarter chord, so it is not
raised by the three-quarter-chord angle. The solver uses a finite vortex core
of 2% of local chord and caps the linear response gain at two near coincident
wakes. Section polars supply nonlinear lift, drag and pitching moment. This
remains an approximation at high incidence and in separated flow.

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
