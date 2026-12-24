import { useEffect, useState } from "react";

/** The setup (`data-mg`) an event happened on, or null. */
export function setupAt(target: EventTarget | null): string | null {
  const el = target instanceof Element ? target.closest<HTMLElement>("[data-mg]") : null;
  return el?.dataset.mg ?? null;
}

export interface Marked {
  /** The setup under the pointer or the focus, or the one tapped. */
  pointed: string | null;
  /** The setup held marked until it is let go. The class on show may not have it. */
  kept: string | null;
  keep: (setup: string | null) => void;
}

/**
 * The passing mark and the kept one. Listening on the document lets a tap or a focus anywhere else
 * clear the passing mark, without a tap's own pointerleave doing so. Only `keep` and Escape change
 * the kept one.
 */
export function useMarked(): Marked {
  const [pointed, setPointed] = useState<string | null>(null);
  const [kept, keep] = useState<string | null>(null);
  useEffect(() => {
    const events = ["pointerover", "focusin", "click"] as const;
    const mark = (e: Event) => setPointed(setupAt(e.target));
    const release = (e: KeyboardEvent) => {
      // A list or a dialog uses Escape to close itself, not to let go of the mark behind it.
      const inside = e.target instanceof Element && e.target.closest("select, dialog");
      if (e.key === "Escape" && !e.defaultPrevented && !inside) keep(null);
    };
    for (const ev of events) document.addEventListener(ev, mark);
    document.addEventListener("keydown", release);
    return () => {
      for (const ev of events) document.removeEventListener(ev, mark);
      document.removeEventListener("keydown", release);
    };
  }, []);
  return { pointed, kept, keep };
}
