import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type PointerEvent,
  type RefObject,
} from "react";
import { PlotSvg } from "../../lib/PlotSvg";
import { useSettled } from "../../lib/useBox";
import { cx } from "../classes";
import type { PlateStore } from "../plateStore";
import type { ReplayFrame } from "../types";
import {
  anglesUnavailable,
  frameAtX,
  geometry,
  PLOTS,
  readoutText,
  timesOf,
  type Geom,
  type Measure,
  type PlotDef,
  type SeriesDef,
} from "./telemetryModel";
import { noteOptions, telePlotOptions } from "./telemetryPlot";
import s from "./charts.module.css";

let measureCtx: CanvasRenderingContext2D | null = null;
/** Width of a text in the plots' 11px mono face. */
const measure: Measure = (text) => {
  measureCtx ??= document.createElement("canvas").getContext("2d");
  if (!measureCtx) return text.length * 6.6;
  const mono = getComputedStyle(document.documentElement).getPropertyValue("--font-mono").trim();
  measureCtx.font = `11px ${mono || "monospace"}`;
  return measureCtx.measureText(text).width;
};

interface Dim {
  w: number;
  h: number;
  four: boolean;
}

/**
 * The size of a plot's box, and whether the plots are four across (the container query on the dock panel decides, so the grid's computed
 * columns are asked). A hidden box measures 0 and is skipped: the last size stands until the panel is shown again.
 */
function usePlotDim(
  box: RefObject<HTMLElement | null>,
  grid: RefObject<HTMLElement | null>,
): Dim | null {
  const [dim, setDim] = useState<Dim | null>(null);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const read = () => {
      const w = Math.floor(el.clientWidth);
      const h = Math.floor(el.clientHeight);
      if (w <= 0 || h <= 0) return;
      const cols = grid.current
        ? getComputedStyle(grid.current).gridTemplateColumns.trim().split(/\s+/)
        : [];
      const next = { w: Math.max(60, w), h: Math.max(40, h), four: cols.length === 4 };
      setDim((p) => (p && p.w === next.w && p.h === next.h && p.four === next.four ? p : next));
    };
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, [box, grid]);
  return dim;
}

function Series({
  def,
  cls,
  valueRef,
}: {
  def: SeriesDef;
  cls: string;
  valueRef: (el: HTMLSpanElement | null) => void;
}) {
  return (
    <span className={s.teleSer}>
      <i className={cx(s.sw, cls)} />
      <span className={s.teleL}>{def.label}</span>
      <span className={cx(s.teleV, "num")} ref={valueRef} />
      <span className="dim">{def.unit}</span>
    </span>
  );
}

interface BoxProps {
  def: PlotDef;
  frames: readonly ReplayFrame[] | null;
  active: boolean;
  store: PlateStore;
  grid: RefObject<HTMLElement | null>;
  onSeek: (index: number) => void;
}

/** What the overlay needs to place the cursor and turn a pointer into a frame: kept in a ref, so a frame never goes through React. */
interface Live {
  frames: readonly ReplayFrame[];
  geom: Geom | null;
  times: number[];
}

/**
 * One plot: a header with its series (swatch, label, live readout, unit), the Plot svg, and a light overlay.
 * The svg is drawn when the frames, the size or the layout change, never for a frame. The overlay (`tele-cursor`) is one element
 * that takes the pointer for drag-to-seek, and holds the cursor line: per frame, apply() moves that line with a transform and
 * writes the readouts that changed.
 */
function TeleBox({ def, frames, active, store, grid, onSeek }: BoxProps) {
  const plotBox = useRef<HTMLDivElement>(null);
  const line = useRef<HTMLDivElement>(null);
  const values = useRef<(HTMLSpanElement | null)[]>([]);
  const shown = useRef<string[]>([]);
  const drawnX = useRef<number | null>(null);
  const dim = usePlotDim(plotBox, grid);
  const has = !!frames && frames.length >= 2;
  const noAngles = has && def.id === "ang" && anglesUnavailable(frames);

  const geom = useMemo(
    () => (has && !noAngles && dim ? geometry(frames, def, dim.w, dim.h, dim.four, measure) : null),
    [has, noAngles, dim, frames, def],
  );
  const options = useMemo(() => {
    if (!dim || !has) return null;
    if (noAngles) return noteOptions(dim.w, dim.h, "Angles unavailable");
    return geom && frames ? telePlotOptions(frames, def, geom) : null;
  }, [dim, has, noAngles, geom, frames, def]);

  const live = useRef<Live>({ frames: [], geom: null, times: [] });
  useLayoutEffect(() => {
    live.current = { frames: frames ?? [], geom, times: frames ? timesOf(frames) : [] };
  }, [frames, geom]);

  const apply = useCallback(
    (i: number) => {
      const { frames: fs, geom: g } = live.current;
      const f = fs.length >= 2 ? fs[Math.max(0, Math.min(fs.length - 1, i | 0))] : undefined;
      [def.a, def.b].forEach((d, k) => {
        const el = values.current[k];
        if (!d || !el) return;
        const text = f ? readoutText(d, f) : "";
        if (shown.current[k] !== text || el.textContent !== text) {
          shown.current[k] = text;
          el.textContent = text;
        }
      });
      const ln = line.current;
      if (!ln) return;
      if (!f || !g) {
        if (drawnX.current !== null) ln.style.display = "none";
        drawnX.current = null;
        return;
      }
      const x = Math.round(g.sx(Number(f.t) || 0));
      if (x !== drawnX.current) {
        if (drawnX.current === null) ln.style.display = "";
        drawnX.current = x;
        ln.style.transform = `translateX(${x}px)`;
      }
    },
    [def],
  );
  // While the panel is hidden nothing is written; showing it again catches up with the latest frame.
  useEffect(() => {
    if (!active) return;
    drawnX.current = null;
    apply(store.getFrame());
    return store.subscribeFrame(() => apply(store.getFrame()));
  }, [active, store, apply, frames, geom]);

  const down = useRef(false);
  const seek = (e: PointerEvent<HTMLDivElement>) => {
    const { geom: g, times } = live.current;
    if (!g || !times.length) return;
    const r = e.currentTarget.getBoundingClientRect();
    onSeek(frameAtX(g, times, e.clientX - r.left));
  };
  const top = geom?.py0 ?? 0;
  const height = geom ? geom.py1 - geom.py0 : 0;
  return (
    <div className={cx(s.teleBox, !has && s.off)}>
      <div className={s.teleHead}>
        <Series def={def.a} cls="" valueRef={(el) => void (values.current[0] = el)} />
        {def.b && (
          <Series def={def.b} cls={s.swB ?? ""} valueRef={(el) => void (values.current[1] = el)} />
        )}
      </div>
      <div className={s.telePlot} ref={plotBox}>
        <PlotSvg options={options} plain className={s.telePlotSvg} />
        <div
          className={cx(s.teleCursor, "tele-cursor")}
          onPointerDown={(e) => {
            down.current = true;
            e.currentTarget.setPointerCapture(e.pointerId);
            seek(e);
          }}
          onPointerMove={(e) => {
            if (down.current) seek(e);
          }}
          onPointerUp={() => void (down.current = false)}
          onPointerCancel={() => void (down.current = false)}
        >
          <div ref={line} className={s.cursorLine} style={{ top, height, display: "none" }} />
        </div>
      </div>
    </div>
  );
}

/**
 * The four plots, synced to the replay's frame: Altitude + Downrange, Airspeed, Alpha + Beta, Stress + Load. It renders into the dock panel,
 * which is the scroll container and the size container for the layout queries. Frames shown stay until the next flight arrives; while the
 * panel is hidden nothing is drawn or written.
 */
export function Telemetry({
  frames,
  store,
  active,
  onSeek,
}: {
  frames: readonly ReplayFrame[] | null;
  store: PlateStore;
  active: boolean;
  onSeek: (index: number) => void;
}) {
  const grid = useRef<HTMLDivElement>(null);
  const [last, setLast] = useState<readonly ReplayFrame[] | null>(null);
  if (frames && frames !== last) setLast(frames);
  const shown = useSettled(last, active);
  const has = !!shown && shown.length >= 2;
  return (
    <>
      <div className={s.teleGrid} ref={grid}>
        {PLOTS.map((def) => (
          <TeleBox
            key={def.id}
            def={def}
            frames={shown}
            active={active}
            store={store}
            grid={grid}
            onSeek={onSeek}
          />
        ))}
      </div>
      {!has && (
        <div className={s.teleEmpty}>
          <p>
            <b>No flight selected.</b>
          </p>
          <p className="dim">
            Pick a test flight in the strip above the plots, or press Replay 3D in the trace.
          </p>
        </div>
      )}
    </>
  );
}
