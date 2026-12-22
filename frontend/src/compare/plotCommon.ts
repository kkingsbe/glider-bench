import type * as Plot from "@observablehq/plot";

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
