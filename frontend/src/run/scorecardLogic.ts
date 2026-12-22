// Pure pieces of the scorecard panel and the dock.

import type { EvalReplay, Scorecard } from "./types";

export interface ReplayLink {
  url: string;
  /** The whole name, as the tooltip. */
  full: string;
  /** "best 20" / "median 16" / "worst 13" stay whole; the seed name after it is what gives way (ellipsis) when the links share one row. */
  key: string | null;
  rest: string | null;
}

export function replayLink(r: EvalReplay): ReplayLink {
  const full = r.name.replace(/\.html$/, "").replace(/_/g, " ");
  const m = /^(\S+ \d+)(?: (.*))?$/.exec(full);
  return { url: r.url, full, key: m ? (m[1] ?? null) : null, rest: m ? (m[2] ?? null) : null };
}

/** "surface:wing:left" -> "wing left". */
export const breakName = (component: string): string =>
  component.replace(/^surface:/, "").replace(/:/g, " ");

/** The empty panel's wording when there is no scorecard. */
export function noScoreWords(status: string): string {
  return status === "failed" || status === "stopped" || status === "interrupted"
    ? `This run ${status === "failed" ? "failed" : status === "stopped" ? "was stopped" : "was interrupted"} before the 20 held-out seeds were flown, so there is no primary score.`
    : "The 20 held-out wind seeds are flown when the run submits or finishes. The scorecard appears here by itself.";
}

/** The 3D view's wording when there are no held-out flights to show. */
export function noHeldOutWords(status: string, sc: Scorecard | null): string {
  if (sc && !sc.valid) return "The final design was not valid, so no held-out flights were flown.";
  return status === "failed" ||
    status === "stopped" ||
    status === "interrupted" ||
    status === "completed"
    ? "This run ended before its held-out flights were flown."
    : "The held-out flights are flown when the run submits or finishes. Each one appears here as it lands.";
}

/** What the page announces when the score arrives. */
export const scoreWords = (sc: Scorecard | null | undefined, fmt: (n: number) => string): string =>
  sc && sc.valid && sc.primary_score_m != null ? `Primary score ${fmt(sc.primary_score_m)} m.` : "";

/** The summary band of a panel narrower than this draws a shorter landing rule. */
export const COMPACT_RULE_BELOW = 640;
export const ruleHeight = (panelWidth: number): { height: number; compact: boolean } =>
  panelWidth < COMPACT_RULE_BELOW ? { height: 44, compact: true } : { height: 54, compact: false };

export type DockTab = "progression" | "telemetry" | "scorecard" | "yaml";

export const DOCK_TABS: { id: DockTab; label: string }[] = [
  { id: "progression", label: "Flight progression" },
  { id: "telemetry", label: "Flight telemetry" },
  { id: "scorecard", label: "Scorecard" },
  { id: "yaml", label: "design.yaml" },
];

/** The splitter's limits and default (a fraction of the viewport column's height). */
export const SPLIT = {
  KEY: "mc-run-split",
  MIN_VIEW: 220,
  MIN_DOCK: 160,
  DEFAULT: 0.64,
  MIN_FRAC: 0.2,
  MAX_FRAC: 0.9,
} as const;

export const clampFrac = (f: number): number =>
  Math.max(SPLIT.MIN_FRAC, Math.min(SPLIT.MAX_FRAC, f));

/** The saved fraction, or the default when it is missing or out of range. */
export function parseFrac(raw: string | null): number {
  const v = raw == null ? NaN : parseFloat(raw);
  return v > 0.2 && v < 0.9 ? v : SPLIT.DEFAULT;
}

/** The viewport's height in px for a fraction of `total` (the column less the splitter), never starving either side. */
export const viewHeight = (frac: number, total: number): number =>
  Math.round(Math.max(SPLIT.MIN_VIEW, Math.min(total - SPLIT.MIN_DOCK, frac * total)));
