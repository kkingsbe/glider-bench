import type { Cell, CellRun, Column, CompareResponse, Edition } from "../types";

export const run = (run_id: string, score_m: number, more: Partial<CellRun> = {}): CellRun => ({
  run_id,
  score_m,
  valid: true,
  submission_kind: "explicit",
  wall_s: 1200,
  tokens: 4_000_000,
  usd: null,
  flights_used: 20,
  flight_budget: 20,
  landings: [],
  curve: null,
  ...more,
});

/** A cell with one run for each score; null is an invalid design. */
export function cell(
  setup: string,
  scores: (number | null)[],
  more: Partial<Cell> = {},
  runMore: Partial<CellRun> = {},
): Cell {
  const runs = scores.map((v, i) =>
    run(`${setup}_${i + 1}`, v ?? 0, { valid: v !== null, ...runMore }),
  );
  return {
    setup,
    mean_m: runs.reduce((a, r) => a + r.score_m, 0) / runs.length,
    plus_minus_m: scores.length >= 3 ? 4.46 : null,
    n_invalid: scores.filter((v) => v === null).length,
    same_as_starter: false,
    wall_s: 1200,
    tokens: 4_000_000,
    usd: null,
    curve: null,
    runs,
    ...more,
  };
}

const LABELS: Record<string, string> = { open: "Open", chuck: "Chuck", built_up: "Built-up" };

export const column = (class_id: string, cells: Cell[], more: Partial<Column> = {}): Column => ({
  class_id,
  class_label: LABELS[class_id] ?? class_id,
  mode: "iterative",
  start: "blank",
  settings: "",
  reference: { name: `reference_${class_id}`, score_m: class_id === "open" ? 46.88 : 31.96 },
  starter_m: null,
  cells,
  ...more,
});

export const edition = (id: string, columns: Column[], more: Partial<Edition> = {}): Edition => ({
  id,
  label: `v${id}`,
  current: false,
  waiting: { queued: 0, running: 0 },
  setups: ["ant", "bee", "cat", "dog", "eel"].map((s) => ({
    id: s,
    model: `lab/${s}`,
    model_config: null,
  })),
  columns,
  ...more,
});

/**
 * Two versions. In the older one Open has bee ahead of ant, cat flew only Chuck, dog only one-shot,
 * and eel nothing; Built-up was only flown one-shot.
 */
export const sampleResponse: CompareResponse = {
  benchmark_version: 4,
  generated_at: 0,
  editions: [
    edition("4", [], { current: true, setups: [], waiting: { queued: 72, running: 1 } }),
    edition("3", [
      column("chuck", [cell("cat", [12]), cell("ant", [25])]),
      column("open", [cell("ant", [20, 22, 24]), cell("bee", [31.4])]),
      column("open", [cell("bee", [19.7], { same_as_starter: true })], {
        start: "starter",
        starter_m: 19.7,
      }),
      column("built_up", [cell("dog", [9], {}, { flight_budget: 0, flights_used: 0 })], {
        mode: "one_shot",
      }),
      column("open", [cell("ant", [8], { usd: 0.4 })], { settings: "noisy sensors" }),
    ]),
  ],
};
