// Types of the 3D view: its public API (what the run page and the home panel call), its state, and the wire shapes it reads.

import type { LiveDesign } from "../home/types";
import type { Paths, PlateView, Replay, ReplayFrame } from "../run/types";

export type PlateMode = "detail" | "home";
export type CameraName = "chase" | "orbit" | "side" | "top";
export type Vec3 = readonly [number, number, number];

/** A replay frame with the pose quaternion (FLU to Earth Z-up). */
export interface PlateFrame extends ReplayFrame {
  qw: number;
  qx: number;
  qy: number;
  qz: number;
}

export interface MeshBoom {
  name?: string;
  start: number[];
  end: number[];
  radius?: number;
  material?: string;
}
export interface MeshPod {
  axis: number[];
  centroid: number[];
  max_diameter_m?: number;
  length_m?: number;
}
export interface MeshPanel {
  component?: string;
  surface?: string;
  side?: string;
  quad?: number[][];
  spar?: number[][];
  normal?: number[];
}
/** The airframe as the server draws it: booms, pods and quad panels in the FRD body frame. */
export interface MeshSpec {
  name?: string;
  booms?: MeshBoom[];
  pods?: MeshPod[];
  panels?: MeshPanel[];
  joints?: number[][];
  cg_m?: number[];
}

export interface BreakEvent {
  t: number;
  component: string | null;
  detached: string[];
}

/** A flight payload as the 3D view reads it. */
export interface PlateReplay extends Replay {
  frames: PlateFrame[];
  mesh?: MeshSpec | null;
  events?: unknown;
  wind_probes?: number[][][];
}

export interface BreakAt {
  x: number;
  z: number;
  t: number | null;
  component?: string | null;
}

/** One test flight as a trail: x and altitude points plus where it broke. */
export interface TrailFlight {
  index: number;
  wind: string;
  x_land_m: number;
  structural_failure?: boolean;
  break_component?: string | null;
  break_index?: number | null;
  points: [number, number][];
  breakAt: BreakAt | null;
  /** Points come from the full telemetry, not the paths summary. */
  fromFetch?: boolean;
  fetching?: boolean;
  fetchFailed?: boolean;
}

export interface FlightIn {
  index: number;
  wind: string;
  x_land_m: number;
  structural_failure?: boolean;
  break_component?: string | null;
  break_index?: number | null;
  points?: [number, number][];
}

export interface PlateDesign {
  mesh?: unknown;
  cg_m?: number[] | null;
}

export interface PlateUpdate {
  paths?: Paths;
  design?: PlateDesign | LiveDesign | null;
  flights?: readonly FlightIn[];
}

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

/** What the page calls on the 3D view. */
export interface Plate {
  update: (u: PlateUpdate) => void;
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
}
