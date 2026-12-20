import * as Plot from "@observablehq/plot";
import { memo, useLayoutEffect, useRef, type CSSProperties } from "react";

interface Props {
  /** Memoise it: the plot is drawn again whenever it changes identity. */
  options: Plot.PlotOptions | null;
  /** Accessible name; omit for a decorative plot (aria-hidden). */
  label?: string | undefined;
  className?: string | undefined;
  style?: CSSProperties | undefined;
}

/** Draws an Observable Plot into a block that takes the plot's own size. */
export const PlotSvg = memo(function PlotSvg({ options, label, className, style }: Props) {
  const host = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = host.current;
    if (!el) return;
    if (!options) {
      el.replaceChildren();
      return;
    }
    const svg = Plot.plot(options);
    if (!(svg instanceof SVGSVGElement)) return;
    if (label) {
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", label);
    } else {
      svg.setAttribute("aria-hidden", "true");
      svg.setAttribute("focusable", "false");
    }
    el.replaceChildren(svg);
  }, [options, label]);
  return <div ref={host} className={className} style={style} />;
});
