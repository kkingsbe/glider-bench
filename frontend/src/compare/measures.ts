import { fmtCount, fmtDuration, fmtUsd } from "../legacy/format.js";
import type { CompareRun, Group, MeasureKey, ModelGroup } from "./types";

export interface MeasureDef {
  key: MeasureKey;
  /** Segmented-control label. */
  label: string;
  /** Axis title, with the unit. */
  axis: string;
  format: (v: number) => string;
  run: (r: CompareRun) => number | null;
  mean: (m: ModelGroup) => number | null;
}

const positive = (v: number | null | undefined): number | null =>
  v != null && Number.isFinite(v) && v > 0 ? v : null;

export const MEASURES: readonly MeasureDef[] = [
  {
    key: "usd",
    label: "USD",
    axis: "Cost per run, USD (log scale)",
    format: fmtUsd,
    run: (r) => positive(r.cost.usd),
    mean: (m) => positive(m.cost.mean_usd),
  },
  {
    key: "tokens",
    label: "Tokens",
    axis: "Tokens per run (log scale)",
    format: fmtCount,
    run: (r) => positive(r.cost.tokens),
    mean: (m) => positive(m.cost.mean_tokens),
  },
  {
    key: "llm_s",
    label: "Model time",
    axis: "Model seconds per run (log scale)",
    format: fmtDuration,
    run: (r) => positive(r.cost.llm_s),
    mean: (m) => positive(m.cost.mean_llm_s),
  },
  {
    key: "wall_s",
    label: "Wall clock",
    axis: "Wall-clock time per run (log scale)",
    format: fmtDuration,
    run: (r) => positive(r.cost.wall_s),
    mean: (m) => positive(m.cost.mean_wall_s),
  },
];

export const measureDef = (key: MeasureKey): MeasureDef =>
  MEASURES.find((m) => m.key === key) ?? (MEASURES[0] as MeasureDef);

/** How many runs on the page carry this measure. */
export function measureCount(groups: readonly Group[], key: MeasureKey): number {
  const def = measureDef(key);
  let n = 0;
  for (const g of groups) for (const r of g.runs) if (def.run(r) != null) n++;
  return n;
}

/**
 * USD unless no run on the page has a price; then wall-clock, which every finished run has.
 * `fellBack` tells the page to say why.
 */
export function defaultMeasure(groups: readonly Group[]): { key: MeasureKey; fellBack: boolean } {
  if (measureCount(groups, "usd") > 0) return { key: "usd", fellBack: false };
  const order: MeasureKey[] = ["wall_s", "llm_s", "tokens"];
  const key = order.find((k) => measureCount(groups, k) > 0) ?? "wall_s";
  return { key, fellBack: true };
}

/** Runs of a group that cannot be placed on the chosen cost axis. */
export function runsLacking(group: Group, key: MeasureKey): CompareRun[] {
  const def = measureDef(key);
  return group.runs.filter((r) => def.run(r) == null);
}

/** One-line reason a run has no USD figure, from its cost status. */
export function lackReason(run: CompareRun, key: MeasureKey): string {
  if (key !== "usd") return "not recorded";
  switch (run.cost.status) {
    case "untracked":
      return "cost not tracked for this endpoint";
    case "unpriced":
      return "model has no price set";
    case "unknown":
      return "cost unknown";
    default:
      return "not recorded";
  }
}
