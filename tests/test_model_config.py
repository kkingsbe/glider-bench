"""Model config: validation, the Unsloth Studio load call, reading Studio's saved settings,
and a real `run-agent` worker that loads its model with a config before the first turn."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from gliderbench.config import resolve_run_config, run_fingerprint
from gliderbench.model_config import (
    ModelConfigError,
    apply_model_config,
    build_load_request,
    fetch_studio_catalog,
    from_studio_override,
    from_studio_preset,
    has_load_settings,
    normalize_model_config,
    read_model_config_file,
    sampling_payload,
    split_args,
)
from stub_openai_server import MODEL_ID, StubServer
from test_agent_lifecycle import _finish, _live, _spawn


# ---------------------------------------------------------------------------
# normalize
# ---------------------------------------------------------------------------

def test_normalize_is_sparse_and_in_canonical_order() -> None:
    cfg = normalize_model_config({
        "sampling": {"top_p": 0.9, "temperature": 0.7, "seed": 7.0, "top_k": None},
        "llama_extra_args": '--rope-scaling yarn --grammar-file "C:\\my files\\g.gbnf"',
        "n_parallel": 1.0, "kv_cache_dtype": " Q4_0 ", "context_length": 49152,
        "disable_vision": False, "tensor_parallel": True, "lora_path": "  ", "n_batch": "",
    })
    assert list(cfg) == ["context_length", "kv_cache_dtype", "n_parallel", "tensor_parallel", "llama_extra_args", "sampling"]
    assert cfg["kv_cache_dtype"] == "q4_0" and cfg["n_parallel"] == 1 and isinstance(cfg["n_parallel"], int)
    assert cfg["llama_extra_args"] == ["--rope-scaling", "yarn", "--grammar-file", "C:\\my files\\g.gbnf"]
    assert cfg["sampling"] == {"temperature": 0.7, "top_p": 0.9, "seed": 7}
    assert normalize_model_config(cfg) == cfg  # idempotent
    assert normalize_model_config(None) == {} and normalize_model_config({}) == {}


def test_normalize_drops_settings_that_hang_off_an_unset_one() -> None:
    assert normalize_model_config({"gpu_layers": 20, "n_cpu_moe": 2}) == {}
    assert normalize_model_config({"gpu_memory_mode": "auto", "gpu_layers": 20}) == {}
    assert normalize_model_config({"gpu_memory_mode": "manual", "gpu_layers": 20}) == {"gpu_memory_mode": "manual", "gpu_layers": 20}
    assert normalize_model_config({"speculative_type": "ngram", "spec_draft_n_max": 3}) == {"speculative_type": "ngram"}
    assert normalize_model_config({"speculative_type": "mtp", "spec_draft_n_max": 3}) == {"speculative_type": "mtp", "spec_draft_n_max": 3}
    assert normalize_model_config({"speculative_type": "none"}) == {"speculative_type": "off"}
    assert normalize_model_config({"reasoning_budget": -1}) == {}
    assert normalize_model_config({"reasoning_budget": 0}) == {"reasoning_budget": 0}


@pytest.mark.parametrize(
    "raw",
    [
        [1], "x", {"nope": 1}, {"context_length": 0}, {"context_length": 1.5}, {"context_length": True},
        {"kv_cache_dtype": "q3"}, {"speculative_type": "fast"}, {"load_mode": "ram"}, {"n_parallel": 65},
        {"vram_budget": 1.5}, {"vram_budget": 0.05}, {"disable_vision": "yes"}, {"lora_path": 3},
        {"lora_path": "a\nb"}, {"llama_extra_args": [1]}, {"llama_extra_args": '--x "unclosed'},
        {"sampling": []}, {"sampling": {"temperature": 3}}, {"sampling": {"top_k": 1.5}}, {"sampling": {"max_tokens": 5}},
    ],
)
def test_normalize_rejects(raw) -> None:
    with pytest.raises(ModelConfigError):
        normalize_model_config(raw)


def test_lenient_normalize_keeps_what_it_can() -> None:
    cfg = normalize_model_config({"kv_cache_dtype": "q3", "context_length": 8192, "mystery": 1, "n_parallel": 999}, strict=False)
    assert cfg == {"context_length": 8192}


def test_split_args_keeps_backslashes() -> None:
    assert split_args("--a 1  --b 'two words' C:\\x\\y") == ["--a", "1", "--b", "two words", "C:\\x\\y"]


def test_sampling_helpers() -> None:
    cfg = normalize_model_config({"sampling": {"temperature": 0.3, "top_k": 20, "min_p": 0.0}})
    assert not has_load_settings(cfg) and not has_load_settings({}) and not has_load_settings(None)
    assert has_load_settings({"context_length": 4096})
    assert sampling_payload(cfg) == {"top_k": 20, "min_p": 0.0}  # temperature is the run's own field
    assert sampling_payload(None) == {}


def test_read_model_config_file(tmp_path: Path) -> None:
    bare = tmp_path / "cfg.json"
    bare.write_text(json.dumps({"context_length": 4096}), encoding="utf-8")
    assert read_model_config_file(bare) == {"context_length": 4096}
    run_json = tmp_path / "run.json"
    run_json.write_text(json.dumps({"run_id": "r", "params": {"model": "m", "model_config": {"n_parallel": 2}}}), encoding="utf-8")
    assert read_model_config_file(run_json) == {"n_parallel": 2}
    run_json.write_text(json.dumps({"run_id": "r", "params": {"model": "m"}}), encoding="utf-8")
    assert read_model_config_file(run_json) is None
    bare.write_text(json.dumps({"kv_cache_dtype": "q3"}), encoding="utf-8")
    with pytest.raises(ModelConfigError):
        read_model_config_file(bare)


def test_fingerprint_changes_only_when_a_config_is_set() -> None:
    base = dict(base_url="http://h/v1", model="m", temperature=0.6, max_tokens=4096, prompt_fingerprint="p")
    rc = resolve_run_config()
    plain = run_fingerprint(rc, **base)
    assert run_fingerprint(rc, **base, model_config=None) == plain
    assert run_fingerprint(rc, **base, model_config={}) == plain  # runs saved before model configs still match
    with_cfg = run_fingerprint(rc, **base, model_config={"context_length": 4096})
    assert with_cfg != plain
    assert run_fingerprint(rc, **base, model_config={"context_length": 8192}) != with_cfg


# ---------------------------------------------------------------------------
# Unsloth Studio: the load request
# ---------------------------------------------------------------------------

def test_build_load_request_states_the_whole_load() -> None:
    body = build_load_request("org/Model-GGUF", {}, quant="Q4_0")
    # Extra args are always sent: a load that omits them inherits the previous load's.
    assert body == {"model_path": "org/Model-GGUF", "use_saved_settings": False, "gguf_variant": "Q4_0",
                    "max_seq_length": 0, "llama_extra_args": []}

    cfg = normalize_model_config({
        "context_length": 49152, "lora_path": "D:/loras/x.gguf", "kv_cache_dtype": "q4_0",
        "gpu_memory_mode": "manual", "gpu_layers": 24, "n_cpu_moe": 3, "vram_budget": 0.8, "disable_vision": True,
        "speculative_type": "mtp", "spec_draft_n_max": 2, "n_parallel": 1, "n_batch": 512, "n_ubatch": 128,
        "tensor_parallel": True, "reasoning_budget": 1024, "reasoning_budget_message": "wrap up",
        "chat_template_override": "{{ x }}\n", "load_mode": "mlock", "ctx_checkpoints": 8, "cache_ram": 1024,
        "llama_extra_args": ["--rope-scaling", "yarn"], "sampling": {"top_p": 0.9},
    })
    body = build_load_request("org/Model-GGUF:Q8_0", cfg, quant="Q4_0")
    assert body == {
        "model_path": "org/Model-GGUF:Q8_0", "use_saved_settings": False, "max_seq_length": 49152,
        "cache_type_kv": "q4_0", "speculative_type": "mtp", "spec_draft_n_max": 2, "n_parallel": 1,
        "n_batch": 512, "n_ubatch": 128, "reasoning_budget": 1024, "reasoning_budget_message": "wrap up",
        "chat_template_override": "{{ x }}\n", "load_mode": "mlock", "ctx_checkpoints": 8, "cache_ram": 1024,
        "tensor_parallel": True, "disable_vision": True, "gpu_memory_mode": "manual", "gpu_layers": 24,
        "n_cpu_moe": 3, "llama_extra_args": ["--rope-scaling", "yarn", "--lora", "D:/loras/x.gguf"],
    }  # no gguf_variant (the id names its quant), no vram_budget or sampling (not load fields)


def test_apply_loads_on_studio_and_sets_the_vram_budget() -> None:
    with StubServer(studio=True) as stub:
        cfg = normalize_model_config({"context_length": 16384, "kv_cache_dtype": "q8_0", "vram_budget": 0.8})
        out = apply_model_config(stub.base_url, None, MODEL_ID, cfg)
        assert out["status"] == "loaded" and out["context_length"] == 16384 and out["vram_budget"] == 0.8
        assert stub.vram_fraction == 0.8
        assert stub.loads == [{"model_path": MODEL_ID, "use_saved_settings": False, "gguf_variant": "Q4_0",
                               "max_seq_length": 16384, "cache_type_kv": "q8_0", "llama_extra_args": []}]


def test_apply_reports_a_refused_load() -> None:
    with StubServer(studio=True) as stub:
        stub.load_error = (400, "context 999999 does not fit in memory")
        with pytest.raises(RuntimeError, match="refused to load .* does not fit in memory"):
            apply_model_config(stub.base_url, None, MODEL_ID, {"context_length": 999999})


def test_apply_on_a_plain_openai_server_says_what_is_missing() -> None:
    with StubServer() as stub:
        with pytest.raises(RuntimeError, match="needs Unsloth Studio"):
            apply_model_config(stub.base_url, None, MODEL_ID, {"context_length": 4096})


# ---------------------------------------------------------------------------
# Unsloth Studio: reading what is saved there
# ---------------------------------------------------------------------------

def test_from_studio_override() -> None:
    row = {
        "custom_context_length": 262144, "max_seq_length": 4096, "kv_cache_dtype": "q4_0", "speculative_type": "off",
        "spec_draft_n_max": 4, "n_ubatch": 256, "reasoning_budget": 1024, "ctx_checkpoints": 4, "cache_ram": 512,
        "disable_vision": False, "tensor_parallel": None, "gpu_memory_mode": "auto", "something_new": 1,
        "llama_extra_args": ["--image-min-tokens", "1024", "--port", "9999", "--lora", "D:/l.gguf", "--no-webui"],
    }
    cfg = from_studio_override(row, managed={"--port", "--no-webui"}, switches={"--no-webui"})
    assert cfg == {
        "context_length": 262144, "lora_path": "D:/l.gguf", "kv_cache_dtype": "q4_0", "speculative_type": "off",
        "n_ubatch": 256, "reasoning_budget": 1024, "ctx_checkpoints": 4, "cache_ram": 512,
        "llama_extra_args": ["--image-min-tokens", "1024"],
    }
    assert from_studio_override(None) == {} and from_studio_override({"kv_cache_dtype": "weird"}) == {}
    # Two adapters, or a scaled one, cannot be the one LoRA field: they stay as arguments.
    two = from_studio_override({"llama_extra_args": ["--lora", "a.gguf", "--lora", "b.gguf"]})
    assert two == {"llama_extra_args": ["--lora", "a.gguf", "--lora", "b.gguf"]}


def test_from_studio_preset() -> None:
    preset = {
        "name": "48K",
        "params": {"temperature": 1.0, "topP": 0.95, "topK": 20.0, "minP": 0.0, "maxTokens": 8192.0, "seed": None},
        "loadConfig": {"customContextLength": 49152.0, "kvCacheDtype": "q4_0", "speculativeType": "off", "nParallel": 1.0,
                       "nBatch": 512, "nUbatch": 128, "ctxCheckpoints": 8, "cacheRam": 1024, "disableVision": False},
    }
    assert from_studio_preset(preset) == {
        "context_length": 49152, "kv_cache_dtype": "q4_0", "speculative_type": "off", "n_parallel": 1,
        "n_batch": 512, "n_ubatch": 128, "ctx_checkpoints": 8, "cache_ram": 1024,
        "sampling": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0},
    }
    assert from_studio_preset({"name": "empty"}) == {} and from_studio_preset("x") == {}


def test_fetch_studio_catalog() -> None:
    with StubServer(studio=True) as stub:
        cat = fetch_studio_catalog(stub.base_url, None, MODEL_ID)
    assert cat["supported"] is True and cat["reason"] is None and cat["quant"] == "Q4_0"
    assert cat["resolved_key"] == f"{MODEL_ID}:Q4_0"
    saved = {row["key"]: row["config"] for row in cat["saved"]}
    # `--port` is a flag the server sets itself; it is dropped so the load is not refused.
    assert saved[f"{MODEL_ID}:Q4_0"] == {"context_length": 32768, "kv_cache_dtype": "q8_0", "n_parallel": 1,
                                         "llama_extra_args": ["--flash-attn", "on"]}
    assert saved["other/model-GGUF:Q8_0"] == {"context_length": 16384, "speculative_type": "mtp", "spec_draft_n_max": 2}
    assert [p["name"] for p in cat["presets"]] == ["Stub 48K"]
    assert cat["presets"][0]["config"]["context_length"] == 49152
    assert cat["vram_budget"] == {"fraction": 0.9, "default": 0.97, "min": 0.1, "max": 1.0}
    assert cat["loaded"]["model"] == MODEL_ID and cat["loaded"]["native_context_length"] == 131072


def test_fetch_studio_catalog_on_a_plain_server() -> None:
    with StubServer() as stub:
        cat = fetch_studio_catalog(stub.base_url, None, MODEL_ID)
    assert cat["supported"] is False and cat["reason"] == "not_studio"
    assert cat["saved"] == [] and cat["presets"] == [] and cat["vram_budget"] is None


# ---------------------------------------------------------------------------
# the worker
# ---------------------------------------------------------------------------

def test_worker_loads_the_model_then_samples_with_the_config(tmp_path: Path) -> None:
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps({
        "context_length": 32768, "kv_cache_dtype": "q8_0", "llama_extra_args": ["--flash-attn", "on"],
        "sampling": {"temperature": 0.25, "top_p": 0.9, "top_k": 20, "seed": 7},
    }), encoding="utf-8")
    run_dir = tmp_path / "run"
    with StubServer(script="submit", port=0, studio=True) as stub:
        proc = _spawn(run_dir, stub.base_url, "--max-turns", "6", "--temperature", "0.9", "--model-config", str(cfg_path))
        code, out = _finish(proc, 300)
        loads, chats = list(stub.loads), list(stub.chats)
    assert code == 0, out
    assert loads == [{"model_path": MODEL_ID, "use_saved_settings": False, "gguf_variant": "Q4_0", "max_seq_length": 32768,
                      "cache_type_kv": "q8_0", "llama_extra_args": ["--flash-attn", "on"]}]
    assert chats, "no chat request reached the stub"
    for chat in chats:  # the model's own temperature wins over --temperature
        assert chat["temperature"] == 0.25 and chat["top_p"] == 0.9 and chat["top_k"] == 20 and chat["seed"] == 7
    assert "Loading stub/glider-stub with: ctx 32768" in out and "Model loaded (context 32768)" in out
    params = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))["params"]
    assert params["model_config"]["context_length"] == 32768 and params["temperature"] == 0.25
    assert _live(run_dir)["status"] == "completed"


def test_worker_fails_with_the_servers_reason_when_the_load_is_refused(tmp_path: Path) -> None:
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps({"context_length": 999999}), encoding="utf-8")
    run_dir = tmp_path / "run"
    with StubServer(script="submit", port=0, studio=True) as stub:
        stub.load_error = (400, "context 999999 does not fit in memory")
        proc = _spawn(run_dir, stub.base_url, "--model-config", str(cfg_path))
        code, out = _finish(proc, 120)
        chats = list(stub.chats)
    assert code != 0
    live = _live(run_dir)
    assert live["status"] == "failed" and "does not fit in memory" in (live["error"] or "")
    assert chats == []  # no turn was taken with the wrong configuration


def test_worker_rejects_a_bad_config_file(tmp_path: Path) -> None:
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps({"kv_cache_dtype": "q3"}), encoding="utf-8")
    proc = _spawn(tmp_path / "run", "http://127.0.0.1:9/v1", "--model-config", str(cfg_path))
    code, out = _finish(proc, 60)
    assert code != 0 and "kv_cache_dtype" in out
    assert not (tmp_path / "run" / "run.json").exists()
