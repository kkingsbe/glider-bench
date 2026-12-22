// The materials' surface patterns, made in code from a fixed seed. Pure: `kit.ts` turns them into three.js textures.
// A pattern holds brightness factors about 1, so it works on any colour of the theme and on the red of a break, and fades to the plain
// colour when it is too far away to see. The first axis runs along the part (see the texture coordinates in `partGeometry.ts`).

export type Pattern =
  | "grain-strong"
  | "grain"
  | "grain-faint"
  | "bamboo"
  | "carbon"
  | "speckle"
  | "layers"
  | "layers-coarse"
  | "fibres";

/** No pattern goes further from 1 than this, either way. */
export const MAX_CONTRAST = 0.15;

interface Spec {
  /** The size of one tile in metres, along and across the part. */
  tile: readonly [number, number];
  /** Pixels, along and across. */
  size: readonly [number, number];
  contrast: number;
  draw: (w: number, h: number, seed: number) => Float32Array;
}

/** A hash of a lattice point, 0 to 1. */
function hash(x: number, y: number, seed: number): number {
  let h = (Math.imul(x, 374761393) + Math.imul(y, 668265263) + Math.imul(seed, 1274126177)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
const mod = (a: number, n: number) => ((a % n) + n) % n;

/** Smooth noise on an `nx` by `ny` lattice that wraps round; `x` and `y` run 0 to 1 over the tile. */
function noise(x: number, y: number, nx: number, ny: number, seed: number): number {
  const [px, py] = [x * nx, y * ny];
  const [ix, iy] = [Math.floor(px), Math.floor(py)];
  const ease = (t: number) => t * t * (3 - 2 * t);
  const [fx, fy] = [ease(px - ix), ease(py - iy)];
  const at = (dx: number, dy: number) => hash(mod(ix + dx, nx), mod(iy + dy, ny), seed);
  const top = at(0, 0) + (at(1, 0) - at(0, 0)) * fx;
  const low = at(0, 1) + (at(1, 1) - at(0, 1)) * fx;
  return top + (low - top) * fy;
}

/** Fill a tile from a function of the position in it, 0 to 1 each way. */
function fill(w: number, h: number, f: (x: number, y: number) => number): Float32Array {
  const out = new Float32Array(w * h);
  for (let j = 0; j < h; j++)
    for (let i = 0; i < w; i++) out[j * w + i] = f((i + 0.5) / w, (j + 0.5) / h);
  return out;
}

/** Long streaks: `along` cells along the part and `across` across it, wandering a little. */
const streaks = (along: number, across: number) => (w: number, h: number, seed: number) =>
  fill(w, h, (x, y) => {
    const wander = (noise(x, y, along, 4, seed + 1) - 0.5) * (6 / across);
    return (
      noise(x, y + wander, along, across, seed) +
      0.5 * noise(x, y + wander, along * 2, across * 2, seed + 2)
    );
  });

/** Culm fibres, with the dark ring and pale lip of one node per tile. */
const culm = (w: number, h: number, seed: number) => {
  const fibre = streaks(2, 64)(w, h, seed);
  return fibre.map((v, k) => {
    const mm = (((k % w) + 0.5) / w - 0.5) * 80;
    return 0.5 * v - 1.2 * Math.exp(-((mm / 1.2) ** 2)) + 0.6 * Math.exp(-(((mm - 3) / 1.5) ** 2));
  });
};

/** Packed beads: each has its own shade and is darker where it meets the next. */
const beads = (n: number) => (w: number, h: number, seed: number) =>
  fill(w, h, (x, y) => {
    const [px, py] = [x * n, y * n];
    const [ix, iy] = [Math.floor(px), Math.floor(py)];
    let [near, next, shade] = [9, 9, 0];
    for (let dy = -1; dy <= 1; dy++)
      for (let dx = -1; dx <= 1; dx++) {
        const [cx, cy] = [mod(ix + dx, n), mod(iy + dy, n)];
        const d = Math.hypot(
          ix + dx + 0.15 + 0.7 * hash(cx, cy, seed) - px,
          iy + dy + 0.15 + 0.7 * hash(cx, cy, seed + 1) - py,
        );
        if (d < near) {
          [near, next] = [d, near];
          shade = hash(cx, cy, seed + 2);
        } else if (d < next) next = d;
      }
    return 0.6 * shade + Math.min(0.5, next - near);
  });

/** Print layers: rounded ridges, each a little different, with a groove between them. */
const ridges = (n: number) => (w: number, h: number, seed: number) =>
  fill(w, h, (x) => {
    const layer = Math.floor(x * n);
    return Math.sqrt(Math.sin(Math.PI * (x * n - layer))) + 0.25 * hash(layer, 0, seed);
  });

/** Scattered fibres about a sixth of the tile long, light and dark. */
const strands = (count: number) => (w: number, h: number, seed: number) => {
  const out = new Float32Array(w * h);
  const steps = Math.round(w / 6);
  for (let k = 0; k < count; k++) {
    let [x, y] = [hash(k, 0, seed) * w, hash(k, 1, seed) * h];
    let turn = hash(k, 2, seed) * 2 * Math.PI;
    const bend = (hash(k, 3, seed) - 0.5) * 0.06;
    const tone = k % 2 ? 1 : -1;
    for (let s = 0; s < steps; s++) {
      const [ix, iy] = [Math.floor(x), Math.floor(y)];
      const [fx, fy] = [x - ix, y - iy];
      const put = (dx: number, dy: number, v: number) => {
        out[mod(iy + dy, h) * w + mod(ix + dx, w)]! += v * tone;
      };
      put(0, 0, (1 - fx) * (1 - fy));
      put(1, 0, fx * (1 - fy));
      put(0, 1, (1 - fx) * fy);
      put(1, 1, fx * fy);
      x += Math.cos(turn);
      y += Math.sin(turn);
      turn += bend;
    }
  }
  return out.map((v) => Math.max(-1.5, Math.min(1.5, v)));
};

const grain = streaks(4, 128); // lines about 1 mm apart on a 64 mm tile
const SPECS: Readonly<Record<Pattern, Spec>> = {
  "grain-strong": { tile: [0.256, 0.064], size: [128, 512], contrast: 0.15, draw: grain },
  grain: { tile: [0.256, 0.064], size: [128, 512], contrast: 0.11, draw: grain },
  "grain-faint": { tile: [0.256, 0.064], size: [128, 512], contrast: 0.05, draw: grain },
  bamboo: { tile: [0.08, 0.032], size: [256, 256], contrast: 0.15, draw: culm },
  carbon: { tile: [0.128, 0.016], size: [64, 256], contrast: 0.15, draw: streaks(4, 64) },
  speckle: { tile: [0.048, 0.048], size: [256, 256], contrast: 0.1, draw: beads(32) },
  layers: { tile: [0.032, 0.032], size: [256, 4], contrast: 0.12, draw: ridges(32) },
  "layers-coarse": { tile: [0.048, 0.048], size: [256, 4], contrast: 0.15, draw: ridges(32) },
  fibres: { tile: [0.064, 0.064], size: [256, 256], contrast: 0.08, draw: strands(320) },
};
export const PATTERNS = Object.keys(SPECS) as Pattern[];

export interface PatternTile {
  width: number;
  height: number;
  /** Metres covered by one tile, along and across the part. */
  tile: readonly [number, number];
  /** Row by row; a row runs along the part. They average 1. */
  factors: Float32Array;
}

export function patternTile(name: Pattern): PatternTile {
  const { tile, size, contrast, draw } = SPECS[name];
  const [width, height] = size;
  const raw = draw(width, height, 7);
  const mean = raw.reduce((s, v) => s + v, 0) / raw.length;
  const peak = raw.reduce((m, v) => Math.max(m, Math.abs(v - mean)), 1e-9);
  return { width, height, tile, factors: raw.map((v) => 1 + ((v - mean) / peak) * contrast) };
}
