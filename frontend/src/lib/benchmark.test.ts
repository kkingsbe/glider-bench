import { describe, expect, it } from "vitest";
import {
  KNOWN_BENCHMARK_VERSION,
  effectiveView,
  hashWithView,
  isArchived,
  isArchivedRun,
  parseView,
  splitByVersion,
  withView,
} from "./benchmark";

describe("isArchived", () => {
  it("is archived only when both versions are known and differ", () => {
    expect(isArchived(1, 2)).toBe(true);
    expect(isArchived(2, 2)).toBe(false);
    expect(isArchived(undefined, 2)).toBe(false);
    expect(isArchived(null, 2)).toBe(false);
    expect(isArchived(1, undefined)).toBe(false);
    expect(isArchived(1, null)).toBe(false);
  });
  it("treats a run page's version as archived when lower than the known one", () => {
    expect(isArchivedRun(1)).toBe(true);
    expect(isArchivedRun(KNOWN_BENCHMARK_VERSION - 1)).toBe(true);
    expect(isArchivedRun(KNOWN_BENCHMARK_VERSION)).toBe(false);
    expect(isArchivedRun(undefined)).toBe(false);
    expect(isArchivedRun(1, 1)).toBe(false);
  });
});

describe("splitByVersion", () => {
  const items = [
    { id: "a", benchmark_version: 2 },
    { id: "b", benchmark_version: 1 },
    { id: "c" },
    { id: "d", benchmark_version: 1 },
  ];
  it("splits in order", () => {
    const s = splitByVersion(items, 2);
    expect(s.current.map((i) => i.id)).toEqual(["a", "c"]);
    expect(s.archive.map((i) => i.id)).toEqual(["b", "d"]);
  });
  it("keeps everything current when the server sends no version", () => {
    const s = splitByVersion(items, undefined);
    expect(s.current).toHaveLength(4);
    expect(s.archive).toHaveLength(0);
  });
});

describe("view parameter", () => {
  it("parses", () => {
    expect(parseView("archive")).toBe("archive");
    expect(parseView("current")).toBe("current");
    expect(parseView(null)).toBe("current");
    expect(parseView("nonsense")).toBe("current");
  });
  it("shows the archive only while there is one", () => {
    expect(effectiveView("archive", 3)).toBe("archive");
    expect(effectiveView("archive", 0)).toBe("current");
    expect(effectiveView("current", 3)).toBe("current");
  });
  it("sets and removes it, keeping other parameters", () => {
    expect(withView(new URLSearchParams(""), "archive").toString()).toBe("view=archive");
    expect(withView(new URLSearchParams("runs=a%2Cb"), "archive").toString()).toBe(
      "runs=a%2Cb&view=archive",
    );
    expect(withView(new URLSearchParams("view=archive&x=1"), "current").toString()).toBe("x=1");
  });
  it("rewrites a hash", () => {
    expect(hashWithView("#/compare", "archive")).toBe("#/compare?view=archive");
    expect(hashWithView("#/compare?view=archive", "current")).toBe("#/compare");
    expect(hashWithView("#/compare?runs=a", "archive")).toBe("#/compare?runs=a&view=archive");
    expect(hashWithView("#/", "archive")).toBe("#/?view=archive");
  });
});
