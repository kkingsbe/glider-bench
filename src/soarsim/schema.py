"""Pydantic v2 design schema and YAML serialization helpers for built-up balsa gliders.

Body Coordinate Frame (FRD - Standard Aerospace):
    +x : forward (towards nose)
    +y : starboard (right wing)
    +z : down (towards belly; up is -z)
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal, Optional

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .materials import MIN_POD_WALL_M, MIN_WALL_THICKNESS_M

MaterialName = Literal["balsa", "spruce", "carbon", "foamboard", "pla", "lw_pla"]
ConstructionType = Literal["balsa_rib", "foamboard", "printed_pla"]
PrintedShellMaterial = Literal["pla", "lw_pla"]
CrossSectionShape = Literal["solid_rect", "hollow_rect", "solid_circle", "hollow_circle"]
SymmetryMode = Literal["mirrored", "single"]


class AirfoilSpec(BaseModel):
    """Arbitrary airfoil specification via NACA 4-digit, CST params, or raw (x, y) coords."""

    name: Optional[str] = None
    naca4: Optional[str] = None
    cst_upper: Optional[list[float]] = None
    cst_lower: Optional[list[float]] = None
    te_thickness_frac: float = Field(default=0.0, ge=0.0, le=0.02)
    coordinates: Optional[list[tuple[float, float]]] = None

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
                "AirfoilSpec must specify exactly one of: naca4, (cst_upper + cst_lower), or coordinates"
            )
        if has_coords and len(self.coordinates) < 16:
            raise ValueError("Raw airfoil coordinates must contain at least 16 (x, y) points")
        return self


class BoomSpec(BaseModel):
    """Structural fuselage or tail boom defined between two 3D body-frame points."""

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
        dz = -length_m * sin(dihedral_deg)   (positive dihedral angles upward, -z)
        dx = -length_m * tan(sweep_deg)      (positive sweep angles aft, -x)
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


class GraphLaunch(LaunchSpec, _GraphSpec):
    """Hand-launch velocity and attitude."""


class StockSpec(_GraphSpec):
    """Beam cross section. Width is the outside diameter for circular stock."""

    material: MaterialName
    shape: CrossSectionShape
    width_m: float = Field(gt=0)
    height_m: float | None = Field(None, gt=0)
    wall_thickness_m: float | None = Field(None, ge=MIN_WALL_THICKNESS_M)

    @model_validator(mode="after")
    def check_dimensions(self) -> StockSpec:
        h = self.height_m or self.width_m
        if self.shape.endswith("circle") and abs(h - self.width_m) > 1e-9:
            raise ValueError("Circular stock requires equal width and height")
        if self.shape.startswith("hollow"):
            if self.wall_thickness_m is None or self.wall_thickness_m >= min(h, self.width_m) / 2:
                raise ValueError("Hollow stock requires a wall thinner than half the smaller dimension")
        elif self.wall_thickness_m is not None:
            raise ValueError("Solid stock cannot have a wall_thickness_m")
        return self


class StationSpec(_GraphSpec):
    """A chord positioned about the member centreline at an absolute incidence."""

    chord_m: float = Field(gt=0)
    spar_x_frac: float = Field(gt=0.08, lt=0.75)
    incidence_deg: float = Field(ge=-30, le=30)
    airfoil: GraphAirfoil


ID = Annotated[str, Field(min_length=1, pattern=r"^\S+$")]


class MemberSpec(_GraphSpec):
    stock: ID
    path: list[ID] = Field(min_length=2)


class JointSpec(_GraphSpec):
    kind: Literal["bonded"]
    seam: tuple[ID, ID] | None = None


class PanelStructure(_GraphSpec):
    """Construction around the member. The member already supplies the spar."""

    rib_thickness_m: float = Field(default=0.002, gt=0)
    rib_spacing_m: float = Field(default=0.06, gt=0)
    le_width_m: float = Field(default=0.004, gt=0)
    le_height_m: float = Field(default=0.004, gt=0)
    te_width_m: float = Field(default=0.006, gt=0)
    te_height_m: float = Field(default=0.002, gt=0)
    foam_layers: int = Field(default=1, ge=1, le=2)
    shell_material: PrintedShellMaterial = "lw_pla"
    shell_wall_thickness_m: float = Field(default=0.0006, gt=0)


class SurfaceSpec(_GraphSpec):
    spar: ID
    stations: dict[ID, ID] = Field(min_length=2)
    structure: PanelStructure


class BodySpec(_GraphSpec):
    shape: Literal["ellipsoid_shell"]
    member: ID
    center: ID
    length_m: float = Field(gt=0.03, le=0.8)
    max_diameter_m: float = Field(gt=0.012, le=0.14)
    wall_thickness_m: float = Field(ge=MIN_POD_WALL_M)
    material: MaterialName

    @model_validator(mode="after")
    def check_shell(self) -> BodySpec:
        if self.length_m < 1.5 * self.max_diameter_m or self.wall_thickness_m >= 0.45 * self.max_diameter_m:
            raise ValueError("Shell requires length >= 1.5 diameters and wall < 0.45 diameters")
        return self


class PointMassSpec(_GraphSpec):
    at: ID
    material: Literal["lead"]
    mass_kg: float = Field(gt=0)


class GliderDesignV2(_GraphSpec):
    """Connected physical members with optional lifting skins, shells and point masses."""

    schema_version: Literal[2]
    name: str = Field(min_length=1)
    construction: ConstructionType
    reference_member: ID
    points_m: dict[ID, tuple[float, float, float]] = Field(min_length=2)
    stock: dict[ID, StockSpec] = Field(min_length=1)
    sections: dict[ID, StationSpec] = Field(min_length=1)
    members: dict[ID, MemberSpec] = Field(min_length=1)
    joints: dict[ID, JointSpec]
    surfaces: dict[ID, SurfaceSpec] = Field(min_length=1)
    bodies: dict[ID, BodySpec] = Field(default_factory=dict)
    masses: dict[ID, PointMassSpec] = Field(default_factory=dict)
    launch: GraphLaunch

    @model_validator(mode="after")
    def check_references(self) -> GliderDesignV2:
        if self.reference_member not in self.members:
            raise ValueError("Unknown reference_member")
        points = set()
        for name, member in self.members.items():
            if member.stock not in self.stock:
                raise ValueError(f"Member {name!r} references unknown stock {member.stock!r}")
            for key in member.path:
                if key not in self.points_m:
                    raise ValueError(f"Member {name!r} references unknown point {key!r}")
                points.add(key)
        spars = set()
        for name, surface in self.surfaces.items():
            if surface.spar not in self.members or surface.spar in spars:
                raise ValueError(f"Surface {name!r} needs a known, unshared spar member")
            spars.add(surface.spar)
            path = self.members[surface.spar].path
            if set(surface.stations) != set(path) or len(path) != len(surface.stations):
                raise ValueError(f"Surface {name!r} stations must exactly cover its spar path without repeats")
            for key in surface.stations.values():
                if key not in self.sections:
                    raise ValueError(f"Surface {name!r} references unknown section {key!r}")
        for point, joint in self.joints.items():
            if point not in points:
                raise ValueError(f"Joint {point!r} needs a point on a member")
            if joint.seam:
                if len(set(joint.seam)) != 2:
                    raise ValueError(f"Seam {point!r} needs two distinct surfaces")
                for name in joint.seam:
                    if name not in self.surfaces:
                        raise ValueError(f"Seam {point!r} references unknown surface {name!r}")
                    path = self.members[self.surfaces[name].spar].path
                    if point not in (path[0], path[-1]):
                        raise ValueError(f"Seam {point!r} must join surface endpoints")
        for name, body in self.bodies.items():
            if body.member not in self.members or body.center not in self.members[body.member].path:
                raise ValueError(f"Body {name!r} needs a center on its member")
        for name, mass in self.masses.items():
            if mass.at not in points:
                raise ValueError(f"Mass {name!r} must attach to a member point")
        return self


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


def design_from_yaml(yaml_text: str) -> Design:
    """Unversioned files retain the original loader. Explicit versions never fall back."""
    raw = yaml.load(yaml_text, Loader=_DesignLoader)
    if not isinstance(raw, dict):
        raise ValueError("Design YAML must deserialize to a mapping/object")
    if "schema_version" not in raw:
        return GliderDesign.model_validate(raw)
    version = raw["schema_version"]
    if type(version) is not int or version not in (1, 2):
        raise ValueError(f"Unsupported schema_version {version!r}. Use integer 2 or legacy v1.")
    return (GliderDesignV2 if version == 2 else GliderDesign).model_validate(raw)


def load_design(path: str | Path) -> Design:
    """Load and validate a GliderDesign from a YAML file path."""
    text = Path(path).read_text(encoding="utf-8")
    return design_from_yaml(text)


def design_to_yaml(design: Design) -> str:
    """Serialize a GliderDesign to a clean YAML string."""
    data = design.model_dump(mode="json", exclude_none=True)
    return yaml.safe_dump(data, sort_keys=False)


def save_design(design: Design, path: str | Path) -> None:
    """Save a GliderDesign to a YAML file."""
    Path(path).write_text(design_to_yaml(design), encoding="utf-8")
