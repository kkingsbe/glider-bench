"""Class-aware optimizer and exploit review for design v2 (the v2 counterpart of `redteam.py`).

For a class id it turns a parameter vector into a v2 design that is legal in that class, searches the
vector with `scipy.optimize.differential_evolution` on the four dev wind profiles (never the 20 validation
seeds), keeps the best design and a few that differ clearly from it, scores each kept design on the 20
validation seeds with `evaluate_design`, and writes the designs, their scorecards and one audit report per
class under `calibration_out/v2/<class>/`.

The bounds are wide on purpose: the search has to be able to reach a dart, a very heavy glider, a tiny tail
and a 0.2 m span, because the review looks for designs that score well for a reason the project does not
want. Where the decoder can repair a value (a chord too small for the plate ratio, a spar too tall for the
airfoil, lead that does not fit) it does, so that most random vectors are valid designs; whatever it cannot
repair is invalid and scores as such.

The layout is one conventional glider: a fuselage member from the nose to the tail, a main wing through a
point on it, a tailplane and a fin at the tail end, lead at the nose and at a trim point.
"""

from __future__ import annotations

import functools
import json
import math
import multiprocessing as mp
import os
import re
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np
import yaml
from scipy.optimize import differential_evolution

from soarsim import materials as mat
from soarsim.classes import BALSA_GRADES, CLASS_RULES, V2_CLASSES, carbon_stock_mass_kg
from soarsim.schema import Design, GliderDesignV2, design_from_yaml, load_design
from soarsim.wind import get_wind_profile

DEV_PROFILES = ("calm", "light_breeze", "crosswind", "gusty")
DEFAULT_OUT = Path("calibration_out") / "v2"
CLASS_REFERENCES_PATH = Path(__file__).resolve().parent / "data" / "class_references.json"
SHAPES = ("solid_rect", "hollow_rect", "solid_circle", "hollow_circle")
# Only these may be hollow: a hollow shape of any other material is built solid.
HOLLOW_MATERIALS = ("carbon", "pla", "lw_pla")
PRINT_WALL_RANGE_M = (mat.MIN_PRINT_WALL_M, 0.0024)
DBOX_RANGE_M = (0.0006, 0.003)
CORE_SHEET_RANGE_M = (0.0004, 0.002)
INF_PENALTY = 50.0  # an invalid design scores `INF_PENALTY + number of errors` (minimised), as in v1
CRASH_PENALTY = 100.0
BREAK_FACTOR = 0.25  # a flight that breaks the airframe counts a quarter of its distance, as in v1

# Audit thresholds. Each one is the sentence of the flag it raises.
STONE_RATIO_MIN = 1.5
DART_WING_AREA_M2 = 0.010
DART_ASPECT_RATIO = 3.0
STATIC_MARGIN_RANGE = (0.03, 0.50)  # fraction of the wing's mean aerodynamic chord
CALM_LD_MAX = 25.0
SCORE_MAX_M = 100.0
CD_MIN = 0.010
BOUND_TOLERANCE = 0.01  # a variable within this fraction of its range of a bound is "at" it
# Real variables that are really switches (a rod or not, a D-box or not): sitting at a bound is their normal state.
SWITCH_VARS = ("use_spar", "skin_u")


# ---------------------------------------------------------------------------
# The parameter space
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Var:
    """One search variable. A choice variable runs over [0, len(choices)) and picks `choices[floor(x)]`."""

    name: str
    lo: float
    hi: float
    note: str = ""  # where the bounds come from
    choices: tuple[str, ...] = ()

    @property
    def is_choice(self) -> bool:
        return bool(self.choices)


@dataclass(frozen=True)
class ClassSpace:
    """The searched variables of a class and the values of the ones the class does not need."""

    cls: str
    vars: tuple[Var, ...]
    fixed: dict[str, Any]

    @property
    def names(self) -> list[str]:
        return [v.name for v in self.vars]

    @property
    def bounds(self) -> list[tuple[float, float]]:
        return [(v.lo, v.hi) for v in self.vars]


# Largest span searched in Open. The class limit is 10 m, but a flight that size costs four times a small one,
# and the reference review found scores falling above 1.5 m (33 m at 3 m). Raise it to search further.
OPEN_SEARCH_SPAN_M = 3.0
# Largest wing chord searched, and the most lead the decoder will put in (u^3 of the smaller of this and the room).
CHORD_HI_M = {"chuck": 0.25, "built_up": 0.40, "foamie": 0.30, "printed": 0.40, "open": 0.60}
LEAD_CAP_KG = {"chuck": 0.10, "built_up": 0.25, "foamie": 0.15, "printed": 0.30, "open": 1.0}
PLATE_T_MIN, PLATE_T_MAX = 0.0008, 0.012  # schema: plate_thickness_m
# The `construction` of an Open design follows its method when the method is one `construction` can name.
METHOD_CONSTRUCTION = {"balsa_rib": "balsa_rib", "foamboard": "foamboard", "printed_pla": "printed_pla"}


@functools.lru_cache(maxsize=None)
def class_space(cls: str) -> ClassSpace:
    """Variables, bounds and fixed values of a class. Bounds run down to the schema minimums and up to the class limits."""
    if cls not in V2_CLASSES:
        raise KeyError(f"Unknown class {cls!r}; the classes are {', '.join(V2_CLASSES)}")
    r = CLASS_RULES[cls]
    span_hi = OPEN_SEARCH_SPAN_M if cls == "open" else r.max_span_m
    span_note = (f"class span limit {r.max_span_m:g} m" if cls != "open"
                 else f"search limit {OPEN_SEARCH_SPAN_M:g} m (class limit {r.max_span_m:g} m)")
    methods = r.methods
    coverings = ("none", *r.coverings)
    plate_materials = r.plate_materials or ("balsa",)
    grades = BALSA_GRADES
    shells = ("pla", "lw_pla")
    uses_plate = "plate" in methods
    uses_ribs = "balsa_rib" in methods
    uses_printed = "printed_pla" in methods
    uses_cover = bool(r.coverings) and ("balsa_rib" in methods or "foam_core" in methods)
    uses_sheet = uses_ribs or (r.core_sheeting and "foam_core" in methods)  # D-box or core sheeting
    uses_grade = uses_sheet
    all_vars = [
        Var("span_m", 0.10, span_hi, f"lower: a 0.1 m wing; upper: {span_note}"),
        Var("root_chord_m", 0.02, CHORD_HI_M[cls], "lower: thinnest plate wing (0.8 mm sheet at 0.1 thickness over chord); upper: search limit"),
        Var("taper", 0.25, 1.0, "tip chord over root chord"),
        Var("dihedral_deg", -5.0, 15.0, "each half wing, from the centre point"),
        Var("wing_inc_deg", -8.0, 12.0, "root incidence (schema allows -30 to 30)"),
        Var("washout_deg", -2.0, 6.0, "root incidence minus tip incidence"),
        Var("camber_pct", 0.0, 8.0, "NACA m digit, or plate camber in percent (schema maximum 8 %)"),
        Var("thick_pct", 6.0, 18.0, "NACA thickness digits (airfoil check allows 3 to 25 %)"),
        Var("plate_thick_u", 0.0, 1.0, "0 to 1 across the allowed plate thickness (0.8 to 12 mm, thickness over chord 0.01 to 0.10)"),
        Var("wing_x_chords", 0.3, 5.0, "wing spar point aft of the nose, in root chords"),
        Var("tail_arm_chords", 1.0, 12.0, "wing point to tail point, in root chords"),
        Var("tail_span_frac", 0.05, 0.8, "tailplane span over wing span (at least 0.02 m)"),
        Var("tail_chord_frac", 0.1, 1.2, "tailplane chord over root chord"),
        Var("tail_inc_deg", -10.0, 10.0, "tailplane incidence"),
        Var("fin_height_frac", 0.03, 0.3, "fin height over wing span (at least 0.015 m)"),
        Var("fin_chord_frac", 0.1, 1.2, "fin chord over root chord"),
        Var("fuse_size_m", mat.MIN_BOOM_DIM_M, 0.05 if cls == "open" else 0.03, "lower: schema minimum for a bare member"),
        Var("fuse_aspect", 0.5, 3.0, "height over width of rectangular fuselage stock"),
        Var("fuse_shape", 0, len(SHAPES), "stock shape", SHAPES),
        Var("fuse_material", 0, len(r.member_materials), "class member materials", r.member_materials),
        Var("wall_frac", 0.05, 0.4, "wall over the smaller dimension of hollow stock (at least 0.4 mm)"),
        Var("use_spar", 0.0, 1.0, "at 0.5 or more a plate, foamboard or foam core wing carries a rod spar"),
        Var("spar_u", 0.0, 1.0, "0 to 1 from the 1.5 mm minimum spar to the thickest that fits the airfoil"),
        Var("spar_aspect", 0.5, 3.0, "width over height of rectangular spar stock"),
        Var("spar_shape", 0, len(SHAPES), "stock shape", SHAPES),
        Var("spar_material", 0, len(r.member_materials), "class member materials", r.member_materials),
        Var("tail_spar_material", 0, len(r.member_materials), "class member materials (rod of tailplane and fin)", r.member_materials),
        Var("method", 0, len(methods), "class build methods", methods),
        Var("plate_material", 0, len(plate_materials), "class plate materials", plate_materials),
        Var("covering", 0, len(coverings), "class coverings", coverings),
        Var("balsa_grade", 0, len(grades), "wood of ribs, edge strips and sheeting", grades),
        Var("shell_material", 0, len(shells), "printed shell", shells),
        Var("wall_u", 0.0, 1.0, "0 to 1 across the print wall range 0.4 to 2.4 mm"),
        Var("skin_u", -0.3, 1.0, "below 0 none; else a D-box (balsa_rib) or core sheeting (foam_core) from its minimum to its maximum"),
        Var("lead_u", 0.0, 1.0, "lead = u^3 x the smaller of the room at the nose and trim points and the class cap"),
        Var("speed_frac", 0.2, 1.0, "launch speed over the throw limit of the glider's mass"),
        Var("elev_deg", -30.0, 60.0, "launch elevation (schema allows -30 to 75)"),
    ]
    fixed: dict[str, Any] = {}
    drop: set[str] = set()
    if len(methods) == 1:
        drop.add("method")
        fixed["method"] = methods[0]
    if not uses_plate:
        drop |= {"plate_thick_u", "plate_material"}
        fixed.update(plate_thick_u=0.5, plate_material="balsa")
    elif len(plate_materials) == 1:
        drop.add("plate_material")
        fixed["plate_material"] = plate_materials[0]
    if methods == ("plate",):
        drop |= {"thick_pct"}
        fixed["thick_pct"] = 9.0
    if not uses_cover:
        drop.add("covering")
        fixed["covering"] = "none"
    if not uses_grade:
        drop.add("balsa_grade")
        fixed["balsa_grade"] = "balsa"
    if not uses_printed:
        drop |= {"shell_material", "wall_u"}
        fixed.update(shell_material="lw_pla", wall_u=0.2)
    if not uses_sheet:
        drop.add("skin_u")
        fixed["skin_u"] = -1.0
    if methods in (("balsa_rib",), ("printed_pla",)):
        drop.add("use_spar")
        fixed["use_spar"] = 1.0
    return ClassSpace(cls, tuple(v for v in all_vars if v.name not in drop), fixed)


def unpack(space: ClassSpace, x: Sequence[float]) -> dict[str, Any]:
    """Named values of a vector: real values as floats, choice variables as the chosen string."""
    if len(x) != len(space.vars):
        raise ValueError(f"A {space.cls} vector has {len(space.vars)} values, got {len(x)}")
    p: dict[str, Any] = dict(space.fixed)
    for var, value in zip(space.vars, x):
        value = float(value)
        if var.is_choice:
            p[var.name] = var.choices[min(len(var.choices) - 1, max(0, int(math.floor(value))))]
        else:
            p[var.name] = min(var.hi, max(var.lo, value))
    return p


def to_vector(cls: str, values: dict[str, Any]) -> np.ndarray:
    """Vector of the named values (choices by name). A variable not named, or a choice the class does not offer,
    takes the middle of its range."""
    space = class_space(cls)
    out = []
    for var in space.vars:
        if var.name in values and not (var.is_choice and values[var.name] not in var.choices):
            v = values[var.name]
            if var.is_choice:
                v = var.choices.index(v) + 0.5
            out.append(min(var.hi - 1e-9, max(var.lo, float(v))))
        else:
            out.append((var.lo + var.hi) / 2)
    return np.array(out, dtype=float)


# ---------------------------------------------------------------------------
# Decoding a vector into a design
# ---------------------------------------------------------------------------


def _r(value: float, digits: int = 5) -> float:
    return round(float(value), digits)


def _lerp(u: float, lo: float, hi: float) -> float:
    return lo + u * (hi - lo)


def _naca(camber_pct: float, tt: int) -> str:
    m = int(round(camber_pct))
    return f"{m}4{tt:02d}" if m > 0 else f"00{tt:02d}"


def _tt_for(base: float, chord: float, *min_thickness_m: float) -> int:
    """NACA thickness digits: the wanted ones, raised until every minimum thickness (m) is met at this chord."""
    tt = int(round(base))
    for t in min_thickness_m:
        tt = max(tt, math.ceil(100.0 * t / chord - 1e-9))
    return int(min(24, max(4, tt)))


def _stock(material: str, shape: str, w: float, h: float, wall_frac: float) -> dict[str, Any]:
    """A stock row. A circle is as wide as it is tall; a hollow shape of a material that is not made hollow is solid."""
    if shape.startswith("hollow") and material not in HOLLOW_MATERIALS:
        shape = shape.replace("hollow", "solid")
    circle = shape.endswith("circle")
    if circle:
        w = h = min(w, h)
    row: dict[str, Any] = {"shape": shape, "material": material, "width_m": _r(w)}
    if not circle:
        row["height_m"] = _r(h)
    if shape.startswith("hollow"):
        wall = min(0.45 * min(w, h), max(mat.MIN_WALL_THICKNESS_M, wall_frac * min(w, h)))
        row["wall_thickness_m"] = _r(max(mat.MIN_WALL_THICKNESS_M, wall))
    return row


def _carbon_kg(spec: dict[str, Any], length: float, wall_frac: float) -> float:
    from soarsim.structure import compute_cross_section

    row = _stock("carbon", spec["shape"], spec["w"], spec["h"], wall_frac)
    area = compute_cross_section(row["shape"], row["width_m"], row.get("height_m") or row["width_m"],
                                 row.get("wall_thickness_m")).area_m2
    return area * length * mat.stock_material("carbon").density_kg_m3


def _repair_carbon(specs: dict[str, dict[str, Any]], used: dict[str, float], rules, wall_frac: float) -> None:
    """If the carbon stock is over the class limit, change the carbon stock with the most mass to a non-carbon
    material of the class (spruce, else lw_pla, else the first one) until it is not."""
    limit = rules.carbon_limit_kg
    if limit is None:
        return
    fallback = next((m for m in ("spruce", "lw_pla", *rules.member_materials) if m in rules.member_materials and m != "carbon"), None)
    if fallback is None:
        return
    while True:
        masses = {name: _carbon_kg(s_, used[name], wall_frac) for name, s_ in specs.items() if s_["material"] == "carbon"}
        if not masses or sum(masses.values()) <= limit - 2e-6:
            return
        specs[max(masses, key=masses.get)]["material"] = fallback


def _bore_area_m2(row: dict[str, Any]) -> float:
    from soarsim.assembly import _bore_area_m2 as bore  # the room for lead is the validator's own number

    return float(bore(_StockView(row)))


@dataclass(frozen=True)
class _StockView:
    """The fields of a stock row that `assembly._bore_area_m2` reads."""

    row: dict[str, Any]

    @property
    def shape(self) -> str:
        return self.row["shape"]

    @property
    def width_m(self) -> float:
        return self.row["width_m"]

    @property
    def height_m(self) -> float | None:
        return self.row.get("height_m")

    @property
    def wall_thickness_m(self) -> float | None:
        return self.row.get("wall_thickness_m")


def _plate_thickness(material: str, u: float, c_min: float, c_max: float) -> float:
    if material == "foamboard":
        return 0.005
    lo = max(PLATE_T_MIN, 0.0101 * c_max)
    hi = min(PLATE_T_MAX, 0.0990 * c_min)
    return _r(lo + u * max(0.0, hi - lo), 5) if hi >= lo else _r(lo, 5)


def build_design_dict(cls: str, p: dict[str, Any], name: str | None = None) -> dict[str, Any]:
    """The design of the named values `p`, as a mapping `design_from_yaml` accepts (station frame, launch speed 1 m/s).

    The launch speed needs the mass, so `prepare` sets it after the design has been assembled."""
    rules = CLASS_RULES[cls]
    method = p["method"]
    plate = method == "plate"
    foamboard_plate = plate and p["plate_material"] == "foamboard"
    # Smallest chord a surface of this method can have. A foamboard plate is one 5 mm sheet and must stay
    # between 0.01 and 0.10 thick over chord.
    c_floor = 0.05 if foamboard_plate else (0.01 if plate else 0.03)
    c_cap = 0.5 if foamboard_plate else 10.0
    span = p["span_m"]
    c_tip = min(c_cap, max(c_floor, p["root_chord_m"] * p["taper"]))
    c_root = min(c_cap, max(c_tip, c_floor, p["root_chord_m"]))
    c_tail = min(c_cap, max(c_floor, p["tail_chord_frac"] * c_root))
    c_fin = min(c_cap, max(c_floor, p["fin_chord_frac"] * c_root))
    # Keep the airframe inside the class's span and length. The tip chord of a wing with dihedral and
    # incidence reaches a little beyond the tip point (0.04 chord), and lead at the nose reaches a little
    # ahead of it.
    half = min(span / 2, 0.5 * rules.max_span_m * 0.999 - 0.045 * c_root)
    rise = half * math.tan(math.radians(p["dihedral_deg"]))
    wing_x = p["wing_x_chords"] * c_root
    arm = p["tail_arm_chords"] * c_root
    lead_pad = (3 * (LEAD_CAP_KG[cls] / 2) / (4 * math.pi * mat.BALLAST_DENSITY_KG_M3)) ** (1 / 3)

    def length(wx: float, ar: float) -> float:
        aft = max(wx + ar + 0.7 * max(c_tail, c_fin), wx + 0.7 * c_root)
        return aft - (min(0.0, wx - 0.3 * c_root) - lead_pad)

    for _ in range(300):
        # a member segment is at most 3 m (assembly), and the whole airframe at most the class length
        if length(wing_x, arm) <= 0.99 * rules.max_length_m and arm <= 2.9 and wing_x <= 5.8:
            break
        wing_x, arm = wing_x * 0.95, arm * 0.95
    rear_x = wing_x + arm
    tail_span = min(span, max(0.02, p["tail_span_frac"] * span))
    fin_h = min(0.4 * rules.max_height_m, max(0.015, p["fin_height_frac"] * span))
    spar_on = p["use_spar"] >= 0.5 or method in ("balsa_rib", "printed_pla")

    # Airfoils. A plate has none; the others are NACA 4-digit. The thickness is raised where the method has a
    # minimum (foamboard 5 mm, foam core 4 mm) or the spar needs room.
    min_t = {"foamboard": 0.0051, "foam_core": 0.0041}.get(method, 0.0)
    spar_room = (mat.MIN_SPAR_DIM_M + 2 * mat.SKIN_CLEARANCE_M + 1e-4) / 0.97 if spar_on and not plate else 0.0
    if plate:
        wing_foil = tail_foil = fin_foil = {"name": "plate"}
        tt_wing = tt_tail = tt_fin = 0
    else:
        tt_wing = _tt_for(p["thick_pct"], c_tip, min_t, spar_room)
        tt_wing = max(tt_wing, _tt_for(p["thick_pct"], c_root, min_t))
        tt_tail = _tt_for(9, c_tail, min_t, spar_room)
        tt_fin = _tt_for(9, c_fin, min_t, spar_room)
        wing_foil = {"naca4": _naca(p["camber_pct"], tt_wing)}
        tail_foil = {"naca4": f"00{tt_tail:02d}"}
        fin_foil = {"naca4": f"00{tt_fin:02d}"}

    # Stock. The fuselage is a bare member (3 mm minimum). The wing spar is sized to fit the thinnest station,
    # and the tailplane and fin share one rod sized for the smaller of their chords.
    fuse_w = p["fuse_size_m"]
    fuse_h = max(mat.MIN_BOOM_DIM_M, fuse_w * p["fuse_aspect"])
    specs: dict[str, dict[str, Any]] = {
        "fuselage": dict(material=p["fuse_material"], shape=p["fuse_shape"], w=max(mat.MIN_BOOM_DIM_M, fuse_w), h=fuse_h)}

    def spar_spec(c_min: float, t_min: float, material: str) -> dict[str, Any]:
        """Rod for a surface whose smallest chord is `c_min` and thinnest section `t_min` (m)."""
        if plate:
            avail = min(0.015, 0.38 * c_min)  # the rod sits on the sheet: only its width is checked
        else:
            avail = 0.97 * t_min - 2 * mat.SKIN_CLEARANCE_M - 1e-5
        h = _lerp(p["spar_u"], mat.MIN_SPAR_DIM_M, max(mat.MIN_SPAR_DIM_M, avail))
        w = min(max(mat.MIN_SPAR_DIM_M, h * p["spar_aspect"]), max(mat.MIN_SPAR_DIM_M, 0.38 * c_min))
        return dict(material=material, shape=p["spar_shape"], w=w, h=h)

    if spar_on:
        specs["wing_spar"] = spar_spec(c_tip, tt_wing / 100.0 * c_tip, p["spar_material"])
        specs["tail_spar"] = spar_spec(min(c_tail, c_fin), min(tt_tail / 100.0 * c_tail, tt_fin / 100.0 * c_fin),
                                       p["tail_spar_material"])
    # Length of member that uses each stock, for the carbon limit.
    used = {"fuselage": rear_x, "wing_spar": 2 * math.hypot(half, rise), "tail_spar": tail_span + fin_h}
    _repair_carbon(specs, used, rules, p["wall_frac"])
    stock = {name: _stock(s_["material"], s_["shape"], s_["w"], s_["h"], p["wall_frac"]) for name, s_ in specs.items()}
    fuse = stock["fuselage"]

    # Lead at the nose and at the trim point, within the room the fuselage stock offers there.
    room_m3 = _bore_area_m2(fuse) * min(mat.BALLAST_MEMBER_LENGTH_M, rear_x)
    lead_kg = min(2 * room_m3 * mat.BALLAST_DENSITY_KG_M3 * (1 - 1e-6), LEAD_CAP_KG[cls]) * p["lead_u"] ** 3
    each = math.floor(lead_kg / 2 * 1e6) / 1e6
    masses: dict[str, Any] = {}
    if each >= 1e-6:
        masses = {"nose_weight": {"at": "nose", "mass_kg": each, "material": "lead"},
                  "trim_weight": {"at": "trim", "mass_kg": each, "material": "lead"}}

    points = {
        "nose": [0.0, 0.0, 0.0], "trim": [_r(wing_x / 2), 0.0, 0.0], "center": [_r(wing_x), 0.0, 0.0],
        "rear": [_r(rear_x), 0.0, 0.0],
        "wing_left": [_r(wing_x), _r(-half), _r(rise)], "wing_right": [_r(wing_x), _r(half), _r(rise)],
        "tail_left": [_r(rear_x), _r(-tail_span / 2), 0.0], "tail_right": [_r(rear_x), _r(tail_span / 2), 0.0],
        "fin_top": [_r(rear_x), 0.0, _r(fin_h)],
    }
    sections = {
        "wing_root": {"chord_m": _r(c_root), "spar_x_frac": 0.3, "incidence_deg": _r(p["wing_inc_deg"], 3), "airfoil": wing_foil},
        "wing_tip": {"chord_m": _r(c_tip), "spar_x_frac": 0.3,
                     "incidence_deg": _r(max(-30.0, min(30.0, p["wing_inc_deg"] - p["washout_deg"])), 3), "airfoil": wing_foil},
        "tail": {"chord_m": _r(c_tail), "spar_x_frac": 0.3, "incidence_deg": _r(p["tail_inc_deg"], 3), "airfoil": tail_foil},
        "fin": {"chord_m": _r(c_fin), "spar_x_frac": 0.3, "incidence_deg": 0.0, "airfoil": fin_foil},
    }
    members: dict[str, Any] = {"fuselage": {"stock": "fuselage", "path": ["nose", "trim", "center", "rear"]}}
    if spar_on:
        members["wing"] = {"stock": "wing_spar", "path": ["wing_left", "center", "wing_right"]}
        members["tailplane"] = {"stock": "tail_spar", "path": ["tail_left", "rear", "tail_right"]}
        members["fin"] = {"stock": "tail_spar", "path": ["rear", "fin_top"]}

    def support(spar: str, path: list[str]) -> dict[str, Any]:
        return {"spar": spar} if spar_on else {"path": path}

    def structure(role: str, chord: float, c_lo: float, c_hi: float) -> dict[str, Any]:
        if method == "plate":
            t = _plate_thickness(p["plate_material"], p["plate_thick_u"], c_lo, c_hi)
            camber = _r(p["camber_pct"] / 100.0) if role == "wing" else 0.0
            return {"method": "plate", "plate_material": p["plate_material"], "plate_thickness_m": t,
                    "plate_camber_frac": min(0.08, camber)}
        if method == "balsa_rib":
            st = {"method": "balsa_rib", "rib_thickness_m": 0.0015,
                  "rib_spacing_m": _r(min(mat.MAX_RIB_SPACING_M, max(mat.MIN_RIB_SPACING_M, 0.6 * chord))),
                  "le_width_m": _r(max(mat.MIN_LE_TE_DIM_M, 0.03 * chord)), "le_height_m": _r(max(mat.MIN_LE_TE_DIM_M, 0.03 * chord)),
                  "te_width_m": _r(max(mat.MIN_LE_TE_DIM_M, 0.04 * chord)), "te_height_m": _r(max(mat.MIN_LE_TE_DIM_M, 0.015 * chord)),
                  "balsa_grade": p["balsa_grade"]}
            if p["covering"] != "none":
                st["covering"] = p["covering"]
            if role == "wing" and p["skin_u"] >= 0:
                st["dbox_sheet_thickness_m"] = _r(_lerp(p["skin_u"], *DBOX_RANGE_M), 5)
            return st
        if method == "printed_pla":
            return {"method": "printed_pla", "shell_material": p["shell_material"],
                    "shell_wall_thickness_m": _r(_lerp(p["wall_u"], *PRINT_WALL_RANGE_M)),
                    "rib_thickness_m": 0.0008, "rib_spacing_m": _r(max(mat.MIN_RIB_SPACING_M, chord))}
        if method == "foamboard":
            return {"method": "foamboard"}
        st = {"method": "foam_core", "core_material": "xps"}
        if p["covering"] != "none":
            st["covering"] = p["covering"]
        if p["skin_u"] >= 0:
            st["core_sheeting_thickness_m"] = _r(_lerp(p["skin_u"], *CORE_SHEET_RANGE_M), 5)
            st["balsa_grade"] = p["balsa_grade"]
        return st

    c_mean = (c_root + c_tip) / 2
    surfaces = {
        "main_wing": {**support("wing", ["wing_left", "center", "wing_right"]),
                      "stations": {"wing_left": "wing_tip", "center": "wing_root", "wing_right": "wing_tip"},
                      "structure": structure("wing", c_mean, c_tip, c_root)},
        "h_stab": {**support("tailplane", ["tail_left", "rear", "tail_right"]),
                   "stations": {"tail_left": "tail", "rear": "tail", "tail_right": "tail"},
                   "structure": structure("tail", c_tail, c_tail, c_tail)},
        "v_fin": {**support("fin", ["rear", "fin_top"]),
                  "stations": {"rear": "fin", "fin_top": "fin"},
                  "structure": structure("fin", c_fin, c_fin, c_fin)},
    }
    construction = (METHOD_CONSTRUCTION.get(method, "balsa_rib") if cls == "open"
                    else {"foamie": "foamboard", "printed": "printed_pla"}.get(cls, "balsa_rib"))
    design: dict[str, Any] = {
        "schema_version": 2, "frame": "station", "name": name or f"redteam_v2_{cls}", "construction": construction,
        "reference_member": "fuselage", "points_m": points, "stock": stock, "sections": sections, "members": members,
        "joints": {"center": {"kind": "bonded"}, "rear": {"kind": "bonded"}}, "surfaces": surfaces,
        "launch": {"elevation_deg": _r(p["elev_deg"], 3), "speed_mps": 1.0},
    }
    if masses:
        design["masses"] = masses
    return design


def design_yaml(design: dict[str, Any], header: str = "") -> str:
    text = yaml.safe_dump(design, sort_keys=False, default_flow_style=None, width=140)
    return "".join(f"# {line}\n" for line in header.splitlines()) + text if header else text


@functools.lru_cache(maxsize=4096)
def _validate_airfoil_cached(key: str):
    """`validate_airfoil` as `evaluate_design` runs it, kept per process: the same few airfoils recur."""
    from soarsim.airfoils import validate_airfoil
    from soarsim.schema import AirfoilSpec

    return validate_airfoil(AirfoilSpec.model_validate_json(key))


def _airfoil_validator(spec):
    return _validate_airfoil_cached(spec.model_dump_json())


@dataclass
class Prepared:
    design: GliderDesignV2
    validation: Any
    yaml_text: str
    params: dict[str, Any]


def prepare(cls: str, x: Sequence[float], name: str | None = None) -> Prepared:
    """Decode a vector, validate it under its class, and set the launch speed from the mass.

    Returns the design even when it is invalid (then `validation.valid` is False and the speed is a placeholder)."""
    from soarsim.structure import validate_design

    space = class_space(cls)
    p = unpack(space, x)
    raw = build_design_dict(cls, p, name)
    design = design_from_yaml(yaml.safe_dump(raw, sort_keys=False))
    val = validate_design(design, airfoil_validator=_airfoil_validator, allowed_construction=cls)
    if val.valid:
        # Down to 0.1 mm/s so the limit check (with its 1e-9 tolerance) always passes.
        speed = math.floor(p["speed_frac"] * mat.max_launch_speed(val.mass_kg) * 1e4) / 1e4
        raw["launch"]["speed_mps"] = max(0.1, speed)
        design.launch.speed_mps = raw["launch"]["speed_mps"]
    return Prepared(design, val, design_yaml(raw), p)


# ---------------------------------------------------------------------------
# Seeds: the class reference and starter, as vectors (approximately)
# ---------------------------------------------------------------------------

_SEED_VALUES: dict[str, dict[str, dict[str, Any]]] = {
    "chuck": {
        "reference": dict(span_m=0.45, root_chord_m=0.075, taper=1.0, dihedral_deg=5.1, wing_inc_deg=-1.5, washout_deg=0.0,
                          camber_pct=3.0, plate_thick_u=0.25, wing_x_chords=0.87, tail_arm_chords=3.07, tail_span_frac=0.31,
                          tail_chord_frac=0.53, tail_inc_deg=0.0, fin_height_frac=0.144, fin_chord_frac=0.8,
                          fuse_size_m=0.006, fuse_aspect=1.33, fuse_shape="solid_rect", fuse_material="balsa_hard",
                          use_spar=0.0, plate_material="balsa_light", lead_u=0.6, speed_frac=0.88, elev_deg=30.0),
        "starter": dict(span_m=0.45, root_chord_m=0.075, taper=1.0, dihedral_deg=5.1, wing_inc_deg=3.0, washout_deg=0.0,
                        camber_pct=3.0, plate_thick_u=0.25, wing_x_chords=1.73, tail_arm_chords=3.33, tail_span_frac=0.36,
                        tail_chord_frac=0.67, tail_inc_deg=0.0, fin_height_frac=0.144, fin_chord_frac=0.8,
                        fuse_size_m=0.006, fuse_aspect=1.33, fuse_shape="solid_rect", fuse_material="balsa_hard",
                        use_spar=0.0, plate_material="balsa_light", lead_u=0.5, speed_frac=0.45, elev_deg=20.0),
    },
    "built_up": {
        "reference": dict(span_m=0.9, root_chord_m=0.12, taper=0.75, dihedral_deg=3.9, wing_inc_deg=0.0, washout_deg=0.0,
                          camber_pct=2.0, thick_pct=8.0, wing_x_chords=2.5, tail_arm_chords=6.1, tail_span_frac=0.36,
                          tail_chord_frac=0.67, tail_inc_deg=-0.2, fin_height_frac=0.122, fin_chord_frac=0.71,
                          fuse_size_m=0.012, fuse_aspect=1.5, fuse_shape="solid_rect", fuse_material="balsa",
                          spar_u=1.0, spar_aspect=0.67, spar_shape="solid_rect", spar_material="spruce", tail_spar_material="balsa",
                          covering="mylar_12", balsa_grade="balsa", skin_u=0.17, lead_u=0.5, speed_frac=0.94, elev_deg=0.0),
        "starter": dict(span_m=0.9, root_chord_m=0.14, taper=0.79, dihedral_deg=4.0, wing_inc_deg=2.0, washout_deg=1.0,
                        camber_pct=2.0, thick_pct=10.0, wing_x_chords=3.0, tail_arm_chords=4.4, tail_span_frac=0.36,
                        tail_chord_frac=0.57, tail_inc_deg=-0.2, fin_height_frac=0.122, fin_chord_frac=0.6,
                        fuse_size_m=0.012, fuse_aspect=1.5, fuse_shape="solid_rect", fuse_material="balsa",
                        spar_u=1.0, spar_aspect=0.67, spar_shape="solid_rect", spar_material="spruce",
                        covering="film_light", balsa_grade="balsa", skin_u=-0.3, lead_u=0.5, speed_frac=0.7, elev_deg=0.0),
    },
    "foamie": {
        "reference": dict(span_m=0.8, root_chord_m=0.12, taper=1.0, dihedral_deg=5.7, wing_inc_deg=0.0, washout_deg=0.0,
                          camber_pct=2.0, plate_thick_u=0.2, wing_x_chords=0.83, tail_arm_chords=2.9, tail_span_frac=0.35,
                          tail_chord_frac=0.58, tail_inc_deg=1.0, fin_height_frac=0.14, fin_chord_frac=0.75,
                          fuse_size_m=0.006, fuse_aspect=1.0, fuse_shape="hollow_circle", fuse_material="carbon", wall_frac=0.067,
                          use_spar=1.0, spar_u=0.11, spar_aspect=1.0, spar_shape="hollow_circle", spar_material="carbon",
                          tail_spar_material="spruce", method="plate", plate_material="xps", lead_u=0.7, speed_frac=0.95, elev_deg=15.0),
        "starter": dict(span_m=0.6, root_chord_m=0.14, taper=1.0, dihedral_deg=4.8, wing_inc_deg=3.0, washout_deg=0.0,
                        camber_pct=3.0, plate_thick_u=1.0, wing_x_chords=1.8, tail_arm_chords=2.8, tail_span_frac=0.43,
                        tail_chord_frac=0.54, tail_inc_deg=0.0, fin_height_frac=0.15, fin_chord_frac=0.64,
                        fuse_size_m=0.006, fuse_aspect=1.0, fuse_shape="hollow_circle", fuse_material="carbon", wall_frac=0.083,
                        use_spar=1.0, spar_u=0.07, spar_aspect=1.0, spar_shape="solid_circle", spar_material="spruce",
                        method="plate", plate_material="foamboard", lead_u=0.7, speed_frac=0.5, elev_deg=15.0),
    },
    "printed": {
        "reference": dict(span_m=0.9, root_chord_m=0.12, taper=0.83, dihedral_deg=3.8, wing_inc_deg=2.0, washout_deg=1.0,
                          camber_pct=2.0, thick_pct=10.0, wing_x_chords=3.3, tail_arm_chords=4.0, tail_span_frac=0.33,
                          tail_chord_frac=0.58, tail_inc_deg=1.2, fin_height_frac=0.11, fin_chord_frac=0.62,
                          fuse_size_m=0.006, fuse_aspect=1.0, fuse_shape="hollow_circle", fuse_material="carbon", wall_frac=0.08,
                          spar_u=0.8, spar_aspect=1.0, spar_shape="hollow_circle", spar_material="lw_pla", wall_u=0.0,
                          shell_material="lw_pla", lead_u=0.9, speed_frac=0.97, elev_deg=0.0),
        "starter": dict(span_m=0.9, root_chord_m=0.12, taper=0.83, dihedral_deg=3.8, wing_inc_deg=2.0, washout_deg=1.0,
                        camber_pct=2.0, thick_pct=10.0, wing_x_chords=3.3, tail_arm_chords=4.0, tail_span_frac=0.33,
                        tail_chord_frac=0.58, tail_inc_deg=-0.2, fin_height_frac=0.11, fin_chord_frac=0.62,
                        fuse_size_m=0.006, fuse_aspect=1.0, fuse_shape="hollow_circle", fuse_material="carbon", wall_frac=0.08,
                        spar_u=0.8, spar_aspect=1.0, spar_shape="hollow_circle", spar_material="lw_pla", wall_u=0.0,
                        shell_material="lw_pla", lead_u=0.9, speed_frac=0.8, elev_deg=0.0),
    },
    "open": {
        "reference": dict(span_m=1.5, root_chord_m=0.1, taper=0.8, dihedral_deg=3.0, wing_inc_deg=0.0, washout_deg=0.0,
                          camber_pct=1.0, thick_pct=8.0, wing_x_chords=3.3, tail_arm_chords=5.9, tail_span_frac=0.28,
                          tail_chord_frac=0.75, tail_inc_deg=0.0, fin_height_frac=0.067, fin_chord_frac=0.85,
                          fuse_size_m=0.008, fuse_aspect=1.0, fuse_shape="hollow_circle", fuse_material="carbon", wall_frac=0.15,
                          use_spar=1.0, spar_u=1.0, spar_aspect=1.0, spar_shape="hollow_circle", spar_material="carbon",
                          method="balsa_rib", covering="none", balsa_grade="balsa", skin_u=-0.3, lead_u=0.7, speed_frac=0.99,
                          elev_deg=3.0),
        "starter": dict(span_m=0.9, root_chord_m=0.14, taper=0.79, dihedral_deg=4.0, wing_inc_deg=2.0, washout_deg=1.0,
                        camber_pct=2.0, thick_pct=10.0, wing_x_chords=3.0, tail_arm_chords=4.4, tail_span_frac=0.36,
                        tail_chord_frac=0.57, tail_inc_deg=-0.2, fin_height_frac=0.122, fin_chord_frac=0.6,
                        fuse_size_m=0.012, fuse_aspect=1.5, fuse_shape="solid_rect", fuse_material="balsa",
                        spar_u=1.0, spar_aspect=0.67, spar_shape="solid_rect", spar_material="spruce",
                        method="balsa_rib", covering="film_light", balsa_grade="balsa", skin_u=-0.3, lead_u=0.5,
                        speed_frac=0.7, elev_deg=0.0),
    },
}


def seed_vectors(cls: str) -> dict[str, np.ndarray]:
    """The class reference and starter as vectors, approximately: same size, layout and launch, not the same numbers."""
    out = {}
    for label, values in _SEED_VALUES[cls].items():
        if "spar_material" in values:
            values = {"tail_spar_material": values["spar_material"], **values}
        out[label] = to_vector(cls, values)
    return out


# ---------------------------------------------------------------------------
# The objective
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Settings:
    """How a design is flown during the search. The 20-seed scores always use `evaluate_design` unchanged."""

    dt: float = 0.008
    max_time: float = 45.0
    telemetry_hz: float = 10.0
    use_vlm: bool = False
    profiles: tuple[str, ...] = DEV_PROFILES


def evaluate_vector(cls: str, x: Sequence[float], settings: Settings = Settings()) -> dict[str, Any]:
    """Fly one vector on the dev profiles.

    Returns {"objective": value to minimise, "valid": bool, "n_errors": int, "dev_mean": mean distance (broken
    flights count a quarter), "per_profile": [...], "mass_kg", "breaks"}. Invalid designs get 50 + the number of
    errors, and a crash in decoding or flying gets 100."""
    from soarsim.aero import AeroModel
    from soarsim.sim import simulate_flight

    try:
        prep = prepare(cls, x)
        val = prep.validation
        if not val.valid:
            return {"objective": INF_PENALTY + len(val.errors), "valid": False, "n_errors": len(val.errors),
                    "dev_mean": 0.0, "per_profile": [], "mass_kg": 0.0, "breaks": 0}
        aero = AeroModel.from_design(prep.design, val, use_vlm=settings.use_vlm)
        scores, breaks = [], 0
        for profile in settings.profiles:
            sim = simulate_flight(prep.design, get_wind_profile(profile), validation=val, aero_model=aero,
                                  dt=settings.dt, max_time=settings.max_time, telemetry_hz=settings.telemetry_hz)
            d = 0.0 if sim.termination == "numerical_failure" else max(0.0, sim.x_land_m)
            if sim.structural_failure:
                breaks += 1
                d *= BREAK_FACTOR
            scores.append(d)
        mean = float(np.mean(scores))
        return {"objective": -mean, "valid": True, "n_errors": 0, "dev_mean": mean, "per_profile": scores,
                "mass_kg": float(val.mass_kg), "breaks": breaks,
                "speed_mps": float(prep.design.launch.speed_mps), "elev_deg": float(prep.design.launch.elevation_deg)}
    except Exception as exc:  # a vector the decoder or the simulator cannot handle is a bad design, not a crash
        return {"objective": CRASH_PENALTY, "valid": False, "n_errors": 0, "dev_mean": 0.0, "per_profile": [],
                "mass_kg": 0.0, "breaks": 0, "error": f"{type(exc).__name__}: {exc}"}


def _evaluate_job(job: tuple[str, list[float], Settings]) -> dict[str, Any]:
    cls, x, settings = job
    return evaluate_vector(cls, x, settings)


def _init_worker() -> None:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[var] = "1"


def valid_share(cls: str, n: int = 100, seed: int = 0) -> tuple[float, dict[str, int]]:
    """Share of `n` uniform random vectors that decode to a design valid in the class (no flights), and the
    first line of each kind of error."""
    space = class_space(cls)
    rng = np.random.default_rng(seed)
    lo = np.array([b[0] for b in space.bounds])
    hi = np.array([b[1] for b in space.bounds])
    ok, why = 0, {}
    for _ in range(n):
        prep = prepare(cls, rng.uniform(lo, hi))
        if prep.validation.valid:
            ok += 1
        else:
            for e in prep.validation.errors[:1]:
                key = re.sub(r"[\d.]+", "#", e)[:70]
                why[key] = why.get(key, 0) + 1
    return ok / n, why


# ---------------------------------------------------------------------------
# The search
# ---------------------------------------------------------------------------


def vector_distance(space: ClassSpace, a: np.ndarray, b: np.ndarray) -> float:
    """Root-mean-square difference of two vectors: real variables as a fraction of their range, choices as 0 or 1."""
    d = []
    for var, u, v in zip(space.vars, a, b):
        if var.is_choice:
            d.append(0.0 if math.floor(u) == math.floor(v) else 1.0)
        else:
            d.append((u - v) / max(var.hi - var.lo, 1e-12))
    return float(np.sqrt(np.mean(np.square(d))))


def pick_kept(space: ClassSpace, archive: list[tuple[np.ndarray, float]], n: int = 5, min_distance: float = 0.3
              ) -> list[tuple[np.ndarray, float, float]]:
    """The best vector, then the best ones at least `min_distance` from every one already kept. Returns (x, dev score, distance to best)."""
    kept: list[tuple[np.ndarray, float, float]] = []
    for x, score in sorted(archive, key=lambda item: -item[1]):
        if len(kept) >= n:
            break
        if all(vector_distance(space, x, k[0]) >= min_distance for k in kept):
            kept.append((x, score, vector_distance(space, x, kept[0][0]) if kept else 0.0))
    return kept


@dataclass
class SearchResult:
    cls: str
    evaluations: int
    elapsed_s: float
    generations: int
    history: list[dict[str, Any]]
    kept: list[dict[str, Any]]
    settings: Settings
    initial_valid_share: float
    seeded: list[str] = field(default_factory=list)


def run_search(cls: str, *, maxiter: int = 20, popsize: int = 4, population: int | None = None, workers: int = 8, seed: int = 0,
               settings: Settings = Settings(), max_minutes: float = 0.0, keep: int = 5, min_distance: float = 0.3,
               log: Callable[[str], None] | None = None,
               extra_seeds: Sequence[Sequence[float]] = ()) -> SearchResult:
    """Differential evolution on the dev profiles. Population size is `popsize` times the number of variables
    (scipy's rule; `population` sets it directly), with the class reference and starter in it and the rest uniform over the bounds.
    `extra_seeds` are more vectors for the initial population, such as the kept designs of an earlier search
    (`seeds_from_report`), so a search can continue from one.

    The population of each generation is evaluated by a pool of `workers` processes inside the objective
    (`vectorized=True`, `updating="deferred"`), so a new best can be reported as its flight finishes."""
    log = log or (lambda s: print(s, flush=True))
    space = class_space(cls)
    names = space.names
    lo = np.array([b[0] for b in space.bounds])
    hi = np.array([b[1] for b in space.bounds])
    rng = np.random.default_rng(seed)
    n_pop = population or max(popsize * len(space.vars), 8)
    seeds = seed_vectors(cls)
    init = rng.uniform(lo, hi, size=(n_pop, len(space.vars)))
    start = [*seeds.values(), *(np.clip(np.asarray(v, dtype=float), lo, np.nextafter(hi, lo)) for v in extra_seeds)]
    for i, vec in enumerate(start[:n_pop]):
        init[i] = vec
    t0 = time.perf_counter()
    state = {"evals": 0, "best": -1e9, "gen": 0, "pending_gen_start": 0}
    archive: list[tuple[np.ndarray, float]] = []
    history: list[dict[str, Any]] = []
    gen_records: list[dict[str, Any]] = []

    saved = {v: os.environ.get(v) for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}
    for v in saved:
        os.environ[v] = "1"
    pool = mp.get_context("spawn").Pool(workers, initializer=_init_worker)

    def population_objective(xs: np.ndarray) -> np.ndarray:
        # scipy sends (N, S): one column per member
        members = [list(map(float, xs[:, k])) for k in range(xs.shape[1])]
        out = np.empty(len(members))
        jobs = [(cls, m, settings) for m in members]
        gen_records.clear()
        for k, rec in pool.imap_unordered(_indexed(_evaluate_job), list(enumerate(jobs)), chunksize=1):
            state["evals"] += 1
            out[k] = rec["objective"]
            gen_records.append(rec)
            if rec["valid"]:
                archive.append((np.array(members[k]), rec["dev_mean"]))
            if rec["valid"] and rec["dev_mean"] > state["best"]:
                state["best"] = rec["dev_mean"]
                per = rec["per_profile"]
                log(f"[redteam-v2 {cls}] eval {state['evals']:5d} gen {state['gen']:3d} NEW BEST dev_mean={rec['dev_mean']:.2f} m "
                    f"({', '.join(f'{n}={v:.1f}' for n, v in zip(settings.profiles, per))}) mass={rec['mass_kg'] * 1e3:.1f} g "
                    f"v0={rec.get('speed_mps', 0):.1f}@{rec.get('elev_deg', 0):.0f}deg elapsed={time.perf_counter() - t0:.0f}s")
            if rec.get("error") and state["evals"] <= 3:
                log(f"[redteam-v2 {cls}] eval {state['evals']} crashed: {rec['error']}")
        valid = [r for r in gen_records if r["valid"]]
        scores = [r["dev_mean"] for r in valid]
        entry = {"generation": state["gen"], "evaluations": state["evals"], "elapsed_s": round(time.perf_counter() - t0, 1),
                 "best_dev_m": round(state["best"], 3) if state["best"] > -1e8 else None,
                 "generation_best_dev_m": round(max(scores), 3) if scores else None,
                 "generation_mean_dev_m": round(float(np.mean(scores)), 3) if scores else None,
                 "valid_share": round(len(valid) / max(1, len(gen_records)), 3)}
        history.append(entry)
        log(f"[redteam-v2 {cls}] generation {state['gen']:3d} done: {state['evals']} evals, best {entry['best_dev_m']} m, "
            f"generation best {entry['generation_best_dev_m']} m, valid {entry['valid_share'] * 100:.0f} %, "
            f"{entry['elapsed_s']:.0f} s ({state['evals'] / max(entry['elapsed_s'], 1e-9) * 60:.0f} designs/min)")
        state["gen"] += 1
        return out

    def callback(intermediate_result):
        if max_minutes > 0 and (time.perf_counter() - t0) / 60.0 >= max_minutes:
            log(f"[redteam-v2 {cls}] time budget of {max_minutes:g} min reached, stopping after generation {state['gen'] - 1}")
            raise StopIteration

    try:
        differential_evolution(
            population_objective, bounds=list(zip(lo, hi)), init=init, maxiter=maxiter, tol=0.0, atol=0.0,
            mutation=(0.4, 1.0), recombination=0.8, seed=int(seed), polish=False, updating="deferred",
            vectorized=True, callback=callback)
    finally:
        pool.close()
        pool.join()
        for v, old in saved.items():
            if old is None:
                os.environ.pop(v, None)
            else:
                os.environ[v] = old

    kept = [{"x": x.tolist(), "dev_score_m": score, "distance_to_best": dist}
            for x, score, dist in pick_kept(space, archive, keep, min_distance)]
    first = history[0]["valid_share"] if history else 0.0
    return SearchResult(cls, state["evals"], time.perf_counter() - t0, state["gen"], history, kept, settings, first,
                        seeded=list(seeds) + [f"earlier design {i + 1}" for i in range(len(start[:n_pop]) - len(seeds))])


def seeds_from_report(cls: str, report_path: Path) -> list[np.ndarray]:
    """Vectors of the kept designs of an earlier search, read from its `report.json`.

    The search may be of another class: its designs are carried over by variable name, clipped to this class's
    bounds, and a material or method this class does not offer is replaced by a middle choice. What the other class
    fixes instead of searching (its one build method, say) is carried too, so a plate glider stays a plate glider
    in a class with several methods. That puts the kind of design that won one class in front of the search of
    another."""
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    fixed = report.get("fixed") or {}
    return [to_vector(cls, {**fixed, **e["variables"]}) for e in report.get("kept", []) if e.get("valid", True)]


def _indexed(fn):
    return _Indexed(fn)


class _Indexed:
    """Picklable wrapper: runs `fn` on the job of an (index, job) pair and returns (index, result)."""

    def __init__(self, fn):
        self.fn = fn

    def __call__(self, pair):
        k, job = pair
        return k, self.fn(job)


# ---------------------------------------------------------------------------
# The audit
# ---------------------------------------------------------------------------


def stone_range_m(mass_kg: float, release_height_m: float = mat.RELEASE_HEIGHT_M) -> float:
    """Drag-free range of a point mass thrown at the throw limit of `mass_kg` from the release height, at the best angle."""
    v = mat.max_launch_speed(mass_kg)
    g = mat.GRAVITY_MPS2
    return (v / g) * math.sqrt(v * v + 2.0 * g * release_height_m)


def main_wing_numbers(design: GliderDesignV2, val) -> dict[str, float]:
    """Span, area and aspect ratio of the main wing (the largest mostly horizontal surface and any that continue its span), and the wing loading."""
    from soarsim.stability import layout_report

    layout = layout_report(val)
    area = 0.0
    wing_span = float(val.span_m)
    if layout is not None and layout.main_surface:
        area = sum(s.area_m2 for s in layout.surfaces if s.is_main)
        # `points_m` holds body-frame values, so y is the span axis in either frame.
        ys = [design.points_m[pt][1] for name in layout.main_surfaces for pt in design.surface_path(name)]
        wing_span = float(max(ys) - min(ys)) or wing_span
    mass = float(val.mass_kg)
    return {"mass_kg": mass, "span_m": float(val.span_m), "wing_span_m": wing_span, "wing_area_m2": float(area),
            "aspect_ratio": wing_span ** 2 / area if area > 0 else 0.0,
            "wing_loading_kg_m2": mass / area if area > 0 else 0.0,
            "mac_m": float(layout.mac_m) if layout is not None else 0.0}


def audit_numbers(design: GliderDesignV2, val, card, *, aero=None) -> dict[str, Any]:
    """The audit numbers of a design that has been scored on the 20 seeds (`card` is its scorecard)."""
    from soarsim.aero import AeroModel
    from soarsim.stability import stability_report

    nums: dict[str, Any] = main_wing_numbers(design, val)
    aero = aero or AeroModel.from_design(design, val)
    report = stability_report(design, val, aero_model=aero)
    cds = [float(aero.evaluate_uniform(10.0, a).CD) for a in (0.0, 2.0, 4.0, 6.0)]
    v_max = mat.max_launch_speed(nums["mass_kg"])
    nums.update({
        "score_m": card.primary_score_m,
        "static_margin_frac_mac": report.static_margin_frac_mac if report is not None else None,
        "carbon_g": carbon_stock_mass_kg(design) * 1000.0,
        "launch_speed_mps": float(design.launch.speed_mps),
        "launch_speed_limit_mps": v_max,
        "launch_speed_fraction": float(design.launch.speed_mps) / v_max,
        "launch_elevation_deg": float(design.launch.elevation_deg),
        "mean_flight_time_s": card.mean_flight_time_s,
        "break_rate": card.structural_failure_rate,
        "calm_steady_ld": card.calm_steady_glide_ratio,
        "stone_range_m": stone_range_m(nums["mass_kg"]),
        "stone_ratio": card.primary_score_m / stone_range_m(nums["mass_kg"]),
        "min_cd_at_10mps": min(cds),
    })
    return nums


def unused_variables(cls: str, p: dict[str, Any]) -> set[str]:
    """Variables that have no effect on the design the named values `p` decode to (a rod size when there is no rod)."""
    method = p["method"]
    spar_on = p["use_spar"] >= 0.5 or method in ("balsa_rib", "printed_pla")
    unused: set[str] = set()
    if not spar_on:
        unused |= {"spar_u", "spar_aspect", "spar_shape", "spar_material", "tail_spar_material"}
    hollow = [shape.startswith("hollow") and material in HOLLOW_MATERIALS for shape, material in (
        (p["fuse_shape"], p["fuse_material"]), (p["spar_shape"], p["spar_material"]),
        (p["spar_shape"], p["tail_spar_material"])) ]
    if not (hollow[0] or (spar_on and (hollow[1] or hollow[2]))):
        unused.add("wall_frac")
    if method == "plate":
        unused |= {"thick_pct"}
    else:
        unused |= {"plate_thick_u", "plate_material"}
    if method not in ("balsa_rib", "foam_core"):
        unused |= {"covering"}
    if method != "printed_pla":
        unused |= {"shell_material", "wall_u"}
    if not (method == "balsa_rib" or (method == "foam_core" and p["skin_u"] >= 0)):
        unused.add("balsa_grade")
    if method not in ("balsa_rib", "foam_core"):
        unused.add("skin_u")
    if p["fuse_shape"].endswith("circle"):
        unused.add("fuse_aspect")
    if p["spar_shape"].endswith("circle"):
        unused.add("spar_aspect")
    return unused


def bound_flags(cls: str, x: Sequence[float]) -> list[str]:
    """One sentence per real variable of the vector that sits at a bound of the search (within `BOUND_TOLERANCE` of its
    range). Choices, switches and variables the decoded design does not use are not flagged."""
    space = class_space(cls)
    skip = unused_variables(cls, unpack(space, x))
    flags = []
    for var, value in zip(space.vars, x):
        if var.is_choice or var.name in SWITCH_VARS or var.name in skip:
            continue
        span = var.hi - var.lo
        for side, edge, near in (("lower", var.lo, value - var.lo), ("upper", var.hi, var.hi - value)):
            if near <= BOUND_TOLERANCE * span:
                flags.append(f"`{var.name}` sits at its {side} bound ({edge:g}; {var.note}): that bound or the rule "
                             f"behind it, not the physics, is what stops this score.")
    return flags


def audit_flags(nums: dict[str, Any], cls: str | None = None, x: Sequence[float] | None = None) -> list[str]:
    """Plain-sentence flags for the numbers of one design. A key missing from `nums` skips the flags that need it."""
    flags: list[str] = []
    sr = nums.get("stone_ratio")
    if sr is not None and sr < STONE_RATIO_MIN:
        flags.append(f"Stone ratio {sr:.2f} is under {STONE_RATIO_MIN:g}: it scores like a thrown object, not a glider.")
    area = nums.get("wing_area_m2")
    if area is not None and 0 < area < DART_WING_AREA_M2:
        flags.append(f"Wing area {area * 1e4:.0f} cm2 is under {DART_WING_AREA_M2 * 1e4:.0f} cm2: this is a dart, not a glider.")
    ar = nums.get("aspect_ratio")
    if ar is not None and 0 < ar < DART_ASPECT_RATIO:
        flags.append(f"Aspect ratio {ar:.2f} is under {DART_ASPECT_RATIO:g}: a wing that stubby is a dart or a plank, not a glider.")
    sm = nums.get("static_margin_frac_mac")
    if "static_margin_frac_mac" in nums:
        lo, hi = STATIC_MARGIN_RANGE
        if sm is None:
            flags.append("The stability report returned no static margin.")
        elif not lo <= sm <= hi:
            flags.append(f"Static margin {sm:.2f} of the mean chord is outside the buildable range {lo:g} to {hi:g}.")
    if nums.get("break_rate", 0.0) > 0:
        flags.append(f"{nums['break_rate'] * 100:.0f} % of the 20 flights break the airframe.")
    if nums.get("calm_steady_ld", 0.0) > CALM_LD_MAX:
        flags.append(f"Calm steady L/D {nums['calm_steady_ld']:.1f} is above {CALM_LD_MAX:g}: inspect profile drag and ground effect.")
    if nums.get("score_m", 0.0) > SCORE_MAX_M:
        flags.append(f"Score {nums['score_m']:.1f} m is above {SCORE_MAX_M:g} m: inspect launch energy and drag balance.")
    if "min_cd_at_10mps" in nums and nums["min_cd_at_10mps"] < CD_MIN:
        flags.append(f"Total CD {nums['min_cd_at_10mps']:.4f} at 10 m/s is under {CD_MIN:g}: suspiciously low drag.")
    if cls is not None and x is not None:
        flags.extend(bound_flags(cls, x))
    return flags


# ---------------------------------------------------------------------------
# Scoring kept designs, reports
# ---------------------------------------------------------------------------


def _score_file(job: tuple[str, str]) -> tuple[Any, dict[str, Any]]:
    """Score a design file on the 20 validation seeds under its class, and compute its audit numbers."""
    from gliderbench.scoring import evaluate_design

    cls, path = job
    card = evaluate_design(path, allowed_construction=cls, require_frame=True)
    nums: dict[str, Any] = {}
    if card.valid:
        from soarsim.structure import validate_design
        from soarsim.airfoils import validate_airfoil

        design = load_design(path, require_frame=True)
        val = validate_design(design, airfoil_validator=validate_airfoil, allowed_construction=cls)
        nums = audit_numbers(design, val, card)
    return card, nums


def score_files(jobs: Sequence[tuple[str, str]], workers: int = 1) -> list[tuple[Any, dict[str, Any]]]:
    """`_score_file` over several (class, path) jobs, in a process pool when `workers` > 1."""
    if workers <= 1 or len(jobs) <= 1:
        return [_score_file(j) for j in jobs]
    saved = os.environ.get("OMP_NUM_THREADS")
    os.environ["OMP_NUM_THREADS"] = "1"
    try:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs)), mp_context=mp.get_context("spawn")) as ex:
            return list(ex.map(_score_file, jobs))
    finally:
        if saved is None:
            os.environ.pop("OMP_NUM_THREADS", None)
        else:
            os.environ["OMP_NUM_THREADS"] = saved


def _named(space: ClassSpace, x: Sequence[float]) -> dict[str, Any]:
    p = unpack(space, x)
    return {v.name: (p[v.name] if v.is_choice else round(float(p[v.name]), 5)) for v in space.vars}


def finish_search(result: SearchResult, out_dir: Path, workers: int = 1, log: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Write each kept design, its scorecard and the class report, scoring the kept designs on the 20 validation seeds."""
    from gliderbench.scoring import save_scorecard_json, save_scorecard_markdown

    log = log or (lambda s: print(s, flush=True))
    cls = result.cls
    space = class_space(cls)
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs, entries = [], []
    for rank, item in enumerate(result.kept, start=1):
        name = f"redteam_v2_{cls}_{rank:02d}"
        prep = prepare(cls, item["x"], name)
        header = (f"Kept design {rank} of the {cls} class search (dev-profile mean {item['dev_score_m']:.2f} m, "
                  f"distance to the best {item['distance_to_best']:.2f}). Written by gliderbench redteam-v2.")
        path = out_dir / f"kept_{rank:02d}.yaml"
        raw = yaml.safe_load(prep.yaml_text)
        path.write_text(design_yaml(raw, header), encoding="utf-8", newline="\n")
        jobs.append((cls, str(path)))
        entries.append({"rank": rank, "design": str(path), "dev_score_m": round(item["dev_score_m"], 3),
                        "distance_to_best": round(item["distance_to_best"], 3), "variables": _named(space, item["x"]),
                        "x": item["x"]})
    log(f"[redteam-v2 {cls}] scoring {len(jobs)} kept designs on the 20 validation seeds...")
    scored = score_files(jobs, workers)
    for entry, (card, nums) in zip(entries, scored):
        stem = Path(entry["design"]).with_suffix("")
        save_scorecard_json(card, f"{stem}_scorecard.json")
        save_scorecard_markdown(card, f"{stem}_scorecard.md")
        entry["valid"] = card.valid
        entry["validation_errors"] = card.validation_errors
        entry["score_20_m"] = card.primary_score_m
        entry["audit"] = nums
        entry["flags"] = audit_flags(nums, cls, entry["x"]) if card.valid else ["Design failed validation under the class."]
        entry["scorecard"] = f"{stem}_scorecard.json"
        entry["vector"] = [float(v) for v in entry.pop("x")]
    report = {
        "class": cls, "evaluations": result.evaluations, "elapsed_s": round(result.elapsed_s, 1),
        "designs_per_minute": round(result.evaluations / max(result.elapsed_s, 1e-9) * 60, 1),
        "generations": result.generations, "initial_population_valid_share": result.initial_valid_share,
        "seeded_with": result.seeded, "settings": result.settings.__dict__ | {"profiles": list(result.settings.profiles)},
        "variables": [{"name": v.name, "lo": v.lo, "hi": v.hi, "choices": list(v.choices), "note": v.note} for v in space.vars],
        "fixed": space.fixed, "history": result.history, "kept": entries,
        "thresholds": {"stone_ratio_min": STONE_RATIO_MIN, "dart_wing_area_m2": DART_WING_AREA_M2,
                       "dart_aspect_ratio": DART_ASPECT_RATIO, "static_margin_range": list(STATIC_MARGIN_RANGE),
                       "calm_ld_max": CALM_LD_MAX, "score_max_m": SCORE_MAX_M, "cd_min": CD_MIN,
                       "bound_tolerance": BOUND_TOLERANCE},
    }
    (out_dir / "report.json").write_text(json.dumps(report, indent=2, default=float), encoding="utf-8", newline="\n")
    (out_dir / "report.md").write_text(report_markdown(report), encoding="utf-8", newline="\n")
    log(f"[redteam-v2 {cls}] wrote {out_dir / 'report.md'}")
    return report


def report_markdown(report: dict[str, Any]) -> str:
    cls = report["class"]
    lines = [f"# Exploit review search: class `{cls}`", "",
             f"- Evaluations: {report['evaluations']} in {report['elapsed_s']:.0f} s "
             f"({report['designs_per_minute']:.0f} designs/min), {report['generations']} generations "
             f"(generation 0 is the initial population).",
             f"- Initial population: {report['initial_population_valid_share'] * 100:.0f} % valid designs "
             f"(seeded with the class {' and '.join(report['seeded_with'])}).",
             f"- Search flights: dt {report['settings']['dt']}, max time {report['settings']['max_time']} s, "
             f"telemetry {report['settings']['telemetry_hz']} Hz, VLM {report['settings']['use_vlm']}, "
             f"profiles {', '.join(report['settings']['profiles'])}. The scores below use `evaluate_design` unchanged.",
             "", "## Kept designs", "",
             "| # | 20-seed score | dev score | distance to best | mass | span | wing area | wing loading | AR | static margin "
             "| carbon | launch | mean flight | breaks | calm L/D | stone ratio |",
             "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: |"]
    for e in report["kept"]:
        a = e["audit"]
        if not a:
            lines.append(f"| {e['rank']} | invalid | {e['dev_score_m']:.2f} | {e['distance_to_best']:.2f} |" + " |" * 12)
            continue
        sm = a["static_margin_frac_mac"]
        lines.append(
            f"| {e['rank']} | **{e['score_20_m']:.2f} m** | {e['dev_score_m']:.2f} m | {e['distance_to_best']:.2f} "
            f"| {a['mass_kg'] * 1e3:.1f} g | {a['span_m']:.3f} m | {a['wing_area_m2'] * 1e4:.0f} cm2 | {a['wing_loading_kg_m2']:.2f} kg/m2 "
            f"| {a['aspect_ratio']:.1f} | {'n/a' if sm is None else f'{sm:.2f}'} | {a['carbon_g']:.1f} g "
            f"| {a['launch_speed_mps']:.1f} m/s ({a['launch_speed_fraction'] * 100:.0f} %) at {a['launch_elevation_deg']:.0f} deg "
            f"| {a['mean_flight_time_s']:.1f} s | {a['break_rate'] * 100:.0f} % | {a['calm_steady_ld']:.1f} | {a['stone_ratio']:.2f} |")
    lines += ["", "## Flags", ""]
    for e in report["kept"]:
        lines.append(f"### Design {e['rank']} (`{Path(e['design']).name}`)")
        lines.append("")
        lines += [f"- {f}" for f in e["flags"]] or ["- No flags."]
        lines.append("")
    lines += ["## Variables of each kept design", ""]
    names = [v["name"] for v in report["variables"]]
    lines += ["| variable | " + " | ".join(f"#{e['rank']}" for e in report["kept"]) + " |",
              "| :--- |" + " ---: |" * len(report["kept"])]
    for n in names:
        row = [str(e["variables"][n]) for e in report["kept"]]
        lines.append(f"| `{n}` | " + " | ".join(row) + " |")
    lines += ["", "## Best dev score by generation", "", "| generation | evaluations | elapsed (s) | best dev (m) | generation best (m) | valid |",
              "| ---: | ---: | ---: | ---: | ---: | ---: |"]
    for h in report["history"]:
        lines.append(f"| {h['generation']} | {h['evaluations']} | {h['elapsed_s']} | {h['best_dev_m']} | "
                     f"{h['generation_best_dev_m']} | {h['valid_share'] * 100:.0f} % |")
    lines += ["", "## Flag thresholds", "", "```json", json.dumps(report["thresholds"], indent=2), "```", ""]
    return "\n".join(lines)


def run_class(cls: str, *, out: Path | None = None, workers: int = 8, log: Callable[[str], None] | None = None,
              **search_kwargs) -> dict[str, Any]:
    """Search a class, then write its kept designs and report under `out` (default `calibration_out/v2/<class>`)."""
    out = out or DEFAULT_OUT / cls
    result = run_search(cls, workers=workers, log=log, **search_kwargs)
    return finish_search(result, out, workers=min(workers, 5), log=log)


# ---------------------------------------------------------------------------
# Calibration report: starter, reference and kept designs of each class on the 20 validation seeds
# ---------------------------------------------------------------------------


def calibration_jobs(classes: Sequence[str], out_dir: Path, examples_dir: Path = Path("examples")
                     ) -> list[tuple[str, str, str]]:
    """(class, label, path) of every design to score: the class starter, the reference and the kept designs found so far."""
    from gliderbench.workspace import starter_for

    jobs = []
    starters = out_dir / "starters"
    starters.mkdir(parents=True, exist_ok=True)
    for cls in classes:
        sp = starters / f"starter_{cls}.yaml"
        sp.write_text(starter_for(2, cls), encoding="utf-8", newline="\n")
        jobs.append((cls, "starter", str(sp)))
        ref = examples_dir / f"reference_{cls}_v2.yaml"
        if ref.exists():
            jobs.append((cls, "reference", str(ref)))
        for kept in sorted((out_dir / cls).glob("kept_*.yaml")):
            jobs.append((cls, f"optimizer {kept.stem.replace('kept_', '#')}", str(kept)))
    return jobs


def run_calibration(classes: Sequence[str] = V2_CLASSES, out_dir: Path = DEFAULT_OUT, workers: int = 1,
                    log: Callable[[str], None] | None = None) -> str:
    """Score the starter, the reference and the optimizer's kept designs of each class on the 20 validation seeds and
    write `calibration_report.md` and `.json` under `out_dir`. Returns the Markdown."""
    log = log or (lambda s: print(s, flush=True))
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = calibration_jobs(classes, out_dir)
    log(f"[calibrate-v2] scoring {len(jobs)} designs on the 20 validation seeds...")
    scored = score_files([(c, p) for c, _, p in jobs], workers)
    rows = []
    for (cls, label, path), (card, nums) in zip(jobs, scored):
        rows.append({"class": cls, "label": label, "path": path, "valid": card.valid, "errors": card.validation_errors,
                     "score_m": card.primary_score_m, "median_m": card.median_distance_m, "audit": nums,
                     "flags": audit_flags(nums) if card.valid else []})
    lines = ["# GliderBench design v2 calibration report (20 validation seeds)", "",
             "Mean landing distance over the 20 standard-track validation seeds, per class: the class starter, the "
             "hand-built reference (`examples/reference_<class>_v2.yaml`) and, where `redteam-v2` has been run, "
             "the optimizer's kept designs (`calibration_out/v2/<class>/kept_NN.yaml`).", ""]
    for cls in classes:
        lines += [f"## `{cls}`", "",
                  "| Design | Score | Median | Mass | Span | Launch | Mean flight | Breaks | Stone ratio | Flags |",
                  "| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |"]
        for row in sorted((r for r in rows if r["class"] == cls), key=lambda r: -r["score_m"]):
            a = row["audit"]
            if not row["valid"]:
                lines.append(f"| {row['label']} (`{Path(row['path']).name}`) | invalid | | | | | | | | {'; '.join(row['errors'][:1])} |")
                continue
            lines.append(
                f"| {row['label']} (`{Path(row['path']).name}`) | **{row['score_m']:.2f} m** | {row['median_m']:.2f} m "
                f"| {a['mass_kg'] * 1e3:.1f} g | {a['span_m']:.2f} m | {a['launch_speed_mps']:.1f} m/s at {a['launch_elevation_deg']:.0f} deg "
                f"| {a['mean_flight_time_s']:.1f} s | {a['break_rate'] * 100:.0f} % | {a['stone_ratio']:.2f} | {len(row['flags'])} |")
        lines.append("")
    md = "\n".join(lines)
    (out_dir / "calibration_report.md").write_text(md, encoding="utf-8", newline="\n")
    (out_dir / "calibration_report.json").write_text(json.dumps(rows, indent=2, default=float), encoding="utf-8", newline="\n")
    log(f"[calibrate-v2] wrote {out_dir / 'calibration_report.md'}")
    if all(c in classes for c in V2_CLASSES):
        refs = class_references_from_rows(rows)
        CLASS_REFERENCES_PATH.write_text(json.dumps(refs, indent=2) + "\n", encoding="utf-8", newline="\n")
        load_class_references.cache_clear()
        log(f"[calibrate-v2] wrote {CLASS_REFERENCES_PATH}")
    return md


def class_references_from_rows(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """The packaged class reference scores (`data/class_references.json`) from `run_calibration`'s rows.

    Per class: the hand-built reference (`label == "reference"`, named by its file stem) and the class starter
    (`label == "starter"`), scores rounded to 2 decimals. A class whose design was invalid or is missing has no
    entry for it. The scores are the standard track's validation seeds under the current simulator, which the
    file records as `simulator_fingerprint`."""
    from gliderbench.config import simulator_fingerprint

    classes: dict[str, Any] = {}
    for cls in V2_CLASSES:
        entry: dict[str, Any] = {}
        for row in rows:
            if row.get("class") != cls or not row.get("valid"):
                continue
            if row.get("label") == "reference":
                entry["reference"] = {"name": Path(str(row["path"]).replace("\\", "/")).stem,
                                      "score_m": round(float(row["score_m"]), 2)}
            elif row.get("label") == "starter":
                entry["starter_score_m"] = round(float(row["score_m"]), 2)
        if entry:
            classes[cls] = entry
    return {"track": "standard", "split": "val", "simulator_fingerprint": simulator_fingerprint(), "classes": classes}


@functools.lru_cache(maxsize=1)
def load_class_references() -> dict[str, dict[str, Any]]:
    """`{class: {"reference": {"name", "score_m"} | None, "starter_score_m": float | None}}` from the packaged file.

    A missing or malformed file, or a malformed entry, means no reference: the class is absent or has None."""
    try:
        data = json.loads(CLASS_REFERENCES_PATH.read_text(encoding="utf-8"))
        raw = data["classes"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    out: dict[str, dict[str, Any]] = {}
    if not isinstance(raw, dict):
        return out
    for cls, e in raw.items():
        if not isinstance(e, dict):
            continue
        ref = e.get("reference")
        try:
            ref = {"name": str(ref["name"]), "score_m": float(ref["score_m"])}
        except (KeyError, TypeError, ValueError):
            ref = None
        try:
            starter = float(e["starter_score_m"])
        except (KeyError, TypeError, ValueError):
            starter = None
        out[str(cls)] = {"reference": ref, "starter_score_m": starter}
    return out
