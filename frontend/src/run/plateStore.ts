// The bridge between the 3D view (plate/) and the React components that show and drive it.
// The plate pushes events; this keeps the latest snapshot for `useSyncExternalStore`. The replay frame has its own subscription,
// because it changes every animation frame while a flight plays and only the HUD, the play bar and the telemetry cursor read it.

import { useSyncExternalStore } from "react";
import { ApiError } from "../lib/api";
import type { Plate, PlateState } from "../plate/types";
import type { PlateView } from "./types";

/** What the controls show before the 3D view has loaded (or when it never does). */
export const NO_PLATE: PlateState = {
  available: false,
  view: "model",
  camera: "chase",
  autoRotate: false,
  xray: false,
  wind: true,
  playing: false,
  speed: 1,
  frameIdx: 0,
  frameCount: 0,
  flightSet: "test",
  flightIndex: null,
  loading: false,
  loadingIndex: null,
  drawn: 0,
  replay: null,
};

/** What went wrong with loading a flight. A 409 is the server's own sentence on why a held-out flight can't be shown. */
const failureWords = (e: unknown): string =>
  e instanceof ApiError && e.status === 409 ? e.message : "Could not load that flight.";

type Listener = () => void;

export class PlateStore {
  plate: Plate | null = null;
  private snap: PlateState = NO_PLATE;
  private frame = 0;
  private error = "";
  private readonly stateL = new Set<Listener>();
  private readonly frameL = new Set<Listener>();
  private readonly viewL = new Set<(v: PlateView) => void>();
  private off: (() => void)[] = [];

  readonly subscribeState = (l: Listener) => {
    this.stateL.add(l);
    return () => void this.stateL.delete(l);
  };
  readonly subscribeFrame = (l: Listener) => {
    this.frameL.add(l);
    return () => void this.frameL.delete(l);
  };
  readonly getSnap = (): PlateState => this.snap;
  readonly getFrame = (): number => this.frame;
  readonly getError = (): string => this.error;
  /** The plate changed the view itself (a flight loaded, a pending replay arrived). */
  onView(l: (v: PlateView) => void): () => void {
    this.viewL.add(l);
    return () => void this.viewL.delete(l);
  }

  private emitState() {
    this.stateL.forEach((l) => l());
  }

  /** Takes a ready plate in and listens to it. */
  attach(plate: Plate): void {
    this.plate = plate;
    this.snap = plate.getState();
    this.frame = this.snap.frameIdx;
    this.off = [
      plate.on("state", (s) => {
        this.snap = s;
        this.emitState();
      }),
      plate.on("view", (v) => this.viewL.forEach((l) => l(v))),
      plate.on("error", (e) => {
        this.error = failureWords(e);
        this.emitState();
      }),
      plate.onFrame((i) => {
        this.frame = i;
        this.frameL.forEach((l) => l());
      }),
    ];
    this.emitState();
  }

  detach(): void {
    this.off.forEach((f) => f());
    this.off = [];
    this.plate = null;
    this.snap = NO_PLATE;
    this.frame = 0;
    this.error = "";
    this.emitState();
  }

  /** A flight is being loaded: a failure shown for the last one is over. */
  clearError(): void {
    if (!this.error) return;
    this.error = "";
    this.emitState();
  }
}

export const usePlateSnap = (store: PlateStore): PlateState =>
  useSyncExternalStore(store.subscribeState, store.getSnap);
export const usePlateFrame = (store: PlateStore): number =>
  useSyncExternalStore(store.subscribeFrame, store.getFrame);
/** Why the last flight asked for could not be loaded, or "". */
export const usePlateError = (store: PlateStore): string =>
  useSyncExternalStore(store.subscribeState, store.getError);
