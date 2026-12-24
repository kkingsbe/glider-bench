/** The line of best value on the distance chart. */
import type { Dot } from "../src/compare/chartData";

/**
 * The models that no other model beats on both distance and the figure across, cheapest first.
 * A model is beaten by one that costs no more and flies no less, and is better in one of the two.
 * A model that scored 0 is never on the line, or failing fast would count as good value.
 */
export function paretoFront(dots: readonly Dot[]): Dot[] {
  const byCost = dots.filter((d) => d.y > 0).sort((a, b) => a.x - b.x || b.y - a.y);
  const front: Dot[] = [];
  for (const d of byCost) {
    const last = front.at(-1);
    if (!last || d.y > last.y || (d.y === last.y && d.x === last.x)) front.push(d);
  }
  return front;
}
