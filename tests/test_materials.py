"""Design v2 stock materials, coverings and balsa grades, and the frozen design v1 table."""
from pathlib import Path
from typing import get_args

import pytest
import yaml
from pydantic import ValidationError

from gliderbench.workspace import starter_for
from soarsim import materials as mat
from soarsim.materials import COVERINGS, EXCLUDED_MATERIALS, STOCK_MATERIALS, STRUCTURAL_MATERIALS, stock_material
from soarsim.schema import BalsaGrade, CoveringName, StockMaterialName, design_from_yaml
from soarsim.schema_docs import schema_markdown
from soarsim.sim import simulate_flight
from soarsim.structure import validate_design

ROOT = Path(__file__).resolve().parents[1]

# Frozen benchmark-v1 rows: name -> density, modulus, yield strength, shear strength.
V1_SNAPSHOT = {
    "balsa": (160.0, 3.4e9, 20.0e6, 3.0e6),
    "spruce": (450.0, 10.0e9, 65.0e6, 7.5e6),
    "carbon": (1550.0, 120.0e9, 600.0e6, 60.0e6),
    "foamboard": (115.0, 0.35e9, 3.5e6, 0.8e6),
    "pla": (1240.0, 3.2e9, 50.0e6, 25.0e6),
    "lw_pla": (620.0, 1.4e9, 20.0e6, 10.0e6),
}

# Every [assumption] allowed in the tables. A new one must be added here on purpose.
ASSUMED = {("foamboard", "density"), ("foamboard", "elastic modulus"), ("foamboard", "failure stress"),
           ("foamboard", "shear strength")}


def raw(construction=None):
    return yaml.safe_load(starter_for(2, construction))


def build(data):
    design = design_from_yaml(yaml.safe_dump(data))
    result = validate_design(design)
    assert result.valid, result.errors
    return design, result


def surface_mass(result, prefix):
    return sum(m for key, m in result.component_masses.items() if key.startswith(prefix))


def test_v1_rows_are_frozen():
    assert set(STRUCTURAL_MATERIALS) == set(V1_SNAPSHOT)
    for name, values in V1_SNAPSHOT.items():
        m = STRUCTURAL_MATERIALS[name]
        assert (m.density_kg_m3, m.elastic_modulus_pa, m.yield_strength_pa, m.shear_strength_pa) == values
    assert mat.COVERING_AREAL_DENSITY_KG_M2 == 0.025


def test_every_value_has_a_source_and_a_status():
    assert set(STOCK_MATERIALS) == {"balsa_light", "balsa", "balsa_hard", "basswood", "spruce", "bamboo",
                                    "carbon", "xps", "foamboard", "pla", "lw_pla"}
    assumed = set()
    for m in STOCK_MATERIALS.values():
        assert m.name in STOCK_MATERIALS and m.kind in ("wood", "foam", "composite", "plastic")
        assert m.label and m.strength_basis
        assert len(m.sources()) == 4
        for key, source in m.sources().items():
            assert source.strip().endswith(mat.SOURCE_STATUSES), (m.name, key)
            if source.endswith("[assumption]"):
                assumed.add((m.name, key))
    assert assumed == ASSUMED
    covering_assumed = set()
    for c in COVERINGS.values():
        assert c.label and c.areal_density_kg_m2 > 0 and c.source.strip().endswith(mat.SOURCE_STATUSES), c.name
        if c.source.endswith("[assumption]"):
            covering_assumed.add(c.name)
    assert covering_assumed == {"packing_tape"}
    assert set(EXCLUDED_MATERIALS) == {"lite_ply", "eps", "epp", "depron", "balsa above 220 kg/m3"}


def test_schema_names_equal_the_table_keys():
    assert get_args(StockMaterialName) == tuple(STOCK_MATERIALS)
    assert get_args(CoveringName) == tuple(COVERINGS)
    assert set(get_args(BalsaGrade)) <= set(STOCK_MATERIALS)
    with pytest.raises(ValueError, match="Unknown stock material"):
        stock_material("unobtainium")


def test_unknown_material_or_covering_is_rejected_readably():
    data = raw()
    data["stock"]["main"]["material"] = "unobtainium"
    with pytest.raises(ValidationError, match="balsa_light"):
        design_from_yaml(yaml.safe_dump(data))
    data = raw()
    data["surfaces"]["main_wing"]["structure"]["covering"] = "gold_leaf"
    with pytest.raises(ValidationError, match="film_standard"):
        design_from_yaml(yaml.safe_dump(data))
    data = raw()
    data["surfaces"]["main_wing"]["structure"]["balsa_grade"] = "spruce"
    with pytest.raises(ValidationError, match="balsa_hard"):
        design_from_yaml(yaml.safe_dump(data))


def test_covering_changes_a_surface_mass_by_twice_area_times_density_difference():
    _, default = build(raw())
    data = raw()
    data["surfaces"]["main_wing"]["structure"]["covering"] = "tissue"
    _, tissue = build(data)
    assert default.structural_model.surface_sides  # film_light is the default
    area = sum(side.planform_area_m2 for (name, _), side in default.structural_model.surface_sides.items()
               if name == "main_wing")
    delta = surface_mass(default, "segment:wing:") - surface_mass(tissue, "segment:wing:")
    expected = 2 * area * (COVERINGS["film_light"].areal_density_kg_m2 - COVERINGS["tissue"].areal_density_kg_m2)
    assert delta == pytest.approx(expected, rel=1e-3)  # the covering is meshed in strips
    explicit = raw()
    explicit["surfaces"]["main_wing"]["structure"]["covering"] = "film_light"
    assert build(explicit)[1].mass_kg == pytest.approx(default.mass_kg, rel=1e-12)


def test_balsa_grade_sets_rib_and_strip_mass_and_strip_modulus():
    masses, moduli = {}, {}
    for grade in ("balsa_light", "balsa", "balsa_hard"):
        data = raw()
        data["surfaces"]["h_stab"]["structure"]["balsa_grade"] = grade
        _, result = build(data)
        masses[grade] = surface_mass(result, "segment:tailplane:")
        beam = result.structural_model.frame.beams["segment:tailplane:0"]
        moduli[grade] = {layer.name: layer.material.elastic_modulus_pa for layer in beam.layers if layer.name != "spar"}
    assert masses["balsa_light"] < masses["balsa"] < masses["balsa_hard"]
    # Rib and strip mass is linear in density and the grades are 50 kg/m3 apart.
    assert masses["balsa_hard"] - masses["balsa"] == pytest.approx(masses["balsa"] - masses["balsa_light"], rel=1e-9)
    for grade in masses:
        assert moduli[grade] == {"le_strip": STOCK_MATERIALS[grade].elastic_modulus_pa,
                                 "te_strip": STOCK_MATERIALS[grade].elastic_modulus_pa}


@pytest.mark.parametrize("construction", ["foamboard", "printed_pla"])
@pytest.mark.parametrize("field,value", [("covering", "tissue"), ("balsa_grade", "balsa_hard")])
def test_covering_and_grade_are_rejected_off_balsa_rib(construction, field, value):
    data = raw(construction)
    data["surfaces"]["main_wing"]["structure"][field] = value
    with pytest.raises(ValidationError, match="balsa_rib"):
        design_from_yaml(yaml.safe_dump(data))
    data["surfaces"]["main_wing"]["structure"][field] = None if field == "covering" else "balsa"
    build(data)  # the default value is still accepted


def test_new_stock_validates_and_flies():
    data = raw()
    data["stock"]["spine"]["material"] = "bamboo"
    data["stock"]["main"]["material"] = "basswood"
    data["stock"]["tail"]["material"] = "xps"
    design, result = build(data)
    flight = simulate_flight(design, validation=result, max_time=15)
    assert flight.termination == "ground_contact" and flight.x_land_m > 3


def test_generated_materials_page_is_current():
    committed = (ROOT / "docs/design-v2/materials.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert committed == mat.materials_markdown(), "regenerate docs/design-v2/materials.md from materials_markdown()"


def test_agent_reference_lists_every_material_and_covering():
    text = schema_markdown(2)
    for name in (*STOCK_MATERIALS, *COVERINGS):
        assert f"`{name}`" in text
    assert "balsa_grade" in text and "film_light" in text
    assert "`balsa_light`" not in schema_markdown(1)
