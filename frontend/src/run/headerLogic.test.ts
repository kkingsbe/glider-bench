import { describe, expect, it } from "vitest";
import { KNOWN_BENCHMARK_VERSION } from "../lib/benchmark";
import { activityText, elapsedNow, errorText, leadFigure, whoLevel, whoLine } from "./headerLogic";
import type { Flight, RunMeta } from "./types";

const meta = (o: Partial<RunMeta> = {}): RunMeta => ({
  status: "running",
  turn: 3,
  max_turns: 12,
  flights_used: 2,
  flight_budget: 10,
  ...o,
});

describe("activityText", () => {
  it("reads the phase", () => {
    expect(
      activityText(meta({ phase: "thinking", streaming_reasoning: "x".repeat(1500) }), false),
    ).toBe("Thinking · 1,500 characters so far");
    expect(
      activityText(
        meta({ phase: "tool_running", active_tool: "run_soarsim", active_tool_args: "fly" }),
        false,
      ),
    ).toBe("Tool · run_soarsim fly");
    expect(activityText(meta({ phase: "evaluating" }), false)).toBe(
      "Scoring the 20 held-out seeds",
    );
    expect(activityText(meta({ phase: "something" }), false)).toBe("Working");
  });
  it("lets starting and loading win over the phase, and a stop request over everything", () => {
    expect(activityText(meta({ status: "starting", phase: "thinking" }), false)).toBe(
      "Starting the worker",
    );
    expect(activityText(meta({ phase: "loading_model" }), false)).toMatch(/^Loading the model/);
    expect(activityText(meta({ phase: "thinking" }), true)).toMatch(/^Stop requested/);
  });
});

describe("whoLine", () => {
  it("lists parts in display order with how long each stays", () => {
    const w = whoLine(
      meta({
        model: "unsloth/Qwen4-35B",
        mode: "iterative",
        design_version: 2,
        starting_design: "blank",
        endpoint: "studio",
        copied_from: "old_run",
        copied_from_exists: true,
      }),
      "r1",
    );
    expect(w.modelText).toBe("Qwen4-35B");
    expect(w.parts.map((p) => [p.cls, p.keep])).toEqual([
      ["mode", 0],
      ["start", 1],
      ["ep", 4],
      ["from", 3],
    ]);
    expect(w.parts[1]?.text).toBe("v2 · Blank-slate");
    expect(w.parts[3]).toMatchObject({ text: "re-run of old_run", linkTo: "old_run" });
    expect(w.idTitle).toBe(
      "r1\nQwen4-35B · Iterative · v2 · Blank-slate · endpoint studio · re-run of old_run",
    );
  });
  it("adds an Archive chip after the starting design for a run of an older benchmark version", () => {
    const parts = (o: Partial<RunMeta>) => whoLine(meta(o), "r1").parts.map((p) => p.cls);
    expect(parts({ benchmark_version: 1 })).toEqual(["mode", "start", "archive"]);
    expect(whoLine(meta({ benchmark_version: 1 }), "r1").parts[2]).toMatchObject({
      text: "Archive",
      keep: 1.5,
    });
    expect(parts({ benchmark_version: KNOWN_BENCHMARK_VERSION })).toEqual(["mode", "start"]);
    expect(parts({})).toEqual(["mode", "start"]);
  });
  it("names the class after the version unless it is Open", () => {
    const start = (c: string | null | undefined) =>
      whoLine(
        meta({ design_version: 2, construction_class: c, starting_design: "starter" }),
        "r1",
      ).parts.find((p) => p.cls === "start")?.text;
    expect(start("built_up")).toBe("v2 · Built-up · Starter");
    expect(start("open")).toBe("v2 · Starter");
    expect(start(null)).toBe("v2 · Starter");
    expect(start(undefined)).toBe("v2 · Starter");
  });
  it("names the model when none was detected, and falls back to the base url", () => {
    const w = whoLine(meta({ model: null, base_url: "http://x/v1" }), "r1");
    expect(w.modelText).toBe("model not detected");
    expect(w.parts.find((p) => p.cls === "ep")?.text).toBe("http://x/v1");
    expect(w.whoTitle).toBe("http://x/v1");
  });
  it("does not link a source run that is gone", () => {
    const w = whoLine(meta({ copied_from: "old_run", copied_from_exists: false }), "r1");
    expect(w.parts.find((p) => p.cls === "from")?.linkTo).toBeNull();
  });
  it("changes its signature with the text", () => {
    expect(whoLine(meta({ mode: "one_shot" }), "r").sig).not.toBe(
      whoLine(meta({ mode: "iterative" }), "r").sig,
    );
  });
});

describe("leadFigure", () => {
  const flights: Flight[] = [
    { index: 1, wind: "calm", x_land_m: 10 },
    { index: 2, wind: "light_breeze", x_land_m: 22.26 },
  ];
  it("leads with the primary score and the reference beside it", () => {
    const l = leadFigure(
      { valid: true, primary_score_m: 25.5 },
      { name: "ref", primary_score_m: 30 },
      flights,
    );
    expect(l).toMatchObject({
      kind: "score",
      figure: "25.50",
      ref: { name: "ref ", text: "30.00 m" },
    });
  });
  it("shows the best test flight until there is a score", () => {
    expect(leadFigure(null, null, flights)).toMatchObject({
      kind: "best",
      figure: "22.3",
      ref: { text: "#2 light breeze" },
    });
    expect(leadFigure({ valid: false, primary_score_m: 5 }, null, flights)?.kind).toBe("best");
  });
  it("has nothing to say with no flights and no score", () => {
    expect(leadFigure(null, null, [])).toBeNull();
  });
});

describe("errorText", () => {
  it("only speaks for failed and interrupted runs", () => {
    expect(errorText(meta({ status: "completed", error: "x" }))).toBe("");
    expect(errorText(meta({ status: "failed", error: "boom" }))).toBe("boom");
    expect(errorText(meta({ status: "failed" }))).toBe("No error text was recorded.");
    expect(errorText(meta({ status: "interrupted" }))).toMatch(/stopped sending heartbeats/);
  });
});

describe("elapsedNow", () => {
  it("counts on only while live", () => {
    expect(elapsedNow(10, true, 2500)).toBe(12.5);
    expect(elapsedNow(10, false, 2500)).toBe(10);
    expect(elapsedNow(null, false, 0)).toBe(0);
  });
});

describe("whoLevel", () => {
  const widths = [60, 40, 30];
  it("shows everything when it fits", () => {
    expect(whoLevel(500, 100, widths, 70)).toBe(4);
  });
  it("drops the least needed part first, whole", () => {
    expect(whoLevel(210, 100, widths, 70)).toBe(3);
    expect(whoLevel(170, 100, widths, 70)).toBe(2);
    expect(whoLevel(130, 100, widths, 70)).toBe(1);
  });
  it("keeps the model alone, ellipsised, while 9 characters of it fit, then nothing", () => {
    expect(whoLevel(80, 100, widths, 70)).toBe(1);
    expect(whoLevel(60, 100, widths, 70)).toBe(0);
  });
});
