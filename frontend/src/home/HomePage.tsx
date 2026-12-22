import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useSearchParams } from "react-router";
import api from "../lib/api";
import {
  effectiveView,
  parseView,
  splitByVersion,
  withView,
  type BenchmarkView,
} from "../lib/benchmark";
import { HOME_TITLE } from "../lib/routes";
import { unqueueMessage } from "../lib/runMessages";
import { useShell } from "../shell/ShellContext";
import { RUNS_KEY, useRuns } from "./api";
import { FieldPanel } from "./FieldPanel";
import { FirstPanel } from "./FirstPanel";
import { useSettled } from "../lib/useBox";
import { LivePanel } from "./LivePanel";
import { PathLoader, type CacheEntry } from "./paths";
import { useClearQueue } from "./useClearQueue";
import { RunsSection } from "./RunsSection";
import type { FieldSnap } from "./signature";
import type { PathsData, QueueState, Run } from "./types";
import s from "./HomePage.module.css";
import p from "./Panels.module.css";

const NO_RUNS: readonly Run[] = [];
const NO_QUEUE: QueueState = { active: null, queued: [] };
/** The highlight on a run that was just queued fades after this long. */
const FRESH_MS = 2600;

/** What the idle plate draws from: the runs and the paths fetched for them so far. */
function buildSnap(runs: readonly Run[], cache: ReadonlyMap<string, CacheEntry>): FieldSnap {
  const data = new Map<string, PathsData>();
  const failed = new Set<string>();
  for (const r of runs) {
    const c = cache.get(r.run_id);
    if (c?.data) data.set(r.run_id, c.data);
    if (c?.failed && r.status !== "queued") failed.add(r.run_id);
  }
  return { runs, data, failed };
}

/**
 * Runs home: the in-flight panel (amber strip, 3D plate, side column) or, when nothing is
 * running, the plate of every test flight so far; the queue; and the runs table whose signature
 * column draws each run's flights and held-out landings on one shared 0-50 m rule.
 */
export default function HomePage() {
  const { ctx } = useShell();
  const queryClient = useQueryClient();
  const q = useRuns();
  const allRuns = q.data?.runs ?? NO_RUNS;
  const queue = q.data?.queue ?? NO_QUEUE;
  const loaded = q.data !== undefined;
  const error = q.error?.message ?? null;

  useEffect(() => {
    document.title = HOME_TITLE;
  }, []);

  // current and archived runs: the table, its count and the field panel show one set; the live panel and the queue are about current runs
  const [params, setParams] = useSearchParams();
  const split = useMemo(
    () => splitByVersion(allRuns, q.data?.benchmark_version),
    [allRuns, q.data?.benchmark_version],
  );
  const view = effectiveView(parseView(params.get("view")), split.archive.length);
  const runs = view === "archive" ? split.archive : split.current;
  const setView = useCallback((v: BenchmarkView) => setParams((p) => withView(p, v)), [setParams]);

  const byId = useMemo(() => new Map(allRuns.map((r) => [r.run_id, r])), [allRuns]);

  /* ---- paths: lazy per row, and every run's for the idle plate ---- */
  const [loader] = useState(() => new PathLoader((id) => api.paths(id)));
  useEffect(() => {
    loader.setRuns(byId);
  }, [loader, byId]);
  useEffect(() => loader.activate(), [loader]);
  const { cache, pending, inflight } = useSyncExternalStore(loader.subscribe, loader.getState);
  const io = useMemo(
    () =>
      new IntersectionObserver(
        (entries) => {
          for (const en of entries) {
            const id = (en.target as HTMLElement).dataset.id;
            if (id) loader.setVisible(id, en.isIntersecting);
          }
        },
        { rootMargin: "200px" },
      ),
    [loader],
  );
  useEffect(() => () => io.disconnect(), [io]);
  const observe = useCallback(
    (el: HTMLTableRowElement) => {
      io.observe(el);
      const id = el.dataset.id;
      return () => {
        io.unobserve(el);
        if (id) loader.setVisible(id, false);
      };
    },
    [io, loader],
  );

  const activeRun = queue.active ? byId.get(queue.active) : undefined;
  const kind = !loaded ? "loading" : allRuns.length === 0 ? "first" : activeRun ? "live" : "idle";
  // every row the table shows, and (idle) every run: the plate is all of their flights, fetched once per key at three a time
  useEffect(() => {
    for (const r of runs) if (kind === "idle" || loader.isVisible(r.run_id)) loader.ensure(r);
  }, [runs, kind, loader]);

  const candidate = useMemo(() => buildSnap(runs, cache), [runs, cache]);
  // a table still loading its rows does not redraw the plate on every arrival
  const snap = useSettled(candidate, pending === 0 && inflight === 0);

  const queued = useMemo(
    () => queue.queued.map((id) => byId.get(id)).filter((r): r is Run => !!r),
    [queue.queued, byId],
  );

  /* ---- refreshing ---- */
  const refresh = useCallback(
    () => void queryClient.invalidateQueries({ queryKey: RUNS_KEY }),
    [queryClient],
  );
  const [fresh, setFresh] = useState<ReadonlySet<string>>(new Set());
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const onCreated = (ev: Event) => {
      const ids = (ev as CustomEvent<{ ids: string[] }>).detail.ids;
      setFresh((prev) => new Set([...prev, ...ids]));
      clearTimeout(timer);
      timer = setTimeout(() => setFresh(new Set()), FRESH_MS);
      refresh();
    };
    window.addEventListener("mc:runs-created", onCreated);
    window.addEventListener("mc:runs-changed", refresh);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("mc:runs-created", onCreated);
      window.removeEventListener("mc:runs-changed", refresh);
    };
  }, [refresh]);

  const onNewRun = useCallback(() => window.dispatchEvent(new Event("mc:new-run")), []);
  const toast = ctx.toast;
  const stopRun = useCallback((id: string) => api.stopRun(id).then(() => undefined), []);
  const onRemove = useCallback(
    async (id: string) => {
      try {
        const result = await api.unqueueRuns([id]);
        if (!result.removed.length) toast(unqueueMessage(result)); // it had just started, say
      } catch (err) {
        toast(err instanceof Error ? err.message : String(err));
      }
      await queryClient.invalidateQueries({ queryKey: RUNS_KEY });
    },
    [queryClient, toast],
  );
  const clear = useClearQueue(
    queued,
    useCallback(
      async (ids: string[]) => {
        try {
          toast(unqueueMessage(await api.unqueueRuns(ids)));
        } catch (err) {
          toast(err instanceof Error ? err.message : String(err));
        }
        await queryClient.invalidateQueries({ queryKey: RUNS_KEY });
      },
      [queryClient, toast],
    ),
  );

  // keyboard focus in the panel when it is replaced by another kind (idle to live): the new one takes it
  const panelRef = useRef<HTMLDivElement>(null);
  const panelFocus = useRef(false);
  useEffect(() => {
    const on = (e: FocusEvent) => {
      panelFocus.current = !!panelRef.current?.contains(e.target as Node);
    };
    document.addEventListener("focusin", on);
    return () => document.removeEventListener("focusin", on);
  }, []);
  const hadFocus = useCallback(() => panelFocus.current, []);
  // the Clear queue question closed with focus in it: focus stays in the panel, on the nearest control that is left
  const wasAsking = useRef(false);
  useEffect(() => {
    const lost = !document.activeElement || document.activeElement === document.body;
    if (wasAsking.current && !clear.asking && lost && panelFocus.current) {
      const find = (sel: string) => panelRef.current?.querySelector<HTMLButtonElement>(sel);
      (find("[data-clear]") ?? find("[data-remove]") ?? find("button"))?.focus({
        preventScroll: true,
      });
    }
    wasAsking.current = clear.asking;
  }, [clear.asking]);

  let panel;
  switch (kind) {
    case "loading":
      panel = error ? null : (
        <div className={p.compact}>
          <span className="dim">Loading runs…</span>
        </div>
      );
      break;
    case "first":
      panel = <FirstPanel onNewRun={onNewRun} />;
      break;
    case "live":
      panel = (
        <LivePanel
          key={queue.active}
          id={queue.active!}
          run={activeRun!}
          queued={queued}
          onRemove={onRemove}
          clear={clear}
          onStop={stopRun}
          refresh={refresh}
          toast={toast}
          hadFocus={hadFocus}
        />
      );
      break;
    default:
      panel = (
        <FieldPanel
          snap={snap}
          runs={runs}
          queued={queued}
          onNewRun={onNewRun}
          onRemove={onRemove}
          clear={clear}
          hadFocus={hadFocus}
        />
      );
  }

  return (
    <div className={s.home}>
      <h1 className={s.vh}>Runs</h1>
      <div id="home-error" className={s.homeError} role="alert" hidden={!error}>
        {error && `${error} Retrying every few seconds; what is shown may be out of date.`}
      </div>
      <div id="panel" ref={panelRef}>
        {panel}
      </div>
      {allRuns.length > 0 && (
        <RunsSection
          runs={runs}
          view={view}
          nCurrent={split.current.length}
          nArchive={split.archive.length}
          onView={setView}
          nextId={queue.queued[0]}
          cache={cache}
          fresh={fresh}
          observe={observe}
          navigate={ctx.navigate}
          deleteRuns={ctx.deleteRuns}
          toast={toast}
          refresh={refresh}
        />
      )}
    </div>
  );
}
