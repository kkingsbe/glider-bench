"""What a run cost: API token pricing for cloud models, electricity for local ones.

Three layers:

* **Cost settings** (``normalize_cost_settings``) live on an endpoint profile (or inline in a
  sweep roster entry / ``--cost`` file)::

      {"mode": "tokens" | "energy" | None,
       "watts": 450,                 # energy: default system draw while the model generates
       "usd_per_kwh": 0.31,          # energy: overrides the app-wide electricity price
       "models": {"deepseek-chat": {"input": 0.27, "output": 1.10,
                                    "cache_read": 0.07, "cache_write": None,   # $ per 1M tokens
                                    "watts": None}}}                          # energy: per-model draw

* **Frozen rates** (``resolve_rates``): the settings above resolved for one model when a run
  starts and written to ``run.json`` as ``cost_rates``. Editing a price later never changes the
  cost of a run that already happened.

* **Per-call usage** (``CallRecord``) and the **cost summary** (``summarize_cost``). Usage is
  only ever what the server reported: nothing is estimated with a tokenizer, because estimates
  miss reasoning tokens and hide a server that is not reporting usage. A finished call without
  usage makes a token-priced run's cost unknown; a call cut off mid-stream (stopped run, dropped
  connection) makes it a lower bound.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

MODES = ("tokens", "energy")
PRICE_FIELDS = ("input", "output", "cache_read", "cache_write")  # $ per 1M tokens
PER_M = 1_000_000.0


class CostConfigError(ValueError):
    """A cost setting that cannot be used (bad mode, negative price, ...)."""


# --------------------------------------------------------------------------- settings


def _num(value: Any, where: str, *, allow_none: bool = True) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if allow_none:
            return None
        raise CostConfigError(f"{where} is required")
    if isinstance(value, bool):
        raise CostConfigError(f"{where} must be a number")
    try:
        f = float(value)
    except (TypeError, ValueError):
        raise CostConfigError(f"{where} must be a number") from None
    if not math.isfinite(f) or f < 0:
        raise CostConfigError(f"{where} must be a number of 0 or more")
    return f


def _model_rates(raw: Any, where: str) -> dict[str, float | None]:
    if not isinstance(raw, dict):
        raise CostConfigError(f"{where} must be an object")
    out: dict[str, float | None] = {}
    for key in (*PRICE_FIELDS, "watts"):
        out[key] = _num(raw.get(key), f"{where}.{key}")
    unknown = sorted(set(raw) - set(out))
    if unknown:
        raise CostConfigError(f"{where} has an unknown key '{unknown[0]}'")
    return out


def normalize_cost_settings(raw: Any) -> dict[str, Any] | None:
    """Validated cost settings, or None when ``raw`` is empty. Raises CostConfigError.

    Also accepts the flat inline form a sweep roster uses for a single model
    (``{mode: tokens, input: 0.27, output: 1.1}``): the flat rates become the ``"*"`` model,
    which applies to whatever model the run uses.
    """
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise CostConfigError("cost settings must be an object")
    mode = raw.get("mode")
    if mode in ("", "none"):
        mode = None
    if mode is not None and mode not in MODES:
        raise CostConfigError("cost 'mode' must be 'tokens', 'energy' or empty")
    models_in = raw.get("models") or {}
    if not isinstance(models_in, dict):
        raise CostConfigError("cost 'models' must be an object keyed by model id")
    models: dict[str, dict[str, float | None]] = {}
    for mid, rates in models_in.items():
        mid_s = str(mid).strip()
        if not mid_s:
            continue
        rates_n = _model_rates(rates, f"cost.models['{mid_s}']")
        if any(v is not None for v in rates_n.values()):
            models[mid_s] = rates_n
    flat = {k: raw[k] for k in PRICE_FIELDS if k in raw}
    if flat:
        rates_n = _model_rates(flat, "cost")
        models["*"] = {**rates_n, "watts": None}
    known = {"mode", "models", "watts", "usd_per_kwh", *PRICE_FIELDS}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise CostConfigError(f"cost settings have an unknown key '{unknown[0]}'")
    out = {
        "mode": mode,
        "watts": _num(raw.get("watts"), "cost.watts"),
        "usd_per_kwh": _num(raw.get("usd_per_kwh"), "cost.usd_per_kwh"),
        "models": models,
    }
    if out["mode"] is None and out["watts"] is None and out["usd_per_kwh"] is None and not models:
        return None
    return out


def merge_cost_settings(base: dict[str, Any] | None, override: dict[str, Any] | None) -> dict[str, Any] | None:
    """``override`` (an inline roster block) on top of ``base`` (an endpoint profile's settings)."""
    if not base:
        return override
    if not override:
        return base
    return {
        "mode": override.get("mode") or base.get("mode"),
        "watts": override["watts"] if override.get("watts") is not None else base.get("watts"),
        "usd_per_kwh": override["usd_per_kwh"] if override.get("usd_per_kwh") is not None else base.get("usd_per_kwh"),
        "models": {**(base.get("models") or {}), **(override.get("models") or {})},
    }


def freeze_cost_config(
    settings: dict[str, Any] | None, *, global_usd_per_kwh: float | None, source: str
) -> dict[str, Any] | None:
    """What a run copies at start: its endpoint's cost settings plus the app-wide $/kWh."""
    if not settings:
        return None
    return {**settings, "global_usd_per_kwh": global_usd_per_kwh, "source": source}


def cost_config_for(
    endpoint: str | None, inline: Any = None, *, endpoints_path: str | Path | None = None
) -> dict[str, Any] | None:
    """Frozen cost settings for a CLI or sweep run: a named endpoint profile's settings, an
    inline block on top of them, or both. None when neither is given (cost not tracked).

    Raises CostConfigError for an unknown profile or an invalid inline block.
    """
    inline_n = normalize_cost_settings(inline) if inline is not None else None
    if not endpoint and not inline_n:
        return None
    from gliderbench.mission_control.endpoints import EndpointStore

    store = EndpointStore(endpoints_path)
    base = None
    sources = []
    if endpoint:
        prof = store.get(endpoint)
        if prof is None:
            raise CostConfigError(f"Unknown endpoint profile '{endpoint}' (looked in {store.path})")
        base = prof.get("cost")
        sources.append(f"endpoint:{endpoint}")
    if inline_n:
        sources.append("inline")
    return freeze_cost_config(
        merge_cost_settings(base, inline_n),
        global_usd_per_kwh=store.settings()["usd_per_kwh"],
        source="+".join(sources),
    )


def read_cost_file(path: str | Path) -> dict[str, Any] | None:
    """Cost settings from a JSON or YAML file (the same keys an endpoint profile's ``cost`` has)."""
    text = Path(path).read_text(encoding="utf-8")
    try:
        raw = json.loads(text)
    except json.JSONDecodeError:
        import yaml

        raw = yaml.safe_load(text)
    return normalize_cost_settings(raw)


def _model_entry(models: dict[str, Any], model: str | None) -> dict[str, Any] | None:
    if not models:
        return None
    if model and model in models:
        return models[model]
    if model:
        low = model.lower()
        for k, v in models.items():
            if k.lower() == low:
                return v
    return models.get("*")


def resolve_rates(cost_config: dict[str, Any] | None, model: str | None) -> dict[str, Any] | None:
    """The rates one run is charged at, or None when the endpoint does not track cost.

    ``priced`` is False when the mode is set but a number the formula needs is missing (no
    price for this model, no watts, no $/kWh): such a run reports tokens and seconds, and its
    cost as unknown.
    """
    if not cost_config or not cost_config.get("mode"):
        return None
    mode = cost_config["mode"]
    entry = _model_entry(cost_config.get("models") or {}, model) or {}
    base = {"mode": mode, "model": model, "source": cost_config.get("source")}
    if mode == "tokens":
        rates = {k: entry.get(k) for k in PRICE_FIELDS}
        priced = rates["input"] is not None and rates["output"] is not None
        missing = None if priced else f"no input/output price for {model or 'this model'}"
        return {**base, **rates, "priced": priced, "missing": missing}
    watts = entry.get("watts") if entry.get("watts") is not None else cost_config.get("watts")
    kwh = cost_config.get("usd_per_kwh")
    kwh_source = "endpoint"
    if kwh is None:
        kwh, kwh_source = cost_config.get("global_usd_per_kwh"), "global"
    missing_parts = [n for n, v in (("watts", watts), ("$/kWh", kwh)) if v is None]
    return {
        **base,
        "watts": watts,
        "usd_per_kwh": kwh,
        "usd_per_kwh_source": kwh_source if kwh is not None else None,
        "priced": not missing_parts,
        "missing": f"no {' or '.join(missing_parts)} set" if missing_parts else None,
    }


# --------------------------------------------------------------------------- usage


def _int(v: Any) -> int | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def normalize_usage(raw: Any) -> dict[str, Any] | None:
    """One response's ``usage`` in a single shape, whatever OpenAI-compatible dialect sent it.

    * ``cached``: prompt tokens served from the provider's cache, a subset of ``prompt``
      (OpenAI/OpenRouter/llama.cpp ``prompt_tokens_details.cached_tokens``, DeepSeek
      ``prompt_cache_hit_tokens``).
    * ``cache_write``: prompt tokens written to the cache (OpenRouter ``cache_write_tokens``,
      Anthropic-style ``cache_creation_input_tokens``), also a subset of ``prompt``.
    * ``output``: completion tokens billed as output. Reasoning tokens are already inside
      ``completion_tokens``, except on Gemini's OpenAI-compatible layer, which leaves thinking
      tokens out of it; there ``total_tokens`` exceeds prompt + completion and the excess is
      billed as output too.
    * ``reported_usd``: the provider's own charge for the call (OpenRouter ``usage.cost``).
    """
    if not isinstance(raw, dict):
        return None
    prompt = _int(raw.get("prompt_tokens"))
    completion = _int(raw.get("completion_tokens"))
    if prompt is None and completion is None:
        prompt = _int(raw.get("input_tokens"))
        completion = _int(raw.get("output_tokens"))
    if prompt is None and completion is None:
        return None
    prompt = prompt or 0
    completion = completion or 0
    pd = raw.get("prompt_tokens_details") if isinstance(raw.get("prompt_tokens_details"), dict) else {}
    cd = raw.get("completion_tokens_details") if isinstance(raw.get("completion_tokens_details"), dict) else {}
    cached = _int(pd.get("cached_tokens"))
    if cached is None:
        cached = _int(raw.get("prompt_cache_hit_tokens"))
    if cached is None:
        cached = _int(raw.get("cache_read_input_tokens"))
    cache_write = _int(pd.get("cache_write_tokens"))
    if cache_write is None:
        cache_write = _int(raw.get("cache_creation_input_tokens"))
    reasoning = _int(cd.get("reasoning_tokens"))
    total = _int(raw.get("total_tokens"))
    output = completion
    if total is not None and total > prompt + completion:
        output = total - prompt
    cached = min(cached or 0, prompt)
    cache_write = min(cache_write or 0, prompt - cached)
    reported = raw.get("cost")
    reported_usd = None
    if isinstance(reported, (int, float)) and not isinstance(reported, bool) and math.isfinite(reported) and reported >= 0:
        reported_usd = float(reported)
    return {
        "prompt": prompt,
        "cached": cached,
        "cache_write": cache_write,
        "completion": completion,
        "output": output,
        "reasoning": reasoning or 0,
        "reported_usd": reported_usd,
    }


# usage_source values for one call
REPORTED = "reported"  # finished, server reported usage
MISSING = "missing"  # finished, server reported no usage
CUT_OFF = "cut_off"  # interrupted mid-stream: billed by the provider, usage never arrived
FAILED = "failed"  # the request failed before any output (HTTP error): nothing billed


@dataclass
class CallRecord:
    turn: int
    started_at: float
    llm_s: float
    usage_source: str
    usage: dict[str, Any] | None = None
    # usage that arrived on a call that was then cut off still counts
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["llm_s"] = round(self.llm_s, 4)
        return d


def token_cost_usd(usage: dict[str, Any], rates: dict[str, Any]) -> float | None:
    """Table price of one call's usage, or None when the model has no input/output price.

    Billed input = uncached prompt at the input rate + cached prompt at the cache-read rate +
    cache writes at the cache-write rate (each falling back to the input rate when blank).
    """
    if rates.get("input") is None or rates.get("output") is None:
        return None
    inp = float(rates["input"])
    cr = float(rates["cache_read"]) if rates.get("cache_read") is not None else inp
    cw = float(rates["cache_write"]) if rates.get("cache_write") is not None else inp
    uncached = usage["prompt"] - usage["cached"] - usage["cache_write"]
    usd = uncached * inp + usage["cached"] * cr + usage["cache_write"] * cw + usage["output"] * float(rates["output"])
    return usd / PER_M


def energy_cost_usd(llm_s: float, rates: dict[str, Any]) -> float | None:
    if rates.get("watts") is None or rates.get("usd_per_kwh") is None:
        return None
    kwh = float(rates["watts"]) * llm_s / 3600.0 / 1000.0
    return kwh * float(rates["usd_per_kwh"])


def summarize_cost(calls: list[dict[str, Any]], rates: dict[str, Any] | None) -> dict[str, Any]:
    """The cost block written to ``live_state.json`` and ``run_summary.json``.

    ``status``:
      * ``untracked``: the endpoint has no cost mode (tokens and seconds are still counted);
      * ``unpriced``: a mode is set but a rate is missing (see ``rates.missing``);
      * ``unknown``: token-priced and a finished call reported no usage;
      * ``lower_bound``: token-priced and a call was cut off before its usage arrived;
      * ``complete``.
    ``usd`` is None unless the status is complete or lower_bound.
    """
    tokens = {"prompt": 0, "cached": 0, "cache_write": 0, "completion": 0, "output": 0, "reasoning": 0}
    llm_s = 0.0
    counts = {REPORTED: 0, MISSING: 0, CUT_OFF: 0, FAILED: 0}
    reported_total = 0.0
    n_reported_usd = 0
    table_total = 0.0
    table_ok = True
    usd_mixed = 0.0  # per call: provider's charge when given, else the table price
    for c in calls:
        llm_s += float(c.get("llm_s") or 0.0)
        src = c.get("usage_source") or MISSING
        counts[src] = counts.get(src, 0) + 1
        u = c.get("usage")
        if not isinstance(u, dict):
            continue
        for k in tokens:
            tokens[k] += int(u.get(k) or 0)
        t = token_cost_usd(u, rates) if rates and rates.get("mode") == "tokens" else None
        if t is None:
            table_ok = False
        else:
            table_total += t
        if u.get("reported_usd") is not None:
            reported_total += float(u["reported_usd"])
            n_reported_usd += 1
            usd_mixed += float(u["reported_usd"])
        elif t is not None:
            usd_mixed += t
        else:
            usd_mixed = math.nan
    n_usage = sum(1 for c in calls if isinstance(c.get("usage"), dict))
    out: dict[str, Any] = {
        "basis": None,
        "status": "untracked",
        "usd": None,
        "usd_table": None,
        "usd_reported": round(reported_total, 6) if n_reported_usd else None,
        "llm_s": round(llm_s, 3),
        "tokens": tokens,
        "calls": len(calls),
        "calls_by_usage": counts,
        "rates": rates,
        "warnings": [],
    }
    if counts[MISSING]:
        out["warnings"].append(
            f"{counts[MISSING]} of {len(calls)} model call(s) finished without reporting token usage."
        )
    if counts[CUT_OFF]:
        out["warnings"].append(
            f"{counts[CUT_OFF]} model call(s) were cut off before the server reported usage; "
            "providers still bill them, so a token cost is a lower bound."
        )
    if not rates:
        return out
    mode = rates["mode"]
    out["basis"] = "api" if mode == "tokens" else "energy"
    if not rates.get("priced"):
        out["status"] = "unpriced"
        out["warnings"].append(f"Cost not priced: {rates.get('missing') or 'a rate is missing'}.")
        if mode == "tokens" and n_reported_usd and n_reported_usd == n_usage and not counts[MISSING]:
            # The provider priced every call itself: no table needed.
            out["status"] = "lower_bound" if counts[CUT_OFF] else "complete"
            out["usd"] = round(reported_total, 6)
            out["warnings"].pop()
        return out
    if mode == "energy":
        usd = energy_cost_usd(llm_s, rates)
        out["usd"] = round(usd, 6) if usd is not None else None
        out["status"] = "complete"
        return out
    out["usd_table"] = round(table_total, 6) if table_ok and n_usage else (0.0 if not n_usage else None)
    if counts[MISSING]:
        out["status"] = "unknown"
        return out
    if math.isnan(usd_mixed):
        out["status"] = "unknown"
        return out
    out["usd"] = round(usd_mixed, 6)
    out["status"] = "lower_bound" if counts[CUT_OFF] else "complete"
    return out


def fmt_usd(usd: float | None) -> str:
    if usd is None:
        return "—"
    if usd == 0:
        return "$0"
    if usd < 0.0001:
        return "< $0.0001"
    if usd < 0.01:
        return f"${usd:.4f}"
    if usd < 10:
        return f"${usd:.3f}"
    return f"${usd:,.2f}"


def describe_cost(cost: Any) -> str:
    """One line for a log: '$0.412 (API, 1.2M tokens)', '≥ $0.31 ...', or why it is unknown."""
    if not isinstance(cost, dict):
        return "not recorded"
    tok = cost.get("tokens") or {}
    n_tok = int(tok.get("prompt") or 0) + int(tok.get("output") or 0)
    detail = f"{n_tok:,} tokens, {float(cost.get('llm_s') or 0):.0f} s of model time"
    status = cost.get("status")
    basis = {"api": "API", "energy": "electricity"}.get(cost.get("basis") or "", "")
    if status == "complete":
        return f"{fmt_usd(cost.get('usd'))} ({basis}; {detail})"
    if status == "lower_bound":
        return f"≥ {fmt_usd(cost.get('usd'))} ({basis}, a call was cut off; {detail})"
    if status == "untracked":
        return f"not tracked for this endpoint ({detail})"
    why = "; ".join(cost.get("warnings") or []) or status
    return f"unknown ({why}; {detail})"


def cost_brief(cost: Any) -> dict[str, Any] | None:
    """The few fields a run list needs: usd, status, basis."""
    if not isinstance(cost, dict):
        return None
    return {
        "usd": cost.get("usd"),
        "status": cost.get("status"),
        "basis": cost.get("basis"),
        "llm_s": cost.get("llm_s"),
        "tokens": cost.get("tokens"),
        "calls": cost.get("calls"),
        "calls_by_usage": cost.get("calls_by_usage"),
        "warnings": cost.get("warnings"),
    }


# --------------------------------------------------------------------------- price snapshot

SNAPSHOT_PATH = Path(__file__).with_name("data") / "model_prices.json"


@lru_cache(maxsize=1)
def load_price_snapshot(path: str | None = None) -> dict[str, Any]:
    """The bundled, trimmed copy of LiteLLM's price table ({} when it is absent)."""
    p = Path(path) if path else SNAPSHOT_PATH
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


# base_url host -> LiteLLM provider prefix, for ids the endpoint reports without a provider
_HOST_PROVIDERS = (
    ("openrouter.ai", "openrouter"),
    ("api.deepseek.com", "deepseek"),
    ("api.openai.com", "openai"),
    ("api.anthropic.com", "anthropic"),
    ("generativelanguage.googleapis.com", "gemini"),
    ("api.mistral.ai", "mistral"),
    ("api.groq.com", "groq"),
    ("api.together.xyz", "together_ai"),
    ("api.fireworks.ai", "fireworks_ai"),
    ("api.x.ai", "xai"),
)


def _provider_for(base_url: str | None) -> str | None:
    host = re.sub(r"^https?://", "", str(base_url or "")).split("/")[0].lower()
    for h, prov in _HOST_PROVIDERS:
        if host == h or host.endswith("." + h):
            return prov
    return None


def suggest_prices(model_ids: list[str], base_url: str | None = None, snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    """Prefill suggestions ``{model id: {input, output, cache_read, cache_write, source_key}}``.

    Matching, most specific first: ``<provider>/<id>`` for the endpoint's host, the exact id,
    ``openrouter/<id>``, then a key whose last path segment equals the id when exactly one does.
    Models with no confident match are left out.
    """
    snap = snapshot if snapshot is not None else load_price_snapshot()
    models = snap.get("models") if isinstance(snap.get("models"), dict) else {}
    if not models:
        return {}
    by_tail: dict[str, list[str]] = {}
    for k in models:
        by_tail.setdefault(k.split("/")[-1].lower(), []).append(k)
    lower = {k.lower(): k for k in models}
    provider = _provider_for(base_url)
    out: dict[str, Any] = {}
    for mid in model_ids:
        m = str(mid).strip()
        if not m:
            continue
        cands = []
        if provider:
            cands.append(f"{provider}/{m}")
            if provider == "openrouter":
                cands.append(m)
        cands += [m, f"openrouter/{m}"]
        key = next((lower[c.lower()] for c in cands if c.lower() in lower), None)
        if key is None:
            tails = by_tail.get(m.split("/")[-1].lower()) or []
            if provider:
                pref = [t for t in tails if t.lower().startswith(provider + "/")]
                if len(pref) == 1:
                    tails = pref
            if len(tails) == 1:
                key = tails[0]
        if key is None:
            continue
        entry = models[key]
        out[m] = {f: entry.get(f) for f in PRICE_FIELDS} | {"source_key": key}
    return out
