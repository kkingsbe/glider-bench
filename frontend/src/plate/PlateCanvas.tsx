// The 3D view: a react-three-fiber canvas that draws on demand, the HTML labels over it, and the note for an empty home plate.
// Loaded lazily (PlateMount), so three.js and fiber stay out of the main bundle.

import { Canvas, type RootState } from "@react-three/fiber";
import { Component, useEffect, useRef, useState, type ReactNode } from "react";
import type { EventManager } from "@react-three/fiber";
import type { Api } from "../legacy/api.js";
import { PlateController } from "./controller";
import { PlateEnvContext, useTopic } from "./env";
import { PlateKit } from "./kit";
import { LabelSet } from "./labelSet";
import { Scene } from "./Scene";
import type { Plate, PlateDesign, PlateMode, PlateUpdate } from "./types";
import "./plate.css";

export interface PlateCanvasProps {
  api: Api;
  runId: string;
  mode: PlateMode;
  /** The box's own classes (its position and size). */
  className?: string;
  design?: PlateDesign | null;
  data?: PlateUpdate | null;
  /** The renderer is up: here is the plate to drive. */
  onReady?: (plate: Plate) => void;
  /** The box has its content (the canvas, or the note that says why not). */
  onShown?: () => void;
}

const WEBGL_MESSAGE = "3D view unavailable: this browser could not start WebGL";

class Guard extends Component<{ children: ReactNode; fallback: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(error: unknown) {
    console.warn("WebGL unavailable:", error);
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

/** Fiber's pointer events are not used: the canvas handles its own pointer, wheel and keys. */
const noEvents = (): EventManager<HTMLElement> => ({
  enabled: false,
  priority: 0,
  connected: undefined,
  handlers: undefined,
  connect: () => {},
  disconnect: () => {},
});

function Note({ text }: { text: string }) {
  return <div className="pl-note on">{text}</div>;
}

/** The note on an empty home plate; it follows the trails. */
function EmptyNote({ ctl }: { ctl: PlateController }) {
  useTopic(ctl, "trails");
  const on = !ctl.detail && ctl.empty;
  return (
    <div className={"pl-note pl-corner" + (on ? " on" : "")}>
      {on ? "No test flights yet. Their paths will draw here as they land." : ""}
    </div>
  );
}

export default function PlateCanvas({
  api,
  runId,
  mode,
  className,
  design,
  data,
  onReady,
  onShown,
}: PlateCanvasProps) {
  const [ctl] = useState(() => new PlateController({ api, runId, mode }));
  const [kit] = useState(() => new PlateKit());
  const [labels] = useState(() => new LabelSet());
  const [env] = useState(() => ({ ctl, kit, labels }));
  const latest = useRef({ onReady, onShown });
  useEffect(() => {
    latest.current = { onReady, onShown };
  });
  const detail = mode === "detail";

  const canvasEl = useRef<HTMLCanvasElement | null>(null);
  useEffect(() => {
    ctl.activate();
    return () => {
      ctl.deactivate();
      ctl.bindInvalidate(() => {});
      labels.clearAll();
      // Fiber frees the renderer and its context when the canvas unmounts, but the canvas element can outlive it (the context object
      // points back at it). Take it out of the page's tree so what holds it does not hold the whole detached page.
      const c = canvasEl.current;
      canvasEl.current = null;
      setTimeout(() => {
        if (ctl.isDisposed && c) {
          c.remove();
          c.width = c.height = 0;
        }
      }, 0);
    };
  }, [ctl, labels]);
  useEffect(() => {
    if (design !== undefined) ctl.update({ design });
  }, [ctl, design]);
  useEffect(() => {
    if (data) ctl.update(data);
  }, [ctl, data]);
  useEffect(() => {
    const onTheme = () => {
      kit.refreshPalette();
      ctl.requestRender();
    };
    window.addEventListener("themechange", onTheme);
    return () => window.removeEventListener("themechange", onTheme);
  }, [ctl, kit]);

  const created = (state: RootState) => {
    const c = state.gl.domElement;
    canvasEl.current = c;
    c.className = "pl-canvas" + (detail ? " grab" : "");
    c.setAttribute("role", "img");
    if (detail) {
      c.tabIndex = 0;
      c.setAttribute(
        "aria-label",
        "3D viewport. Drag to orbit, scroll to zoom, arrow keys to orbit.",
      );
    } else c.setAttribute("aria-label", "Test-flight paths over a metre rule");
    ctl.bindInvalidate(() => state.invalidate());
    // a page that was left before the view came up does not get it
    if (!ctl.isDisposed) latest.current.onReady?.(ctl);
    latest.current.onShown?.();
  };

  return (
    <div className={"plate3d" + (className ? ` ${className}` : "")}>
      <Guard
        fallback={<PlateFailed onShown={() => latest.current.onShown?.()} text={WEBGL_MESSAGE} />}
      >
        <Canvas
          frameloop="demand"
          flat
          dpr={[1, 2]}
          gl={{ antialias: true, alpha: false, powerPreference: "default" }}
          camera={{ fov: detail ? 40 : 26, near: 0.02, far: 600 }}
          resize={{ offsetSize: true, scroll: false, debounce: 0 }}
          events={noEvents}
          style={{ position: "absolute", inset: 0 }}
          onCreated={created}
        >
          <PlateEnvContext.Provider value={env}>
            <Scene />
          </PlateEnvContext.Provider>
        </Canvas>
      </Guard>
      <div className="pl-labels" ref={(el) => labels.mount(el)} />
      <EmptyNote ctl={ctl} />
    </div>
  );
}

function PlateFailed({ text, onShown }: { text: string; onShown: () => void }) {
  useEffect(onShown, [onShown]);
  return <Note text={text} />;
}
