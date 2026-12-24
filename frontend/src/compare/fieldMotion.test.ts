import { describe, expect, it } from "vitest";
import { DURATION, entrance, lateLength, REST } from "./fieldMotion";

describe("flights that arrive late", () => {
  it("end with the movement when there is time, and else take 300 ms", () => {
    expect(lateLength(130)).toBe(DURATION - 130);
    expect(lateLength(600)).toBe(300);
    expect(lateLength(Infinity)).toBe(300);
  });
});

describe("how the marked flights come in", () => {
  it("keeps the landings on show when only the model changes", () => {
    expect(entrance(true, false, true)).toEqual({ rest: REST, dotsGrow: false, awaited: false });
  });
  it("brings them out with the flights in a new view", () => {
    expect(entrance(false, false, true)).toEqual({ rest: 0, dotsGrow: true, awaited: false });
  });
  it("shows them at once while the flights are still to come", () => {
    expect(entrance(false, true, false)).toEqual({ rest: 0, dotsGrow: false, awaited: true });
  });
});
