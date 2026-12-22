// Types of the 3D view: its public API (what the run page and the home panel call), its state, and the wire shapes it reads.

import type { LiveDesign } from "../home/types";
import type { FlightSet, Paths, PlateView, Replay, ReplayFrame } from "../run/types";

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

// The airframe as parts (`mission_control/airframe.py` writes them). Points are metres in the FRD body frame.

/** A section outline on a unit chord. x runs 0 (leading edge) to 1; either end may be blunt. */
export interface Outline {
  x: number[];
  upper: number[];
  lower: number[];
}
export interface Station {
  le: number[];
  te: number[];
  /** Toward the upper face, perpendicular to the chord. Longer than 1 at a mitred joint, so the skin keeps its thickness. */
  up: number[];
  /** Key into the mesh's `outlines`. */
  outline: string;
  /** The chord range covered here, 0 to 1 when missing. */
  x0?: number;
  x1?: number;
  /** The surface runs on past this station, so there is no end face. */
  joined?: boolean;
}
export type PartGeometry =
  | {
      shape: "loft";
      a: Station;
      b: Station;
      /** Moved inward from the outline. */
      inset_m?: number;
      /** Turned about a line at this chord fraction; positive moves the trailing edge toward the lower face. */
      hinge?: { x: number; deflection_deg: number };
    }
  | {
      shape: "rib";
      a: Station;
      b: Station;
      /** Positions from a (0) to b (1). */
      at: number[];
      thickness_m: number;
      inset_m?: number;
    }
  | {
      shape: "bar";
      start: number[];
      end: number[];
      /** The height is measured along this. */
      up: number[];
      section: "rect" | "round";
      width_m: number;
      height_m: number;
      /** null: solid. */
      wall_thickness_m: number | null;
    }
  | { shape: "ellipsoid"; center: number[]; axis: number[]; length_m: number; diameter_m: number }
  | { shape: "sphere"; center: number[]; radius_m: number };

export type PartRole =
  | "shell"
  | "covering"
  | "core"
  | "sheeting"
  | "sheet"
  | "tab"
  | "member"
  | "pod"
  | "rib"
  | "strip"
  | "spar"
  | "dbox"
  | "ballast"
  | "joint";

/** A line of the parts list. Its mass is the simulator's own, summed over its components. */
export interface PartRow {
  id: string;
  label: string;
  kind: "surface" | "member" | "pod" | "ballast" | "joints";
  detail: string;
  /** Main material first. */
  materials: string[];
  mass_kg: number;
  components: string[];
}

export interface AirframePart {
  id: string;
  /** The simulator's component id, as break events name it. */
  component: string;
  role: PartRole;
  /** Visible from outside, or only inside another part. */
  layer: "outside" | "inside";
  /** A stock, shell or covering name from the design file. */
  material: string;
  geometry: PartGeometry;
}

/** The airframe as the server draws it: booms, pods and quad panels in the FRD body frame. */
export interface MeshSpec {
  name?: string;
  booms?: MeshBoom[];
  pods?: MeshPod[];
  panels?: MeshPanel[];
  joints?: number[][];
  cg_m?: number[];
  /** The true shapes. Missing from an older server: the booms, pods and panels above are drawn instead. */
  parts?: AirframePart[];
  outlines?: Record<string, Outline>;
  /** Every component is in exactly one row. */
  rows?: PartRow[];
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

/** One flight as a trail: x and altitude points plus where it broke. */
export interface TrailFlight {
  index: number;
  wind: string;
  /** Held-out flights only. */
  regime?: string;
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
  regime?: string;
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
  heldOut?: readonly FlightIn[];
}

export interface PlateState {
  available: boolean;
  view: PlateView;
  camera: CameraName;
  autoRotate: boolean;
  /** Set for the Model view; the other views ignore it. */
  xray: boolean;
  wind: boolean;
  playing: boolean;
  speed: number;
  frameIdx: number;
  frameCount: number;
  /** The set the trails and `flightIndex` belong to. */
  flightSet: FlightSet;
  flightIndex: number | null;
  loading: boolean;
  /** The flight being loaded. */
  loadingIndex: number | null;
  /** How many of the set's flights have a path to draw. */
  drawn: number;
  replay: Replay | null;
}

export interface ShowFlightOptions {
  /** Default: the set on screen. */
  set?: FlightSet;
  view?: PlateView;
  keepView?: boolean;
}

/** What the page calls on the 3D view. */
export interface Plate {
  update: (u: PlateUpdate) => void;
  showFlight: (index: number, opts?: ShowFlightOptions) => Promise<Replay | null>;
  /** Show the other set's trails, with none of its flights loaded yet. */
  setFlightSet: (set: FlightSet) => void;
  setView: (view: PlateView) => void;
  getState: () => PlateState;
  on(ev: "state", cb: (s: PlateState) => void): () => void;
  on(ev: "view", cb: (v: PlateView) => void): () => void;
  on(ev: "flight", cb: (payload: Replay) => void): () => void;
  on(ev: "error", cb: (e: unknown) => void): () => void;
  onFrame: (cb: (i: number, f: ReplayFrame, rep: Replay) => void) => () => void;
  setCamera: (name: CameraName) => void;
  setAutoRotate: (on: boolean) => void;
  setXray: (on: boolean) => void;
  /** Pick out these simulator components in the Model view and fade the rest; null ends it. */
  highlight: (components: readonly string[] | null) => void;
  resetView: () => void;
  setWind: (on: boolean) => void;
  play: () => void;
  pause: () => void;
  toggle: () => void;
  restart: () => void;
  seek: (i: number) => void;
  setSpeed: (x: number | string) => void;
}
