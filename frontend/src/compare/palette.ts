import type { Group, ModelGroup } from "./types";

export const CAT_COUNT = 8;

/** CSS colour for a model group's `color_index`; past 8 the colours repeat and labels disambiguate. */
export function catVar(colorIndex: number): string {
  const i = ((Math.trunc(colorIndex) % CAT_COUNT) + CAT_COUNT) % CAT_COUNT;
  return `var(--cat-${i + 1})`;
}

/** True when more model groups exist than colours, so colour alone cannot identify them. */
export function colorsRepeat(groups: readonly Group[]): boolean {
  const seen = new Set<string>();
  for (const g of groups) for (const m of g.models) seen.add(m.id);
  return seen.size > CAT_COUNT;
}

/** Every model group on the page once, keyed by id (the same id appears in each condition group). */
export function modelIndex(groups: readonly Group[]): Map<string, ModelGroup> {
  const out = new Map<string, ModelGroup>();
  for (const g of groups) for (const m of g.models) if (!out.has(m.id)) out.set(m.id, m);
  return out;
}
