import * as Plot from "@observablehq/plot";
import { useContext, useEffect, useRef, useState, type RefObject } from "react";
import { applyHighlight, HighlightContext } from "./highlight";

/** Width of an element, tracked with a ResizeObserver; 0 until measured. */
export function useWidth(ref: RefObject<HTMLElement | null>): number {
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => {
      if (entry) setW(Math.round(entry.contentRect.width));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return w;
}

export interface PlotTag {
  run?: string;
  mg?: string;
  /** Opens #/run/<run> on click. */
  open?: boolean;
}

/** Marks are tagged through a class `cmpN`; this finds the element Plot made for each one. */
export const tagClass = (i: number) => `cmp${i}`;

export function tagMarks(svg: SVGSVGElement, tags: readonly PlotTag[]): void {
  tags.forEach((t, i) => {
    const el = svg.querySelector<SVGElement>(`.${tagClass(i)}`);
    if (!el) return;
    if (t.run) el.dataset.run = t.run;
    if (t.mg) el.dataset.mg = t.mg;
    if (t.open) el.dataset.open = "1";
  });
}

/**
 * Draws a Plot into `host` whenever `build` changes identity (memoise it) or the width changes.
 * Colours are CSS variables, so a theme change needs no redraw. The shared highlight is
 * re-applied after each draw and on each hover change.
 */
export function usePlot(
  host: RefObject<HTMLDivElement | null>,
  width: number,
  build: (width: number) => { options: Plot.PlotOptions; tags: PlotTag[]; label: string } | null,
): void {
  const hl = useContext(HighlightContext);
  const hlRef = useRef(hl);
  useEffect(() => {
    hlRef.current = hl;
  });
  useEffect(() => {
    const el = host.current;
    if (!el || width <= 0) return;
    const spec = build(width);
    if (!spec) {
      el.replaceChildren();
      return;
    }
    const svg = Plot.plot({ ...spec.options, width });
    if (!(svg instanceof SVGSVGElement)) return;
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", spec.label);
    tagMarks(svg, spec.tags);
    el.replaceChildren(svg);
    applyHighlight(el, hlRef.current);
  }, [host, width, build]);
  useEffect(() => {
    if (host.current) applyHighlight(host.current, hl);
  }, [host, hl]);
}
