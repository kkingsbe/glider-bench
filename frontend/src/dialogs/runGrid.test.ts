import { describe, expect, it } from "vitest";
import type { ClassInfo } from "../lib/classes";
import {
  DEFAULT_ROW,
  gridEntries,
  hasFlights,
  rowsForClasses,
  sanitizeRows,
  toggleClass,
  toggleMode,
  toggleStart,
  type GridRow,
} from "./runGrid";

const row = (construction_class = "open", modes = ["iterative"], starts = ["blank"]): GridRow => ({
  construction_class,
  modes,
  starts,
});
const offer = (...ids: string[]) => ids.map((id) => ({ id }) as ClassInfo);

describe("ticking a class", () => {
  it("adds it at iterative and blank, whatever the other rows have", () => {
    const rows = [row("open", ["one_shot"], ["starter"])];
    expect(toggleClass(rows, "foamie")).toEqual([...rows, row("foamie")]);
  });
  it("resets a customised class that is unticked and ticked again", () => {
    let rows = [row(), row("foamie", ["one_shot"], ["starter", "blank"])];
    rows = toggleClass(rows, "foamie");
    expect(rows).toEqual([row()]);
    expect(toggleClass(rows, "foamie")).toEqual([row(), row("foamie")]);
  });
  it("keeps the last ticked class", () => {
    expect(toggleClass([row("chuck")], "chuck")).toEqual([row("chuck")]);
  });
  it("never changes the shared default", () => {
    toggleMode(toggleClass([], "open"), "open", "one_shot")[0]!.starts.push("x");
    expect(DEFAULT_ROW).toEqual(row());
  });
});

describe("a row's modes and starts", () => {
  it("switch on and off in that row only", () => {
    const rows = [row(), row("foamie")];
    expect(toggleMode(rows, "foamie", "one_shot")).toEqual([
      row(),
      row("foamie", ["iterative", "one_shot"]),
    ]);
    expect(toggleStart(rows, "open", "starter")).toEqual([
      row("open", ["iterative"], ["starter", "blank"]),
      row("foamie"),
    ]);
    const both = [row("open", ["iterative", "one_shot"], ["starter", "blank"])];
    expect(toggleMode(both, "open", "iterative")[0]!.modes).toEqual(["one_shot"]);
    expect(toggleStart(both, "open", "blank")[0]!.starts).toEqual(["starter"]);
  });
  it("keep the last one on", () => {
    expect(toggleMode([row()], "open", "iterative")).toEqual([row()]);
    expect(toggleStart([row()], "open", "blank")).toEqual([row()]);
  });
});

describe("the classes on offer", () => {
  it("drop rows of other classes and keep the settings of the rest", () => {
    const open = row("open", ["one_shot"], ["starter"]);
    expect(rowsForClasses([row("chuck"), open], offer("open", "balsa_rib"))).toEqual([open]);
  });
  it("leave Open at iterative and blank when no row is left", () => {
    expect(rowsForClasses([row("chuck", ["one_shot"])], offer("open", "balsa_rib"))).toEqual([
      row(),
    ]);
  });
  it("change nothing until they are known", () => {
    expect(rowsForClasses([row("chuck")], null)).toEqual([row("chuck")]);
  });
});

describe("the combinations", () => {
  it("are each row's own modes × starts", () => {
    expect(
      gridEntries([row(), row("foamie", ["iterative"], ["starter", "blank"])]).map((e) =>
        Object.values(e).join(" "),
      ),
    ).toEqual(["open iterative blank", "foamie iterative starter", "foamie iterative blank"]);
  });
  it("come in display order, however the rows were built", () => {
    const rows = [
      row("printed"),
      row("chuck", ["one_shot", "sample_efficient", "iterative"], ["blank", "starter"]),
      row(),
    ];
    expect(gridEntries(rows).map((e) => Object.values(e).join(" "))).toEqual([
      "open iterative blank",
      "chuck iterative starter",
      "chuck iterative blank",
      "chuck sample_efficient starter",
      "chuck sample_efficient blank",
      "chuck one_shot starter",
      "chuck one_shot blank",
      "printed iterative blank",
    ]);
  });
  it("have a use for a budget unless all are one-shot", () => {
    expect(hasFlights([row("open", ["one_shot"]), row("chuck", ["one_shot"])])).toBe(false);
    expect(hasFlights([row("open", ["one_shot"]), row("chuck", ["iterative", "one_shot"])])).toBe(
      true,
    );
  });
});

describe("a remembered form's rows", () => {
  it("come back as they were", () => {
    const grid = [row("foamie", ["iterative", "one_shot"], ["starter", "blank"]), row()];
    expect(sanitizeRows({ grid })).toEqual(grid);
  });
  it("are made from the single class, mode and start of an older form", () => {
    const old = { mode: "one_shot", starting_design: "starter", construction_class: "chuck" };
    expect(sanitizeRows(old)).toEqual([row("chuck", ["one_shot"], ["starter"])]);
    expect(sanitizeRows({ mode: "iterative", starting_design: "starter" })).toEqual([
      row("open", ["iterative"], ["starter"]),
    ]);
    expect(sanitizeRows({ ...old, mode: "sample_efficient" })[0]!.modes).toEqual(["iterative"]);
  });
  it("lose what makes no sense, one row at a time", () => {
    expect(
      sanitizeRows({
        grid: [
          null,
          3,
          row(""),
          row("chuck", ["weird"]),
          row("chuck", ["iterative"], []),
          { construction_class: "printed", modes: "iterative", starts: ["blank"] },
          row("foamie", ["one_shot", "weird"], ["blank"]),
          row("foamie"),
        ],
      }),
    ).toEqual([row("foamie", ["one_shot"])]);
  });
  it("fall back to Open, iterative and blank", () => {
    for (const form of [{}, { grid: [] }, { grid: "x" }, { grid: [4] }, { mode: 3 }])
      expect(sanitizeRows(form)).toEqual([row()]);
  });
  it("turn sample-efficient, which New run doesn't offer, into iterative", () => {
    expect(sanitizeRows({ grid: [row("open", ["sample_efficient", "one_shot"])] })).toEqual([
      row("open", ["iterative", "one_shot"]),
    ]);
    expect(sanitizeRows({ grid: [row("open", ["iterative", "sample_efficient"])] })).toEqual([
      row(),
    ]);
  });
});
