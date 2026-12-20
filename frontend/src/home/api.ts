import { useQuery } from "@tanstack/react-query";
import api from "../legacy/api.js";
import type { RunsResponse } from "./types";

export const POLL_MS = 3000;
export const RUNS_KEY = ["runs"] as const;

/**
 * The runs list and the queue, every 3 s. A failed poll keeps what was fetched last (the page
 * says it may be out of date) and tries again on the next tick, so there is no retry backoff.
 */
export function useRuns() {
  return useQuery<RunsResponse, Error>({
    queryKey: RUNS_KEY,
    queryFn: () => api.runs(),
    refetchInterval: POLL_MS,
    retry: false,
  });
}
