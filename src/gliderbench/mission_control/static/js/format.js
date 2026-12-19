// Formatting helpers shared by the runs home and the run detail page.

export function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/** "6:12" or "1:04:09" from seconds. */
export function fmtDuration(s) {
  if (s == null || !isFinite(s) || s < 0) return "—";
  s = Math.floor(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  const ss = String(sec).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

/** Metres with a fixed number of decimals; "—" for missing. */
export function fmtMetres(x, digits = 2) {
  return x == null || !isFinite(x) ? "—" : Number(x).toFixed(digits);
}

export function fmtPercent(rate) {
  return rate == null || !isFinite(rate) ? "—" : `${Math.round(rate * 100)}%`;
}

export function fmtMass(kg) { return kg == null ? "—" : `${(kg * 1000).toFixed(1)} g`; }
export function fmtMm(m) { return m == null ? "—" : `${Math.round(m * 1000)} mm`; }

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "now", "12 min ago" style for recent, clock time for today, "Dec 14" otherwise. */
export function fmtUpdated(epochS, nowMs = Date.now()) {
  if (!epochS) return "—";
  const d = new Date(epochS * 1000);
  const age = nowMs / 1000 - epochS;
  if (age < 15) return "now";
  if (age < 3600) return `${Math.max(1, Math.round(age / 60))} min`;
  const n = new Date(nowMs);
  if (d.toDateString() === n.toDateString()) return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  return `${MONTHS[d.getMonth()]} ${d.getDate()}`;
}

export function fmtDateTime(epochS) {
  if (!epochS) return "—";
  const d = new Date(epochS * 1000);
  return `${MONTHS[d.getMonth()]} ${d.getDate()}, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

/** Last path segment of a model id ("unsloth/Qwen4-35B-A3B-GGUF" → "Qwen4-35B-A3B-GGUF"). */
export function modelName(id) {
  if (!id) return "";
  return String(id).replace(/\\/g, "/").replace(/\/+$/, "").split("/").pop();
}

export function modeLabel(mode) { return mode === "one_shot" ? "One-shot" : "Iterative"; }

export function median(values) {
  const v = values.filter((x) => x != null && isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return null;
  const m = v.length >> 1;
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
}

/** Strip "http://" and a trailing "/" for compact display. */
export function shortUrl(u) { return String(u || "").replace(/^https?:\/\//, "").replace(/\/+$/, ""); }

/** One-line summary of a tool call's arguments (JSON string or object), as the trace shows it. */
export function toolPreview(name, rawArgs) {
  let args = rawArgs;
  if (typeof rawArgs === "string") { try { args = JSON.parse(rawArgs || "{}"); } catch { return rawArgs; } }
  if (!args || typeof args !== "object") return String(rawArgs ?? "");
  if (name === "run_soarsim") return `${args.command || ""} ${(args.args || []).join(" ")}`.trim();
  if (name === "read_file" || name === "write_file" || name === "list_files") return args.path || ".";
  if (name === "run_python") return (args.code || "").split("\n").find((l) => l.trim()) || "";
  return typeof rawArgs === "string" ? rawArgs : JSON.stringify(args);
}
