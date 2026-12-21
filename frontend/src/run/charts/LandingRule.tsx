import * as Plot from "@observablehq/plot";
import { useMemo } from "react";
import { plotStyle } from "../../compare/plotCommon";
import { PlotSvg } from "../../lib/PlotSvg";
import type { SeedResult } from "../types";
import { ruleGeometry, type RuleOptions } from "./ruleGeometry";
import type { PathContext, WindSymbol } from "./wind";
import s from "./charts.module.css";

/** A cross 5 px wide and tall, the cap on a break's tick. */
const CROSS: WindSymbol = {
  draw(c: PathContext) {
    c.moveTo(-2.5, -2.5);
    c.lineTo(2.5, 2.5);
    c.moveTo(2.5, -2.5);
    c.lineTo(-2.5, 2.5);
  },
};

/** The primary score's marker: a triangle hanging from its tip, which sits at the symbol's centre. */
const scoreSymbol = (triH: number): WindSymbol => ({
  draw(c: PathContext) {
    c.moveTo(0, 0);
    c.lineTo(-5, -triH);
    c.lineTo(5, -triH);
    c.closePath();
  },
});

const seedTitle = (d: SeedResult) =>
  `${d.name} ${d.x_land_m.toFixed(2)} m${d.structural_failure ? ", break" : ""}`;

/**
 * The 20 held-out landings on one 0..max metre rule, the way the runs table draws them: bone tick per seed, red for a break
 * (with a cross cap, so it does not rest on red alone), a triangle for the primary score, a dashed line for the reference.
 * x is metres; y is pixel rows from the top (a plain pixel scale), so the marks sit where the layout says.
 */
export function LandingRule({ seeds, ...o }: { seeds: readonly SeedResult[] } & RuleOptions) {
  const { score = null, reference = null, width = 640, height = 58, compact = false } = o;
  const options = useMemo(() => {
    const g = ruleGeometry(seeds, { score, reference, width, height, compact });
    const ok = seeds.filter((d) => !d.structural_failure);
    const broke = seeds.filter((d) => d.structural_failure);
    const text = 11 * 0.32;
    const marks: Plot.Markish[] = [];
    for (const [parity, fill] of [
      [0, "var(--ink)"],
      [1, "var(--line)"],
    ] as const) {
      marks.push(
        Plot.rect(
          g.blocks.filter((_, i) => i % 2 === parity),
          { x1: (v: number) => v, x2: (v: number) => v + 5, y1: g.base + 1, y2: g.base + 5, fill },
        ),
      );
    }
    marks.push(
      Plot.ruleY([g.base], { x1: g.min, x2: g.max, stroke: "var(--ink-3)", strokeWidth: 1 }),
      Plot.text(g.labels, {
        x: (v: number) => v,
        y: g.base + g.labelY - text,
        text: (v: number) => `${v}${v === g.max ? " m" : ""}`,
        textAnchor: "middle",
        fill: "var(--ink-2)",
        fontFamily: "var(--font-mono)",
        fontSize: 11,
      }),
    );
    if (reference != null) {
      marks.push(
        Plot.ruleX([reference], {
          y1: 2,
          y2: g.base,
          stroke: "var(--ink-3)",
          strokeWidth: 1,
          strokeDasharray: "2 4",
        }),
      );
    }
    marks.push(
      Plot.ruleX(ok, {
        x: "x_land_m",
        y1: g.base - g.tickH,
        y2: g.base - 1,
        stroke: "var(--ink)",
        strokeWidth: 1.5,
        title: seedTitle,
        className: s.lrTick ?? "",
      }),
    );
    if (broke.length) {
      marks.push(
        Plot.ruleX(broke, {
          x: "x_land_m",
          y1: g.base - g.tickH,
          y2: g.base - 1,
          stroke: "var(--break)",
          strokeWidth: 1.5,
          title: seedTitle,
          className: s.lrBreak ?? "",
        }),
        Plot.dot(broke, {
          x: "x_land_m",
          y: g.base - g.capY + 2.5,
          symbol: CROSS,
          r: 3,
          fill: "none",
          stroke: "var(--break)",
          strokeWidth: 1,
          className: s.lrBreak ?? "",
        }),
      );
    }
    if (score != null) {
      marks.push(
        Plot.dot([score], {
          x: (v: number) => v,
          y: g.base - g.triTip,
          symbol: scoreSymbol(g.triH),
          r: 3,
          fill: "var(--ink)",
          stroke: "none",
          title: () => `Primary score ${score.toFixed(2)} m`,
        }),
      );
    }
    return {
      options: {
        ...plotStyle,
        width: g.width,
        height: g.height,
        margin: 0,
        marginLeft: g.padL,
        marginRight: g.padR,
        x: { axis: null, domain: [g.min, g.max] },
        y: { axis: null, domain: [g.height, 0] },
        marks,
      } satisfies Plot.PlotOptions,
      label: g.label,
    };
  }, [seeds, score, reference, width, height, compact]);
  return <PlotSvg options={options.options} label={options.label} className={s.lrPlot} />;
}
