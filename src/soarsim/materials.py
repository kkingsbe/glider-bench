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


# Frozen benchmark-v1 values: design v1 reads these six rows and nothing else. Design v2 uses the
# sourced `STOCK_MATERIALS` table further down.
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
    # A hot-wire cut foam block. The roughness factor is an assumption, taken equal to foamboard's:
    # a cut XPS surface, bare or taped or sheeted, is rougher than a covered balsa one.
    "foam_core": ConstructionProfile(
        name="foam_core",
        roughness_cd_factor=1.12,
        n_crit=3.0,
        min_rib_thickness_m=0.001,
        description="Hot-wire cut XPS foam core to the station airfoils, optionally sheeted in balsa and covered",
    ),
    # A constant-thickness sheet. The plate polars are measured on real plates, so no roughness penalty.
    "plate": ConstructionProfile(
        name="plate",
        roughness_cd_factor=1.00,
        n_crit=5.5,
        min_rib_thickness_m=0.001,
        description="Flat or circular-arc cambered sheet of one material (balsa, xps, foamboard) as the whole surface",
    ),
}


def get_construction_profile(name: str) -> ConstructionProfile:
    key = name.strip().lower()
    if key not in CONSTRUCTION_PROFILES:
        valid = ", ".join(sorted(CONSTRUCTION_PROFILES))
        raise ValueError(f"Unknown construction {name!r}; expected one of: {valid}")
    return CONSTRUCTION_PROFILES[key]


FOAMBOARD_SHEET_THICKNESS_M: float = 0.005
FOAM_CORE_MIN_THICKNESS_M: float = 0.004  # thinnest section a hot wire can cut at any station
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


# ---------------------------------------------------------------------------------------------
# Design v2 stock materials and coverings. Every value is fixed and nominal, with a source and a
# status word on each: [read] value read in the source, [derived] arithmetic on read values,
# [assumption] no source. There is no build-to-build variation.
# ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class StockMaterial(MaterialProperties):
    """A v2 material row. The inherited fields feed the structural model; the rest document it.

    `yield_strength_pa` is the failure stress named by `strength_basis`. Each `*_source` string is a
    citation followed by one of `[read]`, `[derived]` or `[assumption]`."""

    kind: str
    label: str
    strength_basis: str
    density_source: str
    modulus_source: str
    strength_source: str
    shear_source: str

    def sources(self) -> dict[str, str]:
        return {"density": self.density_source, "elastic modulus": self.modulus_source,
                "failure stress": self.strength_source, "shear strength": self.shear_source}


@dataclass(frozen=True)
class Covering:
    """A v2 covering. The areal density is per side, as applied."""

    name: str
    label: str
    areal_density_kg_m2: float
    source: str


SOURCE_STATUSES: tuple[str, ...] = ("[read]", "[derived]", "[assumption]")

_MONCAYO = ('Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de '
            'balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small '
            'clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602')
_WOOD_HANDBOOK = ("USDA Forest Products Laboratory, Wood Handbook FPL-GTR-190 (2010), ch. 5, Table 5-3a, "
                  "12% moisture rows, https://research.fs.usda.gov/treesearch/37427")
_DIXON = ('Dixon and Gibson, "The structure and mechanics of Moso bamboo material", J. R. Soc. Interface 2014, '
          "Table 2 averages, https://pmc.ncbi.nlm.nih.gov/articles/PMC4233722")
_TAP = ('Tap Plastics, "Pultruded Carbon Rods & Tubes" datasheet (2013), minimum properties for tube, '
        "https://www.tapplastics.com/image/pdf/Pultruded_Carbon_Rods__Tubes.pdf")
_EASY = ('Easy Composites, "XPS Extruded Polystyrene Foam" (Ravatherm XPS) product page, '
         "https://easycomposites.co.uk/xps-extruded-polystyrene-foam")
_FOAMBOARD_NOTE = ("Benchmark v1 value, no measured source. The mass (575 g/m2 at 5 mm) is in the range of heavy craft "
                   "boards (Elmer's 620 g/m2, Flite Test 'Comparing Foam Board'); stiffness and strength await a bend test. "
                   "[assumption]")
_PRUSA = 'Prusa Polymers, "Technical datasheet, Prusament PLA" v1.1 (2022), printed specimens, horizontal orientation'
_POLYMAKER = ('Polymaker, "PolyLite LW-PLA" technical data sheet v7.0 (2026), '
              "https://polymaker.com/wp-content/uploads/TDS_PolyLite_LW-PLA_v7.0_2026-04-09.pdf")


def _balsa(name, label, density, e, mor, shear, cls, basis):
    where = f"{_MONCAYO}, density class {cls} kg/m3"
    return StockMaterial(
        name=name, density_kg_m3=density, elastic_modulus_pa=e, yield_strength_pa=mor, shear_strength_pa=shear,
        kind="wood", label=label, strength_basis=basis,
        density_source=f"{where}; midpoint of the class bounds, the paper gives the bounds and not the class mean [derived]",
        modulus_source=f"{where}; modulus of elasticity [read]",
        strength_source=f"{where}; modulus of rupture [read]",
        shear_source=f"{where}; shear parallel to grain [read]",
    )


def _wood(name, label, density, sg, e, mor, shear, species):
    where = f"{_WOOD_HANDBOOK}, {species}"
    return StockMaterial(
        name=name, density_kg_m3=density, elastic_modulus_pa=e, yield_strength_pa=mor, shear_strength_pa=shear,
        kind="wood", label=label, strength_basis="modulus of rupture",
        density_source=f"{where}; specific gravity {sg} x 1.12 for 12% moisture [derived]",
        modulus_source=f"{where}; modulus of elasticity [read]",
        strength_source=f"{where}; modulus of rupture [read]",
        shear_source=f"{where}; shear parallel to grain [read]",
    )


STOCK_MATERIALS: dict[str, StockMaterial] = {m.name: m for m in (
    _balsa("balsa_light", "light (contest) balsa, 80-120 kg/m3 class", 100.0, 1.15e9, 8.3e6, 0.72e6, "80-120",
           "modulus of rupture, static bending"),
    _balsa("balsa", "medium balsa, 120-180 kg/m3 class", 150.0, 1.93e9, 15.1e6, 1.0e6, "120-180",
           "modulus of rupture"),
    _balsa("balsa_hard", "hard balsa, 180-220 kg/m3 class", 200.0, 2.51e9, 21.6e6, 1.72e6, "180-220",
           "modulus of rupture"),
    _wood("basswood", "American basswood", 414.0, 0.37, 10.1e9, 60e6, 6.8e6, "American basswood"),
    _wood("spruce", "Sitka spruce", 448.0, 0.40, 10.8e9, 70e6, 7.9e6, "Sitka spruce"),
    StockMaterial(
        name="bamboo", density_kg_m3=630.0, elastic_modulus_pa=10.56e9, yield_strength_pa=130e6, shear_strength_pa=11.8e6,
        kind="wood", label="Moso bamboo culm material", strength_basis="modulus of rupture",
        density_source=f"{_DIXON}; density [read]",
        modulus_source=f"{_DIXON}; flexural modulus [read]",
        strength_source=f"{_DIXON}; modulus of rupture [read]",
        shear_source="Deng et al. 2016, BioResources, shear parallel to grain of Moso culm segments 11.8-15.4 MPa, "
                     "lower value used [read]",
    ),
    StockMaterial(
        name="carbon", density_kg_m3=1500.0, elastic_modulus_pa=127e9, yield_strength_pa=1.37e9, shear_strength_pa=41.3e6,
        kind="composite", label="pultruded carbon fibre tube", strength_basis="flexural strength, datasheet minimum",
        density_source=f"{_TAP}; density 1.5 g/cm3 [read]",
        modulus_source=f"{_TAP}; flexural modulus 127 GPa [read]",
        strength_source=f"{_TAP}; flexural strength 1.37 GPa [read]",
        shear_source=f"{_TAP}; ultimate shear strength 41.3 MPa [read]",
    ),
    StockMaterial(
        name="xps", density_kg_m3=33.0, elastic_modulus_pa=20e6, yield_strength_pa=0.3e6, shear_strength_pa=0.25e6,
        kind="foam", label="extruded polystyrene foam (insulation board, Depron-type sheet)",
        strength_basis="compressive strength",
        density_source=f"{_EASY}; density 33 kg/m3 [read]",
        modulus_source=f"{_EASY}; elastic modulus 20 MPa [read]",
        strength_source=f"{_EASY}; compressive strength 0.3 MPa [read]",
        shear_source=f"{_EASY}; shear strength 250 kPa [read]",
    ),
    StockMaterial(
        name="foamboard", density_kg_m3=115.0, elastic_modulus_pa=0.35e9, yield_strength_pa=3.5e6, shear_strength_pa=0.8e6,
        kind="foam", label="5 mm paper-faced foamboard", strength_basis="assumed (see source)",
        density_source=_FOAMBOARD_NOTE, modulus_source=_FOAMBOARD_NOTE,
        strength_source=_FOAMBOARD_NOTE, shear_source=_FOAMBOARD_NOTE,
    ),
    StockMaterial(
        name="pla", density_kg_m3=1240.0, elastic_modulus_pa=2.3e9, yield_strength_pa=51e6, shear_strength_pa=29.4e6,
        kind="plastic", label="PLA, printed flat; loads across printed layers are not modelled",
        strength_basis="tensile yield, printed flat",
        density_source=f"{_PRUSA}; density 1.24 g/cm3, ISO 1183 [read]",
        modulus_source=f"{_PRUSA}; tensile modulus 2.3 GPa, ISO 527 [read]",
        strength_source=f"{_PRUSA}; tensile yield strength 51 MPa, ISO 527 [read]",
        shear_source=f"{_PRUSA}; tensile yield / sqrt(3), von Mises [derived]",
    ),
    StockMaterial(
        name="lw_pla", density_kg_m3=900.0, elastic_modulus_pa=1.69e9, yield_strength_pa=24.4e6, shear_strength_pa=14.1e6,
        kind="plastic", label="lightweight foaming PLA, printed X-Y; loads across printed layers are not modelled",
        strength_basis="tensile strength, printed X-Y",
        density_source=f"{_POLYMAKER}; density 0.9 g/cm3 [read]",
        modulus_source=f"{_POLYMAKER}; Young's modulus X-Y 1688.5 MPa [read]",
        strength_source=f"{_POLYMAKER}; tensile strength X-Y 24.4 MPa [read]",
        shear_source=f"{_POLYMAKER}; tensile strength / sqrt(3) [derived]",
    ),
)}


def stock_material(name: str) -> StockMaterial:
    """Return the v2 row for a stock material name."""
    key = name.strip().lower()
    if key not in STOCK_MATERIALS:
        valid = ", ".join(STOCK_MATERIALS)
        raise ValueError(f"Unknown stock material {name!r}; expected one of: {valid}")
    return STOCK_MATERIALS[key]


EXCLUDED_MATERIALS: dict[str, str] = {
    "lite_ply": "No datasheet for 3 mm light plywood was found, and no shear strength.",
    "eps": "Sources give bending and compressive strength (BEWI datasheet, ASTM D6817) but no shear strength, "
           "and the modulus only as a compliance minimum.",
    "epp": "No elastic modulus in the 20-45 kg/m3 range used for models, and no shear strength.",
    "depron": "No manufacturer datasheet could be opened. It is extruded polystyrene, so use `xps`.",
    "balsa above 220 kg/m3": "Outside the tested density range of the source.",
}

_TESA = ("tesa 4280 datasheet: 25 um polypropylene film, 42 um total; mass from assumed densities "
         "910 kg/m3 film and 1000 kg/m3 adhesive [assumption]")
_ORACOVER = 'Lanitz-Prena, "Technical Data" (2017)'
_MYLAR = "Mylar A datasheet (Mylar Specialty Films, 2024)"

COVERINGS: dict[str, Covering] = {c.name: c for c in (
    Covering("tissue", "Japanese tissue with two thinned coats of nitrate dope", 0.0236,
             "Esaki Japanese tissue 12.8 g/m2 (Hummingbird Model Products vendor page) plus two thinned coats of "
             "nitrate dope 10.8 g/m2 (Fat Lion covering-weight chart, 1.0 g/ft2) [derived]"),
    Covering("mylar_12", "12 um Mylar film, no adhesive", 0.0170,
             f"{_MYLAR}, 48 gauge yield 41,300 in2/lb; film only, no adhesive [derived]"),
    Covering("mylar_23", "23 um Mylar film, no adhesive", 0.0327,
             f"{_MYLAR}, 92 gauge yield 21,500 in2/lb; film only [derived]"),
    Covering("film_light", "12 um iron-on polyester film with adhesive (ORALIGHT)", 0.036,
             f"{_ORACOVER}, ORALIGHT, 12 um iron-on polyester film with adhesive [read]"),
    Covering("film_standard", "23 um iron-on polyester film with adhesive (ORACOVER)", 0.064,
             f"{_ORACOVER}, ORACOVER 23 um, 64-109 g/m2 depending on colour, lightest value [read]"),
    Covering("paper", "80 g/m2 office paper", 0.080, "80 g/m2 office paper, grammage by definition (ISO 536) [read]"),
    Covering("card", "160 g/m2 card", 0.160, "160 g/m2 card, grammage by definition [read]"),
    Covering("packing_tape", "clear polypropylene packing tape", 0.040, _TESA),
)}

DEFAULT_BALSA_COVERING = "film_light"


# Covering (tissue / light mylar film). Design v1 only: v2 chooses from `COVERINGS`.
COVERING_AREAL_DENSITY_KG_M2: float = 0.025  # per side (top and bottom = 2 * 0.025)
MAX_RIB_SPACING_M: float = 0.12

# Ballast (lead / tungsten-putty)
BALLAST_DENSITY_KG_M3: float = 11340.0
# Design v2: lead must fit where it is put. These two numbers are benchmark rules, not physics.
# A pod holds lead in half its internal volume (the member passes through it, and the tapered ends cannot be filled).
BALLAST_POD_FILL_FRACTION: float = 0.5
# Lead let into a member (a bore, or holes and a slot in solid stock) runs this far along it at most.
BALLAST_MEMBER_LENGTH_M: float = 0.10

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


def stock_table_markdown() -> str:
    """The v2 material table, as shown to agents."""
    lines = ["| Name | Kind | Description | Density (kg/m3) | E (GPa) | Failure stress (MPa) and basis | Shear strength (MPa) |",
             "| :--- | :--- | :--- | ---: | ---: | :--- | ---: |"]
    for m in STOCK_MATERIALS.values():
        lines.append(f"| `{m.name}` | {m.kind} | {m.label} | {m.density_kg_m3:g} | {m.elastic_modulus_pa / 1e9:g} | "
                     f"{m.yield_strength_pa / 1e6:g}, {m.strength_basis} | {m.shear_strength_pa / 1e6:g} |")
    return "\n".join(lines)


def covering_table_markdown() -> str:
    """The v2 covering table, as shown to agents."""
    lines = ["| Name | Description | g/m2 per side |", "| :--- | :--- | ---: |"]
    for c in COVERINGS.values():
        lines.append(f"| `{c.name}` | {c.label} | {c.areal_density_kg_m2 * 1000:g} |")
    return "\n".join(lines)


def materials_markdown() -> str:
    """Render docs/design-v2/materials.md: every value with its source and status."""
    out = [
        "# Design v2 materials and coverings",
        "",
        "Generated from `src/soarsim/materials.py` by `soarsim.materials.materials_markdown()`. A test fails if this",
        "file is out of date. Do not edit it by hand.",
        "",
        "Every value is a fixed nominal value for that material. There is no build-to-build variation. Each value's",
        "source ends in a status: `[read]` the value was read in the source, `[derived]` arithmetic on read values",
        "(the source says what), `[assumption]` no source. The failure stress is the value named in the strength",
        "basis column.",
        "",
        "## Stock materials",
        "",
        stock_table_markdown(),
        "",
    ]
    for m in STOCK_MATERIALS.values():
        out += [f"### `{m.name}`", "", f"{m.label}. Strength basis: {m.strength_basis}.", ""]
        out += [f"- **{key}**: {text}" for key, text in m.sources().items()]
        out.append("")
    out += ["## Coverings", "", "The areal density is per side, as applied. A `balsa_rib` surface carries one layer on each",
            "side. Without a `covering` it uses `film_light`.", "", covering_table_markdown(), ""]
    out += [f"- **`{c.name}`**: {c.source}" for c in COVERINGS.values()]
    out += ["", "## Left out", "", "Materials the roadmap names that have no row, and why.", ""]
    out += [f"- **`{name}`**: {reason}" for name, reason in EXCLUDED_MATERIALS.items()]
    guessed = [f"`{m.name}` {key}" for m in STOCK_MATERIALS.values() for key, s in m.sources().items()
               if s.endswith("[assumption]")] + [f"`{c.name}` areal density" for c in COVERINGS.values()
                                                 if c.source.endswith("[assumption]")]
    out += ["", "## Still assumptions", "", "Values with no source yet: " + ", ".join(guessed) + ".", ""]
    return "\n".join(out)
