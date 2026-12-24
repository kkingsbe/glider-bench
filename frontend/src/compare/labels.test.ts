import { describe, expect, it } from "vitest";
import {
  dotSpots,
  freeSpot,
  lineSpots,
  placeNames,
  spread,
  square,
  wrapText,
  type Box,
  type Point,
} from "./labels";

const width = (s: string) => s.length * 10;
const frame: Box = { x0: 50, y0: 20, x1: 450, y1: 350 };
const clear = (a: Box, b: Box) => a.x1 <= b.x0 || b.x1 <= a.x0 || a.y1 <= b.y0 || b.y1 <= a.y0;

describe("names in a chart", () => {
  it("wrap after a hyphen and are cut when two lines aren't enough", () => {
    expect(wrapText("short", 100, width)).toEqual(["short"]);
    expect(wrapText("Ornith-1.5-35B-A3B", 120, width)).toEqual(["Ornith-1.5-", "35B-A3B"]);
    expect(wrapText("one two three four five", 80, width)).toEqual(["one two", "three f…"]);
    expect(wrapText("abcdefghijkl", 50, width)).toEqual(["abcd…"]);
  });
  it("move apart, keep their order and stay inside", () => {
    const ys = spread(
      [
        { y: 100, h: 20 },
        { y: 102, h: 20 },
        { y: 101, h: 20 },
        { y: 345, h: 30 },
      ],
      0,
      350,
    );
    expect(ys[2]! - ys[0]!).toBeGreaterThanOrEqual(20 - 1e-6);
    expect(ys[1]! - ys[2]!).toBeGreaterThanOrEqual(20 - 1e-6);
    expect(ys[3]).toBe(335);
  });
  it("of a line keep clear of a point on that line, wherever it is", () => {
    for (let x = 50; x <= 450; x += 10) {
      const point = { x0: x - 7, x1: x + 7, y0: 193, y1: 207 };
      const spot = freeSpot(lineSpots(200, 100, 14, frame), [point], frame);
      expect(clear(spot, point)).toBe(true);
    }
  });
  it("of a point stand on its other side when there is no room", () => {
    expect(freeSpot(dotSpots(100, 200, 80, 14), [], frame).x0).toBe(109);
    expect(freeSpot(dotSpots(440, 200, 80, 14), [], frame).x1).toBe(431);
  });
});

describe("the names of a chart's points", () => {
  const point = (setup: string, cx: number, y: number, front = false): Point => ({
    setup,
    name: setup.repeat(8),
    cx,
    cy: 200,
    y,
    front,
  });
  const place = (points: Point[], marked: string | null = null, area: Box = frame) =>
    placeNames(points, {
      width,
      max: 200,
      hard: points.map((p) => square(p.cx, p.cy, 6)),
      words: [],
      lines: [],
      soft: [],
      frame: area,
      marked,
    });
  /** Nothing of one within 8 px of the other on the same height. */
  const apart = (a: Box, b: Box) =>
    a.y1 <= b.y0 || b.y1 <= a.y0 || a.x1 + 8 <= b.x0 || b.x1 + 8 <= a.x0;
  // Two points with room for one line of text between them, and none outside them.
  const tight: Box = { x0: 125, y0: 193, x1: 390, y1: 207 };

  it("go to the models on the line before the others", () => {
    const names = place([point("g", 200, 30), point("f", 320, 20, true)], null, tight);
    expect(names.get("f")!.shown).toBe(true);
    expect(names.get("g")!.shown).toBe(false);
  });
  it("never cover one another", () => {
    const names = [...place([point("a", 200, 9, true), point("b", 215, 8, true)]).values()];
    const [a, b] = names.filter((n) => n.shown).map((n) => n.spot);
    expect(clear(a!, b!)).toBe(true);
  });
  it("always include the marked model, before the other grey ones", () => {
    const names = place([point("g", 200, 30), point("h", 320, 20)], "h", tight);
    expect(names.get("h")!.shown).toBe(true);
    expect(names.get("g")!.shown).toBe(false);
  });
  it("on the line and marked always show, apart, however little room there is beside them", () => {
    const points = [point("a", 200, 9, true), point("b", 204, 8, true), point("c", 208, 7)];
    const names = place(points, "c");
    const shown = [...names.values()].filter((n) => n.shown).map((n) => n.spot);
    expect(shown).toHaveLength(3);
    shown.forEach((a, i) => {
      for (const b of shown.slice(i + 1)) expect(apart(a, b)).toBe(true);
    });
  });
  it("stand 8 px apart on the same height", () => {
    // 7 px would be left between the two names beside these points, outward or inward.
    const points = [point("a", 200, 9, true), point("b", 305, 8, true)];
    const [a, b] = [...place(points).values()].map((n) => n.spot);
    expect(apart(a!, b!)).toBe(true);
  });
  it("of grey models cover no line, and are left out with no free place", () => {
    const over = { x0: 0, x1: 500, y0: 199, y1: 201 };
    const at = [point("g", 200, 30)];
    const o = { width, max: 200, hard: [], words: [], soft: [], frame, marked: null };
    const free = placeNames(at, { ...o, lines: [over] }).get("g")!;
    expect(free.shown).toBe(true);
    expect(clear(free.spot, over)).toBe(true);
    const all = placeNames(at, { ...o, lines: [frame] }).get("g")!;
    expect(all.shown).toBe(false);
  });
});

describe("a name with a setting", () => {
  it("breaks before a part of it rather than inside one", () => {
    expect(wrapText("Qwen4 · 48K ctx · kv q8_0", 190, width)).toEqual([
      "Qwen4 · 48K ctx",
      "kv q8_0",
    ]);
    expect(wrapText("Qwen4-35B · kv q8_0", 100, width)).toEqual(["Qwen4-35B", "kv q8_0"]);
  });
});
