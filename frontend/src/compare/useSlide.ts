import { useLayoutEffect, useRef, type RefObject } from "react";

/** An opened row has the same `data-mg` as the row above it, and `data-part`. */
const idOf = (el: HTMLElement) => `${el.dataset.mg} ${el.dataset.part ?? ""}`;

/**
 * Slides the rows (`data-mg`) inside `root` from their old places when `key` changes, so a new
 * order can be followed. A refresh keeps the key, and then nothing moves.
 */
export function useSlide(root: RefObject<HTMLElement | null>, key: string): void {
  const last = useRef<{ key: string; tops: Map<string, number> } | null>(null);
  useLayoutEffect(() => {
    const rows = [...(root.current?.querySelectorAll<HTMLElement>("[data-mg]") ?? [])];
    const tops = new Map(rows.map((el) => [idOf(el), el.offsetTop]));
    const was = last.current;
    last.current = { key, tops };
    if (!was || was.key === key || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    for (const el of rows) {
      const from = was.tops.get(idOf(el));
      // Changed again halfway, a row goes on from where it is.
      const mid = new DOMMatrix(getComputedStyle(el).transform).m42;
      const dy = from === undefined ? 0 : from - el.offsetTop + mid;
      for (const a of el.getAnimations()) a.cancel();
      // A row on its way up passes over the ones that make room for it.
      const over = dy > 0 ? { zIndex: 1 } : {};
      if (dy)
        el.animate(
          [
            { transform: `translateY(${dy}px)`, ...over },
            { transform: "none", ...over },
          ],
          {
            duration: 380,
            easing: "cubic-bezier(0.16, 1, 0.3, 1)",
          },
        );
    }
  });
}
