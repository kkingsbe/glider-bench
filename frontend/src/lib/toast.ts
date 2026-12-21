import { useSyncExternalStore } from "react";
import type { ToastOptions } from "../shell/types";

export interface ToastState {
  /** Bumps on every showToast, so a repeated message re-arms the timer. */
  id: number;
  visible: boolean;
  msg: string;
  action: { label: string; run: () => void } | null;
  ms: number;
}

let state: ToastState = { id: 0, visible: false, msg: "", action: null, ms: 3200 };
const listeners = new Set<() => void>();
const set = (next: ToastState) => {
  state = next;
  listeners.forEach((l) => l());
};

/** `action` adds one button (e.g. Undo); the toast then stays longer. */
export function showToast(
  msg: string,
  { action = null, ms = action ? 8000 : 3200 }: ToastOptions = {},
) {
  set({ id: state.id + 1, visible: true, msg, action, ms });
}

export function hideToast() {
  if (state.visible) set({ ...state, visible: false });
}

export function useToast(): ToastState {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => state,
  );
}
