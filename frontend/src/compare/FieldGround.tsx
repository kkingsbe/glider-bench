/** The ground under the flights: a line at each 10 m, the metre rule, and the distances to beat. */
import type { Geometry } from "./field";
import { metres } from "./table";
import s from "./LandingField.module.css";

export function Grid({ geo }: { geo: Geometry }) {
  return Array.from({ length: Math.floor(geo.end / 10) + 1 }, (_, i) => (
    <line key={i} className={s.grid} x1={geo.x(i * 10)} x2={geo.x(i * 10)} y1={0} y2={geo.height} />
  ));
}

export function Ruler({ geo }: { geo: Geometry }) {
  const { x, end, height } = geo;
  return (
    <>
      {Array.from({ length: Math.ceil(end / 5) }, (_, i) => (
        <rect
          key={i}
          className={i % 2 ? s.gap : s.block}
          x={x(i * 5)}
          y={height + 3}
          width={x(Math.min(end, i * 5 + 5)) - x(i * 5)}
          height={4}
        />
      ))}
      {Array.from({ length: Math.floor(end / 10) + 1 }, (_, i) => (
        <text key={i} className={s.tick} x={x(i * 10)} y={height + 21} textAnchor="middle">
          {i * 10}
        </text>
      ))}
      <text className={s.axis} x={x(end / 2)} y={height + 38} textAnchor="middle">
        Distance flown (m)
      </text>
    </>
  );
}

export interface Line {
  kind: "reference" | "starter";
  m: number;
}

export function DistanceLines({ geo, lines }: { geo: Geometry; lines: readonly Line[] }) {
  return lines.map(({ kind, m }) => (
    <line key={kind} className={s[kind]} x1={geo.x(m)} x2={geo.x(m)} y1={0} y2={geo.height} />
  ));
}

/** Their names, which fieldLayout.ts stands clear of everything else, and the room cut for them. */
export function LineNames({ geo, lines }: { geo: Geometry; lines: readonly Line[] }) {
  return lines.map(({ kind, m }) => {
    const name = kind === "starter" ? "Starter" : geo.phone ? "Reference" : "Reference glider";
    return (
      <text key={kind} className={s.linename} data-part="linename" data-x={geo.x(m)}>
        {name} {metres(m)} m
      </text>
    );
  });
}
