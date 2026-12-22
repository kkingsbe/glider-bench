// Wind is told by shape, never by colour: colour roles are reserved (live, break, ok).
// The geometry here is the one source of both the standalone WindMark (React) and the symbols the charts hand to Plot.dot.

export type WindShape = "circle" | "diamond" | "square" | "triangle" | "ring" | "bar";

const WIND_SHAPES: readonly WindShape[] = [
  "circle",
  "diamond",
  "square",
  "triangle",
  "ring",
  "bar",
];
const KNOWN_WINDS: Record<string, WindShape> = {
  calm: "circle",
  light_breeze: "diamond",
  crosswind: "square",
  gusty: "triangle",
  // the held-out seeds' regimes, by the test wind each is closest to
  mild_axial: "diamond",
  gusty_turbulence: "triangle",
};
const shapeCache = new Map<string, WindShape>();

/** The mark for a wind regime: the four known ones have their own; any other name gets a ring or a bar, stably by its name. */
export function windShape(wind: string | null | undefined): WindShape {
  const w = String(wind || "calm");
  const known = KNOWN_WINDS[w];
  if (known) return known;
  let shape = shapeCache.get(w);
  if (!shape) {
    let h = 0;
    for (const ch of w) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    shape = WIND_SHAPES[4 + (h % 2)] ?? "bar";
    shapeCache.set(w, shape);
  }
  return shape;
}

export type WindPart =
  | { kind: "circle"; cx: number; cy: number; r: number }
  | { kind: "ring"; cx: number; cy: number; r: number }
  | { kind: "path"; d: string }
  | { kind: "rect"; x: number; y: number; width: number; height: number };

/** A wind mark centred on (cx, cy) with half-size r, as the element it is drawn with. */
export function windPart(
  wind: string | null | undefined,
  cx: number,
  cy: number,
  r: number,
): WindPart {
  switch (windShape(wind)) {
    case "circle":
      return { kind: "circle", cx, cy, r };
    case "diamond":
      return {
        kind: "path",
        d: `M${cx},${cy - r * 1.25}L${cx + r * 1.25},${cy}L${cx},${cy + r * 1.25}L${cx - r * 1.25},${cy}Z`,
      };
    case "square":
      return { kind: "rect", x: cx - r * 0.9, y: cy - r * 0.9, width: r * 1.8, height: r * 1.8 };
    case "triangle":
      return {
        kind: "path",
        d: `M${cx},${cy - r * 1.2}L${cx + r * 1.15},${cy + r * 0.9}L${cx - r * 1.15},${cy + r * 0.9}Z`,
      };
    case "ring":
      return { kind: "ring", cx, cy, r: r * 0.8 };
    default:
      return { kind: "rect", x: cx - r * 1.1, y: cy - r * 0.35, width: r * 2.2, height: r * 0.7 };
  }
}

/** The part of a d3 path context the symbols use. */
export interface PathContext {
  moveTo(x: number, y: number): void;
  lineTo(x: number, y: number): void;
  arc(x: number, y: number, r: number, a0: number, a1: number, ccw?: boolean): void;
  closePath(): void;
}

/** What Plot.dot takes as a custom `symbol`: draw(context, size), size being the dot's area (pi r^2). */
export interface WindSymbol {
  draw(context: PathContext, size: number): void;
}

const polygon = (c: PathContext, pts: readonly (readonly [number, number])[]) => {
  pts.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
  c.closePath();
};

const SYMBOLS: Record<WindShape, WindSymbol> = {
  circle: {
    draw(c, size) {
      const r = Math.sqrt(size / Math.PI);
      c.moveTo(r, 0);
      c.arc(0, 0, r, 0, 2 * Math.PI);
      c.closePath();
    },
  },
  diamond: {
    draw(c, size) {
      const r = Math.sqrt(size / Math.PI) * 1.25;
      polygon(c, [
        [0, -r],
        [r, 0],
        [0, r],
        [-r, 0],
      ]);
    },
  },
  square: {
    draw(c, size) {
      const r = Math.sqrt(size / Math.PI) * 0.9;
      polygon(c, [
        [-r, -r],
        [r, -r],
        [r, r],
        [-r, r],
      ]);
    },
  },
  triangle: {
    draw(c, size) {
      const r = Math.sqrt(size / Math.PI);
      polygon(c, [
        [0, -r * 1.2],
        [r * 1.15, r * 0.9],
        [-r * 1.15, r * 0.9],
      ]);
    },
  },
  // the legacy ring is a 1.6 px stroke at 0.8 r: here the same band as a filled annulus (outer clockwise, inner counter-clockwise leaves the hole)
  ring: {
    draw(c, size) {
      const r = Math.sqrt(size / Math.PI) * 0.8;
      c.moveTo(r + 0.8, 0);
      c.arc(0, 0, r + 0.8, 0, 2 * Math.PI);
      c.closePath();
      c.moveTo(r - 0.8, 0);
      c.arc(0, 0, r - 0.8, 0, 2 * Math.PI, true);
      c.closePath();
    },
  },
  bar: {
    draw(c, size) {
      const r = Math.sqrt(size / Math.PI);
      polygon(c, [
        [-r * 1.1, -r * 0.35],
        [r * 1.1, -r * 0.35],
        [r * 1.1, r * 0.35],
        [-r * 1.1, r * 0.35],
      ]);
    },
  },
};

export const windSymbol = (shape: WindShape): WindSymbol => SYMBOLS[shape];
