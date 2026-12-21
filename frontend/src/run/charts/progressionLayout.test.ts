import { describe, expect, it } from "vitest";
import type { Flight } from "../types";
import {
  arrowTarget,
  flightTitle,
  layoutProgression,
  nudgeLabels,
  tabStop,
  type ProgressionInput,
} from "./progressionLayout";

const fl = (index: number, x: number, wind = "calm", brk = false): Flight => ({
  index,
  wind,
  x_land_m: x,
  structural_failure: brk,
});
const base: ProgressionInput = {
  flights: [fl(1, 12), fl(2, 20, "gusty"), fl(3, 5, "calm", true)],
  score: 24.5,
  reference: 29.33,
  referenceName: "classic_balsa",
  budget: 8,
};

describe("layoutProgression: gutter or key", () => {
  it("names the lines in a right-hand gutter when the plot stays at least 520px wide", () => {
    const L = layoutProgression(base, 1440, 300);
    expect(L.gutter).toBe(true);
    expect(L.keyEntries).toEqual([]);
    expect(L.pw).toBeGreaterThanOrEqual(520);
    // highest first: the reference (29.33) above the held-out mean (24.5)
    expect(L.lines.map((l) => l.kind)).toEqual(["ref", "mean"]);
    expect(L.lines[0]?.b).toBe("reference 29.33 m");
  });
  it("moves the names to the legend row below that width, with a 22px right margin", () => {
    const L = layoutProgression(base, 640, 300);
    expect(L.gutter).toBe(false);
    expect(L.pad.r).toBe(22);
    expect(L.keyEntries.map((e) => e.text)).toEqual([
      "classic_balsa 29.33 m",
      "held-out mean 24.50 m",
    ]);
  });
  it("gives the reference its short name when the wind legend would touch the key", () => {
    const L = layoutProgression(base, 560, 300);
    expect(L.keyEntries[0]?.text).toBe("ref 29.33 m");
    expect(L.wrapWind).toBe(false);
  });
  it("puts the wind legend on a second row when even the short key does not fit", () => {
    const L = layoutProgression(base, 440, 300);
    expect(L.wrapWind).toBe(true);
    expect(L.pad.t).toBe(46);
    expect(L.windY).toBe(28);
    expect(L.keyEntries[0]?.text).toBe("classic_balsa 29.33 m");
  });
  it("has no key and no gutter without a reference or a score", () => {
    const L = layoutProgression({ ...base, reference: null, score: null }, 700, 300);
    expect(L.lines).toEqual([]);
    expect(L.gutter).toBe(false);
    expect(L.keyEntries).toEqual([]);
  });
});

describe("layoutProgression: scale and slots", () => {
  it("never draws smaller than 240 x 150", () => {
    const L = layoutProgression(base, 100, 40);
    expect([L.w, L.h]).toEqual([240, 150]);
  });
  it("fits the reference and the score in the metre rule, from 0", () => {
    const L = layoutProgression(base, 900, 300);
    expect(L.yMin).toBe(0);
    expect(L.yMax).toBeGreaterThanOrEqual(29.33 * 1.04);
    expect(L.ticks[0]).toBe(0);
    expect(L.ticks.at(-1)).toBe(L.yMax);
    expect(L.step).toBeGreaterThan(0);
  });
  it("reserves a slot for every unflown flight of the budget", () => {
    const L = layoutProgression(base, 900, 300);
    expect(L.slots).toBe(8);
    expect(L.every).toBe(1);
    expect(Math.abs(L.sx(0) - (L.pad.l + L.slot / 2))).toBeLessThanOrEqual(0.5);
    expect(Number.isInteger(L.sx(3))).toBe(true);
  });
  it("numbers every other slot past 22", () => {
    expect(layoutProgression({ ...base, budget: 30 }, 900, 300).every).toBe(2);
  });
  it("keeps all flights when they outnumber the budget", () => {
    expect(layoutProgression({ ...base, budget: 2 }, 900, 300).slots).toBe(3);
  });
  it("maps pixel rows back to metres", () => {
    const L = layoutProgression(base, 900, 300);
    expect(L.yAt(L.pad.t)).toBeCloseTo(L.yMax);
    expect(L.yAt(L.pad.t + L.ph)).toBeCloseTo(L.yMin);
  });
});

describe("nudgeLabels", () => {
  it("leaves labels that are a block apart", () => {
    expect(nudgeLabels([40, 100], 20, 200)).toEqual([40, 100]);
  });
  it("pushes close labels apart around their midpoint", () => {
    expect(nudgeLabels([100, 110], 20, 200)).toEqual([89, 121]);
  });
  it("keeps them inside the plot", () => {
    expect(nudgeLabels([22, 24], 20, 200)).toEqual([20, 52]);
    expect(nudgeLabels([198, 199], 20, 200)).toEqual([168, 200]);
  });
  it("clamps a single label", () => {
    expect(nudgeLabels([5], 20, 200)).toEqual([20]);
  });
});

describe("tabStop", () => {
  const fs = [fl(1, 1), fl(2, 2), fl(3, 3)];
  it("is the arrow-chosen flight, else the selected one, else the first", () => {
    expect(tabStop(fs, 3, 2)).toBe(3);
    expect(tabStop(fs, null, 2)).toBe(2);
    expect(tabStop(fs, 9, 8)).toBe(1);
    expect(tabStop([], null, null)).toBeNull();
  });
});

describe("arrowTarget", () => {
  it("steps, jumps, and stays in range", () => {
    expect(arrowTarget("ArrowRight", 1, 4)).toBe(2);
    expect(arrowTarget("ArrowLeft", 0, 4)).toBe(0);
    expect(arrowTarget("ArrowRight", 3, 4)).toBe(3);
    expect(arrowTarget("Home", 2, 4)).toBe(0);
    expect(arrowTarget("End", 0, 4)).toBe(3);
    expect(arrowTarget("a", 0, 4)).toBeNull();
  });
});

describe("flightTitle", () => {
  it("names the flight, its wind and where it landed", () => {
    expect(flightTitle(fl(4, 12.345, "light_breeze"))).toBe(
      "Test flight 4, light breeze: landed 12.35 m",
    );
  });
  it("adds the break and its component", () => {
    expect(flightTitle({ ...fl(2, 3, "gusty", true), break_component: "wing_root" })).toBe(
      "Test flight 2, gusty: landed 3.00 m, break at wing_root",
    );
    expect(flightTitle(fl(2, 3, "gusty", true))).toBe("Test flight 2, gusty: landed 3.00 m, break");
  });
});
