/**
 * Fetching each run's flight paths for the table's signature column and the idle plate:
 * lazily, at most three requests at a time, cached per run by what changes the paths
 * (status, flights used, primary score), and a failed request is tried again after a backoff.
 */
import type { PathsData, Run } from "./types";

export const MAX_INFLIGHT = 3;
/** A failed paths request is tried again after 10 s, then 30 s, then every 60 s (on the poll that follows). */
export const RETRY_MS: readonly number[] = [10_000, 30_000, 60_000];

export interface CacheEntry {
  key: string;
  data: PathsData | null;
  failed?: boolean;
  tries?: number;
  at?: number;
}

/** What a run's cached paths were fetched for; a change refetches. */
export const sigKey = (r: Pick<Run, "status" | "flights_used" | "primary_score_m">): string =>
  `${r.status}|${r.flights_used}|${r.primary_score_m}`;

export const retryDelay = (tries: number): number =>
  RETRY_MS[Math.min(Math.max(tries, 1), RETRY_MS.length) - 1]!;

/** True when `entry` still answers for `key`: fetched for it, and not a failure whose backoff has passed. */
export function isFresh(entry: CacheEntry | undefined, key: string, now: number): boolean {
  if (!entry || entry.key !== key) return false;
  if (!entry.failed) return true;
  return now - (entry.at ?? 0) < retryDelay(entry.tries ?? 1);
}

export interface LoaderState {
  /** Immutable: replaced on every change, so it works as a store snapshot. */
  cache: ReadonlyMap<string, CacheEntry>;
  pending: number;
  inflight: number;
}

type KeyedRun = Pick<Run, "status" | "flights_used" | "primary_score_m">;

export class PathLoader {
  private cache: ReadonlyMap<string, CacheEntry> = new Map();
  private pending = new Set<string>();
  private fetching = new Set<string>();
  private inflight = 0;
  private disposed = false;
  private runs: ReadonlyMap<string, KeyedRun & { run_id: string }> = new Map();
  private visible = new Set<string>();
  private listeners = new Set<() => void>();
  private state: LoaderState = { cache: this.cache, pending: 0, inflight: 0 };

  constructor(
    private readonly fetchPaths: (id: string) => Promise<PathsData>,
    private readonly now: () => number = Date.now,
  ) {}

  /** The runs as the list has them now: a queued fetch is made for the run's latest key. */
  setRuns(runs: ReadonlyMap<string, KeyedRun & { run_id: string }>): void {
    this.runs = runs;
  }

  /** A row scrolled into (or out of) the lazy-loading margin; one coming into view is fetched. */
  setVisible(id: string, visible: boolean): void {
    if (!visible) {
      this.visible.delete(id);
      return;
    }
    this.visible.add(id);
    const r = this.runs.get(id);
    if (r) this.ensure(r);
  }

  isVisible(id: string): boolean {
    return this.visible.has(id);
  }

  subscribe = (fn: () => void): (() => void) => {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  };

  getState = (): LoaderState => this.state;

  /** True when nothing is waiting or on its way. */
  get settled(): boolean {
    return this.pending.size === 0 && this.inflight === 0;
  }

  /** Starts (or resumes) fetching; the returned function stops it. Pairs with an effect, which StrictMode runs twice. */
  activate(): () => void {
    this.disposed = false;
    this.pump();
    return () => {
      this.disposed = true;
    };
  }

  /** Queues a fetch for `r` unless it is queued, cached for its key, or waiting out a backoff. */
  ensure(r: KeyedRun & { run_id: string }): void {
    if (this.disposed || r.status === "queued") return;
    if (isFresh(this.cache.get(r.run_id), sigKey(r), this.now())) return;
    if (this.pending.has(r.run_id) || this.fetching.has(r.run_id)) return; // one request per run and key
    this.pending.add(r.run_id);
    this.pump();
  }

  private store(id: string, entry: CacheEntry): void {
    this.cache = new Map(this.cache).set(id, entry);
  }

  private publish(): void {
    this.state = { cache: this.cache, pending: this.pending.size, inflight: this.inflight };
    for (const fn of [...this.listeners]) fn();
  }

  private pump(): void {
    let changed = false;
    while (this.inflight < MAX_INFLIGHT && this.pending.size && !this.disposed) {
      const id = this.pending.values().next().value as string;
      this.pending.delete(id);
      const r = this.runs.get(id);
      if (!r) continue;
      const key = sigKey(r);
      this.inflight++;
      this.fetching.add(id);
      changed = true;
      void this.fetchPaths(id)
        .then(
          (data) => {
            this.store(id, { key, data });
          },
          () => {
            const p = this.cache.get(id);
            this.store(id, {
              key,
              data: null,
              failed: true,
              tries: (p && p.failed && p.key === key ? (p.tries ?? 0) : 0) + 1,
              at: this.now(),
            });
          },
        )
        .then(() => {
          this.inflight--;
          this.fetching.delete(id);
          if (this.disposed) return;
          this.pump();
          this.publish();
        });
    }
    if ((changed || this.pending.size !== this.state.pending) && !this.disposed) this.publish();
  }
}
