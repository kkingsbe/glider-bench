export const STATUS_LABEL: Record<string, string>;
/** The 10 px status glyph as an SVG string (static markup, safe to inject). */
export function statusMark(status: string): string;
export function statusHTML(status: string, extra?: string): string;
export const LIVE_STATUSES: Set<string>;
export const TERMINAL_STATUSES: Set<string>;
