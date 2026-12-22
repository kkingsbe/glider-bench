/**
 * Benchmark version and the archive. A run or a condition group is current when its benchmark
 * version equals the server's and archived otherwise; a missing version on either side means
 * current (an older server sends none). Pure.
 */

/** The newest benchmark version this build knows; the run page falls back to it when the server's own is not at hand. */
export const KNOWN_BENCHMARK_VERSION = 3;

export type BenchmarkView = "current" | "archive";

export interface Versioned {
  benchmark_version?: number | null;
}

/** Archived: both versions are known and differ. */
export function isArchived(
  version: number | null | undefined,
  current: number | null | undefined,
): boolean {
  return typeof version === "number" && typeof current === "number" && version !== current;
}

/** Archived for the run page, which may not know the server's version: a recorded version lower than any known one. */
export function isArchivedRun(
  version: number | null | undefined,
  current: number | null | undefined = KNOWN_BENCHMARK_VERSION,
): boolean {
  return isArchived(version, current);
}

export interface Split<T> {
  current: T[];
  archive: T[];
}

/** Current and archived items, each in the order given. */
export function splitByVersion<T extends Versioned>(
  items: readonly T[],
  current: number | null | undefined,
): Split<T> {
  const out: Split<T> = { current: [], archive: [] };
  for (const it of items)
    (isArchived(it.benchmark_version, current) ? out.archive : out.current).push(it);
  return out;
}

/** `view=archive` → "archive"; anything else, or nothing → "current". */
export function parseView(raw: string | null | undefined): BenchmarkView {
  return raw === "archive" ? "archive" : "current";
}

/** The view a page shows: the archive only while there is one to show. */
export function effectiveView(view: BenchmarkView, archiveCount: number): BenchmarkView {
  return view === "archive" && archiveCount > 0 ? "archive" : "current";
}

/** The search params with `view` set (archive) or removed (current); every other parameter is kept, in order. */
export function withView(params: URLSearchParams, view: BenchmarkView): URLSearchParams {
  const next = new URLSearchParams(params);
  if (view === "archive") next.set("view", "archive");
  else next.delete("view");
  return next;
}

/** A hash such as "#/compare" or "#/compare?runs=a" with its `view` parameter set or removed. */
export function hashWithView(hash: string, view: BenchmarkView): string {
  const q = hash.indexOf("?");
  const path = q < 0 ? hash : hash.slice(0, q);
  const rest = withView(new URLSearchParams(q < 0 ? "" : hash.slice(q + 1)), view).toString();
  return rest ? `${path}?${rest}` : path;
}

/** What the archive is, in one plain sentence; shown beside the switch while the archive is the view. */
export const ARCHIVE_NOTE =
  "The archive holds runs made under earlier versions of the benchmark, with other rules or other instructions. Their scores are not comparable with current runs.";
