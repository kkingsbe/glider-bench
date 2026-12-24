import { useQueries, useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import api from "../lib/api";
import type { TrackAnswers } from "./fieldText";
import { toFlights, type Flight } from "./plate";
import type { CompareResponse, Glider, RunTracks } from "./types";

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

interface Waiting<T> {
  id: string;
  resolve: (v: T) => void;
  reject: (e: unknown) => void;
}

/**
 * Asks for one run's answer. All that are asked for together share one request, or several when
 * there are more than the server takes at once.
 */
function together<T>(max: number, url: string, key: "gliders" | "tracks") {
  let waiting: Waiting<T>[] = [];
  const send = async (batch: Waiting<T>[]) => {
    const ids = batch.map((w) => encodeURIComponent(w.id)).join(",");
    try {
      const got = (await getJson<Record<string, Record<string, T>>>(`${url}?runs=${ids}`))[key]!;
      for (const w of batch) {
        const v = got[w.id];
        if (v) w.resolve(v);
        else w.reject(new Error("The server left this run out"));
      }
    } catch (e) {
      for (const w of batch) w.reject(e);
    }
  };
  return (id: string): Promise<T> =>
    new Promise((resolve, reject) => {
      if (!waiting.length)
        setTimeout(() => {
          const all = waiting;
          waiting = [];
          for (let i = 0; i < all.length; i += max) void send(all.slice(i, i + max));
        }, 0);
      waiting.push({ id, resolve, reject });
    });
}

/** One run's glider, so a whole row needs one request. */
export const fetchGlider = together<Glider>(60, "/api/compare/gliders", "gliders");

const fetchTracks = together<RunTracks>(12, "/api/compare/tracks", "tracks");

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

/** How long the same runs are wanted before the pointer is taken to have stopped on them, ms. */
const ASK = 50;

/**
 * The ground tracks of the marked model's runs. In a new `scene` they are asked for at once. After
 * that only once the same runs have been wanted for a moment, so a pointer passing down the
 * standings asks for nothing; the moment is short enough for the answer to be in by the time the
 * number takes its place. A finished run's answer is kept. A run is missing until it arrives.
 */
export function useTracks(runIds: readonly string[], scene: string): TrackAnswers {
  const wanted = runIds.join(",");
  const [rested, setRested] = useState(() => ({ scene, wanted }));
  // At once, in the render that brings the new scene: nothing is passing over it yet.
  if (rested.scene !== scene) setRested({ scene, wanted });
  useEffect(() => {
    const timer = setTimeout(() => setRested({ scene, wanted }), ASK);
    return () => clearTimeout(timer);
  }, [scene, wanted]);
  const combine = useCallback(
    (results: UseQueryResult<RunTracks>[]): TrackAnswers => {
      const ids = wanted ? wanted.split(",") : [];
      return {
        tracks: Object.fromEntries(
          results.flatMap((r, i) => (r.data ? [[ids[i]!, r.data] as const] : [])),
        ),
        failed: results.flatMap((r, i) => (r.isError && !r.data ? [ids[i]!] : [])),
      };
    },
    [wanted],
  );
  return useQueries({
    queries: runIds.map((id) => ({
      queryKey: ["compare-tracks", id],
      queryFn: () => fetchTracks(id),
      enabled: rested.wanted === wanted,
      staleTime: Infinity,
      gcTime: Infinity,
      retry: 1,
    })),
    combine,
  });
}
