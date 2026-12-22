import { classRank, DEFAULT_CLASS } from "../lib/classes";
import type { Column, CompareResponse, Edition, Mode, Start } from "./types";

/** What the second chart puts distance against. */
export type Measure = "time" | "tokens" | "usd";

/** What the page shows. The address holds the same thing, without what is at its default. */
export interface View {
  edition: string;
  mode: Mode;
  start: Start;
  settings: string;
  /** The class the table is sorted by, and the one the plate and charts show. */
  classId: string;
  x: Measure;
}

export const STARTS: readonly Start[] = ["blank", "starter"];

export function editionOf(data: CompareResponse, id: string): Edition {
  return (
    data.editions.find((e) => e.id === id) ??
    data.editions.find((e) => e.current) ??
    data.editions[0]!
  );
}

/** The modes the switch offers: always iterative and one-shot, and any other the edition has. */
export function modesOf(ed: Edition): Mode[] {
  return [...new Set<Mode>(["iterative", "one_shot", ...ed.columns.map((c) => c.mode)])];
}

/** The settings its runs were made under, the defaults first. */
export function settingsOf(ed: Edition): string[] {
  return [...new Set(ed.columns.map((c) => c.settings))].sort();
}

/** Every class with a scored run in the edition, whatever the mode or start, so columns stay when a switch is used. */
export function classesOf(ed: Edition): { id: string; label: string }[] {
  const labels = new Map(ed.columns.map((c) => [c.class_id, c.class_label]));
  return [...labels]
    .map(([id, label]) => ({ id, label }))
    .sort((a, b) => classRank(a.id) - classRank(b.id) || a.id.localeCompare(b.id));
}

/** The columns of the one table a view shows. */
export function columnsOf(ed: Edition, view: Omit<View, "x" | "classId">): Column[] {
  return ed.columns.filter(
    (c) => c.mode === view.mode && c.start === view.start && c.settings === view.settings,
  );
}

export function measuresOf(columns: readonly Column[]): Measure[] {
  const priced = columns.some((c) => c.cells.some((x) => x.usd != null));
  return priced ? ["time", "tokens", "usd"] : ["time", "tokens"];
}

const pick = <T>(wanted: unknown, offered: readonly T[], fallback: T): T =>
  offered.includes(wanted as T) ? (wanted as T) : fallback;

type Wanted = { [K in keyof View]?: string | null };

function resolve(want: Wanted, data: CompareResponse): { view: View; defaults: View } {
  const ed = editionOf(data, want.edition ?? "");
  const settings = settingsOf(ed);
  const classes = classesOf(ed).map((c) => c.id);
  const defaults: View = {
    edition: editionOf(data, "").id,
    mode: "iterative",
    start: "blank",
    settings: settings[0] ?? "",
    classId: classes.includes(DEFAULT_CLASS) ? DEFAULT_CLASS : (classes[0] ?? DEFAULT_CLASS),
    x: "time",
  };
  const table = {
    edition: ed.id,
    mode: pick(want.mode, modesOf(ed), defaults.mode),
    start: pick(want.start, STARTS, defaults.start),
    settings: pick(want.settings, settings, defaults.settings),
  };
  return {
    defaults,
    view: {
      ...table,
      classId: pick(want.classId, classes, defaults.classId),
      x: pick(want.x, measuresOf(columnsOf(ed, table)), defaults.x),
    },
  };
}

const PARAMS: readonly [string, keyof View][] = [
  ["version", "edition"],
  ["mode", "mode"],
  ["start", "start"],
  ["settings", "settings"],
  ["class", "classId"],
  ["x", "x"],
];

/** The view an address asks for. What the data doesn't have falls back to its default. */
export function readView(params: URLSearchParams, data: CompareResponse): View {
  const want: Wanted = {};
  for (const [param, key] of PARAMS) want[key] = params.get(param);
  return resolve(want, data).view;
}

export function writeView(wanted: View, data: CompareResponse): URLSearchParams {
  const { view, defaults } = resolve(wanted, data);
  const out = new URLSearchParams();
  for (const [param, key] of PARAMS) if (view[key] !== defaults[key]) out.set(param, view[key]);
  return out;
}
