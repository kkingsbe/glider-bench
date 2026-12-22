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
