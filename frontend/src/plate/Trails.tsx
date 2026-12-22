// The flights' trails: one line per flight (dashed after a break), red crosses where wings failed, and the landing labels.
// On the run page they show in the long-exposure view; on the home plate they are the whole picture, drawn as a long exposure.

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { Line2, fatLine } from "./build";
import { useEnv, useMounted, usePalette, useTopic } from "./env";
import {
  bestTrail,
  detailTrailStyle,
  homeTrailStyle,
  nearestPoint,
  trailPositions,
  type TrailStyle,
} from "./trailData";
import type { PlateEnv } from "./env";
import type { TrailFlight } from "./types";

interface Obj {
  index: number;
  solid: Line2[];
  post: Line2 | null;
}

/** A held-out flight goes by its number alone: its name is long, and would run across the paths. */
const nameOf = (t: TrailFlight) => (t.regime ? `#${t.index}` : `#${t.index} ${t.wind}`);

function buildTrails(env: PlateEnv) {
  const { ctl, kit, labels } = env;
  const detail = ctl.detail;
  // Held-out flights are one set flown at once: there is no latest one, and those without a path are not on the plate.
  const heldOut = ctl.S.flightSet === "held_out";
  const trails = heldOut ? ctl.trails.filter((t) => t.points.length > 1) : ctl.trails;
  const root = new THREE.Group();
  const objs: Obj[] = [];
  labels.clear("world-trails");
  if (!trails.length) return { root, objs, cleanup: () => labels.clear("world-trails") };
  const best = bestTrail(trails);
  let breakLabels = 0;
  const flat = detail ? {} : { transparent: true, depthTest: false, depthWrite: false };
  for (const t of trails) {
    if (!t.points || t.points.length < 2) continue;
    const obj: Obj = { index: t.index, solid: [], post: null };
    const broke = t.structural_failure;
    const bi = broke && t.breakAt ? nearestPoint(t.points, t.breakAt.x, t.breakAt.z) : -1;
    const mk = (pos: number[], dashed: boolean) => {
      const l = fatLine(kit, pos, broke ? "brk" : detail ? "old" : "ink", detail ? 1.2 : 1.4, {
        ...(dashed ? { dashed: true, dashSize: 0.22, gapSize: 0.26 } : {}),
        ...flat,
      });
      root.add(l);
      return l;
    };
    if (bi > 0 && bi < t.points.length - 1) {
      obj.solid.push(mk(trailPositions(t.points, 0, bi), false));
      obj.post = mk(trailPositions(t.points, bi, t.points.length - 1), true);
    } else {
      obj.solid.push(mk(trailPositions(t.points), false));
    }
    if (broke && t.breakAt) {
      const { x, z } = t.breakAt;
      const s = 0.42;
      for (const [dx, dz] of [
        [1, 1],
        [1, -1],
      ] as const) {
        const l = fatLine(
          kit,
          [x - dx * s, z - dz * s, 0, x + dx * s, z + dz * s, 0],
          "brk",
          2,
          flat,
        );
        if (!detail) l.renderOrder = 5;
        root.add(l);
      }
      if (breakLabels < 3) {
        breakLabels++;
        const comp = (t.breakAt.component || t.break_component || "")
          .replace(/^surface:/, "")
          .replace(/:/g, " ")
          .replace(/_/g, " ");
        labels.add(
          "world-trails",
          `${nameOf(t)} · break${comp ? ", " + comp : ""} · ${t.x_land_m.toFixed(1)} m`,
          [x, z + 0.9, 0],
          { anchor: "l", dy: -8, cls: "brk", prio: 3, declutter: true },
        );
      }
    }
    objs.push(obj);
  }
  // landing labels: latest and best in full, every other flight as a small "#n" that declutters first
  const lat = heldOut ? null : trails[trails.length - 1]!;
  const at = (t: TrailFlight): [number, number, number] => [t.x_land_m, 0, detail ? 0.5 : 0];
  for (const t of trails) {
    if (t === lat || t === best || !(t.points && t.points.length > 1)) continue;
    labels.add("world-trails", `#${t.index}`, at(t), {
      anchor: "c",
      dy: detail ? 22 : 27,
      cls: "dim idx",
      prio: 1,
      declutter: true,
    });
  }
  if (best && best !== lat && best.x_land_m > 0) {
    // second row when it sits close to the latest label, so "best" always survives
    const near = !!lat && Math.abs(best.x_land_m - lat.x_land_m) < 14;
    labels.add("world-trails", `${nameOf(best)} · best ${best.x_land_m.toFixed(1)} m`, at(best), {
      anchor: "c",
      dy: detail ? (near ? 38 : 22) : near ? 47 : 26,
      cls: "",
      prio: 3.5,
      declutter: true,
    });
  }
  if (lat)
    labels.add(
      "world-trails",
      `#${lat.index} ${lat.wind} · ${lat.x_land_m.toFixed(1)} m`,
      at(lat),
      {
        anchor: "c",
        dy: detail ? 22 : 26,
        cls: detail ? "ink" : "ink big",
        prio: 4,
        declutter: true,
      },
    );
  return { root, objs, cleanup: () => labels.clear("world-trails") };
}

export function Trails({ visible }: { visible: boolean }) {
  const env = useEnv();
  const { ctl, kit } = env;
  const trailsV = useTopic(ctl, "trails");
  const selV = useTopic(ctl, "selection");
  const palV = usePalette(kit);
  const slot = useRef<THREE.Group>(null);
  const objs = useRef<Obj[]>([]);

  const restyle = () => {
    const trails = ctl.trails;
    if (!trails.length) return;
    const latest = trails[trails.length - 1]!.index;
    const best = bestTrail(trails);
    for (const o of objs.current) {
      const t = trails.find((q) => q.index === o.index);
      if (!t) continue;
      const st: TrailStyle = ctl.detail
        ? detailTrailStyle(t, ctl.S.flightSet === "held_out" ? null : latest, ctl.S.flightIndex)
        : homeTrailStyle(t, latest, best, kit.light);
      for (const l of [...o.solid, o.post]) {
        if (!l) continue;
        kit.setRole(l.material, st.role);
        l.material.linewidth = st.width;
        if (st.opacity !== undefined) l.material.opacity = st.opacity;
        l.renderOrder = st.order;
      }
    }
  };

  useMounted(
    slot,
    env,
    () => {
      const b = buildTrails(env);
      objs.current = b.objs;
      restyle();
      return {
        root: b.root,
        cleanup: () => {
          objs.current = [];
          b.cleanup();
        },
      };
    },
    [trailsV],
  );
  // the selected flight and the theme (the home exposure's opacity depends on the plate) restyle without a rebuild
  useEffect(() => {
    restyle();
    ctl.requestRender();
    // restyle reads the controller and the kit, which are stable
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selV, palV, trailsV]);
  return <group ref={slot} visible={visible} />;
}
