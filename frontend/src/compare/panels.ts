// How the compare page names and orders its panels: one set per construction class. Pure.
import { classLabel, classRank, DEFAULT_CLASS } from "../lib/classes";
import type { Group } from "./types";

/** The group's class id: the server's `class_id`, else its conditions, else open. */
export function groupClassId(g: Pick<Group, "class_id" | "conditions">): string {
  const c = g.class_id ?? g.conditions?.construction_class;
  return typeof c === "string" && c ? c : DEFAULT_CLASS;
}

/** The group's class as people read it. */
export function groupClassLabel(g: Pick<Group, "class_id" | "class_label" | "conditions">): string {
  return g.class_label || classLabel(groupClassId(g));
}

/**
 * Panels by class, in the display order (Open, Chuck, Built-up, Foamie, Printed, then the v1 classes),
 * the server's order kept within a class. A copy; the input is not changed.
 */
export function orderByClass<G extends Pick<Group, "class_id" | "conditions">>(groups: G[]): G[] {
  return groups
    .map((g, i) => ({ g, i, rank: classRank(groupClassId(g)) }))
    .sort((a, b) => a.rank - b.rank || a.i - b.i)
    .map((x) => x.g);
}

/**
 * "Chuck · design v2 · standard track …": the class first, then the server's condition label without its own
 * "chuck class" part, so the class is not said twice.
 */
export function panelTitle(
  g: Pick<Group, "class_id" | "class_label" | "conditions" | "label">,
): string {
  const id = groupClassId(g);
  const own = new Set(
    [`${id} class`, `${id.replace(/_/g, " ")} class`, `${groupClassLabel(g)} class`].map((t) =>
      t.toLowerCase(),
    ),
  );
  const rest = g.label
    .split(" · ")
    .filter((part) => !own.has(part.trim().toLowerCase()))
    .join(" · ");
  return rest ? `${groupClassLabel(g)} · ${rest}` : groupClassLabel(g);
}

/** "Chuck reference" for a class reference such as `reference_chuck_v2`; any other name (classic_balsa) as it is. */
export function referenceLabel(
  g: Pick<Group, "class_id" | "class_label" | "conditions" | "reference">,
): string {
  const name = g.reference?.name ?? "";
  return /^reference_[a-z0-9_]+_v\d+$/.test(name) ? `${groupClassLabel(g)} reference` : name;
}
