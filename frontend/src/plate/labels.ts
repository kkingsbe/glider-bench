// Label placement: which labels show, and where. Priority first; a label that overlaps a higher-priority one that declutters is dropped. Pure.

export type LabelAnchor = "c" | "l" | "r";

export interface LabelBox {
  anchor: LabelAnchor;
  /** Pixels to move down (negative: up) from the projected point. */
  dy: number;
  declutter: boolean;
  /** Measured size of the label's element. */
  w: number;
  h: number;
}

export interface Projected {
  /** Pixels from the left and top of the stage. */
  x: number;
  y: number;
  /** Normalised depth: beyond 1 is behind the far plane (or behind the camera). */
  z: number;
}

export interface Placed {
  x0: number;
  x1: number;
  y: number;
}

export const LABEL_MARGIN = 4;

/** Where one label goes, or null when it is hidden. `placed` lists the decluttering labels already shown; a shown decluttering label is added to it. */
export function placeLabel(
  l: LabelBox,
  p: Projected,
  size: { w: number; h: number },
  placed: Placed[],
): { left: number; top: number } | null {
  const y = p.y + l.dy;
  const raw = l.anchor === "c" ? p.x - l.w / 2 : l.anchor === "r" ? p.x - l.w : p.x;
  const off = p.z > 1 || p.x < -20 || p.x > size.w + 20 || y < -4 || y > size.h + 4;
  const left = Math.max(LABEL_MARGIN, Math.min(size.w - l.w - LABEL_MARGIN, raw));
  if (off) return null;
  if (l.declutter) {
    for (const q of placed) {
      if (left < q.x1 + 6 && left + l.w > q.x0 - 6 && Math.abs(y - q.y) < l.h + 2) return null;
    }
    placed.push({ x0: left, x1: left + l.w, y });
  }
  return { left, top: y };
}

/** Which label groups are on in a view. */
export function labelGroups(
  view: "model" | "replay" | "exposure",
  detail: boolean,
): Record<string, boolean> {
  const world = view !== "model";
  const trails = view === "exposure" || !detail;
  return {
    "world-ground": world,
    "world-alt": trails,
    "world-trails": trails,
    stage: view === "model",
  };
}
