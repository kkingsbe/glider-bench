import { describe, expect, it } from "vitest";
import {
  fieldGeometry,
  fieldReach,
  landingSpot,
  markedSetup,
  markPoint,
  moreText,
  RULER,
  standings,
} from "./field";
import { cell, column, edition } from "./fixtures/sample";
import { tableModel } from "./table";
import type { Cell, CompareResponse, Landing } from "./types";
import { readView } from "./view";

const landing = (y_m: number, x_m = 20): Landing => ({ seed: 1, x_m, y_m, broke: false });

/** A one-run cell whose flights landed this far to the side. */
const sides = (setup: string, ys: number[]): Cell =>
  cell(setup, [20], {}, { landings: ys.map((y) => landing(y)) });

const response = (...columns: ReturnType<typeof column>[]): CompareResponse => ({
  benchmark_version: 4,
  generated_at: 0,
  editions: [edition("4", columns, { current: true })],
});

const table = (q: string, data: CompareResponse) =>
  tableModel(data, readView(new URLSearchParams(q), data));

describe("how far the field reaches", () => {
  const reach = (ys: number[]) =>
    fieldReach(table("", response(column("open", [sides("ant", ys)]))).rows);

  it("is 4 m when everything lands near the centre line", () => {
    expect(reach([0.2, -0.1, 0.05])).toBe(4);
    expect(reach([])).toBe(4);
  });
  it("covers 95% of the landings on either side, on a whole metre", () => {
    const most = Array.from({ length: 19 }, () => 1);
    expect(reach([...most, -12])).toBe(4);
    expect(reach([...most, -8.2, 8.2])).toBe(9);
  });
  it("stops at 13 m", () => {
    expect(reach([18, -18, 18])).toBe(13);
  });
  it("is the same whichever class is chosen", () => {
    const data = response(
      column("open", [sides("ant", [1, 2])]),
      column("chuck", [sides("bee", [9, -9])]),
    );
    expect(fieldReach(table("class=open", data).rows)).toBe(9);
    expect(fieldReach(table("class=chuck", data).rows)).toBe(9);
  });
  it("follows the table on show, not the other modes", () => {
    const data = response(
      column("open", [sides("ant", [1])]),
      column("open", [sides("ant", [11])], { mode: "one_shot" }),
    );
    expect(fieldReach(table("", data).rows)).toBe(4);
    expect(fieldReach(table("mode=one_shot", data).rows)).toBe(11);
  });
});

/** Open has bee ahead of ant, and cat without a valid design; Chuck has ant and dog. */
const two = response(
  column("open", [cell("cat", [null]), cell("ant", [22]), cell("bee", [31])]),
  column("chuck", [cell("ant", [25]), cell("dog", [12])]),
);

describe("the standings", () => {
  const rows = table("", two).rows;

  it("list the class's models best first, one without a valid design without a number", () => {
    expect(standings(rows, 0, 8)).toEqual({
      shown: [
        { setup: "bee", name: "bee", score: 31 },
        { setup: "ant", name: "ant", score: 22 },
        { setup: "cat", name: "cat", score: null },
      ],
      more: 0,
    });
  });
  it("orders a class the rows aren't sorted by", () => {
    expect(standings(rows, 1, 8).shown.map((x) => x.setup)).toEqual(["ant", "dog"]);
  });
  it("cuts off at the limit and counts the rest", () => {
    const got = standings(rows, 0, 2);
    expect(got.shown.map((x) => x.setup)).toEqual(["bee", "ant"]);
    expect(got.more).toBe(1);
    expect(moreText(3)).toBe("and 3 more");
    expect(moreText(0)).toBe("");
  });
});

describe("the marked model", () => {
  const rows = table("", two).rows;
  const marked = (col: number, pointed: string | null, kept: string | null) =>
    markedSetup(rows, col, pointed, kept);

  it("is the one pointed at, else the one kept, else the leader", () => {
    expect(marked(0, "ant", "cat")).toBe("ant");
    expect(marked(0, null, "cat")).toBe("cat");
    expect(marked(0, null, null)).toBe("bee");
  });
  it("gives way to the leader while the class lacks the kept one, and comes back with it", () => {
    expect(marked(0, null, "ant")).toBe("ant");
    expect(marked(0, null, "dog")).toBe("bee");
    expect(marked(1, null, "dog")).toBe("dog");
  });
  it("is never one the class doesn't have", () => {
    expect(marked(0, "dog", "ant")).toBe("ant");
    expect(marked(0, "eel", null)).toBe("bee");
  });
  it("is nobody when nothing scored and nothing is chosen", () => {
    const none = table("", response(column("open", [cell("cat", [null])]))).rows;
    expect(markedSetup(none, 0, null, null)).toBeNull();
    expect(markedSetup(none, 0, "cat", null)).toBe("cat");
  });
});

const geo = (more: Partial<Parameters<typeof fieldGeometry>[0]> = {}) =>
  fieldGeometry({
    width: 1264,
    windowHeight: 800,
    top: 100,
    end: 50,
    reach: 6,
    standings: 120,
    phone: false,
    ...more,
  });

describe("the field's measure", () => {
  it("has one length per metre in both directions, the thrower left and left of it up", () => {
    const g = geo();
    expect(g.px).toBe(24);
    expect(g.x(0)).toBe(32);
    expect(g.x(50)).toBe(1232);
    expect(g.x(10) - g.x(0)).toBe(g.y(0) - g.y(10));
    expect(g.y(0)).toBe(g.height / 2);
  });
  it("is as high as the reach asks, within the window's share and the standings", () => {
    expect(geo({ reach: 7 }).height).toBe(360);
    expect(geo({ reach: 4 }).height).toBe(300);
    expect(geo({ reach: 13 }).height).toBe(0.62 * 800 - RULER);
    expect(geo({ reach: 4, standings: 200 }).height).toBe(416);
  });
  it("keeps the ruler in the window", () => {
    expect(geo({ reach: 13, top: 400 }).height).toBe(800 - 400 - 8 - RULER);
  });
  it("is a strip of 130 px on a phone, at the same equal scale", () => {
    const g = geo({ width: 390, phone: true });
    expect(g.height).toBe(130);
    expect(g.px).toBeCloseTo(7.2);
    expect(g.x(0)).toBe(14);
  });
});

describe("where a landing stands", () => {
  const g = geo({ reach: 7 });
  const spot = (x_m: number, y_m: number) => landingSpot(g, { x_m, y_m });

  it("is a dot where it came down", () => {
    expect(spot(20, 3)).toEqual({ x: g.x(20), y: g.y(3), arrow: null });
    expect(spot(-0.5, 0)).toMatchObject({ x: 20, arrow: null });
  });
  it("is an arrowhead on the edge it went past, at its distance", () => {
    expect(spot(20, 9)).toEqual({ x: g.x(20), y: 1, arrow: "up" });
    expect(spot(20, -9)).toEqual({ x: g.x(20), y: g.height - 1, arrow: "down" });
    expect(spot(51, 3)).toEqual({ x: g.width - 2, y: g.y(3), arrow: "right" });
    expect(spot(-3, 0)).toEqual({ x: 2, y: g.y(0), arrow: "left" });
  });
  it("stays inside the corner when it is past both edges", () => {
    expect(spot(60, 20)).toEqual({ x: g.width - 2, y: 6, arrow: "right" });
  });
  it("counts as standing on the edge when off the field", () => {
    expect(markPoint(g, { x_m: 100, y_m: -30 })).toEqual([g.width - 6, g.height - 6]);
  });
});
