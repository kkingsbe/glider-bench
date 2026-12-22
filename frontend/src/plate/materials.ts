// What each material looks like: its colour role and how much light it lets through. One entry per stock, shell and covering name of the design format
// (`tests/test_airframe.py` checks that none is missing).

import type { MaterialRole, Role } from "./palette";

export interface MaterialLook {
  token: MaterialRole | "ink" | "ink2";
  /** 1 is solid. */
  opacity: number;
}

/** A name this table does not know: drawn, but in no material's colour. */
export const UNKNOWN_LOOK: MaterialLook = { token: "ink2" satisfies Role, opacity: 1 };

export const MATERIAL_LOOKS: Readonly<Record<string, MaterialLook>> = {
  balsa_light: { token: "matBalsaLight", opacity: 1 },
  balsa: { token: "matBalsa", opacity: 1 },
  balsa_hard: { token: "matBalsaHard", opacity: 1 },
  basswood: { token: "matBasswood", opacity: 1 },
  spruce: { token: "matSpruce", opacity: 1 },
  bamboo: { token: "matBamboo", opacity: 1 },
  carbon: { token: "matCarbon", opacity: 1 },
  xps: { token: "matXps", opacity: 1 },
  foamboard: { token: "matFoamboard", opacity: 1 },
  pla: { token: "matPla", opacity: 1 },
  lw_pla: { token: "matLwPla", opacity: 1 },
  lead: { token: "matLead", opacity: 1 },
  glue: { token: "ink", opacity: 1 },
  mylar_12: { token: "matFilm", opacity: 0.22 },
  mylar_23: { token: "matFilm", opacity: 0.28 },
  film_light: { token: "matFilm", opacity: 0.34 },
  film_standard: { token: "matFilm", opacity: 0.45 },
  packing_tape: { token: "matTape", opacity: 0.4 },
  tissue: { token: "matPaper", opacity: 0.45 },
  paper: { token: "matPaper", opacity: 0.8 },
  card: { token: "matPaper", opacity: 1 },
};

export const materialLook = (name: string): MaterialLook => MATERIAL_LOOKS[name] ?? UNKNOWN_LOOK;
