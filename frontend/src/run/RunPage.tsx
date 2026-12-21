import { useEffect, useState } from "react";
import { runTitle } from "../lib/routes";
import { useShell } from "../shell/ShellContext";
import { RunView } from "./RunView";
import { BackIcon } from "./icons";
import type { RunState } from "./types";
import s from "./RunPage.module.css";

type Load =
  | { kind: "loading" }
  | { kind: "ready"; state: RunState }
  | { kind: "error"; missing: boolean; message: string };

/**
 * Run detail page, #/run/<id>: header, agent trace (left), 3D viewport and dock (right).
 * The page restarts when the run id changes or the shell re-mounts it (it is keyed by both).
 */
export default function RunPage({ runId }: { runId: string }) {
  const { ctx, viewRef } = useShell();
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    document.title = runTitle(runId);
    viewRef.current?.focus({ preventScroll: true });
  }, [runId, viewRef]);

  useEffect(() => {
    let cancelled = false;
    ctx.api.state(runId).then(
      (state) => {
        if (!cancelled) setLoad({ kind: "ready", state });
      },
      (e: unknown) => {
        if (cancelled) return;
        const status =
          e && typeof e === "object" && "status" in e ? (e as { status: number }).status : 0;
        const message = e instanceof Error ? e.message : "";
        setLoad({ kind: "error", missing: status === 404, message });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [ctx, runId, attempt]);

  const loading = <p className="dim">{`Loading ${runId}…`}</p>;
  let body;
  if (load.kind === "loading") {
    body = <div className={s.state}>{loading}</div>;
  } else if (load.kind === "error") {
    body = (
      <div className={s.state}>
        <h2>{load.missing ? "Run not found" : "Can't load this run"}</h2>
        <p className="dim">
          {load.missing
            ? `There is no run called ${runId}. It may have been removed, or the id is mistyped.`
            : load.message || "Mission Control did not answer."}
        </p>
        <div className={s.stateActions}>
          <a className="btn" href="#/">
            <BackIcon />
            <span>Back to runs</span>
          </a>
          {!load.missing && (
            <button
              className="btn primary"
              type="button"
              onClick={() => {
                setLoad({ kind: "loading" });
                setAttempt((n) => n + 1);
              }}
            >
              Try again
            </button>
          )}
        </div>
      </div>
    );
  } else {
    body = <RunView runId={runId} initial={load.state} />;
  }
  return (
    <div className={`rd ${s.rd}`} aria-busy={load.kind === "loading" ? "true" : undefined}>
      {body}
    </div>
  );
}
