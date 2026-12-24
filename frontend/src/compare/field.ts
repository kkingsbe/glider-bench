/**
 * What the landing field shows, worked out without a browser: how far it reaches, where a landing
 * goes, who stands where and which model is marked.
 */
import { leaderOf, noDesign, type TableRow } from "./table";
import type { Landing } from "./types";

/** How far the field reaches to each side, whole metres. */
const NARROWEST = 4;
const WIDEST = 13;

/**
 * Enough for 95% of the landings in the table on show, over all its classes, so that the field
 * keeps its height when the class changes.
 */
export function fieldReach(rows: readonly TableRow[]): number {
  const sides = rows
    .flatMap((r) => r.cells.flatMap((c) => c?.runs.flatMap((run) => run.landings) ?? []))
    .map((l) => Math.abs(l.y_m))
    .sort((a, b) => a - b);
  const most = sides[Math.ceil(sides.length * 0.95) - 1] ?? 0;
  return Math.min(WIDEST, Math.max(NARROWEST, Math.ceil(most)));
}

export interface Standing {
  setup: string;
  name: string;
  /** Metres; null when no run of the model has a valid design. */
  score: number | null;
}

/** The class's models, best first: the first `limit` of them, and how many more there are. */
export function standings(
  rows: readonly TableRow[],
  column: number,
  limit: number,
): { shown: Standing[]; more: number } {
  const all = rows
    .flatMap((r) => {
      const cell = r.cells[column];
      return cell ? [{ setup: r.setup, name: r.name, cell }] : [];
    })
    .sort((a, b) => b.cell.mean_m - a.cell.mean_m || a.name.localeCompare(b.name));
  return {
    shown: all.slice(0, limit).map(({ setup, name, cell }) => ({
      setup,
      name,
      score: noDesign(cell) ? null : cell.mean_m,
    })),
    more: Math.max(0, all.length - limit),
  };
}

/** The line under standings that don't hold every model. "" when they do. */
export const moreText = (more: number): string => (more ? `and ${more} more` : "");

/**
 * The model pointed at, else the one kept, else the leader; never one without a run in the class.
 * A kept one that is missing here is not forgotten, so it is marked again on the way back.
 */
export function markedSetup(
  rows: readonly TableRow[],
  column: number,
  pointed: string | null,
  kept: string | null,
): string | null {
  const has = (setup: string | null) =>
    setup !== null && rows.some((r) => r.setup === setup && r.cells[column]);
  if (has(pointed)) return pointed;
  return has(kept) ? kept : leaderOf(rows, column);
}

/** One px-per-metre for both directions, the thrower at the left and distance to the right. */
export interface Geometry {
  width: number;
  /** The plot's height; the ruler hangs below it. */
  height: number;
  /** Px per metre, along and across. */
  px: number;
  /** Where the scale ends, metres. */
  end: number;
  phone: boolean;
  x(m: number): number;
  /** `m` is the distance off the centre line, left positive. */
  y(m: number): number;
}

/** Below the plot: the rule, its numbers and its title, px. */
export const RULER = 44;
/** The window's share the whole field may take. */
const TALL = 0.62;
/** The strip's height on a phone. */
const PHONE_PLOT = 130;

export function fieldGeometry(o: {
  width: number;
  windowHeight: number;
  /** The field's distance from the top of the document. */
  top: number;
  /** The end of the scale: the table's `maxM`. */
  end: number;
  reach: number;
  /** The standings' height, px. */
  standings: number;
  phone: boolean;
}): Geometry {
  const left = o.phone ? 14 : 32;
  // Room after the end for the last number and the arrowheads.
  const right = o.phone ? 16 : 32;
  const px = (o.width - left - right) / o.end;
  let height = PHONE_PLOT;
  if (!o.phone) {
    // The ruler stays in the window.
    const cap = Math.min(TALL * o.windowHeight, o.windowHeight - o.top - 8) - RULER;
    // Twice the standings keeps them above the centre line, where the tracks leave the thrower.
    const least = Math.max(300, 2 * o.standings + 16);
    height = Math.round(Math.max(least, Math.min(2 * o.reach * px + 24, cap)));
  }
  return {
    width: o.width,
    height,
    px,
    end: o.end,
    phone: o.phone,
    x: (m) => left + m * px,
    y: (m) => height / 2 - m * px,
  };
}

export interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

export const overlaps = (a: Box, b: Box, gap = 6): boolean =>
  a.left < b.left + b.width + gap &&
  b.left < a.left + a.width + gap &&
  a.top < b.top + b.height + gap &&
  b.top < a.top + a.height + gap;

export const holds = (box: Box, x: number, y: number): boolean =>
  x >= box.left && x <= box.left + box.width && y >= box.top && y <= box.top + box.height;

type Where = Pick<Landing, "x_m" | "y_m">;

const within = (v: number, size: number) => Math.min(size - 6, Math.max(6, v));

/** A landing's px, moved onto the edge when it is off the field: what the number keeps clear of. */
export const markPoint = (geo: Geometry, l: Where): [x: number, y: number] => [
  within(geo.x(l.x_m), geo.width),
  within(geo.y(l.y_m), geo.height),
];

export interface LandingSpot {
  /** A dot's middle, or an arrowhead's tip. */
  x: number;
  y: number;
  /** Which way an arrowhead points; null for a dot. */
  arrow: "up" | "down" | "left" | "right" | null;
}

/** A dot where a flight came down, or an arrowhead on the edge it went past. */
export function landingSpot(geo: Geometry, l: Where): LandingSpot {
  const x = geo.x(l.x_m);
  const y = geo.y(l.y_m);
  const [along, across] = markPoint(geo, l);
  // Past the end of the scale, not only past the window: the ruler says nothing out there.
  if (l.x_m > geo.end + 0.5) return { x: geo.width - 2, y: across, arrow: "right" };
  if (x < 3) return { x: 2, y: across, arrow: "left" };
  if (y < 3) return { x: along, y: 1, arrow: "up" };
  if (y > geo.height - 3) return { x: along, y: geo.height - 1, arrow: "down" };
  return { x, y, arrow: null };
}
