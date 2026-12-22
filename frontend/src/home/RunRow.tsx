import { memo, useMemo, type ChangeEvent, type MouseEvent, type ReactNode } from "react";
import {
  costView,
  fmtDuration,
  fmtMetres,
  fmtPercent,
  fmtUpdated,
  modeLabel,
  modelName,
} from "../lib/format";
import { classToShow } from "../lib/classes";
import { LIVE_STATUSES, STATUS_LABEL, statusMark } from "../lib/status";
import { COL, COLUMNS } from "./columns";
import { elapsedFor } from "./elapsed";
import { useTick } from "./hooks";
import type { CacheEntry } from "./paths";
import { PlotSvg } from "../lib/PlotSvg";
import { emptyPlot, rowLabel, rowPlot } from "./signature";
import { plotStyles, rowPlotClass } from "./styles";
import type { Run } from "./types";
import s from "./RunsTable.module.css";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

/** " · Chuck" after the version, for a class other than Open. */
const classPart = (id: string | null | undefined): string => {
  const c = classToShow(id);
  return c ? ` · ${c}` : "";
};

const dash = <span className="dim">—</span>;

/** A live run's elapsed time, ticking every second without re-rendering its row. */
function LiveElapsed({ run }: { run: Run }) {
  useTick(1000);
  return <span data-tick={run.started_at || ""}>{fmtDuration(elapsedFor(run))}</span>;
}

/** "Updated" is relative to now ("now", "12 min"): it moves between polls, not only when the row's data does. */
function Updated({ at }: { at: number | null }) {
  useTick(3000);
  return <>{fmtUpdated(at)}</>;
}

const firstLine = (t: string | null | undefined): string =>
  t ? (String(t).split("\n").filter(Boolean).pop() ?? "") : "";

/** Break opportunities after path and identifier separators, so a long path fills the line before it wraps; the text is unchanged. */
function softBreaks(text: string): ReactNode[] {
  const chunks = text.split(/(?<=[\\/.:_=,-])/);
  return chunks.flatMap((c, i) => (i < chunks.length - 1 ? [c, <wbr key={i} />] : [c]));
}

interface SigProps {
  run: Run;
  entry: CacheEntry | undefined;
  width: number;
}

/** The signature cell: this run's flights and held-out landings on the shared 0-50 m rule. */
const SigCell = memo(function SigCell({ run, entry, width }: SigProps) {
  const queued = run.status === "queued";
  const failedEmpty = run.status === "failed" && !run.flights_used;
  const live = LIVE_STATUSES.has(run.status);
  const data = entry?.data ?? null;
  const failed = !!entry?.failed;
  const options = useMemo(
    () =>
      failedEmpty || queued ? emptyPlot(width, plotStyles) : rowPlot(width, data, live, plotStyles),
    [failedEmpty, queued, width, data, live],
  );
  if (failedEmpty)
    return (
      <div className={s.sigFail} style={{ width }}>
        <PlotSvg className={s.fieldOnly} options={options} />
        <span className={cx(s.err, "mono")} title={run.error || ""}>
          <span className={s.knock}>
            {softBreaks(`No flights · ${firstLine(run.error) || "failed before the first flight"}`)}
          </span>
        </span>
      </div>
    );
  if (queued)
    return (
      <div className={s.sigEmpty} role="img" aria-label="Not started" style={{ width }}>
        <PlotSvg options={options} />
      </div>
    );
  return <PlotSvg className={rowPlotClass} options={options} label={rowLabel(data, failed)} />;
});

export interface RowProps {
  run: Run;
  entry: CacheEntry | undefined;
  selected: boolean;
  fresh: boolean;
  /** First in the queue: "Queued · next". */
  next: boolean;
  /** Width of the signature plot, px. */
  plotW: number;
  onToggle: (id: string, checked: boolean) => void;
  onOpen: (id: string) => void;
  /** Registers the row with the lazy path loader; returns the cleanup. */
  observe: (el: HTMLTableRowElement) => () => void;
}

export const RunRow = memo(function RunRow({
  run: r,
  entry,
  selected,
  fresh,
  next,
  plotW,
  onToggle,
  onOpen,
  observe,
}: RowProps) {
  const live = LIVE_STATUSES.has(r.status);
  const queued = r.status === "queued";
  const hasScore = r.primary_score_m != null;
  const noscore = !queued && !live && !hasScore;
  const cost = useMemo(() => costView(r.cost), [r.cost]);
  const id = encodeURIComponent(r.run_id);
  const click = (e: MouseEvent<HTMLTableRowElement>) => {
    if ((e.target as Element).closest("input, a, button, label")) return;
    onOpen(r.run_id);
  };
  const td = (key: keyof typeof COL, children: ReactNode) => {
    const col = COLUMNS[COL[key]]!;
    return (
      <td data-k={key} className={cx(col.num && "n", key === "score" && s.sc)}>
        {children}
      </td>
    );
  };
  return (
    <tr
      ref={observe}
      data-id={r.run_id}
      className={cx(
        live && "live",
        live && s.rowLive,
        fresh && s.fresh,
        queued && s.queued,
        noscore && s.noscore,
      )}
      onClick={click}
    >
      <td data-k="pick">
        <label className={s.hit}>
          <input
            type="checkbox"
            aria-label={`Select ${r.run_id}`}
            checked={selected}
            onChange={(e: ChangeEvent<HTMLInputElement>) => onToggle(r.run_id, e.target.checked)}
          />
        </label>
      </td>
      {td(
        "run",
        <a className={cx("mono", s.rid)} href={`#/run/${id}`} title={r.run_id}>
          {r.run_id}
        </a>,
      )}
      {td(
        "model",
        <span className={s.m2} title={r.model || "Auto-detect the loaded model"}>
          {r.model ? modelName(r.model) : "Auto-detect"}
          <small>{`v${r.design_version === 2 ? 2 : 1}${classPart(r.construction_class)} · ${modeLabel(r.mode)}${r.starting_design === "blank" ? " · blank-slate" : ""}`}</small>
        </span>,
      )}
      {td(
        "status",
        <span
          className={`status ${r.status}`}
          dangerouslySetInnerHTML={{ __html: statusInner(r.status, next ? " · next" : "") }}
        />,
      )}
      {td("flights", `${r.flights_used}/${r.flight_budget}`)}
      {td("turns", queued ? dash : String(r.turn))}
      <td data-k="sig">
        <SigCell run={r} entry={entry} width={plotW} />
      </td>
      {td("score", hasScore ? fmtMetres(r.primary_score_m) : dash)}
      {td("median", hasScore ? fmtMetres(r.median_distance_m) : dash)}
      {td("breaks", hasScore ? fmtPercent(r.structural_failure_rate) : dash)}
      {td(
        "elapsed",
        live ? <LiveElapsed run={r} /> : queued || !r.elapsed_s ? dash : fmtDuration(r.elapsed_s),
      )}
      {td(
        "cost",
        queued ? (
          dash
        ) : (
          <span className={cost.known ? "" : "dim"} title={cost.title}>
            {cost.text}
          </span>
        ),
      )}
      {td("updated", <Updated at={r.updated_at} />)}
    </tr>
  );
});

/** Mark and word; `status` comes from the server, so the word is escaped. */
function statusInner(status: string, extra: string): string {
  const label = (STATUS_LABEL[status] ?? status).replace(
    /[&<>"']/g,
    (c) => `&#${c.charCodeAt(0)};`,
  );
  return `${statusMark(status)}${label}${extra}`;
}
