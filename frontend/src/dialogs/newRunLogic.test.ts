import { describe, expect, it } from "vitest";
import {
  budgetPlaceholder,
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
import type { GridRow } from "./runGrid";
import { classesForVersion, type ClassInfo, type ClassesResponse } from "../lib/classes";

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

const row = (
  construction_class = "open",
  modes = ["iterative"],
  starts = ["starter"],
): GridRow => ({
  construction_class,
  modes,
  starts,
});

const values = (over: Partial<NewRunValues> = {}): NewRunValues => ({
  endpoint: "local",
  picked: ["a/b"],
  repeats: "1",
  grid: [row()],
  designVersion: "2",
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
  // the same cases are in tests/test_mission_control.py: the suggested name is the one the server would give
  it.each([
    ["a/m", "open", "iterative", "starter", [], "m_iter_01"],
    ["a/m", "open", "iterative", "blank", ["m_iter_01"], "m_iter_blank_01"],
    ["a/m", "foamie", "iterative", "blank", ["m_foamie_iter_blank_01"], "m_foamie_iter_blank_02"],
    ["a/m", "built_up", "one_shot", "starter", [], "m_built_up_oneshot_01"],
    ["a/m", "printed_pla", "sample_efficient", "blank", [], "m_printed_pla_sampleeff_blank_01"],
    [null, "chuck", "iterative", "blank", [], "auto_chuck_iter_blank_01"],
    ["x/" + "A".repeat(80), "open", "iterative", "starter", [], "a".repeat(40) + "_iter_01"],
    [
      "x/" + "A".repeat(80),
      "printed_pla",
      "sample_efficient",
      "blank",
      [],
      "a".repeat(33) + "_printed_pla_sampleeff_blank_01",
    ],
    [
      "x/" + "a".repeat(32) + "-" + "b".repeat(40),
      "printed_pla",
      "sample_efficient",
      "blank",
      [],
      "a".repeat(32) + "_printed_pla_sampleeff_blank_01",
    ],
  ])(
    "names %s, %s, %s, %s with %j there",
    (model, construction_class, mode, starting_design, existing, name) => {
      const entry = { construction_class, mode, starting_design };
      expect(nextName(model, entry, new Set(existing))).toBe(name);
      expect(name.length).toBeLessThanOrEqual(64);
    },
  );
  it("still fits with a three-digit number", () => {
    const entry = {
      construction_class: "printed_pla",
      mode: "sample_efficient",
      starting_design: "blank",
    };
    const name = (n: number, len: number) =>
      "a".repeat(len) + "_printed_pla_sampleeff_blank_" + String(n).padStart(2, "0");
    const taken = new Set(Array.from({ length: 99 }, (_, i) => name(i + 1, 33)));
    expect(nextName("A".repeat(80), entry, taken)).toBe(name(100, 32));
    expect(name(100, 32)).toHaveLength(64);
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
      grid: [row("chuck", ["one_shot"]), 7],
      budget: "",
      max_turns: 50,
      temperature: { no: 1 },
      allow_python: "yes",
      stream: false,
    });
    expect(s.endpoint).toBe("local");
    expect(s.models).toEqual(["a", "b"]);
    expect(s.repeats).toBe(DEFAULTS.repeats);
    expect(s.grid).toEqual([row("chuck", ["one_shot"])]);
    expect(s.budget).toBe("");
    expect(s.max_turns).toBe(50);
    expect(s.temperature).toBe(DEFAULTS.temperature);
    expect(s.allow_python).toBe(true);
    expect(s.stream).toBe(false);
  });
  it("round-trips through the store", () => {
    const store = memory();
    const grid = ["open", "chuck", "built_up", "foamie", "printed"].map((c) =>
      row(c, ["iterative", "one_shot"], ["starter", "blank"]),
    );
    const saved = savedAfterQueue(values({ grid, budget: " 7 ", picked: ["a", "b"] }), {
      ok: true,
      ...nums,
    });
    saveSettings(saved, store);
    expect(JSON.parse(store.data.get("mc-newrun")!)).toEqual({
      endpoint: "local",
      models: ["a", "b"],
      repeats: 1,
      grid,
      budget: "7",
      max_turns: 100,
      temperature: 0.6,
      max_tokens: 4096,
      allow_python: true,
      stream: true,
    });
    expect(loadSaved(store)).toEqual(saved);
    const oneShot = values({ grid: [row("open", ["one_shot"])], budget: "7" });
    expect(savedAfterQueue(oneShot, { ok: true, ...nums }).budget).toBe("");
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
      grid: [row()],
      design_version: 1,
      budget: 12,
      max_turns: 80,
      temperature: 0.2,
      max_tokens: 4096,
      allow_python: true,
      stream: true,
      model_config: { context_length: 4096 },
      inherited: { track: "A", noisy_sensors: false },
    });
  });
  it("takes the class from the params, then the run page, then Open, and does not inherit it", () => {
    const p = { ...meta.params, construction_class: "chuck" };
    const classOf = (m: Parameters<typeof sourceSettings>[0]) =>
      sourceSettings(m).grid.map((r) => r.construction_class);
    expect(classOf({ ...meta, params: p })).toEqual(["chuck"]);
    expect(sourceSettings({ ...meta, params: p }).inherited).not.toHaveProperty(
      "construction_class",
    );
    expect(classOf({ ...meta, params: {}, construction_class: "foamie" })).toEqual(["foamie"]);
    expect(
      classOf({ ...meta, params: { construction_class: null }, construction_class: null }),
    ).toEqual(["open"]);
    expect(classOf({ run_id: "x" })).toEqual(["open"]);
  });
  it("starts from the source's one combination, sample-efficient included", () => {
    expect(
      sourceSettings({
        ...meta,
        params: { mode: "sample_efficient", starting_design: "blank", construction_class: "chuck" },
      }).grid,
    ).toEqual([row("chuck", ["sample_efficient"], ["blank"])]);
    expect(sourceSettings({ run_id: "x", mode: "odd" }).grid).toEqual([row()]);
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
    expect(s.grid[0]!.modes).toEqual(["one_shot"]);
    expect(sourceSettings({ run_id: "x" }).design_version).toBe(1);
    expect(sourceSettings({ run_id: "x", starting_design: "blank" }).grid[0]!.starts).toEqual([
      "blank",
    ]);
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

describe("the classes on offer", () => {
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
  it("words the hint from the intent and the rules", () => {
    expect(classHint({ intent: "Sheet balsa only.", rules: "span up to 0.60 m" })).toBe(
      "Sheet balsa only. span up to 0.60 m",
    );
    expect(classHint({ intent: "Anything allowed.", rules: null })).toBe("Anything allowed.");
    expect(classHint(undefined)).toBe("");
  });
});

describe("server errors", () => {
  it("map to the field they name", () => {
    expect(errorField("'max_turns' must be between 1 and 500")).toBe("max_turns");
    expect(errorField("'repeats' must be at least 1")).toBe("repeats");
    expect(errorField("A run named 'x_iter_01' already exists")).toBe("name");
    expect(errorField("Unknown endpoint 'foo'")).toBe("endpoint");
    expect(errorField("'bogus' is not a thing")).toBeNull();
    expect(
      errorField("grid entry 2 (chuck, iterative, blank): mode 'iterative' needs a test flight"),
    ).toBeNull();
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
    expect(summaryLine(0, 3, 1)).toBe(
      "Queues 3 runs: 3 repeats of the loaded model, one at a time",
    );
    expect(summaryLine(1, 2, 1)).toBe("Queues 2 runs: 2 repeats of 1 model, one at a time");
    expect(summaryLine(2, 1, 1)).toBe("Queues 2 runs: 2 models, one at a time");
    expect(summaryLine(2, 3, 1)).toBe("Queues 6 runs: 2 models × 3 repeats, one at a time");
  });
  it("counts the combinations of a grid", () => {
    expect(summaryLine(1, 2, 10)).toBe(
      "Queues 20 runs: 10 combinations × 2 repeats of 1 model, one at a time",
    );
    expect(summaryLine(1, 1, 10)).toBe("Queues 10 runs: 10 combinations on 1 model, one at a time");
    expect(summaryLine(0, 1, 2)).toBe(
      "Queues 2 runs: 2 combinations on the loaded model, one at a time",
    );
    expect(summaryLine(2, 2, 10)).toBe(
      "Queues 40 runs: 2 models × 10 combinations × 2 repeats, one at a time",
    );
  });
  it("names the default budget of the modes that are on", () => {
    expect(budgetPlaceholder([row()])).toBe("20");
    expect(budgetPlaceholder([row("open", ["one_shot"])])).toBe("0");
    expect(budgetPlaceholder([row("open", ["sample_efficient"])])).toBe("5");
    expect(budgetPlaceholder([row("open", ["sample_efficient"]), row("chuck")])).toBe("20 or 5");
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
      grid: [{ construction_class: "open", mode: "iterative", starting_design: "starter" }],
      design_version: 2,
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
  it("sends every combination, and a budget only when one of them has test flights", () => {
    const send = (grid: GridRow[]) =>
      buildBody({
        values: values({ grid, budget: "9" }),
        numbers: nums,
        cfgOf,
        total: 2,
        src: null,
      });
    const mixed = send([row("foamie", ["one_shot", "iterative"], ["blank"]), row("open")]);
    expect(mixed.grid).toEqual([
      { construction_class: "open", mode: "iterative", starting_design: "starter" },
      { construction_class: "foamie", mode: "iterative", starting_design: "blank" },
      { construction_class: "foamie", mode: "one_shot", starting_design: "blank" },
    ]);
    expect(mixed.budget).toBe(9);
    expect(send([row("open", ["one_shot"]), row("chuck", ["one_shot"])]).budget).toBeNull();
  });
  it("leaves the name out for several runs", () => {
    const body = buildBody({
      values: values({ repeats: "2" }),
      numbers: { ...nums, repeats: 2 },
      cfgOf: () => null,
      total: 2,
      src: null,
    });
    expect(body).not.toHaveProperty("name");
    expect(body).not.toHaveProperty("model_configs");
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
  it("never sends the fields the grid replaces, whatever the source run had", () => {
    const src = sourceSettings({
      run_id: "r1",
      params: { construction_class: "chuck", mode: "one_shot", track: "A" },
    });
    const body = buildBody({
      values: values({ grid: [row("printed")] }),
      numbers: nums,
      cfgOf,
      total: 1,
      src,
    });
    for (const k of ["construction_class", "mode", "starting_design"])
      expect(body).not.toHaveProperty(k);
    expect(body.grid).toEqual([
      { construction_class: "printed", mode: "iterative", starting_design: "starter" },
    ]);
    expect(body.track).toBe("A");
  });
});
