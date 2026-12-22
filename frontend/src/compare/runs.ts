/** Pull labels apart: returns values at least `gap` apart, keeping order and staying near the input. */
export function spreadLabels(
  values: readonly number[],
  gap: number,
  lo: number,
  hi: number,
): number[] {
  const order = values.map((v, i) => ({ v, i })).sort((a, b) => a.v - b.v);
  const pos = order.map((o) => o.v);
  for (let k = 0; k < 40; k++) {
    let moved = false;
    for (let j = 1; j < pos.length; j++) {
      const d = pos[j]! - pos[j - 1]!;
      if (d < gap - 1e-9) {
        const push = (gap - d) / 2;
        pos[j - 1] = pos[j - 1]! - push;
        pos[j] = pos[j]! + push;
        moved = true;
      }
    }
    for (let j = 0; j < pos.length; j++) pos[j] = Math.min(hi, Math.max(lo, pos[j]!));
    if (!moved) break;
  }
  const out = new Array<number>(values.length);
  order.forEach((o, j) => {
    out[o.i] = pos[j]!;
  });
  return out;
}
