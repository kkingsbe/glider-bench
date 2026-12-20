import { useEffect } from "react";
import { runTitle } from "../lib/routes";
import type { LegacyMount } from "../legacyTypes";
import { useShell } from "./ShellContext";

interface Props {
  runId: string;
}

async function loadMount(): Promise<LegacyMount> {
  const mod = await import("../legacy/run.js");
  return mod.mount;
}

/**
 * Hosts the run page, the one page not yet ported. It renders nothing itself: the legacy module draws into the shell's
 * real `main#view`, and its cleanup runs on route change or unmount.
 */
export function LegacyPage(props: Props) {
  const { viewRef, ctx, nonce } = useShell();
  const runId = props.runId;

  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    let cancelled = false; // set on cleanup: a newer navigation must win over a slow import
    let cleanup: (() => void) | null = null;

    document.title = runTitle(runId);
    view.replaceChildren();

    loadMount().then(
      (mount) => {
        if (cancelled) return;
        const fn = mount(view, { runId }, ctx);
        cleanup = typeof fn === "function" ? fn : null;
        view.focus({ preventScroll: true });
      },
      (e: unknown) => {
        console.error(e);
        if (cancelled) return;
        view.innerHTML = `<div class="page-note"><h2>This page failed to load</h2><p class="dim">The run page module could not be loaded. Reload to try again.</p></div>`;
      },
    );

    return () => {
      cancelled = true;
      if (cleanup) {
        try {
          cleanup();
        } catch (e) {
          console.error(e);
        }
        cleanup = null;
      }
    };
  }, [runId, nonce, ctx, viewRef]);

  return null;
}
