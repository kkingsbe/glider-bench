// Formatting helpers shared by the runs home and the run detail page.
import type { RunCost } from "../home/types";

const ESCAPES: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

export function esc(v: unknown): string {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ESCAPES[c] ?? c);
}

/** "6:12" or "1:04:09" from seconds. */
export function fmtDuration(seconds: number | null | undefined): string {
  if (seconds == null || !isFinite(seconds) || seconds < 0) return "—";
  const s = Math.floor(seconds);
  const h = Math.floor(s / 3600),
    m = Math.floor((s % 3600) / 60),
    sec = s % 60;
  const ss = String(sec).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

/** Metres with a fixed number of decimals; "—" for missing. */
export function fmtMetres(x: number | null | undefined, digits = 2): string {
  return x == null || !isFinite(x) ? "—" : Number(x).toFixed(digits);
}

export function fmtPercent(rate: number | null | undefined): string {
  return rate == null || !isFinite(rate) ? "—" : `${Math.round(rate * 100)}%`;
}

/** "$0.0042", "$0.412", "$12.30"; "—" for missing. */
export function fmtUsd(usd: number | null | undefined): string {
  if (usd == null || !isFinite(usd)) return "—";
  if (usd === 0) return "$0";
  if (usd < 0.0001) return "< $0.0001";
  if (usd < 0.01) return `$${usd.toFixed(4)}`;
  if (usd < 10) return `$${usd.toFixed(3)}`;
  return `$${usd.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** "1.2M", "48.3K", "950". */
export function fmtCount(n: number | null | undefined): string {
  if (n == null || !isFinite(n)) return "—";
  if (n >= 1e6) return `${(n / 1e6).toFixed(n >= 1e7 ? 0 : 1)}M`;
  if (n >= 1e4) return `${(n / 1e3).toFixed(n >= 1e5 ? 0 : 1)}K`;
  return Number(n).toLocaleString();
}

const BASIS: Record<string, string | undefined> = { api: "API tokens", energy: "electricity" };

/**
 * A run's cost (the `cost` block from the API) as {text, title, known}:
 * "$0.412" when complete, "≥ $0.31" when a call was cut off before its usage arrived,
 * "—" with the reason in the title when it is unknown, unpriced or not tracked.
 */
export function costView(c: RunCost | null | undefined): {
  text: string;
  title: string;
  known: boolean;
} {
  if (!c)
    return {
      text: "—",
      title: "No cost recorded (a run from before cost tracking, or not started yet)",
      known: false,
    };
  const tok = c.tokens || {};
  const noUsage = (c.calls ?? 0) > 0 && !(c.calls_by_usage && c.calls_by_usage.reported);
  const tokens = noUsage
    ? "token usage not reported by the server"
    : `${fmtCount((tok.prompt || 0) + (tok.output || 0))} tokens (${fmtCount(tok.cached || 0)} cached)`;
  const detail = `${tokens} · ${fmtDuration(c.llm_s)} of model time`;
  const basis = BASIS[c.basis ?? ""] ? `Charged for ${BASIS[c.basis ?? ""]}. ` : "";
  const why = (c.warnings || []).join(" ");
  switch (c.status) {
    case "complete":
      return { text: fmtUsd(c.usd), title: `${basis}${detail}`, known: true };
    case "lower_bound":
      return {
        text: `≥ ${fmtUsd(c.usd)}`,
        title: `${basis}At least this much. ${why}\n${detail}`,
        known: true,
      };
    case "untracked":
      return {
        text: "—",
        title: `Cost is not tracked for this endpoint (set it in Manage endpoints).\n${detail}`,
        known: false,
      };
    default:
      return { text: "—", title: `Cost unknown. ${why}\n${detail}`, known: false };
  }
}

export function fmtMass(kg: number | null | undefined): string {
  return kg == null ? "—" : `${(kg * 1000).toFixed(1)} g`;
}
export function fmtMm(m: number | null | undefined): string {
  return m == null ? "—" : `${Math.round(m * 1000)} mm`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "now", "12 min ago" style for recent, clock time for today, "Dec 14" otherwise. */
export function fmtUpdated(epochS: number | null | undefined, nowMs: number = Date.now()): string {
  if (!epochS) return "—";
  const d = new Date(epochS * 1000);
  const age = nowMs / 1000 - epochS;
  if (age < 15) return "now";
  if (age < 3600) return `${Math.max(1, Math.round(age / 60))} min`;
  const n = new Date(nowMs);
  if (d.toDateString() === n.toDateString())
    return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  return `${MONTHS[d.getMonth()]} ${d.getDate()}`;
}

export function fmtDateTime(epochS: number | null | undefined): string {
  if (!epochS) return "—";
  const d = new Date(epochS * 1000);
  return `${MONTHS[d.getMonth()]} ${d.getDate()}, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

/** Last path segment of a model id ("unsloth/Qwen4-35B-A3B-GGUF" → "Qwen4-35B-A3B-GGUF"). */
export function modelName(id: string | null | undefined): string {
  if (!id) return "";
  return String(id).replace(/\\/g, "/").replace(/\/+$/, "").split("/").pop() as string;
}

export function modeLabel(mode: string | null | undefined): string {
  return mode === "one_shot"
    ? "One-shot"
    : mode === "sample_efficient"
      ? "Sample-efficient"
      : "Iterative";
}

export function startingLabel(startingDesign: string | null | undefined): string {
  return startingDesign === "blank" ? "Blank-slate" : "Starter";
}

export function median(values: (number | null | undefined)[]): number | null {
  const v = values.filter((x): x is number => x != null && isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return null;
  const m = v.length >> 1;
  return v.length % 2 ? (v[m] as number) : ((v[m - 1] as number) + (v[m] as number)) / 2;
}

/** Strip "http://" and a trailing "/" for compact display. */
export function shortUrl(u: string | null | undefined): string {
  return String(u || "")
    .replace(/^https?:\/\//, "")
    .replace(/\/+$/, "");
}

/** One-line summary of a tool call's arguments (JSON string or object), as the trace shows it. */
export function toolPreview(name: string, rawArgs: unknown): string {
  let args = rawArgs;
  if (typeof rawArgs === "string") {
    try {
      args = JSON.parse(rawArgs || "{}");
    } catch {
      return rawArgs;
    }
  }
  if (!args || typeof args !== "object") return String(rawArgs ?? "");
  const a = args as { command?: string; args?: string[]; path?: string; code?: string };
  if (name === "run_soarsim") return `${a.command || ""} ${(a.args || []).join(" ")}`.trim();
  if (name === "read_file" || name === "write_file" || name === "list_files") return a.path || ".";
  if (name === "run_python") return (a.code || "").split("\n").find((l) => l.trim()) || "";
  return typeof rawArgs === "string" ? rawArgs : JSON.stringify(args);
}

/* ---- model config (see gliderbench/model_config.py) ---- */

/** 49152 -> "48K", 20000 -> "20,000". */
export function fmtTokens(n: number): string {
  return n % 1024 === 0 && n >= 1024 ? `${n / 1024}K` : Number(n).toLocaleString();
}

const MC_LABELS: Record<string, string> = {
  context_length: "Context",
  lora_path: "LoRA adapter",
  kv_cache_dtype: "KV cache dtype",
  gpu_memory_mode: "GPU memory",
  gpu_layers: "GPU layers",
  n_cpu_moe: "CPU MoE layers",
  vram_budget: "VRAM budget",
  disable_vision: "Vision",
  speculative_type: "Speculative decoding",
  spec_draft_n_max: "Draft tokens",
  n_parallel: "Parallel slots",
  n_batch: "Batch size",
  n_ubatch: "Micro-batch size",
  tensor_parallel: "Tensor parallelism",
  reasoning_budget: "Reasoning budget",
  reasoning_budget_message: "Reasoning budget message",
  chat_template_override: "Chat template",
  load_mode: "Mmap/Mlock",
  ctx_checkpoints: "Checkpoints",
  cache_ram: "Cache RAM",
  llama_extra_args: "Extra arguments",
  temperature: "Temperature",
  top_p: "Top P",
  top_k: "Top K",
  min_p: "Min P",
  repetition_penalty: "Repetition penalty",
  presence_penalty: "Presence penalty",
  seed: "Seed",
};

/** One "Label: value" line per setting, for a tooltip or a details list. */
export function modelConfigLines(c: Record<string, unknown> | null | undefined): string[] {
  if (!c) return [];
  const val = (k: string, v: unknown): string => {
    if (k === "context_length") return `${Number(v).toLocaleString()} tokens`;
    if (k === "vram_budget") return `${Math.round(Number(v) * 100)}%`;
    if (k === "disable_vision") return "off";
    if (k === "tensor_parallel") return "on";
    if (k === "chat_template_override") return "custom";
    if (k === "cache_ram") return `${v} MiB`;
    if (k === "llama_extra_args") return Array.isArray(v) ? v.join(" ") : String(v);
    return String(v);
  };
  const out: string[] = [];
  for (const [k, v] of Object.entries(c)) {
    if (k === "sampling") {
      for (const [sk, sv] of Object.entries((v || {}) as Record<string, unknown>))
        out.push(`${MC_LABELS[sk] || sk}: ${sv}`);
    } else out.push(`${MC_LABELS[k] || k}: ${val(k, v)}`);
  }
  return out;
}

/** Short form for a chip: "48K ctx · kv q4_0 · +3". Empty string for no settings. */
export function modelConfigSummary(c: Record<string, unknown> | null | undefined): string {
  const lines = modelConfigLines(c);
  if (!c || !lines.length) return "";
  const parts: string[] = [];
  let shown = 0;
  if (c.context_length) {
    parts.push(`${fmtTokens(c.context_length as number)} ctx`);
    shown++;
  }
  if (c.kv_cache_dtype) {
    parts.push(`kv ${c.kv_cache_dtype}`);
    shown++;
  }
  const rest = lines.length - shown;
  if (rest) parts.push(parts.length ? `+${rest}` : `${rest} setting${rest === 1 ? "" : "s"}`);
  return parts.join(" · ");
}
