/** Wire types for the run page: `GET /api/run/<id>/state`, `/paths`, `/flight/<n>` and the live stream. Field names match the server. */
import type { PathsData, RunCost } from "../home/types";

export interface ModelConfig {
  [key: string]: unknown;
}

export interface RunMeta {
  run_id?: string;
  status: string;
  phase?: string | null;
  model?: string | null;
  endpoint?: string | null;
  base_url?: string | null;
  mode?: string | null;
  design_version?: number | null;
  benchmark_version?: number | null;
  construction_class?: string | null;
  starting_design?: string | null;
  copied_from?: string | null;
  copied_from_exists?: boolean;
  turn: number;
  max_turns: number;
  flights_used: number;
  flight_budget: number;
  elapsed_s?: number | null;
  cost?: RunCost | null;
  error?: string | null;
  can_stop?: boolean;
  can_delete?: boolean;
  params?: { model_config?: ModelConfig | null } | null;
  streaming_reasoning?: string | null;
  streaming_content?: string | null;
  active_tool?: string | null;
  active_tool_args?: string | null;
}

export interface Flight {
  index: number;
  wind: string;
  x_land_m: number;
  structural_failure?: boolean;
  break_component?: string | null;
  termination?: string | null;
  peak_stress_ratio?: number;
  out_dir?: string | null;
}

/** Which of a run's flights: the ones the agent flew to test its design, or the held-out ones its score comes from. */
export type FlightSet = "test" | "held_out";

/** A held-out flight in the shape of a test flight: `index` is the seed's id and `wind` its name. */
export interface HeldOutFlight extends Flight {
  regime: string;
  /** The run kept the flight. Otherwise it is flown again when it is opened. */
  saved: boolean;
  /** Its path as x and altitude; empty when it was not saved. */
  points: [number, number][];
  break_index?: number | null;
}

export interface SeedResult {
  seed_id?: number;
  name: string;
  regime: string;
  x_land_m: number;
  y_land_m: number;
  flight_time_s: number;
  peak_stress_ratio: number;
  structural_failure?: boolean;
  break_component?: string | null;
}

export interface Scorecard {
  valid?: boolean;
  primary_score_m?: number | null;
  median_distance_m?: number | null;
  min_distance_m?: number | null;
  max_distance_m?: number | null;
  structural_failure_rate?: number | null;
  seed_results?: SeedResult[];
  validation_errors?: string[];
}

export interface EvalReplay {
  name: string;
  url: string;
}

export interface Design {
  exists?: boolean;
  valid?: boolean;
  name?: string;
  errors?: string[];
  mesh?: unknown;
  yaml_text?: string;
  mass_kg?: number | null;
  v_max_mps?: number | null;
  span_m?: number | null;
  length_m?: number | null;
  cg_m?: number[] | null;
  cg_frame_m?: number[] | null;
  launch?: { speed_mps: number; elevation_deg: number } | null;
}

export interface Reference {
  name?: string;
  primary_score_m?: number | null;
}

export type Paths = PathsData & { reference?: Reference | null };

export interface ToolCall {
  id?: string;
  function?: { name?: string; arguments?: string };
}

export interface Message {
  role: string;
  content?: unknown;
  reasoning_content?: string | null;
  tool_calls?: ToolCall[];
  tool_call_id?: string;
  name?: string;
}

export interface RunState {
  meta: RunMeta;
  design: Design;
  flights?: Flight[];
  scorecard?: Scorecard | null;
  eval_replays?: EvalReplay[];
  held_out?: HeldOutFlight[];
  messages?: Message[];
}

/** One `flights` stream event. */
export interface FlightsPart {
  flights?: Flight[];
  scorecard?: Scorecard | null;
  eval_replays?: EvalReplay[];
  held_out?: HeldOutFlight[];
}

/** One `messages` stream event. */
export interface MessagesPart {
  reset?: boolean;
  start: number;
  messages?: Message[];
}

export interface ReplayFrame {
  t: number;
  x: number;
  y: number;
  z: number;
  airspeed: number;
  alpha_deg: number | null;
  beta_deg: number | null;
  roll_deg: number;
  pitch_deg: number;
  yaw_deg: number;
  load_factor_g: number;
  peak_stress_ratio: number;
}

export interface Replay {
  index: number;
  wind: string;
  frames: ReplayFrame[];
  airframe_source?: string;
  termination?: string | null;
  /** Set for a held-out flight; missing for a test flight. */
  kind?: "held_out";
  /** Held-out only: kept by the run, or simulated again when it was opened. */
  source?: "saved" | "reflown";
}

export type PlateView = "model" | "replay" | "exposure";
