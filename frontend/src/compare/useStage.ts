import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import type { Box } from "./field";

/** What the field's measure comes from. */
export interface Stage {
  width: number;
  windowHeight: number;
  /** The field's distance from the top of the document. */
  top: number;
  /** The standings' room over the drawing; null while there are none. */
  standings: Box | null;
  /** The window's own size: unlike the width, a scrollbar doesn't change it. */
  window: string;
  /** Goes up when type arrives, so that text is measured again. */
  fonts: number;
}

/** No scrollbar is wider than this, px. */
const SCROLLBAR = 24;

/**
 * The field's width, settled for the window it is in. A wider field is taller, which can bring a
 * scrollbar, which makes it narrower, shorter and the scrollbar go: the two would take turns for
 * ever. So while the window keeps its size, the narrower of the two stays.
 */
export function settledWidth(width: number, before: { width: number } | null): number {
  return before && width > before.width && width - before.width <= SCROLLBAR ? before.width : width;
}

function measure(
  field: HTMLElement,
  board: HTMLElement | null,
  fonts: number,
  before: Stage | null,
): Stage {
  return {
    width: settledWidth(field.clientWidth, before),
    windowHeight: window.innerHeight,
    window: `${window.innerWidth} ${window.innerHeight}`,
    top: Math.round(field.getBoundingClientRect().top + window.scrollY),
    standings: board?.offsetHeight
      ? {
          left: board.offsetLeft,
          top: board.offsetTop,
          width: board.offsetWidth,
          height: board.offsetHeight,
        }
      : null,
    fonts,
  };
}

/** Measures the field and its standings before paint, and again when either or the window changes. */
export function useStage(
  field: RefObject<HTMLElement | null>,
  standings: RefObject<HTMLElement | null>,
): Stage | null {
  const [stage, setStage] = useState<Stage | null>(null);
  const [events, setEvents] = useState({ sizes: 0, fonts: 0 });
  const last = useRef<{ key: string; window: string; stage: Stage | null }>({
    key: "",
    window: "",
    stage: null,
  });

  // After every render: the standings' rows and the controls above can change their room.
  // eslint-disable-next-line react-hooks/exhaustive-deps -- every render, and the key ends the loop
  useLayoutEffect(() => {
    if (!field.current) return;
    const size = `${window.innerWidth} ${window.innerHeight}`;
    const before = last.current.window === size ? last.current.stage : null;
    const next = measure(field.current, standings.current, events.fonts, before);
    const key = JSON.stringify(next);
    if (key === last.current.key) return;
    last.current = { key, window: size, stage: next };
    setStage(next);
  });

  useEffect(() => {
    const sized = () => setEvents((e) => ({ ...e, sizes: e.sizes + 1 }));
    const typed = () => setEvents((e) => ({ ...e, fonts: e.fonts + 1 }));
    const observer = new ResizeObserver(sized);
    if (field.current) observer.observe(field.current);
    window.addEventListener("resize", sized);
    document.fonts.addEventListener("loadingdone", typed);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", sized);
      document.fonts.removeEventListener("loadingdone", typed);
    };
  }, [field]);

  return stage;
}
