/** Which dialogs are open. The shell opens them through here; `DialogHost` renders them. */
import { useSyncExternalStore } from "react";
import type { SourceMeta } from "./types";

export interface NewRunRequest {
  id: number;
  /** A run's meta, to queue it again with the same settings. */
  from: SourceMeta | null;
  onCreated: (ids: string[]) => void;
}

export interface EndpointsRequest {
  id: number;
  /** Called when the dialog closes. */
  onChange: () => void;
}

export interface DialogsState {
  newRun: NewRunRequest | null;
  endpoints: EndpointsRequest | null;
}

let state: DialogsState = { newRun: null, endpoints: null };
let seq = 0;
const listeners = new Set<() => void>();

function set(next: DialogsState) {
  state = next;
  for (const l of listeners) l();
}

export const dialogs = {
  get: () => state,
  subscribe(l: () => void) {
    listeners.add(l);
    return () => void listeners.delete(l);
  },
  /** Ignored while a New run dialog is already open. */
  openNewRun(req: Omit<NewRunRequest, "id">) {
    if (state.newRun) return;
    set({ ...state, newRun: { ...req, id: ++seq } });
  },
  closeNewRun(id: number) {
    if (state.newRun?.id === id) set({ ...state, newRun: null });
  },
  /** Ignored while an Endpoints dialog is already open. */
  openEndpoints(req: Omit<EndpointsRequest, "id">) {
    if (state.endpoints) return;
    set({ ...state, endpoints: { ...req, id: ++seq } });
  },
  closeEndpoints(id: number) {
    if (state.endpoints?.id === id) set({ ...state, endpoints: null });
  },
};

export function useDialogs(): DialogsState {
  return useSyncExternalStore(dialogs.subscribe, dialogs.get);
}
