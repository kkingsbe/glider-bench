// One telemetry plot as Plot options. The second series is drawn on the first's scale, rescaled, and its own
// ticks are texts on the right: Plot has a single y scale per plot, and this keeps the dashed line's own range.
import * as Plot from "@observablehq/plot";
import { plotStyle } from "../../compare/plotCommon";
import type { ReplayFrame } from "../types";
import { PAD, tickLabel, type Geom, type PlotDef } from "./telemetryModel";

const INK2 = "var(--ink-2)";

/** The options of the placeholder drawn where there is no plot: one sentence in the middle. */
export function noteOptions(w: number, h: number, note: string): Plot.PlotOptions {
  return {
    ...plotStyle,
    width: w,
    height: h,
    margin: 0,
    x: { axis: null },
    y: { axis: null },
    marks: [Plot.text([note], { frameAnchor: "middle", fill: INK2 })],
  };
}

export function telePlotOptions(
  frames: readonly ReplayFrame[],
  def: PlotDef,
  g: Geom,
): Plot.PlotOptions {
  const [a0, a1] = g.ra;
  const toA = (v: number) => (g.rb ? a0 + ((v - g.rb[0]) / (g.rb[1] - g.rb[0])) * (a1 - a0) : v);
  const pxPerA = (g.py1 - g.py0) / (a1 - a0);
  // Plot lays a rule half a pixel onto the pixel grid: rules placed on whole rows and columns are crisp one-pixel lines
  const snapA = (v: number) => a0 + (g.py1 - Math.round(g.py1 - (v - a0) * pxPerA)) / pxPerA;
  const snapT = (t: number) =>
    g.t0 + ((Math.round(g.sx(t)) - g.px0) / (g.px1 - g.px0)) * (g.t1 - g.t0);
  const series = (key: keyof ReplayFrame, map: (v: number) => number) =>
    frames.map((f) => {
      const v = f[key];
      return { t: Number(f.t) || 0, y: typeof v === "number" && Number.isFinite(v) ? map(v) : NaN };
    });
  const marks: Plot.Markish[] = [
    // grid and left ticks (series a)
    Plot.ruleY(g.tka.map(snapA), { stroke: "var(--line)", strokeWidth: 1 }),
    Plot.text(g.tka, {
      frameAnchor: "left",
      y: (v: number) => v,
      text: tickLabel,
      dx: -5,
      textAnchor: "end",
      fill: INK2,
    }),
  ];
  if (g.rb) {
    // tick labels are text: --ink-2 in both themes (--ink-3 stays for the dashed series line)
    marks.push(
      Plot.text(g.tkb, {
        frameAnchor: "right",
        y: toA,
        text: tickLabel,
        dx: 5,
        textAnchor: "start",
        fill: INK2,
      }),
    );
  }
  // time axis: a 3px tick under the plot and the label 4px below it
  marks.push(
    Plot.ruleX(g.tkt, {
      x: (d: { t: number }) => snapT(d.t),
      y1: a0,
      y2: a0 - 3 / pxPerA,
      stroke: "var(--line)",
      strokeWidth: 1,
    }),
    Plot.text(g.tkt, {
      x: (d: { t: number }) => snapT(d.t),
      y: a0,
      text: "label",
      dy: 4,
      lineAnchor: "top",
      textAnchor: "middle",
      fill: INK2,
    }),
  );
  // limit line (stress eta = 1)
  const limit = def.a.limit;
  if (limit != null && limit >= a0 && limit <= a1) {
    marks.push(
      Plot.ruleY([snapA(limit)], {
        stroke: "var(--break)",
        strokeWidth: 1,
        strokeDasharray: "4 4",
      }),
    );
  }
  // series: a non-finite value breaks the line instead of drawing to 0
  const line = (data: { t: number; y: number }[], o: Plot.LineOptions) =>
    Plot.line(data, { x: "t", y: "y", ...o });
  if (def.b) {
    marks.push(
      line(series(def.b.key, toA), {
        stroke: "var(--ink-3)",
        strokeWidth: 1.4,
        strokeDasharray: "5 3",
      }),
    );
  }
  marks.push(
    line(
      series(def.a.key, (v) => v),
      { stroke: "var(--ink)", strokeWidth: 1.7 },
    ),
  );
  return {
    ...plotStyle,
    width: g.w,
    height: g.h,
    marginLeft: g.px0,
    marginRight: g.w - g.px1,
    marginTop: PAD.t,
    marginBottom: PAD.b,
    x: { axis: null, domain: [g.t0, g.t1] },
    y: { axis: null, domain: [a0, a1] },
    marks,
  };
}
