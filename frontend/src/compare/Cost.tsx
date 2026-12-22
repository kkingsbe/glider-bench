import * as Plot from "@observablehq/plot";
import { useCallback, useRef } from "react";
import { useNavigate } from "react-router";
import { fmtMetres } from "../lib/format";
import { useDim } from "./highlight";
import { modelLabel } from "./labels";
import { panelTitle } from "./panels";
import { lackReason, measureDef, runsLacking } from "./measures";
import { catVar } from "./palette";
import { paretoSteps, type CostPoint } from "./pareto";
import { spreadLabels, runHref } from "./runs";
import type { Group, MeasureKey } from "./types";
import { tagClass, usePlot, useWidth, type PlotTag } from "./usePlot";
import { logTicks } from "./scale";
import { plotStyle, refMarks } from "./plotCommon";
import s from "./Charts.module.css";

const HEIGHT = 320;

export function CostPanel({
  group,
  measure,
  domain,
  yMax,
}: {
  group: Group;
  measure: MeasureKey;
  domain: [number, number] | null;
  yMax: number;
}) {
  const host = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const width = useWidth(box);
  const navigate = useNavigate();
  useDim(box);
  const def = measureDef(measure);
  const lacking = runsLacking(group, measure);
  const placeable = group.runs.length - lacking.length;

  const build = useCallback(
    (w: number) => {
      if (!domain || placeable === 0) return null;
      const tags: PlotTag[] = [];
      const marks: Plot.Markish[] = [...refMarks(group, "xEnd")];
      const add = (mark: Plot.Markish, tag: PlotTag) => {
        marks.push(mark);
        tags.push(tag);
      };
      const models = new Map(group.models.map((m) => [m.id, m]));
      const pts: (CostPoint & { color: string; mg: string })[] = [];
      for (const run of group.runs) {
        const cost = def.run(run);
        const model = models.get(run.model_group);
        if (cost == null || !model) continue;
        pts.push({
          id: run.run_id,
          cost,
          score: run.score_m,
          color: catVar(model.color_index),
          mg: model.id,
        });
      }
      const steps = paretoSteps(pts, group.pareto[measure], domain[1]);
      if (steps.length > 0) {
        marks.push(
          Plot.line(steps, {
            x: "cost",
            y: "score",
            curve: "step-after",
            stroke: "var(--ink-2)",
            strokeWidth: 1.25,
          }),
        );
      }
      for (const p of pts) {
        add(
          Plot.dot([p], {
            x: "cost",
            y: "score",
            r: 4.5,
            fill: p.color,
            stroke: "var(--plate)",
            strokeWidth: 1.5,
            className: tagClass(tags.length),
          }),
          { run: p.id, mg: p.mg, open: true },
        );
      }
      const means = group.models
        .map((m) => ({ m, x: def.mean(m), y: m.score.mean }))
        .filter(
          (d): d is { m: (typeof group.models)[number]; x: number; y: number } =>
            d.x != null && d.y != null,
        );
      const gap = (28 / (HEIGHT - 70)) * yMax;
      const ys = spreadLabels(
        means.map((d) => d.y),
        gap,
        0,
        yMax,
      );
      means.forEach((d, i) => {
        const color = catVar(d.m.color_index);
        const label = modelLabel(d.m);
        add(
          Plot.dot([d], {
            x: "x",
            y: "y",
            r: 7.5,
            fill: "var(--plate)",
            fillOpacity: 0.9,
            stroke: color,
            strokeWidth: 2.25,
            className: tagClass(tags.length),
          }),
          { mg: d.m.id },
        );
        add(
          Plot.text(
            [
              {
                x: d.x,
                y: ys[i]!,
                t: label.variant ? `${label.name}\n${label.variant}` : label.name,
              },
            ],
            {
              x: "x",
              y: "y",
              text: "t",
              dx: 12,
              textAnchor: "start",
              fill: "var(--ink)",
              fontSize: 11,
              className: tagClass(tags.length),
            },
          ),
          { mg: d.m.id },
        );
      });
      return {
        options: {
          ...plotStyle,
          height: HEIGHT,
          marginLeft: 44,
          marginRight: Math.min(120, w * 0.2),
          marginTop: 22,
          marginBottom: 44,
          x: {
            type: "log",
            domain,
            label: def.axis,
            ticks: logTicks(domain[0], domain[1]),
            tickFormat: (v: number) => def.format(v),
            labelAnchor: "center",
            grid: true,
          },
          y: { domain: [0, yMax], label: "Held-out score, m", grid: true },
          marks,
        } satisfies Plot.PlotOptions,
        tags,
        label: `Held-out score against ${def.axis.toLowerCase()}, ${panelTitle(group)}. Dots are runs, rings are model-group means, the step line is the cost-score frontier.`,
      };
    },
    [group, measure, domain, yMax, def, placeable],
  );
  usePlot(host, width, build);

  return (
    <div className={s.costRow}>
      <div className={s.plotBox} ref={box}>
        {placeable > 0 && domain ? (
          <div
            ref={host}
            className={s.host}
            style={{ height: HEIGHT }}
            onClick={(e) => {
              const run = (
                e.target instanceof Element ? e.target.closest<SVGElement>("[data-open]") : null
              )?.dataset.run;
              if (run) void navigate(`/run/${encodeURIComponent(run)}`);
            }}
          />
        ) : (
          <p className={s.note}>
            No run in this group has a {def.label.toLowerCase()} figure, so none can be placed.
          </p>
        )}
      </div>
      {lacking.length > 0 && (
        <aside className={s.lacking} aria-label="Runs not on this axis">
          <h4>Not on this axis</h4>
          {[...new Set(lacking.map((r) => lackReason(r, measure)))].map((why) => (
            <div key={why} className={s.lackGroup}>
              <p className={s.lackWhy}>{why}</p>
              <ul>
                {lacking
                  .filter((r) => lackReason(r, measure) === why)
                  .map((r) => (
                    <li key={r.run_id} data-run={r.run_id} data-mg={r.model_group}>
                      <a href={runHref(r.run_id)}>{r.run_id}</a>
                      <span className={s.lackWhy}>{fmtMetres(r.score_m, 1)} m</span>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </aside>
      )}
    </div>
  );
}
