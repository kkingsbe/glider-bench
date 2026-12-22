import { useEffect, useState } from "react";

/** The setup (`data-mg`) an event happened on, or null. */
export function setupAt(target: EventTarget | null): string | null {
  const el = target instanceof Element ? target.closest<HTMLElement>("[data-mg]") : null;
  return el?.dataset.mg ?? null;
}

/**
 * The setup that is pointed at, focused or tapped, wherever on the page it is shown. Listening on
 * the document lets a tap or a focus anywhere else clear it, without a tap's own pointerleave doing so.
 */
export function useLitSetup(): string | null {
  const [lit, setLit] = useState<string | null>(null);
  useEffect(() => {
    const events = ["pointerover", "focusin", "click"] as const;
    const mark = (e: Event) => setLit(setupAt(e.target));
    for (const ev of events) document.addEventListener(ev, mark);
    return () => {
      for (const ev of events) document.removeEventListener(ev, mark);
    };
  }, []);
  return lit;
}
