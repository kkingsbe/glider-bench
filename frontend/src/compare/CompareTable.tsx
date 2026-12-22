import { useRef } from "react";
import { useBox } from "../lib/useBox";
import { pinsOf, type BoardProps } from "./board";
import { PinStrip, RowStrip, Ruler } from "./Strips";
import { metres } from "./table";
import { useSlide } from "./useSlide";
import { PinValue, Value } from "./Value";
import s from "./CompareTable.module.css";

const cx = (...c: (string | false | undefined)[]) => c.filter(Boolean).join(" ");

/** Every model against every class, and right of the numbers the plate for the sorted class. */
export function CompareTable({ model, sorted, flights, scene, lit, onSort }: BoardProps) {
  const { columns, rows, maxM } = model;
  const table = useRef<HTMLTableElement>(null);
  const plate = useRef<HTMLDivElement>(null);
  const { w: width } = useBox(plate);
  useSlide(table, scene);
  const column = columns[sorted]!;
  const pins = pinsOf(columns);
  return (
    <table
      ref={table}
      className={cx(s.board, columns.length > 3 && s.many)}
      aria-label="Mean distance in metres, by model and class"
    >
      <colgroup>
        <col className={s.nameCol} />
        {columns.map((c) => (
          <col key={c.classId} className={s.classCol} />
        ))}
        <col />
      </colgroup>
      <thead>
        <tr>
          <th scope="col">Model</th>
          {columns.map((c, i) => (
            <th key={c.classId} scope="col" aria-sort={i === sorted ? "descending" : undefined}>
              <button type="button" className={s.sort} onClick={() => onSort(c.classId)}>
                {c.label}
                <svg viewBox="0 0 9 9" aria-hidden="true">
                  <path d="M1 3l3.5 3.5L8 3" />
                </svg>
              </button>
            </th>
          ))}
          <td className={s.plate} aria-hidden="true">
            <div ref={plate}>
              <Ruler maxM={maxM} width={width} height={40} />
            </div>
          </td>
        </tr>
      </thead>
      <tbody>
        {pins.map((p, k) => (
          <tr key={p.own} className={cx(s.pin, k === pins.length - 1 && s.lastPin)}>
            <th scope="row">{p.label}</th>
            {columns.map((c, i) => {
              const v = c[p.own];
              return (
                <td key={c.classId}>
                  <PinValue metres={v === null ? null : metres(v)} sorted={i === sorted} />
                </td>
              );
            })}
            <td className={s.plate} aria-hidden="true">
              <PinStrip
                own={p.own}
                column={column}
                maxM={maxM}
                width={width}
                height={k === pins.length - 1 ? 37 : 38}
              />
            </td>
          </tr>
        ))}
        {rows.map((r) => (
          <tr
            key={r.setup}
            className={s.row}
            data-mg={r.setup}
            data-on={r.setup === lit ? "" : undefined}
          >
            <th scope="row">{r.name}</th>
            {r.cells.map((cell, i) => (
              <td key={columns[i]!.classId}>
                <Value cell={cell} sorted={i === sorted} />
              </td>
            ))}
            <td className={s.plate} aria-hidden="true">
              <RowStrip
                column={column}
                cell={r.cells[sorted] ?? null}
                flights={flights}
                scene={scene}
                maxM={maxM}
                width={width}
                height={67}
              />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
