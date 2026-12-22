/** Wire types for `GET /api/compare`. See the shared contract; field names must match the server. */

export type SubmissionKind = "explicit" | "recovered" | "none" | "unknown";
export type CostStatus = "complete" | "lower_bound" | "unpriced" | "unknown" | "untracked";
export type MeasureKey = "usd" | "tokens" | "llm_s" | "wall_s";

export interface Selection {
  /** Null means every run was requested. */
  requested: string[] | null;
  missing: string[];
  unscored: string[];
}

export interface SeedInfo {
  seed_id: number;
  name: string;
  regime: string;
}

export interface Reference {
  name: string;
  score_m: number;
}

export interface Starter {
  score_m: number;
  intact_score_m: number | null;
}

export interface ScoreSummary {
  n: number;
  mean: number | null;
  std: number | null;
  min: number | null;
  max: number | null;
  /** Null unless n >= 3. */
  ci95_low: number | null;
  ci95_high: number | null;
}

export interface GroupCost {
  n_priced: number;
  mean_usd: number | null;
  mean_tokens: number | null;
  mean_llm_s: number | null;
  mean_wall_s: number | null;
}

export interface EfficiencyMeanPoint {
  flights: number;
  score_m: number;
  n: number;
}

export interface ModelGroup {
  id: string;
  model: string;
  model_config: Record<string, unknown> | null;
  color_index: number;
  /** Client-side: unconfigured group beside a configured one of the same model; labelled "default settings". */
  needs_default_label?: boolean;
  run_ids: string[];
  n_unfinished: number;
  score: ScoreSummary;
  mean_intact_m: number | null;
  submit_rate: number | null;
  valid_rate: number | null;
  cost: GroupCost;
  efficiency_mean: EfficiencyMeanPoint[] | null;
}

export interface RegimeStat {
  count: number;
  mean_distance_m: number | null;
  failure_rate: number | null;
}

export interface EfficiencyPoint {
  flights: number;
  score_m: number;
}

export interface RunCost {
  usd: number | null;
  status: CostStatus | null;
  basis: "api" | "energy" | null;
  tokens: number | null;
  llm_s: number | null;
  wall_s: number | null;
}

export interface CompareRun {
  run_id: string;
  model_group: string;
  valid: boolean;
  submission_kind: SubmissionKind;
  /** What the charts plot: 0 when the design is invalid. */
  score_m: number;
  raw_score_m: number | null;
  intact_score_m: number | null;
  median_distance_m: number | null;
  break_rate: number | null;
  seed_scores_m: number[] | null;
  seed_breaks: boolean[] | null;
  regimes: Record<string, RegimeStat>;
  efficiency: EfficiencyPoint[];
  cost: RunCost;
  flights_used: number | null;
  flight_budget: number | null;
  updated_at: number | null;
}

export interface Conditions {
  mode?: string;
  flight_budget?: number;
  [key: string]: unknown;
}

export interface Group {
  key: string;
  label: string;
  /** The group's construction class; missing from an older server (then `conditions.construction_class`, else open). */
  class_id?: string;
  class_label?: string;
  conditions: Conditions;
  /** Missing from an older server (then current). */
  benchmark_version?: number;
  legacy: boolean;
  iterative: boolean;
  seeds: SeedInfo[];
  regimes: string[];
  reference: Reference | null;
  starter: Starter | null;
  checkpoints: number[];
  models: ModelGroup[];
  runs: CompareRun[];
  pareto: Record<MeasureKey, string[]>;
}

export interface UnfinishedRun {
  run_id: string;
  status: string;
  model: string;
  model_group: string | null;
  group_key: string | null;
  benchmark_version?: number;
}

export interface Pair {
  a: string;
  b: string;
  comparable: boolean;
  reason: string | null;
  n_seeds: number | null;
  mean_delta_m: number | null;
  ci95_low_m: number | null;
  ci95_high_m: number | null;
  wins: number | null;
  losses: number | null;
  ties: number | null;
  distinguishable: boolean | null;
}

export interface CompareResponse {
  /** The server's own benchmark version; an older server sends none. */
  benchmark_version?: number;
  generated_at: number;
  selection: Selection;
  groups: Group[];
  unfinished: UnfinishedRun[];
  pair: Pair | null;
}
