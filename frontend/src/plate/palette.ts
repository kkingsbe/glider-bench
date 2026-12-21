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
} as const;

export type Role = keyof typeof ROLE_VARS;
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
