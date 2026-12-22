import { useRef } from "react";
import { fmtMetres } from "../lib/format";
import { useDim } from "./highlight";
import { modelLabel, runSummary } from "./labels";
import { catVar } from "./palette";
import { panelTitle, referenceLabel } from "./panels";
import { metres } from "./format";
import { metreTicks } from "./scale";
import { modelRows, runHref } from "./runs";
import { ModelTable } from "./ModelTable";
import { ModelTag, RunId } from "./parts";
import type { CompareRun, Group, ModelGroup } from "./types";
import s from "./Farthest.module.css";

const pc = (m: number, max: number) =>
  `${((Math.min(Math.max(m, 0), max) / max) * 100).toFixed(3)}%`;

function Grid({ max }: { max: number }) {
  return (
    <>
      {metreTicks(max)
        .filter((m) => m > 0 && m < max)
        .map((m) => (
          <line key={m} className={s.grid} x1={pc(m, max)} x2={pc(m, max)} y1="0" y2="100%" />
        ))}
    </>
  );
}

function Lines({ group, max }: { group: Group; max: number }) {
  return (
    <>
      {group.starter && (
        <line
          className={s.starter}
          x1={pc(group.starter.score_m, max)}
          x2={pc(group.starter.score_m, max)}
          y1="0"
          y2="100%"
        />
      )}
      {group.reference && (
        <line
          className={s.ref}
          x1={pc(group.reference.score_m, max)}
          x2={pc(group.reference.score_m, max)}
          y1="0"
          y2="100%"
        />
      )}
    </>
  );
}

/** The 0 to max m ruler above a panel, with the reference and starter lines named. */
function Ruler({ group, max }: { group: Group; max: number }) {
  const ref = group.reference;
  const st = group.starter;
  // The left-hand line's label ends at its line, the right-hand one starts at its line.
  const refLeft = ref && st ? ref.score_m < st.score_m : false;
  return (
    <svg className={s.ruler} height="34" aria-hidden="true">
      {st && (
        <text
          className={s.rlabel}
          x={pc(st.score_m, max)}
          y="9"
          textAnchor={refLeft ? "start" : "end"}
          dx={refLeft ? 5 : -5}
        >
          starter {fmtMetres(st.score_m, 1)} m
        </text>
      )}
      {ref && (
        <text
          className={s.rlabel}
          x={pc(ref.score_m, max)}
          y="9"
          textAnchor={refLeft ? "end" : "start"}
          dx={refLeft ? -5 : 5}
        >
          {referenceLabel(group)} {fmtMetres(ref.score_m, 1)} m
        </text>
      )}
      {metreTicks(max).map((m) => (
        <g key={m}>
          <line className={s.rtick} x1={pc(m, max)} x2={pc(m, max)} y1="29" y2="34" />
          <text
            className={s.rnum}
            x={pc(m, max)}
            y="24"
            textAnchor={m === 0 ? "start" : m === max ? "end" : "middle"}
          >
            {m === max ? `${m} m` : m}
          </text>
        </g>
      ))}
    </svg>
  );
}

const ROW = 24;
const TICK = 14;

function RunPlot({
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
  const color = catVar(model.color_index);
  const x = pc(run.score_m, max);
  const explicit = run.submission_kind === "explicit";
  return (
    <svg className={s.plot} height={ROW} aria-hidden="true">
      <Grid max={max} />
      <Lines group={group} max={max} />
      <line className={s.ground} x1="0" x2="100%" y1={ROW - 0.5} y2={ROW - 0.5} />
      {run.valid &&
        (run.seed_scores_m ?? []).map((v, i) => (
          <line
            key={i}
            className={run.seed_breaks?.[i] ? s.tickBreak : s.tick}
            x1={pc(v, max)}
            x2={pc(v, max)}
            y1={ROW - TICK}
            y2={ROW - 1}
          />
        ))}
      {run.valid ? (
        <>
          <line className={s.stem} x1={x} x2={x} y1="0" y2={ROW} style={{ stroke: color }} />
          <svg x={x} y="0" overflow="visible">
            <path
              d="M-5.5,0 h11 l-5.5,9 z"
              style={
                explicit ? { fill: color, stroke: color } : { fill: "var(--plate)", stroke: color }
              }
              className={s.mark}
            />
          </svg>
        </>
      ) : (
        <svg x="0" y="0" overflow="visible">
          <path className={s.invalid} d="M1.5,4 l9,9 M10.5,4 l-9,9" />
        </svg>
      )}
    </svg>
  );
}

function RunRow({
  run,
  model,
  group,
  max,
  role,
}: {
  run: CompareRun;
  model: ModelGroup;
  group: Group;
  max: number;
  role: "A" | "B" | null;
}) {
  const tag = !run.valid
    ? "invalid"
    : run.submission_kind === "recovered"
      ? "recovered"
      : run.submission_kind === "none" || run.submission_kind === "unknown"
        ? "no submit"
        : null;
  return (
    <a
      className={s.row}
      href={runHref(run.run_id)}
      data-run={run.run_id}
      data-mg={model.id}
      aria-label={runSummary(run, model)}
      title={runSummary(run, model)}
    >
      <span className={s.rid}>
        {role && <span className={s.role}>{role}</span>}
        <span className={s.ridText}>
          <RunId id={run.run_id} />
        </span>
        {tag && <span className={run.valid ? s.flag : s.flagBad}>{tag}</span>}
      </span>
      <RunPlot run={run} model={model} group={group} max={max} />
      <span className={s.val}>{fmtMetres(run.score_m, 1)}</span>
    </a>
  );
}

function ModelHead({ model, group, max }: { model: ModelGroup; group: Group; max: number }) {
  const color = catVar(model.color_index);
  const { mean, ci95_low: lo, ci95_high: hi } = model.score;
  return (
    <div
      className={s.head}
      data-mg={model.id}
      tabIndex={0}
      aria-label={`${modelLabel(model).full}, ${model.score.n} runs, mean ${metres(mean, 1)}`}
    >
      <span className={s.headLabel}>
        <ModelTag model={model} count={model.score.n} />
      </span>
      <svg className={s.plot} height="26" aria-hidden="true">
        <Grid max={max} />
        <Lines group={group} max={max} />
        {mean != null && lo != null && hi != null && (
          <g style={{ stroke: color }} className={s.ci}>
            <line x1={pc(lo, max)} x2={pc(hi, max)} y1="13" y2="13" />
            <line x1={pc(lo, max)} x2={pc(lo, max)} y1="8" y2="18" />
            <line x1={pc(hi, max)} x2={pc(hi, max)} y1="8" y2="18" />
          </g>
        )}
        {mean != null && (
          <svg x={pc(mean, max)} y="0" overflow="visible">
            <path d="M0,4 l6,9 l-6,9 l-6,-9 z" style={{ fill: color }} className={s.diamond} />
          </svg>
        )}
      </svg>
      <span className={s.valHead}>{fmtMetres(mean, 1)}</span>
    </div>
  );
}

export function FarthestPanel({
  group,
  max,
  roles,
}: {
  group: Group;
  max: number;
  roles: Map<string, "A" | "B">;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useDim(ref);
  const rows = modelRows(group);
  return (
    <div className={s.panel} ref={ref}>
      <div
        className={s.chart}
        role="group"
        aria-label={`Held-out landings per run, ${panelTitle(group)}`}
      >
        <div className={s.axis}>
          <span className={s.axisLab}>model group, run</span>
          <Ruler group={group} max={max} />
          <span className={s.valHead}>score</span>
        </div>
        {rows.map(({ model, runs }) => (
          <div key={model.id} className={s.block}>
            <ModelHead model={model} group={group} max={max} />
            {runs.map((run) => (
              <RunRow
                key={run.run_id}
                run={run}
                model={model}
                group={group}
                max={max}
                role={roles.get(run.run_id) ?? null}
              />
            ))}
          </div>
        ))}
      </div>
      <ModelTable group={group} />
    </div>
  );
}

export function Legend() {
  return (
    <ul className={s.legend} aria-label="How to read the landings">
      <li>
        <svg width="8" height="14" aria-hidden="true">
          <line x1="4" x2="4" y1="0" y2="14" className={s.tick} />
        </svg>
        a held-out landing
      </li>
      <li>
        <svg width="8" height="14" aria-hidden="true">
          <line x1="4" x2="4" y1="0" y2="14" className={s.tickBreak} />
        </svg>
        a break
      </li>
      <li>
        <svg width="14" height="14" aria-hidden="true">
          <path
            d="M1,1 h12 l-6,10 z"
            className={s.mark}
            style={{ fill: "var(--ink)", stroke: "var(--ink)" }}
          />
        </svg>
        run score (mean of its landings)
      </li>
      <li>
        <svg width="14" height="14" aria-hidden="true">
          <path
            d="M1,1 h12 l-6,10 z"
            className={s.mark}
            style={{ fill: "var(--plate)", stroke: "var(--ink)" }}
          />
        </svg>
        outlined: submission recovered by the harness
      </li>
      <li>
        <svg width="14" height="14" aria-hidden="true">
          <path d="M2,2 l9,9 M11,2 l-9,9" className={s.invalid} />
        </svg>
        invalid design, scored 0
      </li>
      <li>
        <svg width="14" height="14" aria-hidden="true">
          <path d="M7,1 l6,6 l-6,6 l-6,-6 z" style={{ fill: "var(--ink)" }} />
        </svg>
        model-group mean, bar = 95% interval (3+ runs)
      </li>
    </ul>
  );
}
