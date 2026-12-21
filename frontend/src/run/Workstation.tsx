import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
} from "react";
import { clampFrac, parseFrac, SPLIT, viewHeight } from "./scorecardLogic";
import { cx } from "./classes";
import s from "./Workstation.module.css";

interface Slots {
  expanded: boolean;
  trace: ReactNode;
  viewport: ReactNode;
  dock: ReactNode;
}

function loadFrac(): number {
  try {
    return parseFrac(localStorage.getItem(SPLIT.KEY));
  } catch {
    return SPLIT.DEFAULT; // storage unavailable
  }
}
function saveFrac(f: number): void {
  try {
    localStorage.setItem(SPLIT.KEY, f.toFixed(3));
  } catch {
    /* storage unavailable */
  }
}

/**
 * The trace on the left; on the right the viewport over the dock with a splitter between them (drag, arrow keys, double-click to reset).
 * The split is a fraction of the column's height and is remembered.
 */
export function Workstation({ expanded, trace, viewport, dock }: Slots) {
  const viz = useRef<HTMLElement>(null);
  const split = useRef<HTMLDivElement>(null);
  const [initialFrac] = useState(loadFrac);
  const frac = useRef(initialFrac);
  const [height, setHeight] = useState<{ px: number; now: number } | null>(null);
  const [dragging, setDragging] = useState(false);
  const drag = useRef<{ top: number; total: number } | null>(null);

  const apply = useCallback(() => {
    const v = viz.current;
    const sp = split.current;
    if (!v || !sp) return;
    const total = v.clientHeight - sp.offsetHeight;
    if (total <= 0) return;
    const next = { px: viewHeight(frac.current, total), now: Math.round(frac.current * 100) };
    setHeight((p) => (p && p.px === next.px && p.now === next.now ? p : next));
  }, []);
  const setFrac = useCallback(
    (f: number) => {
      frac.current = clampFrac(f);
      apply();
    },
    [apply],
  );

  useLayoutEffect(() => {
    apply();
    const v = viz.current;
    if (!v) return;
    const ro = new ResizeObserver(apply);
    ro.observe(v);
    return () => ro.disconnect();
  }, [apply]);
  // expanding or restoring changes the column's height: measure once the layout has settled
  useEffect(() => {
    const raf = requestAnimationFrame(apply);
    return () => cancelAnimationFrame(raf);
  }, [expanded, apply]);

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    setDragging(true);
    const v = viz.current;
    const sp = split.current;
    if (v && sp)
      drag.current = {
        top: v.getBoundingClientRect().top,
        total: v.clientHeight - sp.offsetHeight,
      };
  };
  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (d) setFrac((e.clientY - d.top) / d.total);
  };
  const endDrag = () => {
    if (!drag.current) return;
    drag.current = null;
    setDragging(false);
    saveFrac(frac.current);
  };
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = e.shiftKey ? 0.1 : 0.03;
    if (e.key === "ArrowUp") {
      e.preventDefault();
      setFrac(frac.current - step);
      saveFrac(frac.current);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setFrac(frac.current + step);
      saveFrac(frac.current);
    }
  };

  return (
    <div className={cx(s.work, expanded && s.isExpanded)}>
      <section className={s.trace} aria-label="Agent trace">
        {trace}
      </section>
      <section
        className={s.viz}
        aria-label="Viewport and charts"
        ref={viz}
        style={height ? ({ "--rd-view-h": `${height.px}px` } as CSSProperties) : undefined}
      >
        {viewport}
        <div
          className={cx(s.split, dragging && s.dragging)}
          ref={split}
          role="separator"
          aria-orientation="horizontal"
          aria-label="Resize the 3D view against the charts"
          aria-valuemin={20}
          aria-valuemax={90}
          aria-valuenow={height?.now}
          tabIndex={0}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={endDrag}
          onPointerCancel={endDrag}
          onKeyDown={onKeyDown}
          onDoubleClick={() => {
            setFrac(SPLIT.DEFAULT);
            saveFrac(frac.current);
          }}
        />
        <div className={s.dock}>{dock}</div>
      </section>
    </div>
  );
}
