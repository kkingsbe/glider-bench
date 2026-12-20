/** Model-settings logic with no DOM: the form <-> config mapping, canonical comparison, presets and the notes. */
import { fmtTokens, modelConfigLines, modelConfigSummary } from "../legacy/format.js";
import type { ModelConfig, ModelSettingsCatalog } from "./types";

export const SPEC_LABELS: Record<string, string> = {
  auto: "Auto",
  off: "Off",
  mtp: "MTP",
  "mtp+ngram": "MTP + Ngram",
  ngram: "Ngram",
  dspark: "DSpark",
  dflash: "DFlash",
};
export const LOAD_MODE_LABELS: Record<string, string> = {
  none: "None",
  mmap: "mmap",
  mlock: "mlock",
  "mmap+mlock": "mmap+mlock",
  dio: "DirectIO",
};
export const DRAFT_TYPES: ReadonlySet<string> = new Set([
  "mtp",
  "mtp+ngram",
  "draft-mtp",
  "dspark",
  "draft-dspark",
  "dflash",
  "draft-dflash",
  "eagle3",
]);
export const DEFAULT_CTX_MAX = 262144;
export const DEFAULT_KV_TYPES = ["f32", "bf16", "q8_0", "q5_1", "q5_0", "q4_1", "q4_0", "iq4_nl"];

/** Whole-number settings that map one input each, in the order they are collected. */
export const INT_KEYS = [
  "gpu_layers",
  "n_cpu_moe",
  "spec_draft_n_max",
  "n_parallel",
  "n_batch",
  "n_ubatch",
  "reasoning_budget",
  "ctx_checkpoints",
  "cache_ram",
] as const;
export const SAMPLING_KEYS = [
  "temperature",
  "top_p",
  "top_k",
  "min_p",
  "repetition_penalty",
  "presence_penalty",
  "seed",
] as const;

type IntKey = (typeof INT_KEYS)[number];
type SamplingKey = (typeof SAMPLING_KEYS)[number];

/** Join argument tokens back into one line, quoting the ones that hold a space. */
export function joinArgs(args: unknown): string {
  if (!Array.isArray(args)) return typeof args === "string" ? args : "";
  return args
    .map((t: string) => (/[\s"']/.test(t) ? (t.includes('"') ? `'${t}'` : `"${t}"`) : t))
    .join(" ");
}

/** Order- and spelling-independent form of a config, to tell whether two are the same settings. */
export function canon(c: ModelConfig | null | undefined): string {
  const o: Record<string, unknown> = {};
  const src = c ?? {};
  for (const k of Object.keys(src).sort()) {
    const v = src[k];
    o[k] =
      k === "llama_extra_args"
        ? joinArgs(v)
        : k === "sampling"
          ? canon(v as ModelConfig)
          : k === "vram_budget"
            ? Math.round((v as number) * 100)
            : v;
  }
  return JSON.stringify(o);
}
export const sameConfig = (a: ModelConfig | null | undefined, b: ModelConfig | null | undefined) =>
  canon(a) === canon(b);

/** Every control of the sheet as the text or flag it holds. */
export interface MsForm {
  ctx: string;
  lora: string;
  kv: string;
  gpumode: "" | "manual";
  vram: string;
  vision: boolean;
  spec: string;
  tp: boolean;
  rbmsg: string;
  tpl: string;
  lm: string;
  args: string;
  ints: Record<IntKey, string>;
  sampling: Record<SamplingKey, string>;
}

export function configToForm(cfg: ModelConfig | null | undefined): MsForm {
  const c = cfg ?? {};
  const ints = {} as Record<IntKey, string>;
  for (const k of INT_KEYS) ints[k] = String(c[k] ?? "");
  const sampling = {} as Record<SamplingKey, string>;
  const sc = (c.sampling ?? {}) as Record<string, unknown>;
  for (const k of SAMPLING_KEYS) sampling[k] = String(sc[k] ?? "");
  return {
    ctx: String(c.context_length ?? ""),
    lora: String(c.lora_path || ""),
    kv: c.kv_cache_dtype === "f16" ? "" : String(c.kv_cache_dtype || ""),
    gpumode: c.gpu_memory_mode === "manual" ? "manual" : "",
    vram: c.vram_budget != null ? String(Math.round((c.vram_budget as number) * 100)) : "",
    vision: !c.disable_vision,
    spec: String(c.speculative_type || ""),
    tp: !!c.tensor_parallel,
    rbmsg: String(c.reasoning_budget_message || ""),
    tpl: String(c.chat_template_override || ""),
    lm: String(c.load_mode || ""),
    args: joinArgs(c.llama_extra_args),
    ints,
    sampling,
  };
}

const num = (text: string): number | undefined => {
  const v = text.trim();
  return v !== "" && !isNaN(Number(v)) ? Number(v) : undefined;
};

/**
 * The config the form describes. Launch settings are left out when `loadEnabled` is false (the endpoint
 * cannot choose how a model is loaded); sampling always applies.
 */
export function formToConfig(f: MsForm, loadEnabled: boolean): ModelConfig {
  const c: ModelConfig = {};
  const put = (key: string, text: string, target: ModelConfig = c) => {
    const n = num(text);
    if (n !== undefined) target[key] = n;
  };
  if (loadEnabled) {
    put("context_length", f.ctx);
    if (f.lora.trim()) c.lora_path = f.lora.trim();
    if (f.kv) c.kv_cache_dtype = f.kv;
    if (f.gpumode === "manual") {
      c.gpu_memory_mode = "manual";
      put("gpu_layers", f.ints.gpu_layers);
      put("n_cpu_moe", f.ints.n_cpu_moe);
    }
    const vram = num(f.vram);
    if (vram !== undefined) c.vram_budget = vram / 100;
    if (!f.vision) c.disable_vision = true;
    if (f.spec) c.speculative_type = f.spec;
    if (DRAFT_TYPES.has(c.speculative_type as string))
      put("spec_draft_n_max", f.ints.spec_draft_n_max);
    for (const k of [
      "n_parallel",
      "n_batch",
      "n_ubatch",
      "reasoning_budget",
      "ctx_checkpoints",
      "cache_ram",
    ] as const) {
      put(k, f.ints[k]);
    }
    if (f.tp) c.tensor_parallel = true;
    if (f.rbmsg.trim()) c.reasoning_budget_message = f.rbmsg.trim();
    if (f.tpl.trim()) c.chat_template_override = f.tpl;
    if (f.args.trim()) c.llama_extra_args = f.args.trim();
  }
  const sampling: ModelConfig = {};
  for (const k of SAMPLING_KEYS) put(k, f.sampling[k], sampling);
  if (Object.keys(sampling).length) c.sampling = sampling;
  return c;
}

/** Upper end of the context slider: the model's native context when it is loaded, never below the value set. */
export function ctxMax(
  cfg: ModelConfig | null | undefined,
  cat: ModelSettingsCatalog | null,
  model: string,
): number {
  const l = cat?.studio?.loaded;
  const native = l && l.model === model ? l.native_context_length || l.max_context_length : null;
  return Math.max(native || DEFAULT_CTX_MAX, (cfg?.context_length as number | undefined) || 0);
}

export interface Source {
  label: string;
  config: ModelConfig;
  group?: string;
  mine?: string;
}

/**
 * Where "Start from" can load a config from. Keys: "" (none), "current", "mc:<name>", "st-model",
 * "st-preset:<name>", "st-row:<key>". Map order is the order a form is matched against.
 */
export function buildSources(
  cat: ModelSettingsCatalog | null,
  config: ModelConfig | null,
): Map<string, Source> {
  const st = cat?.studio;
  const out = new Map<string, Source>();
  out.set("", { label: "Server default (no settings)", config: {} });
  if (config && Object.keys(config).length)
    out.set("current", { label: "This model's current settings", config });
  for (const p of cat?.presets ?? [])
    out.set(`mc:${p.name}`, {
      label: p.name,
      config: p.config,
      group: "Saved in Mission Control",
      mine: p.name,
    });
  if (st?.supported) {
    const own = st.saved.find((r) => r.key === st.resolved_key);
    if (own)
      out.set("st-model", {
        label: `Saved for this model (${modelConfigSummary(own.config) || "no settings"})`,
        config: own.config,
        group: "Unsloth Studio",
      });
    for (const p of st.presets)
      out.set(`st-preset:${p.name}`, {
        label: p.name,
        config: p.config,
        group: "Unsloth Studio presets",
      });
    for (const r of st.saved)
      if (r !== own)
        out.set(`st-row:${r.key}`, {
          label: r.key,
          config: r.config,
          group: "Unsloth Studio, saved for other models",
        });
  }
  return out;
}

/** The first source whose config equals `now`, or null. */
export function firstMatch(sources: Map<string, Source>, now: ModelConfig): string | null {
  for (const [value, s] of sources) if (sameConfig(s.config, now)) return value;
  return null;
}

/** After the catalog (re)loads: keep `current` while it still matches the form, else the first match, else "custom". */
export function matchSource(
  sources: Map<string, Source>,
  current: string,
  now: ModelConfig,
): string {
  const cur = sources.get(current);
  if (cur && sameConfig(cur.config, now)) return current;
  return firstMatch(sources, now) ?? "custom";
}

export function catalogNote(
  cat: ModelSettingsCatalog | null,
  catError: string,
  model: string,
): { text: string; bad: boolean } {
  if (catError) return { text: `Could not read the endpoint's settings: ${catError}`, bad: true };
  if (!cat) return { text: "", bad: false };
  const st = cat.studio;
  if (!st?.supported) {
    return {
      text:
        st?.reason && st.reason !== "not_studio"
          ? `This endpoint would not share its load settings (${st.reason}). Sampling still applies.`
          : "This endpoint is not Unsloth Studio, so a run cannot choose how the model is loaded. Sampling still applies.",
      bad: false,
    };
  }
  const own = st.saved.find((r) => r.key === st.resolved_key);
  const loaded =
    st.loaded?.model === model
      ? `Loaded now with a ${fmtTokens(st.loaded.context_length || 0)} context. `
      : "";
  return {
    text:
      loaded +
      (own
        ? `With no settings, Unsloth Studio loads this model with the settings saved there (${modelConfigSummary(own.config) || "none"}). Any setting here replaces all of them.`
        : "With no settings, Unsloth Studio loads this model with its defaults."),
    bad: false,
  };
}

export function vramHint(cat: ModelSettingsCatalog | null, vram: string): string {
  const vb = cat?.studio?.vram_budget;
  if (!vb) return "Server-wide. Blank leaves the server's own value.";
  const now = Math.round(vb.fraction * 100);
  if (vram === "")
    return `Server-wide. Left at the server's ${now}%${vb.default ? ` (its default is ${Math.round(vb.default * 100)}%)` : ""}.`;
  return Number(vram) === now
    ? `Server-wide. The server is already at ${vram}%.`
    : `Server-wide: the run sets the server to ${vram}% before loading (now ${now}%).`;
}

export function vramRangeValue(cat: ModelSettingsCatalog | null, vram: string): number {
  const vb = cat?.studio?.vram_budget;
  return vram !== "" ? Number(vram) : vb ? Math.round(vb.fraction * 100) : 97;
}

export function summaryText(cfg: ModelConfig): string {
  const n = modelConfigLines(cfg).length;
  const loads = Object.keys(cfg).some((k) => k !== "sampling");
  return !n
    ? "No settings: the server loads the model its own way"
    : `${n} setting${n === 1 ? "" : "s"}${loads ? " · loaded before the first turn" : " · sampling only"}`;
}
