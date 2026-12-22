import { describe, expect, it } from "vitest";
import { designHud } from "./hudRows";
import { grams, partsRows } from "./partsRows";
import type { Design } from "./types";

const row = (id: string, mass_kg: number, material = "lw_pla") => ({
  id,
  label: id,
  kind: "surface",
  detail: "LW-PLA shell 0.4 mm",
  materials: [material, "carbon"],
  mass_kg,
  components: [`segment:${id}:0`],
});
const design = (rows: unknown, mass_kg: number | null = 0.1): Design => ({
  exists: true,
  valid: true,
  mass_kg,
  mesh: { rows },
});

describe("the parts list", () => {
  it("writes masses to 0.1 g", () => {
    expect(grams(0.09299)).toBe("93.0 g");
    expect(grams(0.00025)).toBe("0.3 g");
    expect(grams(0.00004)).toBe("<0.1 g");
    expect(grams(0)).toBe("0.0 g");
  });
  it("totals the design's own mass, not the rounded rows", () => {
    // three rows of 0.04 g more than they show
    const d = design([row("a", 0.01004), row("b", 0.01004), row("c", 0.01004)], 0.03012);
    expect(partsRows(d)!.lines.map((l) => l.mass)).toEqual(["10.0 g", "10.0 g", "10.0 g"]);
    expect(partsRows(d)!.total).toBe("30.1 g");
    expect(designHud(d).rows.find((r) => r.k === "Mass")!.v).toBe("30.1 g");
  });
  it("is missing when there are no rows", () => {
    for (const d of [null, undefined, {}, design(undefined), design([])])
      expect(partsRows(d)).toBeNull();
  });
  it("shows the main material's colour, or the fallback for an unknown one", () => {
    const lines = partsRows(design([row("a", 1), row("b", 1, "unobtainium")]))!.lines;
    expect(lines[0]!.swatch).toEqual({ color: "--mat-lw-pla", opacity: 1 });
    expect(lines[1]!.swatch.color).toBe("--ink-2");
  });
  it("keeps the components a row highlights", () => {
    expect(partsRows(design([row("a", 1)]))!.lines[0]!.components).toEqual(["segment:a:0"]);
  });
});
