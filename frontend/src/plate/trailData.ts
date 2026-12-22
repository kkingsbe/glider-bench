// Test-flight trails as data: downsampling, break events, the scene's bounds, and the order and weight each trail is drawn in. Pure.

import type { Paths } from "../run/types";
import type { BreakAt, BreakEvent, FlightIn, PlateFrame, PlateReplay, TrailFlight } from "./types";

export const ceil5 = (v: number): number => Math.ceil(v / 5) * 5;

/** Downsample frames to at most `max` [x, altitude] points; always keeps the last frame. */
export function framesToPoints(
  frames: readonly { x: number; z: number }[],
  max = 110,
): [number, number][] {
  const n = frames.length;
  const step = Math.max(1, Math.ceil(n / max));
  const pts: [number, number][] = [];
  for (let i = 0; i < n; i += step) pts.push([frames[i]!.x, frames[i]!.z]);
  const last = frames[n - 1]!;
  const lp = pts[pts.length - 1];
  if (!lp || lp[0] !== last.x || lp[1] !== last.z) pts.push([last.x, last.z]);
  return pts;
}

function eventList(ev: unknown): Record<string, unknown>[] {
  if (Array.isArray(ev)) return ev as Record<string, unknown>[];
  const inner = (ev as { events?: unknown } | null | undefined)?.events;
  return Array.isArray(inner) ? (inner as Record<string, unknown>[]) : [];
}

/** The structural failures in a flight payload, earliest first. */
export function breakEvents(replay: { events?: unknown } | null | undefined): BreakEvent[] {
  const out: BreakEvent[] = [];
  for (const ev of eventList(replay?.events)) {
    if ((ev.event || ev.type) === "structural_failure") {
      out.push({
        t: Number(ev.t_s ?? ev.t ?? 0),
        component: (ev.component as string | undefined) || null,
        detached: (ev.detached as string[] | undefined) || [],
      });
    }
  }
  return out.sort((a, b) => a.t - b.t);
}

/** The components that are broken or have come off by time `t`. */
export function brokenAt(events: readonly BreakEvent[], t: number): Set<string> {
  const broken = new Set<string>();
  for (const ev of events)
    if (ev.t <= t && ev.component) {
      broken.add(ev.component);
      for (const id of ev.detached) broken.add(id);
    }
  return broken;
}

/** Index of the point nearest (x, z), or -1 for none. */
export function nearestPoint(points: readonly (readonly number[])[], x: number, z: number): number {
  let bi = -1;
  let bd = Infinity;
  for (let i = 0; i < points.length; i++) {
    const d = (points[i]![0]! - x) ** 2 + (points[i]![1]! - z) ** 2;
    if (d < bd) {
      bd = d;
      bi = i;
    }
  }
  return bi;
}

/** A trail from a full flight payload: its downsampled path and the first break. */
export function trailFromPayload(f: TrailFlight, payload: PlateReplay): TrailFlight {
  const frames: PlateFrame[] = payload.frames || [];
  const points = frames.length ? framesToPoints(frames) : [];
  let breakAt: BreakAt | null = null;
  const be = breakEvents(payload);
  if (be.length && frames.length) {
    const fr = frames.find((q) => q.t >= be[0]!.t) || frames[frames.length - 1]!;
    breakAt = { x: fr.x, z: fr.z, t: be[0]!.t, component: be[0]!.component };
  }
  return { ...f, points, breakAt };
}

/**
 * The trails to draw: from the paths summary when there is one, else from the flights list (points arrive later, by fetch).
 * A trail already fetched in full is kept where the summary cannot place a break, or has no path at all.
 */
export function normaliseTrails(
  paths: Paths | null | undefined,
  flights: readonly FlightIn[],
  prior: readonly TrailFlight[],
): TrailFlight[] {
  const list: TrailFlight[] = [];
  if (paths && Array.isArray(paths.flights)) {
    for (const f of paths.flights as FlightIn[]) {
      const known = prior.find((t) => t.index === f.index && t.points.length && t.fromFetch);
      const pts = f.points || [];
      const bp = f.break_index != null ? pts[f.break_index] : null;
      const fromPaths: BreakAt | null = bp
        ? { x: bp[0], z: bp[1], t: null, component: f.break_component }
        : null;
      list.push(
        known && !fromPaths && (f.structural_failure || !pts.length)
          ? { ...f, points: known.points, breakAt: known.breakAt, fromFetch: true }
          : { ...f, points: pts, breakAt: fromPaths },
      );
    }
  } else {
    for (const f of flights) {
      const known = prior.find((t) => t.index === f.index && t.fromFetch);
      list.push(
        known || {
          index: f.index,
          wind: f.wind,
          x_land_m: f.x_land_m,
          structural_failure: !!f.structural_failure,
          break_component: f.break_component,
          points: [],
          breakAt: null,
        },
      );
    }
  }
  list.sort((a, b) => a.index - b.index);
  return list;
}

/** Whether a trail still needs its full telemetry: no paths at all, or a break the summary cannot place. */
export const needsDetails = (t: TrailFlight, hasPaths: boolean): boolean =>
  (!hasPaths && !t.fromFetch) || (!!t.structural_failure && !t.breakAt && !t.fromFetch);

export interface Geo {
  xMin: number;
  xMax: number;
  maxAlt: number;
  ref: number | null;
}

/** The scene's extent: ground length, deepest overshoot, tallest flight and the reference distance. */
export function computeGeo(trails: readonly TrailFlight[], paths: Paths | null | undefined): Geo {
  let xMin = 0;
  let xMax = 35;
  let maxAlt = 4;
  for (const t of trails) {
    xMax = Math.max(xMax, t.x_land_m);
    xMin = Math.min(xMin, t.x_land_m);
    for (const p of t.points) {
      xMax = Math.max(xMax, p[0]);
      xMin = Math.min(xMin, p[0]);
      maxAlt = Math.max(maxAlt, p[1]);
    }
  }
  const score = paths?.reference?.primary_score_m;
  const ref = typeof score === "number" && Number.isFinite(score) ? score : null;
  if (ref != null) xMax = Math.max(xMax, ref * 1.03);
  return {
    xMax: ceil5(xMax + 0.01),
    xMin: xMin < -0.01 ? -ceil5(-xMin + 0.01) : 0,
    maxAlt,
    ref,
  };
}

/** The points of a trail as x, altitude, 0 triples (altitude clamped at the ground). */
export function trailPositions(
  points: readonly (readonly number[])[],
  from = 0,
  to = points.length - 1,
): number[] {
  const out: number[] = [];
  for (let i = from; i <= to; i++) out.push(points[i]![0]!, Math.max(0, points[i]![1]!), 0);
  return out;
}

export type ColourRole = "ink" | "old" | "brk";

export interface TrailStyle {
  role: ColourRole;
  width: number;
  order: number;
  /** Home only. */
  opacity?: number;
}

export const bestTrail = (trails: readonly TrailFlight[]): TrailFlight | null =>
  trails.reduce<TrailFlight | null>(
    (m, t) => (t.x_land_m > (m ? m.x_land_m : -Infinity) ? t : m),
    null,
  );

/** Home: a long exposure. Flights are bone ink at low opacity so overlaps build up; the best and the latest are full strength, breaks stay red. */
export const HOME_OLD_ALPHA = { dark: 0.48, light: 0.42 };
export function homeTrailStyle(
  t: TrailFlight,
  latest: number,
  best: TrailFlight | null,
  lightPlate: boolean,
): TrailStyle {
  const isLatest = t.index === latest;
  const isBest = !!best && t.index === best.index;
  let role: ColourRole = "ink";
  let width = 1.5;
  let opacity = lightPlate ? HOME_OLD_ALPHA.light : HOME_OLD_ALPHA.dark;
  let order = 1;
  if (isLatest) {
    width = 2.4;
    opacity = 1;
    order = 4;
  } else if (isBest) {
    width = 2;
    opacity = 1;
    order = 3;
  }
  if (t.structural_failure) {
    role = "brk";
    opacity = 1;
    if (!isLatest) {
      width = Math.max(width, 1.6);
      order = Math.max(order, 2);
    }
  }
  return { role, width, order, opacity };
}

/** Run page: the selected flight is heaviest, the latest (test flights only) next; breaks stay red. */
export function detailTrailStyle(
  t: TrailFlight,
  latest: number | null,
  selectedIndex: number | null,
): TrailStyle {
  const selected = t.index === selectedIndex;
  const isLatest = t.index === latest;
  return {
    role: t.structural_failure ? "brk" : selected || isLatest ? "ink" : "old",
    width: selected ? 2.4 : isLatest ? 1.8 : 1.2,
    order: selected ? 3 : isLatest ? 2 : 1,
  };
}
