"""Human-readable schema reference generated from the Pydantic design models.

The harness writes this document into every agent workspace so that a design can be built
from scratch without copying a pre-tuned example glider.
"""

from __future__ import annotations

import json
from functools import cache
from typing import Any

from . import materials as mat
from . import schema as schema_models
from .assembly import MAX_SEGMENT_M, MIN_SEGMENT_M
from .classes import CLASS_RULES
from .schema import (
    CORE_SHEETING_THICKNESS_RANGE_M, DBOX_SHEET_THICKNESS_RANGE_M, DEFAULT_DESIGN_VERSION,
    FOAMBOARD_PLATE_THICKNESS_M, PLATE_CAMBER_MAX, PLATE_RATIO_RANGE, PLATE_THICKNESS_RANGE_M,
    STATION_FRAME, TAB_CHORD_FRAC_RANGE, TAB_DEFLECTION_MAX_DEG, GliderDesign, GliderDesignV2,
)

_MODEL_ORDER = (
    "GliderDesign",
    "BoomSpec",
    "LiftingSurfaceSpec",
    "SectionSpec",
    "StructureSpec",
    "AirfoilSpec",
    "PodSpec",
    "BallastSpec",
    "LaunchSpec",
)

_SEMANTIC_RULES = f"""\
## Assembly and validation rules

### Placement

- Start the file with `frame: station`. Coordinates are `[x, y, z]` in metres: x is measured
  **aft** from a datum you choose (putting the nose at x = 0 is usual), y is to the right and
  z is up. The nose is the end of the airframe with the smallest x and the tail is the end
  with the largest x. The glider is thrown nose first. Names do not set orientation.
- Boom and surface names must be unique across both lists. A boom's `start` and `end` can be
  given in either order.
- Mark at most one boom `is_primary: true`. It must have no parent. Otherwise the first
  parentless boom is primary. Every component must physically connect back to it.
  Secondary booms and surfaces can attach to booms or surfaces. A secondary boom with
  no parent must touch another boom. Pods and ballast attach only to booms.
- A surface's `root_le` sets the absolute root leading edge. The chord runs aft from it, so
  the root trailing edge is at `root_le` x + `chord_m` (at zero incidence). If `root_le` is
  omitted, `parent_station` places it along the parent boom from start to end (default 0.5)
  or along the parent surface's leading edge from root to tip by distance (default 1). An
  explicit root still has to meet the parent boom or the selected parent surface chord.
- Set root `length_m` to 0. Each later section has positive length and sets sweep and
  dihedral for the panel **ending** there. A dihedral of 0° extends right and +90° goes
  up (+z). Positive sweep moves the next leading edge aft (+x). `single` builds one side.
  `mirrored` reflects across y=0 and requires root y >= 0. Each station's angle is
  `incidence_deg + twist_deg`, positive leading edge up.
- Measure `position_frac` from boom start to end. Ballast requires exactly one of
  `position_frac` or `x_m` within the boom's x range. Pod length must be at least
  1.5 times its maximum diameter, with wall >= {mat.MIN_POD_WALL_M:g} m and < 45% of diameter.

### Airfoils

- Supply exactly one source per section. Use `naca4` as a quoted four-digit string,
  both `cst_upper` and `cst_lower` with at least two coefficients each (and optional
  `te_thickness_frac`), or at least 16 `coordinates` in Selig order from trailing edge
  to leading edge and back.
- The NACA digits are camber in percent of chord, camber position in tenths of chord and
  thickness in percent (two digits). A cambered section needs a position digit that is not 0:
  `"4012"` is read as a symmetric section.
- CST weights are signed heights, y/c = sqrt(x) * (1 - x) * sum(w_i * Bernstein_i(x)), so the
  lower weights are **negative** for a face below the chord line. A symmetric section 12% thick
  is `cst_upper: [0.156, 0.156]` with `cst_lower: [-0.156, -0.156]`. `te_thickness_frac` opens the
  trailing edge of a CST section and is ignored for the other two sources.
- Use smooth, non-intersecting contours with monotone x on each side, trailing-edge
  gap <= 2.5% of chord and maximum thickness 3–25% of chord. Between 4% and 98% of the chord,
  on a grid of 1% steps, each face may turn at most 12° at one step and 90° in total, with at
  most 5 reversals of curvature.
- The polar model (NeuralFoil) must be confident in the section, >= 0.75. That excludes some
  sections the limits above allow, mostly thin or strongly cambered ones. Of the symmetric
  NACA sections `0005` to `0025` pass and `0003` and `0004` fail. With the camber at 40% of
  the chord, the thickness that passes is 4 to 25% at 2% camber, 5 to 25% at 4%, 7 to 25% at
  6% and 13 to 24% at 9%.

### Construction and launch

- Boom length must exceed 0.0001 m. Minimum width and height are {mat.MIN_BOOM_DIM_M:g} m for booms
  and {mat.MIN_SPAR_DIM_M:g} m for spars. Height defaults to width and must equal it for circles.
  Hollow shapes require a wall >= {mat.MIN_WALL_THICKNESS_M:g} m and < half the smaller dimension.
- Every surface requires `structure.spar_width_m` in every construction class. At every
  section, width must be <= 40% of chord. Height must fit the airfoil at `spar_x_frac`
  (fraction of chord aft of the leading edge), leaving {mat.SKIN_CLEARANCE_M:g} m clearance on each side.
- `balsa_rib` requires ribs >= {mat.MIN_RIB_THICKNESS_M:g} m thick, spacing {mat.MIN_RIB_SPACING_M:g}–{mat.MAX_RIB_SPACING_M:g} m and all leading
  and trailing edge strip dimensions >= {mat.MIN_LE_TE_DIM_M:g} m.
- `foamboard` uses `foam_layers` instead of ribs. Each section's maximum thickness
  must accommodate a {mat.FOAMBOARD_SHEET_THICKNESS_M:g} m sheet (0.0001 m tolerance).
- `printed_pla` requires shell walls {mat.MIN_PRINT_WALL_M:g}–{mat.MAX_PRINT_WALL_M:g} m thick and ribs at least
  {mat.CONSTRUCTION_PROFILES["printed_pla"].min_rib_thickness_m:g} m thick.
- Maximum length is {mat.MAX_LENGTH_M:g} m. Span and height are each limited to {mat.MAX_SPAN_M:g} m. For a surface
  side spanning at least 0.15 m, 1g self-weight tip droop must be <= 50% of its span.
- Launch speed in m/s must be <= `sqrt(2 * {mat.THROW_ENERGY_J:g} / ({mat.ARM_EFFECTIVE_MASS_KG:g} + mass_kg))` using total glider mass.

Run `soarsim validate design.yaml` to check the assembled design after editing. Besides
the checks above it reports, in the same station frame: where the nose, tail and each surface
sit, the CG as a percentage of the main wing's mean aerodynamic chord (MAC), the neutral
point, the pitch static margin and the yaw stability derivative.
"""


_OTHER_SPANS = [r.max_span_m for name, r in CLASS_RULES.items() if name != "open"]
_V2_ORDER = ("GliderDesignV2", "StockSpec", "MemberSpec", "StationSpec", "GraphAirfoil", "PlateAirfoil",
             "JointSpec", "SurfaceSpec", "PanelStructure", "BodySpec", "PointMassSpec", "GraphLaunch")

# Shown to every agent, so it teaches the syntax and not a design: it flies about 4 m, where the starter flies 25 m.
EXAMPLE_V2 = """\
schema_version: 2
frame: station
name: syntax_example
construction: balsa_rib          # default build method, here for `wing`
reference_member: backbone       # a member ID

points_m:                        # point ID: [x aft, y right, z up]
  front: [0, 0, 0]
  middle: [0.15, 0, 0]
  back: [0.40, 0, 0]
  wing_left: [0.15, -0.15, 0]
  wing_right: [0.15, 0.15, 0]
  tail_left: [0.40, -0.06, 0]
  tail_right: [0.40, 0.06, 0]

stock:                           # stock ID: a cross section
  thick_stick: {material: balsa, shape: solid_rect, width_m: 0.015, height_m: 0.015}
  thin_stick: {material: spruce, shape: solid_rect, width_m: 0.004, height_m: 0.004}

members:                         # member ID: a stock ID and the point IDs it runs through
  backbone: {stock: thick_stick, path: [front, middle, back]}
  wing_spar: {stock: thin_stick, path: [wing_left, middle, wing_right]}   # left to right

joints:                          # POINT ID where members or surfaces meet or bend
  middle: {kind: bonded}
  back: {kind: bonded}

sections:                        # section ID: a chord and its airfoil
  wing_section: {chord_m: 0.12, spar_x_frac: 0.35, incidence_deg: 0, airfoil: {naca4: "0018"}}
  tail_section: {chord_m: 0.05, spar_x_frac: 0.5, incidence_deg: 0, airfoil: {name: plate}}

surfaces:                        # surface ID
  wing:
    spar: wing_spar              # a member ID. Its path has three points, so three stations
    stations:                    # point ID: section ID
      wing_left: wing_section
      middle: wing_section
      wing_right: wing_section
    structure: {rib_spacing_m: 0.05, covering: tissue}
  tail:
    path: [tail_left, back, tail_right]   # no spar: the sheet is its own member
    stations: {tail_left: tail_section, back: tail_section, tail_right: tail_section}
    structure: {method: plate, plate_material: balsa, plate_thickness_m: 0.0015}

masses:                          # mass ID
  lump: {at: front, material: lead, mass_kg: 0.01}

launch: {elevation_deg: 0, speed_mps: 4}
"""

_V2_INTRO = f"""\
## How a design fits together

Everything you define has an ID, and fields refer to each other by ID. Each kind of ID has its own map:

| Map | Its keys are | Referred to by |
| :--- | :--- | :--- |
| `points_m` | point IDs | `path`, the keys of `stations`, the keys of `joints`, `between`, `center`, `at` |
| `stock` | stock IDs | a member's `stock` |
| `sections` | section IDs | the values of `stations` |
| `members` | member IDs | a surface's `spar`, `reference_member`, a body's `member` |
| `surfaces` | surface IDs | `seam`, and wherever a member ID is asked for if the surface has a `path` |
| `joints` | **point IDs** | nothing, a joint is the bond at that point |

- `stations` is a map from **point ID to section ID**, with one entry for every point on the surface's path.
- **Draw every wing and tailplane from left to right**, from negative y to positive y. The direction of the path
  decides which face is the upper one. A surface drawn from right to left is upside down: its camber and its
  positive incidence push it down. That is valid, so `soarsim validate` gives a warning and not an error. When you
  draw a wing as two halves, both halves run left to right: left tip to centre, then centre to right tip.
- Nothing is mirrored. Write out both sides.

This file validates and shows the syntax. It is a poor glider on purpose (it lands after about 4 m) and it is
not a starting point. Your run's class may not allow its build methods or materials.

```yaml
{EXAMPLE_V2}```

"""

_V2_RULES = f"""\
## Geometry and assembly

- The top level is a YAML mapping. Use unique, nonempty case-sensitive string IDs
  without whitespace. Quote IDs that YAML interprets as numbers or booleans.
  Resolve references within each named map. Declaration order is irrelevant.
  All numbers must be finite. Use metres, kilograms, degrees and m/s.
- `points_m` holds [x, y, z] in the station frame: x is measured aft from a datum
  you choose, so the nose is at the smallest x and the tail at the largest. +y is
  right and +z is up. `frame: station` is optional and the only frame accepted.
  Each member names one `stock` ID and a `path` of point IDs. Each consecutive pair
  defines a straight segment longer than {MIN_SEGMENT_M:g} m and at most {MAX_SEGMENT_M:g} m long. Split a longer
  one with another point, which needs no joint on a straight line. Never duplicate segments.
- All members must connect to `reference_member`. Cycles are allowed. Use a joint
  keyed by point ID wherever members share a point or a member bends. Straight
  subdivisions may omit the joint. Each joint bonds at least two incident segments.
  Crossings and coincident coordinates alone create no connection.
- The reference member identifies the surviving airframe after failure. It adds
  no support. A failed bond separates the incident ends. The solver redistributes
  loads along surviving paths. Bond mass and compliance scale with incident stock.
- Each surface uses one member ID as its `spar`. A member carries at most one
  surface. Its spar is counted once. Uncovered members also contribute drag.
  In `stations`, map every point ID on the spar's path to a `sections` ID.
  There is no implicit mirroring. Supply every segment explicitly.
- A surface's path passes each point once, so one surface cannot be a closed loop.
  Build a ring or a box from two or more surfaces that meet at bonded joints.
- A surface may instead give a `path` of at least two point IDs and no `spar`.
  Give exactly one of the two. A spar-less surface is its own member, named by
  the surface ID, which must not equal a `members` ID. Its structure is only its
  own sheet, shell or strips. It needs no stock, and the spar size and spar
  fit checks do not apply. `reference_member`, a joint, a seam, a body's `member`
  and a mass may name it or its points. `members` may be empty if at least one
  surface has a `path`. Its stations must cover `path` exactly.
- Every load-carrying layer of a surface is checked for stress, not only the
  spar: the `balsa_rib` leading and trailing edge strips and D-box, the `foamboard` sheet,
  the `printed_pla` shell and the `foam_core` core and sheeting. All layers of a segment share its curvature, so
  each carries stress in proportion to its stiffness and fails at its own
  material's strength. Ribs carry no spanwise load, and neither does any covering (film,
  tissue, tape or paper): by rule only balsa sheeting is a structural skin. A
  segment breaks when its most stressed layer does.
- Span follows path order projected into y-z (minimum projection 0.00001 m).
  Normalize each projected direction. At a bend normalize the sum of both adjacent
  unit directions. Reversals and folded panels are invalid. The local upper normal
  is +x cross span, so a spar path running left to right (toward +y) has its upper
  face toward +z, and one running right to left has it toward -z, upside down.
  Positive incidence tilts the leading edge toward this normal.
  With f = `spar_x_frac`, c = `chord_m`, i = `incidence_deg`, point P and forward = -x,
  use `d = cos(i) * forward + sin(i) * normal`. The leading edge is P + f*c*d
  and the trailing edge is P - (1-f)*c*d, so at zero incidence the chord runs
  aft (+x) from the leading edge. Edges interpolate between stations.
- An optional `seam` names two distinct surface IDs ending at the joint. Both
  leading and trailing endpoints must match within 0.0001 m. The two panels
  must leave the joint in distinct projected directions.
- A body names a member ID and a center point on a straight portion of that member.
  Its long axis follows the member. Length must be at least 1.5 times diameter
  and wall thickness below 45% of diameter. A mass attaches via `at` to a point
  on a member. Each mass and each shell contributes separately.
- Ballast must fit. Lead takes `mass_kg / {mat.BALLAST_DENSITY_KG_M3:g}` m3, and all masses at one point share
  that point's space. A pod centred on the point offers half its internal volume,
  `0.5 * 4/3 * pi * (L/2 - w) * (D/2 - w)^2` (a rule of this design space: the member passes through and the
  tapered ends cannot be filled). Otherwise the members through the point offer, each, the bore area of
  hollow stock or half the cross section of solid stock (lead let into drilled holes or a slot), times
  `min({mat.BALLAST_MEMBER_LENGTH_M:g} m, the member's total length)`; the members add up. A spar-less
  surface has no stock and offers nothing. A point with a pod and members offers the larger of the two. Too
  much lead is an error naming the point, the lead volume, the space and where it comes from. The
  strength lost to the holes is not modelled.
- A surface may carry fixed trim tabs, `tabs: [{{between: [point, point], chord_frac, deflection_deg}}]`:
  a bend of the trailing edge, set at build time, over every segment of the surface's path between the
  two points (any order; they need not be adjacent). Tabs on one surface must not overlap. `chord_frac` is
  the tab chord over the local chord, {TAB_CHORD_FRAC_RANGE[0]:g} to {TAB_CHORD_FRAC_RANGE[1]:g}.
  `deflection_deg` is -{TAB_DEFLECTION_MAX_DEG:g} to {TAB_DEFLECTION_MAX_DEG:g}. Positive bends the trailing edge
  toward the lower face (opposite the surface's upper normal), which adds lift toward the upper normal.
  Tailplane example: its upper normal is up, so `deflection_deg: -5` is trailing edge up, less lift on
  the tail, nose-up trim. Fin example: a fin on a path running upward has its upper normal toward -y
  (port, in the station frame), so `deflection_deg: 5` bends the trailing edge to starboard, pushes the
  fin to port and yaws the nose to starboard. Tabs work on every build method and add no mass and no
  structure. The aerodynamics is thin-airfoil plain-flap theory (Glauert) with a flap effectiveness of
  0.8, an assumption for low Reynolds number: the section is read at an angle of attack raised by
  `0.8 * delta * (1 - (theta_f - sin theta_f) / pi)`, its pitching moment about the quarter chord
  changes by `-0.8 * delta * sin theta_f * (1 - cos theta_f) / 2` and its profile drag rises by
  `1.7 * cf^1.38 * sin(delta)^2` (a textbook correlation quoted from memory, not verified against
  its source), with `cf` the chord fraction, `delta` the deflection in radians and
  `theta_f = acos(2 cf - 1)`. The lift and moment fade out as the strip stalls, the drag does not.

### Construction and launch

- Stock height defaults to width. For circles both equal outside diameter.
  Hollow stock requires a wall thinner than half the smaller dimension.
  Omit the wall for solid stock. Minimum width and height are {mat.MIN_BOOM_DIM_M:g} m for
  bare members and {mat.MIN_SPAR_DIM_M:g} m for spars.
- At each station spar width must be <= 40% of chord. Height must fit the
  airfoil at `spar_x_frac` with {mat.SKIN_CLEARANCE_M:g} m clearance per side.
- `balsa_rib` uses ribs >= {mat.MIN_RIB_THICKNESS_M:g} m thick, spacing {mat.MIN_RIB_SPACING_M:g}–{mat.MAX_RIB_SPACING_M:g} m and
  leading and trailing edge strips with every dimension >= {mat.MIN_LE_TE_DIM_M:g} m.
- `foamboard` uses `foam_layers` instead of ribs. Two layers are two full sheets laminated: twice
  the mass and twice the thickness. Each section must accommodate {mat.FOAMBOARD_SHEET_THICKNESS_M:g} m
  per layer at maximum thickness (0.0001 m tolerance).
- `printed_pla` uses shell walls {mat.MIN_PRINT_WALL_M:g}–{mat.MAX_PRINT_WALL_M:g} m thick, ribs at least
  {mat.CONSTRUCTION_PROFILES["printed_pla"].min_rib_thickness_m:g} m thick and spacing >= {mat.MIN_RIB_SPACING_M:g} m.
- A construction field that belongs to another method is either an error or, where it has a default (ribs, strips,
  `foam_layers`, the printed shell), ignored with a warning. The table of `PanelStructure` says which method reads
  each field.
- Each surface is built by one method: `balsa_rib`, `foamboard`, `printed_pla`, `plate` or `foam_core`. Set it
  with `structure.method`. When omitted the surface uses the design's `construction`, which stays
  required and is the default. The method decides the surface's mass and layers, its construction
  checks above, whether `covering` and `balsa_grade` apply (`balsa_rib` and `foam_core` only) and its profile-drag
  roughness factor, the only way surface finish enters the aerodynamics (every airfoil section uses one
  transition setting). One glider may mix methods, for example a `foamboard` wing and a `balsa_rib`
  tail on a carbon boom. The run's class limits the methods a glider may use, and may forbid
  mixing: its rules are in `README.md` and the task prompt.
- A `plate` surface is a flat or circular-arc cambered sheet of one material and constant thickness,
  as the whole surface. It needs `plate_material` (`balsa_light`, `balsa`, `balsa_hard`, `basswood`,
  `xps` or `foamboard`) and `plate_thickness_m` ({PLATE_THICKNESS_RANGE_M[0]:g} to
  {PLATE_THICKNESS_RANGE_M[1]:g} m, and exactly {FOAMBOARD_PLATE_THICKNESS_M:g} m for `foamboard`).
  `plate_camber_frac` is the maximum camber over chord (default 0, at most {PLATE_CAMBER_MAX:g}).
  Every station of a plate surface uses the airfoil `{{name: plate}}` (nothing else is allowed there,
  and no other surface may use it), and `plate_thickness_m` over the station's `chord_m` must be
  {PLATE_RATIO_RANGE[0]:g} to {PLATE_RATIO_RANGE[1]:g}. The `plate_*` fields are errors on any other
  method, and a plate takes no `covering` or `balsa_grade`. A plate may be spar-less (`path`) or carry
  a `spar` member such as a taped-on rod: the rod keeps its size checks, and the fit check is skipped
  because it sits on the sheet.
- Plate mass is density x thickness x planform area x (1 + 8/3 camber^2), with no ribs, strips or
  covering. Its one `sheet` layer counts only the sheet thickness: camber adds no structural depth
  because a thin curved sheet flattens under load. Local buckling is not modelled. Plate lift and
  drag come from Balla and Vad (2022) for alpha 0 to 8 degrees, camber 0 to 8 %, Re 4e4 to 1.4e5 and
  3 % thickness. Outside that the thickness drag factor, the pitching moment, the behaviour below zero
  angle and the post-stall behaviour are assumptions.
- A `foam_core` surface is a foam block hot-wire cut to the station airfoils (ordinary airfoils, so
  the usual polar). `core_material` is required and only `xps` is accepted, because the other foams
  have no sourced properties. `core_sheeting_thickness_m` ({CORE_SHEETING_THICKNESS_RANGE_M[0]:g} to
  {CORE_SHEETING_THICKNESS_RANGE_M[1]:g} m) adds balsa sheeting of the surface's `balsa_grade`
  (allowed only together with the sheeting) around the whole core. `covering` is optional and means
  bare foam when omitted. The core fields are errors on any other method. It may carry a `spar` member
  embedded in it (the fit check applies) or be spar-less. Every station must be at least
  {mat.FOAM_CORE_MIN_THICKNESS_M:g} m thick. Mass: core density x section area, sheeting density x thickness x
  outline arc, covering twice its areal density x planform area, no ribs or strips. The roughness factor
  is {mat.CONSTRUCTION_PROFILES["foam_core"].roughness_cd_factor:g}, an assumption equal to `foamboard`'s.
  The `core` layer is the solid section from the airfoil outline, with torsion constant
  4 I_flap I_chord / (I_flap + I_chord), an approximation. The `sheeting` layer is a closed thin
  shell. Local buckling is not modelled.
- `dbox_sheet_thickness_m` ({DBOX_SHEET_THICKNESS_RANGE_M[0]:g} to {DBOX_SHEET_THICKNESS_RANGE_M[1]:g} m)
  adds a sheeted D-box to a `balsa_rib` surface that has a `spar` member (an error otherwise): balsa
  sheeting of the surface's `balsa_grade` on the upper and lower face from the leading edge back to the
  spar line, plus a shear web of the same thickness at the spar, as tall as the section there. It is
  one closed cell (`dbox` layer) that adds bending and torsional stiffness and is strength checked.
  The covering still wraps the whole surface. Local buckling of the sheeting is not modelled.
- Length, span and height are each limited by the run's class, {min(_OTHER_SPANS):g} m to {max(_OTHER_SPANS):g} m for the four
  classes other than Open and {CLASS_RULES["open"].max_span_m:g} m for Open. The class rules in `README.md` and the task
  prompt give the exact limits, and `soarsim validate` reports a size error naming the class. For the static 1g check
  the node nearest the CG is held fixed. At distances >= 0.15 m vertical
  deflection must be <= 50% of that distance.
- Launch speed must be <= `sqrt(2 * {mat.THROW_ENERGY_J:g} / ({mat.ARM_EFFECTIVE_MASS_KG:g} + mass_kg))` using total glider mass.

""" + _SEMANTIC_RULES[_SEMANTIC_RULES.index("### Airfoils"):_SEMANTIC_RULES.index("### Construction")] + (
    "Run `soarsim validate design.yaml` after editing. It lists every problem it can find at once: first wrong or\n"
    "missing fields, then broken references, then the checks on the assembled glider. It also reports, in the\n"
    "same station frame: where the nose, the tail and each surface sit, the CG as a percentage of\n"
    "the main wing's mean aerodynamic chord (MAC), the neutral point, the pitch static margin\n"
    "(positive is stable) and the yaw stability derivative `Cn_beta` (positive is stable). The main wing is\n"
    "the largest mostly horizontal surface and any that continue its span from an end, so a wing drawn as two\n"
    "surfaces counts whole. `Cn_beta` is per radian, on the area and span of that wing. `Trim` is the\n"
    "angle of attack at which the pitching moment is zero at the launch speed, and the lift there as a\n"
    "multiple of the weight. Above 1 the flight path curves up after release, below 1 it curves down."
)


def _v2_materials_text() -> str:
    return "\n".join([
        "", "", "## Materials and coverings", "",
        "`stock.material` and `bodies.material` take any name in the first table. `shell_material`",
        "takes only `pla` or `lw_pla`. Each value is a fixed nominal value, and the failure stress is",
        "the strength named in its basis.", "",
        mat.stock_table_markdown(), "",
        "A `balsa_rib` surface is covered on both sides, and a `foam_core` surface may be. `structure.covering` names the covering, and",
        "when omitted it is `film_light`. `structure.balsa_grade` (`balsa_light`, `balsa` or",
        "`balsa_hard`, default `balsa`) sets the wood of that surface's ribs and leading and trailing",
        "edge strips, for both mass and stiffness and strength (on a `foam_core`, of its sheeting). `covering`",
        "and a non-default `balsa_grade` are errors on a `foamboard`, `printed_pla` or `plate` surface. A",
        "`foam_core` has no covering unless it names one. Covering mass is twice the areal density below",
        "times the surface area. A covering adds mass only, by rule: balsa sheeting is the only skin that",
        "carries load.", "",
        mat.covering_table_markdown(), ""])


def _type_text(node: dict[str, Any], defs: dict[str, Any]) -> str:
    if "x-type" in node:
        return node["x-type"]  # which kind of ID, where JSON Schema only says "string"
    if "$ref" in node:
        return str(node["$ref"]).rsplit("/", 1)[-1]
    if "anyOf" in node or "oneOf" in node:
        parts = [_type_text(child, defs) for child in node.get("anyOf") or node["oneOf"]]
        return " | ".join(dict.fromkeys(parts))
    if "enum" in node:
        return " | ".join(_literal(v) for v in node["enum"])
    if "const" in node:
        return _literal(node["const"])
    kind = node.get("type")
    if kind == "array":
        prefix = node.get("prefixItems")
        if prefix:
            items = ", ".join(_type_text(child, defs) for child in prefix)
            return f"[{items}]"
        items = _type_text(node.get("items") or {}, defs) if node.get("items") else "any"
        return f"list of {items}"
    if kind == "object":
        if isinstance(node.get("additionalProperties"), dict):
            return "map to " + _type_text(node["additionalProperties"], defs)
        return "object"
    if kind == "null":
        return "null"
    if kind:
        return str(kind)
    return "any"


def _literal(value: Any) -> str:
    if isinstance(value, str):
        return f"`{value}`"
    if isinstance(value, bool):
        return "`true`" if value else "`false`"
    if value is None:
        return "`null`"
    return f"`{json.dumps(value)}`"


def _constraint_text(node: dict[str, Any]) -> list[str]:
    """Constraints attached directly to a property, including non-null anyOf branches."""
    parts: list[str] = []
    branches = [node]
    if "anyOf" in node:
        branches.extend(child for child in node["anyOf"] if child.get("type") != "null")
    seen: set[str] = set()
    for branch in branches:
        for key, label in (
            ("minimum", ">="),
            ("exclusiveMinimum", ">"),
            ("maximum", "<="),
            ("exclusiveMaximum", "<"),
        ):
            if key in branch:
                part = f"{label} {branch[key]:g}" if isinstance(branch[key], (int, float)) else f"{label} {branch[key]}"
                if part not in seen:
                    seen.add(part)
                    parts.append(part)
        # An ID is never empty and a pair always has two items: neither needs saying.
        fixed_size = "x-type" in node and ("minLength" in branch or branch.get("minItems") == branch.get("maxItems"))
        for key, label in () if fixed_size else (
            ("minLength", "length >="),
            ("maxLength", "length <="),
            ("minItems", "items >="),
            ("maxItems", "items <="),
            ("minProperties", "entries >="),
        ):
            if key in branch:
                part = f"{label} {branch[key]}"
                if part not in seen:
                    seen.add(part)
                    parts.append(part)
    return parts


def _default_text(node: dict[str, Any], required: bool) -> str:
    if "default" in node:
        return _literal(node["default"])
    return "required" if required else "—"


def _required_text(node: dict[str, Any], required: bool) -> str:
    return "yes" if required else node.get("x-required", "no")


@cache
def schema_markdown(version: int = DEFAULT_DESIGN_VERSION) -> str:
    """Render the complete agent-facing `design.yaml` reference as Markdown."""
    if version not in (1, 2):
        raise ValueError(f"Unknown design version {version}")
    cls = GliderDesignV2 if version == 2 else GliderDesign
    root = cls.model_json_schema()
    defs = root.get("$defs") or {}
    models: dict[str, dict[str, Any]] = {cls.__name__: root, **defs}
    # Pydantic omits factory defaults (pods, ballast, tabs) from JSON Schema.
    for model_name, model in models.items():
        for name, field in getattr(schema_models, model_name).model_fields.items():
            if field.default_factory is not None:
                model["properties"][name]["default"] = field.get_default(call_default_factory=True)
    # A design written today always declares the station frame. The legacy frame the loader
    # still reads for old files is not offered here.
    root["properties"]["frame"] = {"const": STATION_FRAME}
    if version == 1:
        root["required"] = ["frame", *(root.get("required") or [])]
    else:
        root["properties"]["frame"]["default"] = STATION_FRAME
    lines = [
        "# SoarSim design schema (`design.yaml`)",
        "",
        ("Use `schema_version: 2`. Unknown fields and duplicate keys are errors."
         if version == 2 else
         "Write one unversioned v1 YAML mapping that starts with `frame: station`. The loader ignores unknown keys, so check spelling."),
        "Nest each named type under its field. A vertical bar separates alternatives.",
        "Omitting an optional field uses its default. The assembly rules below explain",
        "conditional requirements and how the simulator resolves missing dimensions.",
        "",
    ]
    if version == 2:
        lines += [_V2_INTRO.rstrip(), ""]

    order = _V2_ORDER if version == 2 else _MODEL_ORDER
    ordered = [name for name in order if name in models]
    ordered += sorted(name for name in models if name not in order)
    for name in ordered:
        model = models[name]
        heading = f"## `{name}`" + (" — top level" if name == cls.__name__ else "")
        lines += [heading, ""]
        description = (model.get("description") or "").strip()
        if description:
            if "\n" in description:
                lines += ["```text", description, "```", ""]
            else:
                lines += [description, ""]
        required = set(model.get("required") or [])
        lines += [
            "| Field | Type | Required | Default | Limits and notes |",
            "| :--- | :--- | :---: | :--- | :--- |",
        ]
        for field_name, node in (model.get("properties") or {}).items():
            is_required = field_name in required
            constraints = "; ".join([*_constraint_text(node), *filter(None, [node.get("description")])]) or "—"
            type_text = _type_text(node, defs).replace("|", "\\|")
            default = _default_text(node, is_required)
            lines.append(
                f"| `{field_name}` | {type_text} | {_required_text(node, is_required)} | {default} | {constraints} |"
            )
        lines.append("")

    lines += [_V2_RULES + _v2_materials_text() if version == 2 else _SEMANTIC_RULES]
    return "\n".join(lines).rstrip() + "\n"
