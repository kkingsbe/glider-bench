import { describe, expect, it } from "vitest";
import {
  arrowPath,
  emptyText,
  facts,
  numberLines,
  sentence,
  trackOpacity,
  tracksLoading,
  trackWidth,
  type Model,
  type TrackAnswers,
} from "./fieldText";
import { cell } from "./fixtures/sample";

const flown = { flights: [{ seed: 1, points: [[0, 0]] as [number, number][] }] };
const model = (scores: (number | null)[], x_m = 12): Model => ({
  setup: "ant",
  name: "ant",
  cell: cell("ant", scores, {}, { landings: [{ seed: 1, x_m, y_m: 1, broke: false }] }),
});
const answers = (more: Partial<TrackAnswers> = {}): TrackAnswers => ({
  tracks: {},
  failed: [],
  ...more,
});

describe("the strokes", () => {
  it("fade and thin as there are more flights", () => {
    expect(trackOpacity(20)).toBeCloseTo(0.62);
    expect(trackOpacity(60)).toBeCloseTo(0.358, 2);
    expect(trackOpacity(1000)).toBe(0.24);
    expect([trackWidth(30), trackWidth(31)]).toEqual([1.3, 1]);
  });

  it("an arrowhead ends at its tip", () => {
    expect(arrowPath({ x: 10, y: 1, arrow: "up" }, 10)).toBe("M10 1l6 10h-12Z");
  });
});

describe("what is said under the number", () => {
  it("counts flights, runs and invalid runs", () => {
    const got = facts(model([10, null, 20]).cell, answers({ failed: ["ant_1", "ant_3"] }));
    expect(got).toEqual({
      flights: "3 flights, 3 runs",
      notes: ["1 of 3 runs invalid", "Flight tracks could not be loaded"],
    });
  });

  it("says so when every request for tracks failed, and not when one was answered", () => {
    const note = "Flight tracks could not be loaded";
    const all = answers({ failed: ["ant_1", "ant_2"] });
    expect(facts(model([1, 2]).cell, all).notes).toEqual([note]);
    const one = answers({ tracks: { ant_1: flown }, failed: ["ant_2"] });
    expect(facts(model([1, 2]).cell, one).notes).toEqual(["Tracks for 1 of 2 runs"]);
  });

  it("says nothing of tracks while one is on its way", () => {
    const some = answers({ tracks: { ant_1: flown } });
    expect(tracksLoading(model([1, 2]).cell, some)).toBe(true);
    expect(facts(model([1, 2]).cell, some).notes).toEqual([]);
  });

  it("says how many runs have tracks, or why none has", () => {
    const why = { missing: "Flight tracks were first saved in version 4" };
    const part = answers({ tracks: { ant_1: flown, ant_2: why } });
    expect(facts(model([1, 2]).cell, part).notes).toEqual(["Tracks for 1 of 2 runs"]);
    const none = answers({ tracks: { ant_1: why, ant_2: why } });
    expect(facts(model([1, 2]).cell, none).notes).toEqual([why.missing]);
  });

  it("has two lines for a model with no valid design", () => {
    const m = model([null]);
    expect(numberLines(m, facts(m.cell, answers())).map((l) => l.text)).toEqual([
      "ant",
      "no valid design",
    ]);
  });
});

describe("the empty field and the sentence", () => {
  it("says why there is nothing", () => {
    expect(emptyText("Open", [])).toBe("No scored runs in Open yet");
    expect(emptyText("Open", [model([null])])).toBe("No valid design in Open yet");
    expect(emptyText("Open", [model([3])])).toBe("");
    expect(sentence("Open", [], undefined, answers())).toBe(
      "Landing field, Open. No scored runs in Open yet.",
    );
  });

  it("names the model, its score, its flights and its landings", () => {
    const m = model([12]);
    expect(sentence("Open", [m], m, answers({ tracks: { ant_1: flown } }))).toBe(
      "Landing field, Open. ant, 12.0 m, 1 flight. Shortest landing 12.0 m, longest 12.0 m.",
    );
  });

  it("says when a landing is behind the thrower", () => {
    const m = model([12], -3.5);
    expect(sentence("Open", [m], m, answers({ tracks: { ant_1: flown } }))).toContain(
      "Shortest landing 3.5 m behind the thrower",
    );
  });
});
