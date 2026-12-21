import type { Api } from "../legacy/api.js";

export interface ToastOptions {
  action?: { label: string; run: () => void } | null;
  ms?: number;
}

/** What the shell hands to the pages: the API, navigation, the toast and the run actions. */
export interface ShellCtx {
  api: Api;
  /** Go to a hash such as "#/run/x"; the current hash re-renders the page. */
  navigate: (hash: string) => void;
  theme: () => "light" | "dark";
  toast: (msg: string, opts?: ToastOptions) => void;
  /** Resolves to the run ids actually deleted; rejects with ApiError if the request failed. */
  deleteRuns: (ids: string[]) => Promise<string[]>;
  runAgain: (meta: unknown) => void;
}
