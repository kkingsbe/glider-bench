import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { fmtDuration } from "../legacy/format.js";
import { LIVE_STATUSES, statusHTML } from "../legacy/status.js";
import { useShell } from "../shell/ShellContext";
import { cx, sr } from "./classes";
import { CopyButton } from "./common";
import { BackIcon, StopIcon } from "./icons";
import {
  activityText,
  costParts,
  elapsedNow,
  errorText,
  leadFigure,
  whoLevel,
  whoLine,
  type Lead,
} from "./headerLogic";
import type { RunData } from "./useRunData";
import s from "./Header.module.css";

interface Props {
  runId: string;
  data: RunData;
  stopRequested: boolean;
  setStopRequested: (on: boolean) => void;
  /** The paths request has answered: the reference figure's room is no longer reserved. */
  settled: boolean;
}

interface Ask {
  confirming: boolean;
  busy: boolean;
  error: string;
}
const NO_ASK: Ask = { confirming: false, busy: false, error: "" };

const textW = (el: Element): number => {
  const r = document.createRange();
  r.selectNodeContents(el);
  return r.getBoundingClientRect().width;
};

/** A clock for the elapsed time: re-renders its component every second while `active`. */
function useNow(active: boolean): number {
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => setNow(performance.now()), 1000);
    return () => clearInterval(id);
  }, [active]);
  return now;
}

function Elapsed({
  base,
  metaAt,
  live,
}: {
  base: number | null | undefined;
  metaAt: number;
  live: boolean;
}) {
  const now = useNow(live);
  return (
    <dd className={s.elapsed}>{fmtDuration(elapsedNow(base, live, Math.max(0, now - metaAt)))}</dd>
  );
}

function Numbers({ data, lead }: { data: RunData; lead: Lead | null }) {
  const m = data.meta;
  const live = LIVE_STATUSES.has(m.status);
  const cost = costParts(m.cost);
  return (
    <>
      <dl className={s.prog}>
        <div>
          <dt>Turn</dt>
          <dd>
            {m.turn}
            <span>{` / ${m.max_turns}`}</span>
          </dd>
        </div>
        <div>
          <dt>Test flights</dt>
          <dd>
            {m.flights_used}
            <span>{` / ${m.flight_budget}`}</span>
          </dd>
        </div>
        <div>
          <dt>Elapsed</dt>
          <Elapsed base={m.elapsed_s} metaAt={data.metaAt} live={live} />
        </div>
        <div className={s.cost} title={cost.title}>
          <dt>
            Cost
            {cost.basis && (
              <>
                {" "}
                <span className={s.basis}>{cost.basis}</span>
              </>
            )}
          </dt>
          <dd className={cost.known ? undefined : "dim"}>{cost.text}</dd>
        </div>
      </dl>
      {lead && (
        <dl className={cx(s.lead, lead.kind === "best" && s.prov)} data-lead="">
          <dt>{lead.label}</dt>
          <dd className={s.fig}>
            {lead.figure}
            <span> m</span>
          </dd>
          {lead.ref &&
            (lead.kind === "score" ? (
              <dd className={s.ref}>
                <span className={sr}>, versus </span>
                <span aria-hidden="true">vs </span>
                {lead.ref.name + lead.ref.text}
              </dd>
            ) : (
              <dd className={s.ref}>{lead.ref.text}</dd>
            ))}
        </dl>
      )}
    </>
  );
}

export function Header({ runId, data, stopRequested, setStopRequested, settled }: Props) {
  const { ctx } = useShell();
  const m = data.meta;
  const live = LIVE_STATUSES.has(m.status);
  const who = whoLine(m, runId);
  const idText = m.run_id || runId;
  const reference =
    data.paths && data.paths.reference && data.paths.reference.primary_score_m != null
      ? data.paths.reference
      : null;
  const lead = leadFigure(data.scorecard, reference, data.flights);
  const failure = errorText(m);

  /* ---- Stop and Delete ---- */
  const [stop, setStop] = useState<Ask>(NO_ASK);
  const [del, setDel] = useState<Ask>(NO_ASK);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  const stopGo = useRef<HTMLButtonElement>(null);
  const delGo = useRef<HTMLButtonElement>(null);
  // the Stop question takes focus on its first button, and again after a failed attempt
  useEffect(() => {
    if (stop.confirming && !stop.busy) stopGo.current?.focus();
  }, [stop.confirming, stop.busy]);
  useEffect(() => {
    if (del.confirming && !del.busy) delGo.current?.focus();
  }, [del.confirming, del.busy]);

  const doStop = async () => {
    setStop({ confirming: true, busy: true, error: "" });
    try {
      const res = await ctx.api.stopRun(runId);
      if (!alive.current) return;
      if (res && res.status === "removed") {
        ctx.toast(`Removed ${runId} from the queue`);
        ctx.navigate("#/");
        return;
      }
      setStopRequested(!!res && res.status === "stopping");
      setStop(NO_ASK);
      ctx.toast(res && res.status === "stopped" ? `${runId} marked stopped` : `Stopping ${runId}`);
    } catch (e) {
      setStop({
        confirming: true,
        busy: false,
        error: (e instanceof Error && e.message) || "Could not stop the run",
      });
    }
  };
  const doDelete = async () => {
    setDel({ confirming: true, busy: true, error: "" });
    try {
      const gone = await ctx.deleteRuns([runId]);
      if (!alive.current) return;
      if (gone.includes(runId)) {
        ctx.navigate("#/");
        return;
      }
      setDel(NO_ASK); // skipped: the toast says why
    } catch (e) {
      if (alive.current)
        setDel({
          confirming: true,
          busy: false,
          error: (e instanceof Error && e.message) || "Could not delete the run",
        });
    }
  };

  // Stop sits in the live strip while the run is in flight, and in the bar after; Run again and Delete sit beside it in the bar.
  const stopControls = (
    <>
      {stop.error && (
        <span className={s.stopErr} role="alert">
          {stop.error}
        </span>
      )}
      {m.can_stop &&
        !stopRequested &&
        !del.confirming &&
        (stop.confirming ? (
          <>
            <span className={s.confirmQ}>
              {m.status === "queued" ? "Remove this queued run?" : "Stop this run?"}
            </span>
            <button
              ref={stopGo}
              type="button"
              className="btn danger small solid"
              disabled={stop.busy}
              onClick={() => void doStop()}
            >
              {stop.busy ? "Stopping…" : m.status === "queued" ? "Remove" : "Stop run"}
            </button>
            <button
              type="button"
              className="btn small"
              disabled={stop.busy}
              onClick={() => setStop(NO_ASK)}
            >
              Keep running
            </button>
          </>
        ) : (
          <button
            type="button"
            className={cx("btn small", live ? "solid" : "danger")}
            onClick={() => setStop({ confirming: true, busy: false, error: "" })}
          >
            <StopIcon />
            <span>Stop</span>
          </button>
        ))}
    </>
  );
  const stopAsking = stop.confirming && !live; // the Stop question has the bar to itself
  const moreControls = (
    <>
      {del.error && (
        <span className={s.stopErr} role="alert">
          {del.error}
        </span>
      )}
      {del.confirming ? (
        <>
          <span className={s.confirmQ}>Delete this run?</span>
          <button
            ref={delGo}
            type="button"
            className="btn danger small solid"
            disabled={del.busy}
            onClick={() => void doDelete()}
          >
            {del.busy ? "Deleting…" : "Delete"}
          </button>
          <button
            type="button"
            className="btn small"
            disabled={del.busy}
            onClick={() => setDel(NO_ASK)}
          >
            Cancel
          </button>
        </>
      ) : (
        !stopAsking && (
          <>
            <button
              type="button"
              className="btn small"
              title="Open New run with this run's settings"
              onClick={() => ctx.runAgain(m)}
            >
              Run again
            </button>
            {m.can_delete && (
              <button
                type="button"
                className="btn small danger"
                title="Move this run to the trash"
                onClick={() => setDel({ confirming: true, busy: false, error: "" })}
              >
                Delete
              </button>
            )}
          </>
        )
      )}
    </>
  );

  /* ---- how much of the who-line fits ---- */
  // The who-line gives way whole, never as a stump, and always before the run id does. `level` = how many parts show, counting the model:
  // the parts after it leave least needed first; 1 = the model alone (it may end in an ellipsis while 9 characters or more of it show);
  // 0 = none. A part that goes is visually hidden, so it stays in the accessibility tree, and the id's title carries the whole line.
  const barRef = useRef<HTMLDivElement>(null);
  const backRef = useRef<HTMLAnchorElement>(null);
  const idRef = useRef<HTMLHeadingElement>(null);
  const statusRef = useRef<HTMLSpanElement>(null);
  const whoRef = useRef<HTMLSpanElement>(null);
  const modelRef = useRef<HTMLSpanElement>(null);
  const numsRef = useRef<HTMLDivElement>(null);
  const actionsRef = useRef<HTMLDivElement>(null);
  const probeMin = useRef<HTMLSpanElement>(null);
  const probeRef = useRef<HTMLSpanElement>(null);
  const partRefs = useRef(new Map<string, HTMLSpanElement>());
  const [level, setLevel] = useState<number | null>(null);
  const levelRef = useRef<number | null>(null);
  const latest = useRef({ settled, parts: who.parts, lead });
  useLayoutEffect(() => {
    latest.current = { settled, parts: who.parts, lead };
  });

  const fit = useCallback(() => {
    const bar = barRef.current;
    const model = modelRef.current;
    const back = backRef.current;
    const id = idRef.current;
    const status = statusRef.current;
    const nums = numsRef.current;
    const actions = actionsRef.current;
    const mins = probeMin.current;
    const refProbe = probeRef.current;
    if (!bar || !model || !back || !id || !status || !nums || !actions || !mins || !refProbe)
      return;
    const { settled: done, parts, lead: ld } = latest.current;
    // the parts after the model, most needed first (keep), whatever their order on screen
    const byKeep = parts
      .slice()
      .sort((a, b) => a.keep - b.keep)
      .map((p) => partRefs.current.get(p.cls))
      .filter((el): el is HTMLSpanElement => !!el);
    const bs = getComputedStyle(bar);
    let next = byKeep.length + 1;
    if (bs.flexWrap === "nowrap") {
      // Natural widths come from text ranges, so nothing is shown or hidden to measure and a refit that changes nothing writes nothing.
      const gap = parseFloat(bs.columnGap) || 0;
      const items = [
        back,
        status,
        nums,
        ...(getComputedStyle(actions).display === "none" ? [] : [actions]),
      ];
      const nGaps = items.length + 1; // between the id and who included
      let used = Math.ceil(textW(id)) + (parseFloat(getComputedStyle(back).marginLeft) || 0);
      for (const it of items) used += it.getBoundingClientRect().width;
      // The reference figure beside the lead arrives with the paths request, after the first paint: until then keep room for it
      // (the probe is display:none where .rd-ref is, so it reserves nothing there). Once settled, the real figure is in the numbers.
      const leadEl = nums.querySelector("[data-lead]");
      if (!done && leadEl && ld && ld.kind === "score" && !ld.ref) {
        used +=
          Math.ceil(textW(refProbe)) +
          (parseFloat(getComputedStyle(leadEl).columnGap) || 0) * (textW(refProbe) ? 1 : 0);
      }
      // Fallback fonts are measured until the web fonts arrive (the figures and the id grow by about a tenth): widen every measured width by that
      // much meanwhile, so the first state is never wider than the settled one and parts can only be added when the fonts land.
      const k =
        document.fonts?.check('16px "Atkinson Hyperlegible Next"') &&
        document.fonts?.check('16px "Atkinson Hyperlegible Mono"')
          ? 1
          : 1.12;
      const avail =
        bar.clientWidth -
        parseFloat(bs.paddingLeft) -
        parseFloat(bs.paddingRight) -
        used * k -
        nGaps * gap -
        3;
      next = whoLevel(
        avail,
        textW(model) * k,
        byKeep.map((p) => textW(p) * k),
        mins.getBoundingClientRect().width,
      );
    }
    // While the page is still loading, a part that is on screen is never taken away by a transient measurement: the level only rises until settled.
    const prev = levelRef.current;
    if (!done && bs.flexWrap === "nowrap" && prev != null && next < prev) next = prev;
    if (prev !== next) {
      levelRef.current = next;
      setLevel(next);
    }
  }, []);

  // after what the who-line says or what the numbers show changes, and once the paths request has answered
  const numsSig = [
    m.turn,
    m.max_turns,
    m.flights_used,
    m.flight_budget,
    lead && lead.figure,
    lead && lead.ref && lead.ref.text,
    JSON.stringify(m.cost || null),
  ].join("|");
  useLayoutEffect(() => {
    fit();
  }, [fit, who.sig, numsSig, settled]);
  useEffect(() => {
    const els = [barRef, numsRef, statusRef, backRef, idRef, actionsRef]
      .map((r) => r.current)
      .filter((el): el is HTMLElement => !!el);
    let raf = 0;
    const refit = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(fit);
    };
    const ro = new ResizeObserver(refit);
    for (const el of els) ro.observe(el);
    // web fonts change every width: measure again once they are in
    void document.fonts?.ready.then(refit);
    document.fonts?.addEventListener?.("loadingdone", refit);
    return () => {
      ro.disconnect();
      cancelAnimationFrame(raf);
      document.fonts?.removeEventListener?.("loadingdone", refit);
    };
  }, [fit]);

  const keepOrder = who.parts.slice().sort((a, b) => a.keep - b.keep);
  const partHidden = (cls: string) =>
    level != null && level < keepOrder.findIndex((p) => p.cls === cls) + 2;

  return (
    <header className={s.head}>
      <div className={s.bar} ref={barRef} data-who={level ?? undefined}>
        <a className={s.back} ref={backRef} href="#/" aria-label="Back to runs">
          <BackIcon />
          <span>Runs</span>
        </a>
        <h1 className={cx(s.id, "mono")} ref={idRef} title={who.idTitle}>
          {idText}
        </h1>
        <span
          className={s.status}
          ref={statusRef}
          dangerouslySetInnerHTML={{ __html: statusHTML(m.status) }}
        />
        <span
          className={cx(s.who, "dim", level != null && level < 1 && sr)}
          ref={whoRef}
          title={who.whoTitle}
        >
          <span className={s.model} ref={modelRef} title={who.modelText}>
            {who.modelText}
          </span>
          {who.parts.map((p) => (
            <span
              key={p.cls}
              ref={(el) => {
                if (el) partRefs.current.set(p.cls, el);
                else partRefs.current.delete(p.cls);
              }}
              className={cx(s.wp, s[p.cls], partHidden(p.cls) && sr)}
              data-keep={p.keep}
            >
              {p.linkTo ? (
                <>
                  {" · re-run of "}
                  <a href={`#/run/${encodeURIComponent(p.linkTo)}`} className="mono">
                    {p.linkTo}
                  </a>
                </>
              ) : (
                ` · ${p.text}`
              )}
            </span>
          ))}
        </span>
        <div className={s.nums} ref={numsRef}>
          <Numbers data={data} lead={lead} />
        </div>
        <div className={s.actions} ref={actionsRef}>
          <span className={s.actStop}>{live ? null : stopControls}</span>
          <span className={s.actMore}>{moreControls}</span>
        </div>
        {/* Two hidden probes: 9ch in the who-line's own type, and room for a reference figure of typical length ("vs <13-character name> 00.00 m"), whatever the run. */}
        <span ref={probeMin} className={cx(s.fitprobe, s.who, "dim")} aria-hidden="true" />
        <span ref={probeRef} className={cx(s.fitprobe, s.fitref)} aria-hidden="true">
          {"vs " + "z".repeat(13) + " 00.00 m"}
        </span>
      </div>
      <div className={cx(s.strip, "on-live")} hidden={!live}>
        {live && (
          <>
            <i className={s.pulse} aria-hidden="true" />
            <b>In flight</b>
            <span className={s.act} title={activityText(m, stopRequested)}>
              {activityText(m, stopRequested)}
            </span>
            <span className={s.grow} />
            <span className={s.stripActions}>{stopControls}</span>
          </>
        )}
      </div>
      <div className={s.err} hidden={!failure}>
        {failure && (
          <>
            <div className={s.errHead}>
              <h2 className="brk" dangerouslySetInnerHTML={{ __html: statusHTML(m.status) }} />
              <span className="dim">
                {m.status === "failed"
                  ? "The worker raised an error and exited."
                  : "The worker is gone and did not report a result."}
              </span>
              <CopyButton getText={() => failure} label="Copy error" />
            </div>
            <pre className={s.errPre} tabIndex={0}>
              {failure}
            </pre>
          </>
        )}
      </div>
    </header>
  );
}
