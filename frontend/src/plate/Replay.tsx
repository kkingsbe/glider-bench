// The loaded flight's ribbons (the path flown so far in bold, the whole path in grey) and the wind arrows. Posed from the frame on screen
// without going through React.

import { useEffect, useRef } from "react";
import * as THREE from "three";
import {
  buildRibbons,
  makeWindArrows,
  poseWindArrows,
  setRibbonProgress,
  type Ribbons,
} from "./build";
import type { Pose } from "./controller";
import { useEnv, useMounted, useTopic } from "./env";
import type { PlateController } from "./controller";

function ribbonVisibility(r: Ribbons, ctl: PlateController): void {
  const rep = ctl.S.view === "replay";
  const exp = ctl.S.view === "exposure";
  r.full3.visible = r.done3.visible = r.shadow.visible = rep;
  r.fullFlat.visible = r.doneFlat.visible = exp;
}

export function Ribbon({ visible }: { visible: boolean }) {
  const env = useEnv();
  const { ctl, kit } = env;
  const v = useTopic(ctl, "ribbons");
  const view = useTopic(ctl, "view");
  const slot = useRef<THREE.Group>(null);
  const built = useRef<Ribbons | null>(null);
  useMounted(
    slot,
    env,
    () => {
      const frames = ctl.S.replay?.frames;
      if (!frames || frames.length < 2) return null;
      const r = buildRibbons(kit, frames);
      built.current = r;
      ribbonVisibility(r, ctl);
      setRibbonProgress(r, ctl.S.frameIdx);
      return {
        root: r.group,
        cleanup: () => {
          built.current = null;
        },
      };
    },
    [v],
  );
  useEffect(() => {
    if (built.current) ribbonVisibility(built.current, ctl);
    ctl.requestRender();
  }, [view, v, ctl]);
  useEffect(
    () =>
      ctl.onPose((p: Pose | null) => {
        if (built.current && p) setRibbonProgress(built.current, p.i);
      }),
    [ctl],
  );
  return <group ref={slot} visible={visible} />;
}

export function Wind({ visible }: { visible: boolean }) {
  const env = useEnv();
  const { ctl, kit } = env;
  const slot = useRef<THREE.Group>(null);
  const arrows = useRef<THREE.ArrowHelper[]>([]);
  useMounted(
    slot,
    env,
    () => {
      const a = makeWindArrows(5);
      arrows.current = a;
      const root = new THREE.Group();
      root.add(...a);
      const untrack = kit.trackArrows(a);
      return {
        root,
        cleanup: () => {
          untrack();
          arrows.current = [];
        },
      };
    },
    [],
  );
  useEffect(() => {
    const apply = (p: Pose | null) => {
      const show = ctl.S.view === "replay" && ctl.S.wind;
      poseWindArrows(arrows.current, p ? p.rep.wind_probes?.[p.i] : undefined, show);
    };
    const f = ctl.currentFrame();
    const rep = ctl.S.replay;
    apply(f && rep ? { i: ctl.S.frameIdx, f, rep } : null);
    return ctl.onPose(apply);
  }, [ctl]);
  return <group ref={slot} visible={visible} />;
}
