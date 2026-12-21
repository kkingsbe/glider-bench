import { useEffect, useReducer } from "react";

/** Re-renders its component every `ms`, so a clock-driven text stays current. Keep it in a leaf component. */
export function useTick(ms: number, active = true): void {
  const [, bump] = useReducer((n: number) => n + 1, 0);
  useEffect(() => {
    if (!active) return;
    const id = setInterval(bump, ms);
    return () => clearInterval(id);
  }, [ms, active]);
}
