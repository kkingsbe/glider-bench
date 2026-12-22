import { memo, type ReactNode } from "react";
import {
  GROUND,
  landing,
  metreScale,
  PAD,
  rulerTicks,
  trailOpacity,
  trailPath,
  type Flight,
} from "./plate";
import type { TableColumn } from "./table";
import type { Cell } from "./types";
import s from "./Strips.module.css";

interface Size {
  maxM: number;
  width: number;
  height: number;
}

/** The plate repeats what the numbers say, so screen readers skip it. */
function Sheet({ width, height, children }: Omit<Size, "maxM"> & { children: ReactNode }) {
  return (
    <svg className={s.sheet} width={width} height={height} aria-hidden="true">
      {width > 0 && children}
    </svg>
  );
}

export const Ruler = memo(function Ruler({ maxM, width, height }: Size) {
  const x = metreScale(maxM, width);
  const ticks = rulerTicks(maxM, width);
  return (
    <Sheet width={width} height={height}>
      {Array.from({ length: maxM / 5 }, (_, i) => (
        <rect
          key={i}
          className={i % 2 ? s.gap : s.block}
          x={x(i * 5)}
          y={height - 5}
          width={Math.max(0, x(5) - x(0))}
          height={4}
        />
      ))}
      {ticks.map((m) => (
        <text
          key={m}
          className={s.tick}
          x={x(m)}
          y={height - 11}
          textAnchor={m === 0 ? "start" : x(m) > width - 24 ? "end" : "middle"}
        >
          {m}
          {m === ticks.at(-1) && " m"}
        </text>
      ))}
    </Sheet>
  );
});

/** The reference and starter distances, as lines that begin on their own rows and run down through every model. */
function Lines({
  column,
  own,
  maxM,
  width,
  height,
}: Size & { column: TableColumn; own?: "reference" | "starter" }) {
  const x = metreScale(maxM, width);
  const line = (v: number | null, kind: "reference" | "starter") =>
    v !== null && (
      <>
        <line
          className={kind === "reference" ? s.reference : s.starter}
          x1={x(v)}
          x2={x(v)}
          y1={own === kind ? 19 : 0}
          y2={height}
        />
        {own === kind && <path className={s.flag} d={`M${x(v) - 6} 9h12l-6 10z`} />}
      </>
    );
  return (
    <>
      {line(column.reference, "reference")}
      {own !== "reference" && line(column.starter, "starter")}
    </>
  );
}

export const PinStrip = memo(function PinStrip(
  props: Size & { column: TableColumn; own: "reference" | "starter" },
) {
  return (
    <Sheet width={props.width} height={props.height}>
      <Lines {...props} />
    </Sheet>
  );
});

interface RowStripProps extends Size {
  column: TableColumn;
  cell: Cell | null;
  flights: Record<string, Flight[]>;
  /** What the plate shows; when it changes the flights are drawn again. */
  scene: string;
}

export const RowStrip = memo(function RowStrip({
  column,
  cell,
  flights,
  scene,
  ...size
}: RowStripProps) {
  const { maxM, width, height } = size;
  return (
    <Sheet width={width} height={height}>
      <Lines {...size} column={column} />
      {cell && <Trails key={scene} cell={cell} flights={flights} {...{ maxM, width, height }} />}
    </Sheet>
  );
});

function Trails({
  cell,
  flights,
  maxM,
  width,
  height,
}: Size & { cell: Cell; flights: Record<string, Flight[]> }) {
  const x = metreScale(maxM, width);
  const ground = height - GROUND;
  const flown = cell.runs
    .flatMap((r) => (flights[r.run_id] ?? []).map((f, i) => ({ key: `${r.run_id}:${i}`, f })))
    .sort((a, b) => Number(b.f.broke) - Number(a.f.broke));
  const end = landing(cell, x, width);
  return (
    <>
      <g style={{ "--a": trailOpacity(flown.length).toFixed(2) } as React.CSSProperties}>
        {flown.map(({ key, f }) => (
          <path
            key={key}
            className={f.broke ? s.broke : s.trail}
            pathLength={1}
            d={trailPath(f, x, ground)}
          />
        ))}
      </g>
      <line className={s.ground} x1={PAD} x2={width - PAD} y1={ground + 0.5} y2={ground + 0.5} />
      {end.kind === "cross" ? (
        <path className={s.cross} d={`M${PAD - 5} ${ground - 5}l10 10m0-10l-10 10`} />
      ) : (
        <>
          {end.spread && (
            <line
              className={s.spread}
              x1={end.spread[0]}
              x2={end.spread[1]}
              y1={ground + 0.5}
              y2={ground + 0.5}
            />
          )}
          <line className={s.land} x1={end.at} x2={end.at} y1={ground - 6} y2={ground + 5} />
        </>
      )}
    </>
  );
}
