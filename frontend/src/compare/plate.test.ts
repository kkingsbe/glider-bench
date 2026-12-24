import { describe, expect, it } from "vitest";
import { cell, sampleResponse } from "./fixtures/sample";
import { bestRun } from "./outline";
import {
  CRAFT_ABOVE_GROUND,
  CRAFT_TOP,
  craftScale,
  flownRuns,
  GROUND,
  landing,
  landingTicks,
  metreScale,
  STRIP,
  tickOpacity,
  rulerTicks,
  shownGliders,
  toFlights,
  trailOpacity,
  trailPath,
} from "./plate";
import { tableModel } from "./table";
import { readView } from "./view";

describe("the metre ruler", () => {
  it.each([276, 1100])("puts a distance in its place at %i px", (w) => {
    const x = metreScale(50, w);
    expect(x(0)).toBe(12);
    expect(x(50)).toBe(w - 12);
    expect(x(25)).toBeCloseTo(w / 2);
    expect(x(60)).toBeGreaterThan(w - 12); // past the end runs off the edge
  });
  it("names fewer distances when narrow", () => {
    expect(rulerTicks(50, 800)).toEqual([0, 10, 20, 30, 40, 50]);
    expect(rulerTicks(50, 276)).toEqual([0, 20, 40]);
  });
});

describe("flights", () => {
  it("fade with their number, within limits", () => {
    expect(trailOpacity(0)).toBe(0.5);
    expect(trailOpacity(1)).toBe(0.5);
    expect(trailOpacity(20)).toBeCloseTo(0.25);
    expect(trailOpacity(60)).toBe(0.16);
  });
  it("tell broken ones apart and leave out those without a path", () => {
    const got = toFlights([
      {
        flight: 1,
        wind: "calm",
        x_land_m: 2,
        points: [
          [0, 2],
          [2, 0],
        ],
      },
      {
        flight: 2,
        wind: "calm",
        x_land_m: 1,
        points: [
          [0, 2],
          [1, 0],
        ],
        structural_failure: true,
      },
      { flight: 3, wind: "calm", x_land_m: 1 },
    ] as unknown as Parameters<typeof toFlights>[0]);
    expect(got.map((f) => f.broke)).toEqual([false, true]);
    expect(toFlights(undefined)).toEqual([]);
    expect(trailPath(got[0]!, (m) => m * 10, 50)).toBe("M0.0 39.2L20.0 50.0");
  });
  it("are asked for once per run, for the sorted class, and not for one-shot", () => {
    const rows = (q: string) =>
      tableModel(sampleResponse, readView(new URLSearchParams(q), sampleResponse)).rows;
    expect(flownRuns(rows("version=3"), 0)).toEqual(["bee_1", "ant_1", "ant_2", "ant_3"]);
    expect(flownRuns(rows("version=3"), 1)).toEqual(["ant_1", "cat_1"]);
    expect(flownRuns(rows("version=3&mode=one_shot"), 2)).toEqual([]);
    expect(flownRuns([], -1)).toEqual([]);
  });
});

describe("the landing mark", () => {
  const x = metreScale(50, 1024); // 20 px per metre
  it("stands at the mean, with the interval from three runs on", () => {
    expect(landing(cell("a", [25]), x, 1024)).toEqual({ kind: "mark", at: 512, spread: null });
    const three = landing(cell("a", [2, 2, 2]), x, 1024);
    expect(three).toEqual({ kind: "mark", at: 52, spread: [12, x(6.46)] }); // not below 0 m
    const far = landing(cell("a", [49, 49, 49]), x, 1024);
    expect(far).toMatchObject({ spread: [x(44.54), 1022] }); // nor off the plate
  });
  it("is a cross when no design was valid", () => {
    expect(landing(cell("a", [null, null]), x, 1024)).toEqual({ kind: "cross" });
    expect(landing(cell("a", [4, null]), x, 1024).kind).toBe("mark");
  });
});

describe("the gliders to fetch", () => {
  const { rows } = tableModel(
    sampleResponse,
    readView(new URLSearchParams("version=3"), sampleResponse),
  );
  it("are the best of each row, and every run of an opened one", () => {
    expect(shownGliders(rows, 0, new Set(), true)).toEqual(["bee_1", "ant_1"]);
    const all = shownGliders(rows, 0, new Set(["ant"]), true);
    expect(all).toHaveLength(new Set(all).size);
    expect(all).toEqual(["bee_1", "ant_1", "ant_2", "ant_3"]);
  });
  it("are of the shown class only on a phone", () => {
    expect(shownGliders(rows, 0, new Set(["cat"]), false)).toEqual(["bee_1", "ant_1"]);
    expect(shownGliders(rows, 0, new Set(["cat"]), true)).toContain("cat_1");
  });
});

describe("the landing ticks", () => {
  const x = metreScale(50, 1024); // 20 px per metre
  const at = (x_m: number, broke = false) => ({ seed: x_m, x_m, y_m: 0, broke });

  it("stand one for each landing of every valid run, the broken ones last", () => {
    const c = cell("a", [5, 6]);
    c.runs[0]!.landings = [at(5, true), at(10)];
    c.runs[1]!.landings = [at(20)];
    expect(landingTicks(c, x, 1024)).toEqual([
      { at: 212.5, broke: false },
      { at: 412.5, broke: false },
      { at: 112.5, broke: true },
    ]);
  });
  it("stay on the strip past either end", () => {
    const c = cell("a", [5]);
    c.runs[0]!.landings = [at(-30), at(90)];
    expect(landingTicks(c, x, 1024).map((t) => t.at)).toEqual([12.5, 1012.5]);
  });
  it("are none without a valid run", () => {
    const c = cell("a", [null]);
    c.runs[0]!.landings = [at(5)];
    expect(landingTicks(c, x, 1024)).toEqual([]);
  });
  it("grow lighter with their number, within limits", () => {
    expect(tickOpacity(20)).toBe(0.8);
    expect(tickOpacity(40)).toBe(0.5);
    expect(tickOpacity(100)).toBe(0.34);
  });
});

describe("a high flight", () => {
  it("is true to scale up to 7 m and then stays under the top of the strip", () => {
    const y = (z: number) =>
      Number(trailPath({ broke: false, points: [[0, z]] }, () => 0, STRIP - GROUND).split(" ")[1]);
    expect(y(7)).toBeCloseTo(STRIP - GROUND - 7 * 5.4, 1);
    expect(y(10)).toBeLessThan(y(7));
    expect(y(20)).toBeLessThan(y(10));
    expect(y(500)).toBeGreaterThanOrEqual(2);
  });
});

describe("the gliders on the strips", () => {
  const wing = (span: number, long: number) => ({
    span_m: span,
    length_m: long,
    shapes: [
      {
        kind: "surface" as const,
        points: [
          [0, 0],
          [span, long],
        ] as [number, number][],
      },
    ],
  });
  const { rows } = tableModel(sampleResponse, readView(new URLSearchParams(), sampleResponse));

  it("share one scale on which the largest fits its band", () => {
    const id = rows.map((r) => bestRun(r.cells[0])).find((v) => v !== null)!;
    const px = craftScale(rows, 0, { [id]: wing(2, 1) });
    expect(px * 2).toBeLessThanOrEqual(STRIP - GROUND - CRAFT_ABOVE_GROUND - CRAFT_TOP);
    expect(craftScale(rows, 0, {})).toBe(0);
  });
});
