// Mounts the 3D view. The view (three.js, react-three-fiber and everything under plate/) is a lazy chunk: nothing of it is in the main bundle,
// and a page that never shows a plate never loads it.

import { Component, lazy, Suspense, type ReactNode } from "react";
import type { PlateCanvasProps } from "./PlateCanvas";

const PlateCanvas = lazy(() => import("./PlateCanvas"));

class ChunkGuard extends Component<
  { children: ReactNode; onFail: (e: unknown) => void },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(error: unknown) {
    console.warn("3D view unavailable:", error);
    this.props.onFail(error);
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

/** The 3D view in a box. `onFail` runs when the view's code could not be loaded (offline). */
export function PlateMount({
  onFail,
  ...props
}: PlateCanvasProps & { onFail: (e: unknown) => void }) {
  return (
    <ChunkGuard onFail={onFail}>
      <Suspense fallback={null}>
        <PlateCanvas {...props} />
      </Suspense>
    </ChunkGuard>
  );
}
