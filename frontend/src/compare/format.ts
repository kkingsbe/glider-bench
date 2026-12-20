import { fmtMetres, fmtPercent, fmtUsd } from "../legacy/format.js";
import type { ModelGroup } from "./types";

export const metres = (v: number | null | undefined, digits = 1): string =>
  v == null ? "—" : `${fmtMetres(v, digits)} m`;

export const signed = (v: number, digits = 1): string =>
  `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(digits)}`;

/** "21.4 (16.2 to 26.6)" or "needs 3 runs". */
export function ciText(m: ModelGroup): string {
  const { ci95_low: lo, ci95_high: hi } = m.score;
  return lo == null || hi == null ? "needs 3 runs" : `${fmtMetres(lo, 1)} to ${fmtMetres(hi, 1)}`;
}

/** Mean cost in USD; flags a partial price set ("2 of 3 priced"). */
export function costText(m: ModelGroup): { text: string; note: string | null } {
  const n = m.score.n;
  const usd = m.cost.mean_usd;
  if (usd == null) return { text: "—", note: m.cost.n_priced === 0 ? "no price" : null };
  return {
    text: fmtUsd(usd),
    note: m.cost.n_priced < n ? `${m.cost.n_priced} of ${n} priced` : null,
  };
}

export const pct = fmtPercent;
