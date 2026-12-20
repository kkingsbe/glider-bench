"""Human-readable schema reference generated from the Pydantic design models.

The harness writes this document into every agent workspace so that a design can be built
from scratch without copying a pre-tuned example glider.
"""

from __future__ import annotations

import json
from functools import cache
from typing import Any

from . import materials as mat
from .schema import (
    DEFAULT_DESIGN_VERSION, FOAMBOARD_PLATE_THICKNESS_M, PLATE_CAMBER_MAX, PLATE_RATIO_RANGE,
    PLATE_THICKNESS_RANGE_M, STATION_FRAME, GliderDesign, GliderDesignV2,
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
- Use smooth, non-intersecting contours with monotone x on each side, trailing-edge
  gap <= 2.5% of chord and maximum thickness 3–25% of chord. Validation checks
  NeuralFoil confidence >= 0.75.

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


_V2_ORDER = ("GliderDesignV2", "StockSpec", "MemberSpec", "StationSpec", "GraphAirfoil", "PlateAirfoil",
             "JointSpec", "SurfaceSpec", "PanelStructure", "BodySpec", "PointMassSpec", "GraphLaunch")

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
  defines a straight segment longer than 0.0001 m. Never duplicate segments.
- All members must connect to `reference_member`. Cycles are allowed. Use a joint
  keyed by point ID wherever members share a point or a member bends. Straight
  subdivisions may omit the joint. Each joint bonds at least two incident segments.
  Crossings and coincident coordinates alone create no connection.
- The reference member identifies the surviving airframe after failure. It adds
  no support. A failed bond separates the incident ends. The solver redistributes
  loads along surviving paths. Bond mass and compliance scale with incident stock.
- Each surface uses one member ID as its `spar`. A member carries at most one
  surface. Its spar is counted once. Uncovered members also contribute drag.
  Map every point on the spar exactly once to a `sections` ID in `stations`.
  There is no implicit mirroring. Supply every segment explicitly.
- A surface may instead give a `path` of at least two point IDs and no `spar`.
  Give exactly one of the two. A spar-less surface is its own member, named by
  the surface ID, which must not equal a `members` ID. Its structure is only its
  own sheet, shell or strips. It needs no stock, and the spar size and spar
  fit checks do not apply. `reference_member`, a joint, a seam, a body's `member`
  and a mass may name it or its points. `members` may be empty if at least one
  surface has a `path`. Its stations must cover `path` exactly.
- Every load-carrying layer of a surface is checked for stress, not only the
  spar: the `balsa_rib` leading and trailing edge strips, the `foamboard` sheet
  and the `printed_pla` shell. All layers of a segment share its curvature, so
  each carries stress in proportion to its stiffness and fails at its own
  material's strength. Ribs and covering film carry no spanwise load. A
  segment breaks when its most stressed layer does.
- Span follows path order projected into y-z (minimum projection 0.00001 m).
  Normalize each projected direction. At a bend normalize the sum of both adjacent
  unit directions. Reversals and folded panels are invalid. The local upper normal
  is +x cross span, so a spar path running left to right (toward +y) has its upper
  face toward +z. Positive incidence tilts the leading edge toward this normal.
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

### Construction and launch

- Stock height defaults to width. For circles both equal outside diameter.
  Hollow stock requires a wall thinner than half the smaller dimension.
  Omit the wall for solid stock. Minimum width and height are {mat.MIN_BOOM_DIM_M:g} m for
  bare members and {mat.MIN_SPAR_DIM_M:g} m for spars.
- At each station spar width must be <= 40% of chord. Height must fit the
  airfoil at `spar_x_frac` with {mat.SKIN_CLEARANCE_M:g} m clearance per side.
- `balsa_rib` uses ribs >= {mat.MIN_RIB_THICKNESS_M:g} m thick, spacing {mat.MIN_RIB_SPACING_M:g}–{mat.MAX_RIB_SPACING_M:g} m and
  leading and trailing edge strips with every dimension >= {mat.MIN_LE_TE_DIM_M:g} m.
- `foamboard` uses `foam_layers` instead of ribs. Each section must accommodate
  a {mat.FOAMBOARD_SHEET_THICKNESS_M:g} m sheet at maximum thickness (0.0001 m tolerance).
- `printed_pla` uses shell walls {mat.MIN_PRINT_WALL_M:g}–{mat.MAX_PRINT_WALL_M:g} m thick, ribs at least
  {mat.CONSTRUCTION_PROFILES["printed_pla"].min_rib_thickness_m:g} m thick and spacing >= {mat.MIN_RIB_SPACING_M:g} m.
- Each surface is built by one method: `balsa_rib`, `foamboard`, `printed_pla` or `plate`. Set it
  with `structure.method`. When omitted the surface uses the design's `construction`, which stays
  required and is the default. The method decides the surface's mass and layers, its construction
  checks above, whether `covering` and `balsa_grade` apply (`balsa_rib` only) and its profile-drag
  roughness factor. One glider may mix methods, for example a `foamboard` wing and a `balsa_rib`
  tail on a carbon boom. When the run restricts the construction class, every surface's method must
  equal that class.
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
  angle and the post-stall behaviour are assumptions. See `docs/design-v2/plate-polar.md`.
- Length <= {mat.MAX_LENGTH_M:g} m. Span and height each <= {mat.MAX_SPAN_M:g} m. For the static 1g check
  the node nearest the CG is held fixed. At distances >= 0.15 m vertical
  deflection must be <= 50% of that distance.
- Launch speed must be <= `sqrt(2 * {mat.THROW_ENERGY_J:g} / ({mat.ARM_EFFECTIVE_MASS_KG:g} + mass_kg))` using total glider mass.

""" + _SEMANTIC_RULES[_SEMANTIC_RULES.index("### Airfoils"):_SEMANTIC_RULES.index("### Construction")] + (
    "Run `soarsim validate design.yaml` after editing. Besides the checks above it reports, in the\n"
    "same station frame: where the nose, the tail and each surface sit, the CG as a percentage of\n"
    "the main wing's mean aerodynamic chord (MAC), the neutral point, the pitch static margin\n"
    "(positive is stable) and the yaw stability derivative `Cn_beta` (positive is stable)."
)


def _v2_materials_text() -> str:
    return "\n".join([
        "", "", "## Materials and coverings", "",
        "`stock.material` and `bodies.material` take any name in the first table. `shell_material`",
        "takes only `pla` or `lw_pla`. Each value is a fixed nominal value, and the failure stress is",
        "the strength named in its basis. The full sources are in `docs/design-v2/materials.md`.", "",
        mat.stock_table_markdown(), "",
        "A `balsa_rib` surface is covered on both sides. `structure.covering` names the covering, and",
        "when omitted it is `film_light`. `structure.balsa_grade` (`balsa_light`, `balsa` or",
        "`balsa_hard`, default `balsa`) sets the wood of that surface's ribs and leading and trailing",
        "edge strips, for both mass and stiffness and strength. `covering` and a non-default",
        "`balsa_grade` are errors on a `foamboard` or `printed_pla` design. Covering mass is twice",
        "the areal density below times the surface area.", "",
        mat.covering_table_markdown(), ""])


def _type_text(node: dict[str, Any], defs: dict[str, Any]) -> str:
    if "$ref" in node:
        return str(node["$ref"]).rsplit("/", 1)[-1]
    if "anyOf" in node:
        parts = [_type_text(child, defs) for child in node["anyOf"]]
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
        entries = node.get("patternProperties")
        if entries:
            return "ID map to " + _type_text(next(iter(entries.values())), defs)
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
        for key, label in (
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


@cache
def schema_markdown(version: int = DEFAULT_DESIGN_VERSION) -> str:
    """Render the complete agent-facing `design.yaml` reference as Markdown."""
    if version not in (1, 2):
        raise ValueError(f"Unknown design version {version}")
    cls = GliderDesignV2 if version == 2 else GliderDesign
    root = cls.model_json_schema()
    # Pydantic omits factory defaults (pods and ballast) from JSON Schema.
    for name, field in cls.model_fields.items():
        if field.default_factory is not None:
            root["properties"][name]["default"] = field.get_default(call_default_factory=True)
    # A design written today always declares the station frame. The legacy frame the loader
    # still reads for old files is not offered here.
    root["properties"]["frame"] = {"const": STATION_FRAME}
    if version == 1:
        root["required"] = ["frame", *(root.get("required") or [])]
    defs = root.get("$defs") or {}
    models: dict[str, dict[str, Any]] = {cls.__name__: root, **defs}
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
            "| Field | Type | Required | Default | Constraints |",
            "| :--- | :--- | :---: | :--- | :--- |",
        ]
        for field_name, node in (model.get("properties") or {}).items():
            is_required = field_name in required
            constraints = "; ".join(_constraint_text(node)) or "—"
            type_text = _type_text(node, defs).replace("|", "\\|")
            default = _default_text(node, is_required)
            lines.append(
                f"| `{field_name}` | {type_text} | {'yes' if is_required else 'no'} | {default} | {constraints} |"
            )
        lines.append("")

    lines += [_V2_RULES + _v2_materials_text() if version == 2 else _SEMANTIC_RULES]
    return "\n".join(lines).rstrip() + "\n"
