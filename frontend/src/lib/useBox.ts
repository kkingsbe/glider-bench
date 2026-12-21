import { useLayoutEffect, useState, type RefObject } from "react";

export interface Box {
  w: number;
  h: number;
}

/** The content box of an element, measured before paint and tracked with a ResizeObserver; 0 x 0 until measured. */
export function useBox(ref: RefObject<HTMLElement | null>, round = true): Box {
  const [box, setBox] = useState<Box>({ w: 0, h: 0 });
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const set = (w: number, h: number) => {
      const next = round ? { w: Math.round(w), h: Math.round(h) } : { w, h };
      setBox((p) => (p.w === next.w && p.h === next.h ? p : next));
    };
    if (round) set(el.clientWidth, el.clientHeight);
    else {
      const r = el.getBoundingClientRect();
      set(r.width, r.height);
    }
    const ro = new ResizeObserver(([entry]) => {
      if (entry) set(entry.contentRect.width, entry.contentRect.height);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref, round]);
  return box;
}

/**
 * The latest `value` seen while `settled`, else the one held before: a plate that draws from
 * data still arriving keeps its last picture until the data has stopped moving.
 */
export function useSettled<T>(value: T, settled: boolean): T {
  const [held, setHeld] = useState(value);
  if (settled && held !== value) setHeld(value);
  return settled ? value : held;
}

/** The box of an element while it has one: a hidden element (display none) measures 0 x 0, and this keeps the last real size, so nothing is redrawn while it is hidden and the chart is ready when it is shown. */
export function useVisibleBox(ref: RefObject<HTMLElement | null>): Box {
  const live = useBox(ref);
  const [kept, setKept] = useState<Box>(live);
  if (live.w > 0 && live.h > 0 && (kept.w !== live.w || kept.h !== live.h)) setKept(live);
  return kept;
}
