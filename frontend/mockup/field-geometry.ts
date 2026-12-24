/** The field's measure: one px-per-metre for both axes, and where text may stand. */

export interface Geometry {
  width: number;
  /** The plot's height; the ruler hangs below it. */
  height: number;
  /** Px per metre, along and across. */
  px: number;
  end: number;
  phone: boolean;
  x(m: number): number;
  /** `m` is the distance off the centre line, left positive. */
  y(m: number): number;
}

/** Below the plot: the rule, its numbers and its title. */
export const RULER = 44;
/** The window's share the whole field may take. */
const TALL = 0.62;
/** The strip's height on a phone. */
const PHONE_PLOT = 130;

export function geometry(o: {
  width: number;
  windowHeight: number;
  /** The field's distance from the top of the document. */
  top: number;
  scaleEnd: number;
  reach: number;
  /** What the standings need, px. */
  standings: number;
  phone: boolean;
}): Geometry {
  const left = o.phone ? 14 : 32;
  // Room after the end for the last number and the arrowheads.
  const right = o.phone ? 16 : 32;
  const px = (o.width - left - right) / o.scaleEnd;
  const wanted = 2 * o.reach * px + 24;
  let height: number;
  if (o.phone) height = PHONE_PLOT;
  else {
    const cap = Math.min(TALL * o.windowHeight, o.windowHeight - o.top - 8) - RULER;
    // Twice the standings keeps them above the centre line, where the tracks leave the thrower.
    const least = Math.max(300, 2 * o.standings + 16);
    height = Math.max(least, Math.min(wanted, cap));
  }
  height = Math.round(height);
  return {
    width: o.width,
    height,
    px,
    end: o.scaleEnd,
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
