import { memo, useLayoutEffect, useRef, type ReactNode } from "react";
import {
  CRAFT_ABOVE_GROUND,
  CRAFT_TOP,
  extent,
  GROUND,
  landing,
  landingTicks,
  metreScale,
  PAD,
  rulerTicks,
  tickOpacity,
  trailOpacity,
  trailPath,
  type Flight,
  type Landing,
} from "./plate";
import { craft, type Drawing } from "./outline";
import type { TableColumn } from "./table";
import type { Cell } from "./types";
import s from "./Strips.module.css";

interface Size {
  maxM: number;
  width: number;
  height: number;
}

/** The plate repeats what the numbers say, so screen readers skip it. `fresh` lets it move in. */
function Sheet({
  width,
  height,
  fresh,
  children,
}: Omit<Size, "maxM"> & { fresh?: boolean; children: ReactNode }) {
  return (
    <svg
      className={fresh ? `${s.sheet} ${s.fresh}` : s.sheet}
      width={width}
      height={height}
      aria-hidden="true"
    >
      {width > 0 && children}
    </svg>
  );
}

/** `foot` is the scale again under the last row: the same numbers, no title. */
export const Ruler = memo(function Ruler({ maxM, width, height, foot }: Size & { foot?: boolean }) {
  const x = metreScale(maxM, width);
  const ticks = rulerTicks(maxM, width);
  return (
    <Sheet width={width} height={height}>
      {Array.from({ length: maxM / 5 }, (_, i) => (
        <rect
          key={i}
          className={i % 2 ? s.gap : s.block}
          x={x(i * 5)}
          y={foot ? 3 : height - 5}
          width={Math.max(0, x(5) - x(0))}
          height={4}
        />
      ))}
      {ticks.map((m) => (
        <text
          key={m}
          className={s.tick}
          x={x(m)}
          y={foot ? 20 : height - 10}
          textAnchor={m === 0 ? "start" : x(m) > width - 24 ? "end" : "middle"}
        >
          {m}
        </text>
      ))}
      {!foot && (
        <text className={s.axis} x={width / 2} y={12} textAnchor="middle">
          Distance flown (m)
        </text>
      )}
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
  /** The glider of the setup's best run, and the class's scale, px per metre. */
  glider: Drawing | null;
  px: number;
  /** What the plate shows; when it changes the flights are drawn again. */
  scene: string;
  /** False after the window was resized: nothing flies twice. */
  fresh: boolean;
}

export const RowStrip = memo(function RowStrip({
  column,
  cell,
  flights,
  glider,
  px,
  scene,
  fresh,
  ...size
}: RowStripProps) {
  const { maxM, width, height } = size;
  return (
    <Sheet width={width} height={height} fresh={fresh}>
      <Lines {...size} column={column} />
      {cell && <Trails key={scene} {...{ cell, flights, glider, px, maxM, width, height }} />}
    </Sheet>
  );
});

/**
 * A flight or a glider that arrives after the others have set off joins them where they are: its
 * animation is wound on by the time already passed, so that all of them stop together.
 */
function useJoinIn() {
  const group = useRef<SVGGElement>(null);
  const began = useRef(0);
  useLayoutEffect(() => {
    began.current ||= performance.now();
    const late = Math.round(performance.now() - began.current);
    for (const el of group.current!.querySelectorAll<SVGElement>(
      "[data-moves]:not([data-timed])",
    )) {
      el.dataset.timed = "";
      if (late) el.style.animationDelay = `${-late}ms`;
    }
  });
  return group;
}

function Trails({
  cell,
  flights,
  glider,
  px,
  maxM,
  width,
  height,
}: Size & Pick<RowStripProps, "flights" | "glider" | "px"> & { cell: Cell }) {
  const drawn = useJoinIn();
  const x = metreScale(maxM, width);
  const ground = height - GROUND;
  const flown = cell.runs
    .flatMap((r) => (flights[r.run_id] ?? []).map((f, i) => ({ key: `${r.run_id}:${i}`, f })))
    .sort((a, b) => Number(b.f.broke) - Number(a.f.broke));
  const end = landing(cell, x, width);
  const landings = landingTicks(cell, x, width);
  return (
    <g ref={drawn}>
      <g style={{ "--a": trailOpacity(flown.length).toFixed(2) } as React.CSSProperties}>
        {flown.map(({ key, f }) => (
          <path
            key={key}
            data-moves=""
            className={f.broke ? s.broke : s.trail}
            pathLength={1}
            d={trailPath(f, x, ground)}
          />
        ))}
      </g>
      <line className={s.ground} x1={PAD} x2={width - PAD} y1={ground + 0.5} y2={ground + 0.5} />
      <g style={{ "--t": tickOpacity(landings.length).toFixed(2) } as React.CSSProperties}>
        {landings.map((l, i) => (
          <line
            key={i}
            className={l.broke ? s.tickBroke : s.tickMark}
            x1={l.at}
            x2={l.at}
            y1={ground - 7}
            y2={ground}
          />
        ))}
      </g>
      {end.kind === "cross" ? (
        <path className={s.cross} d={`M${PAD - 5} ${ground - 5}l10 10m0-10l-10 10`} />
      ) : (
        <Score end={end} glider={glider} px={px} width={width} height={height} />
      )}
    </g>
  );
}

/** The 95% interval under the ground, the score's mark across it, and the glider over the mark. */
function Score({
  end,
  glider,
  px,
  width,
  height,
}: Omit<Size, "maxM"> &
  Pick<RowStripProps, "glider" | "px"> & { end: Extract<Landing, { kind: "mark" }> }) {
  const ground = height - GROUND;
  const stem = { x1: end.at, x2: end.at, y1: ground - 13, y2: ground + 10 };
  let spread = "";
  if (end.spread) {
    const [lo, hi] = end.spread;
    const y = ground + 6;
    // A cap says the interval ends here; where the plate cuts it off there is none.
    const cap = (at: number, cut: boolean) => (cut ? "" : `M${at.toFixed(1)} ${y - 3}v6`);
    spread =
      `M${lo.toFixed(1)} ${y}H${hi.toFixed(1)}` +
      cap(lo, lo <= PAD + 0.5) +
      cap(hi, hi >= width - 2.5);
  }
  let drawn: ReactNode = null;
  if (glider) {
    // Whole inside the plate: a short score mustn't push it off the left edge, nor a long one off the right.
    const half = (extent(glider).long * px) / 2 + 2;
    const at = Math.min(width - half, Math.max(half, end.at));
    drawn = (
      <g transform={`translate(${at.toFixed(1)} ${(CRAFT_TOP + ground - CRAFT_ABOVE_GROUND) / 2})`}>
        <g
          className={s.craft}
          data-moves=""
          style={{ "--from": `${half - at}px` } as React.CSSProperties}
        >
          {craft(glider, px).map((p, i) => (
            <path key={i} d={p.d} />
          ))}
        </g>
      </g>
    );
  }
  return (
    <>
      {spread && <path className={s.spread} d={spread} />}
      <line className={s.landHalo} {...stem} />
      <line className={s.land} {...stem} />
      {drawn}
    </>
  );
}
