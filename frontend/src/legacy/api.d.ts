// Hand-written types for the parts of api.js the React code uses.
import type { LiveDesign, LiveMeta, PathsData, RunsResponse } from "../home/types";
import type { FlightsPart, MessagesPart, Replay, RunState } from "../run/types";
import type {
  EndpointModel,
  EndpointProfile,
  EndpointSettings,
  EndpointsResponse,
  ModelConfig,
  ModelSettingsCatalog,
  ModelsRequest,
  PriceSuggestionsResponse,
} from "../dialogs/types";

export type { EndpointModel, EndpointProfile };

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string);
}

export interface DeleteRunsResult {
  deleted: { run_id: string; trash_id: string }[];
  skipped: { run_id: string; reason: string }[];
}

export interface RestoreRunsResult {
  restored: string[];
  skipped: { trash_id: string; reason: string }[];
}

export interface StreamHandlers {
  meta?: (meta: LiveMeta) => void;
  design?: (design: LiveDesign) => void;
  flights?: (flights: FlightsPart) => void;
  messages?: (messages: MessagesPart) => void;
  error?: (event: Event) => void;
}

export interface Api {
  runs(): Promise<RunsResponse>;
  state(runId: string): Promise<RunState>;
  paths(runId: string): Promise<PathsData>;
  flight(runId: string, n: number): Promise<Replay>;
  stopRun(runId: string): Promise<{ status?: string } | null>;
  /** Live stream for one run; returns close(). */
  stream(runId: string, since: number, handlers?: StreamHandlers): () => void;
  endpoints(): Promise<EndpointsResponse>;
  saveEndpoint(body: Record<string, unknown>): Promise<unknown>;
  deleteEndpoint(name: string): Promise<unknown>;
  /** App-wide cost settings. */
  saveCostSettings(body: { usd_per_kwh: number | null }): Promise<{ settings: EndpointSettings }>;
  priceSuggestions(body: { base_url: string; models: string[] }): Promise<PriceSuggestionsResponse>;
  /** `bodyOrName`: a profile name, or {base_url, api_key?}. */
  models(bodyOrName: ModelsRequest): Promise<{ models: EndpointModel[] }>;
  createRuns(body: Record<string, unknown>): Promise<{ run_ids: string[] }>;
  modelSettings(endpoint: string | null, model: string | null): Promise<ModelSettingsCatalog>;
  validateModelConfig(config: ModelConfig): Promise<{ config: ModelConfig | null }>;
  savePreset(name: string, config: ModelConfig): Promise<{ name: string; config: ModelConfig }>;
  deletePreset(name: string): Promise<unknown>;
  deleteRuns(runIds: string[]): Promise<DeleteRunsResult>;
  restoreRuns(trashIds: string[]): Promise<RestoreRunsResult>;
}

declare const api: Api;
export default api;
