/** The mockup's data and the one store every part of the page draws from. */
import type { FlightPath } from "../src/home/types";
import type { Gliders } from "../src/compare/outline";
import { toFlights, type Flight } from "../src/compare/plate";
import { leaderOf, tableModel, type TableColumn, type TableRow } from "../src/compare/table";
import type { Cell, CellRun, CompareResponse, Edition } from "../src/compare/types";
import { columnsOf, editionOf, readView, writeView, type View } from "../src/compare/view";

export type DataSet = "real" | "full" | "bare" | "empty";
export const DATA_SETS: readonly DataSet[] = ["real", "full", "bare", "empty"];

export interface Landing {
  seed: number;
  /** As measured; can be negative. Scores count that as 0. */
  x_m: number;
  y_m: number;
  broke: boolean;
}

/** A CellRun with what /api/compare will add. */
export type Run = CellRun & {
  landings: Landing[];
  curve: { flights: number; score_m: number; flying: boolean }[] | null;
};

export const runsOf = (cell: Cell): Run[] => cell.runs as Run[];

export type RunTracks =
  { flights: { seed: number; points: [x_m: number, y_m: number][] }[] } | { missing: string };

/** One data set, as make_data.py writes it. */
export interface Bundle {
  compare: CompareResponse;
  tracks: Record<string, RunTracks>;
  gliders: Gliders;
  /** Test flights, side view. */
  paths: Record<string, FlightPath[]>;
}

export interface Scene {
  set: DataSet;
  data: Bundle;
  edition: Edition;
  view: View;
  columns: TableColumn[];
  /** Sorted by the view's class, with names. */
  rows: TableRow[];
  /** Index of the view's class in `columns`; -1 when the edition has no runs at all. */
  sorted: number;
  column: TableColumn | null;
  /** Test flights by run id, ready for the strips. */
  flights: Record<string, Flight[]>;
  /** The setup under the pointer or the focus, anywhere on the page. */
  pointed: string | null;
  /** The setup a click on its name holds marked. */
  kept: string | null;
  /** Pointed at, else kept, else the leader; always one the class has a cell for, or null. */
  marked: string | null;
  leader: string | null;
  /** The end of every distance scale, a whole 5 m. */
  scaleEnd: number;
  /** How far the field reaches to each side, whole metres from 4 to 13. */
  reach: number;
}

/** "scene": data or view changed, draw again. "marked": only pointed, kept or marked changed. */
export type Change = "scene" | "marked";

export interface Store {
  get(): Scene;
  subscribe(listener: (scene: Scene, change: Change) => void): () => void;
  setData(set: DataSet): Promise<void>;
  setView(patch: Partial<View>): void;
  point(setup: string | null): void;
  /** Keeps the setup marked, or lets it go if it is the one kept. */
  toggleKept(setup: string): void;
  clearKept(): void;
}

/** The setup (`data-mg`) an element belongs to, or null. */
export function setupAt(target: EventTarget | null): string | null {
  const el = target instanceof Element ? target.closest<HTMLElement>("[data-mg]") : null;
  return el?.dataset.mg ?? null;
}

const ceil5 = (v: number) => Math.ceil(v / 5 - 1e-9) * 5;

/** Past the reference and the version's longest landing, at most 1.25 times the best score or reference. */
function scaleEndOf(ed: Edition): number {
  const cells = ed.columns.flatMap((c) => c.cells);
  const reference = Math.max(0, ...ed.columns.map((c) => c.reference?.score_m ?? 0));
  const base = Math.max(reference, ...cells.map((c) => c.mean_m));
  if (!base) return 10;
  const longest = Math.max(
    reference,
    ...cells.flatMap((c) => runsOf(c).flatMap((r) => r.landings.map((l) => l.x_m))),
  );
  return Math.min(Math.floor(longest / 5) * 5 + 5, ceil5(1.25 * base));
}

/** Covers 95% of the sideways landings of the table on show, over all its classes. */
function reachOf(ed: Edition, view: View): number {
  const sides = columnsOf(ed, view)
    .flatMap((c) => c.cells.flatMap((x) => runsOf(x).flatMap((r) => r.landings)))
    .map((l) => Math.abs(l.y_m))
    .sort((a, b) => a - b);
  const most = sides.length ? sides[Math.ceil(sides.length * 0.95) - 1]! : 0;
  return Math.min(13, Math.max(4, Math.ceil(most)));
}

const loaded = new Map<DataSet, Promise<Bundle>>();
function load(set: DataSet): Promise<Bundle> {
  let got = loaded.get(set);
  if (!got) {
    got = fetch(`./data/${set}.jsondata`).then(async (res) => {
      // The dev server answers a missing file with a page, not a 404.
      const text = await res.text();
      if (!res.ok || !text.startsWith("{")) throw new Error(`Run make_data.py: no data/${set}`);
      return JSON.parse(text) as Bundle;
    });
    loaded.set(set, got);
  }
  return got;
}

export async function createStore(params: URLSearchParams): Promise<Store> {
  let set: DataSet = DATA_SETS.find((d) => d === params.get("data")) ?? "real";
  let data = await load(set);
  let view = readView(params, data.compare);
  let pointed: string | null = null;
  let kept: string | null = params.get("keep");
  const listeners = new Set<(scene: Scene, change: Change) => void>();

  function base() {
    const edition = editionOf(data.compare, view.edition);
    const { columns, rows } = tableModel(data.compare, view);
    const sorted = columns.findIndex((c) => c.classId === view.classId);
    const flights = Object.fromEntries(
      Object.entries(data.paths).map(([id, p]) => [id, toFlights(p)]),
    );
    return {
      set,
      data,
      edition,
      view,
      columns,
      rows,
      sorted,
      column: columns[sorted] ?? null,
      flights,
      leader: leaderOf(rows, sorted),
      scaleEnd: scaleEndOf(edition),
      reach: reachOf(edition, view),
    };
  }

  let part = base();
  const has = (setup: string | null) =>
    setup !== null && part.rows.some((r) => r.setup === setup && r.cells[part.sorted]);
  const marks = () => ({
    pointed,
    kept,
    marked: has(pointed) ? pointed : has(kept) ? kept : part.leader,
  });
  if (!has(kept)) kept = null;
  let scene: Scene = { ...part, ...marks() };

  const tell = (change: Change) => {
    scene = { ...part, ...marks() };
    for (const fn of listeners) fn(scene, change);
  };
  const rebuild = () => {
    part = base();
    if (!has(kept)) kept = null;
    tell("scene");
  };

  const store: Store = {
    get: () => scene,
    subscribe(fn) {
      listeners.add(fn);
      return () => void listeners.delete(fn);
    },
    async setData(next) {
      if (next === set) return;
      const got = await load(next);
      // What the new data doesn't have falls back to its default.
      view = readView(writeView(view, data.compare), got.compare);
      [set, data, pointed, kept] = [next, got, null, null];
      rebuild();
    },
    setView(patch) {
      const next = readView(writeView({ ...view, ...patch }, data.compare), data.compare);
      if (JSON.stringify(next) === JSON.stringify(view)) return;
      view = next;
      rebuild();
    },
    point(setup) {
      if (setup === pointed) return;
      pointed = setup;
      tell("marked");
    },
    toggleKept(setup) {
      const next = kept === setup || !has(setup) ? null : setup;
      if (next === kept) return;
      kept = next;
      tell("marked");
    },
    clearKept() {
      if (kept === null) return;
      kept = null;
      tell("marked");
    },
  };

  // On the document, so that a tap or a focus anywhere else lets go.
  for (const type of ["pointerover", "focusin", "click"])
    document.addEventListener(type, (e) => store.point(setupAt(e.target)));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") store.clearKept();
  });
  return store;
}
