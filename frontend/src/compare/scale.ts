import type { Group, MeasureKey } from "./types";
import { measureDef } from "./measures";

const ceilTo = (v: number, step: number) => Math.ceil(v / step) * step;

/** Upper end of the metre scale every panel shares: 50 m, or more if something landed farther. */
export function metreMax(groups: readonly Group[]): number {
  let hi = 50;
  for (const g of groups) {
    if (g.reference) hi = Math.max(hi, g.reference.score_m);
    if (g.starter) hi = Math.max(hi, g.starter.score_m);
    for (const r of g.runs) {
      hi = Math.max(hi, r.score_m);
      for (const s of r.seed_scores_m ?? []) hi = Math.max(hi, s);
      for (const x of Object.values(r.regimes)) hi = Math.max(hi, x.mean_distance_m ?? 0);
    }
  }
  return ceilTo(hi, 10);
}

/** Ticks every 10 m (every 5 m when the whole scale is short). */
export function metreTicks(max: number): number[] {
  const step = max <= 30 ? 5 : 10;
  const out: number[] = [];
  for (let m = 0; m <= max; m += step) out.push(m);
  return out;
}

/** Largest flight count on any group's efficiency axis (at least 1). */
export function flightsMax(groups: readonly Group[]): number {
  let hi = 1;
  for (const g of groups) for (const c of g.checkpoints) hi = Math.max(hi, c);
  return hi;
}

/** Log-axis domain covering every run and group mean on the page, padded a little. */
export function costDomain(groups: readonly Group[], key: MeasureKey): [number, number] | null {
  const def = measureDef(key);
  const vals: number[] = [];
  for (const g of groups) {
    for (const r of g.runs) {
      const v = def.run(r);
      if (v != null) vals.push(v);
    }
    for (const m of g.models) {
      const v = def.mean(m);
      if (v != null) vals.push(v);
    }
  }
  if (!vals.length) return null;
  const lo = Math.min(...vals);
  const hi = Math.max(...vals);
  return lo === hi ? [lo / 2, hi * 2] : [lo / 1.35, hi * 1.35];
}

/** 1-2-5 tick values inside a log domain, thinned until at most `maxN` remain (powers of ten at the least). */
export function logTicks(lo: number, hi: number, maxN = 7): number[] {
  if (!(lo > 0) || !(hi > lo)) return [];
  const pick = (mults: number[]) => {
    const out: number[] = [];
    for (let e = Math.floor(Math.log10(lo)) - 1; e <= Math.ceil(Math.log10(hi)); e++) {
      for (const m of mults) {
        const v = Number((m * 10 ** e).toPrecision(12));
        if (v >= lo && v <= hi) out.push(v);
      }
    }
    return out;
  };
  for (const mults of [[1, 1.5, 2, 3, 5, 7], [1, 2, 5], [1, 3], [1]]) {
    const t = pick(mults);
    if (t.length >= 2 && t.length <= maxN) return t;
  }
  const t = pick([1]);
  if (t.length >= 2)
    return t.length <= maxN ? t : t.filter((_, i) => i % Math.ceil(t.length / maxN) === 0);
  // Narrow domain with no power of ten inside: fall back to its two ends.
  return [lo, hi];
}
