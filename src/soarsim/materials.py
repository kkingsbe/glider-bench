"""Physical constants, material properties, and launch-envelope limits for built-up balsa gliders."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class MaterialProperties:
    """Isotropic/effective structural properties for built-up kit materials."""

    name: str
    density_kg_m3: float
    elastic_modulus_pa: float
    yield_strength_pa: float
    shear_strength_pa: float


BALSA = MaterialProperties(
    name="balsa",
    density_kg_m3=160.0,
    elastic_modulus_pa=3.4e9,
    yield_strength_pa=20.0e6,
    shear_strength_pa=3.0e6,
)

SPRUCE = MaterialProperties(
    name="spruce",
    density_kg_m3=450.0,
    elastic_modulus_pa=10.0e9,
    yield_strength_pa=65.0e6,
    shear_strength_pa=7.5e6,
)

CARBON = MaterialProperties(
    name="carbon",
    density_kg_m3=1550.0,
    elastic_modulus_pa=120.0e9,
    yield_strength_pa=600.0e6,
    shear_strength_pa=60.0e6,
)

FOAMBOARD = MaterialProperties(
    name="foamboard",
    density_kg_m3=115.0,  # 5 mm paper-faced foamboard (~575 g/m^2)
    elastic_modulus_pa=0.35e9,
    yield_strength_pa=3.5e6,
    shear_strength_pa=0.8e6,
)

PLA = MaterialProperties(
    name="pla",
    density_kg_m3=1240.0,
    elastic_modulus_pa=3.2e9,
    yield_strength_pa=50.0e6,
    shear_strength_pa=25.0e6,
)

LW_PLA = MaterialProperties(
    name="lw_pla",
    density_kg_m3=620.0,  # active-foaming lightweight PLA
    elastic_modulus_pa=1.4e9,
    yield_strength_pa=20.0e6,
    shear_strength_pa=10.0e6,
)

STRUCTURAL_MATERIALS: dict[str, MaterialProperties] = {
    "balsa": BALSA,
    "spruce": SPRUCE,
    "carbon": CARBON,
    "foamboard": FOAMBOARD,
    "pla": PLA,
    "lw_pla": LW_PLA,
}


@dataclass(frozen=True)
class ConstructionProfile:
    """Manufacturing & aerodynamic roughness constants per airframe construction class."""

    name: str
    roughness_cd_factor: float
    n_crit: float
    min_rib_thickness_m: float
    description: str


CONSTRUCTION_PROFILES: dict[str, ConstructionProfile] = {
    "balsa_rib": ConstructionProfile(
        name="balsa_rib",
        roughness_cd_factor=1.00,
        n_crit=5.5,
        min_rib_thickness_m=0.001,
        description="Built-up balsa ribs, LE/TE strips, spar, and tissue/film covering",
    ),
    "foamboard": ConstructionProfile(
        name="foamboard",
        roughness_cd_factor=1.12,
        n_crit=3.0,
        min_rib_thickness_m=0.005,
        description="5 mm paper-faced foamboard folded/flat/KFm construction with optional spar",
    ),
    "printed_pla": ConstructionProfile(
        name="printed_pla",
        roughness_cd_factor=1.04,
        n_crit=4.5,
        min_rib_thickness_m=0.0004,
        description="3D-printed thin-walled PLA/LW-PLA shell with internal print ribs and optional spar",
    ),
}


def get_construction_profile(name: str) -> ConstructionProfile:
    key = name.strip().lower()
    if key not in CONSTRUCTION_PROFILES:
        valid = ", ".join(sorted(CONSTRUCTION_PROFILES))
        raise ValueError(f"Unknown construction {name!r}; expected one of: {valid}")
    return CONSTRUCTION_PROFILES[key]


FOAMBOARD_SHEET_THICKNESS_M: float = 0.005
MIN_PRINT_WALL_M: float = 0.0004
MAX_PRINT_WALL_M: float = 0.0030
MIN_POD_WALL_M: float = 0.0006


def get_material(name: str) -> MaterialProperties:
    """Return MaterialProperties for a structural material name."""
    key = name.strip().lower()
    if key not in STRUCTURAL_MATERIALS:
        valid = ", ".join(sorted(STRUCTURAL_MATERIALS))
        raise ValueError(f"Unknown structural material {name!r}; expected one of: {valid}")
    return STRUCTURAL_MATERIALS[key]


# Covering (tissue / light mylar film)
COVERING_AREAL_DENSITY_KG_M2: float = 0.025  # per side (top and bottom = 2 * 0.025)
MAX_RIB_SPACING_M: float = 0.12

# Ballast (lead / tungsten-putty)
BALLAST_DENSITY_KG_M3: float = 11340.0

# Airframe bounding box limits
MAX_SPAN_M: float = 1.5
MAX_LENGTH_M: float = 1.5

# Standard launch environment constants
RELEASE_HEIGHT_M: float = 1.8
GRAVITY_MPS2: float = 9.80665
AIR_DENSITY_KG_M3: float = 1.225
AIR_KINEMATIC_VISCOSITY_M2_S: float = 1.48e-5

# Human hand-launch kinetic curve parameters
THROW_ENERGY_J: float = 24.0
ARM_EFFECTIVE_MASS_KG: float = 0.12

# Manufacturability minimums
MIN_SPAR_DIM_M: float = 0.0015
MIN_RIB_THICKNESS_M: float = 0.001
MIN_RIB_SPACING_M: float = 0.010
MIN_LE_TE_DIM_M: float = 0.0015
MIN_BOOM_DIM_M: float = 0.003
MIN_WALL_THICKNESS_M: float = 0.0004
SKIN_CLEARANCE_M: float = 0.0005  # per upper/lower surface clearance for covering + cap


def max_launch_speed(mass_kg: float) -> float:
    """Maximum human throw speed (m/s) for a glider of total mass `mass_kg`."""
    if mass_kg < 0.0:
        raise ValueError("mass_kg must be non-negative")
    return math.sqrt(2.0 * THROW_ENERGY_J / (ARM_EFFECTIVE_MASS_KG + mass_kg))
