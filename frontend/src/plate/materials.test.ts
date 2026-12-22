import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { MATERIAL_LOOKS, materialLook, UNKNOWN_LOOK } from "./materials";
import { FALLBACK, ROLE_VARS, type Role } from "./palette";

const css = readFileSync(new URL("../styles/tokens.css", import.meta.url), "utf8");

/** The colour tokens of a theme: the light block overrides the dark one. */
function tokens(theme: "dark" | "light"): Record<string, string> {
  const out: Record<string, string> = {};
  const [dark = "", light = ""] = css.split(':root[data-theme="light"]');
  for (const block of theme === "dark" ? [dark] : [dark, light])
    for (const m of block.matchAll(/(--[\w-]+):\s*(#[0-9a-f]{6})\b/gi)) out[m[1]!] ??= m[2]!;
  if (theme === "light")
    for (const m of light.matchAll(/(--[\w-]+):\s*(#[0-9a-f]{6})\b/gi)) out[m[1]!] = m[2]!;
  return out;
}

function oklab(hex: string): [number, number, number] {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}
const distance = (a: string, b: string) => {
  const [p, q] = [oklab(a), oklab(b)];
  return Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
};

describe("materials", () => {
  const roles = [...new Set(Object.values(MATERIAL_LOOKS).map((l) => l.token))] as Role[];

  it.each(["dark", "light"] as const)("stay clear of live, break and ok (%s)", (theme) => {
    const t = tokens(theme);
    for (const role of roles)
      for (const reserved of ["--live", "--break", "--ok"]) {
        const mat = t[ROLE_VARS[role]];
        expect(mat, ROLE_VARS[role]).toBeDefined();
        expect(
          distance(mat!, t[reserved]!),
          `${ROLE_VARS[role]} against ${reserved}`,
        ).toBeGreaterThan(0.08);
      }
  });
  it("match the fallback palette", () => {
    const t = tokens("dark");
    for (const role of roles) expect(FALLBACK[role]).toBe(t[ROLE_VARS[role]]);
  });
  it("let light through films and tissue only", () => {
    for (const name of ["balsa", "carbon", "xps", "foamboard", "pla", "lw_pla", "lead", "card"])
      expect(materialLook(name).opacity).toBe(1);
    const films = ["mylar_12", "mylar_23", "film_light", "film_standard"];
    const seen = films.map((n) => materialLook(n).opacity);
    expect(seen).toEqual([...seen].sort());
    expect(Math.max(...seen)).toBeLessThan(0.6);
  });
  it("draw an unknown name in the secondary ink", () => {
    expect(materialLook("unobtainium")).toBe(UNKNOWN_LOOK);
  });
});
