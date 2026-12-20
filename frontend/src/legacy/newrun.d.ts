import type { Api } from "./api.js";

export function openNewRun(opts: {
  api: Api;
  onCreated: (ids: string[]) => void;
  from?: unknown;
}): void;

export function openEndpointManager(opts: { api: Api; onChange: () => void }): void;
