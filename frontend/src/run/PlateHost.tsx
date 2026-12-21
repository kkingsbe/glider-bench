import { useCallback, useEffect, useMemo } from "react";
import type { Api } from "../legacy/api.js";
import { PlateMount } from "../plate/PlateMount";
import type { Plate, PlateUpdate } from "../plate/types";
import type { PlateStore } from "./plateStore";
import type { PlateFeed } from "./useRunData";
import type { Design } from "./types";
import s from "./Viewport.module.css";

interface Props {
  api: Api;
  runId: string;
  store: PlateStore;
  design: Design;
  feed: PlateFeed | null;
  /** The 3D view is up. */
  onReady: (plate: Plate) => void;
  /** It could not start. */
  onFail: () => void;
}

/**
 * Mounts the 3D view (plate/) into the stage, feeds it the design, the paths and the flights, and hands it to the store.
 * The view arrives when its chunk has loaded and the renderer is up; the rest of the page does not wait for it.
 */
export function PlateHost({ api, runId, store, design, feed, onReady, onFail }: Props) {
  const data = useMemo<PlateUpdate | null>(
    () =>
      feed
        ? feed.paths
          ? { paths: feed.paths, flights: feed.flights }
          : { flights: feed.flights }
        : null,
    [feed],
  );
  const ready = useCallback(
    (plate: Plate) => {
      store.attach(plate);
      onReady(plate);
    },
    [store, onReady],
  );
  const failed = useCallback(
    (e: unknown) => {
      console.error(e);
      onFail();
    },
    [onFail],
  );
  // the page leaves: the store lets go of the plate
  useEffect(() => () => store.detach(), [store, runId]);

  return (
    <PlateMount
      key={runId}
      api={api}
      runId={runId}
      mode="detail"
      className={s.plate}
      design={design}
      data={data}
      onReady={ready}
      onFail={failed}
    />
  );
}
