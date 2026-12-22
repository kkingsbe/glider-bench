import { cellText, noDesign } from "./table";
import type { Cell } from "./types";
import s from "./Value.module.css";

const cx = (...c: (string | false | undefined)[]) => c.filter(Boolean).join(" ");

/** A cell's number and the few words under it. */
export function Value({ cell, sorted }: { cell: Cell | null; sorted: boolean }) {
  if (!cell) return <div className={cx(s.value, s.none)}>–</div>;
  const { value, note } = cellText(cell);
  return (
    <>
      <div className={cx(s.value, sorted && s.sorted)}>{value}</div>
      <div className={cx(s.note, noDesign(cell) && s.bad)}>{note}</div>
    </>
  );
}

/** The number of a pinned row. */
export function PinValue({ metres, sorted }: { metres: string | null; sorted: boolean }) {
  return (
    <div className={cx(s.value, s.pin, sorted && s.pinSorted, metres === null && s.none)}>
      {metres ?? "–"}
    </div>
  );
}
