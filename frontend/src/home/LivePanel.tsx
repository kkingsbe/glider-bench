import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import api from "../legacy/api.js";
import {
  fmtDuration,
  fmtMass,
  fmtMm,
  modeLabel,
  modelName,
  startingLabel,
} from "../legacy/format.js";
import { LIVE_STATUSES } from "../legacy/status.js";
import type { Plate } from "../legacy/plate3d.js";
import { useTick } from "./hooks";
import { QueueSlot } from "./Queue";
import { activityText } from "./activity";
import { elapsedFor } from "./elapsed";
import type { FlightPath, LiveDesign, LiveMeta, PathsData, Run } from "./types";
import s from "./Panels.module.css";

const SLOT_MAX = 30;
const ARM_MS = 6000;

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

/** Empty plate with the metre rule: what the plate shows until (or without) the 3D view. */
function PlateFallback({ note }: { note: string }) {
  const rule: React.ReactNode[] = [];
  const labels: React.ReactNode[] = [];
  for (let m = 0; m <= 32; m++) {
    const x = 40 + m * 26;
    if (m % 5 === 0)
      labels.push(
        <text key={m} x={x} y="232" textAnchor="middle">
          {m}
          {m === 30 ? " m" : ""}
        </text>,
      );
    if (m < 32 && m % 2 === 0)
      rule.push(<rect key={m} x={x} y="215" width="26" height="5" fill="var(--ink)" />);
  }
  return (
    <svg
      className={s.plateFallback}
      viewBox="0 0 896 300"
      preserveAspectRatio="xMinYMid meet"
      role="img"
      aria-label="Empty flight plate"
    >
      <g fontFamily="var(--font-mono)" fontSize="10.5" fill="var(--ink-2)">
        <text x="14" y="22" fontFamily="var(--font-ui)" fontSize="12" fill="var(--ink)">
          Test flights, side view, true scale
        </text>
        <text x="14" y="38">
          {note}
        </text>
        <path d="M40,214.5H872" stroke="var(--ink)" />
        {rule}
        {labels}
      </g>
    </svg>
  );
}

function Elapsed({ meta }: { meta: LiveMeta }) {
  useTick(1000);
  return <>elapsed {fmtDuration(elapsedFor(meta))}</>;
}

interface Props {
  id: string;
  /** The run as the list has it, until the stream's own meta arrives. */
  run: Run;
  queued: readonly Run[];
  onRemove: (id: string) => Promise<void>;
  /** Stop the run; rejects with the server's message. */
  onStop: (id: string) => Promise<void>;
  /** The runs list changed because of us: fetch it again. */
  refresh: () => void;
  toast: (msg: string) => void;
  /** True when keyboard focus was in the panel just before this one replaced it. */
  hadFocus: () => boolean;
}

type PendingFocus = "keep" | "stop" | "open" | null;

/** The in-flight panel: the amber strip, the 3D plate, the side numbers, the design, the queue slot. */
export function LivePanel({ id, run, queued, onRemove, onStop, refresh, toast, hadFocus }: Props) {
  const [meta, setMeta] = useState<LiveMeta | null>(null);
  const [design, setDesign] = useState<LiveDesign | null>(null);
  const [paths, setPaths] = useState<PathsData | null>(null);
  const [armed, setArmed] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [is3d, setIs3d] = useState(false);
  const [offline, setOffline] = useState(false);
  const hostRef = useRef<HTMLDivElement>(null);
  const actsRef = useRef<HTMLSpanElement>(null);
  const stopBtn = useRef<HTMLButtonElement>(null);
  const keepBtn = useRef<HTMLButtonElement>(null);
  const openLink = useRef<HTMLAnchorElement>(null);
  const plate = useRef<Plate | null>(null);
  const latest = useRef({ paths, design });
  const want = useRef<PendingFocus>(null);

  useEffect(() => {
    latest.current = { paths, design };
  });

  // the stream: meta, design and flights (which refetch the paths)
  const refreshPaths = useCallback(async () => {
    try {
      setPaths(await api.paths(id));
    } catch {
      /* the next flights event retries */
    }
  }, [id]);
  useEffect(() => {
    return api.stream(id, 0, {
      meta: (m) => setMeta(m),
      design: (d) => setDesign(d),
      flights: () => void refreshPaths(),
    });
  }, [id, refreshPaths]);

  // the 3D plate, loaded on demand and put away with the panel
  useEffect(() => {
    let cancelled = false;
    let mine: Plate | null = null;
    (async () => {
      try {
        const mod = await import("../legacy/plate3d.js");
        const host = hostRef.current;
        if (cancelled || !host) return;
        const p = await mod.createPlate(host, { api, runId: id, mode: "home" });
        if (cancelled || !p) {
          p?.dispose?.();
          return;
        }
        mine = plate.current = p;
        setIs3d(true);
        const { paths: pp, design: dd } = latest.current;
        p.update?.({ paths: pp ?? undefined, design: dd ?? undefined, flights: pp?.flights });
      } catch (e) {
        console.warn("3D plate unavailable", e);
        if (!cancelled) setOffline(true);
      }
    })();
    return () => {
      cancelled = true;
      plate.current = null;
      try {
        mine?.dispose?.();
      } catch (e) {
        console.error(e);
      }
    };
  }, [id]);
  useEffect(() => {
    if (design) plate.current?.update?.({ design });
  }, [design]);
  useEffect(() => {
    if (paths)
      plate.current?.update?.({ paths, design: design ?? undefined, flights: paths.flights });
    // the design rides along with new paths; it is not a reason to update on its own
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [paths]);

  // the panel that replaced a focused one starts with focus on its safe control
  useEffect(() => {
    if ((!document.activeElement || document.activeElement === document.body) && hadFocus())
      stopBtn.current?.focus({ preventScroll: true });
    // once, on arrival
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const m: LiveMeta = meta ?? (run as LiveMeta);
  const showStopping = stopping && LIVE_STATUSES.has(m.status); // until the run leaves its live status

  // Stop arms for 6 s; arming moves focus to the safe choice, not to the destructive one
  useEffect(() => {
    if (!armed) return;
    const t = setTimeout(() => {
      if (actsRef.current?.contains(document.activeElement)) want.current = "stop";
      setArmed(false);
    }, ARM_MS);
    return () => clearTimeout(t);
  }, [armed]);
  useLayoutEffect(() => {
    const w = want.current;
    if (!w) return;
    want.current = null;
    (w === "keep" ? keepBtn : w === "stop" ? stopBtn : openLink).current?.focus({
      preventScroll: true,
    });
  });
  const onConfirm = async () => {
    setStopping(true);
    setArmed(false);
    want.current = "open";
    try {
      await onStop(id);
    } catch (err) {
      setStopping(false);
      toast(err instanceof Error ? err.message : String(err));
      return;
    }
    refresh();
  };

  /* side numbers */
  const budget = m.flight_budget ?? 0;
  const used = m.flights_used ?? 0;
  const fl: FlightPath[] = paths?.flights ?? [];
  const done = fl.filter((f) => f.points && f.points.length);
  const flightText = (f: FlightPath) => (
    <>
      {f.x_land_m.toFixed(1)}
      <span className={s.u}> m</span>
      <span className={s.mt}>
        <i> · </i>#{f.index} {f.wind}
        {f.structural_failure ? " · break" : ""}
      </span>
    </>
  );
  const best = done.length ? done.reduce((a, b) => (b.x_land_m > a.x_land_m ? b : a)) : null;
  const tp =
    m.max_turns && m.max_turns > 0
      ? Math.min(100, Math.max(0, ((m.turn ?? 0) / m.max_turns) * 100)).toFixed(1)
      : "";
  const who = `${m.model ? modelName(m.model) : "Auto-detect model"} · ${modeLabel(m.mode)} · ${startingLabel(m.starting_design)}`;
  const act = activityText(m);
  const d = design;
  const cg = d?.cg_frame_m ?? d?.cg_m;
  const dText =
    d && d.exists
      ? `${d.name} · ${fmtMass(d.mass_kg)} · span ${d.span_m != null ? d.span_m.toFixed(2) + " m" : "—"} · CG ${cg ? fmtMm(cg[0]) : "—"}`
      : "No design yet";

  return (
    <section className={s.live} aria-label="Run in flight">
      <div className={cx(s.strip, "on-live")}>
        <i className={s.pulse} aria-hidden="true" />
        <b>In flight</b>
        <a className={cx("mono", s.rid)} href={`#/run/${encodeURIComponent(id)}`} title={id}>
          {id}
        </a>
        <span className={s.who} title={who}>
          {who}
        </span>
        <span className={cx("mono", s.activity)} aria-live="off" title={act}>
          {act}
        </span>
        <span className={s.grow} />
        <span className={cx("mono", s.elapsed)}>
          <Elapsed meta={m} />
        </span>
        <span className={s.acts} ref={actsRef}>
          {showStopping ? (
            <button className="btn solid" type="button" disabled>
              Stopping…
            </button>
          ) : armed ? (
            <>
              <button className="btn solid" type="button" onClick={() => void onConfirm()}>
                Stop this run
              </button>
              <button
                ref={keepBtn}
                className="btn"
                type="button"
                onClick={() => {
                  want.current = "stop";
                  setArmed(false);
                }}
              >
                Keep running
              </button>
            </>
          ) : (
            <button
              ref={stopBtn}
              className="btn solid"
              type="button"
              onClick={() => {
                want.current = "keep";
                setArmed(true);
              }}
            >
              Stop
            </button>
          )}
          <a ref={openLink} className="btn" href={`#/run/${encodeURIComponent(id)}`}>
            Open run
          </a>
        </span>
      </div>
      <div className={s.liveBody}>
        <div className={cx(s.plate, is3d && "is-3d")}>
          <div className={s.plateHost} ref={hostRef} />
          {!is3d && <PlateFallback note="No test flights yet" />}
          {offline && <p className={s.plateNote}>3D view unavailable offline</p>}
        </div>
        <div className={s.side}>
          <div className={s.nums}>
            <div className={s.hl}>
              <small>Best test flight</small>
              <b>{best ? flightText(best) : <span className="dim">—</span>}</b>
            </div>
            <div className={s.hl}>
              <small>Latest test flight</small>
              <b>
                {done.length ? flightText(done[done.length - 1]!) : <span className="dim">—</span>}
              </b>
            </div>
            <div className={s.pg}>
              <small>Turn</small>
              <b>
                {m.turn ?? 0}
                <span> / {m.max_turns ?? "—"}</span>
              </b>
              <i
                className={s.tmeter}
                aria-hidden="true"
                hidden={tp === ""}
                style={tp === "" ? undefined : ({ "--p": tp } as React.CSSProperties)}
              />
            </div>
            <div className={s.pg}>
              <small>Test flights</small>
              <b>
                {budget ? (
                  <>
                    {used}
                    <span> / {budget}</span>
                  </>
                ) : (
                  <>
                    {used}
                    <span> · one-shot</span>
                  </>
                )}
              </b>
              <div className={s.slots} aria-hidden="true">
                {budget > 0 &&
                  budget <= SLOT_MAX &&
                  Array.from({ length: budget }, (_, i) => {
                    const f = fl.find((x) => x.index === i + 1);
                    return (
                      <u
                        key={i}
                        className={i < used ? (f && f.structural_failure ? s.b : s.x) : undefined}
                      />
                    );
                  })}
              </div>
            </div>
          </div>
          <div className={s.des}>
            <small>Current design</small>
            <span
              className={cx("mono", d && d.exists ? "" : "dim")}
              title={d && d.exists ? dText : undefined}
            >
              {dText}
            </span>
            {d && d.exists ? (
              <span
                className={d.valid ? s.ok : s.bad}
                title={d.valid ? undefined : (d.errors ?? []).join("\n")}
              >
                {d.valid ? "Static check passed" : "Static check failed"}
              </span>
            ) : (
              <span />
            )}
          </div>
        </div>
        <QueueSlot queued={queued} where="live" onRemove={onRemove} />
      </div>
    </section>
  );
}
