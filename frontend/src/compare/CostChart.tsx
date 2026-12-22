import { useMemo } from "react";
import { costDots, logAxis, tickText, type Dot } from "./chartData";
import { Axis, Chart, Mark, RefNames } from "./ChartFrame";
import { frameOf, HEIGHT, models, refLines, textWidth, useFonts, type ChartInput } from "./frame";
import { dotSpots, freeSpot, wrapText, type Box } from "./labels";
import { Switch } from "./Switch";
import type { TableColumn } from "./table";
import type { Measure } from "./view";
import s from "./Charts.module.css";

const MEASURES: Record<Measure, { label: string; axis: string; what: string }> = {
  time: { label: "Time", axis: "Time per run", what: "time" },
  tokens: { label: "Tokens", axis: "Tokens per run", what: "tokens" },
  usd: { label: "Cost", axis: "Cost per run", what: "cost" },
};

function layout(
  dots: readonly Dot[],
  column: TableColumn,
  maxM: number,
  measure: Measure,
  width: number,
) {
  const f = frameOf(width, 20, maxM);
  const axis = logAxis(
    dots.map((d) => d.x),
    measure,
  );
  const x = (v: number) =>
    f.x0 + (Math.log(v / axis.lo) / Math.log(axis.hi / axis.lo)) * (f.x1 - f.x0);
  const ticks: number[] = [];
  for (const t of axis.ticks) {
    const far = ticks.length === 0 || x(t) - x(ticks.at(-1)!) >= 56;
    if (far && x(t) <= f.x1 - 14) ticks.push(t);
  }
  const at = dots.map((d) => ({ ...d, cx: x(d.x), cy: f.y(d.y) }));
  const taken: Box[] = at.map(({ cx, cy }) => ({
    x0: cx - 7,
    y0: cy - 7,
    x1: cx + 7,
    y1: cy + 7,
  }));
  const refs = refLines(column, f, taken);
  taken.push(...refs.map((r) => r.spot));
  const marks = at.map((d) => {
    const words = wrapText(d.name, width < 520 ? 120 : 400, textWidth);
    const w = Math.max(...words.map(textWidth));
    const spot = freeSpot(dotSpots(d.cx, d.cy, w, 14 * words.length), taken, {
      ...f,
      x1: width - 2,
      y0: 0,
    });
    taken.push(spot);
    return { ...d, words, spot };
  });
  return { f, x, ticks, marks, refs };
}

interface Props extends ChartInput {
  measure: Measure;
  measures: readonly Measure[];
  onMeasure: (m: Measure) => void;
}

/** What each model's distance took, in time, tokens or money. */
export function CostChart(props: Props) {
  const { rows, sorted, column, maxM, lit, measure, measures, onMeasure } = props;
  const { dots, missing } = useMemo(() => costDots(rows, sorted, measure), [rows, sorted, measure]);
  useFonts();
  const mine = dots.some((d) => d.setup === lit) ? lit : null;
  const { axis, what } = MEASURES[measure];
  const draw = (width: number) => {
    const { f, x, ticks, marks, refs } = layout(dots, column, maxM, measure, width);
    return (
      <>
        <Axis f={f} maxM={maxM} refs={refs} />
        {ticks.map((t) => (
          <g key={t}>
            <line className={s.base} x1={x(t)} x2={x(t)} y1={f.y1} y2={f.y1 + 4} />
            <text className={s.tick} x={x(t)} y={f.y1 + 17} textAnchor="middle">
              {tickText(t, measure)}
            </text>
          </g>
        ))}
        <text x={(f.x0 + f.x1) / 2} y={HEIGHT - 12} textAnchor="middle">
          {axis}
        </text>
        {[...marks].reverse().map((d) => (
          <Mark key={d.setup} setup={d.setup} lead={d.lead} lit={mine}>
            <line className={s.stem} x1={d.cx} x2={d.cx} y1={f.y1} y2={d.cy} />
            {d.spot.y1 < d.cy - 12 && (
              <line className={s.tie} x1={d.cx} x2={d.cx} y1={d.cy - 6} y2={d.spot.y1 + 1} />
            )}
            <circle cx={d.cx} cy={d.cy} r={5} />
            {d.words.map((w, k) => (
              <text
                key={k}
                className={`${s.who} ${s.halo}`}
                x={d.spot.x0}
                y={d.spot.y0 + 11 + 14 * k}
              >
                {w}
              </text>
            ))}
            <circle className={s.hit} cx={d.cx} cy={d.cy} r={5} />
          </Mark>
        ))}
        <RefNames refs={refs} />
      </>
    );
  };
  return (
    <Chart
      title={`${column.label}: distance against`}
      label={`Distance against ${what}, ${column.label}, ${models(dots.length)}`}
      controls={
        <Switch
          label="Measure"
          small
          options={measures.map((m) => ({ value: m, label: MEASURES[m].label }))}
          value={measure}
          onChange={onMeasure}
        />
      }
      note={missing ? `${models(missing)} not drawn: no ${what} recorded.` : ""}
      any={dots.length > 0}
      draw={draw}
    />
  );
}
