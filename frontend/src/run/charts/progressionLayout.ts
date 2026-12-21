// The geometry and the layout decisions of the flight progression chart, in plain numbers (no DOM): where the
// plot sits in its panel, which scale it needs, whether the two reference lines are named in a right-hand gutter
// or in the legend row, and how the wind legend and that key share the top.
import type { Flight } from "../types";
import { niceStep } from "./scales";

/** Advance of one character of the 11px mono face. */
export const CH = 6.6;
export const MIN_W = 240;
export const MIN_H = 150;
/** The plot must stay at least this wide for the line labels to live in a gutter. */
const GUTTER_MIN_PLOT = 520;

export interface ProgressionInput {
  flights: readonly Flight[];
  score: number | null;
  reference: number | null;
  referenceName: string;
  budget: number | null;
}

export interface LineSpec {
  v: number;
  kind: "ref" | "mean";
  /** The two gutter rows. */
  a: string;
  b: string;
}

export interface KeyEntry {
  kind: "ref" | "mean";
  text: string;
}

export interface ProgressionLayout {
  w: number;
  h: number;
  pad: { l: number; r: number; t: number; b: number };
  pw: number;
  ph: number;
  /** Reference and held-out mean, highest first. */
  lines: LineSpec[];
  gutter: boolean;
  winds: string[];
  hasBreak: boolean;
  /** Centre line of the wind legend row. */
  windY: number;
  keyEntries: KeyEntry[];
  keyW: number;
  wrapWind: boolean;
  yMin: number;
  yMax: number;
  step: number;
  ticks: number[];
  /** Slots on the ground line: the budget, or the flights flown if more. */
  slots: number;
  slot: number;
  /** The number under every `every`th slot. */
  every: number;
  sx: (i: number) => number;
  /** Pixel row to metres (the plot's y scale is in metres; texts are placed by pixel row). */
  yAt: (px: number) => number;
  /** Where each line's gutter label block sits (pixel rows), nudged apart; as many as `lines`. */
  labelY: number[];
}

export const LABEL_BLOCK = 32;

/** The gutter's two-line labels, each at its line's row, kept inside the plot and at least a block apart. */
export function nudgeLabels(rows: readonly number[], lo: number, hi: number): number[] {
  const py = rows.map((y) => Math.min(hi, Math.max(lo, y)));
  const [p0, p1] = py;
  if (py.length === 2 && p0 !== undefined && p1 !== undefined && p1 - p0 < LABEL_BLOCK) {
    const mid = (p0 + p1) / 2;
    let a = mid - LABEL_BLOCK / 2;
    let b = mid + LABEL_BLOCK / 2;
    if (a < lo) {
      a = lo;
      b = lo + LABEL_BLOCK;
    }
    if (b > hi) {
      b = hi;
      a = hi - LABEL_BLOCK;
    }
    return [a, b];
  }
  return py;
}

export function layoutProgression(
  inp: ProgressionInput,
  boxW: number,
  boxH: number,
): ProgressionLayout {
  const w = Math.max(MIN_W, boxW);
  const h = Math.max(MIN_H, boxH);
  const { flights, score, reference } = inp;
  const refName = inp.referenceName;

  // reference / held-out mean lines, highest first. Labels live in a right-hand gutter when the
  // plot stays wide enough, otherwise above their line at the left end (the key in the legend row).
  const lines: LineSpec[] = [];
  if (reference != null) {
    lines.push({
      v: reference,
      kind: "ref",
      a: String(refName || "reference"),
      b: `${refName ? "reference " : ""}${reference.toFixed(2)} m`,
    });
  }
  if (score != null) {
    lines.push({ v: score, kind: "mean", a: "held-out mean", b: `${score.toFixed(2)} m` });
  }
  lines.sort((a, b) => b.v - a.v);
  const gutterW = lines.length
    ? Math.ceil(Math.max(...lines.map((l) => Math.max(l.a.length, l.b.length))) * CH) + 16
    : 0;
  const gutter = lines.length > 0 && w - 58 - gutterW >= GUTTER_MIN_PLOT;

  // Narrow plot (no gutter): the two line labels leave the plot and go in the legend row, right-aligned, each after a 14px sample of its own line.
  // Full names first; if the wind legend would touch them the reference drops its name ("ref 29.33 m"); if even that does not fit, the wind legend takes a second row.
  const winds = [...new Set(flights.map((f) => f.wind))];
  const hasBreak = flights.some((f) => f.structural_failure);
  const windLegendW =
    winds.reduce((a, wd) => a + 22 + String(wd).length * CH, 0) + (hasBreak ? 16 + 5 * CH : 0);
  let keyEntries: KeyEntry[] = [];
  let keyW = 0;
  let wrapWind = false;
  if (!gutter && lines.length) {
    const refLine = lines.find((l) => l.kind === "ref");
    const meanLine = lines.find((l) => l.kind === "mean");
    const build = (shortRef: boolean): KeyEntry[] => {
      const out: KeyEntry[] = [];
      if (refLine) {
        out.push({
          kind: "ref",
          text: `${shortRef ? "ref" : refName || "reference"} ${refLine.v.toFixed(2)} m`,
        });
      }
      if (meanLine) out.push({ kind: "mean", text: `held-out mean ${meanLine.v.toFixed(2)} m` });
      return out;
    };
    const widthOf = (es: KeyEntry[]) =>
      es.reduce((a, e) => a + 14 + 5 + e.text.length * CH, 0) + Math.max(0, es.length - 1) * 14;
    const room = w - 22 - (58 + windLegendW + 16);
    keyEntries = build(false);
    if (widthOf(keyEntries) > room) keyEntries = build(true);
    if (widthOf(keyEntries) > room) {
      wrapWind = true; // the wind legend takes row 2; row 1 is the key's alone, with the full name
      keyEntries = build(false);
    }
    keyW = widthOf(keyEntries);
  }

  const pad = { l: 58, r: gutter ? gutterW : 22, t: wrapWind ? 46 : 30, b: 24 };
  const pw = w - pad.l - pad.r;
  const ph = h - pad.t - pad.b;
  const budget = Number(inp.budget) > 0 ? Math.floor(Number(inp.budget)) : 0;
  const ys = flights.map((f) => f.x_land_m);
  if (score != null) ys.push(score);
  if (reference != null) ys.push(reference);
  let yMax = Math.max(10, ...ys);
  let yMin = Math.min(0, ...ys);
  const step = niceStep(yMax - yMin, Math.max(3, Math.floor(ph / 38)));
  yMax = Math.ceil((yMax * 1.04) / step) * step;
  yMin = Math.floor(yMin / step) * step;
  const ticks: number[] = [];
  for (let k = Math.ceil(yMin / step); k * step <= yMax + 1e-6; k++) ticks.push(k * step + 0);
  const n = flights.length;
  const slots = budget ? Math.max(budget, n) : n;
  const slot = pw / Math.max(slots, 1);
  const yAt = (px: number) => yMax - ((px - pad.t) / ph) * (yMax - yMin);
  const syPx = (v: number) => pad.t + ph - ((v - yMin) / (yMax - yMin)) * ph;
  const labelY = gutter
    ? nudgeLabels(
        lines.map((l) => syPx(l.v)),
        pad.t + 8,
        pad.t + ph - 8,
      )
    : [];
  return {
    w,
    h,
    pad,
    pw,
    ph,
    lines,
    gutter,
    winds,
    hasBreak,
    windY: wrapWind ? 28 : 12,
    keyEntries,
    keyW,
    wrapWind,
    yMin,
    yMax,
    step,
    ticks,
    slots,
    slot,
    every: slots > 22 ? 2 : 1,
    sx: (i) => Math.round(pad.l + slot * (i + 0.5)), // whole pixel columns: the stems are crisp one-pixel lines
    yAt,
    labelY,
  };
}

/** The pixel row of a metre value in a layout. */
export const rowOf = (L: ProgressionLayout, v: number): number =>
  L.pad.t + L.ph - ((v - L.yMin) / (L.yMax - L.yMin)) * L.ph;

/** The Tab stop: the flight the arrow keys chose, else the selected one, else the first. */
export function tabStop(
  flights: readonly Flight[],
  rove: number | null,
  selected: number | null,
): number | null {
  if (!flights.length) return null;
  if (flights.some((f) => f.index === rove)) return rove;
  if (flights.some((f) => f.index === selected)) return selected;
  return flights[0]?.index ?? null;
}

/** The index of the flight the key moves to, or null when the key is not one of ours. Flights are in drawing order. */
export function arrowTarget(key: string, at: number, count: number): number | null {
  const to =
    key === "ArrowRight"
      ? at + 1
      : key === "ArrowLeft"
        ? at - 1
        : key === "Home"
          ? 0
          : key === "End"
            ? count - 1
            : null;
  return to === null ? null : Math.max(0, Math.min(count - 1, to));
}

export const flightTitle = (f: Flight): string =>
  `Test flight ${f.index}, ${String(f.wind).replace(/_/g, " ")}: landed ${f.x_land_m.toFixed(2)} m${
    f.structural_failure ? `, break${f.break_component ? " at " + f.break_component : ""}` : ""
  }`;
