"""The airframe as a list of parts, for the 3D view.

This is the only place that knows what each build method looks like. It turns a design and its
validation result into parts, each with a material and one of a few plain shapes (loft, rib,
bar, ellipsoid, sphere), and the browser only draws shapes. It also groups the components into the
rows of the parts list, with the masses the simulator gave them. The types are in `frontend/src/plate/types.ts`.

It lives here and not in `soarsim` on purpose: `simulator_fingerprint` hashes every file of that
package, so a drawing change there would make every finished run look out of date.

Points are metres in the body frame of the rest of the mesh (+x forward, +y right, +z down).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from soarsim import materials as mat
from soarsim.schema import AirfoilSpec, GliderDesignV2
from soarsim.structure import SurfaceSideModel, ValidationResult, _builtin_airfoil_summary

OUTLINE_POINTS = 41
# A mitred joint stretches the section so the skin keeps its thickness. Sharp folds stop here.
MAX_MITRE = 2.0
# The halves of a mirrored v1 surface meet if their root edges are this close. Incidence is applied
# along the dihedral there, which parts the trailing edges by a fraction of a millimetre.
ROOT_GAP_M = 0.002
# A layer lies this far inside the one that covers it, or by the cover's thickness if that is more:
# two layers on the same surface would flicker.
MIN_INSET_M = 0.0003
JOINT_RADIUS_M = 0.003


def describe_airframe(design: Any, validation: ValidationResult) -> dict[str, Any]:
    """`{"outlines": {key: outline}, "parts": [part], "rows": [row]}` of a validated design (v1 or v2)."""
    model = validation.structural_model
    if model is None:
        return {"outlines": {}, "parts": [], "rows": []}
    outlines = _Outlines()
    parts: list[dict[str, Any]] = []
    rows = _Rows(validation.component_masses)
    v2 = isinstance(design, GliderDesignV2)
    for surface in _surfaces(design, model):
        name, structure, method, stock, tabs, _ = surface
        mine = list(_surface_parts(*surface, outlines))
        parts.extend(mine)
        rows.add("surface", name, _surface_detail(structure, method, stock, tabs, mine), [p["material"] for p in mine],
                 [p["component"] for p in mine])
    sections = {f"boom:{b.name}": b for b in getattr(design, "booms", None) or []}
    for boom in model.booms.values():
        stock = design.stock[design.members[boom.component_id.split(":")[1]].stock] if v2 else sections[boom.component_id]
        parts.append(_part(boom.component_id, "member", "outside", boom.material,
                           _bar(boom.start_m, boom.end_m, boom.basis[:, 2], stock)))
        rows.add("member", boom.component_id.split(":")[1], _section_text(stock, boom.material), [boom.material], [boom.component_id])
    for pod in model.pods:
        parts.append(_part(pod.component_id, "pod", "outside", pod.material, {
            "shape": "ellipsoid", "center": _vec(pod.centroid_m), "axis": _vec(pod.axis),
            "length_m": _num(pod.length_m), "diameter_m": _num(pod.max_diameter_m)}))
        rows.add("pod", pod.component_id.split(":")[1],
                 f"{_name(pod.material)} shell {_mm(pod.wall_thickness_m)} mm, {_mm(pod.length_m)} × {_mm(pod.max_diameter_m)} mm",
                 [pod.material], [pod.component_id])
    for group in _ballast_groups(model.ballasts):
        radius = (3.0 * sum(b.mass_kg for b in group) / mat.BALLAST_DENSITY_KG_M3 / (4.0 * math.pi)) ** (1.0 / 3.0)
        components = [b.component_id for b in group]
        parts.append(_part(components[0], "ballast", "inside", "lead", _sphere(group[0].position_m, radius)))
        rows.add("ballast", " + ".join(b.name for b in group), f"lead, {_mm(2 * radius, 1)} mm across", ["lead"], components)
    if model.frame is not None:
        parts.extend(_part(f"joint:{point}", "joint", "inside", "glue", _sphere(model.frame.points[point], JOINT_RADIUS_M))
                     for point in sorted(model.frame.joints))
        if glued := [f"joint:{point}" for point in sorted(model.frame.joints)]:
            rows.add("joints", "glue joints", f"{len(glued)} glued point{'s' * (len(glued) > 1)}", ["glue"], glued)
    return {"outlines": outlines.table, "parts": parts, "rows": rows.table()}


# ---------------------------------------------------------------------------
# Surfaces
# ---------------------------------------------------------------------------


class _Side:
    """One run of panels: a v1 side, or the whole path of a v2 surface."""

    def __init__(self, models: list[SurfaceSideModel], components: list[str], foils: list[Any], sign: float,
                 fractions: list[float], spar_line: np.ndarray | None = None):
        self.le = np.vstack([models[0].station_le_m, *(m.station_le_m[1:] for m in models[1:])])
        self.te = np.vstack([models[0].station_te_m, *(m.station_te_m[1:] for m in models[1:])])
        self.components = components  # one per panel
        self.foils = foils  # one per station
        self.fractions = fractions  # chord fraction of the spar line, one per station
        x = np.array(fractions)[:, None]
        self.spar_line = (1.0 - x) * self.le + x * self.te if spar_line is None else spar_line
        self.has_root_rib = True
        mid = 0.5 * (self.le + self.te)
        forward = self.le - self.te
        self.normals = []  # per panel, toward the upper face
        for k in range(len(mid) - 1):
            normal = sign * np.cross(mid[k + 1] - mid[k], forward[k] + forward[k + 1])
            self.normals.append(normal / max(float(np.linalg.norm(normal)), 1e-12))
        self.joined_root: np.ndarray | None = None  # normal of the panel across the centreline (v1)

    def upright(self, station: int, normal: np.ndarray) -> np.ndarray:
        """The part of a panel normal that is perpendicular to the chord of a station, unit length."""
        chord = self.te[station] - self.le[station]
        chord = chord / max(float(np.linalg.norm(chord)), 1e-12)
        up = normal - chord * float(normal @ chord)
        return up / max(float(np.linalg.norm(up)), 1e-12)

    def neighbour(self, panel: int, station: int) -> np.ndarray | None:
        other = panel - 1 if station == panel else panel + 1
        if 0 <= other < len(self.normals):
            return self.normals[other]
        return self.joined_root if station == 0 else None

    def up(self, panel: int, station: int) -> np.ndarray:
        """Section thickness direction of a panel at one of its stations, mitred with its neighbour."""
        own = self.upright(station, self.normals[panel])
        neighbour = self.neighbour(panel, station)
        if neighbour is None:
            return own
        both = own + self.upright(station, neighbour)
        size = float(np.linalg.norm(both))
        if size < 1e-6:  # folded back on itself
            return own
        mitre = both / size
        return mitre * min(MAX_MITRE, 1.0 / max(float(mitre @ own), 1e-6))


def _surfaces(design: Any, model: Any):
    """Yield (name, structure, method, spar stock, tab per panel, sides) for every surface of either design version.

    The spar stock is anything with the fields of a stock entry and a `material`, or None without a spar."""
    if isinstance(design, GliderDesignV2):
        for name, spec in design.surfaces.items():
            path = design.surface_path(name)
            models = [model.surface_sides[name, str(i)] for i in range(len(path) - 1)]
            stations = [design.sections[spec.stations[p]] for p in path]
            tabs = {i: tab for tab in spec.tabs for i in design.tab_segments(path, tab)}
            side = _Side(models, [m.component_id for m in models], [s.airfoil for s in stations], 1.0,
                         [s.spar_x_frac for s in stations], np.array([model.frame.points[p] for p in path]))
            stock = design.stock[design.members[spec.spar].stock] if spec.spar else None
            yield name, spec.structure, design.surface_method(name), stock and _Stock(stock), tabs, [side]
        return
    for spec in design.surfaces:
        sides = {}
        for (name, label), side_model in model.surface_sides.items():
            if name == spec.name:
                foils = [s.airfoil for s in spec.sections]
                sides[label] = _Side([side_model], [side_model.component_id] * (len(foils) - 1), foils,
                                     -1.0 if label == "left" else 1.0, [spec.structure.spar_x_frac] * len(foils))
        right, left = sides.get("right"), sides.get("left")
        if right and left and all(np.linalg.norm(getattr(right, e)[0] - getattr(left, e)[0]) < ROOT_GAP_M for e in ("le", "te")):
            right.joined_root, left.joined_root = left.normals[0], right.normals[0]
        if left:  # the simulator's own rule: a rib on the centreline belongs to the right side
            left.has_root_rib = abs(float(left.le[0][1])) > 1e-4
        yield spec.name, spec.structure, design.construction, _Stock(spec.structure, "spar_"), {}, list(sides.values())


class _Stock:
    """A spar's cross section, from a v2 stock entry or from the `spar_` fields of a v1 structure."""

    def __init__(self, source: Any, prefix: str = ""):
        for field in ("shape", "material", "width_m", "height_m", "wall_thickness_m"):
            setattr(self, field, getattr(source, prefix + field))


def _skin_look(structure: Any, method: str) -> tuple[str, str]:
    """(role, material) of what you can touch on a surface of this build method."""
    if method == "printed_pla":
        return "shell", structure.shell_material
    if method == "foamboard":
        return "sheet", "foamboard"
    if method == "plate":
        return "sheet", structure.plate_material
    covering = getattr(structure, "covering", None)
    if method == "foam_core":
        if covering:
            return "covering", covering
        if structure.core_sheeting_thickness_m is not None:
            return "sheeting", structure.balsa_grade
        return "core", structure.core_material
    return "covering", covering or mat.DEFAULT_BALSA_COVERING


def _cover(thickness_m: float | None) -> float:
    """How far inside a layer of this thickness the next one lies."""
    return max(thickness_m or 0.0, MIN_INSET_M)


def _surface_parts(name, structure, method, stock, tabs, sides, outlines):
    role, material = _skin_look(structure, method)
    wood = getattr(structure, "balsa_grade", "balsa")
    dbox = getattr(structure, "dbox_sheet_thickness_m", None)
    # What fills the whole outline, from the outside in: (role, material, layer, inset).
    layers = [(role, material, "outside", 0.0)]
    if method == "foam_core":
        sheeting = structure.core_sheeting_thickness_m
        inset = 0.0
        if role == "covering":
            inset = _cover(None)
            if sheeting is not None:
                layers.append(("sheeting", wood, "inside", inset))
        if role != "core":
            layers.append(("core", structure.core_material, "inside", inset + (_cover(sheeting) if sheeting is not None else 0.0)))
    under_skin = _cover(structure.shell_wall_thickness_m if method == "printed_pla" else None)

    for side in sides:
        chords = np.linalg.norm(side.te - side.le, axis=1)
        keys = [outlines.plate(structure.plate_thickness_m / c, structure.plate_camber_frac) if method == "plate"
                else outlines.airfoil(foil) for foil, c in zip(side.foils, chords)]
        for i, component in enumerate(side.components):
            tab = tabs.get(i)
            ends = (i, i + 1)
            key = f"{name}:{i}"

            def loft(x0=(0.0, 0.0), x1=(1.0, 1.0), inset=0.0, hinge=None, split_by_tab=True):
                """This panel between two chord fractions, each given for both of its stations."""
                geometry = {"shape": "loft"}
                for end, k, lo, hi in zip("ab", ends, x0, x1):
                    other = i - 1 if k == i else i + 1
                    # The surface runs on into the next panel, so it has no end face here.
                    joined = side.neighbour(i, k) is not None and not (split_by_tab and tabs.get(other) is not tab)
                    geometry[end] = {"le": _vec(side.le[k]), "te": _vec(side.te[k]), "up": _vec(side.up(i, k)),
                                     "outline": keys[k], **({"x0": _num(lo)} if lo > 0.0 else {}),
                                     **({"x1": _num(hi)} if hi < 1.0 else {}), **({"joined": True} if joined else {})}
                if inset:
                    geometry["inset_m"] = _num(inset)
                if hinge:
                    geometry["hinge"] = hinge
                return geometry

            cut = (1.0, 1.0) if tab is None else (1.0 - tab.chord_frac,) * 2
            hinge = None if tab is None else {"x": _num(cut[0]), "deflection_deg": float(tab.deflection_deg)}
            for layer_role, layer_material, layer, inset in layers:
                yield _part(component, layer_role, layer, layer_material, loft(x1=cut, inset=inset), key)
                if tab is not None:
                    yield _part(component, "tab", layer, layer_material, loft(x0=cut, inset=inset, hinge=hinge),
                                key if layer == "outside" else f"{key}/{layer_role}")

            if method in ("balsa_rib", "printed_pla"):
                front, back = (0.0, 0.0), cut
                rib_inset = under_skin
                if method == "balsa_rib":
                    front = tuple(min(0.5, structure.le_width_m / chords[k]) for k in ends)
                    rear = tuple(max(0.5, 1.0 - structure.te_width_m / chords[k]) for k in ends)
                    back = tuple(map(min, cut, rear))
                    if dbox is not None:
                        yield _part(component, "dbox", "inside", wood,
                                    loft(x1=tuple(side.fractions[k] for k in ends), inset=under_skin, split_by_tab=False), key)
                        rib_inset += _cover(dbox)
                    yield _part(component, "strip", "inside", wood, loft(x1=front, inset=rib_inset, split_by_tab=False), f"{key}/le")
                    yield _part(component, "strip", "inside", wood, loft(x0=rear, inset=under_skin, hinge=hinge), f"{key}/te")
                bays = max(1, math.ceil(float(np.linalg.norm(side.spar_line[i + 1] - side.spar_line[i])) / structure.rib_spacing_m))
                first = 0 if i == 0 and side.has_root_rib else 1
                ribs = {**loft(front, back, rib_inset), "shape": "rib", "at": [_num(n / bays) for n in range(first, bays + 1)],
                        "thickness_m": _num(structure.rib_thickness_m)}
                yield _part(component, "rib", "inside", wood if method == "balsa_rib" else structure.shell_material, ribs, key)

            if stock is not None:
                start, end = side.spar_line[i], side.spar_line[i + 1]
                if method == "plate":
                    # The rod is glued to the sheet, on its lower face.
                    middle = [4.0 * structure.plate_camber_frac * x * (1.0 - x) * chords[k]
                              for k, x in zip(ends, (side.fractions[k] for k in ends))]
                    drop = (structure.plate_thickness_m + (stock.height_m or stock.width_m)) / 2.0
                    start, end = (p + side.normals[i] * (m - drop) for p, m in zip((start, end), middle))
                yield _part(component, "spar", "outside" if method == "plate" else "inside", stock.material,
                            _bar(start, end, side.normals[i], stock), key)


def _ballast_groups(ballasts) -> list[list[Any]]:
    """Masses by the point they are at: those at one point always come off together, so they are one sphere and one row."""
    groups: dict[tuple, list[Any]] = {}
    for ballast in ballasts:
        groups.setdefault(tuple(_vec(ballast.position_m)), []).append(ballast)
    return list(groups.values())


# ---------------------------------------------------------------------------
# The parts list
# ---------------------------------------------------------------------------

KINDS = ("surface", "member", "pod", "ballast", "joints")

# Short names for the list. Anything missing is shown by its design file name.
MATERIAL_NAMES = {
    "balsa_light": "light balsa", "balsa": "medium balsa", "balsa_hard": "hard balsa", "xps": "XPS foam",
    "pla": "PLA", "lw_pla": "LW-PLA", "mylar_12": "12 µm Mylar", "mylar_23": "23 µm Mylar",
    "film_light": "light iron-on film", "film_standard": "standard iron-on film", "packing_tape": "packing tape",
}


class _Rows:
    """The parts list. A mass is only ever a sum of the simulator's own component masses."""

    def __init__(self, masses: dict[str, float]):
        self._masses = masses
        self._rows: dict[str, dict[str, Any]] = {}

    def add(self, kind: str, name: str, detail: str, materials: list[str], components: list[str]) -> None:
        """Add to the row of this kind and name. The detail of the first call stays."""
        row = self._rows.setdefault(f"{kind}:{name}", {
            "id": f"{kind}:{name}", "label": _sentence(name.replace("_", " ")), "kind": kind, "detail": _sentence(detail),
            "materials": [], "components": []})
        for field, values in (("materials", materials), ("components", components)):
            row[field] = list(dict.fromkeys([*row[field], *map(str, values)]))

    def table(self) -> list[dict[str, Any]]:
        for row in self._rows.values():
            row["mass_kg"] = round(float(sum(self._masses[c] for c in row["components"])), 9)
        return sorted(self._rows.values(), key=lambda row: (KINDS.index(row["kind"]), -row["mass_kg"]))


def _surface_detail(structure: Any, method: str, stock: Any, tabs: dict[int, Any], parts: list[dict[str, Any]]) -> str:
    """What a surface is made of and the sizes that matter, main thing first."""
    wood = _name(getattr(structure, "balsa_grade", "balsa"))
    skin = _name(_skin_look(structure, method)[1])
    if method == "printed_pla":
        items = [f"{skin} shell {_mm(structure.shell_wall_thickness_m)} mm"]
    elif method == "foamboard":
        items = [f"{skin} sheet {_mm(mat.FOAMBOARD_SHEET_THICKNESS_M)} mm" + f", {structure.foam_layers} layers" * (structure.foam_layers > 1)]
    elif method == "plate":
        items = [f"{skin} sheet {_mm(structure.plate_thickness_m)} mm"]
        if structure.plate_camber_frac:
            items.append(f"{_trim(100 * structure.plate_camber_frac, 1)}% camber")
    elif method == "foam_core":
        items = [f"{_name(structure.core_material)} core"]
        if structure.core_sheeting_thickness_m is not None:
            items.append(f"{_mm(structure.core_sheeting_thickness_m)} mm {wood} sheeting")
        if structure.covering:
            items.append(skin)
    else:
        items = [f"{skin} over {wood}"]
    ribs = sum(len(p["geometry"]["at"]) for p in parts if p["role"] == "rib")
    if ribs:
        items.append(f"{ribs} rib{'s' * (ribs > 1)}")
    if getattr(structure, "dbox_sheet_thickness_m", None) is not None:
        items.append(f"{_mm(structure.dbox_sheet_thickness_m)} mm D-box")
    if stock is not None:
        items.append(_section_text(stock, stock.material, " spar"))
    for tab in {id(tab): tab for tab in tabs.values()}.values():
        items.append(f"trim tab {_trim(tab.deflection_deg, 1)}°")
    return ", ".join(items)


def _section_text(stock: Any, material: str, what: str = "") -> str:
    """"carbon tube 3 mm, 0.4 mm wall", "spruce spar 4 × 6 mm"."""
    hollow, circle = stock.shape.startswith("hollow"), stock.shape.endswith("circle")
    form = " tube" if hollow else " rod" if circle else "" if what else " stick"
    size = _mm(stock.width_m) if circle else f"{_mm(stock.width_m)} × {_mm(stock.height_m or stock.width_m)}"
    wall = f", {_mm(stock.wall_thickness_m)} mm wall" if hollow and stock.wall_thickness_m else ""
    return f"{_name(material)}{form}{what} {size} mm{wall}"


def _name(material: str) -> str:
    return MATERIAL_NAMES.get(str(material), str(material).replace("_", " "))


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def _trim(value: float, digits: int) -> str:
    return f"{float(value):.{digits}f}".rstrip("0").rstrip(".")


def _mm(metres: float, digits: int = 2) -> str:
    return _trim(1000.0 * metres, digits)


# ---------------------------------------------------------------------------
# Outlines and plain shapes
# ---------------------------------------------------------------------------


class _Outlines:
    """Unit-chord section outlines, each sent once."""

    def __init__(self) -> None:
        self.table: dict[str, dict[str, list[float]]] = {}
        self._keys: dict[tuple, str] = {}

    def _add(self, x, upper, lower) -> str:
        columns = [[round(float(v), 5) for v in col] for col in (x, upper, lower)]
        ident = tuple(map(tuple, columns))
        if ident not in self._keys:
            self._keys[ident] = f"s{len(self._keys)}"
            self.table[self._keys[ident]] = dict(zip(("x", "upper", "lower"), columns))
        return self._keys[ident]

    @staticmethod
    def _grid():
        return 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, OUTLINE_POINTS)))

    def airfoil(self, spec: AirfoilSpec) -> str:
        summary = _builtin_airfoil_summary(spec)
        x = self._grid()
        return self._add(x, np.interp(x, summary.x_grid, summary.y_upper), np.interp(x, summary.x_grid, summary.y_lower))

    def plate(self, thickness_frac: float, camber_frac: float) -> str:
        """A sheet of constant thickness along the parabola whose length the simulator uses for its mass."""
        x = self._grid()
        middle = 4.0 * camber_frac * x * (1.0 - x)
        return self._add(x, middle + thickness_frac / 2, middle - thickness_frac / 2)


def _bar(start, end, up, stock) -> dict[str, Any]:
    hollow = stock.shape.startswith("hollow")
    return {"shape": "bar", "start": _vec(start), "end": _vec(end), "up": _vec(up),
            "section": "round" if stock.shape.endswith("circle") else "rect",
            "width_m": _num(stock.width_m), "height_m": _num(stock.height_m or stock.width_m),
            "wall_thickness_m": _num(stock.wall_thickness_m) if hollow and stock.wall_thickness_m else None}


def _sphere(center, radius_m: float) -> dict[str, Any]:
    return {"shape": "sphere", "center": _vec(center), "radius_m": _num(radius_m)}


def _part(component: str, role: str, layer: str, material: str, geometry: dict[str, Any], key: str = "") -> dict[str, Any]:
    return {"id": "/".join(filter(None, (component, key, role))), "component": component, "role": role, "layer": layer,
            "material": str(material), "geometry": geometry}


def _num(value: float) -> float:
    return round(float(value), 5)


def _vec(values) -> list[float]:
    return [_num(v) + 0.0 for v in values]
