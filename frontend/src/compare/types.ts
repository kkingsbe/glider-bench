/** The wire types of GET /api/compare and GET /api/compare/gliders. */

export type Mode = "iterative" | "one_shot" | "sample_efficient";
export type Start = "starter" | "blank";

export interface CompareResponse {
  benchmark_version: number;
  generated_at: number;
  /** Newest first; the current version is always present. */
  editions: Edition[];
}

/** One entry of the version picker. */
export interface Edition {
  /** "3"; "1-d1" and "1-d2" when a version has two design formats. */
  id: string;
  label: string;
  current: boolean;
  waiting: { queued: number; running: number };
  setups: Setup[];
  columns: Column[];
}

/** A model together with its settings. */
export interface Setup {
  id: string;
  model: string;
  model_config: Record<string, unknown> | null;
}

/** One class under one mode, starting design and settings. */
export interface Column {
  class_id: string;
  class_label: string;
  mode: Mode;
  start: Start;
  /** What differs from the default conditions, "" when nothing does. */
  settings: string;
  reference: { name: string; score_m: number } | null;
  starter_m: number | null;
  cells: Cell[];
}

export interface Cell {
  setup: string;
  mean_m: number;
  /** Half the 95% interval; null below three runs. */
  plus_minus_m: number | null;
  n_invalid: number;
  same_as_starter: boolean;
  wall_s: number | null;
  tokens: number | null;
  usd: number | null;
  /** null for one-shot, and when a run doesn't say how many flights it used. */
  curve: { flights: number; score_m: number; flying: boolean }[] | null;
  /** Best first. */
  runs: CellRun[];
}

export interface CellRun {
  run_id: string;
  /** 0 when invalid. */
  score_m: number;
  valid: boolean;
  submission_kind: "explicit" | "recovered" | "none" | "unknown";
  wall_s: number | null;
  tokens: number | null;
  usd: number | null;
  flights_used: number | null;
  flight_budget: number | null;
}

/** A finished run's glider from above, or why there is no drawing, in words for the page. */
export type Glider =
  | {
      span_m: number;
      length_m: number;
      /** Metres: x to the glider's right, y toward its nose. */
      shapes: { kind: "surface" | "member" | "pod"; points: [number, number][] }[];
    }
  | { missing: string };
