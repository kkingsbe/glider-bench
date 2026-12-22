"""The airframe as a list of parts, for the 3D view.

This is the only place that knows what each build method looks like. It turns a design and its
validation result into parts, each with a material and one of a few plain shapes (loft, bar,
ellipsoid), and the browser only draws shapes. The types are in `frontend/src/plate/types.ts`.

It lives here and not in `soarsim` on purpose: `simulator_fingerprint` hashes every file of that
package, so a drawing change there would make every finished run look out of date.

Points are metres in the body frame of the rest of the mesh (+x forward, +y right, +z down).
"""

from __future__ import annotations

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


def describe_airframe(design: Any, validation: ValidationResult) -> dict[str, Any]:
    """`{"outlines": {key: outline}, "parts": [part]}` of a validated design (v1 or v2)."""
    model = validation.structural_model
    if model is None:
        return {"outlines": {}, "parts": []}
    outlines = _Outlines()
    parts: list[dict[str, Any]] = []
    v2 = isinstance(design, GliderDesignV2)
    for name, structure, method, tabs, sides in _surfaces(design, model):
        parts.extend(_skin_parts(name, structure, method, tabs, sides, outlines))
    sections = {f"boom:{b.name}": b for b in getattr(design, "booms", None) or []}
    for boom in model.booms.values():
        stock = design.stock[design.members[boom.component_id.split(":")[1]].stock] if v2 else sections[boom.component_id]
        parts.append(_part(boom.component_id, "member", "outside", boom.material,
                           _bar(boom.start_m, boom.end_m, boom.basis[:, 2], stock)))
    for pod in model.pods:
        parts.append(_part(pod.component_id, "pod", "outside", pod.material, {
            "shape": "ellipsoid", "center": _vec(pod.centroid_m), "axis": _vec(pod.axis),
            "length_m": _num(pod.length_m), "diameter_m": _num(pod.max_diameter_m)}))
    return {"outlines": outlines.table, "parts": parts}


# ---------------------------------------------------------------------------
# Surfaces
# ---------------------------------------------------------------------------


class _Side:
    """One run of panels: a v1 side, or the whole path of a v2 surface."""

    def __init__(self, models: list[SurfaceSideModel], components: list[str], foils: list[Any], sign: float):
        self.le = np.vstack([models[0].station_le_m, *(m.station_le_m[1:] for m in models[1:])])
        self.te = np.vstack([models[0].station_te_m, *(m.station_te_m[1:] for m in models[1:])])
        self.components = components  # one per panel
        self.foils = foils  # one per station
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
    """Yield (name, structure, method, tab per panel, sides) for every surface of either design version."""
    if isinstance(design, GliderDesignV2):
        for name, spec in design.surfaces.items():
            path = design.surface_path(name)
            models = [model.surface_sides[name, str(i)] for i in range(len(path) - 1)]
            foils = [design.sections[spec.stations[p]].airfoil for p in path]
            tabs = {i: tab for tab in spec.tabs for i in design.tab_segments(path, tab)}
            side = _Side(models, [m.component_id for m in models], foils, 1.0)
            yield name, spec.structure, design.surface_method(name), tabs, [side]
        return
    for spec in design.surfaces:
        sides = {}
        for (name, label), side_model in model.surface_sides.items():
            if name == spec.name:
                foils = [s.airfoil for s in spec.sections]
                sides[label] = _Side([side_model], [side_model.component_id] * (len(foils) - 1), foils,
                                     -1.0 if label == "left" else 1.0)
        right, left = sides.get("right"), sides.get("left")
        if right and left and all(np.linalg.norm(getattr(right, e)[0] - getattr(left, e)[0]) < ROOT_GAP_M for e in ("le", "te")):
            right.joined_root, left.joined_root = left.normals[0], right.normals[0]
        yield spec.name, spec.structure, design.construction, {}, list(sides.values())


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


def _skin_parts(name, structure, method, tabs, sides, outlines):
    role, material = _skin_look(structure, method)
    for side in sides:
        chords = np.linalg.norm(side.te - side.le, axis=1)
        keys = [outlines.plate(structure.plate_thickness_m / c, structure.plate_camber_frac) if method == "plate"
                else outlines.airfoil(foil) for foil, c in zip(side.foils, chords)]
        for i, component in enumerate(side.components):
            tab = tabs.get(i)

            def station(k, **chord_range):
                other = i - 1 if k == i else i + 1
                # The skin runs on into the next panel, so it has no end face here.
                joined = side.neighbour(i, k) is not None and tabs.get(other) is tab
                return {"le": _vec(side.le[k]), "te": _vec(side.te[k]), "up": _vec(side.up(i, k)), "outline": keys[k],
                        **chord_range, **({"joined": True} if joined else {})}

            key = f"{name}:{i}"
            if tab is None:
                parts = [(role, {"shape": "loft", "a": station(i), "b": station(i + 1)})]
            else:
                hinge = _num(1.0 - tab.chord_frac)
                parts = [(role, {"shape": "loft", "a": station(i, x1=hinge), "b": station(i + 1, x1=hinge)}),
                         ("tab", {"shape": "loft", "a": station(i, x0=hinge), "b": station(i + 1, x0=hinge),
                                  "hinge": {"x": hinge, "deflection_deg": float(tab.deflection_deg)}})]
            for part_role, geometry in parts:
                yield _part(component, part_role, "outside", material, geometry, key)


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


def _part(component: str, role: str, layer: str, material: str, geometry: dict[str, Any], key: str = "") -> dict[str, Any]:
    return {"id": "/".join(filter(None, (component, key, role))), "component": component, "role": role, "layer": layer,
            "material": str(material), "geometry": geometry}


def _num(value: float) -> float:
    return round(float(value), 5)


def _vec(values) -> list[float]:
    return [_num(v) + 0.0 for v in values]
