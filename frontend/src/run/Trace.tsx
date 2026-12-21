import {
  memo,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent,
  type ReactNode,
} from "react";
import { breakMarkSVG, windMarkSVG } from "../legacy/charts.js";
import { LIVE_STATUSES } from "../legacy/status.js";
import { cx, sr } from "./classes";
import { Raw } from "./common";
import { ChevronIcon, FailIcon, PassIcon } from "./icons";
import {
  liveTurnActive,
  callsLabel,
  clip,
  exitBadge,
  feedNote,
  flightOf,
  flightsByOutDir,
  holdsSelectedFlight,
  isLongText,
  oneLine,
  pendingText,
  type CallItem,
  type TraceFilter,
  type TraceModel,
  type Turn,
} from "./traceModel";
import type { Flight, RunMeta } from "./types";
import s from "./Trace.module.css";

const FILTERS: [TraceFilter, string][] = [
  ["all", "All"],
  ["reasoning", "Reasoning"],
  ["tools", "Tools"],
  ["flights", "Flights"],
];

/** A `<details>` whose body is only built the first time it is opened, then kept. */
function useOpenOnce(): [boolean, (e: React.SyntheticEvent<HTMLDetailsElement>) => void] {
  const [opened, setOpened] = useState(false);
  return [opened, (e) => e.currentTarget.open && setOpened(true)];
}

function PreDetails(props: {
  cls: string;
  label: string;
  preview: string;
  meta?: string;
  text: string;
}) {
  const [opened, onToggle] = useOpenOnce();
  return (
    <details className={cx(s.item, props.cls)} onToggle={onToggle}>
      <summary>
        <span className={s.chev}>
          <ChevronIcon />
        </span>
        <span className={s.lbl}>{props.label}</span>
        {props.preview && <span className={s.prev}>{props.preview}</span>}
        {props.meta && <span className={cx(s.meta, "num", "dim")}>{props.meta}</span>}
      </summary>
      {opened && <pre className={s.pre}>{clip(props.text)}</pre>}
    </details>
  );
}

function TextBlock({ text }: { text: string }) {
  const long = isLongText(text);
  const [clamped, setClamped] = useState(long);
  return (
    <div className={cx(s.textwrap, s.itContent)}>
      <div className={cx(s.text, s.itContent, clamped && s.clamped)}>{text}</div>
      {long && (
        <button
          type="button"
          className={cx("btn small quiet", s.more)}
          aria-expanded={!clamped}
          onClick={() => setClamped((c) => !c)}
        >
          {clamped ? "Show all" : "Show less"}
        </button>
      )}
    </div>
  );
}

function Badge({ out, live }: { out: string | null; live: boolean }) {
  if (out == null) {
    return live ? (
      <span className={cx(s.badge, s.run)}>
        <i className={s.pulse} aria-hidden="true" />
        running
      </span>
    ) : null;
  }
  const b = exitBadge(out);
  if (!b) return null;
  return (
    <span className={cx(s.badge, b.ok ? "ok" : s.err)}>
      {b.ok ? <PassIcon /> : <FailIcon />}
      <span>{b.ok ? "exit 0" : "exit " + b.code}</span>
    </span>
  );
}

function ReplayButton({
  f,
  selected,
  onReplay,
}: {
  f: Flight;
  selected: boolean;
  onReplay: (i: number) => void;
}) {
  const brk = !!f.structural_failure;
  const dist = `${f.x_land_m.toFixed(1)} m`;
  const windWord = String(f.wind).replace(/_/g, " ");
  const stop = (e: KeyboardEvent) => e.stopPropagation();
  return (
    <button
      type="button"
      className={cx("btn small", s.replay, brk && "brk")}
      data-index={f.index}
      aria-pressed={selected}
      title={`Replay test flight ${f.index} in 3D · ${windWord}`}
      aria-label={`Replay #${f.index} in 3D, ${windWord}, landed ${dist}${brk ? ", break" : ""}`}
      onClick={(e: MouseEvent) => {
        e.preventDefault();
        e.stopPropagation();
        onReplay(f.index);
      }}
      onKeyDown={stop}
      onKeyUp={stop}
    >
      <span className={s.rpL} data-t={`Replay #${f.index}`}>{`Replay #${f.index}`}</span>
      <Raw html={windMarkSVG(f.wind, 10)} />
      {brk && (
        <>
          <Raw html={breakMarkSVG(10)} />
          <span className={s.rpB}>break</span>
        </>
      )}
      <b className={cx(s.rpD, "num")}>{dist}</b>
    </button>
  );
}

function ToolItem({
  call,
  live,
  flight,
  selected,
  onReplay,
}: {
  call: CallItem;
  live: boolean;
  flight: Flight | undefined;
  selected: number | null;
  onReplay: (i: number) => void;
}) {
  const [opened, onToggle] = useOpenOnce();
  const { name, args } = call;
  let input: ReactNode;
  if (name === "run_python") {
    input = (
      <>
        <div className={s.cap}>Python</div>
        <pre className={cx(s.pre, "code")}>{clip(String(args.code || ""))}</pre>
      </>
    );
  } else if (name === "write_file") {
    const content = String(args.content || "");
    input = (
      <>
        <div
          className={s.cap}
        >{`Written to ${(args.path as string) || "file"} · ${content.length.toLocaleString()} characters`}</div>
        <pre className={cx(s.pre, "code")}>{clip(content)}</pre>
      </>
    );
  } else {
    input = (
      <>
        <div className={s.cap}>Arguments</div>
        <pre className={s.pre}>
          {Object.keys(args).length ? JSON.stringify(args, null, 2) : call.raw}
        </pre>
      </>
    );
  }
  return (
    <details className={cx(s.item, s.itTool, call.isFly && s.itFly)} onToggle={onToggle}>
      <summary>
        <span className={s.chev}>
          <ChevronIcon />
        </span>
        <span className={cx(s.tname, "mono")}>{name}</span>
        <span className={cx(s.targ, "mono")}>{call.preview.slice(0, 160)}</span>
        <span className={s.right}>
          {flight && (
            <ReplayButton f={flight} selected={flight.index === selected} onReplay={onReplay} />
          )}
          <Badge out={call.out} live={live} />
        </span>
      </summary>
      {opened && (
        <div className={s.detail}>
          {input}
          <div className={s.cap}>Output</div>
          <pre className={cx(s.pre, call.out == null && s.pending)}>
            {call.out == null ? pendingText(live) : clip(call.out)}
          </pre>
        </div>
      )}
    </details>
  );
}

const NO_FLIGHTS: ReadonlyMap<string, Flight> = new Map();

interface TurnProps {
  turn: Turn;
  live: boolean;
  byOut: ReadonlyMap<string, Flight>;
  /** The selected flight; only passed to turns that fly, so a selection does not redraw the rest. */
  selected: number | null;
  onReplay: (i: number) => void;
}

const TurnView = memo(function TurnView({ turn, live, byOut, selected, onReplay }: TurnProps) {
  if (turn.kind === "user") {
    return (
      <article className={cx(s.turn, s.user)}>
        <header className={s.turnHead}>
          <span className={s.turnNo}>Task prompt</span>
          <span className="dim">{`${turn.content.length.toLocaleString()} characters`}</span>
        </header>
        <div className={s.turnBody}>
          <PreDetails
            cls={s.itUser ?? ""}
            label="Brief"
            preview={oneLine(turn.content, 140)}
            text={turn.content}
          />
        </div>
      </article>
    );
  }
  if (turn.kind === "orphan") {
    return (
      <article className={cx(s.turn, s.orphan, s.hasTools)}>
        <header className={s.turnHead}>
          <span className={s.turnNo}>Tool result</span>
          <span className="dim mono">{turn.name}</span>
        </header>
        <div className={s.turnBody}>
          <PreDetails
            cls={s.itTool ?? ""}
            label={turn.name || "tool"}
            preview={turn.content.split("\n")[0]?.slice(0, 120) ?? ""}
            text={turn.content}
          />
        </div>
      </article>
    );
  }
  const n = turn.calls.length;
  const fly = turn.calls.some((c) => c.isFly);
  return (
    <article
      className={cx(
        s.turn,
        s.assistant,
        turn.reasoning && s.hasReasoning,
        n > 0 && s.hasTools,
        fly && s.hasFly,
        holdsSelectedFlight(turn, byOut, selected) && s.isFlightSelected,
      )}
      data-turn={turn.no}
    >
      <header className={s.turnHead}>
        <span className={s.turnNo} title={n ? `${n} tool call${n > 1 ? "s" : ""}` : "response"}>
          <span className={sr}>Turn </span>
          {String(turn.no).padStart(2, "0")}
        </span>
        <span className={cx("dim num", sr)}>{callsLabel(n)}</span>
      </header>
      <div className={s.turnBody}>
        {turn.reasoning && (
          <PreDetails
            cls={s.itReasoning ?? ""}
            label="Reasoning"
            preview={oneLine(turn.reasoning, 160)}
            meta={`${turn.reasoning.length.toLocaleString()} chars`}
            text={turn.reasoning}
          />
        )}
        {turn.content && <TextBlock text={turn.content} />}
        {turn.calls.map((c, i) => (
          <ToolItem
            key={c.id ?? i}
            call={c}
            live={live}
            flight={flightOf(c, byOut)}
            selected={selected}
            onReplay={onReplay}
          />
        ))}
        {!turn.reasoning && !turn.content && !n && <div className="dim">Empty response.</div>}
      </div>
    </article>
  );
});

const PHASE_WORDS: Record<string, string> = {
  thinking: "thinking",
  responding: "responding",
  tool_running: "tool running",
  evaluating: "evaluating",
};

function LiveTurn({
  meta,
  turns,
  active,
  follow,
}: {
  meta: RunMeta;
  turns: number;
  active: boolean;
  follow: () => void;
}) {
  // built the first time the run is in a phase that streams, then kept
  const [built, setBuilt] = useState(false);
  if (active && !built) setBuilt(true);
  const preRef = useRef<HTMLPreElement>(null);
  const stuck = useRef(true);
  const reasoning = meta.streaming_reasoning || "";
  const content = meta.streaming_content || "";
  const tool = meta.phase === "tool_running" && meta.active_tool;
  const waiting =
    meta.phase === "evaluating"
      ? "Flying the 20 held-out seeds. The scorecard appears in the dock when it finishes."
      : meta.phase === "thinking" && !reasoning
        ? "The model is thinking. Nothing has streamed yet."
        : "";
  useLayoutEffect(() => {
    const pre = preRef.current;
    if (pre && stuck.current) pre.scrollTop = pre.scrollHeight;
    if (active) follow();
  }, [reasoning, content, tool, waiting, active, follow]);
  return (
    <article className={cx(s.turn, s.livebox)} hidden={!active}>
      {built && (
        <>
          <header className={s.turnHead}>
            <span className={s.turnNo}>
              <i className={s.pulse} aria-hidden="true" />
              <span>
                {meta.phase === "evaluating"
                  ? "Scoring"
                  : `Turn ${String(Math.max(meta.turn, turns)).padStart(2, "0")} · live`}
              </span>
            </span>
            <span className="num">{PHASE_WORDS[meta.phase ?? ""] ?? ""}</span>
          </header>
          <div className={s.turnBody}>
            <details
              className={cx(s.item, s.itReasoning, s.liveReasoning)}
              open
              hidden={!reasoning}
            >
              <summary>
                <span className={s.chev}>
                  <ChevronIcon />
                </span>
                <span className={s.lbl}>Reasoning, streaming</span>
                <span
                  className={cx(s.meta, "num dim")}
                >{`${reasoning.length.toLocaleString()} chars`}</span>
              </summary>
              <pre
                className={s.pre}
                ref={preRef}
                onScroll={(e) => {
                  const el = e.currentTarget;
                  stuck.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
                }}
              >
                {reasoning}
              </pre>
            </details>
            <div className={cx(s.text, s.liveContent)} hidden={!content}>
              {content}
            </div>
            <div className={cx(s.liveTool, "mono")} hidden={!tool}>
              {tool ? `Running ${meta.active_tool}(${meta.active_tool_args || ""})` : ""}
            </div>
            <div className="dim" hidden={!waiting}>
              {waiting}
            </div>
          </div>
        </>
      )}
    </article>
  );
}

interface Props {
  trace: TraceModel;
  /** Changes when the stream restarts the trace from scratch. */
  epoch: number;
  flights: readonly Flight[];
  selectedFlight: number | null;
  meta: RunMeta;
  connLost: boolean;
  onReplay: (index: number) => void;
}

export function Trace({ trace, epoch, flights, selectedFlight, meta, connLost, onReplay }: Props) {
  const live = LIVE_STATUSES.has(meta.status);
  const feedRef = useRef<HTMLDivElement>(null);
  const [filter, setFilter] = useState<TraceFilter>("all");
  const byOut = useMemo(() => flightsByOutDir(flights), [flights]);

  /* ---- follow: the feed stays on the last line while new messages arrive ---- */
  const [follow, setFollowState] = useState(live);
  const followRef = useRef(live);
  const liveRef = useRef(live);
  const setFollow = useCallback((on: boolean) => {
    followRef.current = on;
    setFollowState(on);
  }, []);
  const mounted = useRef(true);
  const scrollEnd = useRef(() => {});
  useEffect(() => {
    liveRef.current = live;
  }, [live]);
  useEffect(() => {
    mounted.current = true;
    const feed = feedRef.current;
    if (!feed) return;
    scrollEnd.current = () => {
      requestAnimationFrame(() => {
        if (mounted.current) feed.scrollTop = feed.scrollHeight;
      });
    };
    // Only the operator turns Follow off. A scroll event counts as theirs when it follows a wheel, touch,
    // key or pointer press (scrollbar drag) on the feed; a scroll caused by content changing height does not.
    let inputUntil = 0; // wheel / touch / key / press seen on the feed: its scroll events are the operator's for a moment
    let pressUntil = 0; // a click or key on the feed (opening a turn, say): do not re-pin under their hands
    let pointerHeld = false;
    const noteInput = () => {
      inputUntil = performance.now() + 600;
    };
    const notePress = () => {
      noteInput();
      pressUntil = performance.now() + 1000;
    };
    const onPointerDown = () => {
      pointerHeld = true;
      notePress();
    };
    const onPointerUp = () => {
      pointerHeld = false;
    };
    const onFeedScroll = () => {
      if (!pointerHeld && performance.now() > inputUntil) return;
      const gap = feed.scrollHeight - feed.scrollTop - feed.clientHeight;
      if (gap > 6 && followRef.current) setFollow(false);
      else if (gap < 6 && !followRef.current && liveRef.current) setFollow(true);
    };
    // While Follow is on the feed stays on the last line as content settles (off-screen turns replace their
    // placeholder height when they render) or arrives.
    const repin = () => {
      if (!followRef.current || pointerHeld || performance.now() < pressUntil) return;
      if (feed.scrollHeight - feed.scrollTop - feed.clientHeight > 0)
        feed.scrollTop = feed.scrollHeight;
    };
    const sizeRO = new ResizeObserver(repin);
    const watchTurns = () => {
      for (const c of feed.children) sizeRO.observe(c);
    };
    const turnMO = new MutationObserver(watchTurns);
    sizeRO.observe(feed);
    watchTurns();
    turnMO.observe(feed, { childList: true });
    feed.addEventListener("scroll", onFeedScroll, { passive: true });
    feed.addEventListener("wheel", noteInput, { passive: true });
    feed.addEventListener("touchstart", noteInput, { passive: true });
    feed.addEventListener("touchmove", noteInput, { passive: true });
    feed.addEventListener("keydown", notePress);
    feed.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("pointerup", onPointerUp);
    window.addEventListener("pointercancel", onPointerUp);
    return () => {
      mounted.current = false;
      sizeRO.disconnect();
      turnMO.disconnect();
      feed.removeEventListener("scroll", onFeedScroll);
      feed.removeEventListener("wheel", noteInput);
      feed.removeEventListener("touchstart", noteInput);
      feed.removeEventListener("touchmove", noteInput);
      feed.removeEventListener("keydown", notePress);
      feed.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointerup", onPointerUp);
      window.removeEventListener("pointercancel", onPointerUp);
    };
  }, [setFollow]);
  // new messages, a filter change
  useEffect(() => {
    if (followRef.current) scrollEnd.current();
  }, [trace, filter]);
  const followLive = useCallback(() => {
    if (followRef.current) scrollEnd.current();
  }, []);

  /* ---- what the feed says ---- */
  const liveVisible = liveTurnActive(meta);
  const note = feedNote({
    total: trace.counts.all,
    liveVisible,
    filter,
    counts: trace.counts,
    waiting: live || meta.status === "queued",
  });
  const assistantTurns = trace.counts.all
    ? trace.turns.reduce((k, t) => k + (t.kind === "assistant" ? 1 : 0), 0)
    : 0;

  return (
    <>
      <div className={s.traceHead}>
        <h2>
          {"Agent trace "}
          <span className="dim">
            {trace.counts.all ? `${trace.n.toLocaleString()} messages` : ""}
          </span>
        </h2>
        <div className={s.traceTools}>
          <span className={cx(s.conn, "dim")} hidden={!connLost}>
            Connection lost. Retrying…
          </span>
          <div className={s.filters} role="group" aria-label="Filter the trace">
            {FILTERS.map(([id, label]) => (
              <button
                key={id}
                type="button"
                className="btn small"
                aria-pressed={filter === id}
                data-f={id}
                onClick={() => setFilter(id)}
              >
                {label}
              </button>
            ))}
          </div>
          <button
            type="button"
            className={cx("btn small", s.follow)}
            aria-pressed={follow}
            onClick={() => {
              const on = !followRef.current;
              setFollow(on);
              if (on) scrollEnd.current();
            }}
          >
            <span className={s.mark} aria-hidden="true" />
            Follow
          </button>
        </div>
      </div>
      <div
        className={s.feed}
        id="rd-feed"
        ref={feedRef}
        data-filter={filter}
        tabIndex={0}
        role="region"
        aria-label="Agent trace messages"
      >
        <div className={s.feedNote} hidden={!note}>
          {note}
        </div>
        {trace.turns.map((t) => {
          const flies = t.kind === "assistant" && t.calls.some((c) => c.isFly);
          return (
            <TurnView
              key={`${epoch}:${t.key}`}
              turn={t}
              live={live}
              byOut={flies ? byOut : NO_FLIGHTS}
              selected={flies ? selectedFlight : null}
              onReplay={onReplay}
            />
          );
        })}
        <LiveTurn meta={meta} turns={assistantTurns} active={liveVisible} follow={followLive} />
      </div>
    </>
  );
}
