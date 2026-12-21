import { describe, expect, it } from "vitest";
import type { ReplayFrame } from "../types";
import {
  anglesUnavailable,
  frameAtX,
  geometry,
  PLOTS,
  readoutText,
  tickLabel,
  timesOf,
} from "./telemetryModel";

const frame = (t: number, o: Partial<ReplayFrame> = {}): ReplayFrame => ({
  t,
  x: t * 10,
  y: 0,
  z: 5 - t,
  airspeed: 8,
  alpha_deg: 3,
  beta_deg: 0.5,
  roll_deg: 0,
  pitch_deg: 0,
  yaw_deg: 0,
  load_factor_g: 1,
  peak_stress_ratio: 0.4,
  ...o,
});
const frames = Array.from({ length: 21 }, (_, i) => frame(i * 0.1));
const [pos, spd, ang, str] = PLOTS;
const mono = (text: string) => text.length * 6.6;

describe("readoutText", () => {
  it("formats to the series' digits", () => {
    expect(readoutText(pos!.a, frame(1))).toBe("4.00");
    expect(readoutText(pos!.b!, frame(1))).toBe("10.0");
  });
  it("shows a dash for a missing or non-finite value", () => {
    expect(readoutText(ang!.a, frame(1, { alpha_deg: null }))).toBe("—");
    expect(readoutText(spd!.a, frame(1, { airspeed: NaN }))).toBe("—");
    expect(readoutText(spd!.a, undefined)).toBe("—");
  });
});

describe("tickLabel", () => {
  it("has no negative zero and at most two decimals", () => {
    expect(tickLabel(-1e-12)).toBe("0");
    expect(tickLabel(2.5)).toBe("2.5");
    expect(tickLabel(0.30000000000000004)).toBe("0.3");
  });
});

describe("anglesUnavailable", () => {
  it("is true only when every alpha and beta is missing", () => {
    expect(anglesUnavailable(frames.map((f) => ({ ...f, alpha_deg: null, beta_deg: null })))).toBe(
      true,
    );
    expect(
      anglesUnavailable(frames.map((f, i) => ({ ...f, alpha_deg: i ? null : 1, beta_deg: null }))),
    ).toBe(false);
  });
});

describe("geometry", () => {
  it("uses 38px gutters, and 6px at the right of a single-series plot", () => {
    const g = geometry(frames, pos!, 300, 120, false, mono);
    expect([g.px0, g.px1]).toEqual([38, 262]);
    const s = geometry(frames, spd!, 300, 120, false, mono);
    expect([s.px0, s.px1]).toEqual([38, 294]);
  });
  it("sizes the four-across gutters to their labels", () => {
    const g = geometry(frames, pos!, 200, 120, true, mono);
    expect(g.px0).toBeLessThan(38);
    expect(g.px0).toBe(Math.ceil(Math.max(...g.tka.map((v) => mono(tickLabel(v))))) + 6);
    expect(200 - g.px1).toBeGreaterThanOrEqual(Math.ceil(mono(`${Math.floor(g.t1)} s`) / 2) + 2);
  });
  it("labels the last time tick with the unit", () => {
    const g = geometry(frames, pos!, 300, 120, false, mono);
    expect(g.tkt.at(-1)?.label.endsWith(" s")).toBe(true);
    expect(g.tkt[0]?.label.endsWith(" s")).toBe(false);
  });
  it("keeps value ticks at least 14px apart", () => {
    const g = geometry(frames, pos!, 300, 60, false, mono);
    const px = (g.py1 - g.py0) / (g.ra[1] - g.ra[0]);
    const [a, b] = g.tka;
    expect((b! - a!) * px).toBeGreaterThanOrEqual(14);
  });
  it("gives the dashed series its own range", () => {
    const g = geometry(frames, str!, 300, 120, false, mono);
    expect(g.rb).not.toBeNull();
    expect(str!.a.limit).toBe(1);
  });
  it("ignores frames whose value is not finite when ranging", () => {
    const f = frames.map((x, i) => (i === 3 ? { ...x, z: NaN } : x));
    const g = geometry(f, pos!, 300, 120, false, mono);
    expect(Number.isFinite(g.ra[0]) && Number.isFinite(g.ra[1])).toBe(true);
  });
});

describe("frameAtX", () => {
  it("is the frame nearest to the time under the pointer", () => {
    const g = geometry(frames, pos!, 300, 120, false, mono);
    const times = timesOf(frames);
    expect(frameAtX(g, times, g.px0)).toBe(0);
    expect(frameAtX(g, times, g.px1)).toBe(20);
    expect(frameAtX(g, times, (g.px0 + g.px1) / 2)).toBe(10);
    expect(frameAtX(g, times, -50)).toBe(0);
    expect(frameAtX(g, times, 5000)).toBe(20);
  });
});
