import type { CSSProperties } from "react";
import { fmtUsd } from "../lib/format";
import { GliderOutline } from "./GliderOutline";
import { figure, isDrawn, rowScale, type Gliders } from "./outline";
import { metres, type TableColumn, type TableRow } from "./table";
import type { CellRun, Glider } from "./types";
import { fmtMillions, fmtTime } from "./units";
import s from "./OpenRow.module.css";

/** What a run used, a line each. */
function facts(r: CellRun): string[] {
  const used = [
    r.wall_s !== null && fmtTime(r.wall_s),
    r.tokens !== null && `${fmtMillions(r.tokens)} tokens`,
  ];
  return [
    used.filter(Boolean).join(", "),
    r.flight_budget ? `${r.flights_used ?? "?"} of ${r.flight_budget} flights` : "",
    r.usd !== null ? fmtUsd(r.usd) : "",
    r.submission_kind === "recovered" || r.submission_kind === "none"
      ? "Not submitted, scored the design it left"
      : "",
  ].filter(Boolean);
}

function Run({ run, glider, px }: { run: CellRun; glider: Glider | undefined; px: number }) {
  return (
    <li className={s.run}>
      <GliderOutline glider={glider} px={px} />
      <b className={run.valid ? undefined : s.bad}>
        {run.valid ? `${metres(run.score_m)} m` : "No valid design"}
      </b>
      {facts(run).map((f) => (
        <span key={f}>{f}</span>
      ))}
      <a
        href={`#/run/${encodeURIComponent(run.run_id)}`}
        title={run.run_id}
        aria-label={`Open run ${run.run_id}`}
      >
        Open run
      </a>
    </li>
  );
}

interface Props {
  row: TableRow;
  columns: readonly TableColumn[];
  /** The indexes of the classes to show. */
  show: readonly number[];
  gliders: Gliders;
}

/** Every run of one setup, best first under its class, with all gliders on one scale. */
export function OpenRow({ row, columns, show, gliders }: Props) {
  const groups = show.flatMap((i) => {
    const cell = row.cells[i];
    return cell ? [{ column: columns[i]!, runs: cell.runs }] : [];
  });
  const ids = groups.flatMap((g) => g.runs.map((r) => r.run_id));
  const px = rowScale(ids, gliders);
  const drawn = ids.map((id) => gliders[id]).filter(isDrawn);
  const tall = Math.max(0, ...drawn.map((g) => figure(g, px).height));
  return (
    <div className={s.sheet} style={{ "--tall": `${tall}px` } as CSSProperties}>
      <div className={s.about}>
        <b>{row.model}</b>
        {(row.settings.length ? row.settings : ["Default settings"]).map((line) => (
          <div key={line}>{line}</div>
        ))}
      </div>
      <div className={s.groups}>
        {groups.length === 0 && "No runs here."}
        {groups.map(({ column, runs }) => (
          <section key={column.classId} className={s.group}>
            <h2>{column.label}</h2>
            <ul className={s.runs}>
              {runs.map((r) => (
                <Run key={r.run_id} run={r} glider={gliders[r.run_id]} px={px} />
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
