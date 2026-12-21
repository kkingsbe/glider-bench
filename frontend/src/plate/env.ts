// What every scene component needs: the controller (state), the kit (palette and materials) and the labels. Plus the hooks they share.

import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useSyncExternalStore,
  type DependencyList,
  type RefObject,
} from "react";
import type { Group, Object3D } from "three";
import type { PlateController, Topic } from "./controller";
import type { PlateKit } from "./kit";
import type { LabelSet } from "./labelSet";

export interface PlateEnv {
  ctl: PlateController;
  kit: PlateKit;
  labels: LabelSet;
}

export const PlateEnvContext = createContext<PlateEnv | null>(null);

export function useEnv(): PlateEnv {
  const env = useContext(PlateEnvContext);
  if (!env) throw new Error("plate: scene part used outside the plate");
  return env;
}

/** Re-renders when the topic's data changes (a flight loaded, trails rebuilt): rare events, never per frame. */
export function useTopic(ctl: PlateController, topic: Topic): number {
  const sub = useMemo(() => ctl.subscribe(topic), [ctl, topic]);
  const get = useMemo(() => ctl.version(topic), [ctl, topic]);
  return useSyncExternalStore(sub, get);
}

/** Re-renders when the theme changed the palette. */
export function usePalette(kit: PlateKit): number {
  return useSyncExternalStore(kit.subscribe, kit.getVersion);
}

export interface Mounted {
  root: Object3D;
  /** Extra teardown beyond disposing `root`'s geometries and materials (labels, listeners). */
  cleanup?: () => void;
}

/**
 * Builds a three.js subtree when `deps` change, mounts it under the group in `slot`, and frees it (geometries, materials, labels) when it is replaced or
 * the part unmounts. The tree is made in an effect, not in render, so React never leaks one it threw away. Asks for a frame once mounted.
 */
export function useMounted(
  slot: RefObject<Group | null>,
  env: PlateEnv,
  build: () => Mounted | null,
  deps: DependencyList,
): void {
  const { ctl, kit } = env;
  useEffect(() => {
    const parent = slot.current;
    if (!parent) return;
    const m = build();
    if (!m) return;
    parent.add(m.root);
    ctl.requestRender();
    return () => {
      parent.remove(m.root);
      kit.disposeTree(m.root);
      m.cleanup?.();
      ctl.requestRender();
    };
    // `build` closes over what `deps` lists; callers pass those explicitly
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}
