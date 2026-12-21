import { describe, expect, it } from "vitest";
import * as status from "./status";
import { statusOutputs } from "./formatGrid";
import golden from "./statusGolden.json";

// statusGolden.json is what the helpers returned in their original JS form (before they were ported to TypeScript).
describe("status helpers", () => {
  it("match the recorded outputs over every status, known and unknown", () => {
    expect(statusOutputs(status)).toEqual(golden);
  });
  it("mark and word", () => {
    expect(status.statusHTML("running", " · next")).toBe(
      `<span class="status running"><svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><circle cx="5" cy="5" r="5" fill="var(--live)"/></svg>Running · next</span>`,
    );
    expect(status.statusMark("nonsense")).toBe(status.statusMark("queued"));
    expect(status.statusHTML("nonsense")).toContain(">nonsense</span>");
  });
  it("live and terminal sets", () => {
    expect([...status.LIVE_STATUSES]).toEqual(["starting", "running"]);
    expect([...status.TERMINAL_STATUSES]).toEqual(["completed", "failed", "stopped"]);
  });
});
