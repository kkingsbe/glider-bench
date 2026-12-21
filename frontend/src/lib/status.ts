// Status marks for runs: every status has a shape as well as a colour, plus its word.
// Shared by the runs home and the run detail page.

export const STATUS_LABEL: Record<string, string> = {
  queued: "Queued",
  starting: "Starting",
  running: "Running",
  completed: "Completed",
  failed: "Failed",
  stopped: "Stopped",
  interrupted: "Interrupted",
};

const MARKS: Record<string, string> = {
  // dashed hollow square: waiting
  queued: `<rect x=".5" y=".5" width="9" height="9" fill="none" stroke="var(--ink-2)" stroke-dasharray="2 2"/>`,
  // amber ring: spawned, not yet heartbeating
  starting: `<circle cx="5" cy="5" r="4" fill="none" stroke="var(--live)" stroke-width="2"/>`,
  // amber disc: live
  running: `<circle cx="5" cy="5" r="5" fill="var(--live)"/>`,
  // solid bone square: done
  completed: `<rect width="10" height="10" fill="var(--ink)"/>`,
  // red cross: failed
  failed: `<path d="M1,1l8,8M9,1l-8,8" stroke="var(--break)" stroke-width="1.8"/>`,
  // bar: stopped on request
  stopped: `<rect y="3.5" width="10" height="3" fill="var(--ink)"/>`,
  // half-filled neutral square: the worker vanished without a final status. No verdict, not a
  // failure, so it is drawn in --ink-2 like a stopped run; red is kept for failed.
  interrupted: `<rect x=".5" y=".5" width="9" height="9" fill="none" stroke="var(--ink-2)"/><rect x="1" y="5" width="8" height="4" fill="var(--ink-2)"/>`,
};

/** The 10 px status glyph as an SVG string (static markup, safe to inject). */
export function statusMark(status: string): string {
  const inner = MARKS[status] || MARKS.queued;
  return `<svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">${inner}</svg>`;
}

/** Inline status: mark + word. `extra` is appended to the word (e.g. " · next"). */
export function statusHTML(status: string, extra = ""): string {
  const label = STATUS_LABEL[status] || status;
  return `<span class="status ${status}">${statusMark(status)}${label}${extra}</span>`;
}

export const LIVE_STATUSES: Set<string> = new Set(["starting", "running"]);
export const TERMINAL_STATUSES: Set<string> = new Set(["completed", "failed", "stopped"]);
