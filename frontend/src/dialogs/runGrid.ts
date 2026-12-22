/** The New run dialog's grid with no DOM: one row per ticked class, each with its own modes and starting designs. */
import { classRank, DEFAULT_CLASS, type ClassInfo } from "../lib/classes";

/** A ticked class. Classes that aren't ticked have no row. */
export interface GridRow {
  construction_class: string;
  modes: string[];
  starts: string[];
}

/** One combination, as the server takes it. */
export interface GridEntry {
  construction_class: string;
  mode: string;
  starting_design: string;
}

/** Every mode and starting design, in the order they are shown and queued. */
export const MODES: readonly string[] = ["iterative", "sample_efficient", "one_shot"];
export const STARTS: readonly string[] = ["starter", "blank"];

/** What a class that has just been ticked begins with. */
export const DEFAULT_ROW: Readonly<GridRow> = {
  construction_class: DEFAULT_CLASS,
  modes: ["iterative"],
  starts: ["blank"],
};

const newRow = (id: string): GridRow => ({
  construction_class: id,
  modes: [...DEFAULT_ROW.modes],
  starts: [...DEFAULT_ROW.starts],
});

/** Ticks or unticks a class; the last ticked one stays. */
export function toggleClass(rows: readonly GridRow[], id: string): GridRow[] {
  if (!rows.some((r) => r.construction_class === id)) return [...rows, newRow(id)];
  return rows.length === 1 ? [...rows] : rows.filter((r) => r.construction_class !== id);
}

/** `on` with `value` added or removed, in `order`; the last value stays. */
function toggled(on: readonly string[], value: string, order: readonly string[]): string[] {
  if (on.length === 1 && on[0] === value) return [...on];
  return order.filter((v) => on.includes(v) !== (v === value));
}

/** Switches one of a class's modes on or off; its last one stays on. */
export function toggleMode(rows: readonly GridRow[], id: string, mode: string): GridRow[] {
  return rows.map((r) =>
    r.construction_class === id ? { ...r, modes: toggled(r.modes, mode, MODES) } : r,
  );
}

/** Switches one of a class's starting designs on or off; its last one stays on. */
export function toggleStart(rows: readonly GridRow[], id: string, start: string): GridRow[] {
  return rows.map((r) =>
    r.construction_class === id ? { ...r, starts: toggled(r.starts, start, STARTS) } : r,
  );
}

/** The rows whose class is offered, else Open alone. `offered` is null while the class list hasn't arrived: every row stands. */
export function rowsForClasses(
  rows: readonly GridRow[],
  offered: readonly ClassInfo[] | null,
): GridRow[] {
  const kept = offered
    ? rows.filter((r) => offered.some((c) => c.id === r.construction_class))
    : [...rows];
  return kept.length ? kept : [newRow(DEFAULT_CLASS)];
}

/** Every combination, in the order it is queued: by class, then mode, then starting design. */
export function gridEntries(rows: readonly GridRow[]): GridEntry[] {
  return [...rows]
    .sort((a, b) => classRank(a.construction_class) - classRank(b.construction_class))
    .flatMap((r) =>
      MODES.filter((m) => r.modes.includes(m)).flatMap((mode) =>
        STARTS.filter((s) => r.starts.includes(s)).map((starting_design) => ({
          construction_class: r.construction_class,
          mode,
          starting_design,
        })),
      ),
    );
}

/** Whether any combination has test flights, and so a use for the flight budget. */
export const hasFlights = (rows: readonly GridRow[]): boolean =>
  rows.some((r) => r.modes.some((m) => m !== "one_shot"));

const known = (v: unknown, order: readonly string[]): string[] =>
  Array.isArray(v) ? order.filter((x) => v.includes(x)) : [];

/** New run doesn't offer sample-efficient: a remembered one becomes iterative. */
const offeredModes = (modes: readonly string[]): string[] =>
  MODES.filter((m) => modes.some((x) => (x === "sample_efficient" ? "iterative" : x) === m));

/**
 * The rows of a remembered form. Rows that make no sense are dropped. A form from before the grid
 * has `mode`, `starting_design` and `construction_class` instead, which make one row.
 */
export function sanitizeRows(form: Record<string, unknown>): GridRow[] {
  const rows: GridRow[] = [];
  for (const raw of Array.isArray(form.grid) ? (form.grid as unknown[]) : []) {
    const r = (raw ?? {}) as Partial<Record<keyof GridRow, unknown>>;
    const id = r.construction_class;
    const modes = offeredModes(known(r.modes, MODES));
    const starts = known(r.starts, STARTS);
    if (typeof id !== "string" || !id || !modes.length || !starts.length) continue;
    if (!rows.some((x) => x.construction_class === id))
      rows.push({ construction_class: id, modes, starts });
  }
  if (rows.length) return rows;
  const id = form.construction_class;
  const row = newRow(typeof id === "string" && id ? id : DEFAULT_CLASS);
  const modes = offeredModes(known([form.mode], MODES));
  const starts = known([form.starting_design], STARTS);
  return [
    {
      ...row,
      modes: modes.length ? modes : row.modes,
      starts: starts.length ? starts : row.starts,
    },
  ];
}
