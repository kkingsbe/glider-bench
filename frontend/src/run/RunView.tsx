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
import type { Plate } from "../plate/types";
import type { DockTab } from "./scorecardLogic";
import type { FlightSet, HeldOutFlight, PlateView, RunState } from "./types";
import s from "./RunPage.module.css";

const newestSaved = (flights: readonly HeldOutFlight[]) => flights.filter((f) => f.saved).at(-1);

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
  // which flights the strip and the 3D view show; a one-shot run may only have its held-out ones
  const [set, setSet] = useState<FlightSet>(() =>
    !data.flights.length && data.heldOut.length ? "held_out" : "test",
  );
  // the reader's own choices: the set, and per set the flight they opened (a live run then stops moving on to the newest)
  const setPicked = useRef(false);
  const picked = useRef<Record<FlightSet, number | null>>({ test: null, held_out: null });
  const alive = useRef(true);
  const latest = useRef({ flights: data.flights, heldOut: data.heldOut, sc: data.scorecard, set });
  const sig = flightsSignature(data.flights);
  const lastSig = useRef(sig);
  const landed = newestSaved(data.heldOut)?.index ?? 0;
  const lastLanded = useRef(landed);
  useEffect(() => {
    latest.current = { flights: data.flights, heldOut: data.heldOut, sc: data.scorecard, set };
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
    (index: number, which: FlightSet, fromUser = true) => {
      if (fromUser) picked.current[which] = index;
      setSet(which);
      const plate = store.plate;
      if (!plate) return;
      store.clearError();
      const opts = fromUser
        ? view === "model"
          ? { set: which, view: "replay" as const }
          : { set: which, view }
        : { set: which, keepView: true };
      // flying a held-out flight again takes seconds: leave the Model view now, not when it lands
      if (fromUser && which === "held_out" && view === "model") {
        plate.setFlightSet(which);
        plate.setView("replay");
      }
      void plate.showFlight(index, opts).then((replay) => {
        if (replay && alive.current && fromUser && view === "model") setView("replay");
      });
      if (fromUser && view === "model") setView("replay");
    },
    [store, view],
  );

  const selectTest = useCallback((index: number) => selectFlight(index, "test"), [selectFlight]);
  const selectHeldOut = useCallback(
    (seedId: number) => selectFlight(seedId, "held_out"),
    [selectFlight],
  );

  /** The flight a set opens on: the reader's last pick, or a saved one. A held-out flight they never opened is not flown again. */
  const openingFlight = useCallback((which: FlightSet): number | undefined => {
    const { flights, heldOut, sc } = latest.current;
    const own = picked.current[which];
    if (own !== null) return own;
    if (which === "test") return flights.at(-1)?.index;
    return (sc ? heldOut.find((f) => f.saved) : newestSaved(heldOut))?.index;
  }, []);

  const chooseSet = useCallback(
    (which: FlightSet) => {
      setPicked.current = true;
      setSet(which);
      store.clearError();
      const open = openingFlight(which);
      if (open !== undefined) selectFlight(open, which, false);
      else store.plate?.setFlightSet(which);
    },
    [store, openingFlight, selectFlight],
  );

  const chooseView = useCallback(
    (id: PlateView) => {
      setView(id);
      const plate = store.plate;
      if (!plate) return;
      store.clearError();
      const which = latest.current.set;
      const open = openingFlight(which);
      const st = plate.getState();
      if (id !== "model" && !st.replay && !st.loading && open !== undefined) {
        void plate.showFlight(open, { set: which, view: id });
        return;
      }
      plate.setView(id);
    },
    [store, openingFlight],
  );

  // the 3D view arrives when three.js has loaded; open on the signature view when there is something to show
  const onPlateReady = useCallback(
    (plate: Plate) => {
      const which = latest.current.set;
      const open = openingFlight(which);
      if (open === undefined) {
        plate.setFlightSet(which);
        return;
      }
      setView("exposure");
      plate.setView("exposure");
      selectFlight(open, which, false);
    },
    [openingFlight, selectFlight],
  );

  // while the run is live, the newest flight plays unless the reader picked one
  useEffect(() => {
    if (sig === lastSig.current) return;
    lastSig.current = sig;
    const st = store.plate?.getState();
    const last = latest.current.flights.at(-1);
    if (!st || !last || latest.current.set !== "test" || picked.current.test !== null) return;
    if (st.flightSet !== "test" || st.flightIndex !== last.index)
      selectFlight(last.index, "test", false);
  }, [sig, store, selectFlight]);
  // and once it is being scored, the newest held-out flight, unless the reader chose to stay with the test flights
  useEffect(() => {
    if (landed === lastLanded.current) return;
    lastLanded.current = landed;
    const stay =
      latest.current.set === "held_out"
        ? picked.current.held_out !== null
        : setPicked.current || picked.current.test !== null;
    if (landed && !stay) selectFlight(landed, "held_out", false);
  }, [landed, selectFlight]);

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
  const selected = snap.flightSet === "test" ? snap.flightIndex : null;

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
            onReplay={selectTest}
          />
        }
        viewport={
          <Viewport
            api={api}
            runId={runId}
            store={store}
            view={view}
            onView={chooseView}
            set={set}
            onSet={chooseSet}
            tests={data.flights}
            heldOut={data.heldOut}
            scorecard={data.scorecard}
            status={data.meta.status}
            design={data.design}
            reference={reference}
            feed={plateFeed}
            failed={plateFailed}
            expanded={expanded}
            onToggleExpand={() => toggleExpand()}
            onSelectFlight={(index) => selectFlight(index, set)}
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
            onSelectFlight={selectTest}
            onSelectHeldOut={selectHeldOut}
          />
        }
      />
      <div className={sr} role="status" aria-live="polite">
        {announcement}
      </div>
    </>
  );
}
