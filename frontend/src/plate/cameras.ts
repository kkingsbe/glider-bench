// Where each camera goes: the long exposure's fit distance and target, the home plate's fixed side-on frame, and the replay cameras. Pure.

import type { Geo } from "./trailData";
import type { Orbit } from "./orbit";
import { orbitPosition } from "./orbit";
import type { CameraName, Vec3 } from "./types";

export const MODEL_FOV = 40;
export const HOME_FOV = 26;
/** px: the page's HUD box at the stage's top-left in detail mode. */
export const HUD_INSET = 230;
/** Degrees of camera elevation on the home plate. */
export const HOME_EL = 7;

const rad = (deg: number) => (deg * Math.PI) / 180;

/** The HUD's width the exposure view keeps clear: none when the stage is narrower than 720 px. */
export const exposureInset = (width: number): number => (width >= 720 ? HUD_INSET : 0);

/** Camera distance at which the long exposure fits the whole ground and the tallest flight. */
export function fitDistance(
  geo: Geo,
  fovDeg: number,
  aspect: number,
  width: number,
  inset = 0,
): number {
  const w = geo.xMax - geo.xMin + 3;
  const vf = rad(fovDeg);
  const a = aspect * Math.max(0.3, (width - inset) / width);
  const dW = w / 2 / (Math.tan(vf / 2) * a);
  const dH = (geo.maxAlt * 1.3 + 1.5) / 0.7 / 2 / Math.tan(vf / 2);
  return Math.max(dW, dH) * 1.03;
}

/** The long exposure looks at the middle of the ground, shifted so the trails sit clear of the HUD box. */
export function exposureTarget(
  geo: Geo,
  o: Orbit,
  fovDeg: number,
  aspect: number,
  width: number,
  inset: number,
): Vec3 {
  const visH = 2 * o.dist * Math.tan(rad(fovDeg) / 2);
  const shift = (inset / 2 / width) * visH * aspect;
  return [
    (geo.xMin + geo.xMax) / 2 - shift + o.pan[0],
    Math.max(1.6, visH * 0.3) + o.pan[1],
    o.pan[2],
  ];
}

export interface HomeFrame {
  position: Vec3;
  look: Vec3;
  /** px per metre. */
  px: number;
}

/**
 * The home plate's fixed side-on frame that fills the plate: 0 m near the left edge (room for the altitude numerals), the last metre near the right edge,
 * the ground line high enough to leave the landing labels below it, and the tallest flight (plus the reference label) under the top edge.
 * Whichever of width and height binds sets the scale.
 */
export function homeFrame(geo: Geo, W: number, H: number): HomeFrame {
  const reserve = H < 260 ? 62 : 74; // px under the ground line: tick numerals, landing labels
  const groundY0 = Math.min(H * 0.84, H - reserve);
  const mL = 44;
  const mR = 22;
  const topPad = 46;
  const xr = Math.max(1, geo.xMax - geo.xMin);
  const pxW = (W - mL - mR) / xr;
  const pxH = Math.max(1, groundY0 - topPad) / Math.max(4, geo.maxAlt);
  const px = Math.max(1, Math.min(pxW, pxH));
  // a tall plate (width binds): lift the ground so the spare height is not all above the flights
  const groundY =
    groundY0 - Math.max(0, groundY0 - topPad - Math.max(4, geo.maxAlt) * px - 30) * 0.5;
  const left0 = mL + Math.max(0, (W - mL - mR - xr * px) / 2); // centre the field when height binds
  const dist = H / px / 2 / Math.tan(rad(HOME_FOV) / 2);
  const cx = geo.xMin + (W / 2 - left0) / px;
  const cy = (groundY - H / 2) / px;
  const el = rad(HOME_EL);
  return {
    position: [cx, cy + Math.sin(el) * dist, Math.cos(el) * dist],
    look: [cx, cy, 0],
    px,
  };
}

/** The home reference line's dash: 2 px on, 3 px off, in metres. */
export const homeDash = (px: number): { dashSize: number; gapSize: number } => ({
  dashSize: 2 / px,
  gapSize: 3 / px,
});

/** The camera and look-at position of a replay camera that has no easing (Side, Top, Orbit). Chase is `chaseTarget`. */
export function replayCamera(
  name: Exclude<CameraName, "chase">,
  pos: Vec3,
  o: Orbit,
): { position: Vec3; look: Vec3 } {
  if (name === "side")
    return { position: [pos[0], Math.max(2.0, pos[1] + 1.0), pos[2] + 10.5], look: pos };
  if (name === "top") return { position: [pos[0], pos[1] + 18, pos[2] + 0.1], look: pos };
  const look: Vec3 = [pos[0] + o.pan[0], pos[1] + o.pan[1], pos[2] + o.pan[2]];
  const r = Math.max(3, o.dist);
  const p = orbitPosition({ ...o, dist: r }, look);
  return { position: [p[0], Math.max(0.5, p[1]), p[2]], look };
}

/** Chase: behind and above, a step toward it each frame. */
export const chaseTarget = (pos: Vec3): Vec3 => [pos[0] - 3.6, pos[1] + 1.5, pos[2] + 2.8];

/** The fraction of the way to the chase target to move in `dt` seconds (all of it right after a view change). */
export const chaseStep = (dt: number, snap: boolean): number =>
  snap ? 1 : 1 - Math.pow(1 - 0.14, Math.min(dt, 0.1) * 60);

/** Model view: the inspector looks at a point just aft of the stage's origin, panned. */
export const modelTarget = (o: Orbit): Vec3 => [-0.1 + o.pan[0], o.pan[1], o.pan[2]];
