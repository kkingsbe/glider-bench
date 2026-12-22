/** "45 s", "23 min", "2 h 5 min". */
export function fmtTime(s: number): string {
  if (s < 90) return `${Math.round(s)} s`;
  const min = Math.round(s / 60);
  if (min < 90) return `${min} min`;
  const rest = min % 60;
  return `${Math.floor(min / 60)} h${rest ? ` ${rest} min` : ""}`;
}

/** Millions of tokens: "0.2M", "15.8M". */
export const fmtMillions = (n: number): string =>
  n > 0 && n < 50_000 ? "< 0.1M" : `${(n / 1e6).toFixed(1)}M`;
