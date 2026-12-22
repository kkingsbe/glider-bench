import { describe, expect, it } from "vitest";
import {
  CONFIG_KEY,
  DEFAULTS,
  STORE_KEY,
  buildBody,
  classHint,
  errorField,
  hintLine,
  loadConfigs,
  loadSaved,
  nextName,
  normUrl,
  parseNumbers,
  resolveSourceEndpoint,
  sanitizeSaved,
  saveConfigs,
  saveSettings,
  savedAfterQueue,
  slugOf,
  sourceSettings,
  summaryLine,
  withConfig,
  type NewRunValues,
} from "./newRunLogic";
import {
  classAfterVersionChange,
  classesForVersion,
  type ClassInfo,
  type ClassesResponse,
} from "../lib/classes";

const info = (id: string): ClassInfo => ({
  id,
  label: id,
  intent: "",
  rules: null,
  max_span_m: null,
  carbon_limit_g: null,
  reference: null,
  starter_score_m: null,
});

/** A Storage stand-in holding strings. */
function memory(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    data,
  };
}

const values = (over: Partial<NewRunValues> = {}): NewRunValues => ({
  endpoint: "local",
  picked: ["a/b"],
  repeats: "1",
  mode: "iterative",
  startingDesign: "starter",
  designVersion: "2",
  constructionClass: "open",
  budget: "",
  maxTurns: "100",
  temperature: "0.6",
  maxTokens: "4096",
  allowPython: true,
  stream: true,
  name: "b_iter_01",
  ...over,
});
const nums = { repeats: 1, max_turns: 100, temperature: 0.6, max_tokens: 4096 };

describe("run names", () => {
  it("slugs the last path segment of the model", () => {
    expect(slugOf("unsloth/Qwen4-35B-A3B-GGUF")).toBe("qwen4_35b_a3b_gguf");
    expect(slugOf(null)).toBe("auto");
    expect(slugOf("C:\\models\\Foo Bar.gguf\\")).toBe("foo_bar_gguf");
    expect(slugOf("///")).toBe("model");
    expect(slugOf("--")).toBe("model");
    expect(slugOf("x".repeat(60))).toHaveLength(40);
  });
  it("numbers past the names that exist", () => {
    expect(nextName("a/m", "iterative", new Set())).toBe("m_iter_01");
    expect(nextName("a/m", "one_shot", new Set(["m_oneshot_01"]))).toBe("m_oneshot_02");
    expect(nextName("a/m", "sample_efficient", new Set())).toBe("m_sampleeff_01");
    expect(nextName(null, "weird", new Set(["auto_iter_01", "auto_iter_02"]))).toBe("auto_iter_03");
  });
});

describe("the remembered form", () => {
  it("falls back to the defaults for missing, broken or mistyped storage", () => {
    expect(loadSaved(memory())).toEqual(DEFAULTS);
    expect(loadSaved(memory({ [STORE_KEY]: "{not json" }))).toEqual(DEFAULTS);
    expect(loadSaved(memory({ [STORE_KEY]: "[1,2]" }))).toEqual(DEFAULTS);
    expect(loadSaved(memory({ [STORE_KEY]: "null" }))).toEqual(DEFAULTS);
    expect(loadSaved(null)).toEqual(DEFAULTS);
  });
  it("keeps good fields and replaces a field of the wrong type", () => {
    const s = sanitizeSaved({
      endpoint: "local",
      models: ["a", 3, "b"],
      repeats: "x",
      mode: "one_shot",
      budget: "",
      max_turns: 50,
      temperature: { no: 1 },
      allow_python: "yes",
      stream: false,
    });
    expect(s.endpoint).toBe("local");
    expect(s.models).toEqual(["a", "b"]);
    expect(s.repeats).toBe(DEFAULTS.repeats);
    expect(s.mode).toBe("one_shot");
    expect(s.budget).toBe("");
    expect(s.max_turns).toBe(50);
    expect(s.temperature).toBe(DEFAULTS.temperature);
    expect(s.allow_python).toBe(true);
    expect(s.stream).toBe(false);
  });
  it("round-trips through the store with the legacy keys and shape", () => {
    const store = memory();
    const saved = savedAfterQueue(values({ mode: "one_shot", budget: " 7 ", picked: ["a", "b"] }), {
      ok: true,
      ...nums,
    });
    saveSettings(saved, store);
    expect(JSON.parse(store.data.get("mc-newrun")!)).toEqual({
      endpoint: "local",
      models: ["a", "b"],
      repeats: 1,
      mode: "one_shot",
      starting_design: "starter",
      construction_class: "open",
      budget: "",
      max_turns: 100,
      temperature: 0.6,
      max_tokens: 4096,
      allow_python: true,
      stream: true,
    });
    expect(loadSaved(store)).toEqual(saved);
    expect(savedAfterQueue(values({ budget: " 7 " }), { ok: true, ...nums }).budget).toBe("7");
  });
  it("keeps per-model settings per endpoint and drops an emptied one", () => {
    const store = memory();
    let all = withConfig({}, "local", "m1", { context_length: 4096 });
    all = withConfig(all, "other", "m1", { n_parallel: 2 });
    saveConfigs(all, store);
    expect(Object.keys(JSON.parse(store.data.get(CONFIG_KEY)!))).toEqual(["local", "other"]);
    expect(loadConfigs(store)).toEqual(all);
    expect(withConfig(all, "local", "m1", {}).local).toEqual({});
    expect(withConfig(all, "local", "m1", null).other).toEqual({ m1: { n_parallel: 2 } });
    expect(loadConfigs(memory({ [CONFIG_KEY]: "[]" }))).toEqual({});
    expect(loadConfigs(memory({ [CONFIG_KEY]: "7" }))).toEqual({});
    expect(loadConfigs(memory({ [CONFIG_KEY]: "oops" }))).toEqual({});
  });
});

describe("Run again", () => {
  const meta = {
    run_id: "r1",
    model: "unsloth/Q",
    mode: "iterative",
    base_url: "http://localhost:8888/v1",
    design_version: 1,
    max_turns: 80,
    params: {
      endpoint: "local",
      budget: 12,
      temperature: 0.2,
      track: "A",
      noisy_sensors: false,
      model_config: { context_length: 4096 },
    },
  };
  it("takes the params first and the page's knowledge second", () => {
    const s = sourceSettings(meta);
    expect(s).toMatchObject({
      run_id: "r1",
      endpoint: "local",
      base_url: "http://localhost:8888/v1",
      models: ["unsloth/Q"],
      repeats: 1,
      mode: "iterative",
      starting_design: "starter",
      design_version: 1,
      budget: 12,
      max_turns: 80,
      temperature: 0.2,
      max_tokens: 4096,
      allow_python: true,
      stream: true,
      model_config: { context_length: 4096 },
      construction_class: "open",
      inherited: { track: "A", noisy_sensors: false },
    });
  });
  it("takes the class from the params, then the run page, then Open, and does not inherit it", () => {
    const p = { ...meta.params, construction_class: "chuck" };
    expect(sourceSettings({ ...meta, params: p }).construction_class).toBe("chuck");
    expect(sourceSettings({ ...meta, params: p }).inherited).not.toHaveProperty(
      "construction_class",
    );
    expect(
      sourceSettings({ ...meta, params: {}, construction_class: "foamie" }).construction_class,
    ).toBe("foamie");
    expect(
      sourceSettings({ ...meta, params: { construction_class: null }, construction_class: null })
        .construction_class,
    ).toBe("open");
    expect(sourceSettings({ run_id: "x" }).construction_class).toBe("open");
  });
  it("has no budget for one-shot, no model for an unknown one and no empty config", () => {
    const s = sourceSettings({
      ...meta,
      model: "unknown",
      params: { mode: "one_shot", budget: 5, model_config: {} },
    });
    expect(s.budget).toBe("");
    expect(s.models).toEqual([]);
    expect(s.model_config).toBeNull();
    expect(s.mode).toBe("one_shot");
    expect(sourceSettings({ run_id: "x" }).design_version).toBe(1);
    expect(sourceSettings({ run_id: "x", starting_design: "blank" }).starting_design).toBe("blank");
  });
  const profiles = [
    { name: "local", base_url: "http://127.0.0.1:8795/v1" },
    { name: "lan", base_url: "http://Localhost:8888" },
  ];
  it("resolves the endpoint by name, then by address, else asks", () => {
    const base = { endpoint: null, base_url: "http://localhost:8888/v1/", run_id: "r1" };
    expect(resolveSourceEndpoint({ ...base, endpoint: "local" }, profiles)).toEqual({
      endpoint: "local",
      needPick: false,
      note: "",
    });
    expect(resolveSourceEndpoint(base, profiles)).toEqual({
      endpoint: "lan",
      needPick: false,
      note: "",
    });
    expect(resolveSourceEndpoint({ ...base, endpoint: "gone" }, profiles)).toEqual({
      endpoint: null,
      needPick: true,
      note: "Endpoint 'gone' no longer exists. Pick one to run on.",
    });
    expect(resolveSourceEndpoint({ ...base, base_url: "http://elsewhere/v1" }, profiles).note).toBe(
      "r1 ran on http://elsewhere/v1 directly, not a saved endpoint. Pick one to run on.",
    );
    expect(resolveSourceEndpoint({ ...base, base_url: "" }, [])).toMatchObject({
      needPick: true,
      note: "r1 ran on an address directly, not a saved endpoint. Pick one to run on.",
    });
  });
  it("normalises addresses", () => {
    expect(normUrl(" HTTP://Host:1/v1/ ")).toBe("http://host:1");
    expect(normUrl(null)).toBe("");
  });
});

describe("the class picker", () => {
  const data: ClassesResponse = {
    default_design_version: 2,
    versions: {
      "2": [info("open"), info("chuck"), info("built_up")],
      "1": [info("open"), info("balsa_rib")],
    },
  };
  it("offers the classes of the chosen format, and Open alone without an answer", () => {
    expect(classesForVersion(data, "2").map((c) => c.id)).toEqual(["open", "chuck", "built_up"]);
    expect(classesForVersion(data, 1).map((c) => c.id)).toEqual(["open", "balsa_rib"]);
    expect(classesForVersion(undefined, "2").map((c) => c.id)).toEqual(["open"]);
    expect(classesForVersion({ default_design_version: 2, versions: {} }, "2")).toHaveLength(1);
  });
  it("keeps the class on a format change when the new format offers it, else goes to Open", () => {
    expect(classAfterVersionChange("open", data, "1")).toBe("open");
    expect(classAfterVersionChange("chuck", data, "1")).toBe("open");
    expect(classAfterVersionChange("balsa_rib", data, "2")).toBe("open");
    expect(classAfterVersionChange("chuck", data, "2")).toBe("chuck");
    expect(classAfterVersionChange("chuck", undefined, "2")).toBe("open");
  });
  it("words the hint from the intent and the rules", () => {
    expect(classHint({ intent: "Sheet balsa only.", rules: "span up to 0.60 m" })).toBe(
      "Sheet balsa only. span up to 0.60 m",
    );
    expect(classHint({ intent: "Anything allowed.", rules: null })).toBe("Anything allowed.");
    expect(classHint(undefined)).toBe("");
  });
  it("is remembered with the other fields, Open by default", () => {
    expect(DEFAULTS.construction_class).toBe("open");
    expect(sanitizeSaved({ construction_class: "chuck" }).construction_class).toBe("chuck");
    expect(sanitizeSaved({ construction_class: 4 }).construction_class).toBe("open");
    expect(sanitizeSaved({ construction_class: "" }).construction_class).toBe("open");
    expect(
      savedAfterQueue(values({ constructionClass: "foamie" }), { ok: true, ...nums })
        .construction_class,
    ).toBe("foamie");
  });
});

describe("server errors", () => {
  it("map to the field they name", () => {
    expect(errorField("'max_turns' must be between 1 and 500")).toBe("max_turns");
    expect(errorField("'repeats' must be at least 1")).toBe("repeats");
    expect(errorField("A run named 'x_iter_01' already exists")).toBe("name");
    expect(errorField("Unknown endpoint 'foo'")).toBe("endpoint");
    expect(errorField("'bogus' is not a thing")).toBeNull();
    expect(errorField("Something broke")).toBeNull();
  });
});

describe("the form's numbers and summary", () => {
  it("parses the four numbers or names every one that is not", () => {
    expect(
      parseNumbers({ repeats: " 2 ", maxTurns: "10", temperature: "0", maxTokens: "256" }),
    ).toEqual({
      ok: true,
      repeats: 2,
      max_turns: 10,
      temperature: 0,
      max_tokens: 256,
    });
    expect(parseNumbers({ repeats: "", maxTurns: "10", temperature: "x", maxTokens: "1" })).toEqual(
      {
        ok: false,
        problems: [
          { key: "repeats", message: "'repeats' must be a number" },
          { key: "temperature", message: "'temperature' must be a number" },
        ],
      },
    );
  });
  it("words the summary line", () => {
    expect(summaryLine(0, 1, 1)).toBe("Queues 1 run on the loaded model");
    expect(summaryLine(1, 1, 1)).toBe("Queues 1 run on 1 model");
    expect(summaryLine(0, 3, 3)).toBe(
      "Queues 3 runs: 3 repeats of the loaded model, one at a time",
    );
    expect(summaryLine(1, 2, 2)).toBe("Queues 2 runs: 2 repeats of 1 model, one at a time");
    expect(summaryLine(2, 1, 2)).toBe("Queues 2 runs: 2 models, one at a time");
    expect(summaryLine(2, 3, 6)).toBe("Queues 6 runs: 2 models × 3 repeats, one at a time");
  });
  it("words the models hint", () => {
    expect(hintLine(0, 0, "")).toBe("Auto-detect the loaded model");
    expect(hintLine(0, 0, "48K ctx")).toBe("Auto-detect the loaded model · settings 48K ctx");
    expect(hintLine(1, 0, "")).toBe("1 model selected.");
    expect(hintLine(3, 2, "")).toBe("3 models selected, 2 with its own settings.");
  });
});

describe("the request body", () => {
  const cfgs: Record<string, Record<string, unknown>> = { "a/b": { context_length: 4096 } };
  const cfgOf = (id: string | null) => (id ? (cfgs[id] ?? null) : null);
  it("sends one run with its name and its model's settings", () => {
    expect(buildBody({ values: values(), numbers: nums, cfgOf, total: 1, src: null })).toEqual({
      endpoint: "local",
      models: ["a/b"],
      repeats: 1,
      mode: "iterative",
      starting_design: "starter",
      design_version: 2,
      construction_class: "open",
      budget: null,
      max_turns: 100,
      temperature: 0.6,
      max_tokens: 4096,
      allow_python: true,
      stream: true,
      name: "b_iter_01",
      model_configs: { "a/b": { context_length: 4096 } },
    });
  });
  it("leaves the name out for several runs, and the budget is 0 for one-shot", () => {
    const body = buildBody({
      values: values({ mode: "one_shot", budget: "9", repeats: "2" }),
      numbers: { ...nums, repeats: 2 },
      cfgOf: () => null,
      total: 2,
      src: null,
    });
    expect(body).not.toHaveProperty("name");
    expect(body).not.toHaveProperty("model_configs");
    expect(body.budget).toBe(0);
    expect(body.repeats).toBe(2);
    expect(
      buildBody({ values: values({ budget: " 15 " }), numbers: nums, cfgOf, total: 2, src: null })
        .budget,
    ).toBe(15);
  });
  it("sends the auto-detected model's settings, and what Run again inherits", () => {
    const body = buildBody({
      values: values({ picked: [] }),
      numbers: nums,
      cfgOf: (id) => (id === null ? { n_parallel: 1 } : null),
      total: 1,
      src: { run_id: "r1", inherited: { track: "A" } },
    });
    expect(body.models).toEqual([]);
    expect(body.model_config).toEqual({ n_parallel: 1 });
    expect(body.track).toBe("A");
    expect(body.copied_from).toBe("r1");
  });
  it("always sends the class, and a class changed in the form beats the source run's", () => {
    expect(
      buildBody({ values: values(), numbers: nums, cfgOf, total: 1, src: null }).construction_class,
    ).toBe("open");
    const src = sourceSettings({
      run_id: "r1",
      params: { construction_class: "chuck", track: "A" },
    });
    const body = buildBody({
      values: values({ constructionClass: "printed" }),
      numbers: nums,
      cfgOf,
      total: 1,
      src,
    });
    expect(body.construction_class).toBe("printed");
    expect(body.track).toBe("A");
  });
});
