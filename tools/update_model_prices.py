"""Refresh the bundled price snapshot Mission Control prefills endpoint price tables from.

Reads LiteLLM's model_prices_and_context_window.json (MIT licence, BerriAI/litellm) from a
local file or its GitHub URL, keeps chat models that have input and output prices, converts
$/token to $ per 1M tokens and writes src/gliderbench/data/model_prices.json.

    python tools/update_model_prices.py                 # download the current table
    python tools/update_model_prices.py path/to/file.json

The snapshot only ever prefills empty rows that the user then edits; nothing is fetched at
run time.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
OUT = Path(__file__).resolve().parents[1] / "src" / "gliderbench" / "data" / "model_prices.json"

FIELDS = {
    "input": "input_cost_per_token",
    "output": "output_cost_per_token",
    "cache_read": "cache_read_input_token_cost",
    "cache_write": "cache_creation_input_token_cost",
}


def _per_million(v: object) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return round(float(v) * 1_000_000, 6)


def trim(table: dict) -> dict:
    models = {}
    for key, entry in sorted(table.items()):
        if key == "sample_spec" or not isinstance(entry, dict):
            continue
        if entry.get("mode") not in (None, "chat", "responses", "completion"):
            continue
        row = {f: _per_million(entry.get(src)) for f, src in FIELDS.items()}
        if row["input"] is None or row["output"] is None:
            continue
        models[key] = row
    return models


def main() -> None:
    if len(sys.argv) > 1:
        raw = Path(sys.argv[1]).read_text(encoding="utf-8")
        source = f"LiteLLM model_prices_and_context_window.json ({Path(sys.argv[1]).name})"
    else:
        with urllib.request.urlopen(URL, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
        source = f"LiteLLM {URL}"
    models = trim(json.loads(raw))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "source": source,
        "license": "MIT, Copyright (c) 2023 Berri AI (https://github.com/BerriAI/litellm)",
        "snapshot_date": dt.date.today().isoformat(),
        "units": "USD per 1M tokens",
        "models": models,
    }
    OUT.write_text(json.dumps(doc, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(models)} models to {OUT}")


if __name__ == "__main__":
    main()
