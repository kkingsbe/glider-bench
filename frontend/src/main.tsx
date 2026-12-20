import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { HashRouter } from "react-router";
import "./legacy/css/tokens.css";
import "./legacy/css/shell.css";
import "./legacy/css/home.css";
import "./legacy/css/run.css";
import { AppShell } from "./shell/AppShell";

if (!location.hash) history.replaceState(null, "", "#/");

const queryClient = new QueryClient();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <HashRouter>
        <AppShell />
      </HashRouter>
    </QueryClientProvider>
  </StrictMode>,
);
