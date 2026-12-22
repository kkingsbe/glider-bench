// The glider: built from the design (or the flight's own airframe), shown on the model stage or posed on the replay frame on screen.
// Posing happens outside React: the controller calls `pose` when the frame changes.

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { applyLook, buildGlider, type BuiltGlider } from "./build";
import type { Pose } from "./controller";
import { useEnv, useMounted, useTopic } from "./env";
import { GHOST_SCALE, p2t, replayQuat } from "./frames";
import { brokenAt } from "./trailData";

export function Glider({ visible }: { visible: boolean }) {
  const env = useEnv();
  const { ctl, kit } = env;
  const key = useTopic(ctl, "glider");
  const slot = useRef<THREE.Group>(null);
  const built = useRef<BuiltGlider | null>(null);
  const lookSig = useRef("");

  const setLook = (broken: Set<string>) => {
    const b = built.current;
    if (!b) return;
    const [xray, lit] = [ctl.xrayOn, ctl.litNow];
    const sig = [xray, [...broken].sort().join("|"), [...(lit ?? [])].join("|")].join("/");
    if (sig === lookSig.current) return;
    lookSig.current = sig;
    applyLook(kit, b, { broken, xray, lit });
  };

  const pose = (p: Pose | null) => {
    const slotG = slot.current;
    const b = built.current;
    if (!slotG || !b) return;
    if (ctl.S.view === "model") {
      slotG.position.set(0, 0, 0);
      slotG.quaternion.identity();
      slotG.scale.setScalar(1);
      // the marker sits where ballast and glue joints often are, so it makes way for what is picked in the parts list
      if (b.cgMarker) b.cgMarker.visible = !ctl.litNow;
      setLook(new Set());
      return;
    }
    if (!p) return;
    const f = p.f;
    const exposure = ctl.S.view === "exposure";
    slotG.scale.setScalar(exposure ? GHOST_SCALE : 1);
    if (exposure) slotG.position.set(f.x, Math.max(0, f.z), 0);
    else slotG.position.set(...p2t(f.x, f.y, f.z));
    slotG.quaternion.set(...replayQuat(f));
    if (b.cgMarker) b.cgMarker.visible = false;
    setLook(brokenAt(ctl.breaks, f.t));
  };

  useMounted(
    slot,
    env,
    () => {
      const k = ctl.gliderKey;
      const b = buildGlider(kit, k.spec, { cg: k.cg, glyph: k.glyph, origin: k.origin });
      built.current = b;
      lookSig.current = "";
      return {
        root: b.root,
        cleanup: () => {
          built.current = null;
        },
      };
    },
    [key],
  );
  // after a (re)build, and for every frame change the controller announces
  useEffect(() => {
    const f = ctl.currentFrame();
    const rep = ctl.S.replay;
    pose(f && rep ? { i: ctl.S.frameIdx, f, rep } : null);
    ctl.requestRender();
    return ctl.onPose(pose);
    // pose reads refs and the controller only
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, ctl]);
  return <group ref={slot} visible={visible} />;
}
