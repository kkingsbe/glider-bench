// The input grid the formatting and status helpers are tested over. `formatOutputs` runs every
// helper over it and returns a JSON-able record, so the same grid can be compared against
// recorded outputs (format.test.ts, status.test.ts).

export interface FormatLike {
  esc(v: unknown): string;
  fmtDuration(s: never): string;
  fmtMetres(x: never, digits?: never): string;
  fmtPercent(x: never): string;
  fmtUsd(x: never): string;
  fmtCount(x: never): string;
  costView(c: never): unknown;
  fmtMass(x: never): string;
  fmtMm(x: never): string;
  fmtUpdated(e: never, now?: never): string;
  fmtDateTime(e: never): string;
  modelName(id: never): string;
  modeLabel(m: never): string;
  startingLabel(s: never): string;
  median(v: never): number | null;
  shortUrl(u: never): string;
  toolPreview(name: never, raw: never): string;
  fmtTokens(n: never): string;
  modelConfigLines(c: never): string[];
  modelConfigSummary(c: never): string;
}

export interface StatusLike {
  STATUS_LABEL: Record<string, string>;
  statusMark(s: never): string;
  statusHTML(s: never, extra?: never): string;
  LIVE_STATUSES: Set<string>;
  TERMINAL_STATUSES: Set<string>;
}

export const NUMBERS: unknown[] = [
  null,
  undefined,
  NaN,
  Infinity,
  -Infinity,
  0,
  -0,
  1,
  -1,
  0.00001,
  0.0001,
  0.00005,
  0.0099,
  0.01,
  0.4123,
  0.5,
  0.999,
  1.005,
  2.5,
  9.9994,
  9.9995,
  10,
  12.3,
  59,
  60,
  61,
  125.7,
  3599.9,
  3600,
  3661,
  86399,
  1023,
  1024,
  1025,
  9999,
  10000,
  12345,
  48000,
  49152,
  99999,
  100000,
  150000,
  999999,
  1e6,
  1.5e6,
  9.99e6,
  1e7,
  2.5e7,
  1e9,
  1e21,
  -0.5,
  -12.3,
  -3600,
  20000,
  32768,
  131072,
  "12",
  "abc",
  "",
  true,
];

export const STATUSES = [
  "queued",
  "starting",
  "running",
  "completed",
  "failed",
  "stopped",
  "interrupted",
  "unknown",
  "",
  "Running",
  "toString",
  "constructor",
  "__proto__",
  "a<b",
  null,
  undefined,
  3,
];

export const STRINGS: unknown[] = [
  "",
  " ",
  "plain",
  `a&b<c>"d"'e'`,
  "<script>alert(1)</script>",
  "&amp;",
  "ünïcode ✓ ≥",
  "line\nbreak",
  0,
  1.5,
  false,
  true,
  null,
  undefined,
  NaN,
  [],
  [1, 2],
  {},
  { a: 1 },
];

export const COSTS: unknown[] = [
  null,
  undefined,
  0,
  {},
  { status: "complete" },
  { status: "complete", usd: 0.412 },
  { status: "complete", usd: 0 },
  {
    status: "complete",
    usd: 12.3,
    basis: "api",
    llm_s: 372,
    calls: 4,
    calls_by_usage: { reported: 4 },
    tokens: { prompt: 90000, output: 12000, cached: 40000 },
  },
  {
    status: "complete",
    usd: 0.0042,
    basis: "energy",
    llm_s: 3725,
    calls: 10,
    calls_by_usage: { reported: 10 },
    tokens: { prompt: 1200000, output: 300, cached: 0 },
  },
  {
    status: "complete",
    usd: 1234.5,
    basis: "other",
    llm_s: null,
    calls: 2,
    calls_by_usage: { reported: 0 },
  },
  { status: "complete", usd: 0.5, calls: 3 },
  { status: "complete", usd: 0.5, calls: 3, calls_by_usage: null },
  { status: "complete", usd: 0.5, calls: 0, calls_by_usage: {} },
  { status: "complete", usd: 0.5, basis: "constructor" },
  { status: "complete", usd: 0.5, basis: null },
  {
    status: "lower_bound",
    usd: 0.31,
    basis: "api",
    warnings: ["one call cut off", "second"],
    llm_s: 61,
    calls: 2,
    calls_by_usage: { reported: 1 },
    tokens: { prompt: 10, output: 5 },
  },
  { status: "lower_bound", usd: null, warnings: [] },
  { status: "lower_bound", usd: 0.00001 },
  {
    status: "untracked",
    llm_s: 5,
    calls: 1,
    calls_by_usage: { reported: 1 },
    tokens: { prompt: 1, output: 1 },
  },
  {
    status: "unknown",
    warnings: ["no price for model"],
    calls: 2,
    calls_by_usage: { reported: 2 },
  },
  { status: "unpriced", usd: 3, warnings: ["x"] },
  { status: null, usd: 1 },
  { status: "complete", usd: NaN, llm_s: Infinity, tokens: { prompt: NaN } },
  { status: "complete", usd: 2, tokens: null, warnings: null },
];

export const EPOCH_NOW = new Date(2026, 11, 21, 15, 30, 0).getTime();

const sec = (d: Date) => d.getTime() / 1000;
export const EPOCHS: unknown[] = [
  null,
  undefined,
  0,
  NaN,
  sec(new Date(EPOCH_NOW)),
  sec(new Date(EPOCH_NOW)) - 14,
  sec(new Date(EPOCH_NOW)) - 15,
  sec(new Date(EPOCH_NOW)) - 29,
  sec(new Date(EPOCH_NOW)) - 30,
  sec(new Date(EPOCH_NOW)) - 59 * 60,
  sec(new Date(EPOCH_NOW)) - 3599,
  sec(new Date(EPOCH_NOW)) - 3600,
  sec(new Date(EPOCH_NOW)) + 120,
  sec(new Date(2026, 11, 21, 0, 5, 9)),
  sec(new Date(2026, 11, 21, 9, 5, 9)),
  sec(new Date(2026, 11, 20, 23, 59, 59)),
  sec(new Date(2026, 11, 14, 8, 0, 0)),
  sec(new Date(2026, 0, 3, 12, 0, 0)),
  sec(new Date(2025, 11, 21, 15, 30, 0)),
  sec(new Date(2020, 5, 30, 18, 45, 0)),
  -5,
  1e12,
  "1766000000",
];

export const MODEL_IDS: unknown[] = [
  null,
  undefined,
  "",
  "gpt-4",
  "unsloth/Qwen4-35B-A3B-GGUF",
  "a/b/c/",
  "a/b//",
  "C:\\models\\llama.gguf",
  "C:\\models\\dir\\",
  "/",
  "//",
  "org/",
  "x\\",
  "name with spaces/model v2",
  0,
  12,
  {},
  ["a/b"],
];

export const URLS: unknown[] = [
  null,
  undefined,
  "",
  "http://127.0.0.1:8080",
  "https://api.example.com/v1/",
  "http://host:1234///",
  "HTTP://UPPER",
  "ftp://x",
  "localhost:8080/",
  "https://a.b/https://c",
  5,
];

export const TOOL_NAMES = [
  "run_soarsim",
  "read_file",
  "write_file",
  "list_files",
  "run_python",
  "submit",
  "other_tool",
  "",
  "toString",
];

export const TOOL_ARGS: unknown[] = [
  null,
  undefined,
  "",
  "{}",
  "[]",
  "null",
  "0",
  "true",
  '"str"',
  "not json",
  "{bad",
  '{"command":"run","args":["a","b c"]}',
  '{"command":"run"}',
  '{"args":["x"]}',
  '{"command":"","args":[]}',
  '{"path":"designs/a.yaml"}',
  '{"path":""}',
  '{"path":"p","content":"long text"}',
  '{"code":"\\n\\n  import x\\nprint(1)"}',
  '{"code":"   \\n  "}',
  '{"code":""}',
  '{"code":"a=1"}',
  '{"other":1}',
  '{"command":"c","args":"notarray"}',
  "  {}  ",
  "12",
  {},
  [],
  { command: "go", args: ["1", "2"] },
  { command: "go" },
  { path: "a/b" },
  { path: "" },
  { code: "\n x = 1\ny=2" },
  { code: "" },
  { x: { y: [1, 2] } },
  0,
  7,
  true,
  false,
  "hello world",
];

export const CONFIGS: unknown[] = [
  null,
  undefined,
  {},
  { context_length: 49152 },
  { context_length: 20000 },
  { context_length: 1023 },
  { context_length: 0 },
  { context_length: 1024, kv_cache_dtype: "q4_0" },
  { kv_cache_dtype: "q4_0" },
  { kv_cache_dtype: "f16", n_parallel: 2, gpu_layers: 99 },
  { n_parallel: 1 },
  { n_parallel: 1, n_batch: 2048 },
  { vram_budget: 0.85 },
  { vram_budget: 0.333 },
  { disable_vision: true },
  { tensor_parallel: true },
  { chat_template_override: "{{ x }}" },
  { cache_ram: 4096 },
  { llama_extra_args: ["--flash-attn", "on"] },
  { llama_extra_args: "--x 1" },
  { llama_extra_args: [] },
  {
    lora_path: "C:\\a\\b.gguf",
    gpu_memory_mode: "fit",
    n_cpu_moe: 4,
    speculative_type: "ngram",
    spec_draft_n_max: 3,
  },
  {
    n_ubatch: 512,
    reasoning_budget: 1024,
    reasoning_budget_message: "stop",
    load_mode: "mmap",
    ctx_checkpoints: 8,
  },
  {
    sampling: {
      temperature: 0.4,
      top_p: 0.9,
      top_k: 40,
      min_p: 0.05,
      repetition_penalty: 1.1,
      presence_penalty: 0,
      seed: 7,
    },
  },
  { sampling: {} },
  { sampling: null },
  { sampling: { mystery: 1 } },
  {
    context_length: 49152,
    kv_cache_dtype: "q8_0",
    sampling: { temperature: 0.7 },
    n_parallel: 4,
    gpu_layers: 20,
  },
  {
    context_length: 131072,
    kv_cache_dtype: "q4_0",
    cache_ram: 1024,
    vram_budget: 0.9,
    disable_vision: true,
  },
  { mystery_key: "v", other: 3 },
  { seed: 0 },
  { temperature: 0 },
];

function guard(f: () => unknown): unknown {
  try {
    const v = f();
    return v === undefined ? "__undefined__" : Number.isNaN(v) ? "__NaN__" : v;
  } catch (e) {
    return { threw: e instanceof Error ? e.name : String(e) };
  }
}

export function formatOutputs(f: FormatLike): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  const each = (name: string, inputs: unknown[], fn: (x: never) => unknown) => {
    out[name] = inputs.map((x) => guard(() => fn(x as never)));
  };
  each("esc", [...STRINGS, ...NUMBERS], f.esc);
  each("fmtDuration", NUMBERS, f.fmtDuration);
  each("fmtMetres", NUMBERS, (x) => f.fmtMetres(x));
  out.fmtMetresDigits = [0, 1, 3, 6].map((d) =>
    NUMBERS.map((x) => guard(() => f.fmtMetres(x as never, d as never))),
  );
  each("fmtPercent", NUMBERS, f.fmtPercent);
  each("fmtUsd", NUMBERS, f.fmtUsd);
  each("fmtCount", NUMBERS, f.fmtCount);
  each("costView", COSTS, f.costView);
  each("fmtMass", NUMBERS, f.fmtMass);
  each("fmtMm", NUMBERS, f.fmtMm);
  each("fmtUpdated", EPOCHS, (e) => f.fmtUpdated(e, EPOCH_NOW as never));
  out.fmtUpdatedNowMs = [0, EPOCH_NOW, EPOCH_NOW + 86400e3 * 40].map((now) =>
    EPOCHS.map((e) => guard(() => f.fmtUpdated(e as never, now as never))),
  );
  each("fmtDateTime", EPOCHS, f.fmtDateTime);
  each("modelName", MODEL_IDS, f.modelName);
  each(
    "modeLabel",
    ["one_shot", "sample_efficient", "iterative", "", null, undefined, "x", 3],
    f.modeLabel,
  );
  each("startingLabel", ["blank", "starter", "", null, undefined, "Blank", 3], f.startingLabel);
  each(
    "median",
    [
      [],
      [1],
      [2, 1],
      [3, 1, 2],
      [4, 1, 3, 2],
      [null, 1, undefined, NaN, Infinity, 5],
      [null, undefined],
      [0, 0],
      [-1, 1, 10],
      [0.1, 0.2, 0.3],
      [5, 5, 5, 5],
      [1e9, -1e9, 0],
    ],
    f.median,
  );
  each("shortUrl", URLS, f.shortUrl);
  out.toolPreview = TOOL_NAMES.map((n) =>
    TOOL_ARGS.map((a) => guard(() => f.toolPreview(n as never, a as never))),
  );
  each("fmtTokens", NUMBERS, f.fmtTokens);
  each("modelConfigLines", CONFIGS, f.modelConfigLines);
  each("modelConfigSummary", CONFIGS, f.modelConfigSummary);
  return out;
}

export function statusOutputs(s: StatusLike): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  out.labels = s.STATUS_LABEL;
  out.live = [...s.LIVE_STATUSES];
  out.terminal = [...s.TERMINAL_STATUSES];
  out.mark = STATUSES.map((x) => guard(() => s.statusMark(x as never)));
  out.html = STATUSES.map((x) => guard(() => s.statusHTML(x as never)));
  out.htmlExtra = STATUSES.map((x) =>
    [" · next", "", undefined, "<b>"].map((e) => guard(() => s.statusHTML(x as never, e as never))),
  );
  return out;
}
