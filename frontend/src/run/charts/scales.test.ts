import { describe, expect, it } from "vitest";
import { nearestFrame, niceStep, paddedRange, stepForPx, ticksIn } from "./scales";

describe("niceStep", () => {
  it("picks a 1-2-5 step for about the target count", () => {
    expect(niceStep(10, 5)).toBe(2);
    expect(niceStep(100, 5)).toBe(20);
    expect(niceStep(7, 5)).toBe(1);
    expect(niceStep(0.9, 3)).toBe(0.2);
  });
});

describe("stepForPx", () => {
  it("keeps the nice step where the ticks already clear the minimum", () => {
    expect(stepForPx(10, 5, 500, 14)).toBe(niceStep(10, 5));
  });
  it("coarsens until ticks are at least minPx apart", () => {
    const s = stepForPx(10, 5, 60, 28); // 2 m = 12 px: too tight
    expect((s * 60) / 10).toBeGreaterThanOrEqual(28);
    expect(s).toBe(5);
  });
  it("never refines", () => {
    for (const px of [30, 80, 200, 900]) {
      expect(stepForPx(37, 4, px, 20)).toBeGreaterThanOrEqual(niceStep(37, 4));
    }
  });
});

describe("ticksIn", () => {
  it("lists the multiples of the step inside the range", () => {
    expect(ticksIn(-0.3, 1.1, 0.5)).toEqual([0, 0.5, 1]);
    expect(ticksIn(0, 10, 5)).toEqual([0, 5, 10]);
  });
  it("is empty when no multiple falls inside", () => {
    expect(ticksIn(1, 4, 10)).toEqual([]);
  });
});

describe("paddedRange", () => {
  it("pads 6% each side", () => {
    const [lo, hi] = paddedRange([0, 10]);
    expect(lo).toBeCloseTo(-0.6);
    expect(hi).toBeCloseTo(10.6);
  });
  it("ignores values that are not finite", () => {
    const [lo, hi] = paddedRange([null, 2, NaN, 4, Infinity, undefined]);
    expect(lo).toBeCloseTo(1.88);
    expect(hi).toBeCloseTo(4.12);
  });
  it("widens a flat series and defaults an empty one", () => {
    const [lo, hi] = paddedRange([3, 3]);
    expect(hi - lo).toBeGreaterThan(1);
    expect(paddedRange([null, NaN])).toEqual(paddedRange([]));
    expect(paddedRange([])[0]).toBeLessThan(0);
  });
});

describe("nearestFrame", () => {
  const times = [0, 0.1, 0.2, 0.5, 1];
  it("finds the nearest time", () => {
    expect(nearestFrame(times, 0.04)).toBe(0);
    expect(nearestFrame(times, 0.16)).toBe(2);
    expect(nearestFrame(times, 0.4)).toBe(3);
    expect(nearestFrame(times, 0.9)).toBe(4);
  });
  it("clamps outside the flight", () => {
    expect(nearestFrame(times, -3)).toBe(0);
    expect(nearestFrame(times, 9)).toBe(4);
  });
  it("copes with no frames", () => {
    expect(nearestFrame([], 1)).toBe(0);
  });
});
