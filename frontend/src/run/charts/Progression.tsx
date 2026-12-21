import { useMemo, useRef, useState, type KeyboardEvent } from "react";
import { PlotSvg } from "../../lib/PlotSvg";
import { useVisibleBox } from "../../lib/useBox";
import type { Flight } from "../types";
import { emptyProgressionOptions, progressionOptions } from "./progressionPlot";
import {
  arrowTarget,
  flightTitle,
  layoutProgression,
  rowOf,
  tabStop,
  type ProgressionLayout,
} from "./progressionLayout";
import s from "./charts.module.css";

interface Props {
  flights: readonly Flight[];
  score: number | null;
  reference: number | null;
  referenceName: string;
  selected: number | null;
  budget: number | null;
  onSelect: (index: number) => void;
}

/**
 * Landing distance of every test flight on a metre rule. One stem per flight from the ground line to where it landed;
 * marker shape = wind; red ring = break. Dashed lines: the reference design and, once scored, the 20-seed mean.
 *
 * It fills its (relatively positioned) parent, and is drawn again when the data or the size changes. The Plot svg is the
 * picture; the flights' hit targets are real elements over it, so focus, the Tab stop and the click all belong to React and a
 * redraw of the picture never touches them.
 */
export function Progression({
  flights,
  score,
  reference,
  referenceName,
  selected,
  budget,
  onSelect,
}: Props) {
  const host = useRef<HTMLDivElement>(null);
  const box = useVisibleBox(host);
  const hits = useRef(new Map<number, SVGCircleElement>());
  // flight index of the Tab stop chosen with the arrow keys; null = follow the selection (else the first flight)
  const [rove, setRove] = useState<number | null>(null);
  const [seenSelected, setSeenSelected] = useState(selected);
  if (seenSelected !== selected) {
    setSeenSelected(selected);
    setRove(null);
  }

  const layout = useMemo<ProgressionLayout | null>(
    () =>
      box.w > 0 && box.h > 0
        ? layoutProgression({ flights, score, reference, referenceName, budget }, box.w, box.h)
        : null,
    [flights, score, reference, referenceName, budget, box],
  );
  const options = useMemo(() => {
    if (!layout) return null;
    return flights.length
      ? progressionOptions(layout, { flights, selected })
      : emptyProgressionOptions(layout.w, layout.h);
  }, [layout, flights, selected]);

  const stop = tabStop(flights, rove, selected);
  const onKey = (e: KeyboardEvent<SVGCircleElement>, at: number, index: number) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelect(index);
      return;
    }
    // Left/Right step through the flights, Home/End jump to the ends; the other keys are not ours
    const to = arrowTarget(e.key, at, flights.length);
    if (to === null) return;
    e.preventDefault();
    const next = flights[to];
    if (!next || next.index === index) return;
    setRove(next.index);
    hits.current.get(next.index)?.focus({ preventScroll: true });
  };

  return (
    <div ref={host} className={s.pgHost}>
      {layout && options && (
        <div
          className={s.pgWrap}
          style={{ width: layout.w, height: layout.h }}
          role="group"
          aria-label="Landing distance of each test flight"
        >
          <PlotSvg options={options} plain className={s.pgPlot} />
          {flights.length > 0 && (
            <svg
              className={s.pgHits}
              width={layout.w}
              height={layout.h}
              viewBox={`0 0 ${layout.w} ${layout.h}`}
            >
              {flights.map((f, i) => {
                const title = flightTitle(f);
                return (
                  <circle
                    key={f.index}
                    ref={(el) => {
                      if (el) hits.current.set(f.index, el);
                      else hits.current.delete(f.index);
                    }}
                    className={s.pgHit}
                    cx={layout.sx(i)}
                    cy={rowOf(layout, f.x_land_m)}
                    r={11}
                    tabIndex={f.index === stop ? 0 : -1}
                    role="button"
                    aria-label={`${title}. Replay this flight`}
                    onClick={() => onSelect(f.index)}
                    onKeyDown={(e) => onKey(e, i, f.index)}
                  >
                    <title>{title}</title>
                  </circle>
                );
              })}
            </svg>
          )}
        </div>
      )}
    </div>
  );
}
