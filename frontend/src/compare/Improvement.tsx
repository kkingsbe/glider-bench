import * as Plot from "@observablehq/plot";
import { useCallback, useRef } from "react";
import { useNavigate } from "react-router";
import { fmtMetres } from "../lib/format";
import { useDim } from "./highlight";
import { modelLabel } from "./labels";
import { catVar } from "./palette";
import { panelTitle, referenceLabel } from "./panels";
import { spreadLabels } from "./runs";
import type { Group } from "./types";
import { tagClass, usePlot, useWidth, type PlotTag } from "./usePlot";
import { plotStyle, refMarks } from "./plotCommon";
import s from "./Charts.module.css";

const HEIGHT = 300;

export function ImprovementPanel({
  group,
  yMax,
  flightsMax,
}: {
  group: Group;
  yMax: number;
  flightsMax: number;
}) {
  const host = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const width = useWidth(box);
  const navigate = useNavigate();
  useDim(box);

  const build = useCallback(
    (w: number) => {
      const tags: PlotTag[] = [];
      const marks: Plot.Markish[] = [...refMarks(group, "x0")];
      const add = (mark: Plot.Markish, tag: PlotTag) => {
        marks.push(mark);
        tags.push(tag);
      };
      const names = new Map(group.models.map((m) => [m.id, m]));
      for (const run of group.runs) {
        const model = names.get(run.model_group);
        if (!model || run.efficiency.length === 0) continue;
        add(
          Plot.line(run.efficiency, {
            x: "flights",
            y: "score_m",
            stroke: catVar(model.color_index),
            strokeOpacity: 0.5,
            strokeWidth: 1.25,
            className: tagClass(tags.length),
          }),
          { run: run.run_id, mg: model.id, open: true },
        );
      }
      // A model group with no mean (fewer than 2 curves) is labelled at the end of its run line instead.
      const means = group.models
        .map((m) => {
          const pts =
            m.efficiency_mean && m.efficiency_mean.length > 0
              ? m.efficiency_mean
              : group.runs.find((r) => r.model_group === m.id && r.efficiency.length > 0)
                  ?.efficiency;
          return pts ? { m, pts, bold: m.efficiency_mean !== null } : null;
        })
        .filter((d): d is NonNullable<typeof d> => d !== null);
      const lastY = means.map((d) => d.pts[d.pts.length - 1]!.score_m);
      // ~26 px of label per two lines, converted to metres on this plot's scale.
      const gap = (30 / (HEIGHT - 60)) * yMax;
      const placed = spreadLabels(lastY, gap, 0, yMax);
      means.forEach(({ m, pts, bold }, i) => {
        const color = catVar(m.color_index);
        const label = modelLabel(m);
        const end = pts[pts.length - 1]!;
        if (bold) {
          add(
            Plot.line(pts, {
              x: "flights",
              y: "score_m",
              stroke: color,
              strokeWidth: 3,
              className: tagClass(tags.length),
            }),
            { mg: m.id },
          );
          add(
            Plot.dot(pts, {
              x: "flights",
              y: "score_m",
              fill: color,
              stroke: "var(--plate)",
              strokeWidth: 1,
              r: 3.5,
              className: tagClass(tags.length),
            }),
            { mg: m.id },
          );
        }
        add(
          Plot.text(
            [
              {
                x: end.flights,
                y: placed[i]!,
                t: label.variant ? `${label.name}\n${label.variant}` : label.name,
              },
            ],
            {
              x: "x",
              y: "y",
              text: "t",
              dx: 9,
              textAnchor: "start",
              fill: "var(--ink)",
              fontSize: 11,
              className: tagClass(tags.length),
            },
          ),
          { mg: m.id },
        );
      });
      return {
        options: {
          ...plotStyle,
          height: HEIGHT,
          marginLeft: 44,
          marginRight: Math.min(150, Math.max(90, w * 0.28)),
          marginTop: 22,
          marginBottom: 40,
          x: {
            domain: [0, flightsMax],
            ticks: group.checkpoints,
            label: "Test flights used (0 = the starter)",
            labelAnchor: "center",
          },
          y: { domain: [0, yMax], label: "Held-out score, m", grid: true },
          marks,
        } satisfies Plot.PlotOptions,
        tags,
        label: `Held-out score against test flights used, ${panelTitle(group)}: one faint line per run and one bold line per model group`,
      };
    },
    [group, yMax, flightsMax],
  );
  usePlot(host, width, build);

  const hasCurves =
    group.models.some((m) => m.efficiency_mean) || group.runs.some((r) => r.efficiency.length);
  return (
    <div className={s.plotBox} ref={box}>
      {hasCurves ? (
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
        <p className={s.note}>No run here has a per-flight score curve.</p>
      )}
      <p className={s.foot}>
        {group.models.some(
          (m) =>
            m.efficiency_mean === null &&
            group.runs.some((r) => r.model_group === m.id && r.efficiency.length),
        ) && <>Model groups with a single run show only their run line (a mean needs 2 runs). </>}
        Reference{" "}
        {group.reference
          ? `${referenceLabel(group)} ${fmtMetres(group.reference.score_m, 1)} m`
          : "not measured here"}
        .
      </p>
    </div>
  );
}

export function NotApplicable({ group }: { group: Group }) {
  return (
    <div className={s.plotBox}>
      <p className={s.note}>
        Does not apply: {panelTitle(group)} is one-shot, so each run gets one design and no test
        flights to improve with.
      </p>
    </div>
  );
}
