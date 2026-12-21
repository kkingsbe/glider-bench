import { describe, expect, it } from "vitest";
import {
  appendMessages,
  clip,
  BIG,
  emptyTrace,
  exitBadge,
  feedNote,
  flightsByOutDir,
  holdsSelectedFlight,
  isLongText,
  normPath,
  parseToolCall,
} from "./traceModel";
import type { Flight, Message } from "./types";

const fly = (id: string, out: string): Message => ({
  role: "assistant",
  content: "",
  tool_calls: [
    {
      id,
      function: {
        name: "run_soarsim",
        arguments: JSON.stringify({ command: "fly", args: ["--out", out] }),
      },
    },
  ],
});

describe("normPath", () => {
  it("makes paths comparable", () => {
    expect(normPath(".\\flights\\f1\\")).toBe("flights/f1");
    expect(normPath(null)).toBe("");
  });
});

describe("clip and isLongText", () => {
  it("cuts only past the limit and says how much", () => {
    expect(clip("abc")).toBe("abc");
    expect(clip("x".repeat(BIG + 5))).toMatch(/5 more characters not shown$/);
  });
  it("clamps replies over 800 characters or 14 lines", () => {
    expect(isLongText("short")).toBe(false);
    expect(isLongText("x".repeat(801))).toBe(true);
    expect(isLongText("a\n".repeat(14))).toBe(true);
    expect(isLongText("a\n".repeat(13))).toBe(false);
  });
});

describe("parseToolCall", () => {
  it("reads a fly call's out directory", () => {
    const c = parseToolCall({
      function: { name: "run_soarsim", arguments: '{"command":"fly","args":["--out","./f/1/"]}' },
    });
    expect(c.isFly).toBe(true);
    expect(c.outDir).toBe("f/1");
    expect(c.preview).toBe("fly --out ./f/1/");
  });
  it("previews files, python and unknown tools", () => {
    expect(
      parseToolCall({ function: { name: "read_file", arguments: '{"path":"design.yaml"}' } })
        .preview,
    ).toBe("design.yaml");
    expect(parseToolCall({ function: { name: "list_files", arguments: "{}" } }).preview).toBe(".");
    expect(
      parseToolCall({
        function: { name: "run_python", arguments: '{"code":"\\n\\nprint(1)\\nx"}' },
      }).preview,
    ).toBe("print(1)");
    expect(parseToolCall({ function: { name: "other", arguments: "not json" } }).preview).toBe(
      "not json",
    );
  });
  it("survives a call with no function", () => {
    expect(parseToolCall({}).name).toBe("tool");
  });
});

describe("exitBadge", () => {
  it("reads the exit code", () => {
    expect(exitBadge("exit_code=0\nok")).toEqual({ ok: true, code: "0" });
    expect(exitBadge("exit_code=-9")).toEqual({ ok: false, code: "-9" });
    expect(exitBadge("no code")).toBeNull();
  });
});

describe("appendMessages", () => {
  it("numbers assistant turns and counts messages", () => {
    let m = appendMessages(emptyTrace(), [
      { role: "user", content: "brief" },
      { role: "assistant", content: "hi", reasoning_content: "think" },
      { role: "assistant", content: "" },
    ]);
    expect(m.n).toBe(3);
    expect(m.counts).toEqual({ all: 3, reasoning: 1, tools: 0, flights: 0 });
    expect(m.turns.map((t) => t.kind)).toEqual(["user", "assistant", "assistant"]);
    const last = m.turns[2];
    expect(last?.kind === "assistant" && last.no).toBe(2);
    m = appendMessages(m, [{ role: "assistant", content: "more" }]);
    expect(m.turns).toHaveLength(4);
  });

  it("puts a tool result on its call without making a turn, and shares what did not change", () => {
    const a = appendMessages(emptyTrace(), [
      fly("c1", "f/1"),
      { role: "assistant", content: "next" },
    ]);
    expect(a.pending.has("c1")).toBe(true);
    const b = appendMessages(a, [{ role: "tool", tool_call_id: "c1", content: "exit_code=0" }]);
    expect(b.turns).toHaveLength(2);
    expect(b.n).toBe(3);
    expect(b.counts.all).toBe(3);
    expect(b.pending.has("c1")).toBe(false);
    const first = b.turns[0];
    expect(first?.kind === "assistant" && first.calls[0]?.out).toBe("exit_code=0");
    expect(b.turns[1]).toBe(a.turns[1]);
    // the old model is untouched
    const was = a.turns[0];
    expect(was?.kind === "assistant" && was.calls[0]?.out).toBeNull();
  });

  it("keeps a result with no call as its own turn", () => {
    const m = appendMessages(emptyTrace(), [
      { role: "tool", tool_call_id: "gone", name: "read_file", content: "text" },
    ]);
    expect(m.turns[0]).toMatchObject({ kind: "orphan", name: "read_file", content: "text" });
    expect(m.counts.tools).toBe(1);
  });

  it("counts a turn with a fly call as a flight turn", () => {
    const m = appendMessages(emptyTrace(), [fly("c1", "f/1")]);
    expect(m.counts).toMatchObject({ tools: 1, flights: 1 });
  });

  it("returns the same model for no messages", () => {
    const m = emptyTrace();
    expect(appendMessages(m, [])).toBe(m);
  });
});

describe("holdsSelectedFlight", () => {
  const flights: Flight[] = [{ index: 3, wind: "calm", x_land_m: 10, out_dir: "f/1" }];
  const m = appendMessages(emptyTrace(), [fly("c1", "./f/1/")]);
  const turn = m.turns[0]!;
  it("matches a fly call to its flight by out dir", () => {
    const by = flightsByOutDir(flights);
    expect(holdsSelectedFlight(turn, by, 3)).toBe(true);
    expect(holdsSelectedFlight(turn, by, 4)).toBe(false);
    expect(holdsSelectedFlight(turn, flightsByOutDir([]), 3)).toBe(false);
  });
});

describe("feedNote", () => {
  const counts = { all: 0, reasoning: 0, tools: 0, flights: 0 };
  it("waits while the run is live and says nothing was recorded after", () => {
    expect(
      feedNote({ total: 0, liveVisible: false, filter: "all", counts, waiting: true }),
    ).toMatch(/^Waiting for the first turn/);
    expect(feedNote({ total: 0, liveVisible: false, filter: "all", counts, waiting: false })).toBe(
      "This run recorded no messages.",
    );
    expect(feedNote({ total: 0, liveVisible: true, filter: "all", counts, waiting: false })).toBe(
      "",
    );
  });
  it("says what an empty filter lacks", () => {
    expect(
      feedNote({ total: 4, liveVisible: false, filter: "flights", counts, waiting: false }),
    ).toBe("No test flights flown yet.");
    expect(
      feedNote({
        total: 4,
        liveVisible: false,
        filter: "tools",
        counts: { ...counts, tools: 1 },
        waiting: false,
      }),
    ).toBe("");
  });
});
