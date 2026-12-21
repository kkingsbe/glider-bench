// Geometry of the test-flight strip, as pure functions of the chips' positions.
//
// The label is pinned and the chips scroll in their own list. Chips scrolled out of view are replaced at that edge by a cue cell:
// an opaque, non-interactive cell over the edge with a chevron and the number of hidden flights. A cell is its content wide at least
// (`cueNeed`) and grows to the next chip edge, so a chip beside a cue is always whole. `edges(s)` is the one description of what the
// strip shows at scroll position s; the painter, the resting rule and the focus rule all read it.

/** Where one chip sits in the list's own scroll space (fractional, from the rects: offsetWidth rounds). */
export interface Chip {
  l: number;
  r: number;
}

export interface StripMetrics {
  chips: Chip[];
  /** The list's own width. */
  w: number;
}

/** Sub-pixel slack in the geometry. */
export const EPS = 0.05;

export interface Edges {
  /** How many chips are hidden at the start / end, and the width of the cell over each. */
  L: number;
  wl: number;
  R: number;
  wr: number;
  /** The scroll-space interval a chip must lie within to be whole and uncovered. */
  lo: number;
  hi: number;
}

export type CueNeed = (n: number) => number;

/** Width of a cue cell for a count: its content for a one-digit count, plus the growth of each further digit. */
export const makeCueNeed =
  (w1: number, w2: number): CueNeed =>
  (n) =>
    w1 + (String(n).length - 1) * (w2 - w1);

export function edges(m: StripMetrics, s: number, cueNeed: CueNeed): Edges {
  const { chips: c, w: cw } = m;
  const n = c.length;
  let L = 0,
    wl = 0,
    R = 0,
    wr = 0;
  if (n && s > 1) {
    let i = 0;
    while (i < n && c[i]!.l < s + cueNeed(i) - EPS) i++;
    L = i;
    wl = i < n ? Math.max(cueNeed(i), Math.ceil(c[i]!.l - s)) : cueNeed(i);
  }
  if (n && c[n - 1]!.r > s + cw + 1) {
    let j = n - 1;
    while (j >= 0 && c[j]!.r > s + cw - cueNeed(n - 1 - j) + EPS) j--;
    R = n - 1 - j;
    wr = j >= 0 ? Math.max(cueNeed(R), Math.ceil(s + cw - c[j]!.r)) : cueNeed(R);
  }
  return { L, wl, R, wr, lo: s + (L ? wl : 0), hi: s + cw - (R ? wr : 0) };
}

export interface PlaceInput {
  m: StripMetrics;
  cueNeed: CueNeed;
  /** The chip to place, in the same scroll space. */
  chip: Chip;
  /** Current scrollLeft and the largest one (scrollWidth - clientWidth). */
  scroll: number;
  max: number;
  /** Place even when the chip is already whole. */
  force: boolean;
}

/**
 * Placing a chip: when the chips overflow, the chip is always completely visible between the cues. If it is not, the list scrolls so
 * it is centred (clamped, so the last chip ends flush with the right edge: no blank tail). One rule for the selected chip and a chip
 * that takes focus. Among the scroll positions that show it whole, prefer one that is near the centred one and leaves the least empty
 * room in the cells: a chip edge sits exactly beside a cell's content, so any spare room falls in the cell at the other end (or
 * nowhere, at the ends of the list).
 * Returns the scrollLeft to set, or null to leave it.
 */
export function placeChip({ m, cueNeed, chip, scroll, max, force }: PlaceInput): number | null {
  const cw = m.w;
  const n = m.chips.length;
  if (!cw || !n) return null;
  if (m.chips[n - 1]!.r <= cw + 1) return scroll ? 0 : null;
  const { l, r } = chip;
  if (!force) {
    const e = edges(m, scroll, cueNeed);
    if (l >= e.lo - EPS && r <= e.hi + EPS) return null;
  }
  const mid = Math.max(0, Math.min(max, Math.round((l + r) / 2 - cw / 2)));
  let best = mid,
    bestCost = Infinity;
  const cands = [mid, 0, max]; // whole pixels, rounded away from the cell so a chip is never a fraction under it
  m.chips.forEach((k, i) =>
    cands.push(Math.ceil(k.l - cueNeed(i)), Math.floor(k.r + cueNeed(n - 1 - i) - cw)),
  );
  for (let t of cands) {
    t = Math.max(0, Math.min(max, t));
    const e = edges(m, t, cueNeed);
    if (l < e.lo - EPS || r > e.hi + EPS) continue;
    const spare = (e.L ? e.wl - cueNeed(e.L) : 0) + (e.R ? e.wr - cueNeed(e.R) : 0);
    const cost = Math.abs(t - mid) + spare;
    if (cost < bestCost) {
      bestCost = cost;
      best = t;
    }
  }
  return best;
}

/** Dense chips: when the chips do not all fit at full size the wind word is visually hidden (still in the accessible name). */
export const isDense = (fullWidth: number, listWidth: number): boolean => fullWidth > listWidth + 1;
