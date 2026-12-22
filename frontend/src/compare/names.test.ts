import { describe, expect, it } from "vitest";
import { setupNames } from "./names";
import type { Setup } from "./types";

type Pair = [model: string, config?: Setup["model_config"]];
const names = (...list: Pair[]) => [
  ...setupNames(
    list.map(([model, c], i) => ({ id: String(i), model, model_config: c ?? null })),
  ).values(),
];

describe("setup names", () => {
  it("gives a setup that is alone the last part of its id", () => {
    expect(
      names(["unsloth/Qwen4-35B-A3B-GGUF", { context_length: 49152 }], ["deepseek-flash"]),
    ).toEqual(["Qwen4-35B-A3B", "deepseek-flash"]);
    expect(names(["C:\\models\\Tiny-GGUF:Q6_K"])).toEqual(["Tiny"]);
  });
  it("tells publishers apart", () => {
    expect(names(["a/M-GGUF"], ["b/M"], ["M"])).toEqual(["M · a", "M · b", "M"]);
  });
  it("tells file variants apart", () => {
    expect(names(["a/M-GGUF:Q6_K"], ["a/M-GGUF:Q4_0"])).toEqual(["M · Q6_K", "M · Q4_0"]);
  });
  it("tells settings apart by what differs, and names the defaults", () => {
    expect(
      names(
        ["a/M", { context_length: 49152, kv_cache_dtype: "q8_0" }],
        ["a/M", { context_length: 49152, kv_cache_dtype: "q4_0" }],
      ),
    ).toEqual(["M · kv q8_0", "M · kv q4_0"]);
    expect(names(["a/M", { kv_cache_dtype: "q8_0" }], ["a/M", {}])).toEqual([
      "M · kv q8_0",
      "M · default settings",
    ]);
  });
  it("doesn't call a setup default when the other only adds to its settings", () => {
    const [less, more] = names(
      ["a/M", { context_length: 16000 }],
      ["a/M", { context_length: 16000, kv_cache_dtype: "q4_0" }],
    );
    expect(less).not.toContain("default");
    expect(more).toBe("M · kv q4_0");
  });
  it("spells settings out when their short form reads the same", () => {
    const got = names(
      ["a/M", { sampling: { temperature: 0.2 } }],
      ["a/M", { sampling: { temperature: 0.9 } }],
    );
    expect(new Set(got).size).toBe(2);
    expect(got[0]).toContain("0.2");
  });
  it("uses the whole id when nothing else is left", () => {
    expect(names(["a/M"], ["a/M-GGUF"])).toEqual(["a/M", "a/M-GGUF"]);
  });
});
