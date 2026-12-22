import * as THREE from "three";
import { describe, expect, it } from "vitest";
import { applyLook, isBroken, type Comp, type JointDot, type LineMaterial } from "./build";
import type { Role } from "./palette";
import type { Api } from "../lib/api";
import { PlateController } from "./controller";
import { brokenAt } from "./trailData";

const kit = {
  setRole(m: THREE.Material, role: Role) {
    m.userData.role = role;
  },
};
const comp = (role: Role, opacity: number, xray = 1): Comp => {
  const clear = opacity < 1;
  const mat = new THREE.MeshLambertMaterial({ transparent: clear, opacity, depthWrite: !clear });
  mat.userData.role = role;
  const wire = new THREE.Material() as LineMaterial;
  wire.userData.role = "ink";
  return { fills: [{ mat, role, opacity, xray }], wires: [{ mat: wire, width: 1 }] };
};
const joint = (): JointDot => ({
  dot: new THREE.Mesh(new THREE.SphereGeometry(1), new THREE.MeshBasicMaterial()),
  radius: 0.003,
});
const glider = () => ({
  comps: new Map<string, Comp>([
    ["boom:fuselage", comp("matCarbon", 1)],
    ["pod:nose:0", comp("matLwPla", 1)],
    ["surface:main_wing:left", comp("matFilm", 0.34, 0.1)],
    ["segment:wing:0", comp("matLwPla", 1, 0.1)],
    ["mass:nose", comp("matLead", 1)],
  ]),
  joints: new Map([
    ["joint:rear", joint()],
    ["joint:nose", joint()],
  ]),
  marks: new THREE.Object3D(),
});
const look = (c: Comp) => {
  const { mat } = c.fills[0]!;
  return [mat.userData.role, mat.opacity, mat.transparent, mat.depthWrite, c.wires[0]!.mat.userData.role]; // prettier-ignore
};

describe("breaks", () => {
  const events = [
    { t: 1, component: "boom:fuselage", detached: ["pod:nose:0"] },
    { t: 2, component: "main_wing:left", detached: [] },
  ];

  it("turn a broken boom and what came off with it red", () => {
    const g = glider();
    const { comps } = g;
    applyLook(kit, g, { broken: brokenAt(events, 1.5), xray: false });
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
    const g = glider();
    const { comps } = g;
    applyLook(kit, g, { broken: brokenAt(events, 2), xray: false });
    expect(look(comps.get("surface:main_wing:left")!)).toEqual(["brk", 0.34, true, false, "brk"]);
  });
  it("are undone by seeking back", () => {
    const g = glider();
    const before = [...g.comps.values()].map(look);
    applyLook(kit, g, { broken: brokenAt(events, 3), xray: false });
    applyLook(kit, g, { broken: brokenAt(events, 0.5), xray: false });
    expect([...g.comps.values()].map(look)).toEqual(before);
  });
  it("mark the joint that failed and the ballast that came off, and no other", () => {
    const g = glider();
    const failure = [{ t: 1, component: "joint:rear", detached: ["joint:rear", "mass:nose"] }];
    applyLook(kit, g, { broken: brokenAt(failure, 1), xray: false });
    const rear = g.joints.get("joint:rear")!.dot;
    expect([rear.visible, rear.material.userData.role]).toEqual([true, "brk"]);
    expect(rear.scale.x).toBeGreaterThan(0.01);
    expect(g.joints.get("joint:nose")!.dot.visible).toBe(false);
    expect(look(g.comps.get("mass:nose")!)[0]).toBe("brk");
    applyLook(kit, g, { broken: brokenAt(failure, 0.9), xray: false });
    expect(rear.visible).toBe(false);
  });
});

describe("X-ray", () => {
  it("fades skins, shows joints and marks, and is undone", () => {
    const g = glider();
    const before = [...g.comps.values()].map(look);
    applyLook(kit, g, { broken: new Set(), xray: true });
    expect(look(g.comps.get("segment:wing:0")!).slice(0, 4)).toEqual(["matLwPla", 0.1, true, false]); // prettier-ignore
    expect(look(g.comps.get("surface:main_wing:left")!)[1]).toBe(0.1);
    expect(look(g.comps.get("mass:nose")!)[1]).toBe(1);
    const { dot } = g.joints.get("joint:rear")!;
    expect([dot.visible, dot.scale.x, g.marks.visible]).toEqual([true, 0.003, true]);
    applyLook(kit, g, { broken: new Set(), xray: false });
    expect([...g.comps.values()].map(look)).toEqual(before);
    expect([dot.visible, g.marks.visible]).toEqual([false, false]);
  });
  it("shows what an opaque skin covers, as a break does", () => {
    const g = glider();
    const wing = g.comps.get("segment:wing:0")!;
    const ribs = new THREE.Object3D();
    wing.inside = { covers: wing.fills, objects: [ribs] };
    const shown = (broken: string[], xray: boolean) => {
      applyLook(kit, g, { broken: new Set(broken), xray });
      return ribs.visible;
    };
    expect(shown([], false)).toBe(false);
    expect(shown([], true)).toBe(true);
    expect(shown(["segment:wing:0"], false)).toBe(true);
    expect(shown([], false)).toBe(false);
  });
  it("belongs to the Model view and survives leaving it", () => {
    const ctl = new PlateController({ api: {} as Api, runId: "x" });
    const seen: boolean[] = [];
    ctl.on("state", (st) => seen.push(st.xray));
    expect(ctl.getState().xray).toBe(false);
    ctl.setXray(true);
    expect(seen).toEqual([true]);
    expect(ctl.xrayOn).toBe(true);
    ctl.setView("exposure");
    expect([ctl.xrayOn, ctl.getState().xray]).toEqual([false, true]);
    ctl.setView("model");
    expect(ctl.xrayOn).toBe(true);
  });
});

describe("highlighting", () => {
  const all = (g: ReturnType<typeof glider>) =>
    [...g.comps.values()].map((c) => [...look(c), c.wires[0]!.mat.linewidth, c.wires[0]!.mat.opacity]); // prettier-ignore

  it.each([false, true])("fades the rest and is undone (X-ray %s)", (xray) => {
    const g = glider();
    applyLook(kit, g, { broken: new Set(), xray });
    const before = all(g);
    applyLook(kit, g, { broken: new Set(), xray, lit: new Set(["mass:nose"]) });
    expect(look(g.comps.get("mass:nose")!)[1]).toBe(1);
    expect(g.comps.get("mass:nose")!.wires[0]!.mat.linewidth).toBeGreaterThan(2);
    for (const hides of ["boom:fuselage", "pod:nose:0", "segment:wing:0"])
      expect(look(g.comps.get(hides)!)[1]).toBeLessThan(0.2);
    applyLook(kit, g, { broken: new Set(), xray, lit: null });
    expect(all(g)).toEqual(before);
  });
  it("shows the joints it names", () => {
    const g = glider();
    applyLook(kit, g, { broken: new Set(), xray: true, lit: new Set(["joint:rear"]) });
    expect([...g.joints.values()].map((j) => j.dot.visible)).toEqual([true, false]);
  });
  it("ignores a component it does not know", () => {
    const g = glider();
    applyLook(kit, g, { broken: new Set(), xray: false });
    const before = all(g);
    applyLook(kit, g, { broken: new Set(), xray: false, lit: new Set(["boom:other"]) });
    expect(all(g)).toEqual(before);
  });
  it("belongs to the Model view and ends when the glider is rebuilt", () => {
    const ctl = new PlateController({ api: {} as Api, runId: "x" });
    ctl.activate();
    const design = (y: number) => ({
      exists: true,
      mesh: { booms: [{ start: [0, 0, 0], end: [-1, y, 0] }], pods: [], panels: [] },
    });
    ctl.update({ design: design(0) });
    ctl.highlight(["boom:a"]);
    expect([...ctl.litNow!]).toEqual(["boom:a"]);
    ctl.update({ design: design(0.1) });
    expect(ctl.litNow).toBeNull();
    ctl.highlight(["boom:a"]);
    ctl.setView("exposure");
    expect(ctl.litNow).toBeNull();
  });
});
