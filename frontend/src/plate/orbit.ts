// Orbit cameras: the state of each, where it puts the camera, and what a drag, a wheel turn or a key does to it. Pure.

import type { PlateView } from "../run/types";
import type { Vec3 } from "./types";

export interface Orbit {
  yaw: number;
  pitch: number;
  dist: number;
  /** Long exposure: the distance follows the fit until the reader zooms. */
  fit?: boolean;
  pan: [number, number, number];
}

export type OrbitName = "model" | "orbit" | "exposure";

export const MODEL_HOME = { yaw: 0.65, pitch: 0.36, dist: 2.0 };
export const ORBIT_HOME = { yaw: 0.65, pitch: 0.36, dist: 5.5 };
export const EXPOSURE_HOME = { yaw: Math.PI / 2 + 0.1, pitch: 0.24 };

export const PITCH_MIN = -0.2;
export const PITCH_MAX = 1.45;

export function newOrbits(): Record<OrbitName, Orbit> {
  return {
    model: { ...MODEL_HOME, pan: [0, 0, 0] },
    orbit: { ...ORBIT_HOME, pan: [0, 0, 0] },
    exposure: { ...EXPOSURE_HOME, dist: 40, fit: true, pan: [0, 0, 0] },
  };
}

/** Reset the orbit the current view uses to its home pose, and clear every pan. */
export function resetOrbits(orbits: Record<OrbitName, Orbit>, view: PlateView): void {
  if (view === "model") Object.assign(orbits.model, MODEL_HOME);
  else if (view === "exposure") Object.assign(orbits.exposure, { ...EXPOSURE_HOME, fit: true });
  else Object.assign(orbits.orbit, ORBIT_HOME);
  for (const o of Object.values(orbits)) o.pan = [0, 0, 0];
}

/** The camera position on a sphere of radius `o.dist` around `target`. */
export function orbitPosition(o: Orbit, target: Vec3): Vec3 {
  return [
    target[0] + o.dist * Math.cos(o.pitch) * Math.cos(o.yaw),
    target[1] + o.dist * Math.sin(o.pitch),
    target[2] + o.dist * Math.cos(o.pitch) * Math.sin(o.yaw),
  ];
}

/** Zoom range in metres of camera distance. The model inspector goes close enough for an airfoil to fill the view. */
export const distRange = (view: PlateView): [number, number] =>
  view === "exposure" ? [0.6, 120] : view === "replay" ? [3, 40] : [0.15, 40];

/**
 * Same feel as three's OrbitControls (what the old viewer used): grab the scene and turn it with the pointer, one full turn per viewport height.
 * yaw runs opposite to OrbitControls' theta (x = cos yaw, z = sin yaw), hence += here where OrbitControls subtracts.
 */
export function dragOrbit(o: Orbit, dx: number, dy: number, viewH: number): void {
  const k = (2 * Math.PI) / Math.max(1, viewH);
  o.yaw += dx * k;
  o.pitch = Math.max(PITCH_MIN, Math.min(PITCH_MAX, o.pitch + dy * k));
}

/** Screen-space pan, scaled so the scene follows the pointer at the orbit distance. `right` and `up` are the camera's axes. */
export function panOrbit(
  o: Orbit,
  dx: number,
  dy: number,
  right: Vec3,
  up: Vec3,
  fovDeg: number,
  viewH: number,
): void {
  const k = (2 * o.dist * Math.tan((fovDeg * Math.PI) / 360)) / Math.max(1, viewH);
  for (let i = 0; i < 3; i++) o.pan[i] = o.pan[i]! + right[i]! * -dx * k + up[i]! * dy * k;
}

/** Wheel zoom: 12 % per notch, clamped to the view's range. Ends the long exposure's auto-fit. */
export function wheelOrbit(o: Orbit, deltaY: number, view: PlateView): void {
  const [lo, hi] = distRange(view);
  o.dist = Math.max(lo, Math.min(hi, o.dist * (1 + Math.sign(deltaY) * 0.12)));
  if (o.fit) o.fit = false;
}

/** Arrow keys orbit, + and - zoom. Returns false for any other key (nothing changed). */
export function keyOrbit(o: Orbit, key: string, view: PlateView): boolean {
  const [lo, hi] = distRange(view);
  if (key === "ArrowLeft")
    o.yaw -= 0.08; // as if dragging the scene left
  else if (key === "ArrowRight") o.yaw += 0.08;
  else if (key === "ArrowUp") o.pitch = Math.min(PITCH_MAX, o.pitch + 0.06);
  else if (key === "ArrowDown") o.pitch = Math.max(PITCH_MIN, o.pitch - 0.06);
  else if (key === "+" || key === "=") o.dist = Math.max(lo, o.dist * 0.88);
  else if (key === "-") o.dist = Math.min(hi, o.dist * 1.12);
  else return false;
  if (o.fit) o.fit = false;
  return true;
}

/** Replay in Chase/Side/Top: start orbiting from exactly where the camera is now, so the drag has no jump. */
export function seedOrbit(o: Orbit, camera: Vec3, look: Vec3): void {
  const d = [camera[0] - look[0], camera[1] - look[1], camera[2] - look[2]] as const;
  const r = Math.max(1e-3, Math.hypot(d[0], d[1], d[2]));
  o.yaw = Math.atan2(d[2], d[0]);
  o.pitch = Math.max(
    PITCH_MIN,
    Math.min(PITCH_MAX, Math.asin(Math.max(-1, Math.min(1, d[1] / r)))),
  );
  o.dist = Math.max(3, Math.min(40, r));
  o.pan = [0, 0, 0];
}
