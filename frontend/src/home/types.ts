/** Wire types for `GET /api/runs`, `GET /api/run/<id>/paths` and the run stream. Field names match the server. */

export type RunStatus =
  "queued" | "starting" | "running" | "completed" | "failed" | "stopped" | "interrupted";

export interface RunCost {
  usd?: number | null;
  status?: string | null;
  basis?: string | null;
  tokens?: { prompt?: number; output?: number; cached?: number } | null;
  llm_s?: number | null;
  calls?: number;
  calls_by_usage?: { reported?: number } | null;
  warnings?: string[];
  [key: string]: unknown;
}

export interface Run {
  run_id: string;
  status: string;
  phase?: string | null;
  model: string | null;
  endpoint?: string | null;
  mode: string;
  design_version?: number;
  /** The benchmark version the run was scored under; an older server sends none (then current). */
  benchmark_version?: number;
  construction_class?: string | null;
  starting_design?: string | null;
  turn: number;
  max_turns?: number | null;
  flights_used: number;
  flight_budget: number;
  primary_score_m: number | null;
  median_distance_m: number | null;
  structural_failure_rate: number | null;
  started_at?: number | null;
  updated_at: number | null;
  elapsed_s: number;
  cost: RunCost | null;
  error?: string | null;
  can_delete?: boolean;
}

export interface QueueState {
  active: string | null;
  queued: string[];
}

export interface RunsResponse {
  /** The server's own benchmark version; an older server sends none. */
  benchmark_version?: number;
  runs: Run[];
  queue: QueueState;
}

export interface FlightPath {
  index: number;
  wind: string;
  x_land_m: number;
  structural_failure?: boolean;
  break_index?: number | null;
  points?: [number, number][];
}

export interface SeedLanding {
  name?: string;
  regime?: string;
  x_land_m: number;
  structural_failure?: boolean;
}

export interface PathsData {
  run_id?: string;
  primary_score_m?: number | null;
  flights?: FlightPath[];
  seeds?: SeedLanding[];
}

/** The live run's meta as the stream sends it (a superset of the row in `/api/runs`). */
export interface LiveMeta extends Run {
  active_tool?: string | null;
  active_tool_args?: string | Record<string, unknown> | null;
}

export interface LiveDesign {
  exists?: boolean;
  name?: string;
  valid?: boolean;
  errors?: string[];
  mass_kg?: number | null;
  span_m?: number | null;
  cg_m?: number[] | null;
  /** The CG in the frame the design file is written in (station frame), for showing next to the YAML. */
  cg_frame_m?: number[] | null;
}
