import { describe, expect, it } from "vitest";
import { edges, isDense, makeCueNeed, placeChip, type StripMetrics } from "./strip";

// 20 chips of 40px with a 4px gap, in a 200px list; a cue is 20px (one digit) or 28px (two).
const cueNeed = makeCueNeed(20, 28);
const chips = Array.from({ length: 20 }, (_, i) => ({ l: i * 44, r: i * 44 + 40 }));
const m: StripMetrics = { chips, w: 200 };
const total = chips[19]!.r;
const max = total - 200 + 2;

describe("makeCueNeed", () => {
  it("grows by a digit's width for each digit", () => {
    expect(cueNeed(3)).toBe(20);
    expect(cueNeed(12)).toBe(28);
    expect(cueNeed(100)).toBe(36);
  });
});

describe("edges", () => {
  it("has no cue at either end when the chips fit", () => {
    const e = edges({ chips: chips.slice(0, 4), w: 200 }, 0, cueNeed);
    expect(e).toMatchObject({ L: 0, R: 0, lo: 0, hi: 200 });
  });
  it("covers the chips past the end with a cell that counts them", () => {
    const e = edges(m, 0, cueNeed);
    expect(e.L).toBe(0);
    expect(e.R).toBeGreaterThan(0);
    expect(e.hi).toBeLessThan(200);
    // every chip that is not counted lies whole inside [lo, hi]
    const visible = chips.filter((c) => c.l >= e.lo - 0.05 && c.r <= e.hi + 0.05).length;
    expect(visible + e.R).toBe(20);
  });
  it("counts both sides in the middle of the list", () => {
    const e = edges(m, 300, cueNeed);
    expect(e.L).toBeGreaterThan(0);
    expect(e.R).toBeGreaterThan(0);
    expect(e.wl).toBeGreaterThanOrEqual(cueNeed(e.L));
    expect(e.L + e.R + chips.filter((c) => c.l >= e.lo - 0.05 && c.r <= e.hi + 0.05).length).toBe(
      20,
    );
  });
  it("shows no start cue within a pixel of the start", () => {
    expect(edges(m, 1, cueNeed).L).toBe(0);
  });
});

describe("placeChip", () => {
  it("scrolls back to the start when everything fits", () => {
    const few: StripMetrics = { chips: chips.slice(0, 4), w: 200 };
    expect(placeChip({ m: few, cueNeed, chip: chips[3]!, scroll: 17, max: 0, force: false })).toBe(
      0,
    );
    expect(
      placeChip({ m: few, cueNeed, chip: chips[3]!, scroll: 0, max: 0, force: false }),
    ).toBeNull();
  });
  it("leaves a chip that is already whole", () => {
    expect(placeChip({ m, cueNeed, chip: chips[1]!, scroll: 0, max, force: false })).toBeNull();
  });
  it("brings a hidden chip fully into view, clear of the cues", () => {
    const target = placeChip({ m, cueNeed, chip: chips[12]!, scroll: 0, max, force: false });
    expect(target).not.toBeNull();
    const e = edges(m, target!, cueNeed);
    expect(chips[12]!.l).toBeGreaterThanOrEqual(e.lo - 0.05);
    expect(chips[12]!.r).toBeLessThanOrEqual(e.hi + 0.05);
  });
  it("brings the last chip flush to the end", () => {
    const target = placeChip({ m, cueNeed, chip: chips[19]!, scroll: 0, max, force: false })!;
    expect(target).toBeLessThanOrEqual(max);
    const e = edges(m, target, cueNeed);
    expect(chips[19]!.r).toBeLessThanOrEqual(e.hi + 0.05);
  });
  it("re-centres when forced", () => {
    const t = placeChip({ m, cueNeed, chip: chips[1]!, scroll: 0, max, force: true });
    expect(t).not.toBeNull();
  });
});

describe("isDense", () => {
  it("goes dense only when the full-size chips overflow by more than a pixel", () => {
    expect(isDense(201, 200)).toBe(false);
    expect(isDense(202, 200)).toBe(true);
  });
});
