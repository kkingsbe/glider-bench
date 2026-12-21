// Scale helpers shared by the run page's charts: tick steps, range padding, nearest frame.

/** A 1-2-5 step giving about `target` ticks over `span`. */
export function niceStep(span: number, target = 5): number {
  const raw = span / target;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const n = raw / mag;
  return (n < 1.5 ? 1 : n < 3.5 ? 2 : n < 7.5 ? 5 : 10) * mag;
}

/**
 * niceStep, then coarsened until neighbouring ticks are at least minPx apart on screen
 * (px = length of the axis in pixels, span = the data range it shows). Only ever coarsens:
 * where the old step already clears minPx the result is the old step.
 */
export function stepForPx(span: number, target: number, px: number, minPx: number): number {
  let s = niceStep(span, target);
  for (let guard = 0; guard < 8 && (s * px) / span < minPx; guard++) {
    const mag = Math.pow(10, Math.floor(Math.log10(s * 1.0001)));
    const m = Math.round(s / mag);
    s = (m < 2 ? 2 : m < 5 ? 5 : 10) * mag;
  }
  return s;
}

/** The multiples of `step` inside [lo, hi] (a hair of slack at the top). */
export function ticksIn(lo: number, hi: number, step: number): number[] {
  const out: number[] = [];
  const k0 = Math.ceil(lo / step);
  for (let k = k0; k * step <= hi + 1e-6; k++) out.push(k * step + 0);
  return out;
}

/** The finite extent of `values`, widened to a visible span and padded 6% each side; (0, 1) when nothing is finite. */
export function paddedRange(values: Iterable<number | null | undefined>): [number, number] {
  let lo = Infinity;
  let hi = -Infinity;
  for (const v of values) {
    if (typeof v !== "number" || !Number.isFinite(v)) continue;
    if (v < lo) lo = v;
    if (v > hi) hi = v;
  }
  if (!isFinite(lo)) {
    lo = 0;
    hi = 1;
  }
  if (hi - lo < 1e-4) {
    lo -= 0.5;
    hi += 0.5;
  }
  const pad = (hi - lo) * 0.06;
  return [lo - pad, hi + pad];
}

/** The index of the frame whose time is nearest to `t`; frames are in time order. */
export function nearestFrame(times: readonly number[], t: number): number {
  if (!times.length) return 0;
  let lo = 0;
  let hi = times.length - 1;
  while (lo < hi) {
    const m = (lo + hi) >> 1;
    if ((times[m] ?? 0) < t) lo = m + 1;
    else hi = m;
  }
  if (lo > 0 && Math.abs((times[lo - 1] ?? 0) - t) < Math.abs((times[lo] ?? 0) - t)) lo--;
  return Math.max(0, Math.min(times.length - 1, lo));
}
