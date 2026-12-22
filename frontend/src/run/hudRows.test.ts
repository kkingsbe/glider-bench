import { describe, expect, it } from "vitest";
import { angle, designHud, exposureRows, hudCompact, hudFor, replayRows } from "./hudRows";
import type { Design, Flight, Replay, ReplayFrame } from "./types";

const frame: ReplayFrame = {
  t: 1.234,
  x: 1,
  y: 2,
  z: 3,
  airspeed: 5.5,
  alpha_deg: 3.14,
  beta_deg: null,
  roll_deg: 1.4,
  pitch_deg: -2.6,
  yaw_deg: 10,
  load_factor_g: 1.2,
  peak_stress_ratio: 1.05,
};
const replay: Replay = {
  index: 4,
  wind: "light_breeze",
  frames: [frame],
  airframe_source: "flight_record",
};
const flights: Flight[] = [
  { index: 1, wind: "calm", x_land_m: 10, peak_stress_ratio: 0.5 },
  {
    index: 2,
    wind: "gusty",
    x_land_m: 20,
    structural_failure: true,
    break_component: "surface:wing:left",
    termination: "ground_contact",
    peak_stress_ratio: 1.2,
  },
];

describe("angle", () => {
  it("shows a dash for a missing angle", () => {
    expect(angle(null)).toBe("—");
    expect(angle(3.14)).toBe("3.1°");
  });
});

describe("replayRows", () => {
  it("shows alpha and beta with a dash when beta is missing", () => {
    const r = replayRows(replay, frame);
    expect(r.find((x) => x.k === "alpha / beta")?.v).toBe("3.1° / —");
    expect(r.find((x) => x.k === "Flight")?.v).toBe("#4 light breeze");
    expect(r.find((x) => x.k === "Load / stress")).toMatchObject({
      v: "1.20 g / 105%",
      cls: "brk",
    });
    expect(r.find((x) => x.k === "Airframe")?.v).toBe("as flown");
    expect(r.filter((x) => x.core).map((x) => x.k)).toEqual(["Flight", "t", "Airspeed"]);
  });
  it("notes a flight that has no recorded airframe, and a termination that is not a landing", () => {
    const r = replayRows(
      { ...replay, airframe_source: "design", termination: "time_limit" },
      frame,
    );
    expect(r.find((x) => x.k === "Airframe")).toMatchObject({ cls: "note" });
    expect(r.find((x) => x.k === "Ended")).toMatchObject({
      v: "time limit",
      cls: "brk",
      core: true,
    });
  });
});

describe("held-out flights", () => {
  const held: Replay = { ...replay, kind: "held_out", airframe_source: "scored_design" };
  it("are named as such, with the airframe that was scored", () => {
    const r = replayRows({ ...held, source: "saved" }, frame);
    expect(r[0]).toMatchObject({ k: "Held-out", v: "#4 light breeze", core: true });
    expect(r.find((x) => x.k === "Airframe")?.v).toBe("as scored");
    expect(r.some((x) => x.k === "Replay")).toBe(false);
  });
  it("say when the flight was flown again", () => {
    const r = replayRows({ ...held, source: "reflown" }, frame);
    expect(r.find((x) => x.k === "Replay")?.v).toMatch(/^flown again/);
  });
  it("say how many of them are drawn when that is not all", () => {
    expect(exposureRows(flights, null, null, "held_out", 1)[0]).toMatchObject({
      k: "Held-out flights",
      v: "2, 1 drawn",
    });
    expect(exposureRows(flights, null, null, "held_out", 2)[0]?.v).toBe("2");
  });
});

describe("exposureRows", () => {
  it("lists best, reference and the playing flight", () => {
    const r = exposureRows(flights, flights[1]!, { name: "ref", primary_score_m: 12.345 });
    expect(r.map((x) => x.k)).toEqual([
      "Test flights",
      "Best",
      "ref",
      "Playing",
      "Landed",
      "Peak stress",
      "Break",
    ]);
    expect(r.find((x) => x.k === "Best")?.v).toBe("20.0 m · #2");
    expect(r.find((x) => x.k === "Break")).toMatchObject({ v: "wing left", cls: "brk" });
  });
  it("says Reached and Ended for a flight that did not land", () => {
    const r = exposureRows(flights, { ...flights[0]!, termination: "solver_failure" }, null);
    expect(r.find((x) => x.k === "Reached")?.v).toBe("10.00 m");
    expect(r.find((x) => x.k === "Ended")?.v).toBe("solver failure");
    expect(r.find((x) => x.k === "Break")).toMatchObject({ v: "none" });
  });
  it("keeps every row when there are no flights", () => {
    expect(exposureRows([], null, null).every((x) => x.core)).toBe(true);
  });
});

describe("designHud", () => {
  const d: Design = {
    exists: true,
    valid: true,
    name: "alpha",
    mass_kg: 0.0123,
    span_m: 1.5,
    length_m: 0.9,
    v_max_mps: 12,
    cg_m: [0.1],
    cg_frame_m: [0.2],
    launch: { speed_mps: 6, elevation_deg: 10 },
  };
  it("shows the CG in the frame the design file is written in", () => {
    const h = designHud(d);
    expect(h.rows.find((x) => x.k === "CG x")?.v).toBe("200.0 mm");
    expect(h.rows.find((x) => x.k === "Static check")).toMatchObject({
      v: "passed",
      icon: "pass",
      cls: "ok",
    });
    expect(h.rows.find((x) => x.k === "Launch")?.v).toBe("6.0 m/s @ 10.0°");
  });
  it("falls back to cg_m and to dashes", () => {
    const h = designHud({ exists: true, valid: false, errors: ["a", "b", "c"], cg_m: [0.05] });
    expect(h.rows.find((x) => x.k === "CG x")?.v).toBe("50.0 mm");
    expect(h.rows.find((x) => x.k === "Mass")?.v).toBe("—");
    expect(h.rows.find((x) => x.k === "Static check")).toMatchObject({
      v: "failed",
      icon: "fail",
      cls: "brk",
    });
    expect(h.tail).toBe("a; b");
  });
  it("handles a missing design", () => {
    expect(designHud(null).rows[0]).toMatchObject({ k: "Design", v: "No design.yaml yet" });
  });
});

describe("hudFor", () => {
  const base = { design: null, reference: null, replay: null, frameIdx: 0, flightIndex: null };
  it("says None yet outside the model view when nothing has flown", () => {
    expect(hudFor({ ...base, view: "replay", flights: [] }).rows[0]).toMatchObject({
      k: "Test flights",
      v: "None yet",
    });
  });
  it("uses the frame in the replay view", () => {
    expect(hudFor({ ...base, view: "replay", flights, replay }).rows[0]?.v).toBe("#4 light breeze");
  });
  it("falls back to the design while the replay is not loaded", () => {
    expect(
      hudFor({ ...base, view: "replay", flights, design: { exists: true, valid: true, name: "n" } })
        .rows[0]?.v,
    ).toBe("n");
  });
});

describe("hudCompact", () => {
  it("is decided by the stage's size", () => {
    expect(hudCompact(800, 419)).toBe(true);
    expect(hudCompact(519, 600)).toBe(true);
    expect(hudCompact(520, 420)).toBe(false);
  });
});
