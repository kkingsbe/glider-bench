import type { FlightPath } from "../home/types";
import { bestRun } from "./outline";
import { noDesign, type TableRow } from "./table";
import type { Cell } from "./types";

/** Room left of 0 m and right of the ruler's end, px. */
export const PAD = 12;
/** Altitude scale, px per metre. */
const ALT = 5.4;
/** The ground's distance from the bottom of a strip, px. */
export const GROUND = 9;

export interface Flight {
  broke: boolean;
  /** Distance and altitude, metres. */
  points: [number, number][];
}

export const toFlights = (paths: readonly FlightPath[] | undefined): Flight[] =>
  (paths ?? [])
    .filter((f) => (f.points?.length ?? 0) > 1)
    .map((f) => ({ broke: !!f.structural_failure, points: f.points! }));

/** Where a distance lands on a plate `width` px wide whose ruler ends at `maxM`. */
export const metreScale =
  (maxM: number, width: number) =>
  (m: number): number =>
    PAD + (Math.max(-2, m) / maxM) * (width - 2 * PAD);

/** The distances the ruler names. */
export function rulerTicks(maxM: number, width: number): number[] {
  const step = width < 300 ? 20 : 10;
  return Array.from({ length: Math.floor(maxM / step) + 1 }, (_, i) => i * step);
}

/** Lines get fainter as a row has more of them, so sixty don't merge into a block. */
export const trailOpacity = (flights: number): number =>
  Math.max(0.16, Math.min(0.5, 5 / Math.max(1, flights)));

export function trailPath(f: Flight, x: (m: number) => number, ground: number): string {
  return `M${f.points.map(([d, z]) => `${x(d).toFixed(1)} ${(ground - z * ALT).toFixed(1)}`).join("L")}`;
}

export type Landing =
  { kind: "cross" } | { kind: "mark"; at: number; spread: [number, number] | null };

/** Where the row's number stands on the ground, or a cross when it has no valid design. */
export function landing(cell: Cell, x: (m: number) => number, width: number): Landing {
  if (noDesign(cell)) return { kind: "cross" };
  const pm = cell.plus_minus_m;
  return {
    kind: "mark",
    at: x(cell.mean_m),
    spread: pm
      ? [x(Math.max(0, cell.mean_m - pm)), Math.min(width - 2, x(cell.mean_m + pm))]
      : null,
  };
}

/** The runs whose test flights the plate draws: those of the sorted class that could fly any. */
export function flownRuns(rows: readonly TableRow[], column: number): string[] {
  const runs = rows.flatMap((r) => r.cells[column]?.runs ?? []);
  return [...new Set(runs.filter((r) => r.flight_budget).map((r) => r.run_id))];
}

/** The runs whose gliders are on the page: the best of each row in the sorted class, and all of an opened row. */
export function shownGliders(
  rows: readonly TableRow[],
  column: number,
  open: ReadonlySet<string>,
  allClasses: boolean,
): string[] {
  const best = rows.map((r) => bestRun(r.cells[column]));
  const inOpenRows = rows
    .filter((r) => open.has(r.setup))
    .flatMap((r) => (allClasses ? r.cells : [r.cells[column]]))
    .flatMap((cell) => cell?.runs.map((r) => r.run_id) ?? []);
  return [...new Set([...best, ...inOpenRows])].filter((id) => id !== null);
}
