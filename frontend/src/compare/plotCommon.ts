import * as Plot from "@observablehq/plot";
import { fmtMetres } from "../lib/format";
import { referenceLabel } from "./panels";
import type { Group } from "./types";

/** Plot inherits type and colour from CSS; marks use CSS variables, so a theme change needs no redraw. */
export const plotStyle = {
  style: {
    background: "transparent",
    color: "var(--ink-3)",
    fontFamily: "var(--font-mono)",
    fontSize: "11px",
    overflow: "visible",
  },
} satisfies Pick<Plot.PlotOptions, "style">;

/** Dashed classic_balsa and dotted starter lines, each labelled and only where measured. */
export function refMarks(group: Group, anchorX: "x0" | "xEnd"): Plot.Markish[] {
  const out: Plot.Markish[] = [];
  const lines: { y: number; text: string; dash: string; dy: number }[] = [];
  if (group.reference) {
    lines.push({
      y: group.reference.score_m,
      text: `${referenceLabel(group)} ${fmtMetres(group.reference.score_m, 1)} m`,
      dash: "2 3",
      dy: -5,
    });
  }
  if (group.starter) {
    lines.push({
      y: group.starter.score_m,
      text: `starter ${fmtMetres(group.starter.score_m, 1)} m`,
      dash: "1 4",
      dy: 11,
    });
  }
  for (const l of lines) {
    out.push(
      Plot.ruleY([l.y], { stroke: "var(--ink-3)", strokeDasharray: l.dash, strokeOpacity: 0.8 }),
    );
    out.push(
      Plot.text([{ y: l.y, t: l.text }], {
        frameAnchor: anchorX === "x0" ? "right" : "left",
        y: "y",
        text: "t",
        dy: l.dy,
        textAnchor: anchorX === "x0" ? "end" : "start",
        fill: "var(--ink-2)",
        stroke: "var(--plate)",
        strokeWidth: 4,
      }),
    );
  }
  return out;
}
