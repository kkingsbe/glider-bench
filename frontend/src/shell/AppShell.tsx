import { useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Navigate, Route, Routes, useLocation, useNavigate, useParams } from "react-router";
import { useDialogs } from "../dialogs/store";
import { ENDPOINT_STATUS_KEY } from "../lib/endpointStatus";
import { COMPARE_TITLE } from "../lib/routes";
import { createShell } from "./actions";
import { EndpointStatusButton } from "./EndpointStatusButton";
import { ShellContext, useShell } from "./ShellContext";
import { ThemeToggle } from "./ThemeToggle";
import { Toast } from "./Toast";

// The Compare page is React all the way down and is loaded on demand, so Observable Plot and d3
// are not part of the runs home or run detail downloads.
const ComparePage = lazy(() => import("../compare/ComparePage"));
// The runs home carries the signature chart (Observable Plot) and is loaded on demand too.
const HomePage = lazy(() => import("../home/HomePage"));
// The run page (agent trace, 3D view, charts) is the heaviest screen and loads on demand.
const RunPage = lazy(() => import("../run/RunPage"));
// The New run, Run again and Endpoints dialogs are loaded the first time one is opened.
const DialogHost = lazy(() => import("../dialogs/DialogHost"));

/**
 * Renders React children into the shell's `main#view`, which legacy pages also draw into with
 * plain DOM calls. The portal target is a detached div that this component swaps in, so nothing
 * a previous page left behind survives and nothing React owns is touched by legacy code.
 */
function ViewPortal({ children }: { children: ReactNode }) {
  const { viewRef } = useShell();
  const [host] = useState(() => document.createElement("div"));
  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    view.replaceChildren(host);
    return () => host.remove();
  }, [host, viewRef]);
  return createPortal(children, host);
}

function CompareRoute() {
  useEffect(() => {
    document.title = COMPARE_TITLE;
  }, []);
  return (
    <ViewPortal>
      <Suspense
        fallback={
          <p className="dim" style={{ padding: "var(--s5)" }}>
            Loading comparison…
          </p>
        }
      >
        <ComparePage />
      </Suspense>
    </ViewPortal>
  );
}

function HomeRoute() {
  const { nonce } = useShell(); // `ctx.navigate` to the current hash starts the page over
  return (
    <ViewPortal>
      <Suspense fallback={null}>
        <HomePage key={nonce} />
      </Suspense>
    </ViewPortal>
  );
}

function RunRoute() {
  const { "*": runId } = useParams();
  const { nonce } = useShell(); // `ctx.navigate` to the current hash starts the page over
  if (!runId) return <Navigate to="/" replace />;
  return (
    <ViewPortal>
      <Suspense
        fallback={<p className="dim" style={{ padding: "var(--s5)" }}>{`Loading ${runId}…`}</p>}
      >
        <RunPage key={`${runId}:${nonce}`} runId={runId} />
      </Suspense>
    </ViewPortal>
  );
}

export function AppShell() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const queryClient = useQueryClient();
  const onCompare = pathname === "/compare";
  const [nonce, setNonce] = useState(0);
  const dialogsOpen = useDialogs();
  const viewRef = useRef<HTMLElement>(null);

  // Callbacks handed to non-React code read the latest router state through this ref.
  const live = useRef({ navigate, pathname });
  useEffect(() => {
    live.current = { navigate, pathname };
  });

  // The callbacks only dereference `live` when invoked (from events), never during render.
  const shell = useMemo(
    () =>
      // eslint-disable-next-line react-hooks/refs
      createShell({
        navigate: (path) => void live.current.navigate(path),
        isHome: () => live.current.pathname === "/",
        remount: () => setNonce((n) => n + 1),
        refreshEndpointStatus: () =>
          void queryClient.invalidateQueries({ queryKey: ENDPOINT_STATUS_KEY }),
      }),
    [queryClient],
  );
  const { ctx, openNewRun, openEndpoints } = shell;

  useEffect(() => {
    const onNewRun = () => openNewRun();
    window.addEventListener("mc:new-run", onNewRun);
    return () => window.removeEventListener("mc:new-run", onNewRun);
  }, [openNewRun]);

  const value = useMemo(() => ({ viewRef, ctx, nonce }), [ctx, nonce]);

  return (
    <ShellContext value={value}>
      <a className="skip" href="#view">
        Skip to content
      </a>
      <header className="appbar">
        <a className="wordmark" href="#/">
          GliderBench <span>Mission Control</span>
        </a>
        <a className="btn quiet small" href="/brochure/" title="Open the GliderBench brochure">
          Brochure
        </a>
        <nav className="tabs" aria-label="Sections">
          <a id="tab-runs" href="#/" aria-current={onCompare ? undefined : "page"}>
            Runs
          </a>
          <a id="tab-compare" href="#/compare" aria-current={onCompare ? "page" : undefined}>
            Compare
          </a>
          <button id="tab-endpoints" type="button" onClick={() => openEndpoints()}>
            Endpoints
          </button>
        </nav>
        <EndpointStatusButton onClick={() => openEndpoints()} />
        <ThemeToggle />
        <button id="new-run" className="btn primary" type="button" onClick={() => openNewRun()}>
          New run
        </button>
      </header>
      <main id="view" tabIndex={-1} ref={viewRef}></main>
      <Toast />
      {dialogsOpen.newRun || dialogsOpen.endpoints ? (
        <Suspense fallback={null}>
          <DialogHost />
        </Suspense>
      ) : null}
      <Routes>
        <Route path="/" element={<HomeRoute />} />
        <Route path="/run/*" element={<RunRoute />} />
        <Route path="/compare" element={<CompareRoute />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </ShellContext>
  );
}
