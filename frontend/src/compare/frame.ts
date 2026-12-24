import { useEffect, useState } from "react";
import { freeSpot, lineSpots, type Box } from "./labels";
import type { TableColumn, TableRow } from "./table";

export interface ChartInput {
  rows: readonly TableRow[];
  /** Index of the sorted class. */
  sorted: number;
  column: TableColumn;
  maxM: number;
  /** The model the whole page shares. It counts only if the chart shows it. */
  marked: string | null;
  /** The model under the pointer or the focus; the others fade while the chart shows it. */
  pointed: string | null;
}

export const models = (n: number) => `${n} model${n === 1 ? "" : "s"}`;

export const HEIGHT = 400;
const TOP = 26;
const BOTTOM = HEIGHT - 46;
const LEFT = 52;
/** Where the distance axis has its title, over the ruler. */
export const TITLE: Box = { x0: 26, y0: 4, x1: 136, y1: 19 };

let pen: CanvasRenderingContext2D | null = null;
/** The width of a name in a chart, px, at the weight of the leader's. */
export function textWidth(text: string): number {
  pen ??= document.createElement("canvas").getContext("2d");
  if (!pen) return text.length * 7;
  const family = getComputedStyle(document.documentElement).getPropertyValue("--font-ui");
  pen.font = `600 12px ${family}`;
  return pen.measureText(text).width;
}

/** Turns true once the page's fonts have loaded: names measured before that have another width. */
export function useFonts(): boolean {
  const [ready, setReady] = useState(() => document.fonts.status === "loaded");
  useEffect(() => {
    let on = true;
    void document.fonts.ready.then(() => on && setReady(true));
    return () => {
      on = false;
    };
  }, []);
  return ready;
}

export interface Frame extends Box {
  y: (metres: number) => number;
}

/** The drawing area of a chart `width` px wide with `right` px kept free beside it. */
export function frameOf(width: number, right: number, maxM: number): Frame {
  return {
    x0: LEFT,
    x1: width - right,
    y0: TOP,
    y1: BOTTOM,
    y: (m) => BOTTOM - (m / maxM) * (BOTTOM - TOP),
  };
}

export interface RefLine {
  label: string;
  y: number;
  spot: Box;
}

/** The reference and starter lines with a place for their names, clear of `taken`. */
export function refLines(column: TableColumn, f: Frame, taken: readonly Box[]): RefLine[] {
  const out: RefLine[] = [];
  const lines: [string, number | null][] = [
    ["Reference glider", column.reference],
    ["Starter design", column.starter],
  ];
  for (const [label, m] of lines) {
    if (m === null) continue;
    const y = f.y(m);
    const spots = lineSpots(y, textWidth(label), 14, f);
    // A little room, so a name can overshoot the top of the ruler but not leave the chart.
    const spot = freeSpot(spots, [...taken, ...out.map((o) => o.spot)], { ...f, y0: 0 });
    out.push({ label, y, spot });
  }
  return out;
}
