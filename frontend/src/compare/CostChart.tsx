import { useMemo } from "react";
import { costDots, logAxis, paretoFront, tickText, type Dot, type Point } from "./chartData";
import { Axis, Chart, Mark, RefNames } from "./ChartFrame";
import {
  frameOf,
  HEIGHT,
  models,
  refLines,
  textWidth,
  TITLE,
  useFonts,
  type ChartInput,
} from "./frame";
import { along, path, placeNames, square, type Box } from "./labels";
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
  marked: string | null,
) {
  const f = frameOf(width, 20, maxM);
  const axis = logAxis(
    dots.flatMap((d) => [d.x, ...d.runs.map((r) => r[0]), ...d.invalid]),
    measure,
  );
  const x = (v: number) =>
    f.x0 + (Math.log(v / axis.lo) / Math.log(axis.hi / axis.lo)) * (f.x1 - f.x0);
  const ticks: number[] = [];
  for (const t of axis.ticks) {
    const far = ticks.length === 0 || x(t) - x(ticks.at(-1)!) >= 56;
    if (far && x(t) <= f.x1 - 14) ticks.push(t);
  }

  const front = paretoFront(dots);
  const onFront = new Set(front.map((d) => d.setup));
  // Flat at a model's distance until the next one's cost is reached, then up, and on to the edge.
  const steps = front.flatMap((d, i): Point[] => {
    const here: Point = [x(d.x), f.y(d.y)];
    return i ? [[here[0], f.y(front[i - 1]!.y)], here] : [here];
  });
  if (steps.length) steps.push([f.x1, steps.at(-1)![1]]);

  const at = dots.map((d) => ({
    ...d,
    front: onFront.has(d.setup),
    cx: x(d.x),
    cy: f.y(d.y),
    singles: d.runs.map(([v, m]) => ({ cx: x(v), cy: f.y(m) })),
    crosses: d.invalid.map(x),
  }));

  // What no name may cover: every average, and the marked one's ring.
  const hard: Box[] = at.map((d) => square(d.cx, d.cy, d.setup === marked ? 9 : 6));
  // The shapes a grey name may not cover either.
  const lines: Box[] = [
    ...along(steps),
    ...at.flatMap((d) => d.singles.map((r) => square(r.cx, r.cy, 3))),
  ];
  const refs = refLines(column, f, [TITLE, ...hard, ...lines]);
  lines.push(...refs.map((r) => ({ x0: f.x0, x1: f.x1, y0: r.y - 1, y1: r.y + 1 })));
  // The marked model's band and the hairs to its single runs.
  const own = at.find((d) => d.setup === marked);
  if (own) {
    const pm = own.plusMinus ?? 0;
    const top = f.y(Math.min(maxM, own.y + pm));
    const foot = f.y(Math.max(0, own.y - pm));
    if (pm > 0) lines.push({ x0: own.cx - 5, x1: own.cx + 5, y0: top, y1: foot });
    lines.push(
      ...own.singles.flatMap((r) =>
        along([
          [own.cx, own.cy],
          [r.cx, r.cy],
        ]),
      ),
    );
  }
  const names = placeNames(at, {
    width: textWidth,
    max: width < 520 ? 120 : 210,
    hard,
    words: [TITLE, ...refs.map((r) => r.spot)],
    lines,
    soft: [],
    frame: { x0: f.x0 - 4, x1: width - 3, y0: 1, y1: f.y1 - 2 },
    marked,
  });
  return { f, x, ticks, steps, marks: at, names, refs };
}

interface Props extends ChartInput {
  measure: Measure;
  measures: readonly Measure[];
  onMeasure: (m: Measure) => void;
}

/** What each model's distance took, in time, tokens or money. */
export function CostChart(props: Props) {
  const { rows, sorted, column, maxM, marked, pointed, measure, measures, onMeasure } = props;
  const { dots, missing } = useMemo(() => costDots(rows, sorted, measure), [rows, sorted, measure]);
  useFonts();
  // Some measure leaves a model out, and says so under the chart.
  const noted = useMemo(
    () => measures.some((m) => costDots(rows, sorted, m).missing > 0),
    [rows, sorted, measures],
  );
  const has = (setup: string | null) => dots.some((d) => d.setup === setup);
  const mine = has(marked) ? marked : null;
  const under = has(pointed) ? pointed : null;
  // The runs shown, so that a refresh with the same ones draws nothing again.
  const runs = rows.flatMap((r) => r.cells[sorted]?.runs.map((one) => one.run_id) ?? []);
  const drawKey = [column.classId, measure, ...runs].join();
  const { axis, what } = MEASURES[measure];
  const draw = (width: number) => {
    const { f, x, ticks, steps, marks, names, refs } = layout(
      dots,
      column,
      maxM,
      measure,
      width,
      mine,
    );
    // The marked model over the line's models over the rest.
    const layer = (d: (typeof marks)[number]) => (d.setup === mine ? 2 : d.front ? 1 : 0);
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
        {steps.length > 0 && (
          <path key={drawKey} className={s.front} pathLength={1} d={path(steps)} />
        )}
        {[...marks]
          .sort((a, b) => layer(a) - layer(b))
          .map((d) => {
            const isMarked = d.setup === mine;
            const name = names.get(d.setup)!;
            const b = name.spot;
            const nx = Math.min(b.x1, Math.max(b.x0, d.cx));
            const ny = Math.min(b.y1, Math.max(b.y0, d.cy));
            const away = Math.hypot(nx - d.cx, ny - d.cy);
            // A flat band, as on the field: it can't be taken for one of the chart's lines.
            const pm = isMarked ? (d.plusMinus ?? 0) : 0;
            const top = f.y(Math.min(maxM, d.y + pm));
            return (
              <Mark
                key={d.setup}
                setup={d.setup}
                bright={isMarked || d.front}
                faded={under !== null && under !== d.setup}
              >
                <g data-travels="">
                  {pm > 0 && (
                    <rect
                      key={drawKey}
                      className={s.interval}
                      x={d.cx - 5}
                      y={top}
                      width={10}
                      height={f.y(Math.max(0, d.y - pm)) - top}
                    />
                  )}
                </g>
                <g data-runs="">
                  {d.singles.map((r, i) => (
                    <line key={i} className={s.join} x1={d.cx} y1={d.cy} x2={r.cx} y2={r.cy} />
                  ))}
                  {d.crosses.map((cx, i) => (
                    <line
                      key={i}
                      className={`${s.join} ${s.invalid}`}
                      x1={d.cx}
                      y1={d.cy}
                      x2={cx}
                      y2={f.y1 + 4.5}
                    />
                  ))}
                  {d.singles.map((r, i) => (
                    <circle key={i} className={s.one} cx={r.cx} cy={r.cy} r={2.5} />
                  ))}
                  {/* Under the axis: a run with no design stays apart from an average that is 0 too. */}
                  {d.crosses.map((cx, i) => (
                    <path
                      key={i}
                      className={s.oneInvalid}
                      d={`M${cx - 2.5} ${f.y1 + 2}l5 5m0-5l-5 5`}
                    />
                  ))}
                </g>
                <g data-travels="">
                  <circle className={s.avg} data-avg="" cx={d.cx} cy={d.cy} r={5} />
                  {isMarked && <circle className={s.ring} cx={d.cx} cy={d.cy} r={8.5} />}
                  {name.shown && away > 12 && (
                    <line
                      className={s.tie}
                      x1={d.cx + ((nx - d.cx) / away) * 7}
                      y1={d.cy + ((ny - d.cy) / away) * 7}
                      x2={nx}
                      y2={ny}
                    />
                  )}
                  {name.shown &&
                    name.words.map((w, k) => (
                      <text
                        key={k}
                        className={`${s.who} ${s.halo}`}
                        x={b.x0}
                        y={b.y0 + 11 + 14 * k}
                      >
                        {w}
                      </text>
                    ))}
                  <circle className={s.hit} cx={d.cx} cy={d.cy} r={5} />
                </g>
              </Mark>
            );
          })}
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
      keep={noted}
      drawKey={drawKey}
      marked={mine}
      draw={draw}
    />
  );
}
