"""Human-readable schema reference generated from the Pydantic design models.

The harness writes this document into every agent workspace so that a design can be built
from scratch without copying a pre-tuned example glider.
"""

from __future__ import annotations

import json
from typing import Any

from .schema import GliderDesign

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

_SEMANTIC_RULES = """\
## Rules that validation adds beyond the field tables

These are enforced by `soarsim validate` but are not expressible as per-field JSON Schema
constraints:

- `booms` and `surfaces` must each contain at least one entry. Names must be unique within each
  list and must not overlap between the two lists. At most one boom may set `is_primary: true`.
- The primary boom is the one with `is_primary: true`, or the first boom with no `parent` when
  none is marked. A primary boom cannot have a `parent`.
- Every boom, surface, pod and ballast must connect to the primary boom through its `parent`
  chain. A surface's `parent` may be a boom or another surface; a pod's or ballast's `parent`
  must be a boom.
- A surface has at least two sections. The root section (index 0) must have `length_m: 0`;
  every later section must have `length_m > 0`.
- Each airfoil supplies exactly one source: `naca4`, a `cst_upper` + `cst_lower` pair, or
  `coordinates`. CST lists need at least two coefficients each; raw coordinates need at least
  16 points.
- A boom's `start` and `end` points must differ. Circular sections require `width_m ==
  height_m`. Hollow sections require `wall_thickness_m`, and it must be less than half the
  smaller outer dimension. Hollow spars have the same rule via `spar_wall_thickness_m`.
- Ballast must specify exactly one of `position_frac` or `x_m`.
- A pod's `length_m` must be at least 1.5 times `max_diameter_m`, and
  `wall_thickness_m < 0.45 * max_diameter_m`.
- The assembled airframe must fit the 1.5 m envelope, each surface's spar must fit inside the
  local airfoil thickness, and the launch speed must not exceed the mass-dependent throw limit.
  README.md describes these engineering limits in full.

Use `soarsim validate design.yaml` after every substantive edit; its error messages give the
exact offending component and field.
"""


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


def schema_markdown() -> str:
    """Render the complete agent-facing `design.yaml` reference as Markdown."""
    root = GliderDesign.model_json_schema()
    defs = root.get("$defs") or {}
    models: dict[str, dict[str, Any]] = {"GliderDesign": root, **defs}
    lines = [
        "# SoarSim design schema (`design.yaml`)",
        "",
        "This reference is generated from the simulator's own design schema. It lists every",
        "field used by `design.yaml`, with types, defaults and field-level constraints.",
        "Only fields described here affect the design; unknown keys are ignored by the loader,",
        "so check spelling carefully (a typo can silently have no effect).",
        "",
        "How to read the tables:",
        "",
        "- **Required**: `yes` means the field must be present. Otherwise it may be omitted, in",
        "  which case the default applies (`null` means the optional field is absent unless set).",
        "- **Type**: `A | B` means either type/value is accepted. A type name such as",
        "  `StructureSpec` refers to the matching section below; those objects are nested under",
        "  the parent field rather than referenced by name in YAML.",
        "- **Constraints**: numeric bounds and list-length bounds are inclusive unless shown",
        "  otherwise. Additional cross-field rules are listed after the sections.",
        "",
    ]

    ordered = [name for name in _MODEL_ORDER if name in models]
    ordered += sorted(name for name in models if name not in _MODEL_ORDER)
    for name in ordered:
        model = models[name]
        heading = "## `GliderDesign` — top level" if name == "GliderDesign" else f"## `{name}`"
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

    lines += [_SEMANTIC_RULES]
    return "\n".join(lines).rstrip() + "\n"
