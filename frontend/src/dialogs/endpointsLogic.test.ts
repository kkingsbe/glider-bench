import { describe, expect, it } from "vitest";
import {
  applySuggestions,
  listedNote,
  modelsRequest,
  newRow,
  prefillNote,
  readCost,
  rowIds,
  rowsFromCost,
  saveErrorSlot,
  testSummary,
} from "./endpointsLogic";

describe("price rows", () => {
  it("come from a cost block, without the wildcard row", () => {
    const rows = rowsFromCost({
      models: { "*": { input: 1 }, a: { input: 0.5, output: 2 }, b: { watts: 300 } },
    });
    expect(rows.map((r) => r.id)).toEqual(["a", "b"]);
    expect(rows[0]).toMatchObject({ input: "0.5", output: "2", cache_read: "", watts: "" });
    expect(rows[1]).toMatchObject({ watts: "300" });
    expect(new Set(rows.map((r) => r.key)).size).toBe(2);
    expect(rowsFromCost(null)).toEqual([]);
  });
  it("list the ids that are filled in", () => {
    expect(rowIds([newRow(" a "), newRow(""), newRow("b")])).toEqual(["a", "b"]);
  });
});

describe("reading the cost form", () => {
  const rows = [{ ...newRow("m"), input: "1.5", output: "" }, newRow("")];
  it("builds the cost block, with blanks as null and empty rows skipped", () => {
    expect(readCost({ mode: "tokens", watts: "", kwh: " 0.15 ", rows })).toEqual({
      mode: "tokens",
      watts: null,
      usd_per_kwh: 0.15,
      models: { m: { input: 1.5, output: null, cache_read: null, cache_write: null, watts: null } },
    });
    expect(readCost({ mode: "", watts: "", kwh: "", rows: [] }).mode).toBeNull();
  });
  it("names the value that is not a price", () => {
    expect(() => readCost({ mode: "energy", watts: "-1", kwh: "", rows: [] })).toThrow(
      "Watts must be a number of 0 or more",
    );
    expect(() => readCost({ mode: "energy", watts: "", kwh: "abc", rows: [] })).toThrow(
      "Electricity price must be a number of 0 or more",
    );
    expect(() =>
      readCost({ mode: "tokens", watts: "", kwh: "", rows: [{ ...newRow("m"), cache_read: "x" }] }),
    ).toThrow("m's cache read must be a number of 0 or more");
    expect(() =>
      readCost({ mode: "tokens", watts: "", kwh: "", rows: [{ ...newRow(""), input: "1" }] }),
    ).toThrow("A price row has no model id");
  });
});

describe("price suggestions", () => {
  it("fill only the empty prices and say where they came from", () => {
    const rows = [{ ...newRow("a"), input: "9" }, newRow("b"), newRow("c")];
    const res = {
      source: "litellm",
      snapshot_date: "2026-12-01",
      prices: {
        a: { input: 1, output: 2, source_key: "x/a" },
        b: { input: null, source_key: "x/b" },
      },
    };
    const out = applySuggestions(rows, res);
    expect(out.filled).toBe(1);
    expect(out.rows[0]).toMatchObject({ input: "9", output: "2", title: "Prefilled from x/a" });
    expect(out.rows[1]).toBe(rows[1]);
    expect(rows[0]!.output).toBe(""); // the input rows are not changed
    expect(prefillNote(res, 1, 3)).toBe(
      "Filled empty prices for 1 model from LiteLLM's price table (snapshot 2026-12-01). Check them against your provider before saving. No match for 1.",
    );
    expect(prefillNote({ ...res, snapshot_date: null, prices: { a: {} } }, 2, 1)).toContain(
      "2 models from",
    );
    expect(prefillNote({ ...res, snapshot_date: null, prices: { a: {} } }, 2, 1)).toContain(
      "snapshot undated",
    );
  });
});

describe("notes and requests", () => {
  it("words the connection test and the listed-models note", () => {
    expect(testSummary([{ id: "a" }])).toBe("Reachable · 1 model");
    expect(testSummary([{ id: "a", loaded: true }, { id: "b" }])).toBe(
      "Reachable · 2 models, 1 loaded",
    );
    expect(testSummary([])).toBe("Reachable · 0 models");
    expect(listedNote(0)).toBe("Every listed model already has a row.");
    expect(listedNote(1)).toBe("Added 1 model. Rows left blank are not saved.");
    expect(listedNote(3)).toBe("Added 3 models. Rows left blank are not saved.");
  });
  it("asks for a saved profile by name only while it is unchanged and no new key is typed", () => {
    const p = { name: "local", base_url: "http://x/v1" };
    expect(modelsRequest(p, "http://x/v1", "")).toBe("local");
    expect(modelsRequest(p, "http://y/v1", "")).toEqual({
      base_url: "http://y/v1",
      api_key: undefined,
    });
    expect(modelsRequest(p, "http://x/v1", "k")).toEqual({ base_url: "http://x/v1", api_key: "k" });
    expect(modelsRequest(null, "http://x/v1", "")).toEqual({
      base_url: "http://x/v1",
      api_key: undefined,
    });
  });
  it("puts a save error under the field it names", () => {
    expect(saveErrorSlot("Endpoint name is taken")).toBe("name");
    expect(saveErrorSlot("Invalid base URL")).toBe("base_url");
    expect(saveErrorSlot("Disk full")).toBeNull();
  });
});
