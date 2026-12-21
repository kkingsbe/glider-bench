import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useShell } from "../shell/ShellContext";
import { Dock } from "./Dock";
import { Header } from "./Header";
import { PlateStore, usePlateSnap } from "./plateStore";
import { Trace } from "./Trace";
import { Viewport } from "./Viewport";
import { Workstation } from "./Workstation";
import { sr } from "./classes";
import { flightsSignature, useRunData } from "./useRunData";
import type { Plate } from "../legacy/plate3d.js";
import type { DockTab } from "./scorecardLogic";
import type { PlateView, RunState } from "./types";
import s from "./RunPage.module.css";

/** The page once the run's state is in: header, agent trace, 3D view, dock, and the words the polite live region says. */
export function RunView({ runId, initial }: { runId: string; initial: RunState }) {
  const { ctx } = useShell();
  const api = ctx.api;
  const {
    data,
    trace,
    epoch,
    connLost,
    announcement,
    stopRequested,
    setStopRequested,
    settled,
    plateFeed,
  } = useRunData(runId, initial, api);
  const store = useMemo(() => new PlateStore(), []);
  const snap = usePlateSnap(store);
  const [view, setView] = useState<PlateView>("model");
  const [dockTab, setDockTab] = useState<DockTab>("progression");
  const [expanded, setExpanded] = useState(false);
  const [plateFailed, setPlateFailed] = useState(false);
  const userPicked = useRef(false);
  const alive = useRef(true);
  const flightsRef = useRef(data.flights);
  const sig = flightsSignature(data.flights);
  const lastSig = useRef(sig);
  useEffect(() => {
    flightsRef.current = data.flights;
  });
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  // the 3D view changes the view itself when a flight loads
  useEffect(() => store.onView(setView), [store]);

  /* ---- what the viewport shows, and which flight ---- */
  const selectFlight = useCallback(
    (index: number, fromUser = true) => {
      if (fromUser) userPicked.current = true;
      const plate = store.plate;
      if (!plate) return;
      store.clearError();
      const opts = fromUser
        ? view === "model"
          ? { view: "replay" as const }
          : { view }
        : { keepView: true };
      void plate.showFlight(index, opts).then((replay) => {
        if (replay && alive.current && fromUser && view === "model") setView("replay");
      });
      if (fromUser && view === "model") setView("replay");
    },
    [store, view],
  );

  const chooseView = useCallback(
    (id: PlateView) => {
      setView(id);
      const plate = store.plate;
      const last = flightsRef.current[flightsRef.current.length - 1];
      if (!plate) return;
      if (id !== "model" && !plate.getState().replay && last) {
        void plate.showFlight(last.index, { view: id });
        userPicked.current = false;
        return;
      }
      plate.setView(id);
    },
    [store],
  );

  // the 3D view arrives when three.js has loaded; open on the signature view when there is something to show
  const onPlateReady = useCallback(
    (plate: Plate) => {
      const last = flightsRef.current[flightsRef.current.length - 1];
      if (!last) return;
      setView("exposure");
      plate.setView("exposure");
      selectFlight(last.index, false);
    },
    [selectFlight],
  );

  // while the run is live, the newest flight plays unless the reader picked one
  useEffect(() => {
    if (sig === lastSig.current) return;
    lastSig.current = sig;
    const plate = store.plate;
    const last = flightsRef.current[flightsRef.current.length - 1];
    if (plate && last && !userPicked.current && plate.getState().flightIndex !== last.index)
      selectFlight(last.index, false);
  }, [sig, store, selectFlight]);

  /* ---- Expand: the whole page to the 3D view (F), Escape to restore ---- */
  const expandedRef = useRef(false);
  const toggleExpand = useCallback((force?: boolean) => {
    const next = force ?? !expandedRef.current;
    expandedRef.current = next;
    setExpanded(next);
  }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
      const t = e.target as HTMLElement | null;
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
      if (document.querySelector("dialog[open]")) return;
      if (e.key === "f" || e.key === "F") {
        e.preventDefault();
        toggleExpand();
      } else if (e.key === "Escape" && expandedRef.current) toggleExpand(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggleExpand]);
  // The trace and dock are hidden while expanded: if focus was inside them it would fall to <body>.
  useEffect(() => {
    const btn = document.getElementById("rd-expand");
    const a = document.activeElement;
    if (btn && a && a !== document.body && a !== btn && a.getClientRects().length === 0)
      btn.focus();
  }, [expanded]);

  /* ---- skip links: move focus with preventDefault so the hash router never sees them ---- */
  const [hash] = useState(() => window.location.hash || "#/");
  const skip = (to: "trace" | "view" | "charts") => (e: React.MouseEvent) => {
    e.preventDefault();
    const id =
      to === "trace" ? "rd-feed" : to === "view" ? `rd-tab-v-${view}` : `rd-tab-d-${dockTab}`;
    const target = document.getElementById(id);
    target?.focus();
    if (document.activeElement !== target) document.getElementById("rd-expand")?.focus(); // expanded view hides the trace and charts
  };

  const reference = data.paths && data.paths.reference ? data.paths.reference : null;
  const selected = snap.flightIndex;

  return (
    <>
      <nav className={s.skip} aria-label="Skip links">
        <a href={hash} data-skip="trace" onClick={skip("trace")}>
          Skip to trace
        </a>
        <a href={hash} data-skip="view" onClick={skip("view")}>
          Skip to 3D view
        </a>
        <a href={hash} data-skip="charts" onClick={skip("charts")}>
          Skip to charts
        </a>
      </nav>
      <Header
        runId={runId}
        data={data}
        stopRequested={stopRequested}
        setStopRequested={setStopRequested}
        settled={settled}
      />
      <Workstation
        expanded={expanded}
        trace={
          <Trace
            trace={trace}
            epoch={epoch}
            flights={data.flights}
            selectedFlight={selected}
            meta={data.meta}
            connLost={connLost}
            onReplay={selectFlight}
          />
        }
        viewport={
          <Viewport
            api={api}
            runId={runId}
            store={store}
            view={view}
            onView={chooseView}
            flights={data.flights}
            design={data.design}
            reference={reference}
            feed={plateFeed}
            failed={plateFailed}
            expanded={expanded}
            onToggleExpand={() => toggleExpand()}
            onSelectFlight={selectFlight}
            onPlateReady={onPlateReady}
            onPlateFail={() => setPlateFailed(true)}
          />
        }
        dock={
          <Dock
            data={data}
            store={store}
            tab={dockTab}
            onTab={setDockTab}
            onSelectFlight={selectFlight}
          />
        }
      />
      <div className={sr} role="status" aria-live="polite">
        {announcement}
      </div>
    </>
  );
}
