// Hand-written types for the parts of api.js the React shell uses.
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

export interface Api {
  endpoints(): Promise<{ profiles: EndpointProfile[] }>;
  models(endpointName: string): Promise<{ models: EndpointModel[] }>;
  deleteRuns(runIds: string[]): Promise<DeleteRunsResult>;
  restoreRuns(trashIds: string[]): Promise<RestoreRunsResult>;
}

declare const api: Api;
export default api;
