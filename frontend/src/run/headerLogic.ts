// What the run page's header says, as data. Pure.

import {
  costView,
  fmtMetres,
  modeLabel,
  modelConfigLines,
  modelConfigSummary,
  modelName,
  startingLabel,
} from "../lib/format";
import { isArchivedRun } from "../lib/benchmark";
import { classToShow } from "../lib/classes";
import type { Flight, Reference, RunMeta, Scorecard } from "./types";

/** The strip's line while the run is in flight. */
export function activityText(m: RunMeta, stopRequested: boolean): string {
  if (stopRequested) return "Stop requested. Finishing the current step.";
  if (m.phase === "loading_model") return "Loading the model with this run's settings";
  if (m.status === "starting") return "Starting the worker";
  switch (m.phase) {
    case "thinking":
      return m.streaming_reasoning
        ? `Thinking · ${m.streaming_reasoning.length.toLocaleString()} characters so far`
        : "Thinking";
    case "responding":
      return "Responding";
    case "tool_running":
      return `Tool · ${m.active_tool || "tool"}${m.active_tool_args ? " " + m.active_tool_args : ""}`;
    case "evaluating":
      return "Scoring the 20 held-out seeds";
    case "idle":
      return "Between turns";
    default:
      return "Working";
  }
}

/** One part of the who-line after the model. `keep`: how long it stays as the header runs out of room (0 stays longest). */
export interface WhoPart {
  cls: "cfg" | "mode" | "start" | "archive" | "ep" | "from";
  text: string;
  keep: number;
  /** A run id this part links to. */
  linkTo: string | null;
}

export interface Who {
  modelText: string;
  parts: WhoPart[];
  /** The id's tooltip: the whole line, whatever is hidden. */
  idTitle: string;
  /** The who-line's tooltip: the endpoint URL and the model settings. */
  whoTitle: string;
  /** Changes when what the who-line says changes. */
  sig: string;
}

/**
 * The who-line after the model, in display order, each with how long it stays. As the header runs out of room whole parts are hidden
 * in this order: endpoint, re-run link, model settings, archive, starting design, mode; the model goes after them and the id is the last to shorten.
 */
export function whoLine(m: RunMeta, runId: string): Who {
  const idText = m.run_id || runId;
  const modelText = modelName(m.model) || "model not detected";
  const mcfg = m.params && m.params.model_config;
  const mcfgSum = modelConfigSummary(mcfg);
  const all: (WhoPart | null)[] = [
    mcfgSum ? { cls: "cfg", text: `settings ${mcfgSum}`, keep: 2, linkTo: null } : null,
    { cls: "mode", text: modeLabel(m.mode), keep: 0, linkTo: null },
    {
      cls: "start",
      text: `v${m.design_version ?? 1} · ${classToShow(m.construction_class) ? `${classToShow(m.construction_class)} · ` : ""}${startingLabel(m.starting_design)}`,
      keep: 1,
      linkTo: null,
    },
    // scored under an older benchmark version: kept for reading, not comparable with current runs
    isArchivedRun(m.benchmark_version)
      ? { cls: "archive", text: "Archive", keep: 1.5, linkTo: null }
      : null,
    {
      cls: "ep",
      text: m.endpoint ? `endpoint ${m.endpoint}` : m.base_url || "",
      keep: 4,
      linkTo: null,
    },
    // queued with Run again: links back to its source while that run is still there (outlasts the endpoint)
    m.copied_from
      ? {
          cls: "from",
          text: `re-run of ${m.copied_from}`,
          keep: 3,
          linkTo: m.copied_from_exists ? m.copied_from : null,
        }
      : null,
  ];
  const parts = all.filter((p): p is WhoPart => !!p && !!p.text);
  const whoTitle = [
    m.base_url || "",
    mcfgSum ? `Model settings\n${modelConfigLines(mcfg).join("\n")}` : "",
  ]
    .filter(Boolean)
    .join("\n\n");
  return {
    modelText,
    parts,
    idTitle: `${idText}\n${[modelText, ...parts.map((p) => p.text)].join(" · ")}`,
    whoTitle,
    sig: [modelText, ...parts.map((p) => `${p.text}${p.linkTo ? "\u0002" : ""}`)].join("\u0001"),
  };
}

export interface Lead {
  /** "score": the primary score; "best": a provisional best test flight. */
  kind: "score" | "best";
  label: string;
  figure: string;
  /** The line beside it: the reference design's score, or the flight's number and wind. */
  ref: { name: string; text: string } | null;
}

/** The figure that leads the numbers: the primary score once there is one, else the best test flight so far. */
export function leadFigure(
  scorecard: Scorecard | null,
  reference: Reference | null,
  flights: readonly Flight[],
): Lead | null {
  const sc = scorecard && scorecard.valid ? (scorecard.primary_score_m ?? null) : null;
  if (sc != null) {
    const ref = reference && reference.primary_score_m != null ? reference : null;
    return {
      kind: "score",
      label: "Primary score",
      figure: fmtMetres(sc),
      ref: ref
        ? { name: ref.name ? ref.name + " " : "", text: `${fmtMetres(ref.primary_score_m)} m` }
        : null,
    };
  }
  let best: Flight | null = null;
  for (const f of flights)
    if (f.x_land_m != null && isFinite(f.x_land_m) && (!best || f.x_land_m > best.x_land_m))
      best = f;
  if (!best) return null;
  return {
    kind: "best",
    label: "Best test flight",
    figure: best.x_land_m.toFixed(1),
    ref: { name: "", text: `#${best.index} ${String(best.wind).replace(/_/g, " ")}` },
  };
}

export function costParts(c: RunMeta["cost"]): {
  text: string;
  title: string;
  known: boolean;
  basis: string;
} {
  const v = costView(c);
  const basis = c && c.basis === "energy" ? "electricity" : c && c.basis === "api" ? "API" : "";
  return { ...v, basis };
}

/** The elapsed seconds now: a live run counts on from the last update, any other shows what was recorded. */
export function elapsedNow(
  base: number | null | undefined,
  live: boolean,
  sinceMs: number,
): number {
  const b = base || 0;
  return live ? b + sinceMs / 1000 : b;
}

/** The text of the failure box, or "" when the run did not fail. */
export function errorText(m: RunMeta): string {
  if (m.status !== "failed" && m.status !== "interrupted") return "";
  return (
    m.error ||
    (m.status === "interrupted"
      ? "The worker stopped sending heartbeats before it finished. It was probably closed or crashed. The transcript and flights it recorded are kept below."
      : "No error text was recorded.")
  );
}

/**
 * How many parts of the who-line show, counting the model: 0 = none, 1 = the model alone (it may end in an ellipsis while 9 characters or more
 * of it show), n+1 = the model and the first n parts. `widths` are the parts' natural widths, most needed first; the least needed leave first.
 */
export function whoLevel(
  avail: number,
  modelW: number,
  widths: readonly number[],
  minModel: number,
): number {
  let n = widths.length;
  let total = modelW + widths.reduce((a, b) => a + b, 0);
  while (n > 0 && total > avail) total -= widths[--n]!;
  return total <= avail ? n + 1 : avail >= Math.min(modelW, minModel) ? 1 : 0;
}
