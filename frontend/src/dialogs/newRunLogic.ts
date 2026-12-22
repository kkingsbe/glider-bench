/** New-run logic with no DOM: remembered form, derived names, Run again settings, request body, server errors. */
import { DEFAULT_CLASS, type ClassInfo } from "../lib/classes";
import type { EndpointProfile, ModelConfig, SourceMeta } from "./types";

export const STORE_KEY = "mc-newrun";
export const CONFIG_KEY = "mc-model-configs";

export interface Saved {
  endpoint: string | null;
  models: string[];
  repeats: number | string;
  mode: string;
  starting_design: string;
  construction_class: string;
  budget: number | string;
  max_turns: number | string;
  temperature: number | string;
  max_tokens: number | string;
  allow_python: boolean;
  stream: boolean;
}

export const DEFAULTS: Saved = {
  endpoint: null,
  models: [],
  repeats: 1,
  mode: "iterative",
  starting_design: "starter",
  construction_class: DEFAULT_CLASS,
  budget: "",
  max_turns: 100,
  temperature: 0.6,
  max_tokens: 4096,
  allow_python: true,
  stream: true,
};

type Store = Pick<Storage, "getItem" | "setItem">;
const store = (): Store | null => {
  try {
    return localStorage;
  } catch {
    return null;
  }
};

const isNumLike = (v: unknown): v is number | string =>
  (typeof v === "number" && isFinite(v)) ||
  (typeof v === "string" && v.trim() !== "" && !isNaN(Number(v)));

/** Remembered fields from the stored JSON; a field of the wrong type falls back to its default. */
export function sanitizeSaved(raw: unknown): Saved {
  const o =
    raw && typeof raw === "object" && !Array.isArray(raw) ? (raw as Record<string, unknown>) : {};
  const text = (k: keyof Saved, d: string) => (typeof o[k] === "string" ? (o[k] as string) : d);
  const numeric = (k: keyof Saved) => (isNumLike(o[k]) ? (o[k] as number | string) : DEFAULTS[k]);
  const bool = (k: keyof Saved) => (typeof o[k] === "boolean" ? (o[k] as boolean) : DEFAULTS[k]);
  return {
    endpoint: typeof o.endpoint === "string" ? o.endpoint : null,
    models: Array.isArray(o.models)
      ? o.models.filter((m): m is string => typeof m === "string")
      : [],
    repeats: numeric("repeats") as number | string,
    mode: text("mode", DEFAULTS.mode),
    starting_design: text("starting_design", DEFAULTS.starting_design),
    construction_class: text("construction_class", DEFAULTS.construction_class) || DEFAULT_CLASS,
    budget:
      o.budget === "" || isNumLike(o.budget) ? (o.budget as number | string) : DEFAULTS.budget,
    max_turns: numeric("max_turns") as number | string,
    temperature: numeric("temperature") as number | string,
    max_tokens: numeric("max_tokens") as number | string,
    allow_python: bool("allow_python") as boolean,
    stream: bool("stream") as boolean,
  };
}

export function loadSaved(s: Pick<Storage, "getItem"> | null = store()): Saved {
  try {
    return sanitizeSaved(JSON.parse(s?.getItem(STORE_KEY) || "{}"));
  } catch {
    return { ...DEFAULTS, models: [] };
  }
}

export function saveSettings(v: Saved, s: Pick<Storage, "setItem"> | null = store()): void {
  try {
    s?.setItem(STORE_KEY, JSON.stringify(v));
  } catch {
    /* storage unavailable */
  }
}

/** Model settings chosen in the sheet, remembered per endpoint and model across dialogs. */
export type ConfigStore = Record<string, Record<string, ModelConfig>>;

export function loadConfigs(s: Pick<Storage, "getItem"> | null = store()): ConfigStore {
  try {
    const v: unknown = JSON.parse(s?.getItem(CONFIG_KEY) || "{}");
    return v && typeof v === "object" && !Array.isArray(v) ? (v as ConfigStore) : {};
  } catch {
    return {};
  }
}

export function saveConfigs(all: ConfigStore, s: Pick<Storage, "setItem"> | null = store()): void {
  try {
    s?.setItem(CONFIG_KEY, JSON.stringify(all));
  } catch {
    /* storage unavailable */
  }
}

/** `all` with `model`'s config set (or removed, for an empty one) under `endpoint`. */
export function withConfig(
  all: ConfigStore,
  endpoint: string | null,
  model: string,
  cfg: ModelConfig | null,
): ConfigStore {
  const key = String(endpoint);
  const forEndpoint = { ...(all[key] || {}) };
  if (cfg && Object.keys(cfg).length) forEndpoint[model] = cfg;
  else delete forEndpoint[model];
  return { ...all, [key]: forEndpoint };
}

/* the server's naming pattern: <model slug>_<iter|oneshot>_<nn> */
export function slugOf(model: string | null | undefined): string {
  if (!model) return "auto";
  const last = String(model)
    .replace(/\\/g, "/")
    .replace(/\/+$/, "")
    .split("/")
    .pop()!
    .toLowerCase();
  return (
    last
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 40)
      .replace(/_+$/, "") || "model"
  );
}

const MODE_TAGS: Record<string, string> = {
  iterative: "iter",
  sample_efficient: "sampleeff",
  one_shot: "oneshot",
};

export function nextName(
  model: string | null | undefined,
  mode: string,
  existing: ReadonlySet<string>,
): string {
  const tag = MODE_TAGS[mode] || "iter";
  let n = 1;
  let name: string;
  do {
    name = `${slugOf(model)}_${tag}_${String(n).padStart(2, "0")}`;
    n++;
  } while (existing.has(name));
  return name;
}

/** Settings a run records that the form has no field for (CLI and sweep runs); Run again carries them over unchanged. */
export const INHERITED: [string, (v: unknown) => string][] = [
  ["track", (v) => `track ${v}`],
  ["split", (v) => `split ${v}`],
  ["noisy_sensors", (v) => `noisy sensors ${v ? "on" : "off"}`],
  ["python_sandbox", (v) => `Python sandbox ${v}`],
];

export const normUrl = (u: unknown): string =>
  String(u || "")
    .trim()
    .toLowerCase()
    .replace(/\/+$/, "")
    .replace(/\/v1$/, "");

export interface SourceSettings {
  run_id: string;
  endpoint: string | null;
  base_url: string;
  models: string[];
  repeats: number;
  mode: string;
  starting_design: string;
  design_version: number;
  construction_class: string;
  budget: number | string;
  max_turns: number | string;
  temperature: number | string;
  max_tokens: number | string;
  allow_python: boolean;
  stream: boolean;
  model_config: ModelConfig | null;
  inherited: Record<string, unknown>;
}

/** The form values for queueing `meta`'s run again: its params, falling back to what the run page knows. */
export function sourceSettings(meta: SourceMeta): SourceSettings {
  const p = (meta.params || {}) as Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  const pick = <T>(v: T | null | undefined, d: T): T => (v === undefined || v === null ? d : v);
  const mode: string = pick(p.mode, meta.mode) || "iterative";
  const model: string | null = pick(
    p.model,
    meta.model && meta.model !== "unknown" ? meta.model : null,
  );
  const inherited = Object.fromEntries(
    INHERITED.map(([k]) => [k, p[k]] as const).filter(([, v]) => v !== undefined && v !== null),
  );
  return {
    run_id: meta.run_id,
    endpoint: p.endpoint || null,
    base_url: p.base_url || meta.base_url || "",
    models: model ? [model] : [],
    repeats: 1,
    mode,
    starting_design:
      pick(p.starting_design, meta.starting_design) === "blank" ? "blank" : "starter",
    design_version: p.design_version ?? meta.design_version ?? 1,
    construction_class: pick(p.construction_class, meta.construction_class) || DEFAULT_CLASS,
    budget: mode === "one_shot" || p.budget == null ? "" : p.budget,
    max_turns: pick(p.max_turns, meta.max_turns ?? DEFAULTS.max_turns),
    temperature: pick(p.temperature, DEFAULTS.temperature),
    max_tokens: pick(p.max_tokens, DEFAULTS.max_tokens),
    allow_python: pick(p.allow_python, true),
    stream: pick(p.stream, true),
    model_config: p.model_config && Object.keys(p.model_config).length ? p.model_config : null,
    inherited,
  };
}

export interface EndpointResolution {
  endpoint: string | null;
  needPick: boolean;
  /** The explanatory note under the picker, when one has to be chosen. */
  note: string;
}

/**
 * Run again, once the profiles are in: use the source's endpoint, or for a run started without a saved one
 * (CLI, sweep) a profile at the same address; otherwise leave the picker empty until one is chosen.
 */
export function resolveSourceEndpoint(
  src: Pick<SourceSettings, "endpoint" | "base_url" | "run_id">,
  profiles: readonly EndpointProfile[],
): EndpointResolution {
  if (profiles.some((p) => p.name === src.endpoint))
    return { endpoint: src.endpoint, needPick: false, note: "" };
  const match =
    !src.endpoint && src.base_url
      ? profiles.find((p) => normUrl(p.base_url) === normUrl(src.base_url))
      : null;
  if (match) return { endpoint: match.name, needPick: false, note: "" };
  return {
    endpoint: null,
    needPick: true,
    note: src.endpoint
      ? `Endpoint '${src.endpoint}' no longer exists. Pick one to run on.`
      : `${src.run_id} ran on ${src.base_url || "an address"} directly, not a saved endpoint. Pick one to run on.`,
  };
}

export type FieldKey =
  | "endpoint"
  | "models"
  | "repeats"
  | "budget"
  | "max_turns"
  | "temperature"
  | "max_tokens"
  | "name";

export const FIELD_KEYS: readonly FieldKey[] = [
  "endpoint",
  "models",
  "repeats",
  "budget",
  "max_turns",
  "temperature",
  "max_tokens",
  "name",
];
/** Fields that live inside the Advanced section. */
export const ADVANCED_KEYS: ReadonlySet<FieldKey> = new Set([
  "max_turns",
  "temperature",
  "max_tokens",
]);

/** Which field a server error message is about, or null for the banner at the top. */
export function errorField(msg: string): FieldKey | null {
  const m = /'(\w+)'/.exec(msg);
  if (m && (FIELD_KEYS as readonly string[]).includes(m[1]!)) return m[1] as FieldKey;
  if (/already exists/.test(msg)) return "name";
  if (/Unknown endpoint/.test(msg)) return "endpoint";
  return null;
}

/** "3 models × 2 repeats" and friends. */
export function summaryLine(picked: number, repeats: number, total: number): string {
  const n = picked;
  const r = repeats;
  let what: string;
  if (n > 1 && r > 1) what = `${n} models × ${r} repeats`;
  else if (n > 1) what = `${n} models`;
  else if (r > 1) what = `${r} repeats of ${n === 1 ? "1 model" : "the loaded model"}`;
  else what = n === 1 ? "1 model" : "the loaded model";
  return total === 1 ? `Queues 1 run on ${what}` : `Queues ${total} runs: ${what}, one at a time`;
}

export function hintLine(n: number, withConfig: number, autoSummary: string): string {
  return n
    ? `${n} model${n === 1 ? "" : "s"} selected${withConfig ? `, ${withConfig} with its own settings` : ""}.`
    : `Auto-detect the loaded model${autoSummary ? ` · settings ${autoSummary}` : ""}`;
}

export const budgetPlaceholder = (mode: string): string =>
  mode === "one_shot" ? "0" : mode === "sample_efficient" ? "5" : "20";

/** The form as text, the way its inputs hold it. */
export interface NewRunValues {
  endpoint: string | null;
  picked: readonly string[];
  repeats: string;
  mode: string;
  startingDesign: string;
  designVersion: string;
  constructionClass: string;
  budget: string;
  maxTurns: string;
  temperature: string;
  maxTokens: string;
  allowPython: boolean;
  stream: boolean;
  name: string;
}

export interface NumberProblem {
  key: FieldKey;
  message: string;
}

/** The four plain numbers of the form, or the fields that are not numbers. */
export function parseNumbers(
  v: Pick<NewRunValues, "repeats" | "maxTurns" | "temperature" | "maxTokens">,
):
  | { ok: true; repeats: number; max_turns: number; temperature: number; max_tokens: number }
  | { ok: false; problems: NumberProblem[] } {
  const fields: [FieldKey, string][] = [
    ["repeats", v.repeats],
    ["max_turns", v.maxTurns],
    ["temperature", v.temperature],
    ["max_tokens", v.maxTokens],
  ];
  const problems: NumberProblem[] = [];
  const out: number[] = [];
  for (const [key, text] of fields) {
    const t = text.trim();
    if (t === "" || isNaN(Number(t))) problems.push({ key, message: `'${key}' must be a number` });
    else out.push(Number(t));
  }
  if (problems.length) return { ok: false, problems };
  return {
    ok: true,
    repeats: out[0]!,
    max_turns: out[1]!,
    temperature: out[2]!,
    max_tokens: out[3]!,
  };
}

export interface BodyInput {
  values: NewRunValues;
  numbers: { repeats: number; max_turns: number; temperature: number; max_tokens: number };
  /** The settings in effect for a model id (null for the auto-detected model). */
  cfgOf: (model: string | null) => ModelConfig | null;
  total: number;
  src: Pick<SourceSettings, "inherited" | "run_id"> | null;
}

/** The POST /api/runs body, key for key what the legacy dialog sent. */
export function buildBody({
  values: v,
  numbers,
  cfgOf,
  total,
  src,
}: BodyInput): Record<string, unknown> {
  const one = v.mode === "one_shot";
  const bv = v.budget.trim();
  const picked = [...v.picked];
  const body: Record<string, unknown> = {
    endpoint: v.endpoint,
    models: picked,
    repeats: numbers.repeats,
    mode: v.mode,
    starting_design: v.startingDesign,
    design_version: Number(v.designVersion),
    construction_class: v.constructionClass,
    budget: one ? 0 : bv === "" ? null : Number(bv),
    max_turns: numbers.max_turns,
    temperature: numbers.temperature,
    max_tokens: numbers.max_tokens,
    allow_python: v.allowPython,
    stream: v.stream,
  };
  if (total === 1) body.name = v.name.trim();
  const configs = Object.fromEntries(
    picked.map((id) => [id, cfgOf(id)] as const).filter(([, c]) => c),
  );
  if (Object.keys(configs).length) body.model_configs = configs;
  if (!picked.length && cfgOf(null)) body.model_config = cfgOf(null); // Run again of an auto-detected model that had settings
  if (src) {
    Object.assign(body, src.inherited); // never construction_class: the form has a field for it
    body.copied_from = src.run_id;
  }
  return body;
}

/** What is remembered once a run is queued. */
export function savedAfterQueue(
  v: NewRunValues,
  n: ReturnType<typeof parseNumbers> & { ok: true },
): Saved {
  const one = v.mode === "one_shot";
  return {
    endpoint: v.endpoint,
    models: [...v.picked],
    repeats: n.repeats,
    mode: v.mode,
    starting_design: v.startingDesign,
    construction_class: v.constructionClass,
    budget: one ? "" : v.budget.trim(),
    max_turns: n.max_turns,
    temperature: n.temperature,
    max_tokens: n.max_tokens,
    allow_python: v.allowPython,
    stream: v.stream,
  };
}

/** The hint under the class picker: what the class is for, then its rules. */
export function classHint(info: Pick<ClassInfo, "intent" | "rules"> | undefined): string {
  return [info?.intent, info?.rules].filter(Boolean).join(" ");
}
