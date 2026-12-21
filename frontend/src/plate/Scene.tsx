// The scene inside the canvas: lights, the parts, the frame driver and the pointer and key handling.

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect } from "react";
import * as THREE from "three";
import { Glider } from "./Glider";
import { Ground, Stage } from "./Ground";
import { Ribbon, Wind } from "./Replay";
import { Strobes } from "./Strobes";
import { Trails } from "./Trails";
import { useEnv, usePalette, useTopic } from "./env";
import { labelGroups } from "./labels";
import { layoutCamera, stepCamera } from "./rig";
import { visibility } from "./visibility";

/** Once per drawn frame: playback, camera, labels. Asks for another frame only while something moves. */
function Driver() {
  const { ctl, kit, labels } = useEnv();
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const size = useThree((s) => s.size);
  const gl = useThree((s) => s.gl);
  const invalidate = useThree((s) => s.invalidate);
  const palette = usePalette(kit);

  useEffect(() => {
    ctl.bindInvalidate(() => invalidate());
    return () => {
      ctl.bindInvalidate(() => {});
    };
  }, [ctl, invalidate]);

  // the stage changed size: fat lines and labels measure again, the camera re-lays out
  useEffect(() => {
    kit.setResolution(size.width, size.height);
    labels.resetSizes();
    ctl.snapCamera();
    invalidate();
  }, [size.width, size.height, kit, labels, ctl, invalidate]);

  // the plate's colour is the canvas's clear colour; it follows the theme
  useEffect(() => {
    gl.setClearColor(new THREE.Color(kit.pal.plate), 1);
    invalidate();
  }, [palette, gl, kit, invalidate]);

  useFrame((_, delta) => {
    const dt = ctl.lastBusy ? Math.min(0.1, delta) : 0;
    const dims = { w: size.width, h: size.height };
    let busy = ctl.step(dt);
    layoutCamera(ctl, kit, camera, dims);
    if (stepCamera(ctl, camera, dt, dims)) busy = true;
    camera.updateMatrixWorld();
    labels.update(camera, dims, labelGroups(ctl.S.view, ctl.detail));
    ctl.endFrame(busy);
    if (busy) invalidate();
  });
  return null;
}

/** Drag to orbit, right-drag or shift-drag to pan, wheel to zoom, arrows and +/- on the focused canvas. Run page only. */
function Interaction() {
  const { ctl, kit } = useEnv();
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const canvas = useThree((s) => s.gl.domElement);
  useEffect(() => {
    if (!ctl.detail) return;
    let lx = 0;
    let ly = 0;
    const right = new THREE.Vector3();
    const up = new THREE.Vector3();
    const onDown = (e: PointerEvent) => {
      lx = e.clientX;
      ly = e.clientY;
      canvas.classList.add("grabbing");
      ctl.pointerDown(e.button, e.shiftKey, [
        camera.position.x,
        camera.position.y,
        camera.position.z,
      ]);
      try {
        canvas.setPointerCapture(e.pointerId);
      } catch {
        /* not capturable */
      }
    };
    const onMove = (e: PointerEvent) => {
      if (!ctl.S.dragging) return;
      const dx = e.clientX - lx;
      const dy = e.clientY - ly;
      lx = e.clientX;
      ly = e.clientY;
      camera.updateMatrixWorld();
      right.setFromMatrixColumn(camera.matrixWorld, 0);
      up.setFromMatrixColumn(camera.matrixWorld, 1);
      ctl.pointerMove(
        dx,
        dy,
        kit.size.h,
        [right.x, right.y, right.z],
        [up.x, up.y, up.z],
        camera.fov,
      );
    };
    const onUp = () => {
      ctl.pointerUp();
      canvas.classList.remove("grabbing");
    };
    const onContext = (e: Event) => e.preventDefault();
    const onWheel = (e: WheelEvent) => {
      if (ctl.wheel(e.deltaY)) e.preventDefault();
    };
    const onKey = (e: KeyboardEvent) => {
      if (ctl.key(e.key)) e.preventDefault();
    };
    canvas.addEventListener("pointerdown", onDown);
    canvas.addEventListener("pointermove", onMove);
    canvas.addEventListener("pointerup", onUp);
    canvas.addEventListener("pointercancel", onUp);
    canvas.addEventListener("contextmenu", onContext);
    canvas.addEventListener("wheel", onWheel, { passive: false });
    canvas.addEventListener("keydown", onKey);
    return () => {
      canvas.removeEventListener("pointerdown", onDown);
      canvas.removeEventListener("pointermove", onMove);
      canvas.removeEventListener("pointerup", onUp);
      canvas.removeEventListener("pointercancel", onUp);
      canvas.removeEventListener("contextmenu", onContext);
      canvas.removeEventListener("wheel", onWheel);
      canvas.removeEventListener("keydown", onKey);
      canvas.classList.remove("grabbing");
    };
  }, [ctl, kit, camera, canvas]);
  return null;
}

export function Scene() {
  const { ctl, kit, labels } = useEnv();
  // the scene's own teardown (the canvas frees the renderer): the kit's registries and the label elements
  useEffect(
    () => () => {
      labels.clearAll();
      kit.dispose();
    },
    [kit, labels],
  );
  const view = useTopic(ctl, "view");
  const v = visibility(ctl.S.view, ctl.mode, !!ctl.S.replay);
  void view; // the topic's version re-renders this when the view or the loaded flight changed
  return (
    <>
      <ambientLight color={0xffffff} intensity={1.9} />
      <directionalLight color={0xffffff} intensity={2.1} position={[-3, 9, 6]} />
      <group visible={v.world}>
        <Ground />
        <Trails visible={v.trails} />
        <Strobes visible={v.strobes} />
      </group>
      {ctl.detail && <Stage visible={v.stage} />}
      <group visible={v.flight}>
        <Ribbon visible />
      </group>
      <group visible={v.wind}>
        <Wind visible />
      </group>
      <Glider visible={v.glider} />
      <Driver />
      <Interaction />
    </>
  );
}
