import { modelConfigLines } from "../lib/format";
import { setupNames } from "./names";
import type { Cell, Column, CompareResponse, Edition } from "./types";
import { classesOf, columnsOf, editionOf, type View } from "./view";

export interface TableColumn {
  classId: string;
  label: string;
  reference: number | null;
  starter: number | null;
}

export interface TableRow {
  setup: string;
  name: string;
  /** The full model id. */
  model: string;
  /** Its settings, one line each. */
  settings: string[];
  /** One per column, null where the setup has no scored run. */
  cells: (Cell | null)[];
}

export interface TableModel {
  columns: TableColumn[];
  rows: TableRow[];
  /** The end of every distance scale: a whole 5 m, the same for the whole edition. */
  maxM: number;
}

/**
 * Past the longest landing of the version and every line drawn across it. One lucky flight can't
 * stretch it beyond 1.25 times the best score or reference, or the rest would be squeezed.
 */
function rulerEnd(ed: Edition): number {
  const scores = ed.columns.flatMap((c) => [
    c.reference?.score_m ?? 0,
    c.starter_m ?? 0,
    ...c.cells.map((x) => x.mean_m),
  ]);
  const landings = ed.columns.flatMap((c) =>
    c.cells.flatMap((x) => x.runs.flatMap((r) => r.landings.map((l) => l.x_m))),
  );
  const best = Math.max(0, ...scores);
  const past = Math.floor(Math.max(best, ...landings) / 5) * 5 + 5;
  const limit = Math.ceil((1.25 * best) / 5 - 1e-9) * 5;
  return Math.max(10, Math.min(past, limit));
}

/** The one table of a view, its rows sorted by the view's class. */
export function tableModel(data: CompareResponse, view: View): TableModel {
  const ed = editionOf(data, view.edition);
  const shown = new Map<string, Column>(columnsOf(ed, view).map((c) => [c.class_id, c]));
  const names = setupNames(ed.setups);
  // A class without runs in this table still has a reference: it doesn't depend on the mode or the start.
  const elsewhere = (id: string, test: (c: Column) => boolean) =>
    ed.columns.find((c) => c.class_id === id && c.settings === view.settings && test(c));
  const columns = classesOf(ed).map(({ id, label }): TableColumn => {
    const ref = elsewhere(id, (c) => c.reference != null);
    const starter = elsewhere(id, (c) => c.start === view.start && c.starter_m != null);
    return {
      classId: id,
      label,
      reference: (shown.get(id)?.reference ?? ref?.reference)?.score_m ?? null,
      starter: shown.get(id)?.starter_m ?? starter?.starter_m ?? null,
    };
  });
  const by = columns.findIndex((c) => c.classId === view.classId);
  const rank = (r: TableRow) => (r.cells[by] ? 0 : r.cells.some(Boolean) ? 1 : 2);
  const rows = ed.setups
    .map(({ id, model, model_config }): TableRow => ({
      setup: id,
      name: names.get(id)!,
      model,
      settings: modelConfigLines(model_config),
      cells: columns.map((c) => shown.get(c.classId)?.cells.find((x) => x.setup === id) ?? null),
    }))
    .sort(
      (a, b) =>
        rank(a) - rank(b) ||
        (b.cells[by]?.mean_m ?? 0) - (a.cells[by]?.mean_m ?? 0) ||
        a.name.localeCompare(b.name),
    );
  return { columns, rows, maxM: rulerEnd(ed) };
}

export const metres = (v: number): string => (v === 0 ? "0" : v.toFixed(1));

/** True when no run of the cell has a valid design. */
export const noDesign = (c: Cell): boolean => c.n_invalid === c.runs.length;

export function cellText(c: Cell): { value: string; note: string } {
  const n = c.runs.length;
  let note = "";
  if (c.same_as_starter) note = "same as starter";
  else if (noDesign(c)) note = "no valid design";
  else if (c.n_invalid) note = `${c.n_invalid} of ${n} invalid`;
  else if (c.plus_minus_m != null) note = `± ${c.plus_minus_m.toFixed(1)}`;
  else note = `${n} run${n === 1 ? "" : "s"}`;
  return { value: metres(c.mean_m), note };
}

/** "72 runs queued, 1 running"; "" when nothing waits. */
export function waitingText({ queued, running }: Edition["waiting"]): string {
  const runs = (n: number) => `${n} run${n === 1 ? "" : "s"}`;
  if (!queued) return running ? `${runs(running)} running` : "";
  return `${runs(queued)} queued${running ? `, ${running} running` : ""}`;
}

/** The setup that leads the sorted class: the first row, unless it scored nothing. */
export const leaderOf = (rows: readonly TableRow[], column: number): string | null =>
  rows[0]?.cells[column]?.mean_m ? rows[0].setup : null;
