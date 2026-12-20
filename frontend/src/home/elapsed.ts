import type { Run } from "./types";

/** The run's elapsed seconds now: a live run counts from its start, any other shows what was recorded. */
export const elapsedFor = (r: Pick<Run, "started_at" | "elapsed_s">): number =>
  r.started_at ? Date.now() / 1000 - r.started_at : r.elapsed_s;
