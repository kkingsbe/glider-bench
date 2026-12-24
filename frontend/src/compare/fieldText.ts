/**
 * The field's words, strokes and marks, worked out from a model's runs without a browser.
 */
import { metres, noDesign } from "./table";
import type { LandingSpot } from "./field";
import type { Cell, RunTracks } from "./types";

export interface Model {
  setup: string;
  name: string;
  cell: Cell;
}

/** What has been answered about the marked model's runs' tracks. */
export interface TrackAnswers {
  /** By run id; a run is missing until its answer arrives. */
  tracks: Readonly<Record<string, RunTracks>>;
  /** The runs whose request failed. */
  failed: readonly string[];
}

export const landingsOf = (cell: Cell) => cell.runs.flatMap((r) => r.landings);

/** The runs that flew, and so can have tracks. */
export const validRuns = (cell: Cell) => cell.runs.filter((r) => r.valid);

/** Whether an answer about the model's tracks is still on its way. */
export const tracksLoading = (cell: Cell, { tracks, failed }: TrackAnswers): boolean =>
  validRuns(cell).some((r) => !tracks[r.run_id] && !failed.includes(r.run_id));

const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

export interface Facts {
  flights: string;
  notes: string[];
}

/** What the field says about the marked model under its score. */
export function facts(cell: Cell, answers: TrackAnswers): Facts {
  if (noDesign(cell)) return { flights: "", notes: [] };
  const runs = cell.runs.length;
  const n = landingsOf(cell).length;
  const flights = count(n, "flight") + (runs > 1 ? `, ${count(runs, "run")}` : "");
  const notes: string[] = [];
  if (cell.n_invalid) notes.push(`${cell.n_invalid} of ${count(runs, "run")} invalid`);
  // Nothing is said of tracks until every answer is in, or the words would change under the eye.
  if (!tracksLoading(cell, answers)) {
    const tracked = validRuns(cell).map((r) => answers.tracks[r.run_id]);
    const have = tracked.filter((t) => t && "flights" in t).length;
    const why = tracked.find((t) => t && "missing" in t);
    // A whole run without tracks is said, or the tracks would pass for all the flights counted.
    if (have && have < tracked.length) notes.push(`Tracks for ${have} of ${tracked.length} runs`);
    else if (!have && why && "missing" in why) notes.push(why.missing);
    else if (tracked.length && validRuns(cell).every((r) => answers.failed.includes(r.run_id)))
      notes.push("Flight tracks could not be loaded");
  }
  return { flights, notes };
}

/** What the field says when there is no score to show at all; "" when there is one. */
export function emptyText(where: string, models: readonly Model[]): string {
  if (!models.length) return `No scored runs in ${where} yet`;
  return models.every((m) => noDesign(m.cell)) ? `No valid design in ${where} yet` : "";
}

const place = (x: number): string =>
  x < 0 ? `${metres(-x)} m behind the thrower` : `${metres(x)} m`;

/** The sentence a screen reader gets for the drawing. */
export function sentence(
  where: string,
  models: readonly Model[],
  marked: Model | undefined,
  answers: TrackAnswers,
): string {
  const head = `Landing field, ${where}.`;
  if (!marked) return [head, emptyText(where, models)].filter(Boolean).join(" ") + ".";
  if (noDesign(marked.cell)) return `${head} ${marked.name}, no valid design.`;
  const xs = landingsOf(marked.cell).map((l) => l.x_m);
  const { flights, notes } = facts(marked.cell, answers);
  return [
    `${head} ${marked.name}, ${metres(marked.cell.mean_m)} m, ${flights}.`,
    xs.length
      ? `Shortest landing ${place(Math.min(...xs))}, longest ${place(Math.max(...xs))}.`
      : "",
    ...notes.map((t) => `${t.replace(/\.$/, "")}.`),
  ]
    .filter(Boolean)
    .join(" ");
}

export interface NumberLine {
  kind: "name" | "sub" | "bad";
  text: string;
  /** The baseline, px below the top of the block. */
  y: number;
}

/** The lines under the large number, or in its place when there is no valid design. */
export function numberLines(model: Model, { flights, notes }: Facts): NumberLine[] {
  if (noDesign(model.cell))
    return [
      { kind: "name", text: model.name, y: 18 },
      { kind: "bad", text: "no valid design", y: 38 },
    ];
  return [
    { kind: "name", text: model.name, y: 88 },
    { kind: "sub", text: flights, y: 107 },
    ...notes.map((text, i): NumberLine => ({ kind: "sub", text, y: 125 + 18 * i })),
  ];
}

/** Fainter as there are more: 0.62 for 20 flights, 0.36 for 60, 0.28 for 100. */
export const trackOpacity = (flights: number): number =>
  Math.min(0.62, Math.max(0.24, 0.62 * Math.sqrt(20 / Math.max(1, flights))));

export const trackWidth = (flights: number): number => (flights > 30 ? 1 : 1.3);

export function trackPath(
  points: readonly (readonly [number, number])[],
  x: (m: number) => number,
  y: (m: number) => number,
): string {
  return `M${points.map(([d, side]) => `${x(d).toFixed(1)} ${y(side).toFixed(1)}`).join("L")}`;
}

/** An arrowhead `size` px long whose tip is at the spot. */
export function arrowPath({ x, y, arrow }: LandingSpot, size: number): string {
  const half = size * 0.6;
  return {
    up: `M${x} ${y}l${half} ${size}h${-2 * half}Z`,
    down: `M${x} ${y}l${half} ${-size}h${-2 * half}Z`,
    left: `M${x} ${y}l${size} ${-half}v${2 * half}Z`,
    right: `M${x} ${y}l${-size} ${-half}v${2 * half}Z`,
  }[arrow ?? "right"];
}
