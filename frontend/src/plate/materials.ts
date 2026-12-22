// What each material looks like: its colour role, its surface pattern and how much light it lets through. One entry per stock, shell and covering name of the design format
// (`tests/test_airframe.py` checks that none is missing).

import type { MaterialRole, Role } from "./palette";
import type { Pattern } from "./textures";

export interface MaterialLook {
  token: MaterialRole | "ink" | "ink2";
  /** 1 is solid. */
  opacity: number;
  pattern: Pattern | null;
}

/** A name this table does not know: drawn, but in no material's colour. */
export const UNKNOWN_LOOK: MaterialLook = {
  token: "ink2" satisfies Role,
  opacity: 1,
  pattern: null,
};

export const MATERIAL_LOOKS: Readonly<Record<string, MaterialLook>> = {
  balsa_light: { token: "matBalsaLight", opacity: 1, pattern: "grain" },
  balsa: { token: "matBalsa", opacity: 1, pattern: "grain" },
  balsa_hard: { token: "matBalsaHard", opacity: 1, pattern: "grain" },
  basswood: { token: "matBasswood", opacity: 1, pattern: "grain-faint" },
  spruce: { token: "matSpruce", opacity: 1, pattern: "grain-strong" },
  bamboo: { token: "matBamboo", opacity: 1, pattern: "bamboo" },
  carbon: { token: "matCarbon", opacity: 1, pattern: "carbon" },
  xps: { token: "matXps", opacity: 1, pattern: "speckle" },
  foamboard: { token: "matFoamboard", opacity: 1, pattern: null },
  pla: { token: "matPla", opacity: 1, pattern: "layers" },
  lw_pla: { token: "matLwPla", opacity: 1, pattern: "layers-coarse" },
  lead: { token: "matLead", opacity: 1, pattern: null },
  glue: { token: "ink", opacity: 1, pattern: null },
  mylar_12: { token: "matFilm", opacity: 0.22, pattern: null },
  mylar_23: { token: "matFilm", opacity: 0.28, pattern: null },
  film_light: { token: "matFilm", opacity: 0.34, pattern: null },
  film_standard: { token: "matFilm", opacity: 0.45, pattern: null },
  packing_tape: { token: "matTape", opacity: 0.4, pattern: null },
  tissue: { token: "matPaper", opacity: 0.45, pattern: "fibres" },
  paper: { token: "matPaper", opacity: 0.8, pattern: "fibres" },
  card: { token: "matPaper", opacity: 1, pattern: "fibres" },
};

export const materialLook = (name: string): MaterialLook => MATERIAL_LOOKS[name] ?? UNKNOWN_LOOK;
