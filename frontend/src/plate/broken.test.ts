import * as THREE from "three";
import { describe, expect, it } from "vitest";
import { applyBroken, isBroken, type Comp, type LineMaterial } from "./build";
import type { Role } from "./palette";
import { brokenAt } from "./trailData";

const kit = {
  setRole(m: THREE.Material, role: Role) {
    m.userData.role = role;
  },
};
const comp = (role: Role, opacity: number): Comp => {
  const clear = opacity < 1;
  const mat = new THREE.MeshLambertMaterial({ transparent: clear, opacity, depthWrite: !clear });
  mat.userData.role = role;
  const wire = new THREE.Material() as LineMaterial;
  wire.userData.role = "ink";
  return { fills: [{ mat, role, opacity }], wires: [wire] };
};
const glider = () =>
  new Map<string, Comp>([
    ["boom:fuselage", comp("matCarbon", 1)],
    ["pod:nose:0", comp("matLwPla", 1)],
    ["surface:main_wing:left", comp("matFilm", 0.34)],
    ["segment:wing:0", comp("matLwPla", 1)],
  ]);
const look = (c: Comp) => {
  const { mat } = c.fills[0]!;
  return [mat.userData.role, mat.opacity, mat.transparent, mat.depthWrite, c.wires[0]!.userData.role]; // prettier-ignore
};

describe("breaks", () => {
  const events = [
    { t: 1, component: "boom:fuselage", detached: ["pod:nose:0"] },
    { t: 2, component: "main_wing:left", detached: [] },
  ];

  it("turn a broken boom and what came off with it red", () => {
    const comps = glider();
    applyBroken(kit, comps, brokenAt(events, 1.5));
    expect(look(comps.get("boom:fuselage")!)).toEqual(["brk", 0.4, true, false, "brk"]);
    expect(look(comps.get("pod:nose:0")!)).toEqual(["brk", 0.4, true, false, "brk"]);
    expect(look(comps.get("segment:wing:0")!)).toEqual(["matLwPla", 1, false, true, "ink"]);
    expect(look(comps.get("surface:main_wing:left")!)[0]).toBe("matFilm");
  });
  it("match a surface with and without its prefix", () => {
    const [long, short] = ["surface:main_wing:left", "main_wing:left"];
    for (const named of [long, short])
      for (const component of [long, short])
        expect(isBroken(component, new Set([named]))).toBe(true);
    expect(isBroken(long, new Set(["main_wing:right", "boom:main_wing:left"]))).toBe(false);
  });
  it("never make a film denser than it was", () => {
    const comps = glider();
    applyBroken(kit, comps, brokenAt(events, 2));
    expect(look(comps.get("surface:main_wing:left")!)).toEqual(["brk", 0.34, true, false, "brk"]);
  });
  it("are undone by seeking back", () => {
    const comps = glider();
    const before = [...comps.values()].map(look);
    applyBroken(kit, comps, brokenAt(events, 3));
    applyBroken(kit, comps, brokenAt(events, 0.5));
    expect([...comps.values()].map(look)).toEqual(before);
  });
});
