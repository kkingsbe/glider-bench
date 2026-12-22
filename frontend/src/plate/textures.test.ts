import { describe, expect, it } from "vitest";
import { MATERIAL_LOOKS } from "./materials";
import { MAX_CONTRAST, patternTile, PATTERNS } from "./textures";

const STOCK = ["balsa_light", "balsa", "balsa_hard", "basswood", "spruce", "bamboo", "carbon", "xps", "foamboard", "pla", "lw_pla"]; // prettier-ignore

describe("patterns", () => {
  it.each(PATTERNS)("%s is repeatable, neutral, faint and seamless", (name) => {
    const t = patternTile(name);
    const { width: w, height: h, factors: f } = t;
    expect(f.length).toBe(w * h);
    expect(patternTile(name).factors).toEqual(f);
    const mean = f.reduce((s, v) => s + v, 0) / f.length;
    expect(mean).toBeCloseTo(1, 4);
    let far = 0;
    for (const v of f) far = Math.max(far, Math.abs(v - 1));
    expect(far).toBeLessThanOrEqual(MAX_CONTRAST + 1e-6);
    expect(far).toBeGreaterThan(0.02);
    // the step over the edge of the tile is like the steps inside it
    const step = (di: number, dj: number, edge: boolean) => {
      let [sum, n] = [0, 0];
      for (let j = 0; j < h; j++)
        for (let i = 0; i < w; i++) {
          if ((di ? i === w - 1 : j === h - 1) !== edge) continue;
          sum += Math.abs(f[j * w + i]! - f[((j + dj) % h) * w + ((i + di) % w)]!);
          n++;
        }
      return sum / n;
    };
    for (const [di, dj] of [
      [1, 0],
      [0, 1],
    ] as const)
      // prettier-ignore
      expect(step(di, dj, true)).toBeLessThanOrEqual(3 * step(di, dj, false) + 1e-6);
  });
  it("belong to every wood, foam and plastic but foamboard", () => {
    for (const name of STOCK)
      expect(MATERIAL_LOOKS[name]!.pattern, name).toSatisfy((p: unknown) =>
        name === "foamboard" ? p === null : PATTERNS.includes(p as never),
      );
    for (const name of ["lead", "glue", "mylar_12", "film_standard", "packing_tape"])
      expect(MATERIAL_LOOKS[name]!.pattern).toBeNull();
  });
});
