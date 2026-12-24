import { useMemo } from "react";
import { improvementLines, type Line, type Point } from "./chartData";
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
import { along, path, spread, wrapText } from "./labels";
import type { TableColumn } from "./table";
import s from "./Charts.module.css";

function layout(
  lines: readonly Line[],
  column: TableColumn,
  maxM: number,
  width: number,
  marked: string | null,
) {
  const names = Math.max(...lines.map((l) => textWidth(l.name)));
  const right = Math.min(names + 26, width * 0.36);
  const f = frameOf(width, right, maxM);
  const singles = lines.find((l) => l.setup === marked)?.runs ?? [];
  const budget = Math.max(
    ...[...lines, ...singles].flatMap((l) => [...l.flown, ...l.held].map((p) => p[0])),
  );
  const x = (flights: number) => f.x0 + 4 + (flights / budget) * (f.x1 - f.x0 - 8);
  const place = (ps: Point[]) => ps.map(([a, b]): Point => [x(a), f.y(b)]);
  const drawn = lines.map((l) => {
    const flown = place(l.flown);
    const held = place(l.held);
    return { ...l, flown, held, end: [...flown, ...held].at(-1)! };
  });
  const words = lines.map((l) => wrapText(l.name, right - 24, textWidth));
  const ys = spread(
    drawn.map((l, i) => ({ y: l.end[1], h: 4 + 13 * words[i]!.length })),
    0,
    f.y1 + 12,
  );
  const marks = drawn.map((l, i) => ({ ...l, words: words[i]!, labelY: ys[i]! }));
  const taken = [TITLE, ...drawn.flatMap((l) => [...along(l.flown), ...along(l.held)])];
  return {
    f,
    x,
    budget,
    marks,
    singles: singles.map((one) => ({ flown: place(one.flown), held: place(one.held) })),
    refs: refLines(column, f, taken),
  };
}

/** The held-out score of the design each model held after so many test flights. */
export function ImprovementChart({ rows, sorted, column, maxM, marked, pointed }: ChartInput) {
  const { lines, missing } = useMemo(() => improvementLines(rows, sorted), [rows, sorted]);
  useFonts();
  const has = (setup: string | null) => lines.some((l) => l.setup === setup);
  const mine = has(marked) ? marked : null;
  const under = has(pointed) ? pointed : null;
  // The runs shown, so that a refresh with the same ones draws nothing again.
  const runs = rows.flatMap((r) => r.cells[sorted]?.runs.map((one) => one.run_id) ?? []);
  const drawKey = [column.classId, ...runs].join();
  const draw = (width: number) => {
    const { f, x, budget, marks, singles, refs } = layout(lines, column, maxM, width, mine);
    const end = f.x1 - 4;
    return (
      <>
        <Axis f={f} maxM={maxM} refs={refs} />
        {Array.from({ length: Math.floor(budget / 5) + 1 }, (_, i) => (
          <text key={i} className={s.tick} x={x(i * 5)} y={f.y1 + 17} textAnchor="middle">
            {i * 5}
          </text>
        ))}
        <text x={(f.x0 + f.x1) / 2} y={HEIGHT - 12} textAnchor="middle">
          Test flights
        </text>
        {/* The leader comes first in the table and is drawn last, over the others; the marked one over all. */}
        {[...marks]
          .reverse()
          .sort((a, b) => Number(a.setup === mine) - Number(b.setup === mine))
          .map((l) => (
            <Mark
              key={l.setup}
              setup={l.setup}
              bright={l.setup === mine}
              faded={under !== null && under !== l.setup}
            >
              {l.setup === mine &&
                singles.map((one, i) => (
                  <g key={i}>
                    {one.flown.length > 1 && (
                      <path key={drawKey} className={s.oneRun} pathLength={1} d={path(one.flown)} />
                    )}
                    {one.held.length > 1 && (
                      <path className={`${s.oneRun} ${s.after}`} d={path(one.held)} />
                    )}
                  </g>
                ))}
              {l.flown.length > 1 && (
                <path key={drawKey} className={s.flown} pathLength={1} d={path(l.flown)} />
              )}
              {l.held.length > 1 && <path className={s.held} d={path(l.held)} />}
              {l.flown.map(([cx, cy]) => (
                <circle key={cx} className={s.avg} cx={cx} cy={cy} r={2.5} />
              ))}
              <path
                className={s.tie}
                d={`M${l.end[0] + 2} ${l.end[1]}H${end + 2}L${end + 14} ${l.labelY}`}
              />
              {l.words.map((w, k) => (
                <text
                  key={k}
                  className={s.who}
                  x={end + 18}
                  y={l.labelY + 4 + 13 * (k - (l.words.length - 1) / 2)}
                >
                  {w}
                </text>
              ))}
              <path className={s.hit} d={path([...l.flown, ...l.held])} />
            </Mark>
          ))}
        <RefNames refs={refs} />
      </>
    );
  };
  return (
    <Chart
      title={`${column.label}: improvement by test flights`}
      label={`Distance by number of test flights, ${column.label}, ${models(lines.length)}`}
      note={missing ? `${models(missing)} not drawn: test flights weren't recorded.` : ""}
      any={lines.length > 0}
      drawKey={drawKey}
      marked={mine}
      draw={draw}
    />
  );
}
