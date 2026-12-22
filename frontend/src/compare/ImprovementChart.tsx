import { useMemo } from "react";
import { improvementLines, type Line, type Point } from "./chartData";
import { Axis, Chart, Mark, RefNames } from "./ChartFrame";
import { frameOf, HEIGHT, models, refLines, textWidth, useFonts, type ChartInput } from "./frame";
import { spread, wrapText, type Box } from "./labels";
import type { TableColumn } from "./table";
import s from "./Charts.module.css";

/** Boxes along a line, for names to keep clear of. */
function along(points: readonly Point[]): Box[] {
  return points.slice(1).flatMap(([x1, y1], i) => {
    const [x0, y0] = points[i]!;
    const n = Math.ceil(Math.abs(x1 - x0) / 10) + 1;
    return Array.from({ length: n }, (_, k) => {
      const x = x0 + ((x1 - x0) * k) / n;
      const y = y0 + ((y1 - y0) * k) / n;
      return { x0: x - 6, x1: x + 6, y0: y - 4, y1: y + 4 };
    });
  });
}

function layout(lines: readonly Line[], column: TableColumn, maxM: number, width: number) {
  const names = Math.max(...lines.map((l) => textWidth(l.name)));
  const right = Math.min(names + 26, width * 0.36);
  const f = frameOf(width, right, maxM);
  const budget = Math.max(...lines.flatMap((l) => [...l.flown, ...l.held].map((p) => p[0])));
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
  const taken = drawn.flatMap((l) => [...along(l.flown), ...along(l.held)]);
  return { f, x, budget, marks, refs: refLines(column, f, taken) };
}

const path = (ps: readonly Point[]) =>
  `M${ps.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join("L")}`;

/** The held-out score of the design each model held after so many test flights. */
export function ImprovementChart({ rows, sorted, column, maxM, lit }: ChartInput) {
  const { lines, missing } = useMemo(() => improvementLines(rows, sorted), [rows, sorted]);
  useFonts();
  const mine = lines.some((l) => l.setup === lit) ? lit : null;
  const draw = (width: number) => {
    const { f, x, budget, marks, refs } = layout(lines, column, maxM, width);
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
        {/* The leader comes first in the table and is drawn last, over the others. */}
        {[...marks].reverse().map((l) => (
          <Mark key={l.setup} setup={l.setup} lead={l.lead} lit={mine}>
            {l.flown.length > 1 && <path className={s.flown} d={path(l.flown)} />}
            {l.held.length > 1 && <path className={s.held} d={path(l.held)} />}
            {l.flown.map(([cx, cy]) => (
              <circle key={cx} cx={cx} cy={cy} r={2.5} />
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
      draw={draw}
    />
  );
}
