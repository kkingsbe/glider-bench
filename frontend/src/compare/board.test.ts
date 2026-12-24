import { describe, expect, it } from "vitest";
import { timeFits } from "./board";

describe("time and tokens", () => {
  it("are shown while the plate stays 400 px wide beside them", () => {
    // Three classes: 250 + 3 x 118 + 138 before the plate.
    expect(timeFits(1142, 3, false)).toBe(true);
    expect(timeFits(1141, 3, false)).toBe(false);
  });
  it("fit five classes at 1280 px, less a wide scrollbar, but not at 1000 px", () => {
    expect(timeFits(1232 - 17, 5, false)).toBe(true);
    expect(timeFits(952, 5, true)).toBe(false);
  });
});
