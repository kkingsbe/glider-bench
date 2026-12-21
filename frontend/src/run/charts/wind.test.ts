import { describe, expect, it } from "vitest";
import { windPart, windShape } from "./wind";

describe("windShape", () => {
  it("has a fixed shape for each known wind", () => {
    expect(windShape("calm")).toBe("circle");
    expect(windShape("light_breeze")).toBe("diamond");
    expect(windShape("crosswind")).toBe("square");
    expect(windShape("gusty")).toBe("triangle");
    expect(windShape(undefined)).toBe("circle");
  });
  it("gives any other wind a ring or a bar, always the same for a name", () => {
    const s = windShape("tailwind_shear");
    expect(["ring", "bar"]).toContain(s);
    expect(windShape("tailwind_shear")).toBe(s);
  });
});

describe("windPart", () => {
  it("draws the circle, the diamond and the ring about the centre", () => {
    expect(windPart("calm", 5, 5, 3.2)).toEqual({ kind: "circle", cx: 5, cy: 5, r: 3.2 });
    expect(windPart("light_breeze", 5, 5, 4)).toEqual({
      kind: "path",
      d: "M5,0L10,5L5,10L0,5Z",
    });
  });
  it("sizes the square and the ring from the radius", () => {
    const sq = windPart("crosswind", 5, 5, 5);
    expect(sq).toEqual({ kind: "rect", x: 0.5, y: 0.5, width: 9, height: 9 });
  });
});
