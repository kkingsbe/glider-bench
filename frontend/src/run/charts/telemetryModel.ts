// The telemetry plots as numbers: which series each plot shows, its ranges and ticks, the axis gutters and the
// readouts. No DOM here; Telemetry.tsx draws it.
import type { ReplayFrame } from "../types";
import { nearestFrame, paddedRange, stepForPx, ticksIn } from "./scales";

export type FrameKey =
  "z" | "x" | "airspeed" | "alpha_deg" | "beta_deg" | "peak_stress_ratio" | "load_factor_g";

export interface SeriesDef {
  key: FrameKey;
  label: string;
  unit: string;
  digits: number;
  /** A dashed reference line at this value, when inside the range. */
  limit?: number;
}

export interface PlotDef {
  id: "pos" | "spd" | "ang" | "str";
  a: SeriesDef;
  b?: SeriesDef;
}

export const PLOTS: readonly PlotDef[] = [
  {
    id: "pos",
    a: { key: "z", label: "Altitude", unit: "m", digits: 2 },
    b: { key: "x", label: "Downrange", unit: "m", digits: 1 },
  },
  { id: "spd", a: { key: "airspeed", label: "Airspeed", unit: "m/s", digits: 2 } },
  {
    id: "ang",
    a: { key: "alpha_deg", label: "Alpha", unit: "deg", digits: 1 },
    b: { key: "beta_deg", label: "Beta", unit: "deg", digits: 1 },
  },
  {
    id: "str",
    a: { key: "peak_stress_ratio", label: "Stress", unit: "ratio", digits: 2, limit: 1 },
    b: { key: "load_factor_g", label: "Load", unit: "g", digits: 2 },
  },
];

/** The live readout of a series at a frame: "—" when the frame has no finite value. */
export function readoutText(def: SeriesDef, frame: ReplayFrame | undefined): string {
  const v = frame?.[def.key];
  return typeof v === "number" && Number.isFinite(v) ? v.toFixed(def.digits) : "—";
}

/** An axis tick's label: no "-0", at most two decimals. */
export const tickLabel = (v: number): string => (Math.abs(v) < 1e-9 ? "0" : String(+v.toFixed(2)));

/** Every angle missing: nothing to plot on the angles plot. */
export const anglesUnavailable = (frames: readonly ReplayFrame[]): boolean =>
  frames.every((f) => f.alpha_deg == null && f.beta_deg == null);

/** Frame times as plotted (a missing time is 0). */
export const timesOf = (frames: readonly ReplayFrame[]): number[] =>
  frames.map((f) => Number(f.t) || 0);

export const PAD = { l: 38, r: 38, t: 6, b: 17 };

export interface Geom {
  w: number;
  h: number;
  px0: number;
  px1: number;
  py0: number;
  py1: number;
  t0: number;
  t1: number;
  ra: [number, number];
  rb: [number, number] | null;
  tka: number[];
  tkb: number[];
  /** Time ticks with their labels (the last one carries the unit). */
  tkt: { t: number; label: string }[];
  /** Pixel column of a time. */
  sx: (t: number) => number;
}

/** Text width in pixels in the plots' 11px face. */
export type Measure = (text: string) => number;

/**
 * Layout of one plot in a box of w x h. Axis gutters are 38px each side, except in the four-across layout, where the plots are narrow
 * and each gutter is sized to its widest label; labels never sit closer than 14px (value) or 28px (time) centre to centre.
 */
export function geometry(
  frames: readonly ReplayFrame[],
  def: PlotDef,
  w: number,
  h: number,
  fourAcross: boolean,
  measure: Measure,
): Geom {
  const t0 = Number(frames[0]?.t) || 0;
  const t1 = Number(frames[frames.length - 1]?.t) || 1;
  const py0 = PAD.t;
  const py1 = h - PAD.b;
  const ra = paddedRange(frames.map((f) => f[def.a.key]));
  const rb = def.b ? paddedRange(frames.map((f) => f[def.b!.key])) : null;
  const ticksOf = (r: [number, number]) =>
    ticksIn(r[0], r[1], stepForPx(r[1] - r[0], 3, py1 - py0, 14));
  const tka = ticksOf(ra);
  const tkb = rb ? ticksOf(rb) : [];
  let gl: number = PAD.l;
  let gr = rb ? PAD.r : 6;
  if (fourAcross) {
    const wid = (a: number[]) => a.reduce((m, v) => Math.max(m, measure(tickLabel(v))), 0);
    gl = Math.ceil(wid(tka)) + 6;
    gr = Math.max(
      rb ? Math.ceil(wid(tkb)) + 6 : 6,
      Math.ceil(measure(`${Math.floor(t1)} s`) / 2) + 2,
    ); // room for the last time label and its unit
  }
  const px0 = gl;
  const px1 = w - gr;
  const ts = stepForPx(t1 - t0, Math.max(2, Math.floor((px1 - px0) / 70)), px1 - px0, 28);
  const tkt = ticksIn(t0, t1, ts).map((t) => ({
    t,
    label: `${+t.toFixed(2)}${t + ts > t1 + 1e-6 ? " s" : ""}`,
  }));
  return {
    w,
    h,
    px0,
    px1,
    py0,
    py1,
    t0,
    t1,
    ra,
    rb,
    tka,
    tkb,
    tkt,
    sx: (t) => px0 + ((t - t0) / Math.max(1e-6, t1 - t0)) * (px1 - px0),
  };
}

/** The frame a pointer at x (pixels from the plot's left edge) is on. */
export function frameAtX(g: Geom, times: readonly number[], x: number): number {
  const t = g.t0 + ((x - g.px0) / (g.px1 - g.px0)) * (g.t1 - g.t0);
  return nearestFrame(times, t);
}
