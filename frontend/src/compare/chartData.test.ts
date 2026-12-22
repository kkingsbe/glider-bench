import { describe, expect, it } from "vitest";
import { costDots, improvementLines, logAxis, tickText } from "./chartData";
import { cell, run } from "./fixtures/sample";
import type { TableRow } from "./table";
import type { Cell } from "./types";
import { fmtMillions, fmtTime } from "./units";

const rowsOf = (...cells: (Cell | null)[]): TableRow[] =>
  cells.map((c, i) => ({
    setup: c?.setup ?? `x${i}`,
    name: c?.setup ?? `x${i}`,
    model: "",
    settings: [],
    cells: [c],
  }));
const curve = (last: number, ...points: [number, number][]) =>
  points.map(([flights, score_m]) => ({ flights, score_m, flying: flights <= last }));

describe("improvement lines", () => {
  const one = (used: number, c: Cell["curve"], mean = 18.5) =>
    improvementLines(rowsOf(cell("a", [mean], { curve: c }, { flights_used: used })), 0).lines[0]!;

  it("are solid to the last flight, which falls between checkpoints", () => {
    const l = one(16, curve(16, [1, 5], [5, 9], [10, 13.2], [20, 18.5]));
    expect(l.flown).toEqual([
      [1, 5],
      [5, 9],
      [10, 13.2],
      [16, 18.5],
    ]);
    expect(l.held).toEqual([
      [16, 18.5],
      [20, 18.5],
    ]);
  });
  it("have no dashed part when every flight was used", () => {
    const l = one(20, curve(20, [1, 5], [20, 18.5]));
    expect(l.held).toEqual([]);
    expect(l.flown.at(-1)).toEqual([20, 18.5]);
  });
  it("are all dashed for a run that never flew", () => {
    const l = one(0, curve(0, [1, 18.5], [20, 18.5]));
    expect(l.flown).toEqual([]);
    expect(l.held).toHaveLength(2);
  });
  it("begin at the starter's score when there is one", () => {
    const l = one(0, curve(0, [0, 18.5], [1, 18.5], [20, 18.5]));
    expect(l.flown).toEqual([[0, 18.5]]);
    expect(l.held[0]).toEqual([0, 18.5]);
  });
  it("change with the run that flew longest, and end at the table's number", () => {
    const c = cell("a", [20, 10], { curve: curve(7, [1, 4], [5, 8], [10, 15], [20, 15]) });
    c.runs = [run("a1", 20, { flights_used: 3 }), run("a2", 10, { flights_used: 7 })];
    const l = improvementLines(rowsOf(c), 0).lines[0]!;
    expect(l.flown.at(-1)).toEqual([7, c.mean_m]);
    expect(l.held.at(-1)).toEqual([20, c.mean_m]);
  });
  it("are counted when missing, and only the first row leads", () => {
    const c = curve(20, [20, 9]);
    const got = improvementLines(
      rowsOf(cell("a", [9], { curve: c }), cell("b", [8], { curve: c }), cell("c", [7]), null),
      0,
    );
    expect(got.lines.map((l) => [l.setup, l.lead])).toEqual([
      ["a", true],
      ["b", false],
    ]);
    expect(got.missing).toBe(1);
  });
  it("have no leader when nothing scored", () => {
    const c = cell("a", [null], { curve: curve(20, [20, 0]) });
    expect(improvementLines(rowsOf(c), 0).lines[0]!.lead).toBe(false);
  });
});

describe("the cost chart", () => {
  it("counts the setups without the figure", () => {
    const rows = rowsOf(cell("a", [9], { usd: 2 }), cell("b", [8], { tokens: null }), null);
    expect(costDots(rows, 0, "usd")).toMatchObject({ dots: [{ setup: "a", x: 2 }], missing: 1 });
    expect(costDots(rows, 0, "tokens").missing).toBe(1);
    expect(costDots(rows, 0, "time").missing).toBe(0);
  });
  it.each([[[1200]], [[1200, 1200, 1200]], [[3]], [[200_000]], [[60, 40_000]]])(
    "has a usable axis for %j seconds",
    (values) => {
      const { lo, hi, ticks } = logAxis(values, "time");
      expect(lo).toBeLessThan(Math.min(...values));
      expect(hi).toBeGreaterThan(Math.max(...values));
      expect(ticks.length).toBeGreaterThan(0);
    },
  );
  it("writes its ticks and figures in words", () => {
    expect([30, 600, 7200].map((v) => tickText(v, "time"))).toEqual(["30 s", "10 min", "2 h"]);
    expect([20_000, 2e5, 2e7].map((v) => tickText(v, "tokens"))).toEqual(["20K", "0.2M", "20M"]);
    expect([0.005, 0.1, 20].map((v) => tickText(v, "usd"))).toEqual(["$0.005", "$0.10", "$20"]);
    expect([45, 1380, 7500, 7200].map(fmtTime)).toEqual(["45 s", "23 min", "2 h 5 min", "2 h"]);
    expect([200_000, 15_810_000, 900].map(fmtMillions)).toEqual(["0.2M", "15.8M", "< 0.1M"]);
  });
});
