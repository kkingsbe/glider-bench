import { describe, expect, it } from "vitest";
import {
  chaseStep,
  exposureInset,
  exposureTarget,
  fitDistance,
  homeDash,
  homeFrame,
  replayCamera,
} from "./cameras";
import { b2t, meshBoundsCentre, meshOrigin, meshSignature, p2t, replayQuat } from "./frames";
import { placeLabel, labelGroups, type Placed } from "./labels";
import {
  dragOrbit,
  keyOrbit,
  newOrbits,
  orbitPosition,
  panOrbit,
  resetOrbits,
  seedOrbit,
  wheelOrbit,
} from "./orbit";
import { isLightPlate, readPalette, FALLBACK } from "./palette";
import { advanceClock, clampFrame } from "./playback";
import {
  brokenAt,
  breakEvents,
  ceil5,
  computeGeo,
  detailTrailStyle,
  framesToPoints,
  homeTrailStyle,
  nearestPoint,
  trailPositions,
} from "./trailData";
import { visibility } from "./visibility";
import type { TrailFlight } from "./types";

const trail = (index: number, x: number, extra: Partial<TrailFlight> = {}): TrailFlight =>
  ({
    index,
    wind: "calm",
    x_land_m: x,
    structural_failure: false,
    points: [],
    breakAt: null,
    ...extra,
  }) as TrailFlight;

describe("frames", () => {
  it("maps the body, earth and replay frames", () => {
    expect(b2t(1, 2, 3)).toEqual([1, -3, 2]);
    expect(p2t(1, 2, 3)).toEqual([1, 3, -2]);
    expect(replayQuat({ qx: 0.1, qy: 0.2, qz: 0.3, qw: 0.9 })).toEqual([0.1, 0.3, -0.2, 0.9]);
  });
  it("centres the airframe's bounds and picks the origin", () => {
    const spec = {
      booms: [{ name: "b", start: [0, 0, 0], end: [2, 0, 1] }],
      panels: [],
      pods: [],
      cg_m: [0.5, 0, 0.1],
    } as never;
    expect(meshBoundsCentre(spec)).toEqual([1, 0, 0.5]);
    expect(meshOrigin(spec, "cg")).toEqual([0.5, 0, 0.1]);
    expect(meshOrigin(spec, "stage")).toEqual([1.1, 0, 0.55]);
    expect(meshOrigin(null, "stage")).toEqual([0, 0, 0]);
    expect(meshBoundsCentre({ booms: [], panels: [], pods: [] } as never)).toBeNull();
  });
  it("signs a design by its content", () => {
    expect(meshSignature(null)).toBe("none");
    expect(meshSignature({ a: 1 })).toBe(meshSignature({ a: 1 }));
    expect(meshSignature({ a: 1 })).not.toBe(meshSignature({ a: 2 }));
  });
});

describe("trail data", () => {
  it("downsamples to at most max points and keeps the last frame", () => {
    const frames = Array.from({ length: 1000 }, (_, i) => ({ x: i, z: i / 10 }));
    const pts = framesToPoints(frames, 110);
    expect(pts.length).toBeLessThanOrEqual(111);
    expect(pts[pts.length - 1]).toEqual([999, 99.9]);
    expect(framesToPoints([{ x: 1, z: 2 }])).toEqual([[1, 2]]);
  });
  it("reads break events in either payload shape, earliest first", () => {
    const evs = [
      { event: "structural_failure", t_s: 3, component: "surface:tail:left", detached: ["a"] },
      { type: "structural_failure", t: 1, component: "boom" },
      { event: "landed", t_s: 9 },
    ];
    for (const payload of [{ events: evs }, { events: { events: evs } }]) {
      const be = breakEvents(payload);
      expect(be.map((e) => e.t)).toEqual([1, 3]);
      expect([...brokenAt(be, 2)]).toEqual(["boom"]);
      expect([...brokenAt(be, 3)].sort()).toEqual(["a", "boom", "surface:tail:left"]);
    }
    expect(breakEvents(null)).toEqual([]);
  });
  it("finds the nearest point", () => {
    expect(
      nearestPoint(
        [
          [0, 0],
          [5, 5],
          [9, 1],
        ],
        6,
        4,
      ),
    ).toBe(1);
    expect(nearestPoint([], 0, 0)).toBe(-1);
  });
  it("sizes the scene to the flights and the reference", () => {
    expect(ceil5(35.01)).toBe(40);
    expect(computeGeo([], null)).toEqual({ xMin: 0, xMax: 40, maxAlt: 4, ref: null });
    const g = computeGeo(
      [
        trail(1, 52, {
          points: [
            [0, 6],
            [52, 0],
          ],
        }),
        trail(2, -3.2),
      ],
      {
        reference: { primary_score_m: 60 },
      } as never,
    );
    expect(g).toEqual({ xMin: -5, xMax: 65, maxAlt: 6, ref: 60 });
  });
  it("clamps trail altitude at the ground", () => {
    expect(
      trailPositions(
        [
          [0, -1],
          [1, 2],
          [2, 3],
        ],
        0,
        1,
      ),
    ).toEqual([0, 0, 0, 1, 2, 0]);
  });
  it("styles home trails: latest, best, breaks, the rest", () => {
    const a = trail(1, 10);
    const b = trail(2, 30);
    const c = trail(3, 20, { structural_failure: true });
    expect(homeTrailStyle(c, 3, b, false)).toEqual({
      role: "brk",
      width: 2.4,
      order: 4,
      opacity: 1,
    });
    expect(homeTrailStyle(b, 3, b, false)).toEqual({ role: "ink", width: 2, order: 3, opacity: 1 });
    expect(homeTrailStyle(a, 3, b, false)).toEqual({
      role: "ink",
      width: 1.5,
      order: 1,
      opacity: 0.48,
    });
    expect(homeTrailStyle(a, 3, b, true).opacity).toBe(0.42);
    expect(homeTrailStyle(trail(4, 5, { structural_failure: true }), 9, b, false)).toMatchObject({
      role: "brk",
      width: 1.6,
      order: 2,
    });
  });
  it("styles run-page trails: selected, latest, the rest", () => {
    expect(detailTrailStyle(trail(1, 1), 3, 1)).toEqual({ role: "ink", width: 2.4, order: 3 });
    expect(detailTrailStyle(trail(3, 1), 3, 1)).toEqual({ role: "ink", width: 1.8, order: 2 });
    expect(detailTrailStyle(trail(2, 1), 3, 1)).toEqual({ role: "old", width: 1.2, order: 1 });
    expect(detailTrailStyle(trail(2, 1, { structural_failure: true }), 3, 1).role).toBe("brk");
  });
});

describe("orbit", () => {
  it("places the camera on a sphere", () => {
    const p = orbitPosition({ yaw: 0, pitch: 0, dist: 2, pan: [0, 0, 0] }, [1, 1, 1]);
    expect(p).toEqual([3, 1, 1]);
  });
  it("drags one turn per viewport height and clamps pitch", () => {
    const o = newOrbits().model;
    const yaw = o.yaw;
    dragOrbit(o, 100, 0, 100);
    expect(o.yaw - yaw).toBeCloseTo(2 * Math.PI);
    dragOrbit(o, 0, 1e6, 100);
    expect(o.pitch).toBe(1.45);
    dragOrbit(o, 0, -1e9, 100);
    expect(o.pitch).toBe(-0.2);
  });
  it("zooms within each view's range and ends the exposure fit", () => {
    const o = newOrbits().exposure;
    wheelOrbit(o, 1, "exposure");
    expect(o.dist).toBeCloseTo(44.8);
    expect(o.fit).toBe(false);
    for (let i = 0; i < 100; i++) wheelOrbit(o, -1, "exposure");
    expect(o.dist).toBe(0.6);
    const r = newOrbits().orbit;
    for (let i = 0; i < 100; i++) wheelOrbit(r, -1, "replay");
    expect(r.dist).toBe(3);
  });
  it("handles keys", () => {
    const o = newOrbits().model;
    const { yaw, dist } = o;
    expect(keyOrbit(o, "ArrowRight", "model")).toBe(true);
    expect(o.yaw).toBeCloseTo(yaw + 0.08);
    expect(keyOrbit(o, "+", "model")).toBe(true);
    expect(o.dist).toBeCloseTo(dist * 0.88);
    expect(keyOrbit(o, "-", "model")).toBe(true);
    expect(keyOrbit(o, "x", "model")).toBe(false);
  });
  it("pans along the camera's axes", () => {
    const o = newOrbits().model;
    panOrbit(o, 10, 0, [1, 0, 0], [0, 1, 0], 40, 100);
    expect(o.pan[0]).toBeLessThan(0);
    expect(o.pan[1]).toBe(0);
  });
  it("lets the model inspector go close enough to read an airfoil", () => {
    const o = newOrbits().model;
    for (let i = 0; i < 60; i++) wheelOrbit(o, -1, "model");
    expect(o.dist).toBeCloseTo(0.15);
    for (let i = 0; i < 60; i++) wheelOrbit(o, -1, "exposure");
    expect(o.dist).toBeCloseTo(0.6);
  });
  it("resets the current view's orbit and every pan", () => {
    const orbits = newOrbits();
    orbits.exposure.fit = false;
    orbits.exposure.yaw = 0;
    orbits.model.pan = [1, 2, 3];
    resetOrbits(orbits, "exposure");
    expect(orbits.exposure.fit).toBe(true);
    expect(orbits.exposure.yaw).toBeCloseTo(Math.PI / 2 + 0.1);
    expect(orbits.model.pan).toEqual([0, 0, 0]);
  });
  it("seeds an orbit from where the camera is", () => {
    const o = newOrbits().orbit;
    seedOrbit(o, [4, 3, 0], [0, 0, 0]);
    expect(o.dist).toBe(5);
    expect(orbitPosition(o, [0, 0, 0])[0]).toBeCloseTo(4);
    expect(orbitPosition(o, [0, 0, 0])[1]).toBeCloseTo(3);
  });
});

describe("cameras", () => {
  const geo = { xMin: 0, xMax: 40, maxAlt: 6, ref: null };
  it("fits the long exposure and keeps clear of the HUD only on wide stages", () => {
    expect(exposureInset(719)).toBe(0);
    expect(exposureInset(720)).toBe(230);
    const wide = fitDistance(geo, 40, 2, 1000, 0);
    const inset = fitDistance(geo, 40, 2, 1000, 230);
    expect(inset).toBeGreaterThanOrEqual(wide);
    expect(wide).toBeGreaterThan(0);
  });
  it("shifts the exposure target left by the inset", () => {
    const o = { yaw: 0, pitch: 0, dist: 40, pan: [0, 0, 0] as [number, number, number] };
    const a = exposureTarget(geo, o, 40, 2, 1000, 0);
    const b = exposureTarget(geo, o, 40, 2, 1000, 230);
    expect(a[0]).toBe(20);
    expect(b[0]).toBeLessThan(20);
  });
  it("frames the home plate with the ground line inside it", () => {
    const f = homeFrame(geo, 600, 300);
    expect(f.px).toBeGreaterThanOrEqual(1);
    expect(f.look[2]).toBe(0);
    expect(f.position[2]).toBeGreaterThan(0);
    expect(homeDash(10)).toEqual({ dashSize: 0.2, gapSize: 0.3 });
  });
  it("places the fixed replay cameras", () => {
    const o = newOrbits().orbit;
    expect(replayCamera("side", [1, 0, 0], o).position).toEqual([1, 2, 10.5]);
    expect(replayCamera("top", [1, 2, 3], o).position).toEqual([1, 20, 3.1]);
    expect(replayCamera("orbit", [0, 0, 0], o).position[1]).toBeGreaterThanOrEqual(0.5);
  });
  it("eases the chase camera", () => {
    expect(chaseStep(0.016, true)).toBe(1);
    expect(chaseStep(0.016, false)).toBeGreaterThan(0);
    expect(chaseStep(0.016, false)).toBeLessThan(0.2);
    expect(chaseStep(5, false)).toBe(chaseStep(0.1, false));
  });
});

describe("playback", () => {
  const times = [0, 0.1, 0.2, 0.3, 0.4];
  it("shows the last frame at or before the clock", () => {
    const s = advanceClock({ simTime: 0, frameIdx: 0 }, times, 0.25, 1);
    expect(s).toEqual({ simTime: 0.25, frameIdx: 2, apply: true });
    expect(advanceClock(s, times, 0.01, 1).apply).toBe(false);
  });
  it("scales by speed and loops at the end", () => {
    expect(advanceClock({ simTime: 0, frameIdx: 0 }, times, 0.05, 4).frameIdx).toBe(2);
    expect(advanceClock({ simTime: 0.35, frameIdx: 3 }, times, 0.1, 1)).toEqual({
      simTime: 0,
      frameIdx: 0,
      apply: true,
    });
  });
  it("clamps a frame index", () => {
    expect(clampFrame(-3, 5)).toBe(0);
    expect(clampFrame(9, 5)).toBe(4);
    expect(clampFrame(2.6, 5)).toBe(3);
  });
});

describe("labels", () => {
  const size = { w: 400, h: 200 };
  const box = { anchor: "c" as const, dy: 0, declutter: true, w: 40, h: 14 };
  it("keeps labels inside the stage and drops those off it", () => {
    expect(placeLabel(box, { x: 0, y: 50, z: 0.5 }, size, [])).toEqual({ left: 4, top: 50 });
    expect(placeLabel(box, { x: 500, y: 50, z: 0.5 }, size, [])).toBeNull();
    expect(placeLabel(box, { x: 100, y: 50, z: 1.2 }, size, [])).toBeNull();
    expect(placeLabel({ ...box, anchor: "r" }, { x: 100, y: 50, z: 0 }, size, [])?.left).toBe(60);
  });
  it("declutters against labels already placed", () => {
    const placed: Placed[] = [];
    expect(placeLabel(box, { x: 100, y: 50, z: 0 }, size, placed)).not.toBeNull();
    expect(placeLabel(box, { x: 110, y: 52, z: 0 }, size, placed)).toBeNull();
    expect(placeLabel(box, { x: 110, y: 90, z: 0 }, size, placed)).not.toBeNull();
    expect(
      placeLabel({ ...box, declutter: false }, { x: 100, y: 50, z: 0 }, size, placed),
    ).not.toBeNull();
  });
  it("shows the label groups of each view", () => {
    expect(labelGroups("model", true).stage).toBe(true);
    expect(labelGroups("model", true)["world-ground"]).toBe(false);
    expect(labelGroups("replay", true)["world-trails"]).toBe(false);
    expect(labelGroups("exposure", true)["world-trails"]).toBe(true);
    expect(labelGroups("exposure", false)["world-alt"]).toBe(true);
  });
});

describe("visibility and palette", () => {
  it("shows the right parts in each view", () => {
    expect(visibility("model", "detail", false)).toMatchObject({
      world: false,
      stage: true,
      glider: true,
      trails: false,
    });
    expect(visibility("replay", "detail", true)).toMatchObject({
      wind: true,
      gridFar: true,
      rule: false,
      strobes: false,
    });
    expect(visibility("exposure", "detail", false)).toMatchObject({
      trails: true,
      strobes: true,
      glider: false,
      alt: true,
    });
    expect(visibility("exposure", "home", true)).toMatchObject({
      glider: false,
      strobes: true,
      alt: true,
    });
  });
  it("reads the palette from CSS variables with fallbacks", () => {
    const pal = readPalette({ getPropertyValue: (v) => (v === "--ink" ? " #fff " : "") });
    expect(pal.ink).toBe("#fff");
    expect(pal.plate).toBe(FALLBACK.plate);
    expect(isLightPlate(1, 1, 1)).toBe(true);
    expect(isLightPlate(0.04, 0.03, 0.03)).toBe(false);
  });
});
