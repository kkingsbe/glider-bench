/** Placing words in a chart. `width` measures a text in px, so these run without a browser. */
type Measurer = (text: string) => number;

/**
 * Up to two lines, broken before a " · " part, else after a hyphen or a space; the last is cut if it
 * still doesn't fit.
 */
export function wrapText(text: string, max: number, width: Measurer): string[] {
  if (width(text) <= max) return [text];
  // A setting stays whole: the latest break between parts that lets both lines fit.
  const settings = text.split(" · ");
  for (let i = settings.length - 1; i > 0; i--) {
    const lines = [settings.slice(0, i).join(" · "), settings.slice(i).join(" · ")];
    if (lines.every((l) => width(l) <= max)) return lines;
  }
  const parts = text.split(/(?<=[-\s])/);
  let first = "";
  while (parts.length && width(first + parts[0]!) <= max) first += parts.shift()!;
  // A line doesn't open with the dot between two parts.
  let rest = parts.join("").replace(/^· /, "");
  if (width(rest) > max) {
    while (rest.length > 1 && width(`${rest}…`) > max) rest = rest.slice(0, -1);
    rest += "…";
  }
  return first ? [first.trim(), rest] : [rest];
}

/** An SVG path through the points. */
export const path = (ps: readonly (readonly [number, number])[]) =>
  `M${ps.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join("L")}`;

/** Boxes along a line, for names to keep clear of. */
export function along(points: readonly (readonly [number, number])[]): Box[] {
  return points.slice(1).flatMap(([x1, y1], i) => {
    const [x0, y0] = points[i]!;
    // Close enough that the boxes meet, on a step's upright too.
    const n = Math.ceil(Math.max(Math.abs(x1 - x0) / 10, Math.abs(y1 - y0) / 8)) + 1;
    return Array.from({ length: n + 1 }, (_, k) => {
      const x = x0 + ((x1 - x0) * k) / n;
      const y = y0 + ((y1 - y0) * k) / n;
      return { x0: x - 6, x1: x + 6, y0: y - 4, y1: y + 4 };
    });
  });
}

/** Moves labels of height `h`, centred on `y`, apart and into [top, bottom], keeping their order. */
export function spread(
  labels: readonly { y: number; h: number }[],
  top: number,
  bottom: number,
): number[] {
  const order = labels.map((_, i) => i).sort((a, b) => labels[a]!.y - labels[b]!.y);
  const ys = labels.map((l) => l.y);
  const gap = (a: number, b: number) => (labels[a]!.h + labels[b]!.h) / 2;
  for (let round = 0; round < 60; round++) {
    for (let j = 1; j < order.length; j++) {
      const [a, b] = [order[j - 1]!, order[j]!];
      const over = gap(a, b) - (ys[b]! - ys[a]!);
      if (over > 0) {
        ys[a]! -= over / 2;
        ys[b]! += over / 2;
      }
    }
  }
  let edge = top;
  for (const i of order) {
    ys[i] = Math.max(ys[i]!, edge + labels[i]!.h / 2);
    edge = ys[i]! + labels[i]!.h / 2;
  }
  edge = bottom;
  for (const i of [...order].reverse()) {
    ys[i] = Math.min(ys[i]!, edge - labels[i]!.h / 2);
    edge = ys[i]! - labels[i]!.h / 2;
  }
  return ys;
}

export interface Box {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

const overlap = (a: Box, b: Box) =>
  Math.max(0, Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0)) *
  Math.max(0, Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0));

/** The first of `spots` with the least of it over something taken or outside `frame`. */
export function freeSpot(spots: readonly Box[], taken: readonly Box[], frame: Box): Box {
  const outside = (b: Box) =>
    Math.max(0, frame.x0 - b.x0) +
    Math.max(0, b.x1 - frame.x1) +
    Math.max(0, frame.y0 - b.y0) +
    Math.max(0, b.y1 - frame.y1);
  const cost = (b: Box) => taken.reduce((sum, t) => sum + overlap(b, t), 0) + 40 * outside(b);
  return spots.reduce((best, b) => (cost(b) < cost(best) - 0.5 ? b : best));
}

/** Where the name of a horizontal line at `y` can stand: over it from left to right, then under it. */
export function lineSpots(y: number, w: number, h: number, frame: Box): Box[] {
  const room = Math.max(0, frame.x1 - frame.x0 - w - 12);
  return [y - 3 - h, y + 4].flatMap((y0) =>
    [0, 1, 0.5, 0.25, 0.75].map((part) => {
      const x0 = frame.x0 + 6 + room * part;
      return { x0, y0, x1: x0 + w, y1: y0 + h };
    }),
  );
}

/** Where the name of a point can stand: beside it, over or under it, then further up. */
export function dotSpots(x: number, y: number, w: number, h: number): Box[] {
  const at = (x0: number, y0: number): Box => ({ x0, y0, x1: x0 + w, y1: y0 + h });
  return [
    at(x + 9, y - h / 2),
    at(x - 9 - w, y - h / 2),
    ...[-9 - h, 9, -24 - h, -39 - h, -54 - h].flatMap((dy) => [
      at(x - w / 2, y + dy),
      at(x + 4, y + dy),
      at(x - 4 - w, y + dy),
    ]),
  ];
}

const covered = (a: Box, taken: readonly Box[]) => taken.reduce((sum, t) => sum + overlap(a, t), 0);
const padded = (b: Box): Box => ({ ...b, x0: b.x0 - APART, x1: b.x1 + APART });

/** The box of a point of radius `r`. */
export const square = (x: number, y: number, r: number): Box => ({
  x0: x - r,
  y0: y - r,
  x1: x + r,
  y1: y + r,
});

/** How far a point is from a box, px. */
const gap = (p: { cx: number; cy: number }, b: Box) =>
  Math.hypot(Math.max(b.x0 - p.cx, 0, p.cx - b.x1), Math.max(b.y0 - p.cy, 0, p.cy - b.y1));

/** Beside, over and under a point, then further off; those further off get a tie. */
const spotsFor = (x: number, y: number, w: number, h: number): Box[] => [
  ...dotSpots(x, y, w, h),
  ...[24, 44, 66, 90].flatMap((d) =>
    [
      [x + d, y - d / 2 - h],
      [x - d - w, y - d / 2 - h],
      [x + d, y + d / 2],
      [x - d - w, y + d / 2],
      [x - w / 2, y - d - 40 - h],
      [x - w / 2, y + d],
    ].map(([x0, y0]) => ({ x0: x0!, y0: y0!, x1: x0! + w, y1: y0! + h })),
  ),
];

/** Every place a little way off a point, for a name that may stand nowhere further. */
function around(p: Point, w: number, h: number): Box[] {
  const out: Box[] = [];
  for (let y0 = p.cy - h - 12; y0 <= p.cy + 12; y0 += 3) {
    for (let x0 = p.cx - w - 12; x0 <= p.cx + 12; x0 += 3) {
      const b = { x0, y0, x1: x0 + w, y1: y0 + h };
      if (gap(p, b) <= 12) out.push(b);
    }
  }
  return out;
}

export interface Point {
  setup: string;
  name: string;
  cx: number;
  cy: number;
  /** Distance, m: the best of the points on the line is named first. */
  y: number;
  /** On the line of best value. */
  front: boolean;
}

export interface Name {
  words: string[];
  spot: Box;
  shown: boolean;
}

/** The least between two names on the same height, px. */
const APART = 8;

/**
 * The names of a chart's points, 14 px a line. Those on the line of best value come first, the best of
 * them first, then the marked model's: these are always shown, standing wherever there is room. The
 * rest are named beside their own point, over nothing, or not at all. No two names, nor a name and one
 * of the words already there, come closer than 8 px on the same height.
 */
export function placeNames(
  points: readonly Point[],
  o: {
    width: Measurer;
    /** The widest a name may be before it wraps, px. */
    max: number;
    /** What no name may cover: the points. */
    hard: readonly Box[];
    /** Words already in the chart. */
    words: readonly Box[];
    /** The chart's lines and shapes: a grey name may not cover them, the others had better not. */
    lines: readonly Box[];
    /** What any name had better not cover. */
    soft: readonly Box[];
    /** Every name stays in here. */
    frame: Box;
    marked: string | null;
  },
): Map<string, Name> {
  const taken = o.words.map(padded);
  const inside = (b: Box) =>
    b.x0 >= o.frame.x0 && b.x1 <= o.frame.x1 && b.y0 >= o.frame.y0 && b.y1 <= o.frame.y1;
  const order = [
    ...points.filter((p) => p.front).sort((a, b) => b.y - a.y),
    ...points.filter((p) => !p.front && p.setup === o.marked),
    ...points.filter((p) => !p.front && p.setup !== o.marked),
  ];
  const names = new Map<string, Name>();
  for (const p of order) {
    const must = p.front || p.setup === o.marked;
    const words = wrapText(p.name, o.max, o.width);
    const w = Math.max(...words.map(o.width));
    const h = 14 * words.length;
    const rivals = points.filter((q) => q !== p);
    const rivalOf = (b: Box) => Math.min(Infinity, ...rivals.map((q) => gap(q, b)));
    const spots = spotsFor(p.cx, p.cy, w, h).filter(inside);
    // A grey model is named beside its own point or not at all.
    const near = must
      ? spots
      : [
          ...spots.filter((b) => overlap(b, square(p.cx, p.cy, 18)) > 0),
          ...around(p, w, h).filter(inside),
        ];
    let best: Box | null = null;
    let cost = Infinity;
    near.forEach((b, i) => {
      if (covered(b, o.hard) + covered(b, taken) > 0) return;
      if (!must && covered(b, o.lines) > 0) return;
      // A name has to be nearer its own point than another's, or it reads as the other model's.
      const own = gap(p, b);
      const rival = rivalOf(b);
      if (own <= 12 && rival < own + 2) return;
      // The usual places first, in their order; among the others, the closest.
      const usual = i < spots.length ? i * 6 : 200 + own * 6;
      const c = covered(b, o.soft) + covered(b, o.lines) + usual + (rival < 8 ? 200 : 0);
      if (c < cost) [best, cost] = [b, c];
    });
    // A name that must show takes the best place in the whole chart, off the other names.
    if (!best && must) {
      for (let y0 = o.frame.y0; y0 + h <= o.frame.y1; y0 += 4) {
        for (let x0 = o.frame.x0; x0 + w <= o.frame.x1; x0 += 4) {
          const b = { x0, y0, x1: x0 + w, y1: y0 + h };
          if (covered(b, taken) > 0) continue;
          const own = gap(p, b);
          const c =
            40 * covered(b, o.hard) +
            covered(b, o.soft) +
            covered(b, o.lines) +
            8 * own +
            (rivalOf(b) < own + 2 ? 400 : 0);
          if (c < cost) [best, cost] = [b, c];
        }
      }
    }
    const spot: Box = best ?? spots[0] ?? square(p.cx, p.cy, 1);
    // Only a chart with no room at all leaves a name that must show on top of another.
    const shown = must || best !== null;
    if (shown) taken.push(padded(spot));
    names.set(p.setup, { words, spot, shown });
  }
  return names;
}
