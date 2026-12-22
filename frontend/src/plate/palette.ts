// The colour roles the scene draws in, read from the page's CSS variables (so a theme change recolours it).

export const ROLE_VARS = {
  ink: "--ink",
  ink2: "--ink-2",
  ink3: "--ink-3",
  old: "--path-old",
  brk: "--break",
  ok: "--ok",
  line: "--line",
  strong: "--line-strong",
  plate: "--plate",
  matBalsaLight: "--mat-balsa-light",
  matBalsa: "--mat-balsa",
  matBalsaHard: "--mat-balsa-hard",
  matBasswood: "--mat-basswood",
  matSpruce: "--mat-spruce",
  matBamboo: "--mat-bamboo",
  matCarbon: "--mat-carbon",
  matXps: "--mat-xps",
  matFoamboard: "--mat-foamboard",
  matPla: "--mat-pla",
  matLwPla: "--mat-lw-pla",
  matLead: "--mat-lead",
  matFilm: "--mat-film",
  matPaper: "--mat-paper",
  matTape: "--mat-tape",
} as const;

export type Role = keyof typeof ROLE_VARS;
/** The roles that are a material's own colour. */
export type MaterialRole = Extract<Role, `mat${string}`>;
export type Palette = Record<Role, string>;

/** Used when a variable is not defined (a page without the tokens). */
export const FALLBACK: Palette = {
  ink: "#ece5d6",
  ink2: "#a59d8e",
  ink3: "#8a8377",
  old: "#857d70",
  brk: "#e5484d",
  ok: "#8fc98a",
  line: "#2e2a25",
  strong: "#5a5349",
  plate: "#0a0908",
  matBalsaLight: "#e8d6b0",
  matBalsa: "#d9bf92",
  matBalsaHard: "#c4a274",
  matBasswood: "#d5cbb8",
  matSpruce: "#a8704a",
  matBamboo: "#aaa04e",
  matCarbon: "#5b6066",
  matXps: "#8fc3e6",
  matFoamboard: "#c2c0b9",
  matPla: "#8a4fd0",
  matLwPla: "#b9a2e6",
  matLead: "#4f6079",
  matFilm: "#cfe0ea",
  matPaper: "#c2c0b9",
  matTape: "#b89a78",
};

export function readPalette(style: Pick<CSSStyleDeclaration, "getPropertyValue">): Palette {
  const out = { ...FALLBACK };
  for (const k of Object.keys(ROLE_VARS) as Role[]) {
    out[k] = style.getPropertyValue(ROLE_VARS[k]).trim() || FALLBACK[k];
  }
  return out;
}

/** Colour channels (0 to 1, as three reads them) summed above 1.5: a light plate wants dark ink and a different exposure opacity. */
export function isLightPlate(r: number, g: number, b: number): boolean {
  return r + g + b > 1.5;
}
