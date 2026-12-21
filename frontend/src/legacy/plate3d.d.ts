import type { Api } from "./api.js";
import type { LiveDesign, PathsData } from "../home/types";
import type { PlateView, Replay, ReplayFrame } from "../run/types";

export interface PlateUpdate {
  paths?: PathsData;
  design?: LiveDesign;
  flights?: PathsData["flights"];
}

export type CameraName = "chase" | "orbit" | "side" | "top";

export interface PlateState {
  available: boolean;
  view: PlateView;
  camera: CameraName;
  autoRotate: boolean;
  wind: boolean;
  playing: boolean;
  speed: number;
  frameIdx: number;
  frameCount: number;
  flightIndex: number | null;
  loading: boolean;
  replay: Replay | null;
}

export interface ShowFlightOptions {
  view?: PlateView;
  keepView?: boolean;
}

export interface Plate {
  update: (u: PlateUpdate) => void;
  dispose: () => void;
  showFlight: (index: number, opts?: ShowFlightOptions) => Promise<Replay | null>;
  setView: (view: PlateView) => void;
  getState: () => PlateState;
  on(ev: "state", cb: (s: PlateState) => void): () => void;
  on(ev: "view", cb: (v: PlateView) => void): () => void;
  on(ev: "flight", cb: (payload: Replay) => void): () => void;
  on(ev: "error", cb: (e: unknown) => void): () => void;
  onFrame: (cb: (i: number, f: ReplayFrame, rep: Replay) => void) => () => void;
  setCamera: (name: CameraName) => void;
  setAutoRotate: (on: boolean) => void;
  resetView: () => void;
  setWind: (on: boolean) => void;
  play: () => void;
  pause: () => void;
  toggle: () => void;
  restart: () => void;
  seek: (i: number) => void;
  setSpeed: (x: number | string) => void;
  resize: () => void;
}

export function createPlate(
  container: HTMLElement,
  opts?: { api: Api; runId: string; mode?: string },
): Promise<Plate | undefined>;
