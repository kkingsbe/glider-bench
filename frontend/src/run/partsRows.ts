// The parts list of the Model view as data. The rows and their masses come from the server; nothing is worked out here.

import { materialLook } from "../plate/materials";
import { ROLE_VARS } from "../plate/palette";
import type { MeshSpec, PartRow } from "../plate/types";
import type { Design } from "./types";

export interface PartsLine {
  id: string;
  label: string;
  detail: string;
  mass: string;
  /** The CSS variable of the main material's colour, and how solid the material is. */
  swatch: { color: string; opacity: number };
  components: string[];
}

export interface PartsRows {
  lines: PartsLine[];
  total: string;
}

/** Grams to 0.1 g, as the HUD writes them. A part too light for that is not shown as nothing. */
export function grams(kg: number): string {
  const g = kg * 1000;
  return g > 0 && g < 0.05 ? "<0.1 g" : `${g.toFixed(1)} g`;
}

/** Films are nearly clear in 3D; a swatch that thin would look empty. */
const SWATCH_MIN = 0.5;

function line(row: PartRow): PartsLine {
  const { token, opacity } = materialLook(row.materials[0] ?? "");
  return {
    id: row.id,
    label: row.label,
    detail: row.detail,
    mass: grams(row.mass_kg),
    swatch: { color: ROLE_VARS[token], opacity: Math.max(SWATCH_MIN, opacity) },
    components: row.components,
  };
}

/** Null when there is nothing to list: no design, or a mesh from a server that sends no rows. */
export function partsRows(design: Design | null | undefined): PartsRows | null {
  const rows = (design?.mesh as MeshSpec | null | undefined)?.rows;
  if (!rows?.length) return null;
  return {
    lines: rows.map(line),
    total: design?.mass_kg != null ? grams(design.mass_kg) : "—",
  };
}
