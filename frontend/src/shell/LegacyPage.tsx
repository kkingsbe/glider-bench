import { useEffect } from "react";
import { HOME_TITLE, runTitle } from "../lib/routes";
import type { LegacyMount } from "../legacyTypes";
import { useShell } from "./ShellContext";

type Props = { kind: "home" } | { kind: "run"; runId: string };

const FAILED_COPY = {
  home: "The runs page module could not be loaded.",
  run: "The run page module could not be loaded.",
} as const;

async function loadMount(kind: Props["kind"]): Promise<LegacyMount> {
  const mod = kind === "run" ? await import("../legacy/run.js") : await import("../legacy/home.js");
  return mod.mount;
}

/**
 * Hosts an un-ported page. It renders nothing itself: the legacy module draws into the shell's
 * real `main#view`, and its cleanup runs on route change or unmount.
 */
export function LegacyPage(props: Props) {
  const { viewRef, ctx, nonce } = useShell();
  const kind = props.kind;
  const runId = props.kind === "run" ? props.runId : null;

  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    let cancelled = false; // set on cleanup: a newer navigation must win over a slow import
    let cleanup: (() => void) | null = null;

    document.title = runId === null ? HOME_TITLE : runTitle(runId);
    view.replaceChildren();

    loadMount(kind).then(
      (mount) => {
        if (cancelled) return;
        const fn = mount(view, runId === null ? {} : { runId }, ctx);
        cleanup = typeof fn === "function" ? fn : null;
        if (kind === "run") view.focus({ preventScroll: true });
      },
      (e: unknown) => {
        console.error(e);
        if (cancelled) return;
        view.innerHTML = `<div class="page-note"><h2>This page failed to load</h2><p class="dim">${FAILED_COPY[kind]} Reload to try again.</p></div>`;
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
  }, [kind, runId, nonce, ctx, viewRef]);

  return null;
}
