import { useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { useBox } from "../lib/useBox";
import { HEIGHT, TITLE, type Frame, type RefLine } from "./frame";
import s from "./Charts.module.css";

interface ChartProps {
  title: string;
  /** What the picture is, for a screen reader. The table has its numbers. */
  label: string;
  /** Beside the title. */
  controls?: ReactNode;
  /** Under the chart: what isn't drawn. */
  note: string;
  /** False when there is nothing to draw. */
  any: boolean;
  /** Keep room for the drawing and the note when there is none, so changing the measure can't jump. */
  keep?: boolean;
  /** Changes when the view or the measure does: the lines are then drawn again. */
  drawKey: string;
  marked: string | null;
  draw: (width: number) => ReactNode;
}

/**
 * True from a change of `drawKey` until the chart is redrawn for something else: marking a model or a
 * resize draws nothing again, not even the lines they add.
 */
function useFresh(drawKey: string, marked: string | null, width: number): boolean {
  const [at, setAt] = useState({ drawKey, marked, width, fresh: true });
  const same = at.drawKey === drawKey;
  // The first width is not a resize.
  const redrawn = at.marked !== marked || (at.width !== 0 && at.width !== width);
  const fresh = !same || (at.fresh && !redrawn);
  if (!same || fresh !== at.fresh || (at.width === 0 && width !== 0))
    setAt({ drawKey, marked, width, fresh });
  return fresh;
}

const TRAVEL = { id: "travel", duration: 600, easing: "cubic-bezier(0.16, 1, 0.3, 1)" };

/**
 * A model whose point (`data-avg`) has moved goes from where it was, mid-move or not, to where it
 * is, with what belongs to the point (`data-travels`). Its single runs (`data-runs`) come in where
 * they now are: moved along with the average they would set out from places they never had. One
 * that wasn't there comes in whole. A resize moves nothing.
 */
function useTravel(host: RefObject<HTMLElement | null>, width: number) {
  const was = useRef({ width: 0, at: new Map<string, [number, number]>() });
  useLayoutEffect(() => {
    const marks = [...host.current!.querySelectorAll<SVGGElement>("g[data-mg]")].flatMap((g) => {
      const dot = g.querySelector<SVGCircleElement>("[data-avg]");
      return dot
        ? [{ g, setup: g.dataset.mg!, x: dot.cx.baseVal.value, y: dot.cy.baseVal.value }]
        : [];
    });
    const before = was.current;
    was.current = { width, at: new Map(marks.map((m) => [m.setup, [m.x, m.y]])) };
    if (before.width !== width || !before.at.size) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    for (const { g, setup, x, y } of marks) {
      const from = before.at.get(setup);
      if (!from) g.animate([{ opacity: 0 }, { opacity: 1 }], TRAVEL);
      else if (from[0] !== x || from[1] !== y) {
        for (const part of g.querySelectorAll<SVGGElement>("[data-travels]")) {
          // Where a move under way has it now.
          const now = new DOMMatrix(getComputedStyle(part).transform);
          for (const a of part.getAnimations()) if (a.id === TRAVEL.id) a.cancel();
          part.animate(
            [
              { transform: `translate(${from[0] + now.e - x}px, ${from[1] + now.f - y}px)` },
              { transform: "translate(0px, 0px)" },
            ],
            TRAVEL,
          );
        }
        for (const runs of g.querySelectorAll<SVGGElement>("[data-runs]")) {
          for (const a of runs.getAnimations()) a.cancel();
          runs.animate([{ opacity: 0 }, { opacity: 1 }], TRAVEL);
        }
      }
    }
  });
}

export function Chart(props: ChartProps) {
  const { title, label, controls, note, any, keep, drawKey, marked, draw } = props;
  const host = useRef<HTMLDivElement>(null);
  const { w } = useBox(host);
  const fresh = useFresh(drawKey, marked, w);
  useTravel(host, w);
  return (
    <section className={s.chart}>
      <header>
        <h2>{title}</h2>
        {controls}
      </header>
      {/* Its height before the drawing is in it, or the page gets shorter for a moment. */}
      <div ref={host} style={any || keep ? { minHeight: HEIGHT } : undefined}>
        {any && w > 0 && (
          <svg
            className={fresh ? s.fresh : undefined}
            width={w}
            height={HEIGHT}
            role="img"
            aria-label={label}
          >
            {draw(w)}
          </svg>
        )}
      </div>
      {(note || keep) && <p className={s.missing}>{note || "\u00a0"}</p>}
    </section>
  );
}

/** The distance axis, the plate's striped ruler stood on end, and the lines both charts share. */
export function Axis({ f, maxM, refs }: { f: Frame; maxM: number; refs: readonly RefLine[] }) {
  return (
    <>
      {Array.from({ length: maxM / 5 }, (_, i) => (
        <rect
          key={i}
          className={i % 2 ? s.gap : s.block}
          x={f.x0 - 10}
          y={f.y(i * 5 + 5)}
          width={4}
          height={f.y(0) - f.y(5)}
        />
      ))}
      {Array.from({ length: Math.floor(maxM / 10) + 1 }, (_, i) => (
        <g key={i}>
          <line
            className={i ? s.grid : s.base}
            x1={f.x0}
            x2={f.x1}
            y1={f.y(i * 10)}
            y2={f.y(i * 10)}
          />
          <text className={s.tick} x={f.x0 - 16} y={f.y(i * 10) + 4} textAnchor="end">
            {i * 10}
          </text>
        </g>
      ))}
      <text className={s.axisTitle} x={TITLE.x0} y={TITLE.y0 + 11}>
        Distance flown (m)
      </text>
      {refs.map((r) => (
        <line key={r.label} className={s.refLine} x1={f.x0} x2={f.x1} y1={r.y} y2={r.y} />
      ))}
    </>
  );
}

/** Drawn after everything else, so lines pass behind the words. */
export function RefNames({ refs }: { refs: readonly RefLine[] }) {
  return refs.map((r) => (
    <text key={r.label} className={s.halo} x={r.spot.x0} y={r.spot.y0 + 11}>
      {r.label}
    </text>
  ));
}

/** A setup's marks, which carry the highlight both ways. */
export function Mark({
  setup,
  bright,
  faded,
  children,
}: {
  setup: string;
  bright: boolean;
  faded: boolean;
  children: ReactNode;
}) {
  return (
    <g data-mg={setup} className={`${s.mark} ${bright ? s.bright : ""} ${faded ? s.faded : ""}`}>
      {children}
    </g>
  );
}
