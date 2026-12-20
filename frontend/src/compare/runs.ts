import type { CompareResponse, CompareRun, Group, ModelGroup } from "./types";

export interface RunEntry {
  run: CompareRun;
  group: Group;
  model: ModelGroup;
}

export function indexRuns(data: CompareResponse): Map<string, RunEntry> {
  const out = new Map<string, RunEntry>();
  for (const group of data.groups) {
    const models = new Map(group.models.map((m) => [m.id, m]));
    for (const run of group.runs) {
      const model = models.get(run.model_group);
      if (model) out.set(run.run_id, { run, group, model });
    }
  }
  return out;
}

/** The group's model groups with their runs, in the server's order. */
export function modelRows(group: Group): { model: ModelGroup; runs: CompareRun[] }[] {
  return group.models.map((model) => ({
    model,
    runs: group.runs.filter((r) => r.model_group === model.id),
  }));
}

export const runHref = (id: string): string => `#/run/${encodeURIComponent(id)}`;

/** Pull labels apart: returns values at least `gap` apart, keeping order and staying near the input. */
export function spreadLabels(
  values: readonly number[],
  gap: number,
  lo: number,
  hi: number,
): number[] {
  const order = values.map((v, i) => ({ v, i })).sort((a, b) => a.v - b.v);
  const pos = order.map((o) => o.v);
  for (let k = 0; k < 40; k++) {
    let moved = false;
    for (let j = 1; j < pos.length; j++) {
      const d = pos[j]! - pos[j - 1]!;
      if (d < gap - 1e-9) {
        const push = (gap - d) / 2;
        pos[j - 1] = pos[j - 1]! - push;
        pos[j] = pos[j]! + push;
        moved = true;
      }
    }
    for (let j = 0; j < pos.length; j++) pos[j] = Math.min(hi, Math.max(lo, pos[j]!));
    if (!moved) break;
  }
  const out = new Array<number>(values.length);
  order.forEach((o, j) => {
    out[o.i] = pos[j]!;
  });
  return out;
}
