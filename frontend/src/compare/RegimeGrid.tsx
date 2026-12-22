import { useRef, type KeyboardEvent } from "react";
import { useNavigate } from "react-router";
import { fmtMetres } from "../lib/format";
import { useDim } from "./highlight";
import { modelLabel } from "./labels";
import { catVar } from "./palette";
import { modelRows, runHref } from "./runs";
import { ModelTag, RunId } from "./parts";
import { metreTicks } from "./scale";
import type { CompareRun, Group, ModelGroup, RegimeStat } from "./types";
import s from "./RegimeGrid.module.css";
import { panelTitle } from "./panels";

const regimeName = (r: string) => r.replace(/_/g, " ");

function Cell({
  stat,
  color,
  max,
  group,
}: {
  stat: RegimeStat | undefined;
  color: string;
  max: number;
  group: Group;
}) {
  if (!stat || stat.mean_distance_m == null) return <td className={s.empty}>—</td>;
  const x = `${(Math.min(stat.mean_distance_m, max) / max) * 100}%`;
  const fail = stat.failure_rate ?? 0;
  const ref = group.reference ? `${(group.reference.score_m / max) * 100}%` : null;
  return (
    <td
      title={`${fmtMetres(stat.mean_distance_m, 1)} m mean over ${stat.count} seeds, ${Math.round(fail * 100)}% broke`}
    >
      <span className={s.cell}>
        <span className={s.line}>
          <span className={s.num}>{fmtMetres(stat.mean_distance_m, 1)}</span>
          {fail > 0 && <span className={s.fail}>✕ {Math.round(fail * 100)}%</span>}
        </span>
        <svg className={s.bar} height="10" aria-hidden="true">
          {metreTicks(max)
            .filter((m) => m > 0 && m < max)
            .map((m) => (
              <line
                key={m}
                className={s.grid}
                x1={`${(m / max) * 100}%`}
                x2={`${(m / max) * 100}%`}
                y1="0"
                y2="10"
              />
            ))}
          {ref && <line className={s.ref} x1={ref} x2={ref} y1="0" y2="10" />}
          <line className={s.ground} x1="0" x2="100%" y1="9.5" y2="9.5" />
          <line className={s.stalk} x1="0" x2={x} y1="5" y2="5" style={{ stroke: color }} />
          <svg x={x} y="5" overflow="visible">
            <circle r="3.5" cx="0" cy="0" style={{ fill: color }} className={s.dot} />
          </svg>
        </svg>
      </span>
    </td>
  );
}

function RunRowGrid({
  run,
  model,
  group,
  max,
}: {
  run: CompareRun;
  model: ModelGroup;
  group: Group;
  max: number;
}) {
  const navigate = useNavigate();
  const go = () => void navigate(`/run/${encodeURIComponent(run.run_id)}`);
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "Enter" && e.target === e.currentTarget) go();
  };
  return (
    <tr
      className={s.runRow}
      data-run={run.run_id}
      data-mg={model.id}
      tabIndex={0}
      onClick={go}
      onKeyDown={onKey}
      aria-label={`${run.run_id}: open run`}
    >
      <th scope="row" className={s.rowHead}>
        <a href={runHref(run.run_id)} tabIndex={-1} onClick={(e) => e.stopPropagation()}>
          <RunId id={run.run_id} />
        </a>
        {!run.valid && <span className={s.bad}>invalid</span>}
      </th>
      {group.regimes.map((r) => (
        <Cell
          key={r}
          stat={run.valid ? run.regimes[r] : undefined}
          color={catVar(model.color_index)}
          max={max}
          group={group}
        />
      ))}
    </tr>
  );
}

/** Rows are runs under their model group, columns are wind regimes, every cell on the shared metre scale. */
export function RegimePanel({ group, max }: { group: Group; max: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useDim(ref);
  return (
    <div className={s.panel} ref={ref}>
      <table className={s.table}>
        <caption className={s.cap}>
          Mean landing distance and break rate per wind regime, {panelTitle(group)}
        </caption>
        <thead>
          <tr>
            <th scope="col" className={s.corner}>
              run
            </th>
            {group.regimes.map((r) => (
              <th scope="col" key={r}>
                {regimeName(r)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {modelRows(group).map(({ model, runs }) => (
            <RunBlock key={model.id} model={model} runs={runs} group={group} max={max} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RunBlock({
  model,
  runs,
  group,
  max,
}: {
  model: ModelGroup;
  runs: CompareRun[];
  group: Group;
  max: number;
}) {
  return (
    <>
      <tr className={s.mgRow} data-mg={model.id} tabIndex={0} aria-label={modelLabel(model).full}>
        <th scope="rowgroup" colSpan={group.regimes.length + 1}>
          <ModelTag model={model} />
        </th>
      </tr>
      {runs.map((r) => (
        <RunRowGrid key={r.run_id} run={r} model={model} group={group} max={max} />
      ))}
    </>
  );
}
