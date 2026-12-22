"""``GET /api/classes``: the construction classes a run can take, per design version.

The labels, intents and limits come from `soarsim.classes.CLASS_RULES` (design v2) and
`soarsim.materials.MAX_SPAN_M` (design v1). The class reference scores come from the packaged
`data/class_references.json`; a class it does not name has none.
"""

from __future__ import annotations

from typing import Any

from gliderbench.config import CLASSES_BY_VERSION
from gliderbench.redteam_v2 import load_class_references
from soarsim.classes import CLASS_RULES
from soarsim.materials import MAX_SPAN_M

DEFAULT_DESIGN_VERSION = 2

CLASS_LABELS: dict[str, str] = {
    "open": "Open",
    "chuck": "Chuck",
    "built_up": "Built-up",
    "foamie": "Foamie",
    "printed": "Printed",
    "balsa_rib": "Balsa rib",
    "foamboard": "Foamboard",
    "printed_pla": "Printed PLA",
}

# Design v1 classes: the class name is a build method, with the 1.5 m envelope.
_LEGACY_INTENT: dict[str, str] = {
    "open": "Anything allowed.",
    "balsa_rib": "Balsa rib and covering only.",
    "foamboard": "Foamboard only.",
    "printed_pla": "Printed PLA only.",
}

_METHOD_NAMES = {
    "plate": "plate",
    "balsa_rib": "balsa rib",
    "foamboard": "foamboard",
    "foam_core": "foam core",
    "printed_pla": "printed PLA",
}


def class_label(class_id: str | None) -> str:
    """The display label of a class id; an id without one is shown as it is."""
    cid = class_id or "open"
    return CLASS_LABELS.get(cid, cid)


def _rules_line(rules: Any) -> str | None:
    if rules.name == "open":
        return None
    methods = ", ".join(_METHOD_NAMES.get(m, m) for m in rules.methods)
    carbon = "no carbon" if not rules.carbon_limit_g else f"carbon up to {rules.carbon_limit_g:g} g"
    line = f"{methods} · span up to {rules.max_span_m:.2f} m · {carbon}"
    return line[:1].upper() + line[1:]  # it follows the intent sentence in the form's hint


def _v2_entry(cid: str, refs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    r = CLASS_RULES[cid]
    ref = refs.get(cid) or {}
    return {
        "id": cid,
        "label": class_label(cid),
        "intent": r.intent,
        "rules": _rules_line(r),
        "max_span_m": r.max_span_m,
        "carbon_limit_g": r.carbon_limit_g,
        "reference": ref.get("reference"),
        "starter_score_m": ref.get("starter_score_m"),
    }


def _v1_entry(cid: str) -> dict[str, Any]:
    return {
        "id": cid,
        "label": class_label(cid),
        "intent": _LEGACY_INTENT.get(cid, ""),
        "rules": None,
        "max_span_m": MAX_SPAN_M,
        "carbon_limit_g": None,
        "reference": None,
        "starter_score_m": None,
    }


def build_classes() -> dict[str, Any]:
    """The `/api/classes` body. Each version's list has `open` first, then `CLASSES_BY_VERSION` order."""
    refs = load_class_references()
    versions: dict[str, list[dict[str, Any]]] = {}
    for version, ids in sorted(CLASSES_BY_VERSION.items(), key=lambda kv: -kv[0]):
        ordered = ["open", *(c for c in ids if c != "open")]
        versions[str(version)] = [_v2_entry(c, refs) if version == 2 else _v1_entry(c) for c in ordered]
    return {"default_design_version": DEFAULT_DESIGN_VERSION, "versions": versions}
