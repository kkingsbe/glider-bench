import { createContext, useContext, type RefObject } from "react";
import type { LegacyCtx } from "../legacyTypes";

export interface ShellValue {
  /** The real `main#view` element legacy pages mount into. */
  viewRef: RefObject<HTMLElement | null>;
  ctx: LegacyCtx;
  /** Bumped by `ctx.navigate(currentHash)` to re-mount the page. */
  nonce: number;
}

export const ShellContext = createContext<ShellValue | null>(null);

export function useShell(): ShellValue {
  const v = useContext(ShellContext);
  if (!v) throw new Error("useShell outside AppShell");
  return v;
}
