import { useRef, type ReactNode } from "react";
import { useBox } from "../lib/useBox";
import { HEIGHT, type Frame, type RefLine } from "./frame";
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
  draw: (width: number) => ReactNode;
}

export function Chart({ title, label, controls, note, any, draw }: ChartProps) {
  const host = useRef<HTMLDivElement>(null);
  const { w } = useBox(host);
  return (
    <section className={s.chart}>
      <header>
        <h2>{title}</h2>
        {controls}
      </header>
      <div ref={host}>
        {any && w > 0 && (
          <svg width={w} height={HEIGHT} role="img" aria-label={label}>
            {draw(w)}
          </svg>
        )}
      </div>
      {note && <p className={s.missing}>{note}</p>}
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
      <text className={s.tick} x={f.x0 - 16} y={f.y0 - 12} textAnchor="end">
        m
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
  lead,
  lit,
  children,
}: {
  setup: string;
  lead: boolean;
  lit: string | null;
  children: ReactNode;
}) {
  const state = lit === null ? (lead ? s.bright : "") : lit === setup ? s.bright : s.dim;
  return (
    <g data-mg={setup} className={`${s.mark} ${state}`}>
      {children}
    </g>
  );
}
