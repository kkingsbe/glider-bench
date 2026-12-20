import { modelConfigSummary, modelName } from "../legacy/format.js";
import { metres } from "./format";
import type { CompareResponse, CompareRun, ModelGroup } from "./types";

export interface ModelLabel {
  name: string;
  /** Short settings summary ("48K ctx · kv q4_0"); empty for a model with default settings. */
  variant: string;
  /** name + variant, for tooltips and accessible names. */
  full: string;
}

/** Variant text for a group that shares its model with a configured group but has no config of its own. */
export const DEFAULT_VARIANT = "default settings";

type Labelled = Pick<ModelGroup, "model" | "model_config"> & { needs_default_label?: boolean };

/**
 * Flags the unconfigured model groups that sit beside another group of the same model in the
 * response, so `modelLabel` can call them "default settings" instead of leaving them looking
 * identical. Groups are counted once by id even when they appear in several condition groups.
 * Pure; returns a copy, applied once to each response in `api.ts`.
 */
export function markDefaultLabels(data: CompareResponse): CompareResponse {
  const ids = new Map<string, Set<string>>();
  for (const g of data.groups)
    for (const m of g.models) {
      const set = ids.get(m.model) ?? new Set<string>();
      set.add(m.id);
      ids.set(m.model, set);
    }
  return {
    ...data,
    groups: data.groups.map((g) => ({
      ...g,
      models: g.models.map((m) =>
        (ids.get(m.model)?.size ?? 0) > 1 && !modelConfigSummary(m.model_config)
          ? { ...m, needs_default_label: true }
          : m,
      ),
    })),
  };
}

export function modelLabel(m: Labelled): ModelLabel {
  const name = modelName(m.model) || m.model;
  const variant =
    modelConfigSummary(m.model_config) || (m.needs_default_label ? DEFAULT_VARIANT : "");
  return { name, variant, full: variant ? `${name} (${variant})` : name };
}

/** Accessible and tooltip text for one run. */
export function runSummary(run: CompareRun, model: ModelGroup): string {
  const label = modelLabel(model).full;
  const breaks = run.seed_breaks ? run.seed_breaks.filter(Boolean).length : null;
  const bits = [
    `${run.run_id}, ${label}`,
    run.valid ? `score ${metres(run.score_m, 2)}` : "invalid design, scored 0 m",
    breaks === null ? null : `${breaks} of ${run.seed_breaks?.length ?? 20} landings broke`,
    run.submission_kind === "recovered" ? "submission recovered by the harness" : null,
    run.submission_kind === "none" ? "no submission" : null,
  ];
  return bits.filter(Boolean).join(", ");
}
