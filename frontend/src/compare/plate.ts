import type { FlightPath } from "../home/types";
import { bestRun, isDrawn, plateScale, type Drawing, type Gliders } from "./outline";
import { noDesign, type TableRow } from "./table";
import type { Cell } from "./types";

/** Room left of 0 m and right of the ruler's end, px. */
export const PAD = 12;
/** A model's strip, px, the same on every screen. */
export const STRIP = 71;
/** The ground's distance from the bottom of a strip, px. Ticks stand on it, the interval lies under it. */
export const GROUND = 14;
/** Flights: px per metre of height up to the knee, then ever closer to the top of the strip. */
const ALT = 5.4;
const KNEE_M = 7;
/** The band a glider stays inside: clear of the top edge and of the ticks, px. */
export const CRAFT_TOP = 3;
export const CRAFT_ABOVE_GROUND = 8;
const CRAFT_MAX = 44;

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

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

/**
 * A test flight from the side. Heights are true up to the knee; what flew higher is bent in under
 * the top edge instead of being cut off by it.
 */
export function trailPath(f: Flight, x: (m: number) => number, ground: number): string {
  const knee = KNEE_M * ALT;
  const room = ground - 2 - knee;
  const up = (z: number) =>
    z <= KNEE_M ? z * ALT : knee + room * (1 - Math.exp(-((z - KNEE_M) * ALT) / room));
  return `M${f.points.map(([d, z]) => `${x(d).toFixed(1)} ${(ground - up(z)).toFixed(1)}`).join("L")}`;
}

export interface Tick {
  /** The middle of a 1 px line, on a whole pixel. */
  at: number;
  broke: boolean;
}

/**
 * Every scored landing of the cell's valid runs, the broken ones last so their red isn't buried.
 * One past either end stands at that end.
 */
export function landingTicks(cell: Cell, x: (m: number) => number, width: number): Tick[] {
  return cell.runs
    .filter((r) => r.valid)
    .flatMap((r) => r.landings)
    .map((l) => ({ at: Math.floor(clamp(x(l.x_m), PAD, width - PAD)) + 0.5, broke: l.broke }))
    .sort((a, b) => Number(a.broke) - Number(b.broke));
}

/** Lighter as a row has more of them. */
export const tickOpacity = (ticks: number): number => clamp(20 / ticks, 0.34, 0.8);

/** How far a glider's drawing reaches along its length (across the strip) and its span (up it), m. */
export function extent(g: Drawing): { long: number; wide: number } {
  const points = g.shapes.flatMap((s) => s.points);
  const range = (v: number[]) => Math.max(...v) - Math.min(...v);
  return { long: range(points.map((p) => p[1])), wide: range(points.map((p) => p[0])) };
}

/** One scale for the class's strips, px per metre, so that its largest glider fits whole in its band. */
export function craftScale(rows: readonly TableRow[], column: number, gliders: Gliders): number {
  const sizes = rows.flatMap((r) => {
    const g = gliders[bestRun(r.cells[column]) ?? ""];
    if (!isDrawn(g)) return [];
    const { long, wide } = extent(g);
    return [long, wide];
  });
  if (!sizes.length) return 0;
  return Math.min(plateScale(rows, column, gliders), CRAFT_MAX / Math.max(...sizes));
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
