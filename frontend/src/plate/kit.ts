// The per-view toolbox for three.js objects: the palette, and every material that follows it (by colour role) or the canvas size (fat lines).
// Components create materials here, so a theme change or a resize reaches them all, and dispose them here.

import * as THREE from "three";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { isLightPlate, readPalette, type Palette, type Role } from "./palette";

type RoleMaterial = THREE.Material & { color: THREE.Color };

export class PlateKit {
  pal: Palette;
  /** The home reference line: its dash follows the frame's scale. */
  homeRefMat: LineMaterial | null = null;
  /** Light plate, dark ink. */
  light = false;
  readonly size = { w: 1, h: 1 };
  private readonly roleMats = new Set<RoleMaterial>();
  private readonly fatMats = new Set<LineMaterial>();
  private readonly arrowSets = new Set<THREE.ArrowHelper[]>();
  private ghost: {
    fill: THREE.MeshLambertMaterial;
    wire: LineMaterial;
    boom: LineMaterial;
  } | null = null;
  private readonly listeners = new Set<() => void>();
  /** Counts palette changes: scene parts that style from it re-run when it moves. */
  paletteVersion = 0;

  constructor() {
    this.pal = readPalette(getComputedStyle(document.documentElement));
    this.light = this.isLight();
  }

  private isLight(): boolean {
    const c = new THREE.Color(this.pal.plate);
    return isLightPlate(c.r, c.g, c.b);
  }

  subscribe = (l: () => void): (() => void) => {
    this.listeners.add(l);
    return () => void this.listeners.delete(l);
  };
  getVersion = (): number => this.paletteVersion;

  /** Read the palette again (the theme changed) and recolour everything. */
  refreshPalette(): void {
    this.pal = readPalette(getComputedStyle(document.documentElement));
    this.light = this.isLight();
    this.applyPalette();
    this.paletteVersion++;
    this.listeners.forEach((l) => l());
  }

  applyPalette(): void {
    for (const m of this.roleMats) {
      const r = m.userData.role as Role | undefined;
      if (r && this.pal[r]) this.tint(m, r);
    }
    for (const set of this.arrowSets)
      for (const a of set) a.setColor(new THREE.Color(this.pal.ink2));
  }

  /** Give a material its colour role: it takes the palette's colour now and after every theme change. */
  reg<T extends RoleMaterial>(m: T, role: Role): T {
    this.roleMats.add(m);
    this.setRole(m, role);
    return m;
  }
  setRole(m: RoleMaterial, role: Role): void {
    m.userData.role = role;
    this.tint(m, role);
  }
  private tint(m: RoleMaterial, role: Role): void {
    m.color.set(this.pal[role]).multiplyScalar((m.userData.gain as number | undefined) ?? 1);
  }
  basicMat = (role: Role, opts: THREE.MeshBasicMaterialParameters = {}) =>
    this.reg(new THREE.MeshBasicMaterial(opts), role);
  /** `gain` scales the colour before it is lit. */
  lambertMat = (role: Role, opts: THREE.MeshLambertMaterialParameters = {}, gain = 1) => {
    const m = new THREE.MeshLambertMaterial(opts);
    m.userData.gain = gain;
    return this.reg(m, role);
  };
  lineMat = (role: Role, opts: THREE.LineBasicMaterialParameters = {}) =>
    this.reg(new THREE.LineBasicMaterial(opts), role);
  fatMat(role: Role, linewidth: number, opts: Record<string, unknown> = {}): LineMaterial {
    const m = new LineMaterial({ linewidth, worldUnits: false, ...opts });
    m.resolution.set(this.size.w, this.size.h);
    this.fatMats.add(m);
    return this.reg(m, role);
  }

  /** The materials every strobe shares. They live as long as the kit. */
  ghostMats() {
    if (!this.ghost) {
      this.ghost = {
        fill: this.lambertMat("ink", { transparent: true, opacity: 0.5, side: THREE.DoubleSide }),
        wire: this.fatMat("ink", 1.4),
        boom: this.fatMat("ink", 1.8),
      };
      for (const m of Object.values(this.ghost)) m.userData.shared = true;
    }
    return this.ghost;
  }

  /** Wind arrows follow the ink-2 role. */
  trackArrows(set: THREE.ArrowHelper[]): () => void {
    this.arrowSets.add(set);
    for (const a of set) a.setColor(new THREE.Color(this.pal.ink2));
    return () => void this.arrowSets.delete(set);
  }

  setResolution(w: number, h: number): void {
    this.size.w = w;
    this.size.h = h;
    for (const m of this.fatMats) m.resolution.set(w, h);
  }

  /** Free the geometries and materials under `obj` (the shared strobe materials stay). */
  disposeTree(obj: THREE.Object3D): void {
    obj.traverse((o) => {
      const any = o as THREE.Object3D & {
        geometry?: THREE.BufferGeometry;
        material?: THREE.Material | THREE.Material[];
      };
      any.geometry?.dispose();
      const ms = any.material ? (Array.isArray(any.material) ? any.material : [any.material]) : [];
      for (const m of ms) {
        if (m.userData.shared) continue;
        this.roleMats.delete(m as RoleMaterial);
        this.fatMats.delete(m as LineMaterial);
        m.dispose();
      }
      if ((o as THREE.InstancedMesh).isInstancedMesh) (o as THREE.InstancedMesh).dispose();
      const arrow = o as THREE.ArrowHelper;
      if (arrow.type === "ArrowHelper") arrow.dispose();
    });
  }

  /** Everything the kit still holds, at the end of the view's life. */
  dispose(): void {
    for (const m of [...this.roleMats]) m.dispose();
    this.roleMats.clear();
    this.fatMats.clear();
    this.arrowSets.clear();
    this.ghost = null;
    this.listeners.clear();
  }
}
