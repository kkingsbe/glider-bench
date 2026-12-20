export interface CostPoint {
  id: string;
  cost: number;
  score: number;
}

/**
 * Points of the score-vs-cost frontier as a step path for `curve: "step-after"`: sorted by cost,
 * each point holds its score until the next point's cost, then jumps. The last step is carried to
 * `xEnd` so the frontier reaches the edge of the plot. Ids not in `frontier` are ignored.
 */
export function paretoSteps(
  points: readonly CostPoint[],
  frontier: readonly string[],
  xEnd?: number,
): { cost: number; score: number }[] {
  const keep = new Set(frontier);
  const on = points
    .filter((p) => keep.has(p.id))
    .sort((a, b) => a.cost - b.cost || b.score - a.score);
  const out = on.map((p) => ({ cost: p.cost, score: p.score }));
  const last = out[out.length - 1];
  if (last && xEnd !== undefined && xEnd > last.cost) out.push({ cost: xEnd, score: last.score });
  return out;
}
