"""The design v2 lift solve is Weissinger's method (`AeroModel._build_influence`).

Bound vortex at the quarter chord, flow condition at the three-quarter chord, the two-dimensional self value taken out,
induced drag from the trailing wake only. The checks here are analytic: a plain rectangular wing against Helmbold's
formula, the long-wing limit of the lift influence, and the identity that the old lifting line is the special case in
which the lift influence is the wake influence.

Measured with `examples/reference_open_v2.yaml` rewritten as a rectangular wing of 0.1 m chord (the other surfaces left out of the
solve): the simulator's reduction factor over Helmbold's `AR / (2 + sqrt(AR^2 + 4))` is +6.0 % at aspect ratio 1.5, -1.5 % at 4
and -4.1 % at 10. Helmbold's formula is for an elliptic wing, which has the higher slope of the two planforms at moderate and high
aspect ratio, so the band is 8 %.
"""

from __future__ import annotations

import copy
import math
from pathlib import Path

import numpy as np
import pytest
import yaml

from soarsim.aero import AeroModel
from soarsim.airfoils import validate_airfoil
from soarsim.schema import design_from_yaml
from soarsim.structure import validate_design

ROOT = Path(__file__).resolve().parents[1]
CHORD_M = 0.1


def _rectangular_wing(aspect_ratio: float) -> AeroModel:
    """The open-class reference with its wing replaced by a rectangle of the given aspect ratio."""
    raw = yaml.safe_load((ROOT / "examples" / "reference_open_v2.yaml").read_text(encoding="utf-8"))
    half = 0.5 * aspect_ratio * CHORD_M
    raw["points_m"]["main_left"] = [0.33, -half, 0.0]
    raw["points_m"]["main_right"] = [0.33, half, 0.0]
    raw["sections"]["wing_tip"]["chord_m"] = CHORD_M
    raw["sections"]["wing_root"]["chord_m"] = CHORD_M
    design = design_from_yaml(yaml.safe_dump(raw), require_frame=True)
    validation = validate_design(design, airfoil_validator=validate_airfoil, allowed_construction="open")
    return AeroModel.from_design(design, validation)


def _main_wing(model: AeroModel) -> tuple[np.ndarray, np.ndarray]:
    idx, areas = [], []
    for batch, start, end in model._batch_slices:
        if batch.surface_name == "main_wing":
            idx += list(range(start, end))
            areas += list(batch.areas)
    return np.asarray(idx), np.asarray(areas)


def _reduction_factor(model: AeroModel) -> float:
    """Area-weighted `1 + C @ 1` of the main wing alone: the lift slope over 2 pi for a unit incidence."""
    idx, areas = _main_wing(model)
    influence = model._influence[np.ix_(idx, idx)]
    ratio = np.linalg.solve(np.eye(len(idx)) - 2.0 * np.pi * influence, np.ones(len(idx)))
    return float(np.sum(ratio * areas) / np.sum(areas))


@pytest.mark.parametrize("aspect_ratio", [1.5, 4.0, 10.0])
def test_rectangular_wing_follows_helmbold(aspect_ratio: float) -> None:
    factor = _reduction_factor(_rectangular_wing(aspect_ratio))
    helmbold = aspect_ratio / (2.0 + math.sqrt(aspect_ratio**2 + 4.0))
    assert abs(factor / helmbold - 1.0) < 0.08


def test_low_aspect_ratio_lift_is_below_prandtl() -> None:
    factor = _reduction_factor(_rectangular_wing(1.5))
    assert factor < 0.40  # Prandtl gives 0.43
    assert factor > 0.30


def test_long_wing_influence_vanishes_at_mid_span() -> None:
    """A very long straight wing: the three-quarter-chord flow of the whole horseshoe is the section's own two-dimensional flow."""
    model = _rectangular_wing(40.0)
    idx, _ = _main_wing(model)
    influence = model._influence[np.ix_(idx, idx)]
    half = len(idx) // 2
    mid = half // 2  # a strip well inside the left half
    diagonal = influence[mid, mid]
    assert diagonal < 0.0  # a downwash is negative with this convention
    assert abs(influence[mid].sum()) < 0.1 * abs(diagonal)


def test_old_lifting_line_is_the_special_case() -> None:
    """With the lift influence equal to the wake influence both matrices are the old coupling, also with parts detached."""
    raw = (ROOT / "examples" / "reference_chuck_v2.yaml").read_text(encoding="utf-8")
    design = design_from_yaml(raw, require_frame=True)
    validation = validate_design(design, airfoil_validator=validate_airfoil, allowed_construction="chuck")
    model = AeroModel.from_design(design, validation)
    assert not np.allclose(model._influence, model._influence_wake)
    model = copy.copy(model)
    model._influence = model._influence_wake.copy()
    fin = {b.component_id for b, _, _ in model._batch_slices if b.surface_name == "v_fin"}
    assert fin
    for removed in (set(), fin):
        model._removed = None
        model._update_coupling(removed)
        # The identity holds where the gain limit (singular values floored at 0.5) is not reached, as for these two.
        active = np.ones(model._n_strips)
        for batch, start, end in model._batch_slices:
            if batch.component_id in removed:
                active[start:end] = 0
        assert np.linalg.svd(np.eye(model._n_strips) - 2.0 * np.pi * model._influence * active, compute_uv=False).min() > 0.5
        np.testing.assert_allclose(model._drag_coupling, model._coupling, atol=1e-10)
