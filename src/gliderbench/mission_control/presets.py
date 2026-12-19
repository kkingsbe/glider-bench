"""Saved model configs (`$GLIDERBENCH_HOME/model_presets.json`) and the settings an endpoint offers."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from gliderbench.model_config import ModelConfigError, fetch_studio_catalog, normalize_model_config, schema

from .endpoints import ApiError

MAX_PRESETS = 200
MAX_NAME = 80


def _clean_name(name: Any) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ApiError(400, "'name' is required")
    name = " ".join(name.split())
    if len(name) > MAX_NAME or any(ord(c) < 32 for c in name):
        raise ApiError(400, f"'name' must be at most {MAX_NAME} characters on one line")
    return name


class PresetStore:
    """Named model configs the user saved in Mission Control. One JSON file, rewritten whole."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()

    def _load(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        out = []
        for p in data.get("presets", []) if isinstance(data, dict) else []:
            if isinstance(p, dict) and isinstance(p.get("name"), str):
                try:
                    out.append({"name": p["name"], "config": normalize_model_config(p.get("config"), strict=False)})
                except ModelConfigError:
                    continue
        return out

    def _save(self, presets: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps({"presets": presets}, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._load()

    def upsert(self, body: Any) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ApiError(400, "Body must be a JSON object")
        name = _clean_name(body.get("name"))
        try:
            config = normalize_model_config(body.get("config"))
        except ModelConfigError as exc:
            raise ApiError(400, str(exc)) from None
        if not config:
            raise ApiError(400, "A preset needs at least one setting")
        new = {"name": name, "config": config}
        with self._lock:
            presets = self._load()
            for i, p in enumerate(presets):
                if p["name"].casefold() == name.casefold():
                    presets[i] = new
                    break
            else:
                if len(presets) >= MAX_PRESETS:
                    raise ApiError(400, f"At most {MAX_PRESETS} presets can be saved")
                presets.append(new)
            self._save(presets)
        return new

    def delete(self, name: str) -> bool:
        with self._lock:
            presets = self._load()
            kept = [p for p in presets if p["name"] != name]
            if len(kept) == len(presets):
                return False
            self._save(kept)
            return True


def model_settings_catalog(base_url: str, api_key: str | None, model: str | None, store: PresetStore) -> dict[str, Any]:
    """Everything the model settings sheet needs for one endpoint and model: the bounds, the presets
    saved here, and (from an Unsloth Studio endpoint) the settings and presets saved there."""
    return {
        "schema": schema(),
        "presets": store.list(),
        "studio": fetch_studio_catalog(base_url, api_key, model),
    }
