import { useQueries, useQuery, type UseQueryResult } from "@tanstack/react-query";
import api from "../lib/api";
import { toFlights, type Flight } from "./plate";
import type { CompareResponse, Glider } from "./types";

const REFRESH_MS = 15_000;

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, { signal });
  if (!res.ok) {
    let detail = "";
    try {
      detail = ((await res.json()) as { error?: string }).error ?? "";
    } catch {
      /* not JSON */
    }
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export function useCompare() {
  return useQuery({
    queryKey: ["compare"],
    queryFn: ({ signal }) => getJson<CompareResponse>("/api/compare", signal),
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

const MAX_IDS = 60;
interface Waiting {
  id: string;
  resolve: (g: Glider) => void;
  reject: (e: unknown) => void;
}
let waiting: Waiting[] = [];

async function sendWaiting(): Promise<void> {
  const all = waiting;
  waiting = [];
  for (let i = 0; i < all.length; i += MAX_IDS) {
    const batch = all.slice(i, i + MAX_IDS);
    const ids = batch.map((w) => encodeURIComponent(w.id)).join(",");
    try {
      const { gliders } = await getJson<{ gliders: Record<string, Glider> }>(
        `/api/compare/gliders?runs=${ids}`,
      );
      for (const w of batch) {
        const g = gliders[w.id];
        if (g) w.resolve(g);
        else w.reject(new Error("The server left this run out"));
      }
    } catch (e) {
      for (const w of batch) w.reject(e);
    }
  }
}

/** One run's glider. All that are asked for together share one request, so a whole row needs one. */
export function fetchGlider(id: string): Promise<Glider> {
  return new Promise((resolve, reject) => {
    if (!waiting.length) setTimeout(() => void sendWaiting(), 0);
    waiting.push({ id, resolve, reject });
  });
}

const gliderByRun = (
  results: UseQueryResult<{ id: string; glider: Glider }>[],
): Record<string, Glider> =>
  Object.fromEntries(results.flatMap((r) => (r.data ? [[r.data.id, r.data.glider] as const] : [])));

/** The gliders of finished runs, by run id. A run is missing until its glider arrives. */
export function useGliders(runIds: readonly string[]): Record<string, Glider> {
  return useQueries({
    queries: runIds.map((id) => ({
      queryKey: ["compare-glider", id],
      queryFn: async () => ({ id, glider: await fetchGlider(id) }),
      staleTime: Infinity,
      gcTime: Infinity,
      retry: 1,
    })),
    combine: gliderByRun,
  });
}
