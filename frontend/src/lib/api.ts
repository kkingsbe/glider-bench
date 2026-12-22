// Every request Mission Control makes. All functions return parsed JSON and throw ApiError.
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
import type { LiveDesign, LiveMeta, PathsData, RunsResponse } from "../home/types";
import type { FlightsPart, MessagesPart, Replay, RunState } from "../run/types";

export type { EndpointModel, EndpointProfile };

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.message = message;
  }
}

/** Moves finished/interrupted runs to the trash: {deleted: [{run_id, trash_id}], skipped: [{run_id, reason}]}. */
export interface DeleteRunsResult {
  deleted: { run_id: string; trash_id: string }[];
  skipped: { run_id: string; reason: string }[];
}

/** Undo for deleteRuns: {restored: [run_id], skipped: [{trash_id, reason}]}. */
export interface RestoreRunsResult {
  restored: string[];
  skipped: { trash_id: string; reason: string }[];
}

/** Takes waiting runs off the queue; runs that have started are skipped, never stopped. */
export interface UnqueueRunsResult {
  removed: string[];
  skipped: { run_id: string; reason: string }[];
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
  /** A held-out flight by its seed's id. Flown again when the run did not save it, which takes seconds; 409 says why it can't be. */
  heldOut(runId: string, seedId: number): Promise<Replay>;
  stopRun(runId: string): Promise<{ status?: string } | null>;
  /**
   * Live stream for one run. `handlers` has one optional function per event name:
   * meta, design, flights, messages, error. Reconnects after a drop with the latest `since`
   * (the count of messages already received). Returns close().
   */
  stream(runId: string, since: number, handlers?: StreamHandlers): () => void;
  endpoints(): Promise<EndpointsResponse>;
  saveEndpoint(body: Record<string, unknown>): Promise<unknown>;
  deleteEndpoint(name: string): Promise<unknown>;
  /** App-wide cost settings: {usd_per_kwh}. */
  saveCostSettings(body: { usd_per_kwh: number | null }): Promise<{ settings: EndpointSettings }>;
  /** Prices from the bundled LiteLLM snapshot: {endpoint | base_url, models: [ids]}. */
  priceSuggestions(body: { base_url: string; models: string[] }): Promise<PriceSuggestionsResponse>;
  /** `bodyOrName`: a profile name, or {base_url, api_key?}. */
  models(bodyOrName: ModelsRequest): Promise<{ models: EndpointModel[] }>;
  createRuns(body: Record<string, unknown>): Promise<{ run_ids: string[] }>;
  /** Bounds, presets saved here, and what an Unsloth Studio endpoint has saved for `model`. */
  modelSettings(endpoint: string | null, model: string | null): Promise<ModelSettingsCatalog>;
  /** The config as the server will store it (sparse, extra arguments split), or a 400 naming the bad key. */
  validateModelConfig(config: ModelConfig): Promise<{ config: ModelConfig | null }>;
  savePreset(name: string, config: ModelConfig): Promise<{ name: string; config: ModelConfig }>;
  deletePreset(name: string): Promise<unknown>;
  /** Moves finished/interrupted runs to the trash. */
  deleteRuns(runIds: string[]): Promise<DeleteRunsResult>;
  /** Undo for deleteRuns. */
  restoreRuns(trashIds: string[]): Promise<RestoreRunsResult>;
  /** Takes runs that are still waiting off the queue; never stops one that has started. */
  unqueueRuns(runIds: string[]): Promise<UnqueueRunsResult>;
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  const init: RequestInit = { method, headers };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch {
    throw new ApiError(0, "Can't reach Mission Control. Is `gliderbench ui` still running?");
  }
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    /* empty or non-JSON body */
  }
  if (!res.ok) {
    const error = (data as { error?: string } | null | undefined)?.error;
    throw new ApiError(res.status, error || `${res.status} ${res.statusText}`);
  }
  return data as T;
}

const enc = encodeURIComponent;

const api: Api = {
  runs: () => request("GET", "/api/runs"),
  state: (runId) => request("GET", `/api/run/${enc(runId)}/state`),
  paths: (runId) => request("GET", `/api/run/${enc(runId)}/paths`),
  flight: (runId, n) => request("GET", `/api/run/${enc(runId)}/flight/${enc(n)}`),
  heldOut: (runId, seedId) => request("GET", `/api/run/${enc(runId)}/held-out/${enc(seedId)}`),
  createRuns: (body) => request("POST", "/api/runs", body),
  stopRun: (runId) => request("POST", `/api/run/${enc(runId)}/stop`, {}),
  deleteRuns: (runIds) => request("POST", "/api/runs/delete", { run_ids: runIds }),
  restoreRuns: (trashIds) => request("POST", "/api/runs/restore", { trash_ids: trashIds }),
  unqueueRuns: (runIds) => request("POST", "/api/runs/unqueue", { run_ids: runIds }),
  endpoints: () => request("GET", "/api/endpoints"),
  saveEndpoint: (body) => request("POST", "/api/endpoints", body),
  deleteEndpoint: (name) => request("DELETE", `/api/endpoints/${enc(name)}`),
  saveCostSettings: (body) => request("POST", "/api/cost-settings", body),
  priceSuggestions: (body) => request("POST", "/api/endpoints/price-suggestions", body),
  models: (bodyOrName) =>
    request(
      "POST",
      "/api/endpoints/models",
      typeof bodyOrName === "string" ? { endpoint: bodyOrName } : bodyOrName,
    ),
  modelSettings: (endpoint, model) =>
    request("POST", "/api/endpoints/model-settings", { endpoint, model: model || null }),
  validateModelConfig: (config) => request("POST", "/api/model-config/validate", { config }),
  savePreset: (name, config) => request("POST", "/api/model-presets", { name, config }),
  deletePreset: (name) => request("DELETE", `/api/model-presets/${enc(name)}`),

  stream(runId, since, handlers = {}) {
    let es: EventSource | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let closed = false;
    let got = Math.max(0, since || 0);
    const call = (name: keyof StreamHandlers, arg: unknown) => {
      try {
        (handlers[name] as ((a: unknown) => void) | undefined)?.(arg);
      } catch (e) {
        console.error(`stream ${name} handler`, e);
      }
    };
    const open = () => {
      if (closed) return;
      const source = new EventSource(`/api/run/${enc(runId)}/stream?since=${got}`);
      es = source;
      for (const name of ["meta", "design", "flights"] as const) {
        source.addEventListener(name, (ev) =>
          call(name, JSON.parse((ev as MessageEvent<string>).data)),
        );
      }
      source.addEventListener("messages", (ev) => {
        const d = JSON.parse((ev as MessageEvent<string>).data) as MessagesPart & {
          messages: unknown[];
        };
        got = d.reset ? d.messages.length : d.start + d.messages.length;
        call("messages", d);
      });
      source.onerror = (ev) => {
        source.close();
        es = null;
        call("error", ev);
        if (!closed) timer = setTimeout(open, 1500);
      };
    };
    open();
    return () => {
      closed = true;
      clearTimeout(timer);
      es?.close();
    };
  },
};

export default api;
