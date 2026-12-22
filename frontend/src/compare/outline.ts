import type { TableRow } from "./table";
import type { Cell, Glider } from "./types";

export type Drawing = Extract<Glider, { shapes: unknown }>;
export type Gliders = Readonly<Record<string, Glider>>;

export const isDrawn = (g: Glider | undefined): g is Drawing => !!g && "shapes" in g;

/** The run whose glider stands for a setup on the plate: its best one with a valid design. */
export const bestRun = (cell: Cell | null | undefined): string | null =>
  cell?.runs.find((r) => r.valid)?.run_id ?? null;

const drawings = (ids: readonly (string | null)[], gliders: Gliders): Drawing[] =>
  ids.map((id) => (id ? gliders[id] : undefined)).filter(isDrawn);

/** One scale for an opened row, px per metre: its widest glider is 150 px, or its longest 120 px. 0 without drawings. */
export function rowScale(runIds: readonly string[], gliders: Gliders): number {
  const all = drawings(runIds, gliders);
  return all.length ? Math.min(...all.flatMap((g) => [150 / g.span_m, 120 / g.length_m])) : 0;
}

/** One scale for the plate, px per metre: the largest best-run glider of the class is 44 px. */
export function plateScale(rows: readonly TableRow[], column: number, gliders: Gliders): number {
  const all = drawings(
    rows.map((r) => bestRun(r.cells[column])),
    gliders,
  );
  return all.length
    ? Math.min(60, 44 / Math.max(...all.flatMap((g) => [g.span_m, g.length_m])))
    : 0;
}

export interface Path {
  kind: Drawing["shapes"][number]["kind"];
  d: string;
}

function trace(g: Drawing, place: (x: number, y: number) => [number, number]): Path[] {
  // Wings last, over the fuselage.
  const order = { member: 0, pod: 1, surface: 2 };
  return [...g.shapes]
    .sort((a, b) => order[a.kind] - order[b.kind])
    .map(({ kind, points }) => ({
      kind,
      d: `M${points
        .map(([x, y]) =>
          place(x, y)
            .map((v) => v.toFixed(1))
            .join(" "),
        )
        .join("L")}Z`,
    }));
}

function box(g: Drawing) {
  const xs = g.shapes.flatMap((s) => s.points.map((p) => p[0]));
  const ys = g.shapes.flatMap((s) => s.points.map((p) => p[1]));
  return {
    left: Math.min(...xs),
    right: Math.max(...xs),
    tail: Math.min(...ys),
    nose: Math.max(...ys),
  };
}

/** The glider from above with its nose up, in a box of its own size with 1 px to spare all round. */
export function figure(g: Drawing, px: number): { width: number; height: number; paths: Path[] } {
  const { left, right, tail, nose } = box(g);
  return {
    width: Math.ceil((right - left) * px) + 2,
    height: Math.ceil((nose - tail) * px) + 2,
    paths: trace(g, (x, y) => [1 + (x - left) * px, 1 + (nose - y) * px]),
  };
}

/** The glider from above with its nose to the right, its middle at 0,0. */
export function craft(g: Drawing, px: number): Path[] {
  const { left, right, tail, nose } = box(g);
  return trace(g, (x, y) => [(y - (nose + tail) / 2) * px, (x - (left + right) / 2) * px]);
}
