/** Placing words in a chart. `width` measures a text in px, so these run without a browser. */
type Measurer = (text: string) => number;

/** Up to two lines, broken after a hyphen or a space; the last is cut if it still doesn't fit. */
export function wrapText(text: string, max: number, width: Measurer): string[] {
  if (width(text) <= max) return [text];
  const parts = text.split(/(?<=[-\s])/);
  let first = "";
  while (parts.length && width(first + parts[0]!) <= max) first += parts.shift()!;
  let rest = parts.join("");
  if (width(rest) > max) {
    while (rest.length > 1 && width(`${rest}…`) > max) rest = rest.slice(0, -1);
    rest += "…";
  }
  return first ? [first.trim(), rest] : [rest];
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
