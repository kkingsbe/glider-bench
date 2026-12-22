import { describe, expect, it } from "vitest";
import { cell } from "./fixtures/sample";
import { bestRun, craft, figure, plateScale, rowScale, type Drawing } from "./outline";
import type { TableRow } from "./table";
import type { Cell, Glider } from "./types";

/** A wing across the nose and a boom behind it. */
const glider = (span: number, length: number): Drawing => ({
  span_m: span,
  length_m: length,
  shapes: [
    {
      kind: "surface",
      points: [
        [-span / 2, 0],
        [span / 2, 0],
        [span / 2, -0.1],
        [-span / 2, -0.1],
      ],
    },
    {
      kind: "member",
      points: [
        [0, 0],
        [0, -length],
      ],
    },
  ],
});
const none: Glider = { missing: "This design can't be built, so there is no drawing." };
const row = (setup: string, c: Cell | null): TableRow => ({
  setup,
  name: setup,
  model: setup,
  settings: [],
  cells: [c],
});

describe("an opened row", () => {
  it("has one scale, set by its largest glider", () => {
    const g = { a: glider(3, 1), b: glider(0.5, 0.4) };
    expect(rowScale(["a", "b"], g)).toBeCloseTo(50);
    expect(figure(g.a, 50).width).toBe(152);
    expect(figure(g.b, 50).width).toBe(27);
    expect(rowScale(["a"], { a: glider(1, 2) })).toBeCloseTo(60); // the length decides
  });
  it("lays out without any drawing", () => {
    expect(rowScale(["a", "b"], { a: none })).toBe(0);
    expect(rowScale([], {})).toBe(0);
  });
  it("draws the nose at the top", () => {
    const { paths, height } = figure(glider(1, 2), 60);
    expect(height).toBe(122);
    expect(paths.map((p) => p.kind)).toEqual(["member", "surface"]);
    expect(paths[0]!.d).toBe("M31.0 1.0L31.0 121.0Z");
  });
});

describe("the plate", () => {
  const rows = [
    row("a", cell("a", [30, 20])),
    row("b", cell("b", [10])),
    row("bad", cell("bad", [null])),
    row("none", null),
  ];
  it("shows the best run with a valid design", () => {
    expect(rows.map((r) => bestRun(r.cells[0]))).toEqual(["a_1", "b_1", null, null]);
  });
  it("has one scale, set by the largest best-run glider", () => {
    const g = { a_1: glider(1, 0.5), a_2: glider(9, 9), b_1: glider(1, 2), bad_1: glider(9, 9) };
    expect(plateScale(rows, 0, g)).toBeCloseTo(22);
    expect(plateScale(rows, 0, { a_1: glider(0.1, 0.1) })).toBe(60);
    expect(plateScale(rows, 0, { a_1: none })).toBe(0);
  });
  it("points the nose to the right, its middle over the score", () => {
    expect(craft(glider(1, 2), 10)[0]!.d).toBe("M10.0 0.0L-10.0 0.0Z");
  });
});
