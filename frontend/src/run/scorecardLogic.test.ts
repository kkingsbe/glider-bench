import { describe, expect, it } from "vitest";
import {
  breakName,
  clampFrac,
  noHeldOutWords,
  noScoreWords,
  parseFrac,
  replayLink,
  ruleHeight,
  scoreWords,
  viewHeight,
} from "./scorecardLogic";

describe("replayLink", () => {
  it("keeps the rank and count whole and puts the seed name after", () => {
    expect(replayLink({ name: "best_20_gusty_seed.html", url: "/x" })).toMatchObject({
      key: "best 20",
      rest: "gusty seed",
      full: "best 20 gusty seed",
    });
    expect(replayLink({ name: "median_16.html", url: "/x" })).toMatchObject({
      key: "median 16",
      rest: null,
    });
  });
  it("has no key for a name that does not match", () => {
    expect(replayLink({ name: "other.html", url: "/x" })).toMatchObject({
      key: null,
      full: "other",
    });
  });
});

describe("breakName", () => {
  it("reads a component path", () => {
    expect(breakName("surface:wing:left")).toBe("wing left");
    expect(breakName("fuselage")).toBe("fuselage");
  });
});

describe("noScoreWords", () => {
  it("explains a run that ended without a score", () => {
    expect(noScoreWords("stopped")).toMatch(/was stopped before/);
    expect(noScoreWords("failed")).toMatch(/failed before/);
    expect(noScoreWords("interrupted")).toMatch(/was interrupted before/);
  });
  it("promises one to a run that is still going", () => {
    expect(noScoreWords("running")).toMatch(/appears here by itself/);
  });
});

describe("noHeldOutWords", () => {
  it("says why there are none", () => {
    expect(noHeldOutWords("running", null)).toMatch(/appears here as it lands/);
    expect(noHeldOutWords("stopped", null)).toMatch(/ended before/);
    expect(noHeldOutWords("completed", { valid: false })).toMatch(/not valid/);
  });
});

describe("scoreWords", () => {
  it("speaks only for a valid score", () => {
    const fmt = (n: number) => n.toFixed(2);
    expect(scoreWords({ valid: true, primary_score_m: 3.456 }, fmt)).toBe("Primary score 3.46 m.");
    expect(scoreWords({ valid: false, primary_score_m: 3 }, fmt)).toBe("");
    expect(scoreWords(null, fmt)).toBe("");
  });
});

describe("ruleHeight", () => {
  it("is shorter in a narrow panel", () => {
    expect(ruleHeight(639)).toEqual({ height: 44, compact: true });
    expect(ruleHeight(640)).toEqual({ height: 54, compact: false });
  });
});

describe("splitter", () => {
  it("uses a saved fraction only when it is in range", () => {
    expect(parseFrac("0.5")).toBe(0.5);
    expect(parseFrac("0.95")).toBe(0.64);
    expect(parseFrac("nope")).toBe(0.64);
    expect(parseFrac(null)).toBe(0.64);
  });
  it("clamps a drag", () => {
    expect(clampFrac(0.05)).toBe(0.2);
    expect(clampFrac(2)).toBe(0.9);
  });
  it("never starves the view or the dock", () => {
    expect(viewHeight(0.64, 800)).toBe(512);
    expect(viewHeight(0.2, 800)).toBe(220);
    expect(viewHeight(0.9, 800)).toBe(640);
  });
});
