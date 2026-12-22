import { isArchived, type BenchmarkView } from "../lib/benchmark";
import type { CompareResponse, Selection } from "./types";

/** `?runs=a,b` → ["a","b"]; absent or empty → null (every scored run). Order kept, duplicates dropped. */
export function parseRuns(raw: string | null | undefined): string[] | null {
  if (raw == null) return null;
  const ids: string[] = [];
  for (const part of raw.split(",")) {
    const id = part.trim();
    if (id && !ids.includes(id)) ids.push(id);
  }
  return ids.length ? ids : null;
}

/** The value for `?runs=` (ids encoded individually), or null when nothing is selected. */
export function serializeRuns(ids: readonly string[] | null | undefined): string | null {
  const clean = parseRuns((ids ?? []).join(","));
  return clean ? clean.map(encodeURIComponent).join(",") : null;
}

/** Hash for the Compare page: "#/compare" or "#/compare?runs=a,b". */
export function compareHash(ids: readonly string[] | null | undefined): string {
  const q = serializeRuns(ids);
  return q ? `#/compare?runs=${q}` : "#/compare";
}

const plural = (n: number, one: string, many: string) => (n === 1 ? one : many);

/** Plain sentences about requested ids that could not be drawn. */
export function selectionNotes(sel: Selection): string[] {
  const out: string[] = [];
  if (sel.missing.length) {
    out.push(
      `${sel.missing.length} requested ${plural(sel.missing.length, "run does", "runs do")} not exist: ${sel.missing.join(", ")}.`,
    );
  }
  if (sel.unscored.length) {
    out.push(
      `${sel.unscored.length} requested ${plural(sel.unscored.length, "run has", "runs have")} no scorecard yet, so ${plural(sel.unscored.length, "it is", "they are")} not drawn: ${sel.unscored.join(", ")}.`,
    );
  }
  return out;
}

/** "1 run did not finish" / "2 runs did not finish"; null when everything finished. */
export function unfinishedNote(n: number): string | null {
  if (n <= 0) return null;
  return `${n} ${plural(n, "run", "runs")} did not finish`;
}

/** How many scored runs the current and the archived condition groups hold. */
export function versionCounts(data: CompareResponse): { current: number; archive: number } {
  const out = { current: 0, archive: 0 };
  for (const g of data.groups)
    out[isArchived(g.benchmark_version, data.benchmark_version) ? "archive" : "current"] +=
      g.runs.length;
  return out;
}

/** The response narrowed to one benchmark version: its condition groups and its unfinished-run notes. Everything else is computed from this. */
export function filterByView(data: CompareResponse, view: BenchmarkView): CompareResponse {
  const keep = (v: number | undefined) =>
    isArchived(v, data.benchmark_version) === (view === "archive");
  return {
    ...data,
    groups: data.groups.filter((g) => keep(g.benchmark_version)),
    unfinished: data.unfinished.filter((u) => keep(u.benchmark_version)),
  };
}
