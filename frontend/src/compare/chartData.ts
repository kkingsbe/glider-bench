import { leaderOf, type TableRow } from "./table";
import type { Cell, CellRun, CurvePoint } from "./types";
import type { Measure } from "./view";

export type Point = [x: number, y: number];

interface Drawn {
  setup: string;
  name: string;
  /** The best setup of the class, drawn bright. */
  lead: boolean;
}
export interface Line extends Drawn {
  /** Up to the last test flight of the run that flew longest: test flights, distance. */
  flown: Point[];
  /** From there to the budget, when the design no longer changes. Empty when every flight was used. */
  held: Point[];
  /** Each repeat run's own line, built as the average's is. Empty for a model with one run. */
  runs: Pick<Line, "flown" | "held">[];
}
export interface Dot extends Drawn {
  x: number;
  y: number;
  /** Each repeat run with the figure recorded and a valid design: the figure, the distance. */
  runs: Point[];
  /** The figures of the repeat runs without a valid design. */
  invalid: number[];
  /** Half the 95% interval, m; null below three runs. */
  plusMinus: number | null;
}

function cellsOf(rows: readonly TableRow[], column: number): (Drawn & { cell: Cell })[] {
  const leader = leaderOf(rows, column);
  return rows.flatMap((r) => {
    const cell = r.cells[column];
    return cell ? [{ setup: r.setup, name: r.name, lead: r.setup === leader, cell }] : [];
  });
}

/**
 * A curve as a solid and a dashed part. `last` is the last test flight and `end` the distance of the
 * design held after it: the curve only has the checkpoints, and that flight falls between two.
 */
function curveParts(curve: CurvePoint[], last: number, end: number): Pick<Line, "flown" | "held"> {
  const at = (flying: boolean) =>
    curve.filter((p) => p.flying === flying).map((p): Point => [p.flights, p.score_m]);
  const flown = at(true);
  const after = at(false);
  if (after.length && last > (flown.at(-1)?.[0] ?? 0)) flown.push([last, end]);
  const from = flown.at(-1);
  return { flown, held: after.length && from ? [from, ...after] : after };
}

/** A line per setup of the class, and how many have none because their test flights weren't recorded. */
export function improvementLines(
  rows: readonly TableRow[],
  column: number,
): { lines: Line[]; missing: number } {
  const all = cellsOf(rows, column);
  const lines = all.flatMap(({ cell, ...who }): Line[] => {
    if (!cell.curve?.length) return [];
    const last = Math.max(...cell.runs.map((r) => r.flights_used ?? 0));
    const runs =
      cell.runs.length < 2
        ? []
        : cell.runs.flatMap((r) =>
            r.curve?.length ? [curveParts(r.curve, r.flights_used ?? 0, r.score_m)] : [],
          );
    return [{ ...who, ...curveParts(cell.curve, last, cell.mean_m), runs }];
  });
  return { lines, missing: all.length - lines.length };
}

const VALUE: Record<Measure, (c: Cell | CellRun) => number | null> = {
  time: (c) => c.wall_s,
  tokens: (c) => c.tokens,
  usd: (c) => c.usd,
};

/** A point per setup of the class, and how many have none because the figure is missing. */
export function costDots(
  rows: readonly TableRow[],
  column: number,
  measure: Measure,
): { dots: Dot[]; missing: number } {
  const all = cellsOf(rows, column);
  const dots = all.flatMap(({ cell, ...who }): Dot[] => {
    const x = VALUE[measure](cell);
    if (x === null || x <= 0) return [];
    // A model with one run is its own point.
    const singles = (cell.runs.length < 2 ? [] : cell.runs).flatMap((r) => {
      const v = VALUE[measure](r);
      return v !== null && v > 0 ? [{ v, run: r }] : [];
    });
    return [
      {
        ...who,
        x,
        y: cell.mean_m,
        runs: singles.filter((s) => s.run.valid).map((s): Point => [s.v, s.run.score_m]),
        invalid: singles.filter((s) => !s.run.valid).map((s) => s.v),
        plusMinus: cell.plus_minus_m,
      },
    ];
  });
  return { dots, missing: all.length - dots.length };
}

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

const decades = (from: number, to: number) =>
  Array.from({ length: to - from + 1 }, (_, i) =>
    [1, 2, 5].map((m) => Number(`${m}e${from + i}`)),
  ).flat();

const HOUR = 3600;
const TICKS: Record<Measure, number[]> = {
  time: [1, 2, 5, 10, 20, 30, 60, 120, 300, 600, 1200, 1800].concat(
    [1, 2, 5, 10, 24, 48, 100, 200, 500].map((h) => h * HOUR),
  ),
  tokens: decades(2, 10),
  usd: decades(-5, 5),
};

/** A log axis with room on both sides of its values, also when there is one value or all are the same. */
export function logAxis(
  values: readonly number[],
  measure: Measure,
): { lo: number; hi: number; ticks: number[] } {
  const lo = Math.min(...values) / 1.6;
  const hi = Math.max(...values) * 1.6;
  return { lo, hi, ticks: TICKS[measure].filter((t) => t >= lo && t <= hi) };
}

export function tickText(v: number, measure: Measure): string {
  if (measure === "usd") return `$${v >= 0.01 && v < 1 ? v.toFixed(2) : v}`;
  if (measure === "tokens") return v < 1e5 ? `${v / 1000}K` : `${v / 1e6}M`;
  return v < 60 ? `${v} s` : v < HOUR ? `${v / 60} min` : `${v / HOUR} h`;
}
