"""Model config: how a model is loaded and sampled for a run.

The config is one sparse JSON object. A key that is absent means "the server's default". It has
the same settings as the Run settings panel of Unsloth Studio and is applied through Studio's
``POST /v1/load`` before the first turn; ``sampling`` is merged into every chat request and works
on any OpenAI-compatible endpoint.

    {
      "context_length": 49152,            # tokens; absent = the server sizes the window
      "lora_path": "D:/loras/x.gguf",      # LoRA adapter GGUF, applied with --lora
      "kv_cache_dtype": "q4_0",
      "gpu_memory_mode": "manual",         # absent = the server fits the model to the GPUs
      "gpu_layers": 24, "n_cpu_moe": 0,    # manual mode only
      "vram_budget": 0.88,                 # share of VRAM a load may use (a server-wide setting)
      "disable_vision": true,
      "speculative_type": "mtp", "spec_draft_n_max": 2,
      "n_parallel": 1, "n_batch": 2048, "n_ubatch": 512, "tensor_parallel": true,
      "reasoning_budget": 2048, "reasoning_budget_message": "...",
      "chat_template_override": "{{ ... }}",
      "load_mode": "mmap", "ctx_checkpoints": 8, "cache_ram": 1024,
      "llama_extra_args": ["--rope-scaling", "yarn"],
      "sampling": {"temperature": 0.7, "top_p": 0.95, "top_k": 20, "min_p": 0.0,
                   "repetition_penalty": 1.0, "presence_penalty": 0.0, "seed": 42}
    }
"""

from __future__ import annotations

import json
import shlex
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

KV_CACHE_DTYPES = ("f32", "f16", "bf16", "q8_0", "q5_1", "q5_0", "q4_1", "q4_0", "iq4_nl")
SPECULATIVE_TYPES = ("auto", "off", "mtp", "mtp+ngram", "ngram", "dspark", "dflash")
# Spellings Studio also stores; kept as they are so a saved setting loads the way Studio loads it.
_SPECULATIVE_ALIASES = ("default", "draft-mtp", "draft-dspark", "draft-dflash", "ngram-mod", "ngram-simple", "eagle3")
_SPECULATIVE_OFF = ("none", "disable", "disabled")
DRAFT_N_MAX_SPEC_TYPES = ("mtp", "mtp+ngram", "draft-mtp", "dspark", "draft-dspark", "dflash", "draft-dflash", "eagle3")
LOAD_MODES = ("none", "mmap", "mlock", "mmap+mlock", "dio")
GPU_MEMORY_MODES = ("auto", "manual")

MAX_CONTEXT = 1_048_576
MAX_CHAT_TEMPLATE_BYTES = 262_144
MAX_EXTRA_ARGS = 256

# key -> (lowest, highest); every one is an integer, absent = server default
_INT_FIELDS: dict[str, tuple[int, int]] = {
    "context_length": (1, MAX_CONTEXT),
    "gpu_layers": (0, 100_000),
    "n_cpu_moe": (0, 100_000),
    "spec_draft_n_max": (1, 16),
    "n_parallel": (1, 64),
    "n_batch": (1, 65_536),
    "n_ubatch": (1, 65_536),
    "reasoning_budget": (-1, 2_147_483_647),
    "ctx_checkpoints": (0, 256),
    "cache_ram": (-1, 1_048_576),
}
_BOOL_FIELDS = ("disable_vision", "tensor_parallel")
_ENUM_FIELDS: dict[str, tuple[str, ...]] = {
    "kv_cache_dtype": KV_CACHE_DTYPES,
    "speculative_type": SPECULATIVE_TYPES + _SPECULATIVE_ALIASES,
    "load_mode": LOAD_MODES,
    "gpu_memory_mode": GPU_MEMORY_MODES,
}
# key -> (lowest, highest, integer)
_SAMPLING_FIELDS: dict[str, tuple[float, float, bool]] = {
    "temperature": (0.0, 2.0, False),
    "top_p": (0.0, 1.0, False),
    "top_k": (0, 1000, True),
    "min_p": (0.0, 1.0, False),
    "repetition_penalty": (0.0, 3.0, False),
    "presence_penalty": (-2.0, 2.0, False),
    "seed": (0, 2_147_483_647, True),
}

FIELD_ORDER = (
    "context_length", "lora_path", "kv_cache_dtype", "gpu_memory_mode", "gpu_layers", "n_cpu_moe",
    "vram_budget", "disable_vision", "speculative_type", "spec_draft_n_max", "n_parallel", "n_batch",
    "n_ubatch", "tensor_parallel", "reasoning_budget", "reasoning_budget_message",
    "chat_template_override", "load_mode", "ctx_checkpoints", "cache_ram", "llama_extra_args", "sampling",
)
SAMPLING_ORDER = tuple(_SAMPLING_FIELDS)


class ModelConfigError(ValueError):
    """A model config that cannot be used; the message names the offending key in quotes."""


def schema() -> dict[str, Any]:
    """Choices and bounds, for a UI that edits a config."""
    return {
        "kv_cache_dtypes": list(KV_CACHE_DTYPES),
        "speculative_types": list(SPECULATIVE_TYPES),
        "draft_n_max_types": [t for t in SPECULATIVE_TYPES if t in DRAFT_N_MAX_SPEC_TYPES],
        "load_modes": list(LOAD_MODES),
        "ints": {k: list(v) for k, v in _INT_FIELDS.items()},
        "sampling": {k: [lo, hi] for k, (lo, hi, _) in _SAMPLING_FIELDS.items()},
        "vram_budget": [0.1, 1.0],
    }


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def split_args(text: str) -> list[str]:
    """Split a command-line string into tokens. Backslashes are kept, so a Windows path survives."""
    lexer = shlex.shlex(text, posix=True, punctuation_chars=False)
    lexer.whitespace_split = True
    lexer.escape = ""
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError as exc:
        raise ModelConfigError(f"'llama_extra_args' {exc}") from None


def normalize_model_config(raw: Any, *, strict: bool = True) -> dict[str, Any]:
    """Validate a model config and return it sparse and in canonical key order.

    ``strict`` raises ModelConfigError on anything unusable; otherwise such values are dropped
    (used when reading settings another program saved).
    """
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ModelConfigError("'model_config' must be an object")

    def bad(key: str, why: str) -> None:
        if strict:
            raise ModelConfigError(f"'{key}' {why}")

    out: dict[str, Any] = {}
    known = set(FIELD_ORDER)
    for key in raw:
        if key not in known:
            bad(str(key), "is not a model setting")

    for key, (lo, hi) in _INT_FIELDS.items():
        v = raw.get(key)
        if v is None or v == "":
            continue
        if not _is_num(v) or float(v) != int(v):
            bad(key, "must be an integer")
        elif not (lo <= int(v) <= hi):
            bad(key, f"must be between {lo} and {hi}")
        else:
            out[key] = int(v)

    for key in _BOOL_FIELDS:
        v = raw.get(key)
        if v is None:
            continue
        if not isinstance(v, bool):
            bad(key, "must be true or false")
        elif v:
            out[key] = True

    for key, allowed in _ENUM_FIELDS.items():
        v = raw.get(key)
        if v is None or v == "":
            continue
        s = v.strip().lower() if isinstance(v, str) else None
        if key == "speculative_type" and s in _SPECULATIVE_OFF:
            s = "off"
        if s not in allowed:
            bad(key, f"must be one of {', '.join(allowed[: len(SPECULATIVE_TYPES)] if key == 'speculative_type' else allowed)}")
        elif not (key == "gpu_memory_mode" and s == "auto"):
            out[key] = s

    v = raw.get("vram_budget")
    if v is not None and v != "":
        if not _is_num(v) or not (0.1 <= float(v) <= 1.0):
            bad("vram_budget", "must be between 0.1 and 1")
        else:
            out["vram_budget"] = round(float(v), 3)

    for key, limit in (("lora_path", 4096), ("reasoning_budget_message", 4096), ("chat_template_override", MAX_CHAT_TEMPLATE_BYTES)):
        v = raw.get(key)
        if v is None:
            continue
        if not isinstance(v, str):
            bad(key, "must be a string")
            continue
        text = v if key == "chat_template_override" else v.strip()
        if not text.strip():
            continue
        if len(text.encode("utf-8")) > limit:
            bad(key, f"is longer than {limit} bytes")
        elif key != "chat_template_override" and any(ord(c) < 32 for c in text):
            bad(key, "must be a single line")
        else:
            out[key] = text

    v = raw.get("llama_extra_args")
    if v is not None and v != "" and v != []:
        try:
            tokens = split_args(v) if isinstance(v, str) else v
        except ModelConfigError:
            if strict:
                raise
            tokens = []
        if not isinstance(tokens, (list, tuple)) or not all(isinstance(t, str) and t and "\x00" not in t for t in tokens):
            bad("llama_extra_args", "must be a list of non-empty strings")
        elif len(tokens) > MAX_EXTRA_ARGS:
            bad("llama_extra_args", f"holds more than {MAX_EXTRA_ARGS} tokens")
        elif tokens:
            out["llama_extra_args"] = list(tokens)

    v = raw.get("sampling")
    if v is not None:
        if not isinstance(v, dict):
            bad("sampling", "must be an object")
            v = {}
        sampling: dict[str, Any] = {}
        for key in v:
            if key not in _SAMPLING_FIELDS:
                bad(str(key), "is not a sampling setting")
        for key, (lo, hi, integer) in _SAMPLING_FIELDS.items():
            x = v.get(key)
            if x is None or x == "":
                continue
            if not _is_num(x) or (integer and float(x) != int(x)):
                bad(key, f"must be {'an integer' if integer else 'a number'}")
            elif not (lo <= x <= hi):
                bad(key, f"must be between {lo:g} and {hi:g}")
            else:
                sampling[key] = int(x) if integer else float(x)
        if sampling:
            out["sampling"] = sampling

    # Settings that mean nothing without the one they hang off are dropped, not kept as noise.
    if out.get("gpu_memory_mode") != "manual":
        out.pop("gpu_layers", None)
        out.pop("n_cpu_moe", None)
    if out.get("speculative_type") not in DRAFT_N_MAX_SPEC_TYPES:
        out.pop("spec_draft_n_max", None)
    if out.get("reasoning_budget") == -1:
        out.pop("reasoning_budget")
    return {k: out[k] for k in FIELD_ORDER if k in out}


def has_load_settings(config: dict[str, Any] | None) -> bool:
    """True when the config asks for anything beyond per-request sampling."""
    return bool(config) and any(k != "sampling" for k in config)


def sampling_payload(config: dict[str, Any] | None) -> dict[str, Any]:
    """Sampling settings as chat-completion request fields (temperature is the run's own setting)."""
    sampling = (config or {}).get("sampling") or {}
    return {k: sampling[k] for k in SAMPLING_ORDER if k in sampling and k != "temperature"}


def read_model_config_file(path: str | Path) -> dict[str, Any] | None:
    """A config from a JSON file: the config itself, or a run.json holding it at params.model_config.

    Returns None when a run.json names no model config."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("params"), dict):
        raw = data["params"].get("model_config")
        return None if raw is None else normalize_model_config(raw)
    return normalize_model_config(data)


def summarize(config: dict[str, Any] | None) -> str:
    """One short line for logs: `ctx 49152 · kv q4_0 · 3 more`."""
    if not config:
        return "server defaults"
    parts = []
    if "context_length" in config:
        parts.append(f"ctx {config['context_length']}")
    if "kv_cache_dtype" in config:
        parts.append(f"kv {config['kv_cache_dtype']}")
    if "speculative_type" in config:
        parts.append(f"spec {config['speculative_type']}")
    if "n_parallel" in config:
        parts.append(f"{config['n_parallel']} slot{'s' if config['n_parallel'] != 1 else ''}")
    rest = len([k for k in config if k not in ("context_length", "kv_cache_dtype", "speculative_type", "n_parallel")])
    if rest:
        parts.append(f"{rest} more" if parts else f"{rest} setting{'s' if rest != 1 else ''}")
    return " · ".join(parts)


# ---------------------------------------------------------------------------
# Unsloth Studio: applying a config, and reading the settings saved there
# ---------------------------------------------------------------------------

def _roots(base_url: str) -> tuple[str, str]:
    """(`…/v1` root, server origin) for a base URL given with or without `/v1`."""
    url = base_url.strip().rstrip("/")
    if not url.endswith("/v1"):
        url = f"{url}/v1"
    return url, url[: -len("/v1")]


class _HttpError(RuntimeError):
    def __init__(self, status: int, url: str, body: str) -> None:
        detail = body.strip()
        try:
            parsed = json.loads(body)
            if isinstance(parsed, dict):
                detail = parsed.get("detail") or parsed.get("error") or detail
                if isinstance(detail, dict):
                    detail = detail.get("message") or json.dumps(detail)
                elif isinstance(detail, list):  # pydantic validation errors
                    detail = "; ".join(
                        f"{'.'.join(str(p) for p in e.get('loc', []) if p != 'body')}: {e.get('msg')}" if isinstance(e, dict) else str(e)
                        for e in detail
                    )
        except json.JSONDecodeError:
            pass
        super().__init__(f"HTTP {status} from {url}: {str(detail)[:800]}")
        self.status = status
        self.detail = str(detail)


def _request(method: str, url: str, *, api_key: str | None, payload: Any = None, timeout: float = 20.0) -> Any:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        with _urlopen(url, data=data, headers=headers, method=method, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise _HttpError(exc.code, url, exc.read().decode("utf-8", errors="replace")) from None
    return json.loads(text) if text.strip() else None


def _urlopen(url: str, *, data: bytes | None, headers: dict[str, str], method: str, timeout: float) -> Any:
    """urlopen, trying IPv4 loopback first for `localhost`. Windows resolves the name to ::1 first
    and waits about two seconds before falling back when the server listens on IPv4 only."""
    parts = urllib.parse.urlsplit(url)
    if parts.hostname == "localhost":
        port = f":{parts.port}" if parts.port else ""
        ipv4 = urllib.parse.urlunsplit(parts._replace(netloc=f"127.0.0.1{port}"))
        req = urllib.request.Request(ipv4, data=data, headers={**headers, "Host": parts.netloc}, method=method)
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.URLError as exc:
            if not isinstance(exc.reason, ConnectionRefusedError):
                raise
            # nothing listens on IPv4 loopback: let the resolver pick
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers, method=method), timeout=timeout)


def build_load_request(model: str, config: dict[str, Any], *, quant: str | None = None) -> dict[str, Any]:
    """Body of Unsloth Studio's `POST /v1/load` for this config. Nothing is taken from the settings
    Studio saved for the model: the config is the whole statement of how the model is loaded."""
    body: dict[str, Any] = {"model_path": model, "use_saved_settings": False}
    if quant and ":" not in model:
        body["gguf_variant"] = quant
    body["max_seq_length"] = int(config.get("context_length") or 0)
    for src, dst in (
        ("kv_cache_dtype", "cache_type_kv"),
        ("speculative_type", "speculative_type"),
        ("spec_draft_n_max", "spec_draft_n_max"),
        ("n_parallel", "n_parallel"),
        ("n_batch", "n_batch"),
        ("n_ubatch", "n_ubatch"),
        ("reasoning_budget", "reasoning_budget"),
        ("reasoning_budget_message", "reasoning_budget_message"),
        ("chat_template_override", "chat_template_override"),
        ("load_mode", "load_mode"),
        ("ctx_checkpoints", "ctx_checkpoints"),
        ("cache_ram", "cache_ram"),
        ("tensor_parallel", "tensor_parallel"),
        ("disable_vision", "disable_vision"),
    ):
        if config.get(src) is not None:
            body[dst] = config[src]
    if config.get("gpu_memory_mode") == "manual":
        body["gpu_memory_mode"] = "manual"
        if config.get("gpu_layers") is not None:
            body["gpu_layers"] = config["gpu_layers"]
            if config.get("n_cpu_moe") is not None:
                body["n_cpu_moe"] = config["n_cpu_moe"]
    extra = list(config.get("llama_extra_args") or [])
    if config.get("lora_path"):
        extra += ["--lora", config["lora_path"]]
    # Always sent: a load that omits the field inherits the extras of the model's previous load.
    body["llama_extra_args"] = extra
    return body


def _model_quant(root: str, api_key: str | None, model: str) -> str | None:
    """The quant `/v1/models` lists for a bare repo id, so the load picks the same file a chat would."""
    if ":" in model:
        return None
    try:
        listing = _request("GET", f"{root}/models", api_key=api_key, timeout=15.0)
    except Exception:  # noqa: BLE001
        return None
    for m in (listing or {}).get("data") or []:
        if isinstance(m, dict) and m.get("id") == model and isinstance(m.get("quant"), str):
            return m["quant"]
    return None


def apply_model_config(
    base_url: str,
    api_key: str | None,
    model: str,
    config: dict[str, Any],
    *,
    timeout: float = 3600.0,
) -> dict[str, Any]:
    """Load `model` on an Unsloth Studio server with this config. Returns what the server reports.

    Raises RuntimeError with a message fit to show as the run's error when the server refuses the
    load or is not one that can load a model on request.
    """
    root, origin = _roots(base_url)
    out: dict[str, Any] = {}
    budget = config.get("vram_budget")
    if budget is not None:
        try:
            current = _request("GET", f"{origin}/api/settings/vram-budget", api_key=api_key)
            if not isinstance(current, dict) or abs(float(current.get("fraction") or 0) - float(budget)) > 1e-6:
                _request("PUT", f"{origin}/api/settings/vram-budget", api_key=api_key, payload={"fraction": budget})
            out["vram_budget"] = budget
        except _HttpError as exc:
            raise RuntimeError(f"Could not set the VRAM budget on {origin}: {exc.detail}") from None

    body = build_load_request(model, config, quant=_model_quant(root, api_key, model))
    try:
        res = _request("POST", f"{root}/load", api_key=api_key, payload=body, timeout=timeout)
    except _HttpError as exc:
        if exc.status in (404, 405, 501):
            raise RuntimeError(
                f"{root} cannot load a model with settings (no POST /v1/load; that needs Unsloth Studio). "
                "Remove the model's load settings, or keep only its sampling settings."
            ) from None
        raise RuntimeError(f"The server refused to load {model} with these settings: {exc.detail}") from None
    if isinstance(res, dict) and isinstance(res.get("_deferred_error"), dict):
        err = res["_deferred_error"]
        detail = err.get("detail")
        if isinstance(detail, dict):
            detail = detail.get("message") or json.dumps(detail)
        raise RuntimeError(f"The server failed to load {model} with these settings: {detail}")
    if not isinstance(res, dict):
        raise RuntimeError(f"Unexpected answer from {root}/load")
    for key in ("status", "model", "context_length", "memory_warning", "cache_type_kv", "effective_cache_type_kv"):
        if res.get(key) is not None:
            out[key] = res[key]
    return out


def _split_lora(args: list[str]) -> tuple[list[str], str | None]:
    """Take one plain `--lora PATH` out of an argument list (the form the LoRA field writes)."""
    hits = [i for i, t in enumerate(args) if t == "--lora" or t.startswith("--lora=")]
    scaled = any(t == "--lora-scaled" or t.startswith("--lora-scaled=") for t in args)
    if len(hits) != 1 or scaled:
        return args, None
    i = hits[0]
    if args[i].startswith("--lora="):
        path, rest = args[i][len("--lora="):], args[:i] + args[i + 1:]
    elif i + 1 < len(args) and not args[i + 1].startswith("-"):
        path, rest = args[i + 1], args[:i] + args[i + 2:]
    else:
        return args, None
    if not path or "," in path:
        return args, None
    return rest, path


def _drop_managed(args: list[str], managed: set[str], switches: set[str]) -> tuple[list[str], list[str]]:
    """Remove flags the server sets itself (it refuses them on a load), with their values."""
    kept: list[str] = []
    dropped: list[str] = []
    i = 0
    while i < len(args):
        tok = args[i]
        name = tok.split("=", 1)[0] if tok.startswith("--") else tok
        if tok.startswith("-") and name in managed:
            dropped.append(name)
            takes_value = "=" not in tok and name not in switches
            if takes_value and i + 1 < len(args) and not (args[i + 1].startswith("-") and not _looks_numeric(args[i + 1])):
                i += 1
        else:
            kept.append(tok)
        i += 1
    return kept, dropped


def _looks_numeric(tok: str) -> bool:
    try:
        float(tok)
    except ValueError:
        return False
    return True


def from_studio_override(row: Any, *, managed: set[str] | None = None, switches: set[str] | None = None) -> dict[str, Any]:
    """A config from one of Studio's saved per-model launch settings (snake_case rows)."""
    if not isinstance(row, dict):
        return {}
    raw: dict[str, Any] = {
        "context_length": row.get("custom_context_length") or row.get("max_seq_length"),
    }
    for key in (
        "kv_cache_dtype", "speculative_type", "spec_draft_n_max", "n_parallel", "n_batch", "n_ubatch",
        "reasoning_budget", "reasoning_budget_message", "chat_template_override", "load_mode",
        "ctx_checkpoints", "cache_ram", "gpu_memory_mode", "gpu_layers", "n_cpu_moe",
    ):
        raw[key] = row.get(key)
    for key in ("tensor_parallel", "disable_vision"):
        raw[key] = True if row.get(key) is True else None
    args = [str(a) for a in row.get("llama_extra_args") or [] if isinstance(a, (str, int, float))]
    if managed:
        args, _ = _drop_managed(args, managed, switches or set())
    args, lora = _split_lora(args)
    raw["llama_extra_args"] = args
    raw["lora_path"] = lora
    return normalize_model_config({k: v for k, v in raw.items() if v is not None}, strict=False)


_PRESET_KEYS = {
    "kvCacheDtype": "kv_cache_dtype", "speculativeType": "speculative_type", "specDraftNMax": "spec_draft_n_max",
    "nParallel": "n_parallel", "nBatch": "n_batch", "nUbatch": "n_ubatch", "reasoningBudget": "reasoning_budget",
    "reasoningBudgetMessage": "reasoning_budget_message", "chatTemplateOverride": "chat_template_override",
    "loadMode": "load_mode", "ctxCheckpoints": "ctx_checkpoints", "cacheRam": "cache_ram",
    "tensorParallel": "tensor_parallel", "disableVision": "disable_vision", "gpuMemoryMode": "gpu_memory_mode",
    "gpuLayers": "gpu_layers", "nCpuMoe": "n_cpu_moe", "llamaExtraArgs": "llama_extra_args",
}
_PRESET_SAMPLING = {
    "temperature": "temperature", "topP": "top_p", "topK": "top_k", "minP": "min_p",
    "repetitionPenalty": "repetition_penalty", "presencePenalty": "presence_penalty", "seed": "seed",
}


def from_studio_preset(preset: Any, *, managed: set[str] | None = None, switches: set[str] | None = None) -> dict[str, Any]:
    """A config from one of Studio's chat presets (camelCase `loadConfig` and `params`)."""
    if not isinstance(preset, dict):
        return {}
    load = preset.get("loadConfig") if isinstance(preset.get("loadConfig"), dict) else {}
    row: dict[str, Any] = {dst: load.get(src) for src, dst in _PRESET_KEYS.items()}
    row["custom_context_length"] = load.get("customContextLength") or load.get("maxSeqLength")
    for key in ("custom_context_length", "n_parallel", "n_batch", "n_ubatch", "ctx_checkpoints", "cache_ram", "gpu_layers"):
        if isinstance(row.get(key), float) and row[key].is_integer():
            row[key] = int(row[key])
    config = from_studio_override(row, managed=managed, switches=switches)
    params = preset.get("params") if isinstance(preset.get("params"), dict) else {}
    sampling = {}
    for src, dst in _PRESET_SAMPLING.items():
        v = params.get(src)
        if _is_num(v):
            sampling[dst] = int(v) if _SAMPLING_FIELDS[dst][2] and float(v).is_integer() else v
    merged = normalize_model_config({**config, "sampling": sampling}, strict=False)
    return merged


def fetch_studio_catalog(base_url: str, api_key: str | None, model: str | None = None) -> dict[str, Any]:
    """What an Unsloth Studio server has saved: per-model launch settings, chat presets, the VRAM
    budget and what is loaded now. `supported` is False for a server that is not Studio (or one
    this key may not read settings from); everything else is then empty."""
    from concurrent.futures import ThreadPoolExecutor

    root, origin = _roots(base_url)
    out: dict[str, Any] = {
        "supported": False, "reason": None, "saved": [], "resolved_key": None, "presets": [],
        "vram_budget": None, "loaded": None, "quant": None,
    }

    def get(url: str, timeout: float = 20.0) -> Any:
        try:
            return _request("GET", url, api_key=api_key, timeout=timeout)
        except Exception as exc:  # noqa: BLE001
            return exc

    with ThreadPoolExecutor(max_workers=5) as pool:
        f_quant = pool.submit(_model_quant, root, api_key, model) if model else None
        f_flags = pool.submit(get, f"{root}/llama-flags", 30.0)
        f_chat = pool.submit(get, f"{origin}/api/chat/settings")
        f_budget = pool.submit(get, f"{origin}/api/settings/vram-budget")
        f_status = pool.submit(get, f"{root}/status")
        quant = f_quant.result() if f_quant is not None else None
        out["quant"] = quant
        query = ""
        if model:
            q = {"model_id": model}
            if quant:
                q["gguf_variant"] = quant
            query = "?" + urllib.parse.urlencode(q)
        overrides = get(f"{origin}/api/settings/openai-auto-switch/overrides{query}")
        flags, chat, budget, status = f_flags.result(), f_chat.result(), f_budget.result(), f_status.result()

    if isinstance(overrides, _HttpError):
        out["reason"] = "not_studio" if overrides.status in (404, 405) else f"HTTP {overrides.status}: {overrides.detail[:200]}"
        return out
    if isinstance(overrides, Exception):
        out["reason"] = f"{type(overrides).__name__}: {overrides}"
        return out
    if not isinstance(overrides, dict) or not isinstance(overrides.get("overrides"), dict):
        out["reason"] = "not_studio"
        return out
    out["supported"] = True

    managed: set[str] = set()
    switches: set[str] = set()
    if isinstance(flags, dict):
        managed = {str(f) for f in flags.get("managed") or []}
        switches = {str(f) for f in flags.get("switch_flags") or []}

    resolved_key = overrides.get("resolved_key") if isinstance(overrides.get("resolved_key"), str) else None
    out["resolved_key"] = resolved_key
    for key, row in overrides["overrides"].items():
        config = from_studio_override(row, managed=managed, switches=switches)
        if config or key == resolved_key:
            out["saved"].append({"key": str(key), "config": config})

    settings = chat.get("settings") if isinstance(chat, dict) else None
    for preset in (settings.get("customPresets") if isinstance(settings, dict) else None) or []:
        if isinstance(preset, dict) and isinstance(preset.get("name"), str):
            out["presets"].append(
                {"name": preset["name"], "config": from_studio_preset(preset, managed=managed, switches=switches)}
            )

    if isinstance(budget, dict) and _is_num(budget.get("fraction")):
        out["vram_budget"] = {
            "fraction": budget["fraction"],
            "default": budget.get("default_fraction"),
            "min": budget.get("min_fraction", 0.1),
            "max": budget.get("max_fraction", 1.0),
        }

    if isinstance(status, dict):
        out["loaded"] = {
            "model": status.get("active_model"),
            "context_length": status.get("context_length"),
            "native_context_length": status.get("native_context_length"),
            "max_context_length": status.get("max_context_length"),
        }
    return out
