import { useQueries, useQuery, type UseQueryResult } from "@tanstack/react-query";
import api from "../lib/api";
import { toFlights, type Flight } from "./plate";
import type { CompareResponse } from "./types";

const REFRESH_MS = 15_000;

async function fetchCompare(signal: AbortSignal): Promise<CompareResponse> {
  const res = await fetch("/api/compare", { signal });
  if (!res.ok) {
    let detail = "";
    try {
      detail = ((await res.json()) as { error?: string }).error ?? "";
    } catch {
      /* not JSON */
    }
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return (await res.json()) as CompareResponse;
}

export function useCompare() {
  return useQuery({
    queryKey: ["compare"],
    queryFn: ({ signal }) => fetchCompare(signal),
    // Poll only while the tab is visible; TanStack also refetches on window focus.
    refetchInterval: () => (document.visibilityState === "visible" ? REFRESH_MS : false),
    refetchIntervalInBackground: false,
  });
}

interface RunFlights {
  id: string;
  flights: Flight[];
}

const byRun = (results: UseQueryResult<RunFlights>[]): Record<string, Flight[]> =>
  Object.fromEntries(results.flatMap((r) => (r.data ? [[r.data.id, r.data.flights]] : [])));

/** The test flights of scored runs, by run id. A run is missing until its flights arrive, and for good if they can't be read. */
export function useFlights(runIds: readonly string[]): Record<string, Flight[]> {
  return useQueries({
    queries: runIds.map((id) => ({
      queryKey: ["compare-flights", id],
      queryFn: async (): Promise<RunFlights> => ({
        id,
        flights: toFlights((await api.paths(id)).flights),
      }),
      // A scored run is finished: its flights don't change.
      staleTime: Infinity,
      gcTime: Infinity,
      retry: 1,
    })),
    combine: byRun,
  });
}
