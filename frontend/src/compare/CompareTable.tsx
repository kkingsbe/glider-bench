import { Fragment, useRef } from "react";
import { useBox } from "../lib/useBox";
import { pinsOf, timeFits, USE_WIDTHS, type BoardProps } from "./board";
import { OpenButton } from "./OpenButton";
import { OpenRow } from "./OpenRow";
import { bestRun, isDrawn } from "./outline";
import { craftScale, STRIP } from "./plate";
import { PinStrip, RowStrip, Ruler } from "./Strips";
import { metres } from "./table";
import type { Cell } from "./types";
import { fmtMillions, fmtTime } from "./units";
import { useMedia } from "./useMedia";
import { useSlide } from "./useSlide";
import { PinValue, Value } from "./Value";
import s from "./CompareTable.module.css";

const cx = (...c: (string | false | undefined)[]) => c.filter(Boolean).join(" ");

/** The sorted class's average time and tokens per run. */
function Used({ cell }: { cell: Cell | null }) {
  const time = cell?.wall_s ?? null;
  const tokens = cell?.tokens ?? null;
  return [time === null ? null : fmtTime(time), tokens === null ? null : fmtMillions(tokens)].map(
    (v, i) => (
      <td key={i} className={s.use}>
        <div className={v === null ? s.none : undefined}>{v ?? "–"}</div>
      </td>
    ),
  );
}

/** Every model against every class, and right of the numbers the plate for the sorted class. */
export function CompareTable(props: BoardProps) {
  const { model, sorted, flights, gliders, scene, fresh, marked, pointed } = props;
  const { onSort, open, onToggle } = props;
  const { columns, rows, maxM } = model;
  const sheet = useRef<HTMLDivElement>(null);
  const table = useRef<HTMLTableElement>(null);
  const plate = useRef<HTMLDivElement>(null);
  const { w: width } = useBox(plate);
  const { w: room } = useBox(sheet);
  const use = timeFits(room, columns.length, useMedia("(max-width: 1000px)"));
  useSlide(table, scene);
  const column = columns[sorted]!;
  const pins = pinsOf(columns);
  const px = craftScale(rows, sorted, gliders);
  const extra = use ? USE_WIDTHS.length : 0;
  return (
    <div ref={sheet}>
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
          {use && USE_WIDTHS.map((w) => <col key={w} style={{ width: w }} />)}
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
            {use &&
              ["Time", "Tokens"].map((label) => (
                <th
                  key={label}
                  scope="col"
                  className={s.use}
                  title={`${column.label}: average ${label.toLowerCase()} per run`}
                >
                  {label}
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
              {use && USE_WIDTHS.map((w) => <td key={w} className={s.use} />)}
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
          {rows.map((r) => {
            const on = r.setup === pointed ? "" : undefined;
            const held = r.setup === marked ? "" : undefined;
            const glider = gliders[bestRun(r.cells[sorted]) ?? ""];
            return (
              <Fragment key={r.setup}>
                <tr className={s.row} data-mg={r.setup} data-on={on} data-marked={held}>
                  <th scope="row">
                    <OpenButton
                      name={r.name}
                      open={open.has(r.setup)}
                      onToggle={() => onToggle(r.setup)}
                    />
                  </th>
                  {r.cells.map((cell, i) => (
                    <td key={columns[i]!.classId}>
                      <Value cell={cell} sorted={i === sorted} />
                    </td>
                  ))}
                  {use && <Used cell={r.cells[sorted] ?? null} />}
                  <td className={s.plate} aria-hidden="true">
                    <RowStrip
                      column={column}
                      cell={r.cells[sorted] ?? null}
                      flights={flights}
                      glider={isDrawn(glider) ? glider : null}
                      px={px}
                      scene={scene}
                      fresh={fresh}
                      maxM={maxM}
                      width={width}
                      height={STRIP}
                    />
                  </td>
                </tr>
                {open.has(r.setup) && (
                  <tr className={s.open} data-mg={r.setup} data-part="open">
                    <td colSpan={columns.length + 2 + extra}>
                      <OpenRow
                        row={r}
                        columns={columns}
                        show={columns.map((_, i) => i)}
                        gliders={gliders}
                      />
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
          <tr className={s.foot} aria-hidden="true">
            <td colSpan={columns.length + 1 + extra} />
            <td className={s.plate}>
              <Ruler maxM={maxM} width={width} height={28} foot />
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
