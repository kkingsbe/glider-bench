// The camera, once per drawn frame: lay it out (the home plate's fixed frame, the long exposure's fit) and ease it toward its target.
// Plain three.js and controller state; nothing here goes through React.

import type { PerspectiveCamera } from "three";
import {
  chaseStep,
  chaseTarget,
  exposureInset,
  exposureTarget,
  fitDistance,
  homeDash,
  homeFrame,
  modelTarget,
  replayCamera,
} from "./cameras";
import type { PlateController } from "./controller";
import { p2t } from "./frames";
import type { PlateKit } from "./kit";
import { orbitPosition } from "./orbit";

/** Fix what depends on the stage's size and the scene's extent: the home camera, the long exposure's fit distance. */
export function layoutCamera(
  ctl: PlateController,
  kit: PlateKit,
  camera: PerspectiveCamera,
  size: { w: number; h: number },
): void {
  if (!ctl.detail) {
    const hf = homeFrame(ctl.geo, size.w, size.h);
    camera.position.set(...hf.position);
    camera.lookAt(...hf.look);
    camera.updateMatrixWorld();
    if (kit.homeRefMat) Object.assign(kit.homeRefMat, homeDash(hf.px));
    return;
  }
  if (ctl.S.view === "exposure" && ctl.orbit.exposure.fit) {
    ctl.orbit.exposure.dist = fitDistance(
      ctl.geo,
      camera.fov,
      camera.aspect,
      size.w,
      exposureInset(size.w),
    );
  }
}

/** Move the camera for this frame. Returns true while it is still easing toward its target. */
export function stepCamera(
  ctl: PlateController,
  camera: PerspectiveCamera,
  dt: number,
  size: { w: number; h: number },
): boolean {
  if (!ctl.detail) return false;
  const S = ctl.S;
  const snap = ctl.camSnap;
  ctl.camSnap = false;
  let busy = false;
  if (S.view === "model") {
    if (S.autoRotate && !S.dragging) {
      ctl.orbit.model.yaw += dt * 0.42;
      busy = true;
    }
    const target = modelTarget(ctl.orbit.model);
    const p = orbitPosition(ctl.orbit.model, target);
    camera.position.set(p[0], p[1] + 0.08, p[2]);
    camera.lookAt(...target);
    return busy;
  }
  if (S.view === "exposure") {
    const target = exposureTarget(
      ctl.geo,
      ctl.orbit.exposure,
      camera.fov,
      camera.aspect,
      size.w,
      exposureInset(size.w),
    );
    camera.position.set(...orbitPosition(ctl.orbit.exposure, target));
    camera.lookAt(...target);
    return false;
  }
  const f = ctl.currentFrame();
  if (!f) return false;
  const pos = p2t(f.x, f.y, f.z);
  if (S.camera === "chase") {
    const want = chaseTarget(pos);
    const k = chaseStep(dt, snap);
    camera.position.x += (want[0] - camera.position.x) * k;
    camera.position.y += (want[1] - camera.position.y) * k;
    camera.position.z += (want[2] - camera.position.z) * k;
    const d2 =
      (camera.position.x - want[0]) ** 2 +
      (camera.position.y - want[1]) ** 2 +
      (camera.position.z - want[2]) ** 2;
    if (d2 > 1e-4) busy = true;
    camera.lookAt(...pos);
    return busy;
  }
  const c = replayCamera(S.camera, pos, ctl.orbit.orbit);
  camera.position.set(...c.position);
  camera.lookAt(...c.look);
  return false;
}
