/**
 * The signature chart's shared vocabulary: every row of the runs table, the idle "Field so far"
 * plate and the first-run plate draw the same 0-50 m field (grid verticals at 10-40 m, the dashed
 * classic_balsa reference, the ground line), flight paths, held-out landing ticks and the mean as
 * a full-height stem with a triangle hanging from the top edge.
 *
 * The geometry is pure (tested without a DOM); the marks are Observable Plot marks. Every plot
 * has margins 0 and explicit pixel dimensions. The x scale is metres, the y scale altitude in
 * metres at a fixed pixels-per-metre, so a flight's points go in unmodified. Lines that must be
 * one crisp pixel are placed on the pixel column or row they fall in, and colours are CSS
 * variables, so a theme change needs no redraw.
 */
import * as Plot from "@observablehq/plot";
import { fmtMetres } from "../lib/format";
import type { FlightPath, PathsData, Run, SeedLanding } from "./types";

/* ---------------- constants ---------------- */

export const REF_M = 32.27;
/** The table footer's sentence, also the first-run plate's caption. */
export const SCORE_NOTE =
  "Primary score is the mean landing distance over 20 held-out wind seeds, counting a backwards landing as 0 m.";

export const SIG_H = 49;
/** The ground line is the plot's bottom pixel row but three (a 3 px floor under it). */
export const GROUND_Y = 45.5;
/** One altitude scale for every row, so the fixture's 9 m flights reach ~82% of the row. */
export const Z_SCALE = 4;
/** Landings rise TICK_H from the ground line; the mean is a line the full height of the row with its triangle hanging from the top edge. */
export const TICK_H = 16;
export const MARK_H = 10;
/** 2 px ticks and a 12 px mean from 8 px/m up; 1.5 px and 10 px below. */
export const WIDE_PX_M = 8;

/** Plot nudges every mark by half a pixel on a 1x display (so its axes are crisp); the marks below undo it. */
export const OFFSET = typeof window !== "undefined" && !(window.devicePixelRatio > 1) ? 0.5 : 0;

/* ---------------- frame: metres and pixels ---------------- */

export interface Frame {
  width: number;
  height: number;
  /** x in metres at the left and right edge. */
  xDomain: [number, number];
  /** Altitude in metres at the bottom and top edge. */
  zDomain: [number, number];
  /** Metres to a pixel column (unclamped). */
  px: (m: number) => number;
  /** A pixel column to metres. */
  m: (px: number) => number;
  /** Altitude (m) to a pixel row. */
  py: (z: number) => number;
  /** A pixel row to altitude (m). */
  z: (py: number) => number;
}

/** `x0`..`x1` is where 0..50 m falls in px; `ground` the ground line's pixel row; `zpx` the pixels per metre of altitude. */
export function makeFrame(
  width: number,
  height: number,
  x0: number,
  x1: number,
  ground: number,
  zpx: number,
): Frame {
  const ppm = (x1 - x0) / 50;
  const m = (p: number) => (p - x0) / ppm;
  const z = (p: number) => (ground - p) / zpx;
  return {
    width,
    height,
    xDomain: [m(0), m(width)],
    zDomain: [z(height), z(0)],
    px: (v) => x0 + v * ppm,
    m,
    py: (v) => ground - v * zpx,
    z,
  };
}

/** The table plot's frame: 0-50 m spans the whole plot, shared by every row. */
export const rowFrame = (width: number): Frame =>
  makeFrame(width, SIG_H, 0, width, GROUND_Y, Z_SCALE);

/** The pixel column a 1 px vertical at metre `m` falls in (centre of the column). */
export const col = (x: number): number => Math.floor(x) + 0.5;
/** Rounds to a tenth of a pixel, as the plots always have. */
export const r1 = (x: number): number => Math.round(x * 10) / 10;

export const isWide = (width: number): boolean => width / 50 >= WIDE_PX_M;

/* ---------------- flights ---------------- */

export type Pt = readonly [number, number];
/** [points, broken, tail] */
export type Seg = readonly [readonly Pt[], boolean, boolean];

/**
 * A flight as drawn, in segments: a structural failure draws its flight normally up to the
 * break and the rest from the break on in --break; one that has no usable break index is
 * broken whole.
 */
export function flightSegs(
  f: Pick<FlightPath, "points" | "structural_failure" | "break_index">,
): Seg[] {
  const pts = f.points ?? [];
  if (pts.length < 2) return [];
  const bi = f.structural_failure && f.break_index != null ? f.break_index : null;
  if (bi != null && bi > 0)
    return [
      [pts.slice(0, bi + 1), false, false],
      [pts.slice(bi), true, true],
    ];
  return [[pts, !!f.structural_failure, false]];
}

export type PathKind = "faint" | "latest" | "break";

export interface PathRun {
  kind: PathKind;
  paths: (readonly Pt[])[];
}

/**
 * The table row's paths as runs of one look, in drawing order (a later flight draws over an
 * earlier one, so consecutive paths of one look share a mark). On a live row the newest flight
 * is emphasised; a broken segment is always in --break.
 */
export function pathRuns(flights: readonly FlightPath[], live: boolean): PathRun[] {
  const out: PathRun[] = [];
  flights.forEach((f, i) => {
    const latest = live && i === flights.length - 1;
    for (const [pts, brk, tail] of flightSegs(f)) {
      const kind: PathKind = brk ? "break" : latest && !tail ? "latest" : "faint";
      const last = out[out.length - 1];
      if (last && last.kind === kind) last.paths.push(pts);
      else out.push({ kind, paths: [pts] });
    }
  });
  return out;
}

/** The best run: the highest primary score; a tie goes to the most recently updated. */
export function bestRun<T extends Pick<Run, "primary_score_m" | "updated_at">>(
  runs: readonly T[],
): T | null {
  let best: T | null = null;
  for (const r of runs) {
    if (r.primary_score_m == null) continue;
    if (
      !best ||
      r.primary_score_m > best.primary_score_m! ||
      (r.primary_score_m === best.primary_score_m && (r.updated_at ?? 0) > (best.updated_at ?? 0))
    )
      best = r;
  }
  return best;
}

/** The table cell's accessible name. */
export function rowLabel(data: PathsData | null, failed: boolean): string {
  if (!data) return failed ? "Flight paths did not load" : "Flight paths";
  const nF = (data.flights ?? []).length;
  const nS = (data.seeds ?? []).length;
  return `${nF} test flight${nF === 1 ? "" : "s"}${nS ? `, ${nS} held-out landing${nS === 1 ? "" : "s"}` : ""}`;
}

/* ---------------- Plot helpers ---------------- */

type Mark = Plot.Markish;

const rx = { dx: -OFFSET };
const ry = { dy: -OFFSET };
const rxy = { dx: -OFFSET, dy: -OFFSET };

/** Options every signature plot shares: no axes, no margins, the frame's scales. */
export function plotOptions(
  frame: Frame,
  marks: Mark[],
  style: { background?: string; overflow?: string } = {},
): Plot.PlotOptions {
  return {
    width: frame.width,
    height: frame.height,
    margin: 0,
    x: { axis: null, domain: frame.xDomain, range: [0, frame.width] },
    y: { axis: null, domain: frame.zDomain, range: [frame.height, 0] },
    style: {
      display: "block",
      maxWidth: "none",
      background: style.background ?? "var(--plate)",
      overflow: style.overflow ?? "hidden",
    },
    marks,
  };
}

/** Flat points of several paths, one series per path. */
function pathData(frame: Frame, paths: readonly (readonly Pt[])[]) {
  const out: { m: number; z: number; g: number }[] = [];
  paths.forEach((pts, g) => {
    for (const [m, z] of pts)
      out.push({
        m: frame.m(r1(frame.px(m))),
        z: frame.z(r1(frame.py(z))),
        g,
      });
  });
  return out;
}

function pathMark(
  frame: Frame,
  paths: readonly (readonly Pt[])[],
  className: string | undefined,
  stroke: string,
): Mark {
  return Plot.line(pathData(frame, paths), {
    x: "m",
    y: "z",
    z: "g",
    stroke,
    strokeWidth: 1,
    strokeLinejoin: "round",
    strokeLinecap: "round",
    className,
    ...rxy,
  });
}

/** The triangle that hangs from the top edge: tip at the dot's position (0, h), corners on the top edge. */
function hanging(hw: number, h: number): Plot.SymbolImplementation {
  return {
    draw(context) {
      context.moveTo(0, h);
      context.lineTo(-hw, 0);
      context.lineTo(hw, 0);
      context.closePath();
    },
  };
}
const SYMBOLS = new Map<string, Plot.SymbolImplementation>();
const hangingSymbol = (hw: number, h: number) => {
  const k = `${hw}x${h}`;
  let s = SYMBOLS.get(k);
  if (!s) SYMBOLS.set(k, (s = hanging(hw, h)));
  return s;
};

/** A triangle hanging from the top edge at pixel column `x`, tip down. */
function triangle(
  frame: Frame,
  x: number,
  hw: number,
  h: number,
  fill: string,
  className: string | undefined,
): Mark {
  return Plot.dot([{ m: frame.m(x), z: frame.z(0) }], {
    x: "m",
    y: "z",
    symbol: hangingSymbol(hw, h),
    fill,
    stroke: "none",
    r: 1,
    className,
    ...rxy,
  });
}

/* ---------------- the field every plot shares ---------------- */

/** Grid verticals at 10-40 m, the dashed classic_balsa reference, the ground line. */
export function fieldMarks(
  frame: Frame,
  o: {
    dashedGround?: boolean;
    gridTop?: number;
    gridBottom?: number;
    refBottom?: number;
    styles: Styles;
  },
): Mark[] {
  const grid = [10, 20, 30, 40].map((m) => frame.m(col(frame.px(m))));
  const gTop = o.gridTop ?? 0;
  const gBot = o.gridBottom ?? frame.height;
  return [
    Plot.ruleX(grid, {
      y1: frame.z(gTop),
      y2: frame.z(gBot),
      stroke: "var(--line-strong)",
      shapeRendering: "crispEdges",
      className: o.styles.grid,
      ...rx,
    }),
    Plot.ruleX([frame.m(col(frame.px(REF_M)))], {
      y1: frame.z(0),
      y2: frame.z(o.refBottom ?? frame.height),
      stroke: "var(--ink-3)",
      strokeDasharray: "2 3",
      className: o.styles.ref,
      ...rx,
    }),
    Plot.ruleY([0], {
      stroke: o.dashedGround ? "var(--line-field)" : "var(--line-strong)",
      strokeDasharray: o.dashedGround ? "3 3" : undefined,
      shapeRendering: "crispEdges",
      className: o.styles.axis,
      ...ry,
    }),
  ];
}

/** Class names for the plot's marks (a CSS module's, so the stylesheet can theme them). */
export interface Styles {
  grid?: string | undefined;
  ref?: string | undefined;
  axis?: string | undefined;
  faint?: string | undefined;
  latest?: string | undefined;
  break?: string | undefined;
  best?: string | undefined;
  bestBreak?: string | undefined;
  tick?: string | undefined;
  stem?: string | undefined;
  mark?: string | undefined;
  otherStem?: string | undefined;
  otherMark?: string | undefined;
}

/** An empty plot's field only: a queued run (dashed ground line) or one that failed before its first flight. */
export function emptyPlot(width: number, styles: Styles): Plot.PlotOptions {
  const f = rowFrame(width);
  return plotOptions(f, fieldMarks(f, { dashedGround: true, styles }));
}

/* ---------------- a table row ---------------- */

/** A run's row: field, flight paths, held-out landings, the mean. `data` is null while the paths load. */
export function rowPlot(
  width: number,
  data: PathsData | null,
  live: boolean,
  styles: Styles,
): Plot.PlotOptions {
  const f = rowFrame(width);
  const marks = fieldMarks(f, { styles });
  if (data) {
    const wide = isWide(width);
    for (const run of pathRuns(data.flights ?? [], live)) {
      marks.push(
        pathMark(
          f,
          run.paths,
          run.kind === "break"
            ? styles.break
            : run.kind === "latest"
              ? styles.latest
              : styles.faint,
          run.kind === "break" ? "var(--break)" : "var(--ink)",
        ),
      );
    }
    const hw = wide ? 1 : 0.75; // half a tick's stroke: edge landings stay whole inside the plot
    const seeds = data.seeds ?? [];
    marks.push(...landingTicks(f, seeds, hw, wide ? 2 : 1.5, GROUND_Y - TICK_H, GROUND_Y, styles));
    if (data.primary_score_m != null) {
      const mx = r1(Math.max(0, Math.min(width, f.px(data.primary_score_m))));
      const hwm = wide ? 6 : 5; // the mean: a solid line the full height of the row, a triangle (tip down) hanging from the top edge on it
      marks.push(
        Plot.ruleX([f.m(mx)], {
          stroke: "var(--ink)",
          shapeRendering: "crispEdges",
          className: styles.stem,
          ...rx,
        }),
        triangle(f, mx, hwm, MARK_H, "var(--ink)", styles.mark),
      );
    }
  }
  return plotOptions(f, marks);
}

/** Held-out landings: a tick rising from the ground line, in --break for a break. */
function landingTicks(
  f: Frame,
  seeds: readonly SeedLanding[],
  hw: number,
  strokeWidth: number,
  top: number,
  bottom: number,
  styles: Styles,
  clamp: [number, number] = [hw, f.width - hw],
): Mark[] {
  if (!seeds.length) return [];
  const xs = seeds.map((s) => ({
    m: f.m(r1(Math.min(clamp[1], Math.max(clamp[0], f.px(s.x_land_m))))),
    brk: !!s.structural_failure,
  }));
  return [
    Plot.ruleX(xs, {
      x: "m",
      y1: f.z(top),
      y2: f.z(bottom),
      stroke: {
        value: (d: { brk: boolean }) => (d.brk ? "var(--break)" : "var(--ink)"),
        scale: null,
      },
      strokeWidth,
      className: styles.tick,
      ...rx,
    }),
  ];
}

/* ---------------- the header ruler ---------------- */

const RULER = [0, 10, 20, 30, 40, 50];
const numeral = (m: number) => (m === 50 ? "50 m" : String(m));

/** The header repeats the rule: numerals at the same x as those metres in every plot below. */
export function axisPlot(width: number): Plot.PlotOptions {
  const f = makeFrame(width, 15, 0, width, 15, 1);
  const ticks = RULER.map((m) => f.m(r1(Math.min(width - 0.5, Math.max(0.5, f.px(m))))));
  const label = (anchor: "start" | "middle" | "end", ms: number[]): Mark =>
    Plot.text(
      ms.map((m) => ({ m: m === 0 ? f.m(0) : f.m(r1(f.px(m))), t: numeral(m) })),
      {
        x: "m",
        frameAnchor: "top",
        lineAnchor: "bottom",
        dy: 14 - OFFSET,
        dx: -OFFSET,
        text: "t",
        textAnchor: anchor,
        fill: "var(--ink-3)",
        fontFamily: "var(--font-mono)",
        fontSize: "11px",
        fontVariant: "normal",
        fontWeight: 400,
      },
    );
  return plotOptions(
    f,
    [
      Plot.ruleX(ticks, { y1: f.z(0), y2: f.z(4), stroke: "var(--ink-3)", ...rx }),
      label("start", [0]),
      label("middle", [10, 20, 30, 40]),
      label("end", [50]),
    ],
    { background: "transparent", overflow: "visible" },
  );
}

/* ---------------- first-run plate: the empty 0-50 m range a first run will fill ---------------- */

export const FIRST_H = 108;

/**
 * Drawn with the table plot's vocabulary (ground line, 10 m grid verticals, dashed reference,
 * header numerals; the grid starts under the reference label), at the plate's measured width.
 */
export function firstPlot(width: number, styles: Styles): Plot.PlotOptions {
  const f = makeFrame(width, FIRST_H, 0, width, 80.5, 1);
  const grid = [10, 20, 30, 40].map((m) => f.m(f.px(m)));
  // the end ticks are nudged half a pixel inward so they sit on the plate's edge columns
  const ticks = RULER.map((m) => f.m(f.px(m) + (m === 0 ? 0.5 : m === 50 ? -0.5 : 0)));
  const label = (anchor: "start" | "middle" | "end", ms: number[]): Mark =>
    Plot.text(
      ms.map((m) => ({ m: f.m(f.px(m)), t: numeral(m) })),
      {
        x: "m",
        frameAnchor: "top",
        lineAnchor: "bottom",
        dy: 90 + 14 - OFFSET,
        dx: -OFFSET,
        text: "t",
        textAnchor: anchor,
        fill: "var(--ink-3)",
        fontFamily: "var(--font-mono)",
        fontSize: "11px",
        fontVariant: "normal",
        fontWeight: 400,
      },
    );
  return plotOptions(
    f,
    [
      Plot.ruleX(grid, {
        y1: f.z(16),
        y2: f.z(80),
        stroke: "var(--line-strong)",
        shapeRendering: "crispEdges",
        className: styles.grid,
        ...rx,
      }),
      Plot.ruleX([f.m(f.px(REF_M))], {
        y1: f.z(0),
        y2: f.z(80),
        stroke: "var(--ink-3)",
        strokeDasharray: "2 3",
        className: styles.ref,
        ...rx,
      }),
      Plot.ruleY([0], {
        stroke: "var(--line-strong)",
        shapeRendering: "crispEdges",
        className: styles.axis,
        ...ry,
      }),
      Plot.ruleX(ticks, {
        y1: f.z(90),
        y2: f.z(94),
        stroke: "var(--ink-3)",
        ...rx,
      }),
      label("start", [0]),
      label("middle", [10, 20, 30, 40]),
      label("end", [50]),
    ],
    { background: "transparent", overflow: "visible" },
  );
}

/* ---------------- the field so far: every test flight of every run on one plate (the idle panel) ---------------- */

/** Side margins, the ruler band under the ground line, where the grid verticals start (under the labels). */
export const FP_PAD = 16;
export const FP_AXIS = 22;
export const FP_GRID_TOP = 20;
/** The best run's landings rise 18 px; 10 m of altitude reaches 85% of the height above the ground; label baseline beside the mean's triangle. */
export const FP_TICK_H = 18;
export const FP_Z10 = 0.85;
export const FP_LABEL_BASE = 10;
/** Label advances (12 px): mono and UI, rounded up. Only the slot picking uses these; the drawn text is measured. */
export const CW = 7.3;
export const UW = 6.3;

export interface Slot {
  side: "r" | "l";
  row: 0 | 1;
  /** Left edge of the label's box. */
  a: number;
  w: number;
}

export interface LabelPick {
  /** The best score's slot; null when no run is scored. */
  b: Slot | null;
  /** The reference's slot. */
  r: Slot;
}

/**
 * Labels at the top of the plate: the best score beside its triangle, the reference beside its
 * dashed line; each goes to the side with room, and the two never meet. Each label tries
 * (side, row) slots and the cheapest valid pair wins: the same row beats a second row, the right
 * of its line beats the left. A slot is valid if it stays on the plate and no line or marker runs
 * through it. `obstacles` are every vertical on the plate (the reference, the best mean, the others).
 */
export function pickLabels(o: {
  width: number;
  ref: number;
  refW: number;
  best: { x: number; w: number } | null;
  obstacles: readonly number[];
}): LabelPick {
  const { width: W, ref, refW: wr, best } = o;
  const slot = (side: "r" | "l", row: 0 | 1, x: number, w: number, gap: number): Slot => ({
    side,
    row,
    a: side === "r" ? x + gap : x - gap - w,
    w,
  });
  const ok = (t: Slot, own: number) =>
    t.a >= 3 &&
    t.a + t.w <= W - 3 &&
    o.obstacles.every((v) => v === own || v < t.a - 2 || v > t.a + t.w + 2);
  const sides: ["r" | "l", 0 | 1][] = [
    ["r", 0],
    ["l", 0],
    ["r", 1],
    ["l", 1],
  ];
  const slots = (x: number, w: number, gap: number, own: number) =>
    sides.map(([sd, rw]) => slot(sd, rw, x, w, gap)).filter((t) => ok(t, own));
  const rs = slots(ref, wr, 6, ref);
  const bs: (Slot | null)[] = best ? slots(best.x, best.w, 9, best.x) : [null];
  let pick: LabelPick | null = null;
  let cost = Infinity;
  for (const r of rs)
    for (const b of bs) {
      if (b && b.row === r.row && b.a < r.a + r.w + 8 && r.a < b.a + b.w + 8) continue; // two labels on one row keep 8 px apart
      const c = (b ? b.row * 4 + Number(b.side === "l") : 0) + r.row * 4 + Number(r.side === "l");
      if (c < cost) {
        cost = c;
        pick = { b, r };
      }
    }
  // nothing fits (a very narrow plate): still drawn, never silently dropped
  return pick ?? { b: best ? slot("l", 1, best.x, best.w, 9) : null, r: slot("r", 0, ref, wr, 6) };
}

/** What the idle plate draws from: the runs, and the paths fetched for each. */
export interface FieldSnap {
  runs: readonly Run[];
  data: ReadonlyMap<string, PathsData>;
  /** Runs whose paths did not load: said plainly, never counted as runs without flights. */
  failed: ReadonlySet<string>;
}

export interface FieldPlate {
  options: Plot.PlotOptions;
  /** How many paths are on the plate. */
  flights: number;
  /** Accessible name. */
  label: string;
}

/** "All test flights from 14 runs." or what could not be said. */
export function fieldLead(nRuns: number, nFail: number, nData: number): string {
  if (!nFail) return `All test flights from ${nRuns} run${nRuns === 1 ? "" : "s"}.`;
  if (nData === 0) return "Flight paths could not be loaded.";
  return `Test flights from ${nRuns - nFail} of ${nRuns} runs.`;
}

/** The paths on the plate and how many flights that is, in drawing order (the best run's again on top by the caller). */
export function fieldPaths(snap: FieldSnap): {
  paths: PathRun[];
  best: PathRun[];
  flights: number;
} {
  const best = bestRun(snap.runs);
  const all: PathRun[] = [];
  const top: PathRun[] = [];
  let n = 0;
  const push = (into: PathRun[], pts: readonly Pt[], kind: PathKind) => {
    const last = into[into.length - 1];
    if (last && last.kind === kind) last.paths.push(pts);
    else into.push({ kind, paths: [pts] });
  };
  for (const r of snap.runs) {
    const data = snap.data.get(r.run_id);
    if (!data) continue;
    for (const f of data.flights ?? []) {
      const segs = flightSegs(f);
      if (!segs.length) continue;
      n++;
      for (const [pts, brk] of segs) {
        push(all, pts, brk ? "break" : "faint");
        if (best && r.run_id === best.run_id) push(top, pts, brk ? "break" : "faint");
      }
    }
  }
  return { paths: all, best: top, flights: n };
}

/** The distinct columns of the other scored runs' means (one marker per column, never on the best run's). */
export function otherMeans(
  runs: readonly Run[],
  best: Run | null,
  column: (m: number) => number,
): number[] {
  const taken = new Set<number>(best ? [column(best.primary_score_m!)] : []);
  const out: number[] = [];
  for (const r of runs) {
    if (r.primary_score_m == null || r === best) continue;
    const x = column(r.primary_score_m);
    if (taken.has(x)) continue;
    taken.add(x);
    out.push(x);
  }
  return out;
}

/** Width of `text` in px in `face` at 12 px / 500 (the plate's labels); an estimate where there is no canvas. */
export type MeasureText = (face: "mono" | "ui", text: string) => number;

let canvas: CanvasRenderingContext2D | null | undefined;
export const measureText: MeasureText = (face, text) => {
  if (canvas === undefined) {
    try {
      canvas =
        typeof document === "undefined" ? null : document.createElement("canvas").getContext("2d");
    } catch {
      canvas = null;
    }
  }
  if (!canvas) return text.length * (face === "mono" ? CW : UW);
  const family = getComputedStyle(document.documentElement)
    .getPropertyValue(face === "mono" ? "--font-mono" : "--font-ui")
    .trim();
  canvas.font = `500 12px ${family || (face === "mono" ? "monospace" : "sans-serif")}`;
  return canvas.measureText(text).width;
};

/**
 * Pixel-space plot sized to the plate's box (the caller measures it), so every 1 px line sits on
 * whole pixels at any width. Null when the box is too small to draw.
 */
export function fieldPlot(
  W: number,
  H: number,
  snap: FieldSnap,
  styles: Styles,
  measure: MeasureText = measureText,
): FieldPlate | null {
  if (W < 40 || H < 40) return null;
  const gy = H - FP_AXIS; // the ground line's pixel row
  const f = makeFrame(W, H, FP_PAD, W - FP_PAD, gy + 0.5, (FP_Z10 * gy) / 10);
  const best = bestRun(snap.runs);
  const { paths, best: top, flights } = fieldPaths(snap);
  const colOf = (m: number) => col(f.px(m));
  const ref = colOf(REF_M);
  const others = otherMeans(snap.runs, best, colOf);
  const bx = best ? colOf(best.primary_score_m!) : null;

  const refText = `classic_balsa ${REF_M.toFixed(2)} m`;
  const bestDigits = best ? fmtMetres(best.primary_score_m) : "";
  const wr = refText.length * UW;
  const wb = bestDigits.length * CW + 2 * UW; // the unit and its space are set in the UI face
  const pick = pickLabels({
    width: W,
    ref,
    refW: wr,
    best: best && bx != null ? { x: bx, w: wb } : null,
    obstacles: [ref, ...(bx != null ? [bx] : []), ...others],
  });
  const gridTop = pick.r.row || pick.b?.row ? FP_GRID_TOP + 12 : FP_GRID_TOP; // a label on a second row: the grid starts below it

  const marks: Mark[] = [...fieldMarks(f, { gridTop, gridBottom: gy, refBottom: gy, styles })];
  // ruler: ticks under the ground line and the numerals
  const rulerX = (m: number) => (m === 0 ? FP_PAD : m === 50 ? W - FP_PAD : f.px(m));
  marks.push(
    Plot.ruleX(
      RULER.map((m) => f.m(col(rulerX(m)))),
      { y1: f.z(gy), y2: f.z(gy + 4), stroke: "var(--ink-3)", shapeRendering: "crispEdges", ...rx },
    ),
    Plot.text(
      RULER.map((m) => ({ m: f.m(r1(rulerX(m))), t: numeral(m) })),
      {
        x: "m",
        frameAnchor: "top",
        lineAnchor: "bottom",
        dy: H - 6 - OFFSET,
        dx: -OFFSET,
        text: "t",
        textAnchor: "middle",
        fill: "var(--ink-3)",
        fontFamily: "var(--font-mono)",
        fontSize: "11px",
        fontVariant: "normal",
        fontWeight: 400,
      },
    ),
  );
  const kindClass = (k: PathKind) => (k === "break" ? styles.break : styles.faint);
  for (const run of paths)
    marks.push(
      pathMark(
        f,
        run.paths,
        kindClass(run.kind),
        run.kind === "break" ? "var(--break)" : "var(--ink)",
      ),
    );
  for (const run of top)
    marks.push(
      pathMark(
        f,
        run.paths,
        run.kind === "break" ? styles.bestBreak : styles.best,
        run.kind === "break" ? "var(--break)" : "var(--ink)",
      ),
    );
  const bestData = best ? snap.data.get(best.run_id) : null;
  if (bestData)
    marks.push(
      ...landingTicks(f, bestData.seeds ?? [], 1, 2, gy - FP_TICK_H, gy, styles, [
        FP_PAD + 1,
        W - FP_PAD - 1,
      ]),
    );
  // the other scored runs' means: a short stem and a small triangle hanging from the top edge, no label (one per distinct column)
  if (others.length)
    marks.push(
      Plot.ruleX(
        others.map((x) => f.m(x)),
        {
          y1: f.z(0),
          y2: f.z(16),
          stroke: "var(--ink-2)",
          shapeRendering: "crispEdges",
          className: styles.otherStem,
          ...rx,
        },
      ),
      ...others.map((x) => triangle(f, x, 3, 6, "var(--ink-2)", styles.otherMark)),
    );
  // the best run's mean: a solid line the full height of the plate, its triangle hanging from the top edge, the score beside the triangle
  if (best && bx != null)
    marks.push(
      Plot.ruleX([f.m(bx)], {
        y1: f.z(0),
        y2: f.z(gy),
        stroke: "var(--ink)",
        shapeRendering: "crispEdges",
        className: styles.stem,
        ...rx,
      }),
      triangle(f, bx, 6, 10, "var(--ink)", styles.mark),
    );
  // labels
  const label = (
    text: string,
    x: number,
    row: number,
    anchor: "start" | "end",
    face: "mono" | "ui",
    fill: string,
  ): Mark =>
    Plot.text([text], {
      frameAnchor: "top-left",
      lineAnchor: "bottom",
      dx: x - OFFSET,
      dy: FP_LABEL_BASE + row * 14 - OFFSET,
      textAnchor: anchor,
      fill,
      fontFamily: face === "mono" ? "var(--font-mono)" : "var(--font-ui)",
      fontSize: "12px",
      fontVariant: "normal",
      fontWeight: face === "mono" || text === " m" ? 500 : 400,
    });
  if (pick.b && best) {
    // the score's digits in the mono face, its unit in the UI face, one run of text
    const unit = " m";
    const wu = measure("ui", unit);
    const wd = measure("mono", bestDigits);
    const start = pick.b.side === "r" ? pick.b.a : pick.b.a + pick.b.w - (wd + wu);
    marks.push(
      label(bestDigits, start, pick.b.row, "start", "mono", "var(--ink)"),
      label(unit, start + wd, pick.b.row, "start", "ui", "var(--ink)"),
    );
  }
  marks.push(
    pick.r.side === "r"
      ? label(refText, pick.r.a, pick.r.row, "start", "ui", "var(--ink-2)")
      : label(refText, pick.r.a + pick.r.w, pick.r.row, "end", "ui", "var(--ink-2)"),
  );

  const nRuns = snap.runs.length;
  const lead = fieldLead(nRuns, snap.failed.size, snap.data.size);
  const label_ = `${lead} ${best ? `Best primary score ${fmtMetres(best.primary_score_m)} m, ${best.run_id}.` : "No run has been scored yet."} Reference ${refText}.`;
  return { options: plotOptions(f, marks), flights, label: label_ };
}
