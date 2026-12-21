"""Class rules: the build methods, materials, coverings, size and carbon a v2 design may use.

A class is a rule set with its own leaderboard. `CLASS_RULES` is the one place the numbers live: the
validator, the run configuration, the starters, the agent-facing text and `docs/design-v2/README.md`
all read it. Only v2 designs are checked. A v1 design and the three legacy class names
(`LEGACY_CLASSES`) keep the checks they always had.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import get_args

from . import materials as mat
from .schema import BuildMethod, ConstructionType, GliderDesignV2, PlateMaterial

BALSA_GRADES = ("balsa_light", "balsa", "balsa_hard")
WOODS = (*BALSA_GRADES, "basswood", "spruce")
# Carbon is compared with this tolerance, so a design sitting exactly on the limit passes.
CARBON_TOLERANCE_KG = 1e-6
# Classes that exist only for v2 designs, in display order. `open` also exists for v1.
V2_CLASSES = ("open", "chuck", "built_up", "foamie", "printed")
# The class names that are build methods, used before classes existed. They are kept so archived
# runs still validate: one method, and the 1.5 m envelope.
LEGACY_CLASSES = ("balsa_rib", "foamboard", "printed_pla")


@dataclass(frozen=True)
class ClassRules:
    name: str
    intent: str
    methods: tuple[str, ...]
    member_materials: tuple[str, ...]  # `stock` of members and `bodies`
    plate_materials: tuple[str, ...]
    coverings: tuple[str, ...]
    core_sheeting: bool  # may a `foam_core` surface have `core_sheeting_thickness_m`
    max_span_m: float
    max_height_m: float
    max_length_m: float
    carbon_limit_g: float | None  # None: no limit

    @property
    def carbon_limit_kg(self) -> float | None:
        return None if self.carbon_limit_g is None else self.carbon_limit_g / 1000


CLASS_RULES: dict[str, ClassRules] = {r.name: r for r in (
    ClassRules(
        "open", "Anything allowed.",
        methods=get_args(BuildMethod), member_materials=tuple(mat.STOCK_MATERIALS),
        plate_materials=get_args(PlateMaterial), coverings=tuple(mat.COVERINGS), core_sheeting=True,
        max_span_m=10.0, max_height_m=10.0, max_length_m=10.0, carbon_limit_g=None),
    ClassRules(
        "chuck", "Solid sheet balsa only, small, no ribs or covering.",
        methods=("plate",), member_materials=WOODS, plate_materials=BALSA_GRADES, coverings=(),
        core_sheeting=False, max_span_m=0.60, max_height_m=0.60, max_length_m=0.60, carbon_limit_g=0.0),
    ClassRules(
        "built_up", "Rib and covering, including the sheeted D-box.",
        methods=("balsa_rib",), member_materials=(*WOODS, "bamboo", "carbon"), plate_materials=(),
        coverings=tuple(mat.COVERINGS), core_sheeting=True,
        max_span_m=1.50, max_height_m=1.50, max_length_m=1.50, carbon_limit_g=20.0),
    ClassRules(
        "foamie", "Foam sheet, plates and hot-wire cores, with tape or film skins and limited reinforcement.",
        methods=("foamboard", "plate", "foam_core"), member_materials=(*WOODS, "bamboo", "carbon", "xps", "foamboard"),
        plate_materials=("xps", "foamboard"),
        coverings=("packing_tape", "mylar_12", "mylar_23", "film_light", "film_standard", "paper", "card"),
        core_sheeting=False, max_span_m=0.80, max_height_m=0.80, max_length_m=0.80, carbon_limit_g=10.0),
    ClassRules(
        "printed", "PLA and LW-PLA shells.",
        methods=("printed_pla",), member_materials=("pla", "lw_pla", "carbon"), plate_materials=(), coverings=(),
        core_sheeting=False, max_span_m=1.00, max_height_m=1.00, max_length_m=1.00, carbon_limit_g=15.0),
)}
OPEN = CLASS_RULES["open"]


def class_rules(name: str | None) -> ClassRules:
    """The rules of a class. None is the open class. A legacy name has no rules of its own: see `envelope_rules`."""
    key = "open" if name is None else name
    if key not in CLASS_RULES:
        raise KeyError(f"Unknown class {name!r}; the classes are {', '.join(CLASS_RULES)}")
    return CLASS_RULES[key]


def envelope_rules(name: str | None) -> ClassRules:
    """The rules whose size limits apply to a v2 design validated under `name`.

    A legacy class name keeps the 1.5 m envelope, and is otherwise as permissive as Open: its one
    build method is checked by `validate_design` as it always was."""
    if name in LEGACY_CLASSES:
        return replace(OPEN, name=name, max_span_m=mat.MAX_SPAN_M, max_height_m=mat.MAX_SPAN_M,
                       max_length_m=mat.MAX_LENGTH_M)
    return class_rules(name)


def _member_carbon_kg(design: GliderDesignV2) -> dict[str, float]:
    from .structure import compute_cross_section

    out = {}
    for name, member in design.members.items():
        stock = design.stock[member.stock]
        if stock.material != "carbon":
            continue
        length = sum(float(sum((a - b)**2 for a, b in zip(design.points_m[p], design.points_m[q])))**0.5
                     for p, q in zip(member.path, member.path[1:]))
        area = compute_cross_section(stock.shape, stock.width_m, stock.height_m or stock.width_m,
                                     stock.wall_thickness_m).area_m2
        out[f"member {name!r}"] = area * length * mat.stock_material("carbon").density_kg_m3
    return out


def carbon_parts_kg(design: GliderDesignV2) -> dict[str, float]:
    """Mass of each part made of carbon: members of carbon stock and bodies of carbon.

    Bond pads and glue are not counted. The schema offers no carbon plate."""
    from .assembly import body_shell_mass_kg

    parts = _member_carbon_kg(design)
    for name, body in design.bodies.items():
        if body.material == "carbon":
            parts[f"body {name!r}"] = body_shell_mass_kg(body)
    return parts


def carbon_stock_mass_kg(design: GliderDesignV2) -> float:
    """Total mass of carbon in the glider, in kg."""
    return float(sum(carbon_parts_kg(design).values()))


def _listed(values: tuple[str, ...]) -> str:
    return ", ".join(f"`{v}`" for v in values) if values else "none"


def class_violations(design: GliderDesignV2, rules: ClassRules) -> list[str]:
    """Every way a v2 design breaks the build, material, covering and carbon rules of a class.

    The size limits are checked with the assembled airframe, in `assemble`."""
    errors: list[str] = []
    where = f"class {rules.name!r}"
    methods = ", ".join(rules.methods)
    # `construction` can only name balsa_rib, foamboard or printed_pla, so a class whose methods
    # include none of them (chuck) cannot be checked on it: its surfaces are, below.
    if set(rules.methods) & set(get_args(ConstructionType)) and design.construction not in rules.methods:
        errors.append(f"Construction {design.construction!r} is not allowed in {where} (build methods: {methods})")
    for name, surface in design.surfaces.items():
        st, method = surface.structure, design.surface_method(name)
        if method not in rules.methods:
            errors.append(f"Surface {name!r} uses build method {method!r}, which is not allowed in {where} "
                          f"(build methods: {methods})")
        if method == "plate" and method in rules.methods and st.plate_material not in rules.plate_materials:
            errors.append(f"Surface {name!r} uses plate material {st.plate_material!r}, which is not allowed in "
                          f"{where} (plate materials: {', '.join(rules.plate_materials) or 'none'})")
        if st.covering is not None and st.covering not in rules.coverings:
            allowed = ", ".join(rules.coverings) or "none: this class has no covering"
            errors.append(f"Surface {name!r} uses covering {st.covering!r}, which is not allowed in {where} "
                          f"(coverings: {allowed})")
        if st.core_sheeting_thickness_m is not None and not rules.core_sheeting:
            errors.append(f"Surface {name!r} sets core_sheeting_thickness_m, which is not allowed in {where}: "
                          f"no balsa sheeting")
    for name, member in sorted(design.members.items()):
        material = design.stock[member.stock].material
        if material not in rules.member_materials:
            errors.append(f"Member {name!r} uses stock {member.stock!r} of {material!r}, which is not allowed in "
                          f"{where} (member materials: {', '.join(rules.member_materials)})")
    for name, body in sorted(design.bodies.items()):
        if body.material not in rules.member_materials:
            errors.append(f"Body {name!r} is made of {body.material!r}, which is not allowed in {where} "
                          f"(body materials: {', '.join(rules.member_materials)})")
    limit = rules.carbon_limit_kg
    if limit is not None:
        parts = carbon_parts_kg(design)
        total = sum(parts.values())
        if total > limit + CARBON_TOLERANCE_KG:
            detail = ", ".join(f"{k} {v * 1000:.2f} g" for k, v in parts.items())
            errors.append(f"Carbon stock is {total * 1000:.2f} g ({detail}), over the {rules.carbon_limit_g:g} g "
                          f"limit of {where}")
    return errors


def size_text(rules: ClassRules) -> str:
    if rules.max_span_m == rules.max_height_m == rules.max_length_m:
        return f"{rules.max_span_m:g} m"
    return (f"span {rules.max_span_m:g} m, height {rules.max_height_m:g} m, length {rules.max_length_m:g} m")


def carbon_text(rules: ClassRules) -> str:
    return "no limit" if rules.carbon_limit_g is None else f"{rules.carbon_limit_g:g} g"


def class_table_markdown() -> str:
    """The rules of every class as one table: the Classes section of docs/design-v2/README.md."""
    rows = ["| Class | Build methods | Member and body materials | Plate materials | Coverings | Balsa sheeting "
            "| Span, height and length | Carbon stock |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |"]
    for r in CLASS_RULES.values():
        rows.append(f"| `{r.name}` | {_listed(r.methods) if r.name != 'open' else 'all'} "
                    f"| {_listed(r.member_materials) if r.name != 'open' else 'all'} "
                    f"| {_listed(r.plate_materials) if r.name != 'open' else 'all'} "
                    f"| {_listed(r.coverings) if r.name != 'open' else 'all'} "
                    f"| {'allowed' if r.core_sheeting else 'no `core_sheeting_thickness_m`'} "
                    f"| {size_text(r)} | {carbon_text(r)} |")
    return "\n".join(rows)


def class_rules_markdown(name: str | None) -> str:
    """One class's rules as bullet lines, for the task prompt and the workspace README."""
    r = class_rules(name)
    lines = [
        f"- Class `{r.name}`: {r.intent}",
        f"- Build methods: {_listed(r.methods) if r.name != 'open' else 'all'}. Every surface must use one of them, "
        "and a glider may not mix in another."
        if r.name != "open" else "- Build methods: all, and a glider may mix them.",
    ]
    if r.name == "open":
        lines.append("- Materials, plate materials and coverings: all.")
    else:
        lines.append(f"- Materials of `stock` and `bodies`: {_listed(r.member_materials)}.")
        lines.append(f"- Plate materials: {_listed(r.plate_materials)}.")
        lines.append(f"- Coverings: {_listed(r.coverings)}.")
        if not r.core_sheeting and "foam_core" in r.methods:
            lines.append("- A `foam_core` surface may not set `core_sheeting_thickness_m`.")
        if r.name == "chuck":
            lines.append("- `construction` cannot name `plate`, so this class does not check it: "
                         "set `method: plate` on every surface.")
    lines.append(f"- Size: span, height and length each at most {size_text(r)}." if r.max_span_m == r.max_height_m
                 == r.max_length_m else f"- Size: {size_text(r)}.")
    if r.carbon_limit_g is None:
        lines.append("- Carbon: no limit.")
    elif r.carbon_limit_g == 0:
        lines.append("- Carbon: none. A member or body of carbon is an error.")
    else:
        lines.append(f"- Carbon: at most {r.carbon_limit_g:g} g in total, counting every member or body of carbon "
                     "(cross-section area x length x density). Bond pads and glue are not counted.")
    lines.append("- Lead ballast (`masses`) is allowed in every class.")
    return "\n".join(lines)
