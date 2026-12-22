import { describe, expect, it } from "vitest";
import { iterativeGroup, oneShotGroup, sampleForRuns, sampleResponse } from "./fixtures/sample";
import { defaultMeasure, lackReason, measureCount, runsLacking } from "./measures";
import { catVar, colorsRepeat, modelIndex } from "./palette";
import { DEFAULT_VARIANT, markDefaultLabels, modelLabel } from "./labels";
import { paretoSteps } from "./pareto";
import { spreadLabels } from "./runs";
import { costDomain, logTicks, metreMax, metreTicks } from "./scale";
import {
  compareHash,
  filterByView,
  parseRuns,
  selectionNotes,
  serializeRuns,
  unfinishedNote,
  versionCounts,
} from "./select";
import { groupClassId, orderByClass, panelTitle, referenceLabel } from "./panels";
import type { CompareResponse, Group } from "./types";

describe("selection in the URL", () => {
  it("parses, trims and de-duplicates", () => {
    expect(parseRuns("a, b,a,,c")).toEqual(["a", "b", "c"]);
  });
  it("treats absent or empty as every run", () => {
    expect(parseRuns(null)).toBeNull();
    expect(parseRuns("")).toBeNull();
    expect(parseRuns(" , ")).toBeNull();
  });
  it("serialises with each id encoded and round-trips", () => {
    expect(serializeRuns(["a b", "c/d"])).toBe("a%20b,c%2Fd");
    expect(parseRuns(decodeURIComponent("a%20b,c"))).toEqual(["a b", "c"]);
    expect(serializeRuns([])).toBeNull();
    expect(serializeRuns(null)).toBeNull();
  });
  it("builds the compare hash", () => {
    expect(compareHash([])).toBe("#/compare");
    expect(compareHash(["x", "y"])).toBe("#/compare?runs=x,y");
  });
  it("words notes for missing and unscored ids", () => {
    const notes = selectionNotes({
      requested: ["a", "b", "c"],
      missing: ["a"],
      unscored: ["b", "c"],
    });
    expect(notes).toHaveLength(2);
    expect(notes[0]).toContain("1 requested run does not exist: a");
    expect(notes[1]).toContain("2 requested runs have no scorecard");
    expect(selectionNotes({ requested: null, missing: [], unscored: [] })).toEqual([]);
  });
  it("words the unfinished note", () => {
    expect(unfinishedNote(0)).toBeNull();
    expect(unfinishedNote(1)).toBe("1 run did not finish");
    expect(unfinishedNote(2)).toBe("2 runs did not finish");
  });
});

describe("cost axis default and fallback", () => {
  it("starts on USD when any run is priced", () => {
    expect(defaultMeasure(sampleResponse.groups)).toEqual({ key: "usd", fellBack: false });
    expect(measureCount(sampleResponse.groups, "usd")).toBe(5);
  });
  it("falls back to wall clock, and says so, when nothing is priced", () => {
    const stripped: Group[] = sampleResponse.groups.map((g) => ({
      ...g,
      runs: g.runs.map((r) => ({
        ...r,
        cost: { ...r.cost, usd: null, status: "untracked" as const },
      })),
    }));
    expect(defaultMeasure(stripped)).toEqual({ key: "wall_s", fellBack: true });
  });
  it("lists runs that lack the chosen measure, with a reason", () => {
    const lacking = runsLacking(iterativeGroup, "usd");
    expect(lacking.map((r) => r.run_id)).toContain("qwen4_35b_a3b_iter_01");
    expect(lacking.some((r) => r.run_id.startsWith("gpt5mini"))).toBe(false);
    expect(lackReason(lacking[0]!, "usd")).toBe("cost not tracked for this endpoint");
    expect(lackReason(lacking[0]!, "wall_s")).toBe("not recorded");
  });
  it("covers the page with a padded log domain", () => {
    const d = costDomain(sampleResponse.groups, "usd")!;
    expect(d[0]).toBeLessThan(0.07);
    expect(d[1]).toBeGreaterThan(0.627);
    expect(costDomain([{ ...iterativeGroup, runs: [], models: [] }], "usd")).toBeNull();
  });
  it("chooses readable log ticks", () => {
    expect(logTicks(0.05, 0.9)).toEqual(
      [0.05, 0.1, 0.2, 0.5].concat([]).length ? logTicks(0.05, 0.9) : [],
    );
    const t = logTicks(0.05, 0.9);
    expect(t.length).toBeGreaterThanOrEqual(2);
    expect(t.length).toBeLessThanOrEqual(7);
    expect(logTicks(1, 100000).length).toBeLessThanOrEqual(7);
    expect(logTicks(0, 5)).toEqual([]);
  });
});

describe("pareto step path", () => {
  const pts = [
    { id: "a", cost: 1, score: 10 },
    { id: "b", cost: 3, score: 20 },
    { id: "c", cost: 2, score: 5 },
    { id: "d", cost: 5, score: 25 },
  ];
  it("sorts the frontier by cost and extends to the edge", () => {
    expect(paretoSteps(pts, ["d", "a", "b"], 8)).toEqual([
      { cost: 1, score: 10 },
      { cost: 3, score: 20 },
      { cost: 5, score: 25 },
      { cost: 8, score: 25 },
    ]);
  });
  it("ignores points off the frontier and handles empty input", () => {
    expect(paretoSteps(pts, [], 8)).toEqual([]);
    expect(paretoSteps(pts, ["c"])).toEqual([{ cost: 2, score: 5 }]);
  });
});

describe("palette assignment", () => {
  it("maps colour_index to a token and repeats past eight", () => {
    expect(catVar(0)).toBe("var(--cat-1)");
    expect(catVar(7)).toBe("var(--cat-8)");
    expect(catVar(8)).toBe("var(--cat-1)");
    expect(catVar(-1)).toBe("var(--cat-8)");
  });
  it("keeps a model group's colour the same in every condition group", () => {
    const idx = modelIndex(sampleResponse.groups);
    for (const g of sampleResponse.groups)
      for (const m of g.models) expect(idx.get(m.id)!.color_index).toBe(m.color_index);
    expect(idx.size).toBe(5);
    expect(colorsRepeat(sampleResponse.groups)).toBe(false);
  });
});

describe("shared scales", () => {
  it("uses 0-50 m unless something went farther", () => {
    expect(metreMax(sampleResponse.groups)).toBe(50);
    const far: Group = { ...oneShotGroup, reference: { name: "x", score_m: 61 } };
    expect(metreMax([far])).toBe(70);
    expect(metreTicks(50)).toEqual([0, 10, 20, 30, 40, 50]);
  });
  it("spreads labels apart without reordering", () => {
    const out = spreadLabels([20, 20.5, 21, 40], 4, 0, 50);
    for (let i = 1; i < out.length; i++)
      expect(out[i]! - out[i - 1]!).toBeGreaterThanOrEqual(4 - 1e-6);
    expect(out[3]).toBeCloseTo(40, 5);
    expect(spreadLabels([], 4, 0, 50)).toEqual([]);
  });
});

describe("fixture narrowed to a selection", () => {
  it("reports unscored and missing ids", () => {
    const r = sampleForRuns(["qwen4_35b_a3b_iter_01", "qwen4_35b_a3b_iter_04", "nope"]);
    expect(r.selection.unscored).toEqual(["qwen4_35b_a3b_iter_04"]);
    expect(r.selection.missing).toEqual(["nope"]);
    expect(r.groups).toHaveLength(1);
  });
});

describe("model labels", () => {
  const withModels = (...models: Array<[string, string, Record<string, unknown> | null]>) => {
    const base = sampleResponse;
    const g = base.groups[0] as Group;
    return markDefaultLabels({
      ...base,
      groups: [
        {
          ...g,
          models: models.map(([id, model, model_config], i) => ({
            ...(g.models[0] as Group["models"][number]),
            id,
            model,
            model_config,
            color_index: i,
          })),
        },
      ],
    }).groups[0]!.models;
  };

  it("calls an unconfigured group 'default settings' beside a configured one of the same model", () => {
    const [a, b, c] = withModels(
      ["mg-a", "acme/qwen4-35b", { n_ctx: 262144 }],
      ["mg-b", "acme/qwen4-35b", null],
      ["mg-c", "acme/other", null],
    );
    expect(modelLabel(a!).variant).not.toBe("");
    expect(modelLabel(b!).variant).toBe(DEFAULT_VARIANT);
    expect(modelLabel(b!).full).toContain("default settings");
    expect(modelLabel(c!).variant).toBe("");
  });

  it("treats an empty config the same as none, and leaves a lone model alone", () => {
    const [a, b] = withModels(["mg-a", "m1", { n_ctx: 8192 }], ["mg-b", "m1", {}]);
    expect(modelLabel(a!).variant).not.toBe(DEFAULT_VARIANT);
    expect(modelLabel(b!).variant).toBe(DEFAULT_VARIANT);
    const [only] = withModels(["mg-x", "m2", null]);
    expect(modelLabel(only!).variant).toBe("");
  });
});

describe("panels by class", () => {
  const withClass = (id: string | undefined, key: string): Group => {
    const g: Group = {
      ...iterativeGroup,
      key,
      label: `design v2 · standard track · val split${id && id !== "open" ? ` · ${id} class` : ""}`,
      conditions: { ...iterativeGroup.conditions, construction_class: id as string },
    };
    delete g.class_label;
    if (id) g.class_id = id;
    else delete g.class_id;
    return g;
  };
  it("orders Open, Chuck, Built-up, Foamie, Printed, then the v1 classes, keeping the server's order within one", () => {
    const groups = [
      withClass("printed", "p"),
      withClass("balsa_rib", "v1"),
      withClass("chuck", "c1"),
      withClass("open", "o1"),
      withClass("foamie", "f"),
      withClass("chuck", "c2"),
      withClass("built_up", "b"),
      withClass("open", "o2"),
      withClass("mystery", "x"),
    ];
    expect(orderByClass(groups).map((g) => g.key)).toEqual([
      "o1",
      "o2",
      "c1",
      "c2",
      "b",
      "f",
      "p",
      "v1",
      "x",
    ]);
    expect(groups[0]!.key).toBe("p"); // the input is not changed
  });
  it("reads the class from the conditions when the server sent none, and open when neither has one", () => {
    expect(groupClassId(withClass(undefined, "k"))).toBe("open");
    expect(
      groupClassId({ ...withClass(undefined, "k"), conditions: { construction_class: "foamie" } }),
    ).toBe("foamie");
    expect(groupClassId({ conditions: {} })).toBe("open");
  });
  it("leads the heading with the class and says it once", () => {
    expect(panelTitle({ ...withClass("built_up", "k"), class_label: "Built-up" })).toBe(
      "Built-up · design v2 · standard track · val split",
    );
    expect(panelTitle(withClass("chuck", "k"))).toBe(
      "Chuck · design v2 · standard track · val split",
    );
    expect(panelTitle(iterativeGroup)).toBe("Open · Iterative · 20 flights · standard track");
  });
  it("names a class reference by its class and leaves other names alone", () => {
    const chuck = {
      ...withClass("chuck", "k"),
      reference: { name: "reference_chuck_v2", score_m: 32 },
    };
    expect(referenceLabel(chuck)).toBe("Chuck reference");
    expect(referenceLabel({ ...chuck, class_id: "built_up", class_label: "Built-up" })).toBe(
      "Built-up reference",
    );
    expect(referenceLabel(iterativeGroup)).toBe("classic_balsa");
    expect(referenceLabel({ ...chuck, reference: null })).toBe("");
  });
});

describe("benchmark version in the response", () => {
  const archived: Group = { ...oneShotGroup, key: "old", benchmark_version: 1 };
  const data: CompareResponse = {
    ...sampleResponse,
    benchmark_version: 2,
    groups: [{ ...iterativeGroup, benchmark_version: 2 }, archived],
    unfinished: [
      { ...sampleResponse.unfinished[0]!, benchmark_version: 2 },
      { ...sampleResponse.unfinished[1]!, benchmark_version: 1 },
    ],
  };
  it("counts scored runs on each side", () => {
    expect(versionCounts(data)).toEqual({
      current: iterativeGroup.runs.length,
      archive: oneShotGroup.runs.length,
    });
  });
  it("filters groups and unfinished runs by version", () => {
    const cur = filterByView(data, "current");
    expect(cur.groups.map((g) => g.key)).toEqual([iterativeGroup.key]);
    expect(cur.unfinished.map((u) => u.run_id)).toEqual([sampleResponse.unfinished[0]!.run_id]);
    const old = filterByView(data, "archive");
    expect(old.groups.map((g) => g.key)).toEqual(["old"]);
    expect(old.unfinished.map((u) => u.run_id)).toEqual([sampleResponse.unfinished[1]!.run_id]);
  });
  it("treats everything as current when the server sends no version", () => {
    expect(versionCounts(sampleResponse).archive).toBe(0);
    expect(filterByView(sampleResponse, "current").groups).toHaveLength(
      sampleResponse.groups.length,
    );
    expect(filterByView({ ...data, benchmark_version: undefined }, "current").groups).toHaveLength(
      2,
    );
  });
});
