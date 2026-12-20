const SUFFIX = "GliderBench Mission Control";

export const HOME_TITLE = `Runs · ${SUFFIX}`;
export const COMPARE_TITLE = `Compare · ${SUFFIX}`;
export const runTitle = (runId: string): string => `${runId} · ${SUFFIX}`;

/** Legacy `navigate()` takes hashes ("#/run/x"); HashRouter wants the path after the "#". */
export function hashToPath(hash: string): string {
  const path = hash.replace(/^#/, "");
  return path.startsWith("/") ? path : `/${path}`;
}
