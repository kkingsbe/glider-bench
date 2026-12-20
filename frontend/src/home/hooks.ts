import { useEffect, useLayoutEffect, useReducer, useState, type RefObject } from "react";

/** Re-renders its component every `ms`, so a clock-driven text stays current. Keep it in a leaf component. */
export function useTick(ms: number, active = true): void {
  const [, bump] = useReducer((n: number) => n + 1, 0);
  useEffect(() => {
    if (!active) return;
    const id = setInterval(bump, ms);
    return () => clearInterval(id);
  }, [ms, active]);
}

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
