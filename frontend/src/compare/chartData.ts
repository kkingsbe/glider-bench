import { leaderOf, type TableRow } from "./table";
import type { Cell } from "./types";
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
}
export interface Dot extends Drawn {
  x: number;
  y: number;
}

function cellsOf(rows: readonly TableRow[], column: number): (Drawn & { cell: Cell })[] {
  const leader = leaderOf(rows, column);
  return rows.flatMap((r) => {
    const cell = r.cells[column];
    return cell ? [{ setup: r.setup, name: r.name, lead: r.setup === leader, cell }] : [];
  });
}

/** A line per setup of the class, and how many have none because their test flights weren't recorded. */
export function improvementLines(
  rows: readonly TableRow[],
  column: number,
): { lines: Line[]; missing: number } {
  const all = cellsOf(rows, column);
  const lines = all.flatMap(({ cell, ...who }): Line[] => {
    if (!cell.curve?.length) return [];
    const at = (flying: boolean) =>
      cell.curve!.filter((p) => p.flying === flying).map((p): Point => [p.flights, p.score_m]);
    const flown = at(true);
    const after = at(false);
    // The curve only has the checkpoints. The last change comes with the last flight, between two of them.
    const last = Math.max(...cell.runs.map((r) => r.flights_used ?? 0));
    if (after.length && last > (flown.at(-1)?.[0] ?? 0)) flown.push([last, cell.mean_m]);
    const from = flown.at(-1);
    return [{ ...who, flown, held: after.length && from ? [from, ...after] : after }];
  });
  return { lines, missing: all.length - lines.length };
}

const VALUE: Record<Measure, (c: Cell) => number | null> = {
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
    return x !== null && x > 0 ? [{ ...who, x, y: cell.mean_m }] : [];
  });
  return { dots, missing: all.length - dots.length };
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
