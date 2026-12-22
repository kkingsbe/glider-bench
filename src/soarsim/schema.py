"""Pydantic v2 design schema and YAML serialization helpers for built-up balsa gliders.

Two coordinate frames meet here.

Station frame (what a `design.yaml` is written in, `frame: station`):
    +x : aft, measured from a datum the designer picks (the nose at x = 0 is the usual choice)
    +y : starboard (right wing)
    +z : up

Body frame (FRD, what every model in this module holds and the rest of the simulator uses):
    +x : forward (towards nose)
    +y : starboard (right wing)
    +z : down (towards belly; up is -z)

The two differ by a half turn about +y, so a point converts as (x, y, z) -> (-x, y, -z) in either
direction. The conversion happens once, in `design_from_yaml` and `design_to_yaml`. A v1 file
with no `frame` key predates the station frame and is read as body-frame coordinates. A v2 file
(`schema_version: 2`) is always in the station frame.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Annotated, Any, Literal, Optional, get_args, get_origin

import yaml
from pydantic import (
    BaseModel, ConfigDict, Discriminator, Field, Tag, ValidationError, field_validator, model_validator,
)

from .materials import (
    CONSTRUCTION_PROFILES, COVERINGS, FOAMBOARD_SHEET_THICKNESS_M, MAX_PRINT_WALL_M, MAX_RIB_SPACING_M,
    MIN_BOOM_DIM_M, MIN_LE_TE_DIM_M, MIN_POD_WALL_M, MIN_PRINT_WALL_M, MIN_RIB_SPACING_M, MIN_RIB_THICKNESS_M,
    MIN_SPAR_DIM_M, MIN_WALL_THICKNESS_M, STOCK_MATERIALS,
)

MaterialName = Literal["balsa", "spruce", "carbon", "foamboard", "pla", "lw_pla"]
# Design v2 names come straight from the sourced tables in materials.py, so they cannot drift.
StockMaterialName = Literal[tuple(STOCK_MATERIALS)]  # type: ignore[valid-type]
CoveringName = Literal[tuple(COVERINGS)]  # type: ignore[valid-type]
BalsaGrade = Literal["balsa_light", "balsa", "balsa_hard"]
ConstructionType = Literal["balsa_rib", "foamboard", "printed_pla"]
BuildMethod = Literal["balsa_rib", "foamboard", "printed_pla", "plate", "foam_core"]
PlateMaterial = Literal["balsa_light", "balsa", "balsa_hard", "basswood", "xps", "foamboard"]
PLATE_THICKNESS_RANGE_M = (0.0008, 0.012)
PLATE_CAMBER_MAX = 0.08
PLATE_RATIO_RANGE = (0.01, 0.10)
FOAMBOARD_PLATE_THICKNESS_M = 0.005
CORE_MATERIALS = ("xps",)  # the only foam with sourced properties
CORE_SHEETING_THICKNESS_RANGE_M = (0.0004, 0.002)
DBOX_SHEET_THICKNESS_RANGE_M = (0.0006, 0.003)
TAB_CHORD_FRAC_RANGE = (0.05, 0.35)
TAB_DEFLECTION_MAX_DEG = 15.0
PrintedShellMaterial = Literal["pla", "lw_pla"]
CrossSectionShape = Literal["solid_rect", "hollow_rect", "solid_circle", "hollow_circle"]
SymmetryMode = Literal["mirrored", "single"]
DesignFrame = Literal["station", "body_frd"]

STATION_FRAME: DesignFrame = "station"
BODY_FRAME: DesignFrame = "body_frd"
DESIGN_FRAMES: tuple[str, ...] = (STATION_FRAME, BODY_FRAME)


class DesignErrors(ValueError):
    """Every independent problem found in one pass over a design, so that they can be fixed together."""

    def __init__(self, errors: Iterable[str]):
        self.errors = list(errors)
        super().__init__("\n".join(self.errors))


def _doc(note: str | None = None, *, kind: str | None = None, needed: str | None = None) -> dict[str, Any]:
    """Keyword arguments for `Field` that only `schema_docs` reads: a `note` on the field's real limits, the
    `kind` of ID it holds (plain JSON Schema says "string") and, for a conditional field, when it is `needed`."""
    extra = {key: value for key, value in (("x-type", kind), ("x-required", needed)) if value}
    return {"description": note, "json_schema_extra": extra or None}


def flip_frame_point(point: tuple[float, float, float]) -> tuple[float, float, float]:
    """Convert one point between the station frame and the FRD body frame (self-inverse)."""
    # Adding 0.0 turns the -0.0 that negating a zero produces back into 0.0.
    return (-float(point[0]) + 0.0, float(point[1]), -float(point[2]) + 0.0)


def body_to_frame(point: tuple[float, float, float], frame: str) -> tuple[float, float, float]:
    """Express an internal FRD body-frame point in the frame a design file is written in."""
    if frame == STATION_FRAME:
        return flip_frame_point(point)
    return (float(point[0]), float(point[1]), float(point[2]))


def frame_axes_text(frame: str) -> str:
    """One-line description of a design frame's axes, for reports."""
    if frame == STATION_FRAME:
        return "x aft of the datum, y right, z up"
    return "x forward, y right, z down"


class AirfoilSpec(BaseModel):
    """Arbitrary airfoil specification via NACA 4-digit, CST params, or raw (x, y) coords."""

    name: Optional[str] = Field(None, **_doc("a label only"))
    naca4: Optional[str] = Field(None, **_doc('quoted four digits, such as `"2412"`', needed="one source"))
    cst_upper: Optional[list[float]] = Field(None, **_doc("with `cst_lower`, at least 2 values", needed="one source"))
    cst_lower: Optional[list[float]] = Field(
        None, **_doc("with `cst_upper`, at least 2 values, normally negative", needed="one source"))
    te_thickness_frac: float = Field(default=0.0, ge=0.0, le=0.02, **_doc("CST only"))
    coordinates: Optional[list[tuple[float, float]]] = Field(
        None, **_doc("at least 16 points", needed="one source"))

    @field_validator("naca4", mode="before")
    @classmethod
    def _refuse_unquoted_naca4(cls, v: Any) -> Any:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            raise ValueError(f"naca4 must be a quoted string, for example `naca4: \"2412\"` (unquoted, YAML read {v!r})")
        return v

    @field_validator("naca4")
    @classmethod
    def _validate_naca4(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip()
        if len(s) != 4 or not s.isdigit():
            raise ValueError(f"naca4 must be a 4-digit string (e.g. '2412'), got {v!r}")
        return s

    @model_validator(mode="after")
    def _validate_exactly_one_source(self) -> AirfoilSpec:
        has_naca = self.naca4 is not None
        has_cst = self.cst_upper is not None or self.cst_lower is not None
        has_coords = self.coordinates is not None

        if has_cst and (self.cst_upper is None or self.cst_lower is None):
            raise ValueError("Both cst_upper and cst_lower must be provided when using CST")
        if has_cst and (len(self.cst_upper) < 2 or len(self.cst_lower) < 2):
            raise ValueError("cst_upper and cst_lower must each have at least 2 coefficients")

        count = int(has_naca) + int(has_cst) + int(has_coords)
        if count != 1:
            raise ValueError(
                "An airfoil needs exactly one of: naca4, (cst_upper + cst_lower), or coordinates"
            )
        if has_coords and len(self.coordinates) < 16:
            raise ValueError("Raw airfoil coordinates must contain at least 16 (x, y) points")
        return self


class BoomSpec(BaseModel):
    """Structural fuselage or tail boom defined between two 3D points."""

    name: str = Field(min_length=1)
    start: tuple[float, float, float]
    end: tuple[float, float, float]
    shape: CrossSectionShape = "hollow_circle"
    material: MaterialName = "carbon"
    width_m: float = Field(gt=0.0)
    height_m: Optional[float] = Field(default=None, gt=0.0)
    wall_thickness_m: Optional[float] = Field(default=None, gt=0.0)
    parent: Optional[str] = None
    is_primary: bool = False

    @model_validator(mode="after")
    def _validate_geometry_and_section(self) -> BoomSpec:
        dx = self.end[0] - self.start[0]
        dy = self.end[1] - self.start[1]
        dz = self.end[2] - self.start[2]
        if (dx * dx + dy * dy + dz * dz) ** 0.5 <= 1e-4:
            raise ValueError(f"Boom {self.name!r} start and end points must be distinct")

        if self.shape in ("solid_circle", "hollow_circle"):
            if self.height_m is None:
                self.height_m = self.width_m
            elif abs(self.height_m - self.width_m) > 1e-9:
                raise ValueError(
                    f"Circular boom {self.name!r} cannot have height_m != width_m"
                )
        elif self.height_m is None:
            self.height_m = self.width_m

        is_hollow = self.shape in ("hollow_rect", "hollow_circle")
        if is_hollow:
            if self.wall_thickness_m is None:
                raise ValueError(
                    f"Hollow boom {self.name!r} requires wall_thickness_m"
                )
            min_dim = min(self.width_m, self.height_m)
            if self.wall_thickness_m >= 0.5 * min_dim:
                raise ValueError(
                    f"Boom {self.name!r} wall_thickness_m must be < half of min outer dimension"
                )
        return self


class SectionSpec(BaseModel):
    """Spanwise station of a lifting surface, ordered root to tip.

    For station 0 (root), `length_m` must be 0.0.
    For station k >= 1, `length_m` is the projected span length in the y-z plane
    from station k-1 to station k:
        dy = length_m * cos(dihedral_deg)
        dz = length_m * sin(dihedral_deg)    (positive dihedral angles upward, +z)
        dx = length_m * tan(sweep_deg)       (positive sweep angles aft, +x)
    The chord at each station runs aft (+x) from its leading edge.
    """

    length_m: float = Field(ge=0.0)
    dihedral_deg: float = Field(default=0.0, ge=-180.0, le=180.0)
    sweep_deg: float = Field(default=0.0, ge=-75.0, le=75.0)
    chord_m: float = Field(gt=0.0)
    twist_deg: float = Field(default=0.0, ge=-30.0, le=30.0)
    airfoil: AirfoilSpec


class StructureSpec(BaseModel):
    """Internal structure for a lifting surface (balsa_rib, foamboard, or printed_pla)."""

    spar_material: MaterialName = "spruce"
    spar_shape: CrossSectionShape = "solid_rect"
    spar_x_frac: float = Field(default=0.30, gt=0.08, lt=0.75)
    spar_width_m: float = Field(gt=0.0)
    spar_height_m: Optional[float] = Field(default=None, gt=0.0)
    spar_wall_thickness_m: Optional[float] = Field(default=None, gt=0.0)
    rib_thickness_m: float = Field(default=0.002, gt=0.0)
    rib_spacing_m: float = Field(default=0.06, gt=0.0)
    le_width_m: float = Field(default=0.004, gt=0.0)
    le_height_m: float = Field(default=0.004, gt=0.0)
    te_width_m: float = Field(default=0.006, gt=0.0)
    te_height_m: float = Field(default=0.002, gt=0.0)
    # Optional construction-specific fields
    foam_layers: int = Field(default=1, ge=1, le=2)
    shell_material: PrintedShellMaterial = "lw_pla"
    shell_wall_thickness_m: float = Field(default=0.0006, gt=0.0)

    @model_validator(mode="after")
    def _validate_spar_section(self) -> StructureSpec:
        if self.spar_shape in ("solid_circle", "hollow_circle"):
            if self.spar_height_m is None:
                self.spar_height_m = self.spar_width_m
            elif abs(self.spar_height_m - self.spar_width_m) > 1e-9:
                raise ValueError("Circular spar cannot have spar_height_m != spar_width_m")
        elif self.spar_height_m is None:
            self.spar_height_m = self.spar_width_m

        if self.spar_shape in ("hollow_rect", "hollow_circle"):
            if self.spar_wall_thickness_m is None:
                raise ValueError("Hollow spar requires spar_wall_thickness_m")
            min_dim = min(self.spar_width_m, self.spar_height_m)
            if self.spar_wall_thickness_m >= 0.5 * min_dim:
                raise ValueError("spar_wall_thickness_m must be < half of min spar outer dimension")
        return self


class LiftingSurfaceSpec(BaseModel):
    """Multi-section built-up lifting surface attached to a boom or another surface."""

    name: str = Field(min_length=1)
    parent: str = Field(min_length=1)
    parent_station: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    root_le: Optional[tuple[float, float, float]] = None
    symmetry: SymmetryMode = "mirrored"
    incidence_deg: float = Field(default=0.0, ge=-30.0, le=30.0)
    sections: list[SectionSpec] = Field(min_length=2)
    structure: StructureSpec

    @model_validator(mode="after")
    def _validate_sections(self) -> LiftingSurfaceSpec:
        if self.sections[0].length_m != 0.0:
            raise ValueError(
                f"Surface {self.name!r}: root section (index 0) must have length_m == 0.0"
            )
        for idx, sec in enumerate(self.sections[1:], start=1):
            if sec.length_m <= 0.0:
                raise ValueError(
                    f"Surface {self.name!r}: section {idx} must have length_m > 0.0"
                )
        if self.symmetry == "mirrored" and self.root_le is not None and self.root_le[1] < -1e-6:
            raise ValueError(
                f"Mirrored surface {self.name!r} root_le y-coordinate must be >= 0"
            )
        return self


class BallastSpec(BaseModel):
    """Compact lead trim mass mounted on a boom."""

    name: str = Field(default="ballast", min_length=1)
    mass_kg: float = Field(gt=0.0)
    parent: str = Field(min_length=1)
    position_frac: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    x_m: Optional[float] = None

    @model_validator(mode="after")
    def _validate_position(self) -> BallastSpec:
        has_frac = self.position_frac is not None
        has_x = self.x_m is not None
        if int(has_frac) + int(has_x) != 1:
            raise ValueError(
                f"Ballast {self.name!r} must specify exactly one of position_frac or x_m"
            )
        return self


class PodSpec(BaseModel):
    """Optional streamlined hollow fuselage pod mounted along a structural boom."""

    name: str = Field(default="nose_pod", min_length=1)
    parent: str = Field(min_length=1)
    position_frac: float = Field(default=0.18, ge=0.0, le=1.0)
    length_m: float = Field(gt=0.03, le=0.80)
    max_diameter_m: float = Field(gt=0.012, le=0.14)
    material: MaterialName = "balsa"
    wall_thickness_m: float = Field(default=0.0015, gt=0.0)

    @model_validator(mode="after")
    def _validate_pod_wall(self) -> PodSpec:
        if self.wall_thickness_m >= 0.45 * self.max_diameter_m:
            raise ValueError(f"Pod {self.name!r} wall_thickness_m must be < 0.45 * max_diameter_m")
        if self.length_m < 1.5 * self.max_diameter_m:
            raise ValueError(f"Pod {self.name!r} fineness ratio (length/diameter) must be >= 1.5")
        return self


class LaunchSpec(BaseModel):
    """Hand-launch attitude and velocity (zero initial inertial AoA)."""

    elevation_deg: float = Field(ge=-30.0, le=75.0)
    speed_mps: float = Field(gt=0.0)


class GliderDesign(BaseModel):
    """Complete glider specification supporting balsa_rib, foamboard, and printed_pla constructions."""

    # The frame the design file is written in. Coordinates held by this model are always FRD
    # body-frame values: `design_from_yaml` converts on the way in, `design_to_yaml` on the way out.
    frame: DesignFrame = BODY_FRAME
    name: str = Field(default="glider", min_length=1)
    description: Optional[str] = None
    construction: ConstructionType = "balsa_rib"
    booms: list[BoomSpec] = Field(min_length=1)
    surfaces: list[LiftingSurfaceSpec] = Field(min_length=1)
    pods: list[PodSpec] = Field(default_factory=list)
    ballast: list[BallastSpec] = Field(default_factory=list)
    launch: LaunchSpec

    @model_validator(mode="after")
    def _validate_unique_names(self) -> GliderDesign:
        boom_names = [b.name for b in self.booms]
        surf_names = [s.name for s in self.surfaces]
        if len(set(boom_names)) != len(boom_names):
            raise ValueError("Boom names must be unique")
        if len(set(surf_names)) != len(surf_names):
            raise ValueError("Surface names must be unique")
        overlap = set(boom_names) & set(surf_names)
        if overlap:
            raise ValueError(f"Component names shared between booms and surfaces: {sorted(overlap)}")
        primaries = [b for b in self.booms if b.is_primary]
        if len(primaries) > 1:
            raise ValueError("At most one boom may set is_primary=True")
        return self


class _GraphSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class GraphAirfoil(AirfoilSpec, _GraphSpec):
    """Choose one inline airfoil source."""


class PlateAirfoil(_GraphSpec):
    """The section of a `plate` surface: a sheet of constant thickness. Its camber is a field of the
    surface, and its thickness over chord follows from the sheet thickness and the station chord."""

    name: Literal["plate"]


class PlateSection(BaseModel):
    """What the aerodynamics sees of a plate station."""

    name: Literal["plate"] = "plate"
    camber_frac: float
    thickness_frac: float


class GraphLaunch(LaunchSpec, _GraphSpec):
    """Hand-launch velocity and attitude."""


class StockSpec(_GraphSpec):
    """Beam cross section. Width is the outside diameter for circular stock."""

    material: StockMaterialName
    shape: CrossSectionShape
    width_m: float = Field(gt=0, **_doc(
        f"at least {MIN_BOOM_DIM_M:g} for a bare member, {MIN_SPAR_DIM_M:g} for a spar"))
    height_m: float | None = Field(None, gt=0, **_doc("same minimum as the width, omitted means equal to it"))
    wall_thickness_m: float | None = Field(None, ge=MIN_WALL_THICKNESS_M, **_doc(
        "less than half the smaller dimension, an error on solid shapes", needed="for hollow shapes"))

    @model_validator(mode="after")
    def check_dimensions(self) -> StockSpec:
        h = self.height_m or self.width_m
        if self.shape.endswith("circle") and abs(h - self.width_m) > 1e-9:
            raise ValueError("Circular stock requires equal width and height")
        if self.shape.startswith("hollow"):
            if self.wall_thickness_m is None:
                raise ValueError(f"Hollow stock ({self.shape}) needs a `wall_thickness_m`")
            if self.wall_thickness_m >= min(h, self.width_m) / 2:
                raise ValueError("Hollow stock requires a wall thinner than half the smaller dimension")
        elif self.wall_thickness_m is not None:
            raise ValueError("Solid stock cannot have a wall_thickness_m")
        return self


_AIRFOIL_SOURCES = ("naca4", "cst_upper", "cst_lower", "coordinates")


def _airfoil_kind(value: Any) -> str:
    """Which of the two airfoil models a value is meant for, so that an error in one never lists the other's."""
    if isinstance(value, dict):
        bare = all(value.get(key) is None for key in _AIRFOIL_SOURCES)
        return "plate" if value.get("name") == "plate" and bare else "profile"
    return "plate" if isinstance(value, PlateAirfoil) else "profile"


class StationSpec(_GraphSpec):
    """A chord positioned about the member centreline at an absolute incidence."""

    chord_m: float = Field(gt=0)
    spar_x_frac: float = Field(gt=0.08, lt=0.75)
    incidence_deg: float = Field(ge=-30, le=30)
    airfoil: Annotated[Annotated[GraphAirfoil, Tag("profile")] | Annotated[PlateAirfoil, Tag("plate")],
                       Discriminator(_airfoil_kind)] = Field(**_doc("`{name: plate}` on `plate` surfaces only"))


ID = Annotated[str, Field(min_length=1, pattern=r"^\S+$")]


class MemberSpec(_GraphSpec):
    """A beam of one stock along a path of points."""

    stock: ID = Field(**_doc(kind="stock ID"))
    path: list[ID] = Field(min_length=2, **_doc(kind="list of point IDs"))


class JointSpec(_GraphSpec):
    """A bond at the point ID that is its key in `joints`."""

    kind: Literal["bonded"]
    seam: tuple[ID, ID] | None = Field(None, **_doc("both surfaces must end at the joint's point",
                                                    kind="[surface ID, surface ID]"))


_PRINTED_RIB_MIN_M = CONSTRUCTION_PROFILES["printed_pla"].min_rib_thickness_m
_STRIP_NOTE = f"`balsa_rib` only, at least {MIN_LE_TE_DIM_M:g}"


class PanelStructure(_GraphSpec):
    """Construction around the member. The member already supplies the spar."""

    rib_thickness_m: float = Field(default=0.002, gt=0, **_doc(
        f"`balsa_rib` at least {MIN_RIB_THICKNESS_M:g}, `printed_pla` at least {_PRINTED_RIB_MIN_M:g}, ignored elsewhere"))
    rib_spacing_m: float = Field(default=0.06, gt=0, **_doc(
        f"`balsa_rib` {MIN_RIB_SPACING_M:g} to {MAX_RIB_SPACING_M:g}, `printed_pla` at least {MIN_RIB_SPACING_M:g}, "
        "ignored elsewhere"))
    le_width_m: float = Field(default=0.004, gt=0, **_doc(_STRIP_NOTE))
    le_height_m: float = Field(default=0.004, gt=0, **_doc(_STRIP_NOTE))
    te_width_m: float = Field(default=0.006, gt=0, **_doc(_STRIP_NOTE))
    te_height_m: float = Field(default=0.002, gt=0, **_doc(_STRIP_NOTE))
    foam_layers: int = Field(default=1, ge=1, le=2, **_doc(
        f"`foamboard` only, each layer {FOAMBOARD_SHEET_THICKNESS_M:g} m"))
    shell_material: PrintedShellMaterial = Field(default="lw_pla", **_doc("`printed_pla` only"))
    shell_wall_thickness_m: float = Field(default=0.0006, gt=0, **_doc(
        f"`printed_pla` only, {MIN_PRINT_WALL_M:g} to {MAX_PRINT_WALL_M:g}"))
    covering: CoveringName | None = Field(None, **_doc(
        "`balsa_rib` (omitted means `film_light`) and `foam_core` (omitted means none), an error elsewhere"))
    balsa_grade: BalsaGrade = Field(default="balsa", **_doc(
        "`balsa_rib`, and `foam_core` with sheeting, an error elsewhere"))
    method: BuildMethod | None = Field(None, **_doc("omitted means the design's `construction`"))
    plate_material: PlateMaterial | None = Field(None, **_doc("an error on other methods", needed="for `plate`"))
    plate_thickness_m: float | None = Field(
        None, ge=PLATE_THICKNESS_RANGE_M[0], le=PLATE_THICKNESS_RANGE_M[1],
        **_doc(f"exactly {FOAMBOARD_PLATE_THICKNESS_M:g} for `foamboard`, an error on other methods", needed="for `plate`"))
    plate_camber_frac: float = Field(0.0, ge=0.0, le=PLATE_CAMBER_MAX, **_doc("`plate` only, an error elsewhere"))
    # `core_material` is a plain string so that the error can say why other foams are refused.
    core_material: str | None = Field(None, **_doc("`xps`, an error on other methods", needed="for `foam_core`"))
    core_sheeting_thickness_m: float | None = Field(
        None, ge=CORE_SHEETING_THICKNESS_RANGE_M[0], le=CORE_SHEETING_THICKNESS_RANGE_M[1],
        **_doc("`foam_core` only, an error elsewhere"))
    dbox_sheet_thickness_m: float | None = Field(
        None, ge=DBOX_SHEET_THICKNESS_RANGE_M[0], le=DBOX_SHEET_THICKNESS_RANGE_M[1],
        **_doc("`balsa_rib` with a `spar` only, an error elsewhere"))


# The construction fields that have a default, and the methods that read them. Any other method ignores them.
METHOD_FIELDS: dict[str, tuple[str, ...]] = {
    "balsa_rib": ("rib_thickness_m", "rib_spacing_m", "le_width_m", "le_height_m", "te_width_m", "te_height_m"),
    "printed_pla": ("rib_thickness_m", "rib_spacing_m", "shell_material", "shell_wall_thickness_m"),
    "foamboard": ("foam_layers",),
    "plate": (),
    "foam_core": (),
}


class TabSpec(_GraphSpec):
    """A fixed trim tab: a bend of the trailing edge, set at build time, over the whole segments
    between two points of the surface's path. A positive deflection bends the trailing edge toward
    the lower face (opposite the upper normal), which adds lift toward the upper normal."""

    between: tuple[ID, ID] = Field(**_doc("both on the surface's path", kind="[point ID, point ID]"))
    chord_frac: float = Field(ge=TAB_CHORD_FRAC_RANGE[0], le=TAB_CHORD_FRAC_RANGE[1])
    deflection_deg: float = Field(ge=-TAB_DEFLECTION_MAX_DEG, le=TAB_DEFLECTION_MAX_DEG)

    @model_validator(mode="after")
    def check_between(self) -> TabSpec:
        if self.between[0] == self.between[1]:
            raise ValueError("A tab's `between` needs two different points")
        return self


class SurfaceSpec(_GraphSpec):
    """A skin around a `spar` member, or with `path` instead, a spar-less surface that is its own
    member: the sheet, shell or strips are then the whole structure."""

    spar: ID | None = Field(None, **_doc("a member carries at most one surface", kind="member ID",
                                         needed="`spar` or `path`"))
    path: list[ID] | None = Field(None, min_length=2, **_doc(kind="list of point IDs", needed="`spar` or `path`"))
    stations: dict[ID, ID] = Field(min_length=2, **_doc(
        "one entry for every point on the path", kind="map from point ID to section ID"))
    structure: PanelStructure
    tabs: list[TabSpec] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_support(self) -> SurfaceSpec:
        if (self.spar is None) == (self.path is None):
            raise ValueError("A surface needs exactly one of `spar` (a member ID) and `path` (a list of point IDs)")
        return self


class BodySpec(_GraphSpec):
    """A streamlined shell, such as a nose pod, around a member."""

    shape: Literal["ellipsoid_shell"]
    member: ID = Field(**_doc("or the ID of a surface with a `path`", kind="member ID"))
    center: ID = Field(**_doc("on that member's path, not at a bend", kind="point ID"))
    length_m: float = Field(gt=0.03, le=0.8)
    max_diameter_m: float = Field(gt=0.012, le=0.14)
    wall_thickness_m: float = Field(ge=MIN_POD_WALL_M)
    material: StockMaterialName

    @model_validator(mode="after")
    def check_shell(self) -> BodySpec:
        if self.length_m < 1.5 * self.max_diameter_m or self.wall_thickness_m >= 0.45 * self.max_diameter_m:
            raise ValueError("Shell requires length >= 1.5 diameters and wall < 0.45 diameters")
        return self


class PointMassSpec(_GraphSpec):
    """Lead ballast at a point."""

    at: ID = Field(**_doc("on the path of a member, with room for the lead", kind="point ID"))
    material: Literal["lead"]
    mass_kg: float = Field(gt=0)


# The ID maps of a v2 design and what each one's keys are the IDs of, for error messages.
_ID_MAPS = (("points_m", "point"), ("stock", "stock"), ("sections", "section"), ("members", "member"),
            ("surfaces", "surface"), ("bodies", "body"), ("masses", "mass"))


def _names(ids: Iterable[str], limit: int = 12) -> str:
    """IDs for an error message, quoted, and cut off when there are many."""
    quoted = [repr(key) for key in ids]
    if not quoted:
        return "(none defined)"
    more = f" and {len(quoted) - limit} more" if len(quoted) > limit else ""
    return ", ".join(quoted[:limit]) + more


class GliderDesignV2(_GraphSpec):
    """Connected physical members with optional lifting skins, shells and point masses."""

    schema_version: Literal[2]
    # A v2 file is always written in the station frame, so the key is optional. `points_m` on
    # this model holds FRD body-frame values: `design_from_yaml` converts on the way in and
    # `design_to_yaml` on the way out. Validating a raw file mapping directly skips that step.
    frame: Literal["station"] = STATION_FRAME
    name: str = Field(min_length=1)
    construction: ConstructionType = Field(**_doc(
        "the build method of every surface without its own `structure.method`, which also takes `plate` and `foam_core`"))
    reference_member: ID = Field(**_doc("or the ID of a surface with a `path`", kind="member ID"))
    points_m: dict[ID, tuple[float, float, float]] = Field(min_length=2, **_doc(
        "x aft, y right, z up",
        kind="map from point ID to [x, y, z]"))
    stock: dict[ID, StockSpec] = Field(default_factory=dict, **_doc(kind="map from stock ID to StockSpec"))
    sections: dict[ID, StationSpec] = Field(min_length=1, **_doc(kind="map from section ID to StationSpec"))
    members: dict[ID, MemberSpec] = Field(default_factory=dict, **_doc(kind="map from member ID to MemberSpec"))
    joints: dict[ID, JointSpec] = Field(**_doc("each key is the point where the parts meet",
                                               kind="map from point ID to JointSpec"))
    surfaces: dict[ID, SurfaceSpec] = Field(min_length=1, **_doc(kind="map from surface ID to SurfaceSpec"))
    bodies: dict[ID, BodySpec] = Field(default_factory=dict, **_doc(kind="map from body ID to BodySpec"))
    masses: dict[ID, PointMassSpec] = Field(default_factory=dict, **_doc(kind="map from mass ID to PointMassSpec"))
    launch: GraphLaunch

    def paths(self) -> dict[str, list[str]]:
        """Point path of every member, plus every spar-less surface as an implicit member."""
        return {**{name: member.path for name, member in self.members.items()},
                **{name: s.path for name, s in self.surfaces.items() if s.path is not None}}

    def surface_method(self, name: str) -> str:
        """The build method of a surface: its own `method`, else the design's `construction`."""
        return self.surfaces[name].structure.method or self.construction

    def _tagged(self, key: str, wanted: str) -> str:
        """An ID as it appears in an error, with what it is the ID of when that is not what was `wanted`."""
        kinds = [kind for field, kind in _ID_MAPS if kind != wanted and key in getattr(self, field)]
        return f"{key!r} (a {' and '.join(kinds)} ID)" if kinds else repr(key)

    def _plate_errors(self, name: str, surface: SurfaceSpec, method: str) -> Iterator[str]:
        st = surface.structure
        # A dumped design carries the default camber, so only a non-zero camber counts as given.
        plate_fields = [f for f in ("plate_material", "plate_thickness_m", "plate_camber_frac")
                        if getattr(st, f) not in (None, 0.0)]
        foils = {key: self.sections[key].airfoil for key in surface.stations.values() if key in self.sections}
        if method != "plate":
            if plate_fields:
                yield (f"Surface {name!r}: {', '.join(f'`{f}`' for f in plate_fields)} apply only to a "
                       f"surface whose method is `plate`, not {method}")
            for key, foil in foils.items():
                if isinstance(foil, PlateAirfoil):
                    yield (f"Surface {name!r}: section {key!r} uses the `plate` airfoil, which only a "
                           f"surface whose method is `plate` can use ({method} here)")
            return
        if st.covering is not None:
            yield f"Surface {name!r}: a `plate` surface cannot have a `covering`"
        for key, foil in foils.items():
            if not isinstance(foil, PlateAirfoil):
                yield (f"Surface {name!r}: section {key!r} must use the airfoil `name: plate` on a "
                       f"`plate` surface, with no other airfoil field")
        if st.plate_material is None or st.plate_thickness_m is None:
            yield f"Surface {name!r}: a `plate` surface needs `plate_material` and `plate_thickness_m`"
            return
        if st.plate_material == "foamboard" and abs(st.plate_thickness_m - FOAMBOARD_PLATE_THICKNESS_M) > 1e-9:
            yield (f"Surface {name!r}: a `foamboard` plate is one {FOAMBOARD_PLATE_THICKNESS_M:g} m sheet, "
                   f"`plate_thickness_m` must be {FOAMBOARD_PLATE_THICKNESS_M:g}, not {st.plate_thickness_m:g}")
            return
        lo, hi = PLATE_RATIO_RANGE
        for key in foils:
            ratio = st.plate_thickness_m / self.sections[key].chord_m
            if not lo <= ratio <= hi:
                yield (f"Surface {name!r}: station section {key!r} has thickness over chord {ratio:.4f} "
                       f"({st.plate_thickness_m:g} m over {self.sections[key].chord_m:g} m), outside the "
                       f"allowed {lo:g} to {hi:g}")

    def _foam_core_errors(self, name: str, surface: SurfaceSpec, method: str) -> Iterator[str]:
        st = surface.structure
        core_fields = [f for f in ("core_material", "core_sheeting_thickness_m") if getattr(st, f) is not None]
        if method != "foam_core":
            if core_fields:
                yield (f"Surface {name!r}: {', '.join(f'`{f}`' for f in core_fields)} apply only to a "
                       f"surface whose method is `foam_core`, not {method}")
        else:
            if st.core_material is None:
                yield f"Surface {name!r}: a `foam_core` surface needs `core_material`"
            elif st.core_material not in CORE_MATERIALS:
                yield (f"Surface {name!r}: `core_material` {st.core_material!r} is not accepted. Only "
                       f"{', '.join(CORE_MATERIALS)} is: the other foams (eps, epp, depron) have no sourced "
                       f"modulus and strength")
            if st.balsa_grade != "balsa" and st.core_sheeting_thickness_m is None:
                yield (f"Surface {name!r}: `balsa_grade` on a `foam_core` surface needs "
                       f"`core_sheeting_thickness_m`, because the grade is the wood of the sheeting")
        if st.dbox_sheet_thickness_m is not None:
            if method != "balsa_rib":
                yield (f"Surface {name!r}: `dbox_sheet_thickness_m` applies only to a surface whose "
                       f"method is `balsa_rib`, not {method}")
            elif surface.spar is None:
                yield (f"Surface {name!r}: `dbox_sheet_thickness_m` needs a `spar` member, because the "
                       f"spar and the shear web close the box (a spar-less surface cannot have a D-box)")

    @staticmethod
    def tab_segments(path: list[str], tab: TabSpec) -> range | None:
        """Indices of the path segments a tab covers, or None if a point is not on the path."""
        if tab.between[0] not in path or tab.between[1] not in path:
            return None
        lo, hi = sorted(path.index(p) for p in tab.between)
        return range(lo, hi)

    def _tab_errors(self, name: str, surface: SurfaceSpec, path: list[str]) -> Iterator[str]:
        taken: dict[int, int] = {}
        for n, tab in enumerate(surface.tabs):
            segments = self.tab_segments(path, tab)
            if segments is None:
                for bad in (p for p in tab.between if p not in path):
                    yield (f"Surface {name!r} tab {n}: point {self._tagged(bad, 'point')} is not on the surface's "
                           f"path {path}")
                continue
            for k in segments:
                if k in taken:
                    yield (f"Surface {name!r}: tabs {taken[k]} and {n} overlap on the segment "
                           f"{path[k]!r} to {path[k + 1]!r}")
                else:
                    taken[k] = n

    def _station_errors(self, name: str, surface: SurfaceSpec, path: list[str]) -> Iterator[str]:
        stations = surface.stations
        repeated = list(dict.fromkeys(p for p in path if path.count(p) > 1))
        if repeated:
            yield (f"Surface {name!r}: its path passes {_names(repeated)} more than once. One surface cannot be a closed "
                   f"loop. Split it into two or more surfaces that meet at bonded joints")
        missing = [p for p in dict.fromkeys(path) if p not in stations]
        extra = [key for key in stations if key not in path]
        if missing or extra:
            text = (f"Surface {name!r} stations must exactly cover its path, with one `point ID: section ID` entry "
                    f"for each of {_names(dict.fromkeys(path))}.")
            if missing:
                text += f" Missing: {_names(missing)}."
            if extra:
                text += f" Not on the path: {', '.join(self._tagged(key, 'point') for key in extra)}."
                if all(key in self.sections and stations[key] in self.points_m for key in extra):
                    text += " These entries are the wrong way round: the point comes first."
            yield text
        for key in dict.fromkeys(stations.values()):
            if key not in self.sections:
                yield (f"Surface {name!r} references unknown section {self._tagged(key, 'section')} in `stations`. "
                       f"The section IDs are {_names(self.sections)}")

    def surface_path(self, name: str) -> list[str]:
        surface = self.surfaces[name]
        return surface.path if surface.path is not None else self.members[surface.spar].path

    @model_validator(mode="after")
    def check_references(self) -> GliderDesignV2:
        errors = list(self._reference_errors())
        if errors:
            raise DesignErrors(errors)
        return self

    def _reference_errors(self) -> Iterator[str]:
        """Every broken reference and misplaced construction field, not only the first."""
        paths = self.paths()
        if not paths:
            yield "A design needs at least one member or spar-less surface"
            return
        if self.reference_member not in paths:
            yield (f"Unknown reference_member {self._tagged(self.reference_member, 'member')}: use the ID of a member "
                   f"or of a surface that has a `path`. These are {_names(paths)}")
        for name, member in self.members.items():
            if member.stock not in self.stock:
                yield (f"Member {name!r} references unknown stock {self._tagged(member.stock, 'stock')}. "
                       f"The stock IDs are {_names(self.stock)}")
        for name, path in paths.items():
            for key in dict.fromkeys(path):
                if key not in self.points_m:
                    yield (f"{'Member' if name in self.members else 'Surface'} {name!r} references unknown point "
                           f"{self._tagged(key, 'point')} in its path. The point IDs are {_names(self.points_m)}")
        carried: dict[str, str] = {}
        surface_paths: dict[str, list[str]] = {}
        for name, surface in self.surfaces.items():
            if surface.path is not None:
                surface_paths[name] = surface.path
                if name in self.members:
                    yield f"Spar-less surface {name!r} shares its name with a member"
            elif surface.spar not in self.members:
                yield (f"Surface {name!r} references unknown spar member {self._tagged(surface.spar, 'member')}. "
                       f"The member IDs are {_names(self.members)}")
            else:
                surface_paths[name] = self.members[surface.spar].path
                if surface.spar in carried:
                    yield (f"Surface {name!r}: member {surface.spar!r} is already the spar of surface "
                           f"{carried[surface.spar]!r}. A member carries at most one surface")
                carried.setdefault(surface.spar, name)
            st, method = surface.structure, self.surface_method(name)
            wood = [f for f, given in (("covering", st.covering is not None and method != "plate"),
                                       ("balsa_grade", st.balsa_grade != "balsa")) if given]
            if method not in ("balsa_rib", "foam_core") and wood:
                yield (f"Surface {name!r}: {' and '.join(f'`{f}`' for f in wood)} can be set only on a balsa_rib or "
                       f"foam_core surface, not {method}. Remove {'it' if len(wood) == 1 else 'them'}")
            if name in surface_paths:
                yield from self._station_errors(name, surface, surface_paths[name])
            yield from self._plate_errors(name, surface, method)
            yield from self._foam_core_errors(name, surface, method)
            if name in surface_paths:
                yield from self._tab_errors(name, surface, surface_paths[name])
        points = {key: None for path in paths.values() for key in path}
        for point, joint in self.joints.items():
            if point not in points:
                yield (f"Joint {self._tagged(point, 'point')} needs a point on a member: each key in `joints` is the ID "
                       f"of the point where the parts meet. The points on members are {_names(points)}")
            if joint.seam:
                if len(set(joint.seam)) != 2:
                    yield f"Seam {point!r} needs two distinct surfaces"
                    continue
                for name in joint.seam:
                    if name not in self.surfaces:
                        yield (f"Seam {point!r} references unknown surface {self._tagged(name, 'surface')}. "
                               f"The surface IDs are {_names(self.surfaces)}")
                    elif name in surface_paths and point not in (surface_paths[name][0], surface_paths[name][-1]):
                        yield (f"Seam {point!r} must join surface endpoints: surface {name!r} ends at "
                               f"{surface_paths[name][0]!r} and {surface_paths[name][-1]!r}")
        for name, body in self.bodies.items():
            if body.member not in paths:
                yield (f"Body {name!r} references unknown member {self._tagged(body.member, 'member')}. "
                       f"The members and surfaces with a `path` are {_names(paths)}")
            elif body.center not in paths[body.member]:
                yield (f"Body {name!r} needs a center on its member: {self._tagged(body.center, 'point')} is not on the "
                       f"path of {body.member!r}, which is {_names(paths[body.member])}")
        for name, mass in self.masses.items():
            if mass.at not in points:
                yield (f"Mass {name!r} must attach to a member point, and {self._tagged(mass.at, 'point')} is not one. "
                       f"The points on members are {_names(points)}")


Design = GliderDesign | GliderDesignV2
DEFAULT_DESIGN_VERSION = 2


def design_version(design: Design) -> int:
    return 2 if isinstance(design, GliderDesignV2) else 1


class _DesignLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        keys = set()
        for key, _ in node.value:
            if key.tag == "tag:yaml.org,2002:merge":
                continue
            name = self.construct_object(key, deep=deep)
            if not isinstance(name, str):
                raise ValueError(f"YAML keys must be strings (line {key.start_mark.line + 1})")
            if name in keys:
                raise ValueError(f"Duplicate YAML key {name!r} on line {key.start_mark.line + 1}")
            keys.add(name)
        return super().construct_mapping(node, deep=deep)


MISSING_FRAME_MESSAGE = (
    "design.yaml has no top-level `frame` key. Add `frame: station` and write every coordinate "
    "with x measured aft from your datum (nose at the smallest x, tail at the largest), y to the "
    "right and z up."
)


def _is_point(value: object) -> bool:
    return (
        isinstance(value, (list, tuple))
        and len(value) == 3
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
    )


def _flip_raw_coordinates(raw: dict) -> dict:
    """Return a copy of a raw design mapping with every absolute coordinate frame-flipped.

    Only three kinds of field hold absolute coordinates: boom `start` / `end`, surface `root_le`
    and ballast `x_m`. Anything malformed is left untouched for the model validation to report.
    """
    out = dict(raw)

    def _flip_items(key: str, fields: tuple[str, ...], scalar_x: tuple[str, ...] = ()) -> None:
        items = raw.get(key)
        if not isinstance(items, list):
            return
        converted = []
        for item in items:
            if isinstance(item, dict):
                item = dict(item)
                for name in fields:
                    if _is_point(item.get(name)):
                        item[name] = list(flip_frame_point(item[name]))
                for name in scalar_x:
                    value = item.get(name)
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        item[name] = -float(value) + 0.0
            converted.append(item)
        out[key] = converted

    _flip_items("booms", ("start", "end"))
    _flip_items("surfaces", ("root_le",))
    _flip_items("ballast", (), scalar_x=("x_m",))
    return out


def _flip_graph_points(raw: dict) -> dict:
    """Return a copy of a raw v2 design mapping with every `points_m` entry frame-flipped.

    `points_m` is the only place a v2 design holds absolute coordinates. Anything malformed is
    left untouched for the model validation to report.
    """
    points = raw.get("points_m")
    if not isinstance(points, dict):
        return raw
    return {
        **raw,
        "points_m": {key: list(flip_frame_point(value)) if _is_point(value) else value for key, value in points.items()},
    }


def _check_version_key(raw: dict, expected: int | None) -> None:
    """Refuse a `schema_version` that is missing or wrong, in the words of the workspace's own format."""
    if "schema_version" not in raw:
        if expected == 2:
            raise ValueError("This workspace requires design v2. Add `schema_version: 2` at the top level of the file "
                             "and use the fields in DESIGN_SCHEMA.md")
        return
    version = raw["schema_version"]
    if expected == 1 and version != 1:
        raise ValueError("This workspace requires design v1. Remove `schema_version` and use the fields in "
                         "DESIGN_SCHEMA.md")
    if type(version) is int and version in (1, 2):
        if expected == 2 and version != 2:
            raise ValueError(f"This workspace requires design v2. Write `schema_version: 2`, not {version}")
        return
    if isinstance(version, str) and version.strip() == "2":
        raise ValueError(f"schema_version is the text {version!r}. Write the number without quotes: `schema_version: 2`")
    raise ValueError(f"Unsupported schema_version {version!r}. Write `schema_version: 2`")


def _model_at(node: Any, loc: tuple) -> type[BaseModel] | None:
    """The model that holds the last item of a pydantic error location, or None if it cannot be told."""
    tags = {"profile": GraphAirfoil, "plate": PlateAirfoil}
    for part in loc:
        while get_origin(node) is Annotated:
            node = get_args(node)[0]
        if isinstance(node, type) and issubclass(node, BaseModel):
            if part not in node.model_fields:
                return None
            node = node.model_fields[part].annotation
            continue
        if get_origin(node) in (dict, list):
            node = get_args(node)[-1]
        elif part in tags:
            node = tags[part]
        else:
            return None
    while get_origin(node) is Annotated:
        node = get_args(node)[0]
    return node if isinstance(node, type) and issubclass(node, BaseModel) else None


def _shown(value: Any) -> str:
    if isinstance(value, dict):
        return "a mapping"
    if isinstance(value, (list, tuple)):
        return "a list"
    text = repr(value)
    return text if len(text) <= 60 else text[:57] + "..."


def design_error_lines(exc: Exception) -> list[str]:
    """A failed load as one plain line per problem, without pydantic's type names, input dumps and links."""
    if isinstance(exc, DesignErrors):
        return list(exc.errors)
    if not isinstance(exc, ValidationError):
        return [str(exc)]
    root = GliderDesignV2 if exc.title == "GliderDesignV2" else GliderDesign
    lines: list[str] = []
    for err in exc.errors(include_url=False):
        loc, kind, value = err["loc"], err["type"], err.get("input")
        cause = (err.get("ctx") or {}).get("error")
        shown = [str(part) for i, part in enumerate(loc)
                 if not (part in ("profile", "plate") and i and loc[i - 1] == "airfoil") and part != "[key]"]
        where = ".".join(shown)
        if isinstance(cause, DesignErrors):
            lines += cause.errors
            continue
        if kind == "missing":
            text = "this required field is missing"
        elif kind == "extra_forbidden":
            owner = _model_at(root, loc[:-1])
            text = "unknown field" + (f". The fields here are {', '.join(owner.model_fields)}" if owner else "")
        elif kind == "value_error":
            text = str(cause)
        elif kind == "string_pattern_mismatch":
            text = f"an ID cannot contain spaces, and {value!r} does"
        elif kind in ("model_type", "dict_type"):
            text = f"this must be a mapping of fields, not {_shown(value)}"
        elif kind == "string_type":
            text = f"this must be text, not {_shown(value)}"
            if isinstance(value, (int, float)):
                text += ". Quote a name that looks like a number"
        else:
            text = f"{err['msg']}, not {_shown(value)}"
        lines.append(f"{where}: {text}" if where else text)
    return lines


def design_from_yaml(yaml_text: str, *, require_frame: bool = False, expected_version: int | None = None) -> Design:
    """Parse a design from a YAML string, converting its coordinates to the body frame.

    Unversioned files retain the original loader. Explicit versions never fall back.

    A v2 file is always written in the station frame. A v1 file without a `frame` key is read
    as legacy body-frame coordinates, unless ``require_frame`` is set: then it is refused, so
    that a design written from scratch cannot fall into the legacy frame by leaving the key out.

    ``expected_version`` is the design format of the workspace, if it has one: a file in the other
    format is then refused by name instead of being checked against the wrong fields.
    """
    raw = yaml.load(yaml_text, Loader=_DesignLoader)
    if not isinstance(raw, dict):
        raise ValueError("Design YAML must deserialize to a mapping/object")
    _check_version_key(raw, expected_version)
    if raw.get("schema_version") == 2:
        return GliderDesignV2.model_validate(_flip_graph_points(raw))
    frame = raw.get("frame")
    if frame is None:
        if require_frame:
            raise ValueError(MISSING_FRAME_MESSAGE)
        frame = BODY_FRAME
    if frame not in DESIGN_FRAMES:
        raise ValueError(f"Unknown design frame {frame!r}: use `frame: station`.")
    if frame == STATION_FRAME:
        raw = _flip_raw_coordinates(raw)
    raw = {**raw, "frame": frame}
    return GliderDesign.model_validate(raw)


def load_design(path: str | Path, *, require_frame: bool = False) -> Design:
    """Load and validate a GliderDesign from a YAML file path."""
    text = Path(path).read_text(encoding="utf-8")
    return design_from_yaml(text, require_frame=require_frame)


def design_to_yaml(design: Design) -> str:
    """Serialize a design to a clean YAML string, in the frame the design declares."""
    data = design.model_dump(mode="json", exclude_none=True)
    if isinstance(design, GliderDesignV2):
        data = _flip_graph_points(data)
        # An untabbed surface dumps as it always did.
        for surface in data["surfaces"].values():
            if not surface.get("tabs"):
                surface.pop("tabs", None)
    elif design.frame == STATION_FRAME:
        data = _flip_raw_coordinates(data)
    return yaml.safe_dump(data, sort_keys=False)


def save_design(design: Design, path: str | Path) -> None:
    """Save a GliderDesign to a YAML file."""
    Path(path).write_text(design_to_yaml(design), encoding="utf-8")
