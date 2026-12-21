// The agent trace as data: messages in, turns out. Pure, so it can be tested without a DOM.
// The model is incremental: appending messages returns a new model that shares every turn that did not change, and the
// UI keys turns by `key`, so a message the reader opened stays open as more arrive.

import { LIVE_STATUSES } from "../legacy/status.js";
import type { Flight, Message, RunMeta, ToolCall } from "./types";

/** Longest text a block of output shows before it is cut. */
export const BIG = 20000;

export const normPath = (p: unknown): string =>
  String(p || "")
    .replace(/\\/g, "/")
    .replace(/^\.\//, "")
    .replace(/\/+$/, "");

export const clip = (s: string): string =>
  s.length > BIG ? s.slice(0, BIG) + `\n… ${s.length - BIG} more characters not shown` : s;

/** An agent reply is shown clamped, with Show all, when it is long. */
export const isLongText = (text: string): boolean =>
  text.length > 800 || text.split("\n").length > 14;

export interface ParsedCall {
  name: string;
  /** The parsed arguments, or {} when they were not JSON. */
  args: Record<string, unknown>;
  raw: string;
  preview: string;
  isFly: boolean;
  /** For `fly`: the --out directory, normalised; matches a flight's out_dir. */
  outDir: string;
}

export function parseToolCall(tc: ToolCall): ParsedCall {
  const fn = tc.function ?? {};
  const name = fn.name || "tool";
  const raw = fn.arguments || "";
  let args: Record<string, unknown> = {};
  try {
    const parsed: unknown = JSON.parse(fn.arguments || "{}");
    if (parsed && typeof parsed === "object") args = parsed as Record<string, unknown>;
  } catch {
    /* keep raw */
  }
  let preview = "";
  let outDir = "";
  let isFly = false;
  if (name === "run_soarsim") {
    const list = Array.isArray(args.args) ? (args.args as unknown[]) : [];
    preview = `${(args.command as string) || ""} ${list.join(" ")}`.trim();
    if (args.command === "fly") {
      isFly = true;
      const i = list.indexOf("--out");
      outDir = i >= 0 ? normPath(list[i + 1]) : "";
    }
  } else if (name === "read_file" || name === "write_file" || name === "list_files") {
    preview = (args.path as string) || ".";
  } else if (name === "run_python") {
    preview =
      String(args.code || "")
        .split("\n")
        .find((l) => l.trim()) || "";
  } else preview = fn.arguments || "";
  return { name, args, raw, preview, isFly, outDir };
}

export interface ExitBadge {
  ok: boolean;
  code: string;
}

/** `exit_code=N` at the start of a tool's output. */
export function exitBadge(out: string): ExitBadge | null {
  const m = out.match(/^exit_code=(-?\d+)/);
  return m && m[1] !== undefined ? { ok: m[1] === "0", code: m[1] } : null;
}

export interface CallItem extends ParsedCall {
  id: string | undefined;
  /** The tool's output once its result message has arrived; null while pending. */
  out: string | null;
}

export type Turn =
  | {
      kind: "assistant";
      key: string;
      /** 1-based number among the assistant turns. */
      no: number;
      reasoning: string;
      content: string;
      calls: CallItem[];
    }
  | { kind: "user"; key: string; content: string }
  | { kind: "orphan"; key: string; name: string; content: string };

export interface TraceCounts {
  all: number;
  reasoning: number;
  tools: number;
  flights: number;
}

export interface TraceModel {
  /** Messages taken in so far (every role). */
  n: number;
  turns: Turn[];
  counts: TraceCounts;
  /** tool_call_id -> where the call lives */
  index: Map<string, { turn: number; call: number }>;
  /** tool_call_ids still waiting for output */
  pending: Set<string>;
}

export const emptyTrace = (): TraceModel => ({
  n: 0,
  turns: [],
  counts: { all: 0, reasoning: 0, tools: 0, flights: 0 },
  index: new Map(),
  pending: new Set(),
});

const hasFly = (t: Turn) => t.kind === "assistant" && t.calls.some((c) => c.isFly);

/** Takes `list` in, after `model.n` messages. Returns a new model; `model` is not changed. */
export function appendMessages(model: TraceModel, list: readonly Message[]): TraceModel {
  if (!list.length) return model;
  const turns = model.turns.slice();
  const counts = { ...model.counts };
  const index = new Map(model.index);
  const pending = new Set(model.pending);
  let n = model.n;
  let assistantNo = turns.reduce((k, t) => k + (t.kind === "assistant" ? 1 : 0), 0);
  for (const msg of list) {
    const msgNo = n++;
    counts.all++;
    if (msg.role === "tool") {
      const id = msg.tool_call_id;
      const at = id ? index.get(id) : undefined;
      if (id) pending.delete(id);
      const turn = at ? turns[at.turn] : undefined;
      if (at && turn && turn.kind === "assistant") {
        const calls = turn.calls.slice();
        const call = calls[at.call];
        if (call) calls[at.call] = { ...call, out: String(msg.content ?? "") };
        turns[at.turn] = { ...turn, calls };
        continue;
      }
      turns.push({
        kind: "orphan",
        key: `m${msgNo}`,
        name: msg.name || "",
        content: String(msg.content ?? ""),
      });
      counts.tools++;
      continue;
    }
    if (msg.role === "user") {
      turns.push({ kind: "user", key: `m${msgNo}`, content: String(msg.content ?? "") });
      continue;
    }
    // assistant
    assistantNo++;
    const calls: CallItem[] = (msg.tool_calls || []).map((tc) => ({
      ...parseToolCall(tc),
      id: tc.id,
      out: null,
    }));
    const reasoning = String(msg.reasoning_content || "");
    const turn: Turn = {
      kind: "assistant",
      key: `m${msgNo}`,
      no: assistantNo,
      reasoning,
      content: String(msg.content || "").trim(),
      calls,
    };
    calls.forEach((c, k) => {
      if (c.id) {
        index.set(c.id, { turn: turns.length, call: k });
        pending.add(c.id);
      }
    });
    turns.push(turn);
    if (reasoning) counts.reasoning++;
    if (calls.length) counts.tools++;
    if (hasFly(turn)) counts.flights++;
  }
  return { n, turns, counts, index, pending };
}

/** flights by their out_dir, as a `fly` call names it. */
export function flightsByOutDir(flights: readonly Flight[]): Map<string, Flight> {
  return new Map(flights.map((f) => [normPath(f.out_dir), f]));
}

/** The flight a `fly` call produced, once the flight is in. */
export function flightOf(call: CallItem, byOut: ReadonlyMap<string, Flight>): Flight | undefined {
  return call.isFly ? byOut.get(call.outDir) : undefined;
}

/** The turn that holds the selected flight's fly call gets a rule on its left edge; with two fly calls the last one decides. */
export function holdsSelectedFlight(
  turn: Turn,
  byOut: ReadonlyMap<string, Flight>,
  selected: number | null,
): boolean {
  if (turn.kind !== "assistant") return false;
  let last: Flight | undefined;
  let any = false;
  for (const c of turn.calls) {
    if (!c.isFly) continue;
    any = true;
    last = flightOf(c, byOut);
  }
  return any && !!last && last.index === selected;
}

export type TraceFilter = "all" | "reasoning" | "tools" | "flights";

/** What the empty feed says: the placeholder, or a filter that has nothing in it. */
export function feedNote(opts: {
  total: number;
  liveVisible: boolean;
  filter: TraceFilter;
  counts: TraceCounts;
  waiting: boolean;
}): string {
  const { total, liveVisible, filter, counts, waiting } = opts;
  if (!total && !liveVisible)
    return waiting
      ? "Waiting for the first turn. Reasoning, tool calls and their output appear here as they happen."
      : "This run recorded no messages.";
  if (filter !== "all" && !counts[filter])
    return {
      reasoning: "No reasoning recorded for this run.",
      tools: "No tool calls yet.",
      flights: "No test flights flown yet.",
    }[filter];
  return "";
}

export const pendingText = (live: boolean): string =>
  live ? "Waiting for the tool to finish…" : "No output was recorded for this call.";

export const callsLabel = (n: number): string =>
  n ? `${n} tool call${n > 1 ? "s" : ""}` : "response";

export const oneLine = (s: string, max: number): string => s.replace(/\s+/g, " ").slice(0, max);

const LIVE_PHASES = ["thinking", "responding", "tool_running", "evaluating"];

/** Is the live turn (the one boxed thing in the feed) showing? */
export const liveTurnActive = (m: RunMeta): boolean =>
  LIVE_STATUSES.has(m.status) && LIVE_PHASES.includes(m.phase ?? "");
