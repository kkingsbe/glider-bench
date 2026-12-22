/** A typed sample response that exercises every branch of the Compare page (tests and the dev mock). */
import type {
  CompareResponse,
  CompareRun,
  Group,
  MeasureKey,
  ModelGroup,
  Pair,
  RunCost,
  SubmissionKind,
} from "../types";

const REGIMES = ["calm", "mild_axial", "crosswind", "gusty_turbulence"];
const SEED_NAMES = (prefix: string) =>
  REGIMES.flatMap((regime, ri) =>
    [0, 1, 2, 3, 4].map((k) => ({
      seed_id: ri * 5 + k,
      name: `${regime.split("_")[0]}_${prefix}${k + 1}`,
      regime,
    })),
  );

/** Small deterministic PRNG so the fixture never changes between runs. */
function rng(seed: number) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 2 ** 32;
  };
}

const REGIME_PENALTY = [0, 4, 9, 14];
const T95: Record<number, number> = { 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571 };

interface RunSpec {
  id: string;
  mg: string;
  /** Mean landing distance the seeds are drawn around. */
  level: number;
  invalid?: boolean;
  kind?: SubmissionKind;
  breaks?: number;
  cost?: Partial<RunCost>;
  curve?: number[] | null;
  seed: number;
}

function makeRun(spec: RunSpec, checkpoints: number[], budget: number | null): CompareRun {
  const r = rng(spec.seed);
  const scores: number[] = [];
  const breaks: boolean[] = [];
  for (let i = 0; i < 20; i++) {
    const pen = REGIME_PENALTY[Math.floor(i / 5)] ?? 0;
    const broke = r() < (spec.breaks ?? 0.05) * (1 + Math.floor(i / 5) * 0.6);
    const d = Math.max(0.5, spec.level - pen + (r() - 0.5) * 12);
    scores.push(Number((broke ? d * 0.35 : d).toFixed(2)));
    breaks.push(broke);
  }
  const mean = scores.reduce((a, b) => a + b, 0) / scores.length;
  const regimes: CompareRun["regimes"] = {};
  REGIMES.forEach((name, ri) => {
    const sl = scores.slice(ri * 5, ri * 5 + 5);
    const br = breaks.slice(ri * 5, ri * 5 + 5);
    regimes[name] = {
      count: 5,
      mean_distance_m: Number((sl.reduce((a, b) => a + b, 0) / 5).toFixed(2)),
      failure_rate: br.filter(Boolean).length / 5,
    };
  });
  const invalid = spec.invalid === true;
  const intact = scores.filter((_, i) => !breaks[i]);
  const eff =
    spec.curve === null || spec.curve === undefined
      ? []
      : checkpoints.map((flights, i) => ({
          flights,
          score_m: Number((spec.curve![i] ?? mean).toFixed(2)),
        }));
  return {
    run_id: spec.id,
    model_group: spec.mg,
    valid: !invalid,
    submission_kind: spec.kind ?? "explicit",
    score_m: invalid ? 0 : Number(mean.toFixed(2)),
    raw_score_m: invalid ? Number(mean.toFixed(2)) : Number(mean.toFixed(2)),
    intact_score_m: Number(
      (intact.reduce((a, b) => a + b, 0) / Math.max(1, intact.length)).toFixed(2),
    ),
    median_distance_m: Number([...scores].sort((a, b) => a - b)[10]!.toFixed(2)),
    break_rate: breaks.filter(Boolean).length / 20,
    seed_scores_m: invalid ? scores.map(() => 0) : scores,
    seed_breaks: invalid ? scores.map(() => false) : breaks,
    regimes,
    efficiency: eff,
    cost: {
      usd: null,
      status: "untracked",
      basis: null,
      tokens: null,
      llm_s: null,
      wall_s: null,
      ...spec.cost,
    },
    flights_used: budget === null ? null : Math.min(budget, 9 + (spec.seed % 11)),
    flight_budget: budget,
    updated_at: 1766246400 + spec.seed * 60,
  };
}

function summary(scores: number[]) {
  const n = scores.length;
  const mean = scores.reduce((a, b) => a + b, 0) / n;
  const std = n > 1 ? Math.sqrt(scores.reduce((a, b) => a + (b - mean) ** 2, 0) / (n - 1)) : null;
  const t = T95[n - 1];
  const half = n >= 3 && std !== null && t ? (t * std) / Math.sqrt(n) : null;
  return {
    n,
    mean: Number(mean.toFixed(2)),
    std: std === null ? null : Number(std.toFixed(2)),
    min: Math.min(...scores),
    max: Math.max(...scores),
    ci95_low: half === null ? null : Number((mean - half).toFixed(2)),
    ci95_high: half === null ? null : Number((mean + half).toFixed(2)),
  };
}

function avg(xs: (number | null)[]): number | null {
  const v = xs.filter((x): x is number => x !== null);
  return v.length ? Number((v.reduce((a, b) => a + b, 0) / v.length).toFixed(4)) : null;
}

function makeModel(
  base: Omit<
    ModelGroup,
    | "run_ids"
    | "score"
    | "mean_intact_m"
    | "submit_rate"
    | "valid_rate"
    | "cost"
    | "efficiency_mean"
  >,
  runs: CompareRun[],
  checkpoints: number[],
): ModelGroup {
  const mine = runs.filter((r) => r.model_group === base.id);
  const curves = mine.filter((r) => r.efficiency.length > 0);
  return {
    ...base,
    run_ids: mine.map((r) => r.run_id),
    score: summary(mine.map((r) => r.score_m)),
    mean_intact_m: avg(mine.map((r) => r.intact_score_m)),
    submit_rate: mine.filter((r) => r.submission_kind === "explicit").length / mine.length,
    valid_rate: mine.filter((r) => r.valid).length / mine.length,
    cost: {
      n_priced: mine.filter((r) => r.cost.usd !== null).length,
      mean_usd: avg(mine.map((r) => r.cost.usd)),
      mean_tokens: avg(mine.map((r) => r.cost.tokens)),
      mean_llm_s: avg(mine.map((r) => r.cost.llm_s)),
      mean_wall_s: avg(mine.map((r) => r.cost.wall_s)),
    },
    efficiency_mean:
      curves.length >= 2
        ? checkpoints.map((flights) => ({
            flights,
            score_m: Number(
              (
                curves.reduce(
                  (a, r) => a + (r.efficiency.find((p) => p.flights === flights)?.score_m ?? 0),
                  0,
                ) / curves.length
              ).toFixed(2),
            ),
            n: curves.length,
          }))
        : null,
  };
}

/** Run ids on the frontier for one measure: no other run is both cheaper and at least as good. */
function frontier(runs: CompareRun[], key: MeasureKey): string[] {
  const pts = runs
    .map((r) => ({ id: r.run_id, score: r.score_m, cost: r.cost[key === "usd" ? "usd" : key] }))
    .filter((p): p is { id: string; score: number; cost: number } => p.cost !== null);
  return pts
    .filter(
      (p) =>
        !pts.some(
          (q) =>
            q.id !== p.id &&
            q.cost <= p.cost &&
            q.score >= p.score &&
            (q.cost < p.cost || q.score > p.score),
        ),
    )
    .map((p) => p.id);
}

function makeGroup(
  g: Pick<
    Group,
    "key" | "label" | "conditions" | "legacy" | "iterative" | "reference" | "starter"
  > &
    Partial<Pick<Group, "class_id" | "class_label">>,
  checkpoints: number[],
  models: ModelGroup[],
  runs: CompareRun[],
  prefix: string,
): Group {
  return {
    ...g,
    seeds: SEED_NAMES(prefix),
    regimes: REGIMES,
    checkpoints,
    models,
    runs,
    pareto: {
      usd: frontier(runs, "usd"),
      tokens: frontier(runs, "tokens"),
      llm_s: frontier(runs, "llm_s"),
      wall_s: frontier(runs, "wall_s"),
    },
  };
}

const CHECKPOINTS = [0, 1, 5, 10, 20];
const MG = {
  qwen: "mg-1a2b3c4d",
  qwenCtx: "mg-5e6f7a8b",
  lfm: "mg-9c0d1e2f",
  gpt: "mg-3a4b5c6d",
  llama: "mg-7e8f9a0b",
} as const;

const priced = (usd: number, tokens: number, llm: number, wall: number): Partial<RunCost> => ({
  usd,
  status: "complete",
  basis: "api",
  tokens,
  llm_s: llm,
  wall_s: wall,
});
const local = (tokens: number | null, llm: number, wall: number): Partial<RunCost> => ({
  usd: null,
  status: "untracked",
  tokens,
  llm_s: llm,
  wall_s: wall,
});

const iterRuns: CompareRun[] = [
  makeRun(
    {
      id: "qwen4_35b_a3b_iter_01",
      mg: MG.qwen,
      level: 31,
      seed: 11,
      curve: [18, 22, 26, 29, 31],
      cost: local(118000, 300, 1180),
    },
    CHECKPOINTS,
    20,
  ),
  makeRun(
    {
      id: "qwen4_35b_a3b_iter_02",
      mg: MG.qwen,
      level: 26,
      seed: 12,
      kind: "recovered",
      breaks: 0.15,
      curve: [18, 20, 23, 25, 26],
      cost: local(131000, 342, 1320),
    },
    CHECKPOINTS,
    20,
  ),
  makeRun(
    {
      id: "qwen4_35b_a3b_iter_03",
      mg: MG.qwen,
      level: 22,
      seed: 13,
      invalid: true,
      kind: "none",
      curve: [18, 19, 20, 21, 22],
      cost: local(null, 280, 1010),
    },
    CHECKPOINTS,
    20,
  ),
  makeRun(
    {
      id: "qwen4_35b_ctx48_iter_01",
      mg: MG.qwenCtx,
      level: 34,
      seed: 21,
      curve: [18, 24, 29, 32, 34],
      cost: local(142000, 410, 1500),
    },
    CHECKPOINTS,
    20,
  ),
  makeRun(
    {
      id: "qwen4_35b_ctx48_iter_02",
      mg: MG.qwenCtx,
      level: 30,
      seed: 22,
      curve: [18, 22, 26, 28, 30],
      cost: local(137000, 388, 1440),
    },
    CHECKPOINTS,
    20,
  ),
  makeRun(
    {
      id: "lfm2_5_24b_iter_01",
      mg: MG.lfm,
      level: 15,
      seed: 31,
      breaks: 0.25,
      curve: [18, 16, 15, 15, 15],
      cost: local(88000, 210, 760),
    },
    CHECKPOINTS,
    20,
  ),
  makeRun(
    {
      id: "gpt5mini_iter_01",
      mg: MG.gpt,
      level: 36,
      seed: 41,
      curve: [18, 25, 31, 34, 36],
      cost: priced(0.62, 210000, 190, 640),
    },
    CHECKPOINTS,
    20,
  ),
  makeRun(
    {
      id: "gpt5mini_iter_02",
      mg: MG.gpt,
      level: 33,
      seed: 42,
      curve: [18, 23, 29, 32, 33],
      cost: priced(0.55, 195000, 175, 600),
    },
    CHECKPOINTS,
    20,
  ),
  makeRun(
    {
      id: "gpt5mini_iter_03",
      mg: MG.gpt,
      level: 38,
      seed: 43,
      curve: [18, 26, 32, 36, 38],
      cost: priced(0.71, 240000, 220, 720),
    },
    CHECKPOINTS,
    20,
  ),
  makeRun(
    {
      id: "llama3_70b_iter_01",
      mg: MG.llama,
      level: 24,
      seed: 51,
      curve: [18, 20, 22, 24, 24],
      cost: local(null, 520, 2100),
    },
    CHECKPOINTS,
    20,
  ),
  makeRun(
    {
      id: "llama3_70b_iter_02",
      mg: MG.llama,
      level: 27,
      seed: 52,
      curve: [18, 21, 24, 26, 27],
      cost: local(null, 560, 2300),
    },
    CHECKPOINTS,
    20,
  ),
  makeRun(
    {
      id: "llama3_70b_iter_03",
      mg: MG.llama,
      level: 21,
      seed: 53,
      kind: "recovered",
      curve: [18, 19, 20, 21, 21],
      cost: local(null, 495, 2000),
    },
    CHECKPOINTS,
    20,
  ),
];

const shotRuns: CompareRun[] = [
  makeRun(
    {
      id: "qwen4_35b_a3b_oneshot_01",
      mg: MG.qwen,
      level: 17,
      seed: 61,
      breaks: 0.2,
      cost: local(21000, 60, 240),
    },
    [],
    null,
  ),
  makeRun(
    {
      id: "qwen4_35b_ctx48_oneshot_01",
      mg: MG.qwenCtx,
      level: 19,
      seed: 62,
      cost: local(23000, 66, 250),
    },
    [],
    null,
  ),
  makeRun(
    {
      id: "gpt5mini_oneshot_01",
      mg: MG.gpt,
      level: 25,
      seed: 63,
      cost: priced(0.07, 18000, 24, 55),
    },
    [],
    null,
  ),
  makeRun(
    {
      id: "gpt5mini_oneshot_02",
      mg: MG.gpt,
      level: 22,
      seed: 64,
      cost: priced(0.06, 17000, 22, 50),
    },
    [],
    null,
  ),
];

const base = (
  id: string,
  model: string,
  model_config: ModelGroup["model_config"],
  color_index: number,
  n_unfinished: number,
) => ({
  id,
  model,
  model_config,
  color_index,
  n_unfinished,
});

const iterModels = [
  makeModel(base(MG.qwen, "unsloth/Qwen4-35B-A3B-GGUF", null, 0, 2), iterRuns, CHECKPOINTS),
  makeModel(
    base(
      MG.qwenCtx,
      "unsloth/Qwen4-35B-A3B-GGUF",
      { context_length: 49152, kv_cache_dtype: "q4_0" },
      1,
      0,
    ),
    iterRuns,
    CHECKPOINTS,
  ),
  makeModel(base(MG.lfm, "LiquidAI/LFM2.5-24B-A2B", null, 2, 1), iterRuns, CHECKPOINTS),
  makeModel(base(MG.gpt, "openai/gpt-5-mini", null, 3, 0), iterRuns, CHECKPOINTS),
  makeModel(base(MG.llama, "meta/Llama-3-70B-Instruct", null, 4, 0), iterRuns, CHECKPOINTS),
].sort((a, b) => (b.score.mean ?? -1) - (a.score.mean ?? -1));

const shotModels = [
  makeModel(base(MG.qwen, "unsloth/Qwen4-35B-A3B-GGUF", null, 0, 0), shotRuns, []),
  makeModel(
    base(
      MG.qwenCtx,
      "unsloth/Qwen4-35B-A3B-GGUF",
      { context_length: 49152, kv_cache_dtype: "q4_0" },
      1,
      0,
    ),
    shotRuns,
    [],
  ),
  makeModel(base(MG.gpt, "openai/gpt-5-mini", null, 3, 0), shotRuns, []),
].sort((a, b) => (b.score.mean ?? -1) - (a.score.mean ?? -1));

export const iterativeGroup: Group = makeGroup(
  {
    key: "iterative|20|standard|val|1|open",
    label: "Iterative · 20 flights · standard track",
    class_id: "open",
    class_label: "Open",
    conditions: {
      mode: "iterative",
      flight_budget: 20,
      track: "standard",
      split: "val",
      design_version: 1,
      construction_class: "open",
    },
    legacy: false,
    iterative: true,
    reference: { name: "classic_balsa", score_m: 29.33 },
    starter: { score_m: 18.2, intact_score_m: 17.9 },
  },
  CHECKPOINTS,
  iterModels,
  iterRuns,
  "a",
);

export const oneShotGroup: Group = makeGroup(
  {
    key: "one_shot|standard|val|1|open|legacy",
    label: "One-shot · standard track",
    class_id: "open",
    class_label: "Open",
    conditions: {
      mode: "one_shot",
      track: "standard",
      split: "val",
      design_version: 1,
      construction_class: "open",
    },
    legacy: true,
    iterative: false,
    reference: null,
    starter: { score_m: 18.2, intact_score_m: 17.9 },
  },
  [],
  shotModels,
  shotRuns,
  "b",
);

export const samplePair: Pair = {
  a: "qwen4_35b_a3b_iter_01",
  b: "qwen4_35b_ctx48_iter_01",
  comparable: true,
  reason: null,
  n_seeds: 20,
  mean_delta_m: 3.1,
  ci95_low_m: 0.4,
  ci95_high_m: 5.9,
  wins: 13,
  losses: 6,
  ties: 1,
  distinguishable: true,
};

export const sampleResponse: CompareResponse = {
  generated_at: 1766246400,
  selection: { requested: null, missing: [], unscored: [] },
  groups: [iterativeGroup, oneShotGroup],
  unfinished: [
    {
      run_id: "qwen4_35b_a3b_iter_04",
      status: "stopped",
      model: "unsloth/Qwen4-35B-A3B-GGUF",
      model_group: MG.qwen,
      group_key: iterativeGroup.key,
    },
    {
      run_id: "qwen4_35b_a3b_iter_05",
      status: "failed",
      model: "unsloth/Qwen4-35B-A3B-GGUF",
      model_group: MG.qwen,
      group_key: iterativeGroup.key,
    },
    {
      run_id: "lfm2_5_24b_iter_02",
      status: "interrupted",
      model: "LiquidAI/LFM2.5-24B-A2B",
      model_group: MG.lfm,
      group_key: iterativeGroup.key,
    },
  ],
  pair: null,
};

/** The same data narrowed the way the server narrows it for a two-run request. */
export function sampleForRuns(ids: string[] | null): CompareResponse {
  if (!ids) return sampleResponse;
  const known = new Set([...iterativeGroup.runs, ...oneShotGroup.runs].map((r) => r.run_id));
  const unfinished = new Set(sampleResponse.unfinished.map((u) => u.run_id));
  const keep = (g: Group): Group | null => {
    const runs = g.runs.filter((r) => ids.includes(r.run_id));
    if (!runs.length) return null;
    const models = g.models
      .map((m) => ({ ...m, run_ids: m.run_ids.filter((id) => ids.includes(id)) }))
      .filter((m) => m.run_ids.length);
    return makeGroup(
      g,
      g.checkpoints,
      models.map((m) => makeModel(m, runs, g.checkpoints)),
      runs,
      g === iterativeGroup ? "a" : "b",
    );
  };
  const groups = [keep(iterativeGroup), keep(oneShotGroup)].filter((g): g is Group => g !== null);
  const pair =
    ids.length === 2 && ids[0] === samplePair.a && ids[1] === samplePair.b
      ? samplePair
      : ids.length === 2 && groups.length === 1
        ? {
            ...samplePair,
            a: ids[0]!,
            b: ids[1]!,
            comparable: false,
            reason: "different seed sets" as const,
            n_seeds: null,
            mean_delta_m: null,
            ci95_low_m: null,
            ci95_high_m: null,
            wins: null,
            losses: null,
            ties: null,
            distinguishable: null,
          }
        : null;
  return {
    ...sampleResponse,
    selection: {
      requested: ids,
      missing: ids.filter((id) => !known.has(id) && !unfinished.has(id)),
      unscored: ids.filter((id) => unfinished.has(id)),
    },
    groups,
    unfinished: sampleResponse.unfinished.filter((u) => ids.includes(u.run_id)),
    pair,
  };
}
