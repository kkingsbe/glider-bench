import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { BreakMark, WindMark } from "./charts/marks";
import { cx, sr } from "./classes";
import { edges, isDense, makeCueNeed, placeChip, type CueNeed, type StripMetrics } from "./strip";
import { flightsSignature } from "./useRunData";
import { SET_LABEL } from "./hudRows";
import type { Flight, FlightSet, HeldOutFlight } from "./types";
import s from "./FlightStrip.module.css";

interface Props {
  set: FlightSet;
  onSet: (set: FlightSet) => void;
  tests: readonly Flight[];
  heldOut: readonly HeldOutFlight[];
  selected: number | null;
  onSelect: (index: number) => void;
}

/** The two sets: what their buttons say, and the words that go when the strip is narrow. */
const SETS: [FlightSet, string, string][] = [
  ["test", "Test", " flights"],
  ["held_out", "Held-out", ""],
];

const wordsOf = (wind: string) => String(wind).replace(/_/g, " ");

const Chev = ({ d }: { d: string }) => (
  <svg className={s.fsChev} width="6" height="10" viewBox="0 0 6 10" aria-hidden="true">
    <path
      d={d}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.4"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
);
const Cue = ({ side, n }: { side: "start" | "end"; n: number }) =>
  side === "start" ? (
    <>
      <Chev d="M5 1L1 5l4 4" />
      <span className="num">{n}</span>
    </>
  ) : (
    <>
      <span className="num">{n}</span>
      <Chev d="M1 1l4 4-4 4" />
    </>
  );

interface Cues {
  L: number;
  wl: number;
  R: number;
  wr: number;
}
const NO_CUES: Cues = { L: 0, wl: 0, R: 0, wr: 0 };

/** What a chip's tooltip says: which flight, where it landed, and what a click does. */
function chipTitle(f: Flight | HeldOutFlight): string {
  const brk = f.structural_failure;
  const landed = `landed ${f.x_land_m.toFixed(2)} m${brk ? `, break${f.break_component ? " at " + f.break_component : ""}` : ""}`;
  if (!("saved" in f)) return `Test flight ${f.index}, ${wordsOf(f.wind)}, ${landed}. Replay it.`;
  return `Held-out flight ${f.index}, ${wordsOf(f.wind)}, ${landed}. ${f.saved ? "Replay it." : "Fly it again and replay it."}`;
}

/**
 * The test flights or the held-out flights as chips in one scrolling row. The switch between the two is pinned; chips scrolled out of view are replaced at that edge by a cue cell
 * with the number of hidden flights (see strip.ts for the geometry). Chips go dense, hiding the wind word, when they would not all fit.
 */
export function FlightStrip({ set, onSet, tests, heldOut, selected, onSelect }: Props) {
  const flights: readonly (Flight | HeldOutFlight)[] = set === "test" ? tests : heldOut;
  const listRef = useRef<HTMLDivElement>(null);
  const probe1 = useRef<HTMLSpanElement>(null);
  const probe2 = useRef<HTMLSpanElement>(null);
  const [dense, setDense] = useState(false);
  const [cues, setCues] = useState<Cues>(NO_CUES);
  /** Chip geometry, cached; reset when the chips or their widths change. Scrolling only reads scrollLeft. */
  const metricsCache = useRef<StripMetrics | null>(null);
  const fullW = useRef(0);
  const cueW = useRef({ w1: 0, w2: 0 });
  const denseRef = useRef(false);
  const sig = flightsSignature(flights);
  const nb = flights.filter((f) => f.structural_failure).length;

  const metrics = useCallback((): StripMetrics => {
    if (metricsCache.current) return metricsCache.current;
    const list = listRef.current;
    if (!list) return { chips: [], w: 0 };
    const lr = list.getBoundingClientRect();
    const sl = list.scrollLeft;
    const chips = [...list.querySelectorAll("button[data-index]")].map((c) => {
      const r = c.getBoundingClientRect();
      return { l: r.left - lr.left + sl, r: r.right - lr.left + sl };
    });
    metricsCache.current = { chips, w: lr.width };
    return metricsCache.current;
  }, []);

  // The natural width of a cue cell for a one- and a two-digit count, measured once on two hidden copies (the font decides it; re-measured when fonts arrive).
  const cueNeed = useCallback<CueNeed>((n) => {
    if (!cueW.current.w1) {
      cueW.current = {
        w1: Math.ceil(probe1.current?.offsetWidth ?? 0),
        w2: Math.ceil(probe2.current?.offsetWidth ?? 0),
      };
    }
    return makeCueNeed(cueW.current.w1, cueW.current.w2)(n);
  }, []);

  const paintEdges = useCallback(() => {
    const list = listRef.current;
    if (!list) return;
    const e = edges(metrics(), list.scrollLeft, cueNeed);
    setCues((p) =>
      p.L === e.L && p.wl === e.wl && p.R === e.R && p.wr === e.wr
        ? p
        : { L: e.L, wl: e.wl, R: e.R, wr: e.wr },
    );
  }, [metrics, cueNeed]);

  /** The chips' natural FULL-size width, measured with the wind word showing (cached). It does not depend on the list, so a decision from it cannot flip back and forth. */
  const measureFull = useCallback(() => {
    const list = listRef.current;
    if (!list) return;
    const words = [...list.querySelectorAll("button[data-index] .dim")];
    for (const w of words) w.classList.remove(sr ?? "");
    const last = list.lastElementChild as HTMLElement | null;
    fullW.current =
      last && last.matches("button[data-index]") ? last.offsetLeft + last.offsetWidth : 0;
    if (denseRef.current) for (const w of words) w.classList.add(sr ?? "");
  }, []);

  const decide = useCallback(() => {
    const list = listRef.current;
    if (!list || !list.querySelector("button[data-index]")) return;
    const on = isDense(fullW.current, list.clientWidth);
    denseRef.current = on;
    setDense(on);
  }, []);

  const placeAt = useCallback(
    (chip: Element | null, force: boolean) => {
      const list = listRef.current;
      if (!list || !chip) return;
      const m = metrics();
      const sl = list.scrollLeft;
      const cr = chip.getBoundingClientRect();
      const lr = list.getBoundingClientRect();
      const target = placeChip({
        m,
        cueNeed,
        chip: { l: cr.left - lr.left + sl, r: cr.right - lr.left + sl },
        scroll: sl,
        max: list.scrollWidth - list.clientWidth,
        force,
      });
      if (target == null) return;
      list.scrollLeft = target;
      paintEdges();
    },
    [metrics, cueNeed, paintEdges],
  );
  const restStrip = useCallback(
    (force: boolean) => {
      const list = listRef.current;
      if (list) placeAt(list.querySelector('button[data-index][aria-pressed="true"]'), force);
    },
    [placeAt],
  );

  // the other set's chips start from their beginning
  useLayoutEffect(() => {
    if (listRef.current) listRef.current.scrollLeft = 0;
  }, [set]);
  // chips added or changed: measure them at full size, decide dense, then settle the selected chip and the cues
  useLayoutEffect(() => {
    metricsCache.current = null;
    if (!sig) return;
    measureFull();
    decide();
  }, [sig, measureFull, decide]);
  // the wind words came or went, or the selection moved: the chips' geometry is new
  useLayoutEffect(() => {
    metricsCache.current = null;
    restStrip(false);
    paintEdges();
  }, [dense, selected, sig, restStrip, paintEdges]);

  useEffect(() => {
    const list = listRef.current;
    if (!list) return;
    const ro = new ResizeObserver(() => {
      metricsCache.current = null;
      decide();
      restStrip(false);
      paintEdges();
    });
    ro.observe(list);
    let dead = false;
    void document.fonts?.ready.then(() => {
      if (dead || !list.querySelector("button[data-index]")) return;
      cueW.current = { w1: 0, w2: 0 };
      metricsCache.current = null;
      measureFull();
      decide();
      restStrip(false);
      paintEdges();
    });
    return () => {
      dead = true;
      ro.disconnect();
    };
  }, [decide, measureFull, restStrip, paintEdges]);

  // The cells overlay the list, so a wheel or trackpad scroll over one is forwarded to the list (they stay inert for clicks: a click must not reach a chip hidden under a cell).
  const cueS = useRef<HTMLSpanElement>(null);
  const cueE = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const list = listRef.current;
    const els = [cueS.current, cueE.current].filter((el): el is HTMLSpanElement => !!el);
    if (!list) return;
    const wheel = (e: WheelEvent) => {
      const d =
        (Math.abs(e.deltaX) >= Math.abs(e.deltaY) ? e.deltaX : e.deltaY) *
        (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? list.clientWidth : 1);
      const before = list.scrollLeft;
      list.scrollLeft = before + d;
      if (list.scrollLeft !== before) e.preventDefault(); // at either end the page keeps the gesture
    };
    for (const c of els) c.addEventListener("wheel", wheel, { passive: false });
    return () => {
      for (const c of els) c.removeEventListener("wheel", wheel);
    };
  }, []);

  const edgeRaf = useRef(0);
  useEffect(() => () => cancelAnimationFrame(edgeRaf.current), []);

  return (
    <div className={s.fstrip} role="group" aria-label={SET_LABEL[set]}>
      <span className={s.fsLabel}>
        <span className={s.fsSets} role="group" aria-label="Flights shown">
          {SETS.map(([id, text, more]) => {
            const n = (id === "test" ? tests : heldOut).length;
            return (
              <button
                key={id}
                type="button"
                className="btn small"
                aria-pressed={set === id}
                title={
                  id === "test"
                    ? "The flights the agent flew to test its design"
                    : "The flights the score comes from, in winds the agent never saw"
                }
                onClick={() => onSet(id)}
              >
                <span>
                  {text}
                  {more && <span className={s.fsMore}>{more}</span>}
                </span>
                {n > 0 && <span className="num">{n}</span>}
              </button>
            );
          })}
        </span>
        {nb > 0 && (
          <>
            <span className={sr}>, </span>
            <span className={s.fsBrk}>
              <BreakMark />
              <span>
                <span className="num">{nb}</span>
                <span className={s.fsMore}> break{nb === 1 ? "" : "s"}</span>
              </span>
            </span>
          </>
        )}
      </span>
      <div className={s.fsWrap}>
        <div
          className={cx(s.fsList, dense && "dense")}
          ref={listRef}
          tabIndex={-1}
          onScroll={() => {
            if (!edgeRaf.current)
              edgeRaf.current = requestAnimationFrame(() => {
                edgeRaf.current = 0;
                paintEdges();
              });
          }}
          onFocus={(e) => {
            const c = (e.target as Element).closest("button[data-index]");
            if (c) placeAt(c, false);
          }}
        >
          {!flights.length ? (
            <span className="dim">
              {set === "test"
                ? "None yet. Each one appears here when it lands."
                : "None. They are flown to score the final design."}
            </span>
          ) : (
            flights.map((f) => {
              const brk = !!f.structural_failure;
              return (
                <button
                  key={f.index}
                  type="button"
                  className={cx("rd-chip", s.chip, brk && "brk")}
                  data-index={f.index}
                  aria-pressed={f.index === selected}
                  title={chipTitle(f)}
                  onClick={() => onSelect(f.index)}
                >
                  <WindMark wind={"saved" in f ? f.regime : f.wind} />
                  <span className="num">{f.index}</span>
                  <span className={cx("dim", dense && sr)}>{wordsOf(f.wind)}</span>
                  <b className="num">{f.x_land_m.toFixed(1)}</b>
                  {brk && (
                    <>
                      <BreakMark />
                      <span className={sr}>break</span>
                    </>
                  )}
                </button>
              );
            })
          )}
        </div>
        <span
          className={s.fsCue}
          data-side="start"
          aria-hidden="true"
          ref={cueS}
          hidden={!cues.L}
          style={cues.L ? { width: cues.wl } : undefined}
        >
          {cues.L > 0 && <Cue side="start" n={cues.L} />}
        </span>
        <span
          className={s.fsCue}
          data-side="end"
          aria-hidden="true"
          ref={cueE}
          hidden={!cues.R}
          style={cues.R ? { width: cues.wr } : undefined}
        >
          {cues.R > 0 && <Cue side="end" n={cues.R} />}
        </span>
        {/* hidden copies of a cue cell, to measure its natural width for a one- and a two-digit count */}
        <span className={cx(s.fsCue, s.probe)} data-side="start" aria-hidden="true" ref={probe1}>
          <Cue side="start" n={1} />
        </span>
        <span className={cx(s.fsCue, s.probe)} data-side="start" aria-hidden="true" ref={probe2}>
          <Cue side="start" n={10} />
        </span>
      </div>
    </div>
  );
}
