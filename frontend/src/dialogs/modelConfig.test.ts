import { describe, expect, it } from "vitest";
import {
  buildSources,
  canon,
  catalogNote,
  configToForm,
  ctxMax,
  formToConfig,
  joinArgs,
  matchSource,
  sameConfig,
  summaryText,
  vramHint,
  vramRangeValue,
} from "./modelConfig";
import type { ModelSettingsCatalog } from "./types";

const studio = (over: Partial<NonNullable<ModelSettingsCatalog["studio"]>> = {}) => ({
  supported: true,
  saved: [
    { key: "m:Q4", config: { context_length: 32768 } },
    { key: "other:Q8", config: { speculative_type: "mtp" } },
  ],
  resolved_key: "m:Q4",
  presets: [{ name: "Big", config: { context_length: 98304 } }],
  vram_budget: { fraction: 0.9, default: 0.97 },
  loaded: { model: "m", context_length: 131072, native_context_length: 262144 },
  ...over,
});
const catalog = (over: Partial<ModelSettingsCatalog> = {}): ModelSettingsCatalog => ({
  presets: [{ name: "Mine", config: { n_parallel: 2 } }],
  studio: studio(),
  ...over,
});

describe("extra arguments", () => {
  it("joins tokens into a line and quotes the ones with spaces", () => {
    expect(joinArgs(["--flash-attn", "on"])).toBe("--flash-attn on");
    expect(joinArgs(["--system-prompt", "a b"])).toBe('--system-prompt "a b"');
    expect(joinArgs(["x", 'say "hi"'])).toBe(`x 'say "hi"'`);
    expect(joinArgs("--already a line")).toBe("--already a line");
    expect(joinArgs(undefined)).toBe("");
  });
});

describe("comparing configs", () => {
  it("ignores key order and the spelling of arguments and the VRAM share", () => {
    expect(
      sameConfig(
        {
          llama_extra_args: ["--a", "b"],
          vram_budget: 0.9,
          sampling: { top_k: 1, temperature: 1 },
        },
        {
          sampling: { temperature: 1, top_k: 1 },
          vram_budget: 0.9000001,
          llama_extra_args: "--a b",
        },
      ),
    ).toBe(true);
    expect(sameConfig({ n_parallel: 1 }, { n_parallel: 2 })).toBe(false);
    expect(canon(null)).toBe("{}");
    expect(sameConfig(undefined, {})).toBe(true);
  });
});

describe("form and config", () => {
  const cfg = {
    context_length: 49152,
    lora_path: "/x.gguf",
    kv_cache_dtype: "q4_0",
    gpu_memory_mode: "manual",
    gpu_layers: 20,
    n_cpu_moe: 4,
    vram_budget: 0.9,
    disable_vision: true,
    speculative_type: "mtp",
    spec_draft_n_max: 3,
    n_parallel: 1,
    n_batch: 2048,
    n_ubatch: 512,
    reasoning_budget: 0,
    ctx_checkpoints: 8,
    cache_ram: -1,
    tensor_parallel: true,
    reasoning_budget_message: "stop",
    chat_template_override: "{{ x }}",
    llama_extra_args: "--rope-scaling yarn",
    sampling: {
      temperature: 0.7,
      top_p: 0.9,
      top_k: 20,
      min_p: 0,
      repetition_penalty: 1,
      presence_penalty: -1,
      seed: 7,
    },
  };
  it("round-trips a full config, keys in the order the sheet collects them", () => {
    const out = formToConfig(configToForm(cfg), true);
    expect(out).toEqual(cfg);
    expect(Object.keys(out)).toEqual(Object.keys(cfg));
  });
  it("drops what is blank or not a number, and the load settings an endpoint cannot use", () => {
    const f = configToForm({});
    expect(formToConfig(f, true)).toEqual({});
    expect(formToConfig({ ...f, ctx: "abc", ints: { ...f.ints, n_batch: " " } }, true)).toEqual({});
    expect(formToConfig(configToForm(cfg), false)).toEqual({ sampling: cfg.sampling });
  });
  it("keeps GPU layers only in manual mode and draft tokens only for a draft type", () => {
    const f = configToForm({
      gpu_layers: 5,
      n_cpu_moe: 1,
      spec_draft_n_max: 3,
      speculative_type: "ngram",
    });
    expect(f.gpumode).toBe("");
    expect(formToConfig({ ...f, ints: { ...f.ints } }, true)).toEqual({
      speculative_type: "ngram",
    });
  });
  it("shows f16 as the default KV choice and an unknown spelling as itself", () => {
    expect(configToForm({ kv_cache_dtype: "f16" }).kv).toBe("");
    expect(configToForm({ kv_cache_dtype: "weird" }).kv).toBe("weird");
    expect(formToConfig(configToForm({ kv_cache_dtype: "f16" }), true)).toEqual({});
  });
  it("converts the VRAM share between percent and fraction", () => {
    expect(configToForm({ vram_budget: 0.725 }).vram).toBe("73");
    expect(formToConfig({ ...configToForm({}), vram: "50" }, true)).toEqual({ vram_budget: 0.5 });
  });
});

describe("context slider", () => {
  it("is as wide as the loaded model's native context, never below the value set", () => {
    expect(ctxMax({}, null, "m")).toBe(262144);
    expect(ctxMax({}, catalog(), "m")).toBe(262144);
    expect(ctxMax({ context_length: 500000 }, catalog(), "m")).toBe(500000);
    const small = catalog({ studio: studio({ loaded: { model: "m", max_context_length: 8192 } }) });
    expect(ctxMax({}, small, "m")).toBe(8192);
    expect(ctxMax({}, small, "someone-else")).toBe(262144);
  });
});

describe("where to start from", () => {
  it("lists the sources in the order a form is matched against them", () => {
    const s = buildSources(catalog(), { context_length: 1 });
    expect([...s.keys()]).toEqual([
      "",
      "current",
      "mc:Mine",
      "st-model",
      "st-preset:Big",
      "st-row:other:Q8",
    ]);
    expect(s.get("st-model")!.label).toBe("Saved for this model (32K ctx)");
    expect(s.get("mc:Mine")).toMatchObject({ group: "Saved in Mission Control", mine: "Mine" });
    expect([...buildSources(null, null).keys()]).toEqual([""]);
    expect([
      ...buildSources(catalog({ studio: { ...studio(), supported: false } }), null).keys(),
    ]).toEqual(["", "mc:Mine"]);
  });
  it("keeps the current source while it matches, else the first match, else custom", () => {
    const s = buildSources(catalog(), { n_parallel: 2 });
    expect(matchSource(s, "", {})).toBe("");
    expect(matchSource(s, "mc:Mine", { n_parallel: 2 })).toBe("mc:Mine");
    expect(matchSource(s, "", { n_parallel: 2 })).toBe("current");
    expect(matchSource(s, "", { context_length: 98304 })).toBe("st-preset:Big");
    expect(matchSource(s, "mc:Mine", { context_length: 5 })).toBe("custom");
  });
});

describe("notes", () => {
  it("explains what the endpoint reports", () => {
    expect(catalogNote(null, "boom", "m")).toEqual({
      text: "Could not read the endpoint's settings: boom",
      bad: true,
    });
    expect(catalogNote(null, "", "m").text).toBe("");
    expect(
      catalogNote(
        catalog({ studio: { ...studio(), supported: false, reason: "not_studio" } }),
        "",
        "m",
      ).text,
    ).toMatch(/^This endpoint is not Unsloth Studio/);
    expect(
      catalogNote(catalog({ studio: { ...studio(), supported: false, reason: "auth" } }), "", "m")
        .text,
    ).toBe("This endpoint would not share its load settings (auth). Sampling still applies.");
    expect(catalogNote(catalog(), "", "m").text).toBe(
      "Loaded now with a 128K context. With no settings, Unsloth Studio loads this model with the settings saved there (32K ctx). Any setting here replaces all of them.",
    );
    expect(
      catalogNote(catalog({ studio: studio({ saved: [], resolved_key: null }) }), "", "x").text,
    ).toBe("With no settings, Unsloth Studio loads this model with its defaults.");
  });
  it("words the VRAM hint and slider", () => {
    expect(vramHint(null, "")).toBe("Server-wide. Blank leaves the server's own value.");
    expect(vramHint(catalog(), "")).toBe(
      "Server-wide. Left at the server's 90% (its default is 97%).",
    );
    expect(vramHint(catalog(), "90")).toBe("Server-wide. The server is already at 90%.");
    expect(vramHint(catalog(), "80")).toBe(
      "Server-wide: the run sets the server to 80% before loading (now 90%).",
    );
    expect(vramRangeValue(null, "")).toBe(97);
    expect(vramRangeValue(catalog(), "")).toBe(90);
    expect(vramRangeValue(catalog(), "55")).toBe(55);
  });
  it("words the summary", () => {
    expect(summaryText({})).toBe("No settings: the server loads the model its own way");
    expect(summaryText({ sampling: { temperature: 1 } })).toBe("1 setting · sampling only");
    expect(summaryText({ context_length: 1, kv_cache_dtype: "q8_0" })).toBe(
      "2 settings · loaded before the first turn",
    );
  });
});
