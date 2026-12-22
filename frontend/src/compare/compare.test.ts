import { describe, expect, it } from "vitest";
import { spreadLabels } from "./runs";
import { logTicks } from "./scale";

describe("chart helpers", () => {
  it("chooses readable log ticks", () => {
    const t = logTicks(0.05, 0.9);
    expect(t.length).toBeGreaterThanOrEqual(2);
    expect(t.length).toBeLessThanOrEqual(7);
    expect(logTicks(1, 100000).length).toBeLessThanOrEqual(7);
    expect(logTicks(0, 5)).toEqual([]);
  });
  it("spreads labels apart without reordering", () => {
    const out = spreadLabels([20, 20.5, 21, 40], 4, 0, 50);
    for (let i = 1; i < out.length; i++)
      expect(out[i]! - out[i - 1]!).toBeGreaterThanOrEqual(4 - 1e-6);
    expect(out[3]).toBeCloseTo(40, 5);
    expect(spreadLabels([], 4, 0, 50)).toEqual([]);
  });
});
