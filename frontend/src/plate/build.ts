// Builders for the scene's three.js objects. Each takes the kit (palette and materials) and returns plain objects the scene components mount and own.

import * as THREE from "three";
import { Line2 } from "three/addons/lines/Line2.js";
import { LineGeometry } from "three/addons/lines/LineGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";
import { b2t, FALLBACK_SPEC, meshOrigin, p2t, type MeshOrigin } from "./frames";
import { PATTERN_GAIN, type PlateKit } from "./kit";
import { materialLook } from "./materials";
import type { Role } from "./palette";
import { partGeometry } from "./partGeometry";
import type { AirframePart, MeshSpec, Outline, PartRole, PlateFrame, Vec3 } from "./types";

export { Line2, LineGeometry, LineMaterial, LineSegments2 };

const positions = (pts: ArrayLike<number>) => {
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pts), 3));
  return g;
};
const v3 = (p: Vec3) => new THREE.Vector3(p[0], p[1], p[2]);

// ---------------------------------------------------------------- the glider

/** A material of one component, and how it looks while the component is whole. */
interface Fill {
  mat: THREE.MeshLambertMaterial;
  role: Role;
  opacity: number;
  /** The most it covers under X-ray, 1 when X-ray leaves it alone. */
  xray: number;
}

/** A component's outline, and its width when nothing is highlighted. */
interface Wire {
  mat: LineMaterial;
  width: number;
}

/** One component's fills and lines: what a break recolours and a highlight picks out. */
export interface Comp {
  fills: Fill[];
  wires: Wire[];
  /** What a skin covers. Hidden while every skin is opaque: it lies so close under the skin that its lines would show through. */
  inside?: { covers: Fill[]; objects: THREE.Object3D[] };
}

/** A bonded joint: a small dot under X-ray, a large red one from the moment it fails, and otherwise not drawn. */
export interface JointDot {
  dot: THREE.Mesh<THREE.SphereGeometry, THREE.MeshBasicMaterial>;
  radius: number;
}

export interface BuiltGlider {
  /** What callers pose. */
  root: THREE.Group;
  comps: Map<string, Comp>;
  joints: Map<string, JointDot>;
  /** The spar lines and upper-face arrows, when they belong to X-ray only. */
  marks: THREE.Object3D | null;
  cgMarker: THREE.Group | null;
}

export interface GliderOptions {
  ghost?: boolean;
  cg?: readonly number[] | null;
  glyph?: boolean;
  origin?: MeshOrigin;
}

/** The panels of a mesh without parts let the plate through. */
const PANEL_OPACITY = 0.58;
/** The scene's lights add up to more than white, which a part's own colour must not: its colour is dimmed by this much first. */
const PART_GAIN = 0.78;

/** X-ray: skins and pods fade to a faint shell; what fills a skin lets the spar in it show. Every other part stays as it is. */
const XRAY_SHELL = 0.1;
const XRAY_FILLING = 0.35;
/** A pod has no drawn edges to show where it is, so it fades less than a skin. */
const XRAY_POD = 0.3;
const XRAY: Partial<Record<PartRole, number>> = {
  shell: XRAY_SHELL,
  covering: XRAY_SHELL,
  pod: XRAY_POD,
  core: XRAY_FILLING,
  sheeting: XRAY_FILLING,
  dbox: XRAY_FILLING,
  sheet: XRAY_FILLING,
  tab: XRAY_FILLING,
};
/** A failed joint, in metres: large enough to see from the chase camera. */
const FAILED_JOINT_RADIUS = 0.025;
/** A joint picked in the parts list: larger than life, or it could not be found. */
const LIT_JOINT_RADIUS = 0.008;
/** While parts are highlighted: how much the others still cover, how strong their lines are, and how much heavier the picked ones' lines. */
const FADED_FILL = 0.12;
const FADED_WIRE = 0.3;
const LIT_WIRE = 2.4;

/** The airframe's parts as meshes. Parts of one component that look alike and fade alike share a mesh, and its lines are in one or two sets. */
function addParts(
  kit: PlateKit,
  into: THREE.Group,
  { comps, joints }: Pick<BuiltGlider, "comps" | "joints">,
  parts: readonly AirframePart[],
  outlines: Readonly<Record<string, Outline>>,
): void {
  interface Batch {
    material: string;
    layer: AirframePart["layer"];
    xray: number;
    positions: number[];
    normals: number[];
    uvs: number[];
    index: number[];
  }
  type Edges = Record<AirframePart["layer"], number[]>;
  const byComp = new Map<string, { fills: Map<string, Batch>; edges: Edges }>();
  for (const part of parts) {
    if (part.role === "joint" && part.geometry.shape === "sphere") {
      const { center, radius_m } = part.geometry;
      const dot = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 12), kit.basicMat("ink"));
      dot.position.set(...b2t(center[0]!, center[1]!, center[2]!));
      into.add(dot);
      joints.set(part.component, { dot, radius: radius_m });
      continue;
    }
    const t = partGeometry(part.geometry, outlines);
    if (!t.index.length) continue;
    let comp = byComp.get(part.component);
    if (!comp)
      byComp.set(part.component, (comp = { fills: new Map(), edges: { outside: [], inside: [] } }));
    const xray = XRAY[part.role] ?? 1;
    const key = `${part.layer}|${part.material}|${xray}`;
    let b = comp.fills.get(key);
    if (!b)
      comp.fills.set(
        key,
        (b = {
          material: part.material,
          layer: part.layer,
          xray,
          positions: [],
          normals: [],
          uvs: [],
          index: [],
        }),
      );
    const base = b.positions.length / 3;
    for (const v of t.positions) b.positions.push(v);
    for (const v of t.normals) b.normals.push(v);
    for (const v of t.uvs) b.uvs.push(v);
    for (const i of t.index) b.index.push(base + i);
    for (const v of t.edges) comp.edges[part.layer].push(v);
  }
  for (const [name, { fills, edges }] of byComp) {
    const covers: Fill[] = [];
    const objects: THREE.Object3D[] = [];
    const comp: Comp = { fills: [], wires: [] };
    for (const b of fills.values()) {
      const { token: role, opacity, pattern } = materialLook(b.material);
      const clear = opacity < 1;
      const mat = kit.lambertMat(
        role,
        {
          transparent: clear,
          opacity,
          map: pattern && kit.pattern(pattern),
          depthWrite: !clear,
          side: clear ? THREE.DoubleSide : THREE.FrontSide,
          // behind its own lines, which lie on the surface
          polygonOffset: true,
          polygonOffsetFactor: 1,
          polygonOffsetUnits: 1,
        },
        pattern ? PART_GAIN * PATTERN_GAIN : PART_GAIN,
      );
      const geo = positions(b.positions);
      geo.setAttribute("normal", new THREE.BufferAttribute(new Float32Array(b.normals), 3));
      geo.setAttribute("uv", new THREE.BufferAttribute(new Float32Array(b.uvs), 2));
      geo.setIndex(b.index);
      const mesh = new THREE.Mesh(geo, mat);
      // see-through layers are drawn from the inside out
      mesh.renderOrder = b.xray === 1 ? 0 : b.xray === XRAY_FILLING ? 1 : 2;
      into.add(mesh);
      const fill = { mat, role, opacity, xray: b.xray };
      comp.fills.push(fill);
      if (b.layer === "outside") covers.push(fill);
      else objects.push(mesh);
    }
    for (const layer of ["outside", "inside"] as const) {
      if (!edges[layer].length) continue;
      const geo = new LineSegmentsGeometry();
      geo.setPositions(edges[layer]);
      const width = layer === "outside" ? 1 : 0.6;
      const wire = kit.fatMat("ink", width);
      const lines = new LineSegments2(geo, wire);
      into.add(lines);
      comp.wires.push({ mat: wire, width });
      if (layer === "inside") objects.push(lines);
    }
    if (covers.length && objects.length) comp.inside = { covers, objects };
    comps.set(name, comp);
  }
}

/**
 * The airframe from its design spec. `root` is what callers pose; its child holds the body-frame geometry, shifted so the chosen origin
 * (the CG in flight, the bounds centre on the inspector stage) lands on root's own origin.
 */
export function buildGlider(
  kit: PlateKit,
  spec: MeshSpec | null,
  { ghost = false, cg = null, glyph = true, origin = "cg" }: GliderOptions = {},
): BuiltGlider {
  const root = new THREE.Group();
  const g = new THREE.Group();
  root.add(g);
  const comps: BuiltGlider["comps"] = new Map();
  const joints: BuiltGlider["joints"] = new Map();
  let marks: THREE.Object3D | null = null;
  let cgMarker: THREE.Group | null = null;
  const src: MeshSpec = spec || (glyph ? FALLBACK_SPEC : { booms: [], panels: [], pods: [] });
  const o = meshOrigin(spec, origin);
  const oT = b2t(o[0], o[1], o[2]);
  g.position.set(-oT[0], -oT[1], -oT[2]);
  const boomRole: Record<string, Role> = { balsa: "ink2", spruce: "ink", carbon: "ink3" };
  const ghosts = ghost ? kit.ghostMats() : null;
  const parts = !ghost && src.parts?.length ? src.parts : null;
  if (parts) addParts(kit, g, { comps, joints }, parts, src.outlines ?? {});

  // booms: a fat centre line (reads at any scale) plus a cylinder (reads when close)
  const boomPts: number[] = [];
  const boomMatsByRole: Partial<Record<Role, THREE.MeshLambertMaterial>> = {};
  for (const b of src.booms || []) {
    const a = v3(b2t(b.start[0]!, b.start[1]!, b.start[2]!));
    const c = v3(b2t(b.end[0]!, b.end[1]!, b.end[2]!));
    const dir = new THREE.Vector3().subVectors(c, a);
    const len = dir.length();
    if (len < 1e-5) continue;
    boomPts.push(a.x, a.y, a.z, c.x, c.y, c.z);
    if (ghost || parts) continue;
    const rad = Math.max(0.004, Number(b.radius || 0.007));
    const role: Role = boomRole[b.material ?? ""] || "ink2";
    const bm = boomMatsByRole[role] || (boomMatsByRole[role] = kit.lambertMat(role));
    const m = new THREE.Mesh(new THREE.CylinderGeometry(rad, rad, len, 10), bm);
    m.position.copy(a).addScaledVector(dir, 0.5);
    m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
    g.add(m);
  }
  // With parts, the inspector shows booms at their true width; in flight the line keeps them visible from far away.
  if (boomPts.length && !(parts && origin === "stage")) {
    const geo = new LineSegmentsGeometry();
    geo.setPositions(boomPts);
    g.add(new LineSegments2(geo, ghosts ? ghosts.boom : kit.fatMat("ink", 1.8)));
  }
  if (!ghost && !parts) {
    const podMat = kit.lambertMat("ink3");
    for (const pod of src.pods || []) {
      const ax = v3(b2t(pod.axis[0]!, pod.axis[1]!, pod.axis[2]!)).normalize();
      const geo = new THREE.SphereGeometry(0.5, 20, 14);
      geo.scale(
        Number(pod.max_diameter_m || 0.03),
        Number(pod.length_m || 0.2),
        Number(pod.max_diameter_m || 0.03),
      );
      const m = new THREE.Mesh(geo, podMat);
      m.position.set(...b2t(pod.centroid[0]!, pod.centroid[1]!, pod.centroid[2]!));
      m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), ax);
      g.add(m);
    }
  }

  // The inspector shows the ordered spar and local upper face of each v2 panel.
  if (!ghost && origin !== "cg") {
    const pts: number[] = [];
    const point = (v: readonly number[]) => v3(b2t(v[0]!, v[1]!, v[2]!));
    for (const p of src.panels || []) {
      if (!p.spar || !p.normal) continue;
      const [a, b] = p.spar.map(point) as [THREE.Vector3, THREE.Vector3];
      const from = a.clone().lerp(b, 0.5);
      const tip = from.clone().addScaledVector(point(p.normal), 0.035);
      const back = from.clone().lerp(tip, 0.7);
      const width = b.clone().sub(a).normalize().multiplyScalar(0.005);
      pts.push(...a.toArray(), ...b.toArray(), ...from.toArray(), ...tip.toArray());
      for (const sign of [-1, 1])
        pts.push(...tip.toArray(), ...back.clone().addScaledVector(width, sign).toArray());
    }
    if (pts.length) {
      const lines = new LineSegmentsGeometry();
      lines.setPositions(pts);
      const m = new LineSegments2(lines, kit.fatMat("ink", 1.6));
      g.add(m);
      if (parts) marks = m;
    }
    for (const xyz of parts ? [] : src.joints || []) {
      const dot = new THREE.Mesh(new THREE.SphereGeometry(0.006, 10, 8), kit.basicMat("ink"));
      dot.position.copy(point(xyz));
      g.add(dot);
    }
  }

  // panels grouped by component: one fill mesh and one outline per component
  const byComp = new Map<string, Vec3[][]>();
  for (const p of parts ? [] : src.panels || []) {
    if (!p.quad || p.quad.length < 4) continue;
    const key = p.component || `${p.surface}:${p.side}`;
    if (!byComp.has(key)) byComp.set(key, []);
    byComp.get(key)!.push(p.quad.map((q) => b2t(q[0]!, q[1]!, q[2]!)));
  }
  for (const [key, quads] of byComp) {
    const tri: number[] = [];
    const seg: number[] = [];
    for (const v of quads) {
      const [a, b, c, d] = v as [Vec3, Vec3, Vec3, Vec3];
      tri.push(...a, ...b, ...c, ...a, ...c, ...d);
      seg.push(...a, ...b, ...b, ...c, ...c, ...d, ...d, ...a);
    }
    const fg = positions(tri);
    fg.computeVertexNormals();
    const wg = new LineSegmentsGeometry();
    wg.setPositions(seg);
    const fill =
      ghosts?.fill ??
      kit.lambertMat("ink", { transparent: true, opacity: PANEL_OPACITY, side: THREE.DoubleSide });
    const wire = ghosts?.wire ?? kit.fatMat("ink", 1.4);
    g.add(new THREE.Mesh(fg, fill), new LineSegments2(wg, wire));
    if (!ghost)
      comps.set(key, {
        fills: [{ mat: fill, role: "ink", opacity: PANEL_OPACITY, xray: 1 }],
        wires: [{ mat: wire, width: wire.linewidth }],
      });
  }

  if (!ghost && cg && cg.length === 3) {
    const grp = new THREE.Group();
    const p = b2t(cg[0]!, cg[1]!, cg[2]!);
    grp.position.set(p[0], p[1], p[2]);
    const dot = new THREE.Mesh(new THREE.SphereGeometry(0.012, 16, 12), kit.basicMat("ink"));
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.034, 0.0022, 8, 40), kit.basicMat("ink"));
    ring.rotation.y = Math.PI / 2;
    const ring2 = new THREE.Mesh(
      new THREE.TorusGeometry(0.034, 0.0022, 8, 40),
      kit.basicMat("ink"),
    );
    ring2.rotation.x = Math.PI / 2;
    grp.add(dot, ring, ring2);
    g.add(grp);
    cgMarker = grp;
  }
  const built = { root, comps, joints, marks, cgMarker };
  applyLook(kit, built, { broken: new Set(), xray: false });
  return built;
}

/** Whether a break names this component. Recorded flights name surfaces both with and without their `surface:` prefix. */
export const isBroken = (component: string, broken: ReadonlySet<string>): boolean =>
  broken.has(component) ||
  broken.has(`surface:${component}`) ||
  (component.startsWith("surface:") && broken.has(component.slice("surface:".length)));

const BROKEN_OPACITY = 0.4;

export interface Look {
  /** The components that have broken or come off. */
  broken: ReadonlySet<string>;
  xray: boolean;
  /** The components picked in the parts list. */
  lit?: ReadonlySet<string> | null;
}

/** Set how much a material covers. Opaque and see-through are different shader programs. */
function setOpacity(m: THREE.Material, opacity: number): void {
  m.opacity = opacity;
  const clear = opacity < 1;
  if (m.transparent === clear) return;
  m.transparent = clear;
  m.depthWrite = !clear;
  m.needsUpdate = true;
}

/** Colour what is broken red and fade it, fade the skins under X-ray and everything but the highlighted parts, and give the rest its own look back. */
export function applyLook(
  kit: Pick<PlateKit, "setRole">,
  { comps, joints, marks }: Pick<BuiltGlider, "comps" | "joints" | "marks">,
  { broken, xray, lit = null }: Look,
): void {
  const picking = [...(lit ?? [])].some((c) => comps.has(c) || joints.has(c));
  for (const [name, { fills, wires, inside }] of comps) {
    const gone = isBroken(name, broken);
    const picked = picking && lit!.has(name);
    const faded = picking && !picked;
    for (const { mat, width } of wires) {
      kit.setRole(mat, gone ? "brk" : "ink");
      mat.linewidth = picked ? width * LIT_WIRE : width;
      setOpacity(mat, faded ? FADED_WIRE : 1);
    }
    for (const f of fills) {
      kit.setRole(f.mat, gone ? "brk" : f.role);
      setOpacity(
        f.mat,
        Math.min(f.opacity, gone ? BROKEN_OPACITY : 1, xray ? f.xray : 1, faded ? FADED_FILL : 1),
      );
    }
    if (inside) {
      const seen = inside.covers.some((f) => f.mat.opacity < 1);
      for (const o of inside.objects) o.visible = seen;
    }
  }
  for (const [name, { dot, radius }] of joints) {
    const failed = broken.has(name);
    const picked = picking && lit!.has(name);
    dot.visible = failed || picked || (xray && !picking);
    dot.scale.setScalar(failed ? FAILED_JOINT_RADIUS : picked ? LIT_JOINT_RADIUS : radius);
    kit.setRole(dot.material, failed ? "brk" : "ink");
    // a joint sits inside the members it bonds: the mark for a failed or picked one is drawn over them
    dot.material.depthTest = !(failed || picked);
    dot.renderOrder = failed || picked ? 3 : 0;
  }
  if (marks) marks.visible = xray && !picking;
}

// ---------------------------------------------------------------- ground

export function makeGrid(
  kit: PlateKit,
  x0: number,
  x1: number,
  zHalf: number,
  step: number,
  role: Role,
) {
  const pts: number[] = [];
  for (let x = Math.ceil(x0 / step) * step; x <= x1 + 1e-6; x += step)
    pts.push(x, 0, -zHalf, x, 0, zHalf);
  for (let z = -zHalf; z <= zHalf + 1e-6; z += step) pts.push(x0, 0, z, x1, 0, z);
  return new THREE.LineSegments(positions(pts), kit.lineMat(role));
}

/** Alternating ink / dark blocks, one per `unit`, with a hairline along the far edge so the dark blocks stay legible. */
export function buildRule(
  kit: PlateKit,
  x0: number,
  x1: number,
  unit: number,
  h: number,
  d: number,
  z0: number,
) {
  const n = Math.max(1, Math.round((x1 - x0) / unit));
  const box = new THREE.BoxGeometry(unit, h, d);
  const evenN = Math.ceil(n / 2);
  const oddN = Math.floor(n / 2);
  const a = new THREE.InstancedMesh(box, kit.basicMat("ink"), evenN);
  const b = new THREE.InstancedMesh(box, kit.basicMat("line"), Math.max(oddN, 1));
  const m = new THREE.Matrix4();
  let ia = 0;
  let ib = 0;
  for (let i = 0; i < n; i++) {
    m.makeTranslation(x0 + (i + 0.5) * unit, h / 2, z0 + d / 2);
    if (i % 2 === 0) a.setMatrixAt(ia++, m);
    else b.setMatrixAt(ib++, m);
  }
  a.count = ia;
  b.count = ib;
  a.instanceMatrix.needsUpdate = true;
  b.instanceMatrix.needsUpdate = true;
  const g = new THREE.Group();
  g.add(a, b);
  g.add(
    new THREE.LineSegments(
      positions([x0, h, z0, x1, h, z0, x0, 0, z0 + d, x1, 0, z0 + d]),
      kit.lineMat("ink3"),
    ),
  );
  return g;
}

/** Home: a quiet field, not a rule. A 1 px ground line and a short tick every 5 m. */
export function buildHomeGround(kit: PlateKit, x0: number, x1: number) {
  const tick = 0.22;
  const g = new THREE.Group();
  const ground = [x0, 0, 0, x1, 0, 0];
  const ticks: number[] = [];
  for (let x = Math.ceil(x0 / 5) * 5; x <= x1 + 1e-6; x += 5) ticks.push(x, 0, 0, x, -tick, 0);
  g.add(new THREE.LineSegments(positions(ground.concat(ticks)), kit.lineMat("ink3")));
  return g;
}

/** The altitude scale: a thin axis at the left end of the ground with a tick every 2 m. Returns the object and the label heights. */
export function buildAltScale(kit: PlateKit, xMin: number, top: number) {
  const pts: number[] = [];
  const ys: number[] = [];
  for (let y = 2; y <= top; y += 2) {
    pts.push(xMin, y, 0, xMin + 0.3, y, 0);
    ys.push(y);
  }
  pts.push(xMin, 0, 0, xMin, top, 0); // thin axis line the ticks hang off
  return { obj: new THREE.LineSegments(positions(pts), kit.lineMat("ink3")), ys };
}

/** Home: the reference is one dashed vertical, the line to beat. */
export function buildHomeReference(kit: PlateKit, ref: number, top: number) {
  const lg = new LineGeometry();
  lg.setPositions([ref, 0, 0, ref, top, 0]);
  const mat = kit.fatMat("ink3", 1.2, {
    dashed: true,
    dashSize: 0.1,
    gapSize: 0.14,
    transparent: true,
    depthTest: false,
    depthWrite: false,
  });
  const line = new Line2(lg, mat);
  line.computeLineDistances();
  line.renderOrder = 1;
  return { line, mat };
}

/** Run page: the reference plane, a dashed outline and a faint pane. */
export function buildReferencePlane(kit: PlateKit, ref: number, H: number) {
  const zH = 2.5;
  const g = new THREE.Group();
  const lg = new LineGeometry();
  lg.setPositions([ref, 0, -zH, ref, 0, zH, ref, H, zH, ref, H, -zH, ref, 0, -zH]);
  const line = new Line2(lg, kit.fatMat("ink3", 1, { dashed: true, dashSize: 0.3, gapSize: 0.3 }));
  line.computeLineDistances();
  g.add(line);
  const plane = new THREE.Mesh(
    new THREE.PlaneGeometry(zH * 2, H),
    kit.basicMat("ink3", {
      transparent: true,
      opacity: 0.07,
      side: THREE.DoubleSide,
      depthWrite: false,
    }),
  );
  plane.rotation.y = Math.PI / 2;
  plane.position.set(ref, H / 2, 0);
  g.add(plane);
  return { group: g, plane };
}

/** The model inspector's floor (a 2.4 m grid) and a 10 cm scale bar along its front edge. */
export function buildStage(kit: PlateKit) {
  const g = new THREE.Group();
  const pts: number[] = [];
  const half = 1.2;
  const y = -0.35;
  const step = 0.1;
  for (let v = -half; v <= half + 1e-6; v += step)
    pts.push(v, y, -half, v, y, half, -half, y, v, half, y, v);
  g.add(new THREE.LineSegments(positions(pts), kit.lineMat("line")));
  const bar = buildRule(kit, -0.5, 0.5, 0.1, 0.012, 0.03, 0.5);
  bar.position.y = -0.35;
  g.add(bar);
  return g;
}

// ---------------------------------------------------------------- trails, ribbons, wind

/** A fat line through `pos` (x, y, z triples). */
export function fatLine(
  kit: PlateKit,
  pos: number[],
  role: Role,
  width: number,
  opts: Record<string, unknown> = {},
) {
  const lg = new LineGeometry();
  lg.setPositions(pos);
  const line = new Line2(lg, kit.fatMat(role, width, opts));
  if (opts.dashed) line.computeLineDistances();
  return line;
}

export interface Ribbons {
  full3: Line2;
  done3: Line2;
  shadow: Line2;
  fullFlat: Line2;
  doneFlat: Line2;
  n: number;
  group: THREE.Group;
}

/** The replay's path: a 3D ribbon with its shadow, and a flat one for the long exposure; `done` grows with playback. */
export function buildRibbons(kit: PlateKit, frames: readonly PlateFrame[]): Ribbons {
  const p3: number[] = [];
  const pf: number[] = [];
  const ps: number[] = [];
  for (const f of frames) {
    const a = p2t(f.x, f.y, f.z);
    p3.push(a[0], a[1], a[2]);
    pf.push(f.x, Math.max(0, f.z), 0);
    ps.push(f.x, 0.01, a[2]);
  }
  const group = new THREE.Group();
  const mk = (pos: number[], role: Role, w: number, extra: Record<string, unknown> = {}) => {
    const l = fatLine(kit, pos, role, w, extra);
    group.add(l);
    return l;
  };
  const r = {
    full3: mk(p3, "old", 1.2),
    done3: mk(p3, "ink", 2.2),
    shadow: mk(ps, "strong", 1, { dashed: true, dashSize: 0.3, gapSize: 0.3 }),
    fullFlat: mk(pf, "old", 1.2),
    doneFlat: mk(pf, "ink", 2.4),
    n: frames.length,
    group,
  };
  r.done3.renderOrder = 2;
  r.doneFlat.renderOrder = 2;
  return r;
}

/** Show the first `i` segments of the done ribbons. */
export function setRibbonProgress(r: Ribbons, i: number): void {
  const k = Math.max(0, Math.min(r.n - 1, i));
  (r.done3.geometry as LineGeometry & { instanceCount: number }).instanceCount = k;
  (r.doneFlat.geometry as LineGeometry & { instanceCount: number }).instanceCount = k;
}

export function makeWindArrows(count = 5): THREE.ArrowHelper[] {
  const out: THREE.ArrowHelper[] = [];
  for (let i = 0; i < count; i++) {
    const a = new THREE.ArrowHelper(
      new THREE.Vector3(1, 0, 0),
      new THREE.Vector3(),
      1,
      0xffffff,
      0.2,
      0.12,
    );
    a.visible = false;
    out.push(a);
  }
  return out;
}

/** Point the arrows at frame `i`'s wind probes (x y z then dx dy dz, Earth frame); hidden when off, absent or calm. */
export function poseWindArrows(
  arrows: readonly THREE.ArrowHelper[],
  probes: readonly (readonly number[] | undefined)[] | undefined,
  show: boolean,
): void {
  const on = show && !!probes && probes.length > 0;
  for (let k = 0; k < arrows.length; k++) {
    const a = arrows[k]!;
    const pr = on ? probes![k] : null;
    if (!pr) {
      a.visible = false;
      continue;
    }
    const orig = v3(p2t(pr[0]!, pr[1]!, pr[2]!));
    const dir = v3(p2t(pr[3]!, pr[4]!, pr[5]!));
    const mag = dir.length();
    if (mag < 0.08) {
      a.visible = false;
      continue;
    }
    const len = Math.min(2.6, 0.35 + mag * 0.32);
    a.position.copy(orig);
    a.setDirection(dir.normalize());
    a.setLength(len, Math.min(0.45, len * 0.28), 0.14);
    a.visible = true;
  }
}
