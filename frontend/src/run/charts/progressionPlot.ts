// The progression chart as Plot options. The x scale is pixels (a flight's slot on the ground line is laid out by
// progressionLayout, which also decides the legend and the gutter) and the y scale is metres; texts and legend items that
// sit at a pixel row go through layout.yAt. Colours are CSS variables, so a theme change needs no redraw.
import * as Plot from "@observablehq/plot";
import { plotStyle } from "../../compare/plotCommon";
import type { Flight } from "../types";
import { CH, rowOf, type ProgressionLayout } from "./progressionLayout";
import { windShape, windSymbol, type WindShape } from "./wind";
import s from "./charts.module.css";

// every text of the chart is in the UI face (the legacy rule `.pg-svg text` beat its mono `font` shorthands)
const UI = "var(--font-ui)";
const baselineShift = (fontPx: number) => 0.32 * fontPx;

export interface ProgressionView {
  flights: readonly Flight[];
  selected: number | null;
}

/** Plot options for the empty state: one sentence centred in the panel. */
export function emptyProgressionOptions(w: number, h: number): Plot.PlotOptions {
  return {
    ...plotStyle,
    width: w,
    height: h,
    margin: 0,
    x: { axis: null },
    y: { axis: null },
    marks: [
      Plot.text(["No test flights yet. Each landing is drawn here as it happens."], {
        frameAnchor: "middle",
        fill: "var(--ink-2)",
        fontFamily: UI,
        fontSize: 13,
      }),
    ],
  };
}

export function progressionOptions(L: ProgressionLayout, view: ProgressionView): Plot.PlotOptions {
  const { flights, selected } = view;
  const { pad, w, h } = L;
  const plotR = w - pad.r;
  const ruleX = pad.l - 12;
  const marks: Plot.Markish[] = [];
  // Plot moves a rule half a pixel onto the pixel grid (rows for ruleY, columns for ruleX); a rule laid on a whole pixel row is then one crisp pixel line.
  const snapY = (v: number) => L.yAt(Math.round(rowOf(L, v)));

  /** A text whose baseline sits on pixel row `row`. */
  const text = (
    data: { x: number; row: number; t: string }[],
    o: Plot.TextOptions & { size?: number },
  ) => {
    const { size = 11, ...rest } = o;
    return Plot.text(
      data.map((d) => ({ x: d.x, y: L.yAt(d.row - baselineShift(size)), t: d.t })),
      { x: "x", y: "y", text: "t", fontSize: size, ...rest },
    );
  };

  // legend: wind shapes present, then break
  const legendDots = new Map<WindShape, { x: number; y: number }[]>();
  const legendText: { x: number; row: number; t: string }[] = [];
  let lx = pad.l;
  for (const wd of L.winds) {
    const shape = windShape(wd);
    const list = legendDots.get(shape) ?? [];
    list.push({ x: lx + 5, y: L.yAt(L.windY) });
    legendDots.set(shape, list);
    legendText.push({ x: lx + 14, row: L.windY + 4, t: String(wd).replace(/_/g, " ") });
    lx += 22 + String(wd).length * CH;
  }
  for (const [shape, data] of legendDots) {
    marks.push(
      Plot.dot(data, {
        x: "x",
        y: "y",
        r: 3.6,
        symbol: windSymbol(shape),
        fill: "var(--ink-2)",
        stroke: "none",
      }),
    );
  }
  marks.push(
    text(legendText, { textAnchor: "start", fill: "var(--ink-2)", fontFamily: UI, size: 12 }),
  );
  if (L.hasBreak) {
    marks.push(
      Plot.dot([{ x: lx + 5, y: L.yAt(L.windY) }], {
        x: "x",
        y: "y",
        r: 5.5,
        fill: "none",
        stroke: "var(--break)",
        strokeWidth: 1.4,
        className: s.ring ?? "",
      }),
      text([{ x: lx + 16, row: L.windY + 4, t: "break" }], {
        textAnchor: "start",
        fill: "var(--break-text)",
        fontFamily: UI,
        size: 12,
      }),
    );
  }
  // narrow key: sample + label per line, right-aligned in the first legend row
  let kx = w - pad.r - L.keyW;
  for (const e of L.keyEntries) {
    marks.push(
      Plot.ruleY([L.yAt(12)], {
        x1: kx,
        x2: kx + 14,
        stroke: e.kind === "ref" ? "var(--ink-3)" : "var(--ink)",
        strokeDasharray: e.kind === "ref" ? "2 4" : "6 4",
      }),
      text([{ x: kx + 19, row: 16, t: e.text }], {
        textAnchor: "start",
        fill: e.kind === "ref" ? "var(--ink-2)" : "var(--ink)",
        fontFamily: UI,
      }),
    );
    kx += 14 + 5 + e.text.length * CH + 14;
  }

  const selF = flights.findIndex((f) => f.index === selected);
  if (selF >= 0) {
    const bw = Math.min(L.slot, 40);
    const x = L.sx(selF);
    marks.push(
      Plot.rect([{ x1: x - bw / 2, x2: x + bw / 2, y1: L.yMin, y2: L.yMax }], {
        x1: "x1",
        x2: "x2",
        y1: "y1",
        y2: "y2",
        insetTop: -4,
        insetBottom: -4,
        fill: "var(--raised)",
        className: s.selband ?? "",
      }),
    );
  }

  // metre rule on the left: alternating blocks every `step` metres
  const blocks = { a: [] as { y1: number; y2: number }[], b: [] as { y1: number; y2: number }[] };
  for (const v of L.ticks) {
    if (v >= L.yMax - 1e-6) continue;
    const idx = Math.round(v / L.step);
    (idx % 2 === 0 ? blocks.a : blocks.b).push({ y1: v, y2: Math.min(v + L.step, L.yMax) });
  }
  for (const [list, fill] of [
    [blocks.a, "var(--ink)"],
    [blocks.b, "var(--line)"],
  ] as const) {
    marks.push(Plot.rect(list, { x1: ruleX, x2: ruleX + 5, y1: "y1", y2: "y2", fill }));
  }
  marks.push(
    Plot.ruleY(L.ticks.filter((v) => Math.abs(v) >= 1e-9).map(snapY), {
      x1: pad.l - 4,
      x2: plotR,
      stroke: "var(--line)",
      strokeWidth: 1,
    }),
    Plot.ruleY(L.ticks.filter((v) => Math.abs(v) < 1e-9).map(snapY), {
      x1: pad.l - 4,
      x2: plotR,
      stroke: "var(--ink-3)",
      strokeWidth: 1,
    }),
    Plot.text(L.ticks, {
      x: ruleX - 5,
      y: (v: number) => v,
      text: (v: number) => String(v),
      textAnchor: "end",
      fill: "var(--ink-2)",
      fontFamily: UI,
      fontSize: 11,
    }),
    // unit sits above the axis, in the legend row, clear of the top tick
    text([{ x: ruleX - 5, row: 15, t: "m" }], {
      textAnchor: "end",
      fill: "var(--ink-2)",
      fontFamily: UI,
    }),
  );

  // reference and held-out mean
  for (const ln of L.lines) {
    marks.push(
      Plot.ruleY([snapY(ln.v)], {
        x1: pad.l - 4,
        x2: plotR,
        stroke: ln.kind === "ref" ? "var(--ink-3)" : "var(--ink)",
        strokeWidth: 1,
        strokeDasharray: ln.kind === "ref" ? "2 4" : "6 4",
      }),
    );
  }
  if (L.gutter) {
    // two-line labels in the gutter, each aligned to its own line; nudged apart with a leader
    L.lines.forEach((ln, k) => {
      const py = L.labelY[k] ?? rowOf(L, ln.v);
      const y = rowOf(L, ln.v);
      if (Math.abs(py - y) > 2) {
        marks.push(
          Plot.link([0], {
            x1: plotR,
            y1: ln.v,
            x2: plotR + 6,
            y2: L.yAt(py),
            stroke: "var(--ink-3)",
            strokeWidth: 1,
          }),
        );
      }
      const fill = ln.kind === "ref" ? "var(--ink-2)" : "var(--ink)";
      marks.push(
        text(
          [
            { x: plotR + 9, row: py - 3, t: ln.a },
            { x: plotR + 9, row: py + 11, t: ln.b },
          ],
          { textAnchor: "start", fill, fontFamily: UI },
        ),
      );
    });
  }

  // budget slots not flown yet: a faint tick on the ground line and their number
  const n = flights.length;
  const y0 = rowOf(L, 0);
  const unflown: { x: number; row: number; t: string }[] = [];
  const ticksRest: number[] = [];
  for (let i = n; i < L.slots; i++) {
    ticksRest.push(L.sx(i));
    if (i % L.every === 0) unflown.push({ x: L.sx(i), row: h - 7, t: String(i + 1) });
  }
  marks.push(
    Plot.ruleX(ticksRest, {
      x: (x: number) => x,
      y1: L.yAt(y0 - 3),
      y2: L.yAt(y0 + 3),
      stroke: "var(--line)",
      strokeWidth: 1,
    }),
    text(unflown, { textAnchor: "middle", fill: "var(--ink-2)", fontFamily: UI }),
  );

  // flights
  type State = "pt" | "sel" | "brk";
  const stateOf = (f: Flight): State =>
    f.structural_failure ? "brk" : f.index === selected ? "sel" : "pt";
  const groups: Record<State, { x: number; y: number; wind: string }[]> = {
    pt: [],
    sel: [],
    brk: [],
  };
  const rings: { x: number; y: number }[] = [];
  const flown: { x: number; row: number; t: string; sel: boolean }[] = [];
  flights.forEach((f, i) => {
    const x = L.sx(i);
    groups[stateOf(f)].push({ x, y: f.x_land_m, wind: f.wind });
    if (f.structural_failure) rings.push({ x, y: f.x_land_m });
    // flown numbers read --ink, the slots still to fly --ink-2 (both pass 4.5:1 in both themes)
    if (i % L.every === 0 || f.index === selected)
      flown.push({ x, row: h - 7, t: String(f.index), sel: f.index === selected });
  });
  const stems: Record<State, { stroke: string; width: number; cls: string }> = {
    pt: { stroke: "var(--path-old)", width: 1, cls: "" },
    sel: { stroke: "var(--ink)", width: 1.6, cls: s.stemSel ?? "" },
    brk: { stroke: "var(--break)", width: 1, cls: s.stemBrk ?? "" },
  };
  for (const st of ["pt", "sel", "brk"] as const) {
    const list = groups[st];
    if (!list.length) continue;
    marks.push(
      Plot.ruleX(list, {
        x: "x",
        y1: 0,
        y2: "y",
        stroke: stems[st].stroke,
        strokeWidth: stems[st].width,
        className: stems[st].cls,
      }),
    );
  }
  for (const st of ["pt", "sel", "brk"] as const) {
    const byShape = new Map<WindShape, { x: number; y: number }[]>();
    for (const d of groups[st]) {
      const shape = windShape(d.wind);
      byShape.set(shape, [...(byShape.get(shape) ?? []), d]);
    }
    for (const [shape, data] of byShape) {
      marks.push(
        Plot.dot(data, {
          x: "x",
          y: "y",
          r: st === "sel" ? 5.4 : 4.4,
          symbol: windSymbol(shape),
          fill: st === "brk" ? "var(--break)" : "var(--ink)",
          stroke: "none",
          className: st === "brk" ? (s.markBrk ?? "") : "",
        }),
      );
    }
  }
  if (rings.length) {
    marks.push(
      Plot.dot(rings, {
        x: "x",
        y: "y",
        r: 8,
        fill: "none",
        stroke: "var(--break)",
        strokeWidth: 1.4,
        className: s.ring ?? "",
      }),
    );
  }
  marks.push(
    text(
      flown.filter((d) => !d.sel),
      { textAnchor: "middle", fill: "var(--ink)", fontFamily: UI },
    ),
    text(
      flown.filter((d) => d.sel),
      { textAnchor: "middle", fill: "var(--ink)", fontFamily: UI, fontWeight: 500 },
    ),
  );

  return {
    ...plotStyle,
    width: w,
    height: h,
    marginLeft: pad.l,
    marginRight: pad.r,
    marginTop: pad.t,
    marginBottom: pad.b,
    x: { axis: null, domain: [pad.l, plotR] },
    y: { axis: null, domain: [L.yMin, L.yMax] },
    marks,
  };
}
