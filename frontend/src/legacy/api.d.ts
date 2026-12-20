// Hand-written types for the parts of api.js the React code uses.
import type { LiveDesign, LiveMeta, PathsData, RunsResponse } from "../home/types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string);
}

export interface EndpointProfile {
  name: string;
  base_url: string;
  has_key?: boolean;
}

export interface EndpointModel {
  id: string;
  loaded?: boolean;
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
  flights?: (flights: unknown) => void;
  messages?: (messages: unknown) => void;
  error?: (event: Event) => void;
}

export interface Api {
  runs(): Promise<RunsResponse>;
  paths(runId: string): Promise<PathsData>;
  stopRun(runId: string): Promise<unknown>;
  /** Live stream for one run; returns close(). */
  stream(runId: string, since: number, handlers?: StreamHandlers): () => void;
  endpoints(): Promise<{ profiles: EndpointProfile[] }>;
  models(endpointName: string): Promise<{ models: EndpointModel[] }>;
  deleteRuns(runIds: string[]): Promise<DeleteRunsResult>;
  restoreRuns(trashIds: string[]): Promise<RestoreRunsResult>;
}

declare const api: Api;
export default api;
