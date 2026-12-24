/**
 * Where the number stands. Home is at the top, right of its line; it slides along the top to keep
 * clear of the marked flights, and only then drops to the bottom or crosses the line. A number
 * that cuts flights in half misreports them, and one that hops about is restless.
 */
import { holds, overlaps, type Box, type Geometry } from "./field";

type Point = readonly [x: number, y: number];

export interface Spot {
  box: Box;
  /** Left of its score line, lines flush right. */
  left: boolean;
}

export interface Ground {
  geo: Geometry;
  /** The score line's x. */
  at: number;
  /** How far under the centre line the glider reaches. */
  clear: number;
  /** The number block, its lines together. */
  width: number;
  height: number;
  /** What each line cuts away, from the block's corner: flush left, then flush right. */
  lines: readonly [readonly Box[], readonly Box[]];
  standings: Box | null;
  /** The marked model's landings and tracks, and everyone else's landings, px. */
  dots: readonly Point[];
  tracks: readonly (readonly Point[])[];
  grey: readonly Point[];
}

/** Distances from the line to try, px: 14 is home. */
const OFFS = [14, ...Array.from({ length: 20 }, (_, i) => 26 + i * 12), 260];
/** More cut track than this, px, and the whole field is searched for a better place. */
const HEAVY = 200;
/** As far from its line as the wider search goes while no landing is at stake, px. */
const FAR = 520;
/** What a place costs before anything it covers, in px of cut track: top before bottom, right first. */
const BOTTOM = 150;
const LEFT = 250;

/** The length of the segment a–b inside the box (Liang and Barsky). */
function inside(a: Point, b: Point, box: Box, dx: number, dy: number): number {
  const x = a[0] - dx;
  const y = a[1] - dy;
  const w = b[0] - a[0];
  const h = b[1] - a[1];
  let from = 0;
  let to = 1;
  for (const [p, q] of [
    [-w, x - box.left],
    [w, box.left + box.width - x],
    [-h, y - box.top],
    [h, box.top + box.height - y],
  ] as const) {
    if (p === 0) {
      if (q < 0) return 0;
      continue;
    }
    const t = q / p;
    if (p < 0) from = Math.max(from, t);
    else to = Math.min(to, t);
    if (from >= to) return 0;
  }
  return (to - from) * Math.hypot(w, h);
}

const grown = (b: Box, by: number): Box => ({
  left: b.left - by,
  top: b.top - by,
  width: b.width + 2 * by,
  height: b.height + 2 * by,
});

/** Whether a full-height line at `x` runs behind the standings. */
export const lineUnder = (x: number, standings: Box | null): boolean =>
  !!standings && x >= standings.left && x <= standings.left + standings.width;

/** A spot as it stands to its line, so that it can be taken again. */
export interface Held {
  left: boolean;
  /** From the line to the block's near edge, px. */
  off: number;
  top: number;
}

export const heldAt = (at: number, { box, left }: Spot): Held => ({
  left,
  off: left ? at - box.left - box.width : box.left - at,
  top: box.top,
});

/**
 * The place the number had, for the block as it now is; null when it collides there: off the
 * field, on the standings, over a marked landing or a flight, or at the top of a line that now
 * runs under the standings. A number that has been given a place keeps it while it can.
 */
export function holdSpot(o: Ground, { left, off, top }: Held): Spot | null {
  const { geo, at, width, height, standings } = o;
  // A block that grew a line moves up by what it would hang over.
  const box = {
    left: left ? at - off - width : at + off,
    top: Math.min(top, geo.height - height - 8),
    width,
    height,
  };
  if (box.left < 8 || box.left + width > geo.width - 8 || box.top < 0) return null;
  if (standings && overlaps(box, standings, 10)) return null;
  if (lineUnder(at, standings) && box.top < geo.height / 2 + o.clear) return null;
  const rooms = o.lines[left ? 1 : 0].map((l) => grown(l, 3));
  const covers = o.dots.some(([x, y]) => rooms.some((r) => holds(r, x - box.left, y - box.top)));
  const cuts = o.tracks.some((t) =>
    t.slice(1).some((b, i) => rooms.some((r) => inside(t[i]!, b, r, box.left, box.top) > 0)),
  );
  return covers || cuts ? null : { box, left };
}

/**
 * The best spot for the block. A covered marked landing or a place on the standings is only
 * taken when nothing else is free.
 */
export function placeNumber(o: Ground): Spot {
  const { geo, at, width, height } = o;
  const top = 12;
  const under = geo.height / 2 + o.clear;
  const bottom = Math.max(under, geo.height - height - 8);
  // A line under the standings has no home at the top: sliding off to clear them would lose it.
  const blocked = lineUnder(at, o.standings);
  // Each side's cut rects, ready grown to the dots' room.
  const rooms = o.lines.map((lines) => ({
    lines,
    covered: lines.map((l) => grown(l, 3)),
    near: lines.map((l) => grown(l, 9)),
  }));

  let best = {
    spot: { box: { left: 8, top: under, width, height }, left: false },
    // Off the standings first; then the cost.
    rank: 2,
    cost: Infinity,
    dots: true,
    cut: Infinity,
  };
  // Each segment's extent, so that one nowhere near a place is passed over at once.
  const segments = o.tracks.flatMap((t) =>
    t.slice(1).map((b, i) => {
      const a = t[i]!;
      return {
        a,
        b,
        left: Math.min(a[0], b[0]),
        right: Math.max(a[0], b[0]),
        top: Math.min(a[1], b[1]),
        bottom: Math.max(a[1], b[1]),
      };
    }),
  );

  const consider = (y: number, left: boolean, off: number) => {
    const box: Box = { left: left ? at - off - width : at + off, top: y, width, height };
    if (box.left < 8 || box.left + width > geo.width - 8) return;
    const rank = o.standings && overlaps(box, o.standings, 10) ? 1 : 0;
    if (rank > best.rank) return;
    const room = rooms[left ? 1 : 0]!;
    let cost = off * 0.15 + (y >= under ? BOTTOM : y - top) + (left ? LEFT : 0);
    const worse = () => rank === best.rank && cost >= best.cost;
    if (worse()) return;
    const hits = (marks: readonly Point[], boxes: readonly Box[]) => {
      let n = 0;
      for (const [px, py] of marks) {
        // No line is wider than the block.
        const u = px - box.left;
        const v = py - y;
        if (u < -15 || u > width + 15 || v < -15 || v > height + 15) continue;
        if (boxes.some((l) => holds(l, u, v))) n++;
      }
      return n;
    };
    // A marked landing under a letter is never worth it, one against a letter hardly ever.
    const near = hits(o.dots, room.near);
    if (near) cost += hits(o.dots, room.covered) * 1e7 + near * 1e5;
    if (worse()) return;
    cost += hits(o.grey, room.covered) * 4;
    let cut = 0;
    for (const t of segments) {
      if (t.right < box.left - 6 || t.left > box.left + width + 6) continue;
      if (t.bottom < y || t.top > y + height) continue;
      let n = 0;
      for (const l of room.lines) n += inside(t.a, t.b, l, box.left, y);
      cut += n;
      cost += n;
      if (worse()) return;
    }
    if (worse()) return;
    best = { spot: { box, left }, rank, cost, dots: near > 0, cut };
  };

  for (const y of blocked ? [bottom] : [top, bottom])
    for (const left of [false, true]) for (const off of OFFS) consider(y, left, off);
  // No clear place in the two rows: look everywhere rather than hide a landing or cut much.
  if (best.dots || best.cut > HEAVY) {
    for (let y = top; y <= geo.height - height - 4; y += 8) {
      if (y + height > geo.height / 2 - o.clear && y < under) continue;
      if (blocked && y < under) continue;
      for (const left of [false, true])
        for (let off = 14; off < (best.dots ? geo.width : FAR); off += 12) consider(y, left, off);
    }
  }
  return best.spot;
}
