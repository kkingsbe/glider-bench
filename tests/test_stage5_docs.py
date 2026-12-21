"""Stage 5 checks: dead `n_crit` is gone, stated rules match the code, agent text and register are current."""

from __future__ import annotations

import dataclasses
import re
import typing
from pathlib import Path

import pytest

from gliderbench.workspace import _build_readme
from soarsim import frame, materials, schema_docs
from soarsim.schema import BuildMethod

ROOT = Path(__file__).resolve().parents[1]
BUILD_METHODS = typing.get_args(BuildMethod)
LEAKAGE_TERMS = ("gliderbench", "held-out", "held_out", "benchmark", "eval seed", "eval_seed")
PAD_CONSTANTS = ("PAD_MASS_FACTOR", "PAD_COMPLIANCE_FACTOR", "PAD_STRENGTH_FACTOR")


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_construction_profile_has_no_n_crit() -> None:
    assert "n_crit" not in {f.name for f in dataclasses.fields(materials.ConstructionProfile)}
    assert set(materials.CONSTRUCTION_PROFILES) == set(BUILD_METHODS)
    for path in (ROOT / "src").rglob("*.py"):
        if path.name == "airfoils.py":
            continue  # the polar builders keep the transition argument, with one value
        assert "n_crit" not in path.read_text(encoding="utf-8"), path


@pytest.mark.parametrize("name", PAD_CONSTANTS)
def test_design_v2_readme_states_each_pad_factor(name: str) -> None:
    value = getattr(frame, name)
    assert f"| `{name}` | {value:.2f} |" in _read("docs/design-v2/README.md").replace("\r\n", "\n")


def test_assumptions_register_names_pad_factors_and_roughness_factors() -> None:
    register = _read("docs/design-v2/assumptions.md")
    for name in PAD_CONSTANTS:
        assert f"`{name}`" in register
        assert f"{getattr(frame, name):.2f}" in register
    rows = register.splitlines()
    for method, profile in materials.CONSTRUCTION_PROFILES.items():
        factor = f"{profile.roughness_cd_factor:.2f}"
        assert any(f"`{method}`" in row and f"| {factor} |" in row for row in rows), (method, factor)
    assert "docs/design-v2/assumptions.md" in _read("ROADMAP_V2.md")
    assert "assumptions.md" in _read("docs/design-v2/README.md")


@pytest.mark.parametrize("starting", ["starter", "blank"])
def test_v2_workspace_readme_names_every_build_method(starting: str) -> None:
    text = _build_readme(20, starting_design=starting, design_version=2)
    for method in BUILD_METHODS:
        assert f"`{method}`" in text, method
    assert "structure.method" in text
    assert not re.search(r"\b(three|3) construction", text, re.IGNORECASE)
    for method, profile in materials.CONSTRUCTION_PROFILES.items():
        assert f"`roughness_cd_factor = {profile.roughness_cd_factor:.2f}`" in text, method


def test_v2_schema_reference_names_every_build_method() -> None:
    text = schema_docs.schema_markdown(2)
    for method in BUILD_METHODS:
        assert f"`{method}`" in text, method
    assert "one transition setting" in " ".join(text.split())


def test_v1_workspace_text_still_lists_three_constructions() -> None:
    text = _build_readme(20, design_version=1)
    assert "`foam_layers: 1` or `2` for KFm" in text
    assert "`plate`" not in text and "`foam_core`" not in text


@pytest.mark.parametrize("version", [1, 2])
def test_agent_text_has_no_eval_leakage_terms(version: int) -> None:
    for text in (_build_readme(20, design_version=version), schema_docs.schema_markdown(version)):
        low = text.lower()
        for term in LEAKAGE_TERMS:
            assert term not in low, (version, term)
