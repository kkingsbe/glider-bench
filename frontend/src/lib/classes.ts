// Construction classes: the wire types of GET /api/classes, a query hook for it, and the labels and display order the UI shares.
import { useQuery } from "@tanstack/react-query";

export interface ClassReference {
  name: string;
  score_m: number;
}

export interface ClassInfo {
  id: string;
  label: string;
  /** One line on what the class is for. */
  intent: string;
  /** Build methods, span and carbon limits, separated by " · "; null when there is nothing class-specific. */
  rules: string | null;
  max_span_m: number | null;
  /** null: no limit; 0: none allowed. */
  carbon_limit_g: number | null;
  reference: ClassReference | null;
  starter_score_m: number | null;
}

export interface ClassesResponse {
  default_design_version: number;
  /** Keyed by design version as a string; each list is in display order. */
  versions: Record<string, ClassInfo[]>;
}

/** The label of each class, for when the server has not sent one (an older server, or a class it does not know). */
export const CLASS_LABELS: Readonly<Record<string, string>> = {
  open: "Open",
  chuck: "Chuck",
  built_up: "Built-up",
  foamie: "Foamie",
  printed: "Printed",
  balsa_rib: "Balsa rib",
  foamboard: "Foamboard",
  printed_pla: "Printed PLA",
};

/** Display order: design v2 classes, then the v1 ones. Unknown classes go last. */
export const CLASS_ORDER: readonly string[] = Object.keys(CLASS_LABELS);

export const DEFAULT_CLASS = "open";

export function classLabel(id: string | null | undefined): string {
  if (!id) return CLASS_LABELS[DEFAULT_CLASS]!;
  return CLASS_LABELS[id] ?? id.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

/** Position of a class in the display order. */
export function classRank(id: string | null | undefined): number {
  const i = CLASS_ORDER.indexOf(id || DEFAULT_CLASS);
  return i < 0 ? CLASS_ORDER.length : i;
}

/** The class to name next to a run: null for Open (or none recorded), which needs no mention. */
export function classToShow(id: string | null | undefined): string | null {
  return !id || id === DEFAULT_CLASS ? null : classLabel(id);
}

/** What the picker offers before the server has answered, or when it is too old to know: just Open. */
export const FALLBACK_CLASSES: readonly ClassInfo[] = [
  {
    id: DEFAULT_CLASS,
    label: "Open",
    intent: "",
    rules: null,
    max_span_m: null,
    carbon_limit_g: null,
    reference: null,
    starter_score_m: null,
  },
];

/** The classes a design version offers, in display order; Open alone when unknown. */
export function classesForVersion(
  data: ClassesResponse | null | undefined,
  version: number | string,
): readonly ClassInfo[] {
  const list = data?.versions?.[String(version)];
  return list && list.length ? list : FALLBACK_CLASSES;
}

/** The class to use after the design version changes: kept if the new version offers it, else Open. */
export function classAfterVersionChange(
  current: string,
  data: ClassesResponse | null | undefined,
  version: number | string,
): string {
  return classesForVersion(data, version).some((c) => c.id === current) ? current : DEFAULT_CLASS;
}

export const CLASSES_KEY = ["classes"] as const;

export async function fetchClasses(signal?: AbortSignal): Promise<ClassesResponse> {
  const res = await fetch("/api/classes", { signal: signal ?? null });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as ClassesResponse;
}

/** `/api/classes` changes only when the server restarts, so it is fetched once and kept. An old server has none: no retries, no error. */
export function useClasses() {
  return useQuery<ClassesResponse, Error>({
    queryKey: CLASSES_KEY,
    queryFn: ({ signal }) => fetchClasses(signal),
    staleTime: Infinity,
    gcTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  });
}
