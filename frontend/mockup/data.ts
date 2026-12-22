// Mockup data: the running app's /api/compare turned into the planned response, and a made-up full grid.
export interface CellRun {
  run_id: string;
  score_m: number;
  valid: boolean;
  submission_kind: string;
  wall_s: number | null;
  tokens: number | null;
  usd: number | null;
  flights_used: number | null;
  flight_budget: number | null;
  /** Recorded score at each checkpoint (the real response will carry the finished curve instead). */
  eff: { flights: number; score_m: number }[];
}
export interface Cell {
  setup: string;
  mean_m: number;
  plus_minus_m: number | null;
  n_invalid: number;
  same_as_starter: boolean;
  wall_s: number | null;
  tokens: number | null;
  usd: number | null;
  runs: CellRun[];
}
export interface Column {
  class_id: string;
  class_label: string;
  mode: string;
  start: string;
  reference: { name: string; score_m: number } | null;
  starter_m: number | null;
  cells: Cell[];
}
export interface Setup {
  id: string;
  model: string;
  model_config: Record<string, unknown> | null;
}
export interface Edition {
  id: string;
  label: string;
  waiting: { queued: number; running: number };
  setups: Setup[];
  columns: Column[];
}
export interface Outline {
  span: number;
  length: number;
  quads: [number, number][][];
  lines: { a: [number, number]; b: [number, number]; w: number }[];
}
export type Glider = Outline | { missing: string };

/* eslint-disable @typescript-eslint/no-explicit-any */
const mean = (xs: (number | null)[]): number | null => {
  const ok = xs.filter((x): x is number => x != null);
  return ok.length ? ok.reduce((a, b) => a + b, 0) / ok.length : null;
};

function cellOf(setup: string, runs: CellRun[], starter: number | null, pm: number | null): Cell {
  return {
    setup,
    mean_m: mean(runs.map((r) => r.score_m)) ?? 0,
    plus_minus_m: pm,
    n_invalid: runs.filter((r) => !r.valid).length,
    same_as_starter:
      starter != null && runs.every((r) => r.valid && Math.abs(r.score_m - starter) <= 0.001),
    wall_s: mean(runs.map((r) => r.wall_s)),
    tokens: mean(runs.map((r) => r.tokens)),
    usd: mean(runs.map((r) => r.usd)),
    runs: [...runs].sort((a, b) => b.score_m - a.score_m),
  };
}

/** With ?shot in the address the page loads without waiting, so a screenshot tool catches it finished. */
async function getJson(url: string): Promise<any> {
  if (!new URLSearchParams(location.search).has("shot")) return (await fetch(url)).json();
  const x = new XMLHttpRequest();
  x.open("GET", url, false);
  x.send();
  return JSON.parse(x.responseText);
}

export async function realEditions(): Promise<Edition[]> {
  const [cmp, runs] = await Promise.all(["/api/compare", "/api/runs"].map((u) => getJson(u)));
  const formats = new Map<number, Set<number>>();
  for (const g of cmp.groups) {
    const v = g.benchmark_version;
    formats.set(v, (formats.get(v) ?? new Set()).add(g.conditions.design_version ?? 1));
  }
  if (!formats.has(cmp.benchmark_version)) formats.set(cmp.benchmark_version, new Set([2]));
  const out: Edition[] = [];
  for (const v of [...formats.keys()].sort((a, b) => b - a)) {
    const fs = [...formats.get(v)!].sort((a, b) => b - a);
    const count = (...st: string[]) =>
      runs.runs.filter((r: any) => (r.benchmark_version ?? 1) === v && st.includes(r.status))
        .length;
    for (const f of fs) {
      const setups = new Map<string, Setup>();
      const columns: Column[] = [];
      for (const g of cmp.groups) {
        if (g.benchmark_version !== v || (g.conditions.design_version ?? 1) !== f) continue;
        const starter = g.conditions.starting_design === "starter" ? g.starter?.score_m : null;
        const cells = g.models.map((m: any) => {
          setups.set(m.id, { id: m.id, model: m.model, model_config: m.model_config });
          const mine: CellRun[] = g.runs
            .filter((r: any) => r.model_group === m.id)
            .map((r: any) => ({
              ...r,
              ...{ wall_s: r.cost?.wall_s, tokens: r.cost?.tokens, usd: r.cost?.usd },
              eff: r.efficiency ?? [],
            }));
          const s = m.score;
          return cellOf(
            m.id,
            mine,
            starter ?? null,
            s.ci95_low == null ? null : (s.ci95_high - s.ci95_low) / 2,
          );
        });
        columns.push({
          class_id: g.class_id,
          class_label: g.class_label,
          mode: g.conditions.mode,
          start: g.conditions.starting_design ?? "starter",
          reference: g.reference,
          starter_m: starter ?? null,
          cells,
        });
      }
      out.push({
        id: fs.length > 1 ? `${v}-d${f}` : String(v),
        label: fs.length > 1 ? `v${v}, design format ${f}` : `v${v}`,
        waiting: { queued: count("queued"), running: count("running", "starting") },
        setups: [...setups.values()],
        columns,
      });
    }
  }
  return out;
}

export async function realGlider(id: string): Promise<Glider> {
  const s = await getJson(`/api/run/${encodeURIComponent(id)}/state`);
  const mesh = s.design?.mesh;
  if (!mesh?.panels?.length)
    return { missing: "This design can't be built, so there is no drawing." };
  const top = (p: number[]): [number, number] => [p[1]!, p[0]!];
  return outline(
    mesh.panels.map((p: any) => p.quad.map(top)),
    (mesh.booms ?? []).map((b: any) => ({ a: top(b.start), b: top(b.end), w: 2 * b.radius })),
  );
}

function outline(quads: Outline["quads"], lines: Outline["lines"]): Outline {
  const all = [...quads.flat(), ...lines.flatMap((l) => [l.a, l.b])];
  const range = (i: 0 | 1) => {
    const v = all.map((p) => p[i]);
    return Math.max(...v) - Math.min(...v);
  };
  return { span: range(0), length: range(1), quads, lines };
}

/* ---- the made-up grid ---- */

let seed = 7;
const rnd = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;

const FAKE: { setup: Setup; skill: number; mins: number; mtok: number; price: number | null }[] = [
  ["claude-opus-5-6", null, 0.93, 34, 5.1, 9.4],
  [
    "unsloth/Qwen4-35B-A3B-GGUF",
    { context_length: 49152, kv_cache_dtype: "q8_0" },
    0.78,
    21,
    6.8,
    null,
  ],
  [
    "unsloth/Qwen4-35B-A3B-GGUF",
    { context_length: 150000, kv_cache_dtype: "q8_0" },
    0.7,
    38,
    11.2,
    null,
  ],
  ["deepseek-flash", null, 0.74, 12, 3.2, 0.31],
  ["mudler/Ornith-1.5-35B-A3B-APEX-MTP-Uncensored-Heretic-GGUF:Q6_K", null, 0.5, 64, 9.7, null],
  ["unsloth/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF", null, 0.36, 48, 4.4, null],
  ["LiquidAI/LFM3-1.7B-GGUF", null, 0.12, 9, 0.6, null],
].map((r, i) => ({
  setup: { id: `s${i}`, model: r[0] as string, model_config: r[1] as Setup["model_config"] },
  skill: r[2] as number,
  mins: r[3] as number,
  mtok: r[4] as number,
  price: r[5] as number | null,
}));
const CLASSES = [
  { id: "open", label: "Open", ref: 46.9, starter: 19.7 },
  { id: "chuck", label: "Chuck", ref: 32.0, starter: 4.8 },
  { id: "built_up", label: "Built-up", ref: 38.2, starter: 19.7 },
];
const fakeGliders = new Map<string, Glider>();

/** What makes one cell special, by model index, class and start; everything else is three ordinary runs. */
function special(i: number, cls: string, mode: string, start: string): string {
  if (mode === "iterative" && start === "blank") {
    const table: Record<string, string> = {
      "3chuck": "two",
      "4open": "one invalid",
      "4chuck": "none",
      "5built_up": "one",
      "5chuck": "all invalid",
    };
    if (i === 6) return "none"; // a model with nothing in this table
    return table[`${i}${cls}`] ?? "";
  }
  if (start === "starter" && i === 6) return cls === "open" ? "starter" : "one starter";
  if (mode === "one_shot" && start === "blank" && i >= 5) return "all invalid";
  return "";
}

export function madeUpEditions(): Edition[] {
  seed = 7;
  const columns: Column[] = [];
  for (const mode of ["iterative", "one_shot"])
    for (const start of ["blank", "starter"])
      for (const c of CLASSES) {
        const cells: Cell[] = [];
        FAKE.forEach((m, i) => {
          const how = special(i, c.id, mode, start);
          if (how === "none") return;
          const n = how.startsWith("one") && how !== "one invalid" ? 1 : how === "two" ? 2 : 3;
          const runs = Array.from({ length: n }, (_, k): CellRun => {
            const id = `${m.setup.model.split("/").pop()!.toLowerCase()}_${c.id}_${mode}_${start}_${i}${k}`;
            const valid = !(how === "all invalid" || (how === "one invalid" && k === 0));
            const base = c.ref * m.skill * (mode === "one_shot" ? 0.55 : 1) * (0.86 + 0.24 * rnd());
            const score = !valid
              ? 0
              : how.includes("starter")
                ? c.starter
                : start === "starter"
                  ? Math.max(base, c.starter * 1.05)
                  : base;
            const used = mode === "one_shot" ? 0 : Math.round(7 + 13 * rnd());
            const eff = [1, 5, 10, 20]
              .filter((f) => f < used)
              .map((f) => ({
                flights: f,
                score_m: score * (1 - 0.75 * Math.exp(-f / 4)) * (0.85 + 0.15 * rnd()),
              }));
            if (start === "starter") eff.unshift({ flights: 0, score_m: c.starter });
            const f = (0.7 + 0.6 * rnd()) * (mode === "one_shot" ? 0.25 : 1);
            fakeGliders.set(
              id,
              valid
                ? fakeGlider(c.id)
                : { missing: "This design can't be built, so there is no drawing." },
            );
            return {
              run_id: id,
              score_m: score,
              valid,
              submission_kind: i === 5 && k === 0 ? "recovered" : "explicit",
              wall_s: m.mins * 60 * f,
              tokens: m.mtok * 1e6 * f,
              usd: m.price == null ? null : m.price * f,
              flights_used: mode === "one_shot" ? 0 : used,
              flight_budget: mode === "one_shot" ? 0 : 20,
              eff: mode === "one_shot" ? [] : eff,
            };
          });
          const xs = runs.map((r) => r.score_m);
          const mu = mean(xs)!;
          const sd = Math.sqrt(xs.reduce((a, x) => a + (x - mu) ** 2, 0) / Math.max(1, n - 1));
          const pm = n >= 3 ? (4.303 * sd) / Math.sqrt(n) : null;
          cells.push(cellOf(m.setup.id, runs, start === "starter" ? c.starter : null, pm));
        });
        columns.push({
          class_id: c.id,
          class_label: c.label,
          mode,
          start,
          reference: { name: `reference_${c.id}_v2`, score_m: c.ref },
          starter_m: start === "starter" ? c.starter : null,
          cells,
        });
      }
  return [
    {
      id: "3",
      label: "v3",
      waiting: { queued: 14, running: 1 },
      setups: FAKE.map((m) => m.setup),
      columns,
    },
  ];
}

function fakeGlider(cls: string): Glider {
  const span = (cls === "chuck" ? 0.45 : cls === "open" ? 1.6 : 0.95) * (0.8 + 0.4 * rnd());
  const len = span * (0.6 + 0.3 * rnd());
  const root = span * (0.1 + 0.05 * rnd());
  const tip = root * (0.5 + 0.5 * rnd());
  const wing = -len * 0.3;
  const h = span * 0.15;
  const quads: Outline["quads"] = [-1, 1].flatMap((s): Outline["quads"] => [
    [
      [0, wing],
      [(s * span) / 2, wing - (root - tip) / 3],
      [(s * span) / 2, wing - (root - tip) / 3 - tip],
      [0, wing - root],
    ],
    [
      [0, -len + root * 0.55],
      [s * h, -len + root * 0.45],
      [s * h, -len],
      [0, -len],
    ],
  ]);
  return outline(quads, [{ a: [0, 0], b: [0, -len], w: 0.008 }]);
}

export const madeUpGlider = (id: string): Promise<Glider> =>
  Promise.resolve(fakeGliders.get(id) ?? { missing: "No design file was saved for this run." });

export function emptyEditions(): Edition[] {
  return [{ id: "3", label: "v3", waiting: { queued: 12, running: 1 }, setups: [], columns: [] }];
}

/* ---- test-flight paths, as the home table draws them ---- */
export interface Flight {
  points: [number, number][];
  broke: boolean;
}
export async function realPaths(id: string): Promise<Flight[]> {
  const r = await getJson(`/api/run/${encodeURIComponent(id)}/paths`);
  return (r.flights ?? []).map((f: any) => ({ points: f.points, broke: !!f.structural_failure }));
}
/** Phugoid-like glides that get longer as the run goes on, a few of them breaking early. */
export function madeUpPaths(run: CellRun): Promise<Flight[]> {
  let k = [...run.run_id].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 2147483647, 7);
  const r = () => ((k = (k * 16807) % 2147483647) - 1) / 2147483646;
  const top = run.valid ? run.score_m : 9;
  const out = Array.from({ length: run.flights_used ?? 0 }, (_, i): Flight => {
    const broke = r() < 0.16;
    const far = broke
      ? 2 + 6 * r()
      : top * (1 - 0.7 * Math.exp(-(i + 1) / 4)) * (0.78 + 0.34 * r());
    const waves = Math.max(0.5, far / (9 + 5 * r()));
    const amp = 0.5 + 1.6 * r();
    const points = Array.from({ length: 41 }, (_, j): [number, number] => {
      const u = j / 40;
      const z =
        1.8 * (1 - u) +
        amp * Math.sin(Math.PI * u) * (1 + Math.sin(waves * 2 * Math.PI * u - 1)) * (1 - 0.45 * u);
      return [far * u, Math.max(0, z)];
    });
    return { points, broke };
  });
  return Promise.resolve(out);
}
