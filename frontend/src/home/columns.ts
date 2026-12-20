/** The runs table's columns, and the pure arithmetic that fits them to the wrapper's width. */
import { modelName } from "../legacy/format.js";
import type { Run } from "./types";

export type ColumnKey =
  | "pick"
  | "run"
  | "model"
  | "status"
  | "flights"
  | "turns"
  | "sig"
  | "score"
  | "median"
  | "breaks"
  | "elapsed"
  | "cost"
  | "updated";

export type SortValue = string | number | null | undefined;

export interface Column {
  key: ColumnKey;
  label: string;
  /** Right-aligned numeric column: sorts best-first. */
  num?: boolean;
  sort?: (r: Run) => SortValue;
}

const costUsd = (r: Run): number | null =>
  r.cost && r.cost.usd != null && ["complete", "lower_bound"].includes(r.cost.status ?? "")
    ? r.cost.usd
    : null;

export const COLUMNS: readonly Column[] = [
  { key: "pick", label: "" },
  { key: "run", label: "Run", sort: (r) => r.run_id.toLowerCase() },
  { key: "model", label: "Model · mode", sort: (r) => modelName(r.model).toLowerCase() },
  { key: "status", label: "Status", sort: (r) => r.status },
  { key: "flights", label: "Flights", num: true, sort: (r) => r.flights_used },
  { key: "turns", label: "Turns", num: true, sort: (r) => r.turn },
  { key: "sig", label: "Flights and held-out landings, 0–50 m" },
  { key: "score", label: "Primary score", num: true, sort: (r) => r.primary_score_m },
  { key: "median", label: "Median", num: true, sort: (r) => r.median_distance_m },
  { key: "breaks", label: "Breaks", num: true, sort: (r) => r.structural_failure_rate },
  { key: "elapsed", label: "Elapsed", num: true, sort: (r) => r.elapsed_s },
  { key: "cost", label: "Cost", num: true, sort: costUsd },
  { key: "updated", label: "Updated", num: true, sort: (r) => r.updated_at },
];

export const COL = Object.fromEntries(COLUMNS.map((c, i) => [c.key, i])) as Record<
  ColumnKey,
  number
>;

/* ---------------- column fitting ---------------- */

/** Cell padding either side of the plot (regular tier: 14 left, so the Turns sort arrow hanging in the gutter clears the ruler; 8 right). */
export const SIG_PAD = 22;
/** Compact tier (wrapper narrower than the regular minimum sum): tighter cell padding, 4.48 px/m plot. */
export const SIG_PAD_C = 12;
export const SIG_MIN_C = 224;
/** Plot width: 6.16 px/m at the narrowest, 18 px/m at the widest. */
export const SIG_MIN = 308;
export const SIG_MID = 600;
export const SIG_MAX = 900;

/** Minimum widths, 1357 px (numeric headers hang their sort arrow in the gutter, 12 px clear of the next label); surplus goes to the signature column first. */
export const COL_WIDTHS: readonly number[] = [
  28,
  174,
  150,
  120,
  58,
  54,
  SIG_MIN + SIG_PAD,
  92,
  64,
  60,
  67,
  86,
  74,
];
/** Compact minimums, 1142 px; surplus restores Run/Model, then the plot, then the rest, so 1357 px lands exactly on COL_WIDTHS. */
export const COL_WIDTHS_C: readonly number[] = [
  28,
  160,
  128,
  116,
  52,
  40,
  SIG_MIN_C + SIG_PAD_C,
  80,
  56,
  50,
  54,
  80,
  62,
];

const sum = (a: readonly number[]) => a.reduce((x, y) => x + y, 0);
export const MIN_SUM = sum(COL_WIDTHS);
export const MIN_SUM_C = sum(COL_WIDTHS_C);

/** A wrapper narrower than this does not pin its first two columns. */
export const PIN_MIN = 520;

export interface Fit {
  widths: number[];
  /** The tight tier: the wrapper is narrower than the regular minimum sum. */
  compact: boolean;
  /** Plot width in px (the signature column minus its cell padding). */
  plot: number;
}

/**
 * Column widths for a wrapper `avail` px wide. Regular tier: the first 64 px keep run ids and
 * model names whole, then the plot grows to 600, then the numeric columns take up to 14 px
 * each, then the rest goes to the plot (cap 900), and the remainder to Run, Model and Status.
 * Compact tier: below the regular minimum sum; under its own 1142 px the wrapper scrolls.
 */
export function fitColumns(avail: number): Fit {
  const compact = avail < MIN_SUM;
  const pad = compact ? SIG_PAD_C : SIG_PAD;
  const w = (compact ? COL_WIDTHS_C : COL_WIDTHS).slice();
  if (compact) {
    let extra = avail - sum(w);
    const give = (i: number, to: number) => {
      const d = Math.max(0, Math.min(extra, to - w[i]!));
      w[i]! += d;
      extra -= d;
    };
    give(COL.run, COL_WIDTHS[COL.run]!);
    give(COL.model, COL_WIDTHS[COL.model]!);
    give(COL.sig, SIG_MIN + pad);
    for (let i = 0; i < w.length; i++) if (i !== COL.sig) give(i, COL_WIDTHS[i]!);
    if (extra > 0) w[COL.sig]! += extra; // a few px left between the two tiers
  } else {
    let extra = Math.max(0, avail - MIN_SUM);
    const first = Math.min(extra, 64); // the first 64 px keep run ids and model names whole
    w[COL.run]! += Math.round((first * 36) / 64);
    w[COL.model]! += first - Math.round((first * 36) / 64);
    extra -= first;
    const toSig1 = Math.min(extra, SIG_MID - SIG_MIN); // the plot grows to its first stop
    w[COL.sig]! += toSig1;
    extra -= toSig1;
    const numCols = [
      COL.flights,
      COL.turns,
      COL.score,
      COL.median,
      COL.breaks,
      COL.elapsed,
      COL.cost,
      COL.updated,
    ];
    const toNum = Math.min(14, Math.floor(extra / numCols.length)); // then the numeric columns each take up to 14 px (the same for all)
    for (const i of numCols) w[i]! += toNum;
    extra -= toNum * numCols.length;
    const toSig2 = Math.min(extra, SIG_MAX - SIG_MID); // then all of the rest goes to the plot, up to its cap, before Run/Model/Status
    w[COL.sig]! += toSig2;
    extra -= toSig2;
    const run = Math.floor(extra * 0.45);
    const model = Math.floor(extra * 0.35);
    const status = Math.floor(extra * 0.2);
    w[COL.run]! += run + (extra - run - model - status); // rounding remainder goes to Run
    w[COL.model]! += model;
    w[COL.status]! += status;
  }
  return { widths: w, compact, plot: w[COL.sig]! - pad };
}

/* ---------------- sort, filter, selection ---------------- */

export interface SortState {
  key: ColumnKey;
  dir: 1 | -1;
}

/** Header click: numbers start best-first, text A–Z; the third click restores the server order. */
export function nextSort(cur: SortState | null, key: ColumnKey): SortState | null {
  const col = COLUMNS.find((c) => c.key === key);
  if (!col?.sort) return cur;
  const first: 1 | -1 = col.num ? -1 : 1;
  if (!cur || cur.key !== key) return { key, dir: first };
  if (cur.dir === first) return { key, dir: first === 1 ? -1 : 1 };
  return null;
}

/** Stable sort; missing values last in either direction. */
export function sortRuns(rows: readonly Run[], sort: SortState | null): Run[] {
  if (!sort) return rows.slice();
  const col = COLUMNS.find((c) => c.key === sort.key);
  const get = col?.sort;
  if (!get) return rows.slice();
  const dir = sort.dir;
  return rows
    .map((r, i) => [r, i] as const)
    .sort(([a, ai], [b, bi]) => {
      const va = get(a);
      const vb = get(b);
      const na = va == null;
      const nb = vb == null;
      if (na || nb) return na === nb ? ai - bi : na ? 1 : -1;
      if (va < vb) return -dir;
      if (va > vb) return dir;
      return ai - bi;
    })
    .map(([r]) => r);
}

const norm = (s: unknown) => String(s ?? "").toLowerCase();

/** `needle` is the trimmed, lower-cased filter text. */
export function filterRuns(
  rows: readonly Run[],
  needle: string,
  modeLabel: (mode: string) => string,
): Run[] {
  if (!needle) return rows.slice();
  return rows.filter((r) =>
    [r.run_id, r.model, modelName(r.model), r.mode, modeLabel(r.mode), r.status, r.endpoint].some(
      (v) => norm(v).includes(needle),
    ),
  );
}

/** Rows that are shown and selected and can go (finished or interrupted); live and queued rows are left alone. */
export function deletableIds(shown: readonly Run[], selected: ReadonlySet<string>): string[] {
  return shown.filter((r) => selected.has(r.run_id) && r.can_delete).map((r) => r.run_id);
}
