import { describe, expect, it } from "vitest";
import * as format from "./format";
import { formatOutputs } from "./formatGrid";
import golden from "./formatGolden.json";

// formatGolden.json is what the helpers returned over the grid in formatGrid.ts when they were
// still plain JS (before they were ported to TypeScript); the port had to reproduce it exactly. Dates in the grid
// are built from local-time components and `nowMs`, so the recording does not depend on the time zone.
describe("format helpers over the recorded grid", () => {
  const actual = formatOutputs(format);
  for (const name of Object.keys(golden)) {
    it(name, () => {
      expect(actual[name]).toEqual((golden as Record<string, unknown>)[name]);
    });
  }
  it("covers every exported helper", () => {
    const covered = new Set([
      "esc",
      "fmtDuration",
      "fmtMetres",
      "fmtPercent",
      "fmtUsd",
      "fmtCount",
      "costView",
      "fmtMass",
      "fmtMm",
      "fmtUpdated",
      "fmtDateTime",
      "modelName",
      "modeLabel",
      "startingLabel",
      "median",
      "shortUrl",
      "toolPreview",
      "fmtTokens",
      "modelConfigLines",
      "modelConfigSummary",
    ]);
    expect(Object.keys(format).sort()).toEqual([...covered].sort());
  });
});

describe("format helpers, spelled out", () => {
  it("durations", () => {
    expect(format.fmtDuration(372)).toBe("6:12");
    expect(format.fmtDuration(3849)).toBe("1:04:09");
    expect(format.fmtDuration(-1)).toBe("—");
    expect(format.fmtDuration(null)).toBe("—");
  });
  it("numbers", () => {
    expect(format.fmtMetres(12.345)).toBe("12.35");
    expect(format.fmtMetres(NaN)).toBe("—");
    expect(format.fmtPercent(0.256)).toBe("26%");
    expect(format.fmtCount(48300)).toBe("48.3K");
    expect(format.fmtCount(1.2e6)).toBe("1.2M");
    expect(format.fmtUsd(0)).toBe("$0");
    expect(format.fmtUsd(0.00001)).toBe("< $0.0001");
    expect(format.fmtUsd(0.0042)).toBe("$0.0042");
    expect(format.fmtUsd(0.412)).toBe("$0.412");
    expect(format.fmtUsd(12.3)).toBe("$12.30");
    expect(format.fmtTokens(49152)).toBe("48K");
    expect(format.fmtTokens(20000)).toBe("20,000");
  });
  it("cost", () => {
    const v = format.costView({
      status: "lower_bound",
      usd: 0.31,
      calls: 1,
      calls_by_usage: { reported: 1 },
    });
    expect(v.text).toBe("≥ $0.310");
    expect(v.known).toBe(true);
    expect(format.costView(null)).toMatchObject({ text: "—", known: false });
  });
  it("text", () => {
    expect(format.esc(`<a href="x">&'`)).toBe("&lt;a href=&quot;x&quot;&gt;&amp;&#39;");
    expect(format.modelName("unsloth/Qwen4-35B-A3B-GGUF")).toBe("Qwen4-35B-A3B-GGUF");
    expect(format.shortUrl("https://host:1234/")).toBe("host:1234");
    expect(format.toolPreview("read_file", '{"path":"a.yaml"}')).toBe("a.yaml");
    expect(format.toolPreview("run_soarsim", { command: "go", args: ["1", "2"] })).toBe("go 1 2");
    expect(format.toolPreview("run_python", "not json")).toBe("not json");
  });
  it("model config", () => {
    const c = {
      context_length: 49152,
      kv_cache_dtype: "q4_0",
      n_parallel: 2,
      sampling: { temperature: 0.4 },
    };
    expect(format.modelConfigSummary(c)).toBe("48K ctx · kv q4_0 · +2");
    expect(format.modelConfigLines(c)).toEqual([
      "Context: 49,152 tokens",
      "KV cache dtype: q4_0",
      "Parallel slots: 2",
      "Temperature: 0.4",
    ]);
    expect(format.modelConfigSummary({})).toBe("");
  });
  it("times (fixed now)", () => {
    const now = new Date(2026, 11, 21, 15, 30).getTime();
    const at = (d: Date) => d.getTime() / 1000;
    expect(format.fmtUpdated(at(new Date(now)) - 5, now)).toBe("now");
    expect(format.fmtUpdated(at(new Date(now)) - 600, now)).toBe("10 min");
    expect(format.fmtUpdated(at(new Date(2026, 11, 21, 9, 5)), now)).toBe("09:05");
    expect(format.fmtUpdated(at(new Date(2026, 11, 14, 9, 5)), now)).toBe("Dec 14");
    expect(format.fmtDateTime(at(new Date(2026, 11, 14, 9, 5)))).toBe("Dec 14, 09:05");
    expect(format.fmtUpdated(null, now)).toBe("—");
  });
});
