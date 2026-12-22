import { useCallback, useEffect, useMemo, useState } from "react";
import type { Run } from "./types";

/** The question goes away by itself after this long, like the one before deleting. */
const ASK_MS = 6000;

export interface ClearQueue {
  /** The question is showing. It stays while the request is under way. */
  asking: boolean;
  /** The request is under way. */
  busy: boolean;
  /** How many runs the question is about; it follows the queue until it is confirmed. */
  count: number;
  ask: () => void;
  cancel: () => void;
  /** Removes the runs that are listed now. */
  confirm: () => Promise<void>;
}

/**
 * Clear queue, in two steps. It lives above the panels: the panel is replaced when the next run starts, and an open
 * question has to survive that. `remove` resolves once the runs list has been refreshed.
 */
export function useClearQueue(
  queued: readonly Run[],
  remove: (ids: string[]) => Promise<void>,
): ClearQueue {
  const [asked, setAsked] = useState(false);
  const [removing, setRemoving] = useState<number | null>(null);
  const busy = removing !== null;
  if (asked && !busy && queued.length < 2) setAsked(false); // one run left: its Remove will do
  useEffect(() => {
    if (!asked || busy) return;
    const t = setTimeout(() => setAsked(false), ASK_MS);
    return () => clearTimeout(t);
  }, [asked, busy]);

  const ask = useCallback(() => setAsked(true), []);
  const cancel = useCallback(() => setAsked(false), []);
  const confirm = useCallback(async () => {
    setRemoving(queued.length);
    try {
      await remove(queued.map((r) => r.run_id));
    } finally {
      setRemoving(null);
      setAsked(false);
    }
  }, [queued, remove]);
  const asking = asked && (busy || queued.length >= 2);
  const count = removing ?? queued.length;
  return useMemo(
    () => ({ asking, busy, count, ask, cancel, confirm }),
    [asking, busy, count, ask, cancel, confirm],
  );
}
