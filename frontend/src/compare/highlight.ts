import { createContext, useContext, useEffect, type RefObject } from "react";

/** What the pointer or keyboard focus is on: a run, or a whole model group. */
export interface Highlight {
  run: string | null;
  mg: string | null;
}

export const NO_HIGHLIGHT: Highlight = { run: null, mg: null };

export const HighlightContext = createContext<Highlight>(NO_HIGHLIGHT);

/**
 * Elements opt in with `data-run` and/or `data-mg`. A run highlight lights that run and its
 * model-group labels; a group highlight lights every run of the group. Everything else dims.
 */
export function applyHighlight(root: Element, hl: Highlight): void {
  const active = hl.run !== null || hl.mg !== null;
  for (const el of root.querySelectorAll<HTMLElement | SVGElement>("[data-run],[data-mg]")) {
    if (!active) {
      el.removeAttribute("data-dim");
      continue;
    }
    const { run, mg } = el.dataset;
    const lit = hl.run !== null ? (run ? run === hl.run : mg === hl.mg) : mg === hl.mg;
    if (lit) el.removeAttribute("data-dim");
    else el.setAttribute("data-dim", "1");
  }
}

/** Re-applies the shared highlight after every commit of the component that owns `ref`. */
export function useDim(ref: RefObject<Element | null>): void {
  const hl = useContext(HighlightContext);
  useEffect(() => {
    if (ref.current) applyHighlight(ref.current, hl);
  });
}

export function highlightFromTarget(
  target: EventTarget | null,
  mgOfRun: (run: string) => string | null,
): Highlight {
  const el =
    target instanceof Element
      ? target.closest<HTMLElement | SVGElement>("[data-run],[data-mg]")
      : null;
  if (!el) return NO_HIGHLIGHT;
  const { run, mg } = el.dataset;
  if (run) return { run, mg: mg ?? mgOfRun(run) };
  return { run: null, mg: mg ?? null };
}
