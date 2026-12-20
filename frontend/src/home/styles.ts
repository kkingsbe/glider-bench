import sig from "./Signature.module.css";
import type { Styles } from "./signature";

/** The classes the signature plots' marks carry (see Signature.module.css). */
export const plotStyles: Styles = {
  grid: sig.grid,
  faint: sig.faint,
  latest: sig.latest,
  break: sig.break,
  best: sig.best,
  bestBreak: sig.bestBreak,
};

export const rowPlotClass = sig.rowPlot;
export const fieldPlotClass = sig.fieldPlot;
