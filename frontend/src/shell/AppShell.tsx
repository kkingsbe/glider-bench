import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate, useParams } from "react-router";
import { ENDPOINT_STATUS_KEY } from "../lib/endpointStatus";
import { createShell } from "./actions";
import { EndpointStatusButton } from "./EndpointStatusButton";
import { LegacyPage } from "./LegacyPage";
import { ShellContext } from "./ShellContext";
import { ThemeToggle } from "./ThemeToggle";
import { Toast } from "./Toast";

function RunRoute() {
  const { "*": runId } = useParams();
  return runId ? <LegacyPage kind="run" runId={runId} /> : <Navigate to="/" replace />;
}

export function AppShell() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const queryClient = useQueryClient();
  const [nonce, setNonce] = useState(0);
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
    const onNewRun = () => void openNewRun();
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
          <a id="tab-runs" href="#/" aria-current="page">
            Runs
          </a>
          <button id="tab-compare" type="button" disabled title="Compare arrives in Phase 2">
            Compare
          </button>
          <button id="tab-endpoints" type="button" onClick={() => void openEndpoints()}>
            Endpoints
          </button>
        </nav>
        <EndpointStatusButton onClick={() => void openEndpoints()} />
        <ThemeToggle />
        <button
          id="new-run"
          className="btn primary"
          type="button"
          onClick={() => void openNewRun()}
        >
          New run
        </button>
      </header>
      <main id="view" tabIndex={-1} ref={viewRef}></main>
      <Toast />
      <Routes>
        <Route path="/" element={<LegacyPage kind="home" />} />
        <Route path="/run/*" element={<RunRoute />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </ShellContext>
  );
}
