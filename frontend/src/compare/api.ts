import { useQuery } from "@tanstack/react-query";
import { markDefaultLabels } from "./labels";
import { serializeRuns } from "./select";
import type { CompareResponse } from "./types";

export const REFRESH_MS = 15_000;

export const compareKey = (runs: string | null) => ["compare", runs] as const;

export async function fetchCompare(
  runs: string | null,
  signal?: AbortSignal,
): Promise<CompareResponse> {
  const url = runs ? `/api/compare?runs=${runs}` : "/api/compare";
  const res = await fetch(url, { signal: signal ?? null });
  if (!res.ok) {
    let detail = "";
    try {
      detail = ((await res.json()) as { error?: string }).error ?? "";
    } catch {
      /* not JSON */
    }
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return markDefaultLabels((await res.json()) as CompareResponse);
}

/** `ids` is the parsed selection; the query key holds its serialised form so equal selections share a cache entry. */
export function useCompare(ids: string[] | null) {
  const runs = serializeRuns(ids);
  return useQuery({
    queryKey: compareKey(runs),
    queryFn: ({ signal }) => fetchCompare(runs, signal),
    // Poll only while the tab is visible; TanStack also refetches on window focus.
    refetchInterval: () => (document.visibilityState === "visible" ? REFRESH_MS : false),
    refetchIntervalInBackground: false,
  });
}
