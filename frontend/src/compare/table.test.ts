import { describe, expect, it } from "vitest";
import { cell, column, edition, sampleResponse } from "./fixtures/sample";
import { cellText, tableModel, waitingText } from "./table";
import { readView } from "./view";

const table = (q: string, data = sampleResponse) =>
  tableModel(data, readView(new URLSearchParams(q), data));

describe("the table", () => {
  it("keeps a class that has runs only in another mode, and leaves out one with none", () => {
    expect(table("version=3").columns.map((c) => c.classId)).toEqual(["open", "chuck", "built_up"]);
    expect(table("version=3&mode=one_shot").columns).toHaveLength(3);
    expect(table("").columns).toEqual([]);
  });
  it("puts scored rows first, then rows scored elsewhere in the table, then empty ones by name", () => {
    expect(table("version=3").rows.map((r) => r.setup)).toEqual([
      "bee",
      "ant",
      "cat",
      "dog",
      "eel",
    ]);
    expect(table("version=3&class=chuck").rows.map((r) => r.setup)).toEqual([
      "ant",
      "cat",
      "bee",
      "dog",
      "eel",
    ]);
  });
  it("orders by name when nothing flew the class, and for equal scores", () => {
    const bySetup = (q: string) => table(q).rows.map((r) => r.setup);
    expect(bySetup("version=3&class=built_up")).toEqual(["ant", "bee", "cat", "dog", "eel"]);
    const tie = {
      ...sampleResponse,
      editions: [
        edition(
          "4",
          [column("open", [cell("cat", [null]), cell("bee", [null]), cell("eel", [3])])],
          { current: true },
        ),
      ],
    };
    expect(table("", tie).rows.map((r) => r.setup)).toEqual(["eel", "bee", "cat", "ant", "dog"]);
  });
  it("gives each row a cell per column, null where it has no run", () => {
    const cat = table("version=3").rows.find((r) => r.setup === "cat")!;
    expect(cat.name).toBe("cat");
    expect(cat.cells.map((c) => c?.mean_m ?? null)).toEqual([null, 12, null]);
  });
  it("shows the reference of every class, and the starter only where runs began from it", () => {
    const blank = table("version=3").columns;
    expect(blank.map((c) => c.reference)).toEqual([46.88, 31.96, 31.96]);
    expect(blank.map((c) => c.starter)).toEqual([null, null, null]);
    expect(table("version=3&start=starter").columns.map((c) => c.starter)).toEqual([
      19.7,
      null,
      null,
    ]);
  });
  it("ends the ruler on a whole 5 m past everything, the same for every table of the version", () => {
    const at = ["", "&mode=one_shot", "&start=starter", "&settings=noisy+sensors"].map(
      (q) => table(`version=3${q}`).maxM,
    );
    expect(at).toEqual([50, 50, 50, 50]);
    const far = (m: number) =>
      table("", {
        ...sampleResponse,
        editions: [
          edition("4", [column("open", [cell("ant", [m])], { start: "starter", starter_m: 5 })], {
            current: true,
          }),
        ],
      }).maxM;
    expect(far(49.5)).toBe(50);
    expect(far(50)).toBe(55);
    expect(far(56.14)).toBe(60);
  });
  it("ends the ruler past the longest landing and the starter, whichever table is shown", () => {
    const landed = (mean: number, longest: number, starter: number | null = null) => {
      const landings = [{ seed: 1, x_m: longest, y_m: 0, broke: false }];
      const data = {
        ...sampleResponse,
        editions: [
          edition(
            "4",
            [
              column("open", [cell("ant", [mean])], { reference: null }),
              column("open", [cell("bee", [mean], {}, { landings })], {
                mode: "one_shot",
                reference: null,
                starter_m: starter,
              }),
            ],
            { current: true },
          ),
        ],
      };
      return [table("", data).maxM, table("mode=one_shot", data).maxM];
    };
    expect(landed(40, 47)).toEqual([50, 50]);
    expect(landed(30, 30, 41)).toEqual([45, 45]);
    // One lucky flight: 1.25 times the best score, on a whole 5 m.
    expect(landed(40, 140)).toEqual([50, 50]);
    expect(landed(46.88, 140)).toEqual([60, 60]);
    expect(landed(0, 0)).toEqual([10, 10]);
  });
});

describe("what a cell says", () => {
  it.each([
    ["one run", cell("a", [31.45]), "31.4", "1 run"],
    ["two runs", cell("a", [10, 20]), "15.0", "2 runs"],
    ["three runs", cell("a", [10, 20, 30]), "20.0", "± 4.5"],
    ["every run invalid", cell("a", [null, null, null]), "0", "no valid design"],
    ["one run, invalid", cell("a", [null]), "0", "no valid design"],
    ["some invalid", cell("a", [30, 30, null]), "20.0", "1 of 3 invalid"],
    ["unchanged starter", cell("a", [19.7], { same_as_starter: true }), "19.7", "same as starter"],
    [
      "unchanged starter three times",
      cell("a", [5, 5, 5], { same_as_starter: true }),
      "5.0",
      "same as starter",
    ],
  ])("%s", (_, c, value, note) => {
    expect(cellText(c)).toEqual({ value, note });
  });
});

describe("the waiting line", () => {
  it("counts queued and running runs", () => {
    expect(waitingText({ queued: 72, running: 1 })).toBe("72 runs queued, 1 running");
    expect(waitingText({ queued: 1, running: 0 })).toBe("1 run queued");
    expect(waitingText({ queued: 0, running: 1 })).toBe("1 run running");
    expect(waitingText({ queued: 0, running: 0 })).toBe("");
  });
});
