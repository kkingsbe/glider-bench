// Coordinate frames. Body is FRD (+x forward, +y right, +z down), Earth is Z-up (+x downrange, +y left, +z up), three.js is Y-up.
// The replay quaternion (qw, qx, qy, qz) is FLU to Earth Z-up and is applied as quaternion.set(qx, qz, -qy, qw).

import type { MeshSpec, Vec3 } from "./types";

/** FRD body point to three (x forward, y up, z right). */
export const b2t = (x: number, y: number, z: number): Vec3 => [x, -z, y];
/** Earth Z-up point to three. */
export const p2t = (x: number, y: number, z: number): Vec3 => [x, z, -y];
/** The replay quaternion as three's (x, y, z, w). */
export const replayQuat = (f: {
  qx: number;
  qy: number;
  qz: number;
  qw: number;
}): [number, number, number, number] => [f.qx, f.qz, -f.qy, f.qw];

/** Gliders in the strobe and the long-exposure view are drawn larger than life so they read at 15 px/m. */
export const GHOST_SCALE = 1.7;

/** FRD body point the inspector camera looks at. */
export const STAGE_CENTRE: Vec3 = [-0.1, 0, -0.05];

/** The middle of the airframe's bounds in the body frame, or null when it has no points. */
export function meshBoundsCentre(spec: MeshSpec | null | undefined): Vec3 | null {
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  const eat = (p: readonly number[] | undefined) => {
    if (!p || p.length < 3) return;
    for (let k = 0; k < 3; k++) {
      const v = Number(p[k]);
      if (Number.isFinite(v)) {
        lo[k] = Math.min(lo[k]!, v);
        hi[k] = Math.max(hi[k]!, v);
      }
    }
  };
  for (const b of spec?.booms ?? []) {
    eat(b.start);
    eat(b.end);
  }
  for (const p of spec?.panels ?? []) for (const q of p.quad ?? []) eat(q);
  for (const pod of spec?.pods ?? []) eat(pod.centroid);
  if (!lo.every(Number.isFinite) || !hi.every(Number.isFinite)) return null;
  return [(lo[0]! + hi[0]!) / 2, (lo[1]! + hi[1]!) / 2, (lo[2]! + hi[2]!) / 2];
}

export type MeshOrigin = "cg" | "stage";

/**
 * Where the airframe's body-frame points are drawn from. Telemetry is the centre of gravity's path, so in flight the mesh hangs from its CG.
 * A design may sit anywhere in its own body frame (a boom at z = 1.8 m is legal), so the model inspector centres the airframe's bounds on the stage instead.
 */
export function meshOrigin(spec: MeshSpec | null | undefined, mode: MeshOrigin): Vec3 {
  if (!spec) return [0, 0, 0];
  if (mode === "stage") {
    const c = meshBoundsCentre(spec);
    return c ? [c[0] - STAGE_CENTRE[0], c[1] - STAGE_CENTRE[1], c[2] - STAGE_CENTRE[2]] : [0, 0, 0];
  }
  const cg = spec.cg_m;
  return Array.isArray(cg) && cg.length === 3 && cg.every(Number.isFinite)
    ? [cg[0]!, cg[1]!, cg[2]!]
    : [0, 0, 0];
}

let unique = 0;
/** A string that changes when the airframe does. */
export function meshSignature(spec: unknown): string {
  if (!spec) return "none";
  try {
    return JSON.stringify(spec);
  } catch {
    return `unserialisable-${++unique}`;
  }
}

/** The stand-in drawn in flight views when a flight has no airframe of its own. */
export const FALLBACK_SPEC: MeshSpec = {
  name: "glyph",
  booms: [
    { name: "fuselage", start: [0.4, 0, 0], end: [-0.65, 0, 0], radius: 0.006, material: "balsa" },
  ],
  pods: [],
  panels: [
    {
      component: "surface:main_wing:right",
      quad: [
        [0.02, 0, 0],
        [-0.12, 0, 0],
        [-0.1, 0.45, 0],
        [0.005, 0.45, 0],
      ],
    },
    {
      component: "surface:main_wing:left",
      quad: [
        [0.02, 0, 0],
        [-0.12, 0, 0],
        [-0.1, -0.45, 0],
        [0.005, -0.45, 0],
      ],
    },
    {
      component: "surface:tail:right",
      quad: [
        [-0.55, 0, 0],
        [-0.65, 0, 0],
        [-0.65, 0.16, 0],
        [-0.6, 0.16, 0],
      ],
    },
    {
      component: "surface:tail:left",
      quad: [
        [-0.55, 0, 0],
        [-0.65, 0, 0],
        [-0.65, -0.16, 0],
        [-0.6, -0.16, 0],
      ],
    },
  ],
};
