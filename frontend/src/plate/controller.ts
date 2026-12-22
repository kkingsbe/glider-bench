// The 3D view's state and behaviour, apart from the canvas: which view and camera, the playback clock, the orbit cameras, the test-flight data
// (trails, the loaded flight), and the events the page listens to. It holds no three.js objects. The scene components read it and subscribe to
// its topics; per-frame work (the clock, the pose) reaches three objects through plain callbacks, never through React state.

import type { Api } from "../lib/api";
import type { FlightSet, Replay, ReplayFrame, PlateView } from "../run/types";
import { advanceClock, clampFrame } from "./playback";
import { meshSignature } from "./frames";
import {
  distRange,
  dragOrbit,
  keyOrbit,
  newOrbits,
  panOrbit,
  resetOrbits,
  seedOrbit,
  wheelOrbit,
  type Orbit,
} from "./orbit";
import {
  breakEvents,
  computeGeo,
  needsDetails,
  normaliseTrails,
  trailFromPayload,
  type Geo,
} from "./trailData";
import type {
  BreakEvent,
  CameraName,
  FlightIn,
  MeshSpec,
  Plate,
  PlateDesign,
  PlateFrame,
  PlateMode,
  PlateReplay,
  PlateState,
  PlateUpdate,
  ShowFlightOptions,
  TrailFlight,
  Vec3,
} from "./types";
import type { Paths } from "../run/types";

/** What the scene components subscribe to. A topic's version moves when the data behind it changed. */
export type Topic = "view" | "glider" | "geo" | "trails" | "strobes" | "ribbons" | "selection";

export interface GliderKey {
  spec: MeshSpec | null;
  cg: readonly number[] | null;
  origin: "cg" | "stage";
  glyph: boolean;
  sig: string;
}

/** The frame on screen, with the flight it belongs to. */
export interface Pose {
  i: number;
  f: PlateFrame;
  rep: PlateReplay;
}
/** Called whenever the scene must be posed again: a new frame, a new view. `null` before a flight is loaded. */
export type PoseListener = (pose: Pose | null) => void;

const MAX_PARALLEL_FETCHES = 3;
const VIEWS: PlateView[] = ["model", "replay", "exposure"];
const CAMERAS: CameraName[] = ["chase", "orbit", "side", "top"];

interface Mutable {
  view: PlateView;
  camera: CameraName;
  autoRotate: boolean;
  xray: boolean;
  wind: boolean;
  playing: boolean;
  speed: number;
  replay: PlateReplay | null;
  flightSet: FlightSet;
  flightIndex: number | null;
  frameIdx: number;
  simTime: number;
  loading: boolean;
  loadingIndex: number | null;
  design: PlateDesign | null;
  paths: Paths | null;
  flights: readonly FlightIn[];
  dragging: boolean;
}

export class PlateController implements Plate {
  readonly mode: PlateMode;
  readonly detail: boolean;
  readonly runId: string;
  private readonly api: Api;
  readonly reducedMotion: boolean;

  readonly S: Mutable;
  readonly orbit = newOrbits();
  geo: Geo = { xMin: 0, xMax: 35, maxAlt: 5, ref: null };
  private readonly trailSets: Record<FlightSet, TrailFlight[]> = { test: [], held_out: [] };
  /** The frames' break events of the loaded flight. */
  breaks: BreakEvent[] = [];
  /** Home: the latest flight in full, for the strobes. */
  strobePayload: PlateReplay | null = null;
  gliderKey: GliderKey = { spec: null, cg: null, origin: "cg", glyph: true, sig: "" };
  /** The next camera step jumps to its target instead of easing. */
  camSnap = true;
  /** The page sets the pointer's drag mode. */
  dragPan = false;
  /** The last frame was busy: the next one has a real dt. */
  lastBusy = false;
  /** Set by the canvas: draw a frame. */
  invalidate: () => void = () => {};

  private disposed = true;
  private pendingView: PlateView | null = null;
  private loadToken = 0;
  private fetchQueue = 0;
  private strobeIdx = -1;
  private trailSig = "";
  private groundSig = "";
  private lastSig = { paths: "", design: "", flights: "", heldOut: "[]" };
  private readonly flightCache = new Map<string, Promise<PlateReplay>>();
  private readonly listeners = {
    state: new Set<(s: PlateState) => void>(),
    view: new Set<(v: PlateView) => void>(),
    flight: new Set<(r: Replay) => void>(),
    error: new Set<(e: unknown) => void>(),
  };
  private readonly frameCbs = new Set<(i: number, f: ReplayFrame, rep: Replay) => void>();
  private readonly poseCbs = new Set<PoseListener>();
  private readonly topicL = new Map<Topic, Set<() => void>>();
  private readonly versions: Record<Topic, number> = {
    view: 0,
    glider: 0,
    geo: 0,
    trails: 0,
    strobes: 0,
    ribbons: 0,
    selection: 0,
  };
  private sceneL = new Set<() => void>();
  private sceneVersion = 0;
  private lit: ReadonlySet<string> | null = null;

  constructor(opts: { api: Api; runId: string; mode?: PlateMode }) {
    this.api = opts.api;
    this.runId = opts.runId;
    this.mode = opts.mode ?? "detail";
    this.detail = this.mode === "detail";
    this.reducedMotion =
      typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.S = {
      view: this.detail ? "model" : "exposure",
      camera: "chase",
      autoRotate: this.detail && !this.reducedMotion,
      xray: false,
      wind: true,
      playing: true,
      speed: 1,
      replay: null,
      flightSet: "test",
      flightIndex: null,
      frameIdx: 0,
      simTime: 0,
      loading: false,
      loadingIndex: null,
      design: null,
      paths: null,
      flights: [],
      dragging: false,
    };
  }

  // ---------------------------------------------------------------- lifecycle

  /** The view is on screen: updates and loads are welcome. (React may run an effect twice in development, so this can follow a `deactivate`.) */
  activate(): void {
    this.disposed = false;
  }
  /** The view is gone: late answers are dropped, and nothing is kept. */
  deactivate(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.loadToken++;
    this.listeners.state.clear();
    this.listeners.view.clear();
    this.listeners.flight.clear();
    this.listeners.error.clear();
    this.frameCbs.clear();
    this.poseCbs.clear();
    this.flightCache.clear();
  }
  get isDisposed(): boolean {
    return this.disposed;
  }

  // ---------------------------------------------------------------- events and topics

  on(ev: "state", cb: (s: PlateState) => void): () => void;
  on(ev: "view", cb: (v: PlateView) => void): () => void;
  on(ev: "flight", cb: (payload: Replay) => void): () => void;
  on(ev: "error", cb: (e: unknown) => void): () => void;
  on(ev: "state" | "view" | "flight" | "error", cb: (a: never) => void): () => void {
    const set = this.listeners[ev] as Set<(a: never) => void>;
    set.add(cb);
    return () => void set.delete(cb);
  }
  private fire<T>(set: ReadonlySet<(a: T) => void>, arg: T): void {
    for (const cb of [...set]) {
      try {
        cb(arg);
      } catch (e) {
        console.error(e);
      }
    }
  }
  onFrame = (cb: (i: number, f: ReplayFrame, rep: Replay) => void): (() => void) => {
    this.frameCbs.add(cb);
    return () => void this.frameCbs.delete(cb);
  };
  /** Scene parts that pose themselves from the frame on screen (the glider, the ribbons, the wind). */
  onPose(cb: PoseListener): () => void {
    this.poseCbs.add(cb);
    return () => void this.poseCbs.delete(cb);
  }

  subscribe(topic: Topic): (l: () => void) => () => void {
    return (l) => {
      let set = this.topicL.get(topic);
      if (!set) this.topicL.set(topic, (set = new Set()));
      set.add(l);
      return () => void set.delete(l);
    };
  }
  version(topic: Topic): () => number {
    return () => this.versions[topic];
  }
  private bump(topic: Topic): void {
    this.versions[topic]++;
    this.topicL.get(topic)?.forEach((l) => l());
    this.sceneVersion++;
    this.sceneL.forEach((l) => l());
  }
  /** One subscription for "anything in the scene's data changed". */
  readonly subscribeScene = (l: () => void): (() => void) => {
    this.sceneL.add(l);
    return () => void this.sceneL.delete(l);
  };
  readonly getSceneVersion = (): number => this.sceneVersion;

  /** The canvas hands over its way to ask for a frame (or takes it back). */
  bindInvalidate(fn: () => void): void {
    this.invalidate = fn;
  }
  /** The stage changed size or the camera was reset: the next camera step jumps instead of easing. */
  snapCamera(): void {
    this.camSnap = true;
  }
  /** The frame just drawn was (not) animating: the next one has a real dt only after a busy one. */
  endFrame(busy: boolean): void {
    this.lastBusy = busy;
  }

  requestRender(): void {
    if (!this.disposed) this.invalidate();
  }

  // ---------------------------------------------------------------- state

  getState = (): PlateState => ({
    available: true,
    view: this.S.view,
    camera: this.S.camera,
    autoRotate: this.S.autoRotate,
    xray: this.S.xray,
    wind: this.S.wind,
    playing: this.S.playing,
    speed: this.S.speed,
    frameIdx: this.S.frameIdx,
    frameCount: this.S.replay?.frames ? this.S.replay.frames.length : 0,
    flightSet: this.S.flightSet,
    flightIndex: this.S.flightIndex,
    loading: this.S.loading,
    loadingIndex: this.S.loadingIndex,
    drawn: this.trails.filter((t) => t.points.length > 1).length,
    replay: this.S.replay,
  });
  private emitState(): void {
    this.fire(this.listeners.state, this.getState());
  }

  /** The trails of the set on screen. */
  get trails(): TrailFlight[] {
    return this.trailSets[this.S.flightSet];
  }

  /** Home plate with no flights yet shows a note. */
  get empty(): boolean {
    return !this.trails.length;
  }

  /** The frame on screen, or null before a flight is loaded. */
  currentFrame(): PlateFrame | null {
    const rep = this.S.replay;
    return rep && rep.frames.length ? (rep.frames[this.S.frameIdx] ?? null) : null;
  }

  // ---------------------------------------------------------------- glider key

  private currentSpec(): MeshSpec | null {
    const design = this.S.design?.mesh as MeshSpec | undefined;
    if (this.S.view === "model" || !this.S.replay) return design ?? null;
    return this.S.replay.mesh || design || null;
  }
  private syncGlider(): void {
    const spec = this.currentSpec();
    const cg = this.S.design?.cg_m;
    const wantCg = this.S.view === "model" ? cg || null : null;
    const origin = this.S.view === "model" ? "stage" : "cg";
    const sig = `${meshSignature(spec)}|${origin}|${wantCg ? wantCg.join(",") : ""}${spec ? "" : "|glyph"}`;
    if (sig === this.gliderKey.sig) return;
    this.lit = null; // it named parts of the glider that is going
    this.gliderKey = { spec, cg: wantCg, origin, glyph: this.S.view !== "model", sig };
    this.bump("glider");
  }

  // ---------------------------------------------------------------- flights

  private getFlight(index: number, set: FlightSet = "test"): Promise<PlateReplay> {
    const key = `${set}:${index}`;
    let p = this.flightCache.get(key);
    if (!p) {
      const asked =
        set === "test" ? this.api.flight(this.runId, index) : this.api.heldOut(this.runId, index);
      p = Promise.resolve(asked as Promise<unknown>)
        .then((r) => r as PlateReplay)
        .catch((e: unknown) => {
          this.flightCache.delete(key);
          throw e;
        });
      this.flightCache.set(key, p);
    }
    return p;
  }

  /**
   * Fetch full telemetry only where the paths summary is not enough: no paths at all, or a break. Test flights only: a held-out flight
   * that was not saved would have to be flown again, which waits until the reader opens it.
   */
  private ensureDetails(): void {
    for (const t of this.trailSets.test) {
      if (!needsDetails(t, !!this.S.paths) || t.fetching || this.fetchQueue >= MAX_PARALLEL_FETCHES)
        continue;
      t.fetching = true;
      this.fetchQueue++;
      this.getFlight(t.index)
        .then((payload) => {
          if (this.disposed) return;
          this.fillTrail("test", t.index, payload);
        })
        .catch(() => {
          t.fetching = false;
          t.fetchFailed = true;
        })
        .finally(() => {
          this.fetchQueue--;
          if (!this.disposed) this.ensureDetails();
        });
    }
  }

  /** Give a flight the path of its full telemetry. */
  private fillTrail(set: FlightSet, index: number, payload: PlateReplay): void {
    const trails = this.trailSets[set];
    const slot = trails.findIndex((t) => t.index === index);
    if (slot < 0) return;
    trails[slot] = { ...trailFromPayload(trails[slot]!, payload), fromFetch: true };
    if (set === this.S.flightSet) this.refresh(true);
  }

  private ensureStrobes(): void {
    if (this.detail || !this.trails.length) return;
    const latest = this.trails[this.trails.length - 1]!.index;
    if (latest === this.strobeIdx) return;
    this.strobeIdx = latest;
    this.getFlight(latest)
      .then((p) => {
        if (this.disposed || this.strobeIdx !== latest) return;
        this.strobePayload = p;
        this.bump("strobes");
        this.requestRender();
      })
      .catch(() => {});
  }

  /** The flight the strobes are drawn from: the loaded one on the run page, the latest on the home plate. */
  strobeSource(): PlateReplay | null {
    return this.detail ? this.S.replay : this.strobePayload;
  }

  // ---------------------------------------------------------------- data in

  private refresh(trails = false): void {
    if (this.disposed) return;
    const sig = JSON.stringify(
      this.trails.map((t) => [
        t.index,
        t.points.length,
        t.x_land_m,
        t.structural_failure,
        t.breakAt && t.breakAt.x,
      ]),
    );
    this.geo = computeGeo(this.trails, this.S.paths);
    const gsig = [
      this.geo.xMin,
      this.geo.xMax,
      this.geo.ref,
      Math.round(this.geo.maxAlt * 2),
      this.S.paths?.reference?.name,
    ].join("|");
    if (gsig !== this.groundSig) {
      this.groundSig = gsig;
      this.bump("geo");
    }
    if (trails || sig !== this.trailSig) {
      this.trailSig = sig;
      this.bump("trails");
      if (!this.detail) {
        this.strobeIdx = -1;
        this.ensureStrobes();
      }
    }
    this.requestRender();
  }

  update = ({ paths, design, flights, heldOut }: PlateUpdate = {}): void => {
    if (this.disposed) return;
    let changed = false;
    if (design !== undefined) {
      const d = design as PlateDesign | null;
      const ds = d ? meshSignature(d.mesh) + (d.cg_m || "") : "";
      if (ds !== this.lastSig.design) {
        this.lastSig.design = ds;
        this.S.design = d;
        changed = true;
        this.syncGlider();
        if (!this.detail) {
          this.strobeIdx = -1;
          this.ensureStrobes();
        } else this.bump("strobes");
      } else this.S.design = d;
    }
    if (flights !== undefined) {
      const fs = JSON.stringify(
        (flights || []).map((f) => [f.index, f.x_land_m, f.structural_failure]),
      );
      if (fs !== this.lastSig.flights) {
        this.lastSig.flights = fs;
        this.S.flights = flights || [];
        changed = true;
      }
    }
    if (paths !== undefined) {
      const ps = paths
        ? JSON.stringify([
            paths.reference,
            paths.flights &&
              paths.flights.map((f) => [
                f.index,
                f.x_land_m,
                f.structural_failure,
                f.points && f.points.length,
              ]),
          ])
        : "";
      if (ps !== this.lastSig.paths) {
        this.lastSig.paths = ps;
        this.S.paths = paths;
        changed = true;
      }
    }
    if (heldOut !== undefined) {
      const hs = JSON.stringify(
        heldOut.map((f) => [f.index, f.x_land_m, f.structural_failure, f.points?.length]),
      );
      if (hs !== this.lastSig.heldOut) {
        this.lastSig.heldOut = hs;
        this.trailSets.held_out = normaliseTrails(
          { flights: heldOut } as unknown as Paths,
          [],
          this.trailSets.held_out,
        );
        if (this.S.flightSet === "held_out") {
          this.refresh(true);
          this.emitState();
        }
      }
    }
    if (changed) {
      this.trailSets.test = normaliseTrails(this.S.paths, this.S.flights, this.trailSets.test);
      this.refresh(true);
      this.ensureDetails();
      this.ensureStrobes();
      this.emitState();
    }
    if (this.pendingView === "replay" && this.S.replay) {
      this.pendingView = null;
      this.setView("replay");
    }
  };

  setFlightSet = (set: FlightSet): void => {
    const S = this.S;
    if (!this.detail || this.disposed || set === S.flightSet) return;
    this.loadToken++; // a flight of the other set that is still loading is not wanted any more
    S.flightSet = set;
    S.loading = false;
    S.loadingIndex = null;
    S.replay = null;
    S.flightIndex = null;
    S.frameIdx = 0;
    this.breaks = [];
    if (S.view === "replay") this.awaitReplay();
    this.syncGlider();
    this.bump("ribbons");
    this.bump("strobes");
    this.bump("selection");
    this.bump("view");
    this.pose();
    this.refresh(true);
    this.emitState();
  };

  /** Replay was asked for and no flight is loaded: the long exposure stands in until there is one. */
  private awaitReplay(): void {
    this.pendingView = "replay";
    this.S.view = "exposure";
    this.camSnap = true;
  }

  showFlight = async (index: number, opts: ShowFlightOptions = {}): Promise<Replay | null> => {
    if (!this.detail || this.disposed) return null;
    const set = opts.set ?? this.S.flightSet;
    this.setFlightSet(set);
    const token = ++this.loadToken;
    this.S.loading = true;
    this.S.loadingIndex = index;
    this.emitState();
    let payload: PlateReplay;
    try {
      payload = await this.getFlight(index, set);
    } catch (e) {
      if (this.disposed || token !== this.loadToken) return null;
      this.S.loading = false;
      this.S.loadingIndex = null;
      this.pendingView = null;
      this.fire(this.listeners.error, e);
      this.fire(this.listeners.view, this.S.view); // the page may have moved its tab to Replay already
      this.emitState();
      return null;
    }
    if (this.disposed || token !== this.loadToken) return null;
    const S = this.S;
    S.loading = false;
    S.loadingIndex = null;
    S.replay = payload;
    S.flightIndex = index;
    S.frameIdx = 0;
    S.simTime = payload.frames && payload.frames.length ? Number(payload.frames[0]!.t) || 0 : 0;
    S.playing = true;
    this.breaks = breakEvents(payload);
    this.bump("ribbons");
    this.bump("strobes");
    this.bump("selection");
    if (opts.view) S.view = opts.view;
    else if (this.pendingView === "replay" || (!opts.keepView && S.view === "model"))
      S.view = "replay";
    this.pendingView = null;
    if (set === "held_out" && !(this.trails.find((t) => t.index === index)?.points.length ?? 1))
      this.fillTrail(set, index, payload);
    this.syncGlider();
    this.bump("view");
    this.applyFrame(0, false);
    this.camSnap = true;
    this.requestRender();
    this.fire(this.listeners.flight, payload);
    this.fire(this.listeners.view, S.view);
    this.emitState();
    return payload;
  };

  // ---------------------------------------------------------------- frames

  /** Pose the scene from the frame on screen, or from nothing before a flight is loaded. */
  private pose(): void {
    const rep = this.S.replay;
    const f = this.currentFrame();
    const p = rep && f ? { i: this.S.frameIdx, f, rep } : null;
    for (const cb of [...this.poseCbs]) cb(p);
  }

  /** Show frame `idx`: pose the scene, tell the page's frame listeners. */
  private applyFrame(idx: number, syncTime = true): void {
    const rep = this.S.replay;
    if (!rep || !rep.frames || !rep.frames.length) return;
    const i = clampFrame(idx, rep.frames.length);
    this.S.frameIdx = i;
    const f = rep.frames[i]!;
    if (syncTime) this.S.simTime = Number(f.t) || 0;
    this.pose();
    for (const cb of [...this.frameCbs]) {
      try {
        cb(i, f, rep);
      } catch (e) {
        console.error(e);
      }
    }
    this.requestRender();
  }

  /** Advance the playback clock by `dt` seconds. True while a flight is playing. */
  step(dt: number): boolean {
    const rep = this.S.replay;
    if (!(this.detail && this.S.view !== "model" && rep && rep.frames.length > 1 && this.S.playing))
      return false;
    const next = advanceClock(
      this.S,
      rep.frames.map((f) => f.t),
      dt,
      this.S.speed,
    );
    this.S.simTime = next.simTime;
    if (next.apply) this.applyFrame(next.frameIdx, false);
    return true;
  }

  // ---------------------------------------------------------------- view

  setView = (v: PlateView): void => {
    if (!this.detail) return;
    if (!VIEWS.includes(v)) return;
    if (v === "replay" && !this.S.replay) {
      this.awaitReplay();
      this.syncGlider();
      this.bump("view");
      this.pose();
      this.requestRender();
      this.emitState();
      return;
    }
    this.pendingView = null;
    this.S.view = v;
    this.syncGlider();
    this.bump("view");
    if (v !== "model") this.applyFrame(this.S.frameIdx, false);
    else this.pose();
    this.camSnap = true;
    this.requestRender();
    this.fire(this.listeners.view, v);
    this.emitState();
  };

  // ---------------------------------------------------------------- controls

  setCamera = (name: CameraName): void => {
    if (!CAMERAS.includes(name)) return;
    this.S.camera = name;
    this.camSnap = true;
    this.requestRender();
    this.emitState();
  };
  setAutoRotate = (b: boolean): void => {
    this.S.autoRotate = !!b;
    this.requestRender();
    this.emitState();
  };
  setXray = (b: boolean): void => {
    this.S.xray = !!b;
    this.pose();
    this.requestRender();
    this.emitState();
  };
  highlight = (components: readonly string[] | null): void => {
    if (!components && !this.lit) return;
    this.lit = components && new Set(components);
    this.pose();
    this.requestRender();
  };
  /** What is highlighted now: like X-ray, only ever in the Model view. */
  get litNow(): ReadonlySet<string> | null {
    return this.S.view === "model" ? this.lit : null;
  }
  /** X-ray belongs to the Model view: the setting is kept, but shows nowhere else. */
  get xrayOn(): boolean {
    return this.S.xray && this.S.view === "model";
  }
  resetView = (): void => {
    resetOrbits(this.orbit, this.S.view);
    this.camSnap = true;
    this.requestRender();
  };
  setWind = (b: boolean): void => {
    this.S.wind = !!b;
    this.pose();
    this.requestRender();
    this.emitState();
  };
  play = (): void => {
    if (!this.S.replay) return;
    if (this.S.frameIdx >= this.S.replay.frames.length - 1) this.applyFrame(0);
    this.S.playing = true;
    this.requestRender();
    this.emitState();
  };
  pause = (): void => {
    this.S.playing = false;
    this.emitState();
  };
  toggle = (): void => {
    if (this.S.playing) this.pause();
    else this.play();
  };
  restart = (): void => {
    this.applyFrame(0);
    this.requestRender();
  };
  seek = (i: number): void => {
    this.S.playing = false;
    this.applyFrame(i);
    this.emitState();
  };
  setSpeed = (x: number | string): void => {
    this.S.speed = Number(x) || 1;
    this.emitState();
  };

  // ---------------------------------------------------------------- pointer and keys (the canvas calls these)

  /** The orbit the pointer drives in the current view, or null (replay chase, side and top have none). */
  activeOrbit(): Orbit | null {
    const { view, camera } = this.S;
    if (view === "model") return this.orbit.model;
    if (view === "exposure") return this.orbit.exposure;
    if (view === "replay" && camera === "orbit") return this.orbit.orbit;
    return null;
  }

  /** A pointer went down. `cameraPos` is where the camera is now (a drag in Chase, Side or Top takes over from there). */
  pointerDown(button: number, shift: boolean, cameraPos: Vec3): void {
    const S = this.S;
    S.dragging = true;
    this.dragPan = button === 2 || (button === 0 && shift);
    if (S.view === "replay" && S.camera !== "orbit") this.seedOrbitFromCamera(cameraPos);
    if (S.view === "model" && S.autoRotate) {
      S.autoRotate = false;
      this.emitState();
    }
  }
  private seedOrbitFromCamera(cameraPos: Vec3): void {
    const f = this.currentFrame();
    if (!f) return;
    seedOrbit(this.orbit.orbit, cameraPos, [f.x, f.z, -f.y]);
    this.S.camera = "orbit";
    this.camSnap = true;
    this.emitState();
  }
  pointerMove(dx: number, dy: number, viewH: number, right: Vec3, up: Vec3, fovDeg: number): void {
    if (!this.S.dragging) return;
    const o = this.activeOrbit();
    if (!o) return;
    if (this.dragPan) panOrbit(o, dx, dy, right, up, fovDeg, viewH);
    else dragOrbit(o, dx, dy, viewH);
    this.requestRender();
  }
  pointerUp(): void {
    this.S.dragging = false;
    this.dragPan = false;
  }
  /** Returns whether the wheel was used (the page must not scroll then). */
  wheel(deltaY: number): boolean {
    const o = this.activeOrbit();
    if (!o) return false;
    wheelOrbit(o, deltaY, this.S.view);
    this.requestRender();
    return true;
  }
  /** Returns whether the key was used. */
  key(k: string): boolean {
    const o = this.activeOrbit();
    if (!o) return false;
    if (!keyOrbit(o, k, this.S.view)) return false;
    if (this.S.view === "model" && this.S.autoRotate) {
      this.S.autoRotate = false;
      this.emitState();
    }
    this.requestRender();
    return true;
  }
  zoomRange(): [number, number] {
    return distRange(this.S.view);
  }
}
