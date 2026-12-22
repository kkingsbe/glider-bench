import { modelConfigLines, modelConfigSummary, modelName } from "../lib/format";
import type { Setup } from "./types";

interface Parts {
  base: string;
  publisher: string;
  /** The file variant: "Q6_K" in "x/Model-GGUF:Q6_K". */
  variant: string;
}

function split(model: string): Parts {
  const path = model.replace(/\\/g, "/").split("/").filter(Boolean);
  const [file = model, variant = ""] = modelName(model).split(":");
  return { base: file.replace(/-GGUF$/i, ""), publisher: path.at(-2) ?? "", variant };
}

/** What of a setup's settings its twins, of the very same model, don't share. */
function settingsApart(s: Setup, twins: readonly Setup[]): string[] {
  const own = s.model_config ?? {};
  if (!modelConfigLines(own).length) return ["default settings"];
  const differs = Object.fromEntries(
    Object.entries(own).filter(([k, v]) =>
      twins.some((t) => JSON.stringify(t.model_config?.[k]) !== JSON.stringify(v)),
    ),
  );
  const shown = Object.keys(differs).length ? differs : own;
  return [modelConfigSummary(shown), modelConfigLines(shown).join(", ")];
}

/**
 * What each setup of an edition is called: the last part of the model id, and, where two would
 * read the same, what tells them apart.
 */
export function setupNames(setups: readonly Setup[]): Map<string, string> {
  const parts = new Map(setups.map((s) => [s.id, split(s.model)]));
  const name = (s: Setup, detail: 0 | 1): string => {
    const p = parts.get(s.id)!;
    const twins = setups.filter((t) => t !== s && parts.get(t.id)!.base === p.base);
    const add: string[] = [];
    if (twins.some((t) => parts.get(t.id)!.publisher !== p.publisher)) add.push(p.publisher);
    if (twins.some((t) => parts.get(t.id)!.variant !== p.variant)) add.push(p.variant);
    const same = twins.filter((t) => t.model === s.model);
    if (same.length) add.push(settingsApart(s, same).at(detail) ?? "default settings");
    return [p.base, add.filter(Boolean).join(", ")].filter(Boolean).join(" · ");
  };
  const out = new Map(setups.map((s) => [s.id, name(s, 0)]));
  const clashes = (s: Setup) => setups.some((t) => t !== s && out.get(t.id) === out.get(s.id));
  // The short form of two settings can read the same ("1 setting"), and so can two ids that differ in "-GGUF".
  const long = setups.filter(clashes).map((s) => [s.id, name(s, 1)] as const);
  for (const [id, n] of long) out.set(id, n);
  for (const s of setups.filter(clashes)) out.set(s.id, s.model);
  return out;
}
