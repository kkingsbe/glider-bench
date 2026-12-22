import { useRef } from "react";
import { useBox } from "../lib/useBox";
import { pinsOf, type BoardProps } from "./board";
import { OpenButton } from "./OpenButton";
import { OpenRow } from "./OpenRow";
import { bestRun, isDrawn, plateScale } from "./outline";
import { PinStrip, RowStrip, Ruler } from "./Strips";
import { metres } from "./table";
import { useSlide } from "./useSlide";
import { PinValue, Value } from "./Value";
import s from "./ClassList.module.css";

/** One class at a time, for a screen too narrow for the table. */
export function ClassList(props: BoardProps) {
  const { model, sorted, flights, gliders, scene, lit, onSort, open, onToggle } = props;
  const { columns, rows, maxM } = model;
  const list = useRef<HTMLDivElement>(null);
  const plate = useRef<HTMLDivElement>(null);
  const { w: width } = useBox(plate);
  useSlide(list, scene);
  const column = columns[sorted]!;
  const pins = pinsOf(columns);
  const px = plateScale(rows, sorted, gliders);
  return (
    <div ref={list}>
      <div className={s.classes} role="group" aria-label="Class">
        {columns.map((c, i) => (
          <button
            key={c.classId}
            type="button"
            aria-pressed={i === sorted}
            onClick={() => onSort(c.classId)}
          >
            {c.label}
          </button>
        ))}
      </div>
      <div ref={plate} className={s.plate} aria-hidden="true">
        <Ruler maxM={maxM} width={width} height={34} />
      </div>
      {pins.map((p) => {
        const v = column[p.own];
        return (
          <div key={p.own}>
            <div className={s.pin}>
              <span>{p.label}</span>
              <PinValue metres={v === null ? null : metres(v)} sorted={false} />
            </div>
            <div className={s.plate} aria-hidden="true">
              <PinStrip own={p.own} column={column} maxM={maxM} width={width} height={22} />
            </div>
          </div>
        );
      })}
      <ol className={s.models}>
        {rows.map((r) => {
          const cell = r.cells[sorted] ?? null;
          const glider = gliders[bestRun(cell) ?? ""];
          return (
            <li key={r.setup} data-mg={r.setup} data-on={r.setup === lit ? "" : undefined}>
              <div className={s.line}>
                <OpenButton
                  name={r.name}
                  open={open.has(r.setup)}
                  onToggle={() => onToggle(r.setup)}
                />
                <div className={s.numbers}>
                  <Value cell={cell} sorted />
                </div>
              </div>
              {cell && (
                <div className={s.plate} aria-hidden="true">
                  <RowStrip
                    column={column}
                    cell={cell}
                    flights={flights}
                    glider={isDrawn(glider) ? glider : null}
                    px={px}
                    scene={scene}
                    maxM={maxM}
                    width={width}
                    height={58}
                  />
                </div>
              )}
              {open.has(r.setup) && (
                <div className={s.open}>
                  <OpenRow row={r} columns={columns} show={[sorted]} gliders={gliders} />
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
