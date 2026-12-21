import { useEffect, useRef } from "react";
import type { Api } from "../legacy/api.js";
import { createPlate, type Plate } from "../legacy/plate3d.js";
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
 * Mounts the legacy 3D view (legacy/plate3d.js) into a box, feeds it the design, the paths and the flights, and hands it to the store.
 * The view arrives when three.js has loaded; the rest of the page does not wait for it. Stage 6 replaces this with react-three-fiber.
 */
export function PlateHost({ api, runId, store, design, feed, onReady, onFail }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const plateRef = useRef<Plate | null>(null);
  const latest = useRef({ design, feed, onReady, onFail });
  useEffect(() => {
    latest.current = { design, feed, onReady, onFail };
  });

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    let cancelled = false; // set on cleanup: the plate may arrive after the page has gone
    let made: Plate | undefined;
    createPlate(el, { api, runId, mode: "detail" }).then(
      (p) => {
        if (!p) return;
        if (cancelled) {
          p.dispose();
          return;
        }
        made = p;
        plateRef.current = p;
        p.update({ design: latest.current.design });
        const f = latest.current.feed;
        if (f) p.update(f.paths ? { paths: f.paths, flights: f.flights } : { flights: f.flights });
        store.attach(p);
        latest.current.onReady(p);
      },
      (e: unknown) => {
        console.error(e);
        if (!cancelled) latest.current.onFail();
      },
    );
    return () => {
      cancelled = true;
      plateRef.current = null;
      store.detach();
      made?.dispose();
    };
  }, [api, runId, store]);

  useEffect(() => {
    plateRef.current?.update({ design });
  }, [design]);
  useEffect(() => {
    if (feed)
      plateRef.current?.update(
        feed.paths ? { paths: feed.paths, flights: feed.flights } : { flights: feed.flights },
      );
  }, [feed]);

  return <div className={s.plate} ref={box} />;
}
