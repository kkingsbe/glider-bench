import { describe, expect, it } from "vitest";
import { column, edition, cell, sampleResponse } from "./fixtures/sample";
import type { CompareResponse } from "./types";
import { classesOf, measuresOf, modesOf, readView, settingsOf, writeView, type View } from "./view";

const read = (q: string, data = sampleResponse) => readView(new URLSearchParams(q), data);
const DEFAULT: View = {
  edition: "4",
  mode: "iterative",
  start: "blank",
  settings: "",
  classId: "open",
  x: "time",
};

describe("the view in the address", () => {
  it("opens on the current version, iterative, blank, Open", () => {
    expect(read("")).toEqual(DEFAULT);
    expect(writeView(DEFAULT, sampleResponse).toString()).toBe("");
  });
  it("survives being written and read back", () => {
    const v: View = {
      edition: "3",
      mode: "iterative",
      start: "blank",
      settings: "noisy sensors",
      classId: "chuck",
      x: "usd",
    };
    const q = writeView(v, sampleResponse);
    expect(q.toString()).toBe("version=3&settings=noisy+sensors&class=chuck&x=usd");
    expect(read(q.toString())).toEqual(v);
    const other: View = { ...v, mode: "one_shot", start: "starter", settings: "", x: "tokens" };
    expect(read(writeView(other, sampleResponse).toString())).toEqual(other);
  });
  it("falls back for values the data doesn't have, in reading and in writing", () => {
    expect(read("version=9&mode=x&start=y&settings=z&class=foamie&x=w")).toEqual(DEFAULT);
    expect(read("version=3&mode=sample_efficient&class=printed")).toEqual({
      ...DEFAULT,
      edition: "3",
    });
    // leaving a version for one without the class leaves nothing stale in the address
    expect(writeView({ ...DEFAULT, classId: "chuck", x: "usd" }, sampleResponse).toString()).toBe(
      "",
    );
  });
  it("offers a price only where a run in the table has one", () => {
    expect(read("version=3&x=usd").x).toBe("time");
    expect(read("version=3&x=usd&settings=noisy+sensors").x).toBe("usd");
    expect(measuresOf([])).toEqual(["time", "tokens"]);
  });
  it("opens the default view for old links", () => {
    expect(read("runs=a,b")).toEqual(DEFAULT);
    expect(read("view=archive")).toEqual(DEFAULT);
  });
  it("sorts by the first class when nothing flew Open", () => {
    const data: CompareResponse = {
      ...sampleResponse,
      editions: [
        edition(
          "4",
          [column("built_up", [cell("ant", [1])]), column("chuck", [cell("ant", [1])])],
          {
            current: true,
          },
        ),
      ],
    };
    expect(read("", data).classId).toBe("chuck");
    expect(writeView(read("", data), data).toString()).toBe("");
  });
});

describe("what the switches offer", () => {
  const [now, old] = sampleResponse.editions as [
    CompareResponse["editions"][0],
    CompareResponse["editions"][0],
  ];
  it("always has iterative and one-shot, and other modes that exist", () => {
    expect(modesOf(now)).toEqual(["iterative", "one_shot"]);
    const more = edition("1", [column("open", [], { mode: "sample_efficient" })]);
    expect(modesOf(more)).toEqual(["iterative", "one_shot", "sample_efficient"]);
  });
  it("lists settings with the defaults first", () => {
    expect(settingsOf(old)).toEqual(["", "noisy sensors"]);
  });
  it("lists every class of the version, in display order", () => {
    expect(classesOf(old).map((c) => c.label)).toEqual(["Open", "Chuck", "Built-up"]);
    expect(classesOf(now)).toEqual([]);
  });
});
