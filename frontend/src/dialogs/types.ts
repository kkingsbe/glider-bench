/** Wire types for the endpoint, model and model-settings requests the dialogs make. */

/** A model's launch and sampling settings as the server stores them (sparse). */
export type ModelConfig = Record<string, unknown>;

export interface CostModelRow {
  input?: number | null;
  output?: number | null;
  cache_read?: number | null;
  cache_write?: number | null;
  watts?: number | null;
}

export type CostMode = "" | "tokens" | "energy";

export interface EndpointCost {
  mode?: CostMode | null;
  watts?: number | null;
  usd_per_kwh?: number | null;
  models?: Record<string, CostModelRow>;
}

export interface EndpointProfile {
  name: string;
  base_url: string;
  default_model?: string | null;
  has_key?: boolean;
  cost?: EndpointCost | null;
}

export interface EndpointSettings {
  usd_per_kwh?: number | null;
}

export interface EndpointsResponse {
  profiles: EndpointProfile[];
  settings?: EndpointSettings;
}

export interface EndpointModel {
  id: string;
  loaded?: boolean;
}

/** `{base_url, api_key?}` tests an address that is not (or no longer) a saved profile. */
export type ModelsRequest = string | { base_url: string; api_key?: string };

export interface PriceSuggestion {
  input?: number | null;
  output?: number | null;
  cache_read?: number | null;
  cache_write?: number | null;
  source_key?: string;
}

export interface PriceSuggestionsResponse {
  source?: string | null;
  snapshot_date?: string | null;
  prices: Record<string, PriceSuggestion>;
}

export interface StudioLoaded {
  model?: string;
  context_length?: number;
  native_context_length?: number;
  max_context_length?: number;
}

export interface StudioSaved {
  key: string;
  config: ModelConfig;
}

export interface StudioInfo {
  supported: boolean;
  reason?: string | null;
  saved: StudioSaved[];
  resolved_key?: string | null;
  presets: { name: string; config: ModelConfig }[];
  vram_budget?: { fraction: number; default?: number | null } | null;
  loaded?: StudioLoaded | null;
}

export interface ModelSettingsCatalog {
  schema?: {
    kv_cache_dtypes?: string[];
    speculative_types?: string[];
    load_modes?: string[];
  };
  presets: { name: string; config: ModelConfig }[];
  studio?: StudioInfo | null;
}

/** The meta of a run that "Run again" queues once more; every field is optional because runs differ by origin. */
export interface SourceMeta {
  run_id: string;
  model?: string | null;
  mode?: string | null;
  base_url?: string | null;
  starting_design?: string | null;
  design_version?: number | null;
  construction_class?: string | null;
  max_turns?: number | null;
  params?: Record<string, unknown> | null;
}
