// The ground: the metre grid and rule (run page) or the quiet field (home), the altitude scale, the reference plane or line, and their labels.
// Plus the model inspector's stage. Rebuilt when the scene's extent changes.

import { useEffect, useRef } from "react";
import * as THREE from "three";
import {
  buildAltScale,
  buildHomeGround,
  buildHomeReference,
  buildReferencePlane,
  buildRule,
  buildStage,
  makeGrid,
} from "./build";
import { useEnv, useMounted, useTopic, type PlateEnv } from "./env";
import { visibility, type Visibility } from "./visibility";
import type { PlateController } from "./controller";

interface Parts {
  gridNear?: THREE.Object3D;
  gridFar?: THREE.Object3D;
  rule?: THREE.Object3D;
  alt: THREE.Object3D;
  refPlane?: THREE.Object3D;
}

function applyVisibility(p: Parts, v: Visibility): void {
  if (p.gridNear) p.gridNear.visible = v.gridNear;
  if (p.gridFar) p.gridFar.visible = v.gridFar;
  if (p.rule) p.rule.visible = v.rule;
  if (p.refPlane) p.refPlane.visible = v.refPlane;
  p.alt.visible = v.alt;
}

const visOf = (ctl: PlateController) => visibility(ctl.S.view, ctl.mode, !!ctl.S.replay);

const HOME_REF_OVER = 0.8; // m: how far the reference line runs above the tallest flight

function buildGround(env: PlateEnv) {
  const { ctl, kit, labels } = env;
  const detail = ctl.detail;
  const { xMin, xMax, maxAlt, ref } = ctl.geo;
  const root = new THREE.Group();
  const parts: Parts = { alt: new THREE.Object3D() };
  let refMat = null as ReturnType<typeof buildHomeReference>["mat"] | null;

  // altitude scale: a tick every 2 m at the left end of the ground
  const top = Math.max(4, Math.ceil(maxAlt / 2) * 2);
  const alt = buildAltScale(kit, xMin, top);
  parts.alt = alt.obj;
  root.add(alt.obj);

  if (detail) {
    parts.gridNear = makeGrid(kit, xMin, xMax, 3, 5, "line");
    parts.gridFar = makeGrid(kit, Math.min(xMin, -5) - 5, xMax + 10, 30, 5, "line");
    parts.rule = buildRule(kit, xMin, xMax, 1, 0.14, 0.4, 0.05);
    root.add(parts.gridNear, parts.gridFar, parts.rule);
  } else {
    root.add(buildHomeGround(kit, xMin, xMax));
  }

  labels.clear("world-ground");
  labels.clear("world-alt");
  for (let x = Math.ceil(xMin / 5) * 5; x <= xMax + 1e-6; x += 5) {
    const last = x + 5 > xMax + 1e-6;
    labels.add("world-ground", last ? `${x} m` : String(x), [x, 0, detail ? 0.5 : 0], {
      anchor: "c",
      dy: detail ? 5 : 8,
      cls: "dim",
    });
  }
  for (const y of alt.ys) {
    // the label sits left of the axis, so the tick can't be misread as a minus sign
    labels.add("world-alt", y === top ? `${y} m` : String(y), [xMin - 0.25, y, 0], {
      anchor: "r",
      dy: -7,
      cls: "dim",
      prio: 0.5 + (top - y) * 0.01,
      declutter: true,
    });
  }

  const name = ctl.S.paths?.reference?.name || "reference";
  if (ref != null) {
    if (!detail) {
      // the line to beat, with its label at the top
      const H = maxAlt + HOME_REF_OVER;
      const r = buildHomeReference(kit, ref, H);
      refMat = r.mat;
      root.add(r.line);
      labels.add("world-ground", `${name} ${ref.toFixed(2)} m`, [ref, H, 0], {
        anchor: "c",
        dy: -19,
        cls: "dim",
        prio: 2,
      });
    } else {
      const H = Math.max(6, maxAlt * 1.35);
      const r = buildReferencePlane(kit, ref, H);
      parts.refPlane = r.plane;
      root.add(r.group);
      labels.add("world-ground", `reference ${name} · ${ref.toFixed(2)} m`, [ref, H, 0], {
        anchor: "r",
        dy: -16,
        cls: "dim",
      });
    }
  }
  kit.homeRefMat = refMat;
  applyVisibility(parts, visOf(ctl));
  return {
    root,
    parts,
    cleanup: () => {
      labels.clear("world-ground");
      labels.clear("world-alt");
      if (kit.homeRefMat === refMat) kit.homeRefMat = null;
    },
  };
}

/** The ground and its labels. Sits in the `world` group. */
export function Ground() {
  const env = useEnv();
  const { ctl } = env;
  const geo = useTopic(ctl, "geo");
  const view = useTopic(ctl, "view");
  const slot = useRef<THREE.Group>(null);
  const parts = useRef<Parts | null>(null);
  useMounted(
    slot,
    env,
    () => {
      const b = buildGround(env);
      parts.current = b.parts;
      return {
        root: b.root,
        cleanup: () => {
          parts.current = null;
          b.cleanup();
        },
      };
    },
    [geo, ctl.S.paths?.reference?.name],
  );
  useEffect(() => {
    if (parts.current) applyVisibility(parts.current, visOf(ctl));
    ctl.requestRender();
  }, [view, ctl]);
  return <group ref={slot} />;
}

/** The model inspector's floor and its 10 cm scale bar. Detail only. */
export function Stage({ visible }: { visible: boolean }) {
  const env = useEnv();
  const { labels } = env;
  const slot = useRef<THREE.Group>(null);
  useMounted(
    slot,
    env,
    () => {
      labels.add("stage", "0", [-0.5, -0.35, 0.53], { dy: 6, cls: "dim" });
      labels.add("stage", "1 m", [0.5, -0.35, 0.53], { dy: 6, cls: "dim" });
      return { root: buildStage(env.kit), cleanup: () => labels.clear("stage") };
    },
    [],
  );
  return <group ref={slot} visible={visible} />;
}
