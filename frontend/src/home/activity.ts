import { toolPreview } from "../legacy/format.js";
import type { LiveMeta } from "./types";

export function activityText(
  m: Pick<LiveMeta, "phase" | "status" | "active_tool" | "active_tool_args">,
): string {
  switch (m.phase) {
    case "thinking":
      return "Thinking";
    case "responding":
      return "Responding";
    case "tool_running":
      return m.active_tool
        ? `${m.active_tool} ${m.active_tool_args ? toolPreview(m.active_tool, m.active_tool_args) : ""}`.trim()
        : "Running a tool";
    case "evaluating":
      return "20-seed eval";
    case "idle":
      return "Between turns";
    case "loading_model":
      return "Loading the model";
    default:
      return m.status === "starting" || m.phase === "starting" ? "Starting" : (m.phase ?? "");
  }
}
