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
  /** Goes up when type arrives, so that text is measured again. */
  fonts: number;
}

function measure(field: HTMLElement, board: HTMLElement | null, fonts: number): Stage {
  return {
    width: field.clientWidth,
    windowHeight: window.innerHeight,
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
  const last = useRef("");

  // After every render: the standings' rows and the controls above can change their room.
  // eslint-disable-next-line react-hooks/exhaustive-deps -- every render, and the key ends the loop
  useLayoutEffect(() => {
    if (!field.current) return;
    const next = measure(field.current, standings.current, events.fonts);
    const key = JSON.stringify(next);
    if (key === last.current) return;
    last.current = key;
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
