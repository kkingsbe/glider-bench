import {
  memo,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type FocusEvent,
  type ReactNode,
} from "react";
import { ARCHIVE_NOTE, hashWithView, type BenchmarkView } from "../lib/benchmark";
import { modeLabel, esc } from "../lib/format";
import { ViewSwitch } from "../lib/ViewSwitch";
import { statusMark } from "../lib/status";
import {
  COL,
  COLUMNS,
  deletableIds,
  filterRuns,
  fitColumns,
  nextSort,
  PIN_MIN,
  sortRuns,
  type ColumnKey,
  type Fit,
  type SortState,
} from "./columns";
import type { CacheEntry } from "./paths";
import { PlotSvg } from "../lib/PlotSvg";
import { RunRow } from "./RunRow";
import { axisPlot, REF_M, SCORE_NOTE } from "./signature";
import type { Run } from "./types";
import s from "./RunsTable.module.css";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

const STATUS_KEY: [string, string][] = [
  ["queued", "Queued"],
  ["starting", "Starting"],
  ["running", "Running"],
  ["completed", "Completed"],
  ["failed", "Failed"],
  ["stopped", "Stopped"],
  ["interrupted", "Interrupted"],
];

const ARM_MS = 6000;

/** What the wrapper's scroll position and size say about the table; drives the fade, the pinned columns and their rules. */
interface Edge {
  /** Scrollbar height, px: the fade stops above it. */
  sbh: number;
  more: boolean;
  pin: boolean;
  away: boolean;
  stuck: boolean;
  /** Width of the pinned score column. */
  scw: number | null;
}
const EDGE0: Edge = { sbh: 0, more: false, pin: false, away: false, stuck: false, scw: null };
const sameEdge = (a: Edge, b: Edge) =>
  a.sbh === b.sbh &&
  a.more === b.more &&
  a.pin === b.pin &&
  a.away === b.away &&
  a.stuck === b.stuck &&
  a.scw === b.scw;

const AxisHead = memo(function AxisHead({ width }: { width: number }) {
  const options = useMemo(() => axisPlot(width), [width]);
  return <PlotSvg className={s.sigAxis} options={options} />;
});

function SortArrow({ on, asc }: { on: boolean; asc: boolean }) {
  return (
    <svg
      className={s.sortInd}
      width="8"
      height="9"
      viewBox="0 0 8 9"
      aria-hidden="true"
      style={on && asc ? { transform: "scaleY(-1)" } : undefined}
    >
      <path d="M4,0v7M1,4.5l3,3.5l3,-3.5" fill="none" stroke="currentColor" strokeWidth="1.3" />
    </svg>
  );
}

export interface RunsSectionProps {
  /** The runs of the shown view. */
  runs: readonly Run[];
  view: BenchmarkView;
  nCurrent: number;
  nArchive: number;
  onView: (view: BenchmarkView) => void;
  /** The queue's first run id: its status reads "Queued · next". */
  nextId: string | undefined;
  cache: ReadonlyMap<string, CacheEntry>;
  fresh: ReadonlySet<string>;
  observe: (el: HTMLTableRowElement) => () => void;
  navigate: (hash: string) => void;
  deleteRuns: (ids: string[]) => Promise<string[]>;
  toast: (msg: string) => void;
  /** Fetch the runs again now. */
  refresh: () => void;
}

export function RunsSection({
  runs,
  view,
  nCurrent,
  nArchive,
  onView,
  nextId,
  cache,
  fresh,
  observe,
  navigate,
  deleteRuns,
  toast,
  refresh,
}: RunsSectionProps) {
  const [filterText, setFilterText] = useState("");
  const [sort, setSort] = useState<SortState | null>(null);
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [fit, setFit] = useState<Fit>(() => fitColumns(1357));
  const [edge, setEdge] = useState<Edge>(EDGE0);
  const wrapRef = useRef<HTMLDivElement>(null);
  const areaRef = useRef<HTMLDivElement>(null);
  const thRun = useRef<HTMLTableCellElement>(null);
  const thSig = useRef<HTMLTableCellElement>(null);
  const thScore = useRef<HTMLTableCellElement>(null);
  const pickAll = useRef<HTMLInputElement>(null);
  const edgeRef = useRef(edge);

  // a run that is gone is no longer selected (a deleted run that comes back with Undo starts unticked)
  const [seenRuns, setSeenRuns] = useState(runs);
  if (runs !== seenRuns) {
    setSeenRuns(runs);
    const ids = new Set(runs.map((r) => r.run_id));
    const kept = [...selected].filter((id) => ids.has(id));
    if (kept.length !== selected.size) setSelected(new Set(kept));
  }

  const needle = filterText.trim().toLowerCase();
  const shown = useMemo(
    () => sortRuns(filterRuns(runs, needle, modeLabel), sort),
    [runs, needle, sort],
  );

  /* ---- column fitting: the plot takes the spare width, up to 18 px/m; below the regular minimum the compact tier ---- */
  const measure = useCallback(() => {
    const wrap = wrapRef.current;
    if (!wrap) return;
    const avail = Math.floor(wrap.clientWidth);
    if (!avail) return; // still hidden
    const next = fitColumns(avail);
    setFit((p) =>
      p.compact === next.compact &&
      p.plot === next.plot &&
      p.widths.every((w, i) => w === next.widths[i])
        ? p
        : next,
    );
  }, []);

  const paintMore = useCallback(() => {
    const wrap = wrapRef.current;
    const sc = thScore.current;
    const plot = thSig.current;
    if (!wrap || !sc || !plot) return;
    const over = wrap.scrollWidth - wrap.clientWidth > 1;
    const pin = over && wrap.clientWidth >= PIN_MIN; // the checkbox and Run columns stay at the left edge while the rest scrolls (not in a view too narrow to spare them)
    // the plot is never pinned, so its box gives the score's natural place; the score is pinned to the right edge while that is still off to the right
    const stuck =
      pin &&
      plot.offsetLeft + plot.offsetWidth + sc.offsetWidth > wrap.scrollLeft + wrap.clientWidth + 1;
    const next: Edge = {
      sbh: wrap.offsetHeight - wrap.clientHeight,
      more: over && wrap.scrollLeft + wrap.clientWidth < wrap.scrollWidth - 1,
      pin,
      away: over && wrap.scrollLeft > 0,
      stuck,
      scw: stuck ? sc.offsetWidth : null,
    };
    setEdge((p) => (sameEdge(p, next) ? p : next));
  }, []);

  useLayoutEffect(() => {
    edgeRef.current = edge;
  });
  useLayoutEffect(() => {
    measure();
  });
  useLayoutEffect(() => {
    paintMore();
  }, [fit, shown.length, paintMore]);
  useEffect(() => {
    const wrap = wrapRef.current;
    if (!wrap) return;
    const ro = new ResizeObserver(() => {
      measure();
      paintMore();
    });
    ro.observe(wrap);
    return () => ro.disconnect();
  }, [measure, paintMore]);

  // keyboard focus lands fully in view: clear of the right fade and of the pinned columns (Chrome only scrolls a target that is hidden altogether)
  const onFocus = (e: FocusEvent<HTMLDivElement>) => {
    const wrap = wrapRef.current;
    const t = e.target;
    if (!wrap || !(t instanceof Element) || !t.matches(":focus-visible")) return;
    if (wrap.scrollWidth - wrap.clientWidth <= 1) return;
    const cell = t.closest("th, td") as HTMLTableCellElement | null;
    const { pin, stuck } = edgeRef.current;
    if (pin && cell && cell.cellIndex < 2) return; // the pinned pair is always in view
    if (stuck && cell && cell.cellIndex === COL.score) return; // so is the score column while it is pinned to the right edge
    const wr = wrap.getBoundingClientRect();
    const r = t.getBoundingClientRect();
    const left = pin && thRun.current ? thRun.current.getBoundingClientRect().right : wr.left;
    const under =
      stuck && cell && cell.cellIndex < COL.score ? (thScore.current?.offsetWidth ?? 0) : 0; // clear of the pinned score (a control right of the score scrolls it back to its place)
    const right = wr.right - wrap.offsetWidth + wrap.clientWidth - under - 36; // the fade is 36px; the scrollbar (if any) is not part of the view
    if (r.right + 2 > right) wrap.scrollLeft += Math.ceil(r.right + 2 - right);
    else if (r.left - 2 < left) wrap.scrollLeft -= Math.ceil(left - (r.left - 2));
  };

  /* ---- selection ---- */
  const onToggle = useCallback((id: string, checked: boolean) => {
    setSelected((p) => {
      if (p.has(id) === checked) return p;
      const n = new Set(p);
      if (checked) n.add(id);
      else n.delete(id);
      return n;
    });
  }, []);
  const nPicked = shown.filter((r) => selected.has(r.run_id)).length;
  useEffect(() => {
    const el = pickAll.current;
    if (el) el.indeterminate = nPicked > 0 && nPicked < shown.length;
  }, [nPicked, shown.length]);

  const onOpen = useCallback(
    (id: string) => navigate(`#/run/${encodeURIComponent(id)}`),
    [navigate],
  );

  /* ---- delete the selected runs ---- */
  // Only rows that are shown and selected count, and of those only runs that can go (finished or interrupted);
  // live and queued rows are left alone. Two steps: Delete N, then the question.
  const ids = useMemo(() => deletableIds(shown, selected), [shown, selected]);
  const [armed, setArmed] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const goRef = useRef<HTMLButtonElement>(null);
  const delRef = useRef<HTMLButtonElement>(null);
  const refocusDel = useRef(false);
  const arm = armed && ids.length > 0;
  if (armed && ids.length === 0) setArmed(false); // nothing left to delete: the question goes
  useEffect(() => {
    if (!armed || deleting) return;
    const t = setTimeout(() => setArmed(false), ARM_MS);
    return () => clearTimeout(t);
  }, [armed, deleting]);
  useEffect(() => {
    if (arm && !deleting) goRef.current?.focus();
  }, [arm, deleting]);
  useEffect(() => {
    if (!arm && refocusDel.current) {
      refocusDel.current = false;
      delRef.current?.focus();
    }
  });
  const disarm = () => {
    setArmed(false);
    refocusDel.current = true;
  };
  const doDelete = async () => {
    setDeleting(true);
    try {
      const gone = await deleteRuns(ids);
      setSelected((p) => new Set([...p].filter((id) => !gone.includes(id))));
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err));
    }
    setDeleting(false);
    setArmed(false);
    refresh();
  };

  const nSel = shown.filter((r) => selected.has(r.run_id)).length;
  const deleteBox = (() => {
    if (!nSel) return null;
    const n = ids.length;
    const what = `${n} run${n === 1 ? "" : "s"}`;
    if (arm)
      return (
        <>
          <span className={s.delQ}>Delete {what}?</span>
          <button
            ref={goRef}
            type="button"
            className="btn danger solid"
            disabled={deleting}
            onClick={() => void doDelete()}
          >
            {deleting ? "Deleting…" : `Delete ${what}`}
          </button>
          <button type="button" className="btn" disabled={deleting} onClick={disarm}>
            Cancel
          </button>
        </>
      );
    const skip = nSel - n;
    const title = !n
      ? "None of the selected runs can be deleted: stop a live run first, and take a queued run off the queue with Remove."
      : skip
        ? `${skip} selected run${skip === 1 ? " is" : "s are"} live or queued and will be left alone.`
        : "Move the selected runs to the trash";
    return (
      <button
        ref={delRef}
        type="button"
        className="btn danger"
        disabled={!n}
        title={title}
        onClick={() => setArmed(true)}
      >
        Delete {n}
      </button>
    );
  })();

  const onSort = (key: ColumnKey) => setSort((p) => nextSort(p, key));

  const rows = shown.map((r) => (
    <RunRow
      key={r.run_id}
      run={r}
      entry={cache.get(r.run_id)}
      selected={selected.has(r.run_id)}
      fresh={fresh.has(r.run_id)}
      next={nextId === r.run_id}
      plotW={fit.plot}
      onToggle={onToggle}
      onOpen={onOpen}
      observe={observe}
    />
  ));

  const head: ReactNode[] = COLUMNS.map((c) => {
    if (c.key === "pick")
      return (
        <th key={c.key} scope="col">
          <label className={s.hit}>
            <input
              ref={pickAll}
              type="checkbox"
              id="pick-all"
              className={s.pickAll}
              aria-label="Select all shown runs"
              checked={shown.length > 0 && nPicked === shown.length}
              onChange={(e) => {
                const on = e.target.checked;
                setSelected((p) => {
                  const n = new Set(p);
                  for (const r of shown) {
                    if (on) n.add(r.run_id);
                    else n.delete(r.run_id);
                  }
                  return n;
                });
              }}
            />
          </label>
        </th>
      );
    if (c.key === "sig")
      return (
        <th key={c.key} ref={thSig} scope="col" className={s.sigH}>
          <span>{c.label}</span>
          <AxisHead width={fit.plot} />
        </th>
      );
    const on = sort?.key === c.key;
    const ref = c.key === "run" ? thRun : c.key === "score" ? thScore : undefined;
    if (!c.sort)
      return (
        <th key={c.key} scope="col" className={c.num ? "n" : undefined}>
          {c.label}
        </th>
      );
    return (
      <th
        key={c.key}
        ref={ref}
        scope="col"
        className={cx(c.num && "n", on && s.sorted)}
        data-col={c.key}
        aria-sort={on ? (sort.dir === 1 ? "ascending" : "descending") : "none"}
      >
        <button type="button" onClick={() => onSort(c.key)}>
          {c.label}
          <SortArrow on={on} asc={on && sort.dir === 1} />
        </button>
      </th>
    );
  });

  const areaStyle = {
    "--sbh": `${edge.sbh}px`,
    ...(edge.scw != null ? { "--scw": `${edge.scw}px` } : {}),
  } as React.CSSProperties;

  return (
    <section id="runs-section" className={s.runsSection} aria-labelledby="runs-heading">
      <div className={s.tool}>
        <h2 id="runs-heading">
          All runs{" "}
          <span className="dim" id="run-count">
            {needle ? `· ${shown.length} of ${runs.length}` : `· ${runs.length}`}
          </span>
        </h2>
        {nArchive > 0 && (
          <ViewSwitch view={view} nCurrent={nCurrent} nArchive={nArchive} onChange={onView} />
        )}
        <input
          id="filter"
          className="input"
          type="search"
          placeholder="Filter runs"
          aria-label="Filter runs"
          autoComplete="off"
          value={filterText}
          onChange={(e) => setFilterText(e.target.value)}
        />
        <button
          id="compare"
          className="btn"
          type="button"
          title={`Compare the ticked runs, or every scored ${view === "archive" ? "archived " : ""}run when none is ticked`}
          onClick={() => {
            const picked = [...selected];
            navigate(
              picked.length
                ? `#/compare?runs=${picked.map(encodeURIComponent).join(",")}`
                : hashWithView("#/compare", view),
            );
          }}
        >
          {selected.size ? `Compare ${selected.size}` : "Compare"}
        </button>
        <span id="del-box" className={s.delBox}>
          {deleteBox}
        </span>
        <Legend />
      </div>
      {view === "archive" && (
        <p id="archive-note" className={s.archiveNote}>
          {ARCHIVE_NOTE}
        </p>
      )}
      <div
        ref={areaRef}
        className={cx(
          s.tableArea,
          edge.more && s.more,
          edge.pin && s.pin,
          edge.away && s.away,
          edge.stuck && s.stuck,
        )}
        style={areaStyle}
      >
        <div ref={wrapRef} className={s.tableWrap} onScroll={paintMore} onFocus={onFocus}>
          <table
            className={cx("data", s.runsTable, fit.compact && s.tight)}
            aria-labelledby="runs-heading"
          >
            <colgroup>
              {fit.widths.map((w, i) => (
                <col key={i} style={{ width: `${w}px` }} />
              ))}
            </colgroup>
            <thead>
              <tr>{head}</tr>
            </thead>
            <tbody>{rows}</tbody>
          </table>
          <p id="no-match" className={s.emptyNote} hidden={shown.length > 0}>
            {runs.length === 0
              ? `No current runs yet. The archive holds ${nArchive}.`
              : "No runs match this filter."}
          </p>
        </div>
      </div>
      <Foot />
    </section>
  );
}

const Legend = memo(function Legend() {
  return (
    <div className={s.lg} role="group" aria-label="Legend">
      <span>
        <svg width="14" height="10" aria-hidden="true">
          <path d="M1,8C5,1 9,1 13,8" fill="none" stroke="var(--ink)" strokeOpacity=".4" />
          <path d="M1,8C4,3 9,2 13,8" fill="none" stroke="var(--ink)" strokeOpacity=".4" />
        </svg>
        test-flight paths
      </span>
      <span>
        <svg width="8" height="12" aria-hidden="true">
          <path d="M4,0v12" stroke="var(--ink)" strokeWidth="2" />
        </svg>
        held-out seed landing
      </span>
      <span>
        <svg width="8" height="12" aria-hidden="true">
          <path d="M4,0v12" stroke="var(--break)" strokeWidth="2" />
        </svg>
        break
      </span>
      <span>
        <svg width="12" height="14" aria-hidden="true">
          <path d="M6,0V14" stroke="var(--ink)" />
          <path d="M6,9L0,0h12z" fill="var(--ink)" />
        </svg>
        primary score (mean of 20)
      </span>
      <span>
        <svg width="8" height="10" aria-hidden="true">
          <path d="M4,0v10" stroke="var(--ink-3)" strokeDasharray="2 2" />
        </svg>
        classic_balsa {REF_M.toFixed(2)} m
      </span>
    </div>
  );
});

const Foot = memo(function Foot() {
  return (
    <div className={s.foot}>
      <span>{SCORE_NOTE}</span>
      <span className={s.keyline}>
        <span className={s.sep}>Statuses: </span>
        {STATUS_KEY.map(([k, w], i, a) => (
          <span className={s.skU} key={k}>
            <span
              className={s.sk}
              dangerouslySetInnerHTML={{ __html: `${statusMark(k)}${esc(w)}` }}
            />
            {i < a.length - 1 && <span className={s.sep}> · </span>}
          </span>
        ))}
      </span>
    </div>
  );
});
