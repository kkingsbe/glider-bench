import { describe, expect, it } from "vitest";
import type { SeedResult } from "../types";
import { ruleGeometry } from "./ruleGeometry";

const seed = (x: number, brk = false): SeedResult => ({
  name: "s",
  regime: "calm",
  x_land_m: x,
  y_land_m: 0,
  flight_time_s: 1,
  peak_stress_ratio: 0.5,
  structural_failure: brk,
});

describe("ruleGeometry", () => {
  it("runs 0..50 m at least, in 5 m blocks labelled every 10 m", () => {
    const g = ruleGeometry([seed(12), seed(30)]);
    expect([g.min, g.max]).toEqual([0, 50]);
    expect(g.blocks).toHaveLength(10);
    expect(g.labels).toEqual([0, 10, 20, 30, 40, 50]);
  });
  it("grows to take the farthest landing, score or reference, rounded up to 5 m", () => {
    expect(ruleGeometry([seed(52)]).max).toBe(55);
    expect(ruleGeometry([seed(5)], { score: 61 }).max).toBe(65);
    expect(ruleGeometry([seed(5)], { reference: 70.2 }).max).toBe(75);
  });
  it("starts below 0 for a backwards landing", () => {
    const g = ruleGeometry([seed(-3), seed(20)]);
    expect(g.min).toBe(-5);
    expect(g.labels[0]).toBe(0);
  });
  it("is shorter in the compact variant", () => {
    const a = ruleGeometry([seed(1)]);
    const c = ruleGeometry([seed(1)], { compact: true, height: 44 });
    expect(c.base).toBeLessThan(a.base);
    expect(c.tickH).toBeLessThan(a.tickH);
  });
  it("describes itself, with the break rate when there is one", () => {
    expect(ruleGeometry([seed(12)]).label).toBe("Held-out landings from 0 to 50 metres");
    expect(ruleGeometry([seed(12), seed(3, true), seed(4), seed(5)]).label).toBe(
      "Held-out landings from 0 to 50 metres. Break rate 25%",
    );
  });
});
