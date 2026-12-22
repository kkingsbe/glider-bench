import { describe, expect, it } from "vitest";
import { dotSpots, freeSpot, lineSpots, spread, wrapText, type Box } from "./labels";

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
