"""Endpoint profiles (`$GLIDERBENCH_HOME/endpoints.json`, default `./.gliderbench`) and model listing."""

from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
from typing import Any

from gliderbench.agent_runner import _http_json, _normalize_base_url

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

# The profile offered before any is saved. In the compose stack the model server is on the Docker
# host, which the container reaches as host.docker.internal, not localhost; compose sets this.
DEFAULT_BASE_URL_ENV = "GLIDERBENCH_DEFAULT_BASE_URL"

FALLBACK_BASE_URL = "http://localhost:8888/v1"


def default_profile() -> dict[str, Any]:
    return {
        "name": "local",
        "base_url": os.environ.get(DEFAULT_BASE_URL_ENV) or FALLBACK_BASE_URL,
        "api_key": None,
        "default_model": None,
    }


class ApiError(Exception):
    """An error that maps straight to an HTTP status + `{"error": message}`."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def default_endpoints_path() -> Path:
    """`$GLIDERBENCH_HOME/endpoints.json`, or `./.gliderbench/endpoints.json` when it is unset.

    The default sits in the working directory, next to the runs, rather than in the user's
    home folder: a process that is confined to its workspace can still save there.
    """
    home = os.environ.get("GLIDERBENCH_HOME")
    base = Path(home) if home else Path.cwd() / ".gliderbench"
    return base.resolve() / "endpoints.json"


def _opt_str(value: Any, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ApiError(400, f"'{field}' must be a string")
    return value.strip() or None


class EndpointStore:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_endpoints_path()
        self._lock = threading.RLock()

    def _load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return [default_profile()]
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return [default_profile()]
        out = []
        for p in data.get("profiles", []) if isinstance(data, dict) else []:
            if isinstance(p, dict) and isinstance(p.get("name"), str) and isinstance(p.get("base_url"), str):
                out.append(
                    {
                        "name": p["name"],
                        "base_url": p["base_url"],
                        "api_key": p.get("api_key") or None,
                        "default_model": p.get("default_model") or None,
                    }
                )
        return out

    def _save(self, profiles: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps({"profiles": profiles}, indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.path)

    def get(self, name: str) -> dict[str, Any] | None:
        """Full profile including the api_key (server-internal use only)."""
        with self._lock:
            for p in self._load():
                if p["name"] == name:
                    return p
        return None

    def list_public(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "name": p["name"],
                    "base_url": p["base_url"],
                    "default_model": p["default_model"],
                    "has_key": bool(p["api_key"]),
                }
                for p in self._load()
            ]

    def upsert(self, body: dict[str, Any]) -> dict[str, Any]:
        name = body.get("name")
        if not isinstance(name, str) or not NAME_RE.match(name):
            raise ApiError(400, "'name' must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
        base_url = body.get("base_url")
        if not isinstance(base_url, str) or not re.match(r"^https?://\S+$", base_url.strip()):
            raise ApiError(400, "'base_url' must be an http(s) URL")
        if "default_model" in body:
            default_model = _opt_str(body["default_model"], "default_model")
        else:
            default_model = None
        api_key_given = "api_key" in body and body["api_key"] is not None
        if api_key_given and not isinstance(body["api_key"], str):
            raise ApiError(400, "'api_key' must be a string")
        with self._lock:
            profiles = self._load()
            existing = next((p for p in profiles if p["name"] == name), None)
            if "default_model" not in body and existing is not None:
                default_model = existing["default_model"]
            api_key = existing["api_key"] if existing else None
            if api_key_given:
                api_key = body["api_key"] or None
            new = {"name": name, "base_url": base_url.strip(), "api_key": api_key, "default_model": default_model}
            if existing is not None:
                profiles[profiles.index(existing)] = new
            else:
                profiles.append(new)
            self._save(profiles)
        return {"name": name, "base_url": new["base_url"], "default_model": default_model, "has_key": bool(api_key)}

    def delete(self, name: str) -> bool:
        with self._lock:
            profiles = self._load()
            kept = [p for p in profiles if p["name"] != name]
            if len(kept) == len(profiles):
                return False
            self._save(kept)
            return True


def list_models(base_url: str, api_key: str | None = None) -> list[dict[str, Any]]:
    """`/v1/models` as `[{"id", "loaded"}]`, loaded models first. Raises on upstream failure."""
    root = _normalize_base_url(base_url)
    res = _http_json(f"{root}/models", api_key=api_key, timeout=15.0)
    data = res.get("data") if isinstance(res, dict) else None
    if not isinstance(data, list):
        raise RuntimeError(f"Unexpected response from {root}/models")
    models = []
    for m in data:
        if not isinstance(m, dict) or "id" not in m:
            continue
        loaded = m.get("loaded") is True or (isinstance(m.get("status"), dict) and m["status"].get("value") == "loaded")
        models.append({"id": str(m["id"]), "loaded": bool(loaded)})
    return sorted(models, key=lambda m: not m["loaded"])  # stable: loaded first
