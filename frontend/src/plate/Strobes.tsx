// Strobes: a faint glider every 0.4 s along a flight. The home plate strobes its latest flight; the long-exposure view strobes the one on screen.

import { useRef } from "react";
import * as THREE from "three";
import { buildGlider } from "./build";
import { useEnv, useMounted, useTopic } from "./env";
import { GHOST_SCALE, replayQuat } from "./frames";
import type { MeshSpec } from "./types";

export function Strobes({ visible }: { visible: boolean }) {
  const env = useEnv();
  const { ctl, kit } = env;
  const strobes = useTopic(ctl, "strobes");
  const trails = useTopic(ctl, "trails");
  const slot = useRef<THREE.Group>(null);
  useMounted(
    slot,
    env,
    () => {
      const src = ctl.strobeSource();
      if (!src || (!ctl.detail && !ctl.trails.length)) return null;
      const frames = src.frames || [];
      if (!frames.length) return null;
      // The flight's own recorded airframe first: the current design may have changed since it flew.
      const spec = src.mesh || (ctl.S.design?.mesh as MeshSpec | undefined) || null;
      const root = new THREE.Group();
      const last = frames[frames.length - 1]!.t;
      let fi = 0;
      for (let tk = 0; tk <= last + 1e-6; tk += 0.4) {
        while (fi < frames.length - 1 && frames[fi]!.t < tk - 1e-6) fi++;
        const f = frames[fi]!;
        const gl = buildGlider(kit, spec, { ghost: true }).root;
        gl.scale.setScalar(GHOST_SCALE);
        gl.position.set(f.x, Math.max(0.02, f.z), 0);
        gl.quaternion.set(...replayQuat(f));
        root.add(gl);
      }
      return { root };
    },
    [strobes, ctl.detail ? 0 : trails],
  );
  return <group ref={slot} visible={visible} />;
}
