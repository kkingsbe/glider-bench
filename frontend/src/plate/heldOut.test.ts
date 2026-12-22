import { describe, expect, it, vi } from "vitest";
import type { Api } from "../lib/api";
import type { HeldOutFlight, Replay } from "../run/types";
import { PlateController } from "./controller";

const replay = (index: number, extra: object = {}): Replay =>
  ({
    index,
    wind: "calm",
    frames: [0, 1, 2].map((t) => ({ t, x: t * 5, y: 0, z: 2 - t, qw: 1, qx: 0, qy: 0, qz: 0 })),
    events: [],
    ...extra,
  }) as unknown as Replay;

const heldOut = (index: number, saved: boolean): HeldOutFlight => ({
  index,
  wind: `seed_${index}`,
  regime: "calm",
  x_land_m: 10 + index,
  structural_failure: index === 2,
  saved,
  points: saved ? [[0, 2], [10 + index, 0]] : [], // prettier-ignore
});

function plate(saved: boolean) {
  const api = {
    flight: vi.fn(async (_run: string, n: number) => replay(n)),
    heldOut: vi.fn(async (_run: string, n: number) => replay(n, { kind: "held_out" })),
  };
  const ctl = new PlateController({ api: api as unknown as Api, runId: "x", mode: "detail" });
  ctl.activate();
  ctl.update({
    flights: [{ index: 1, wind: "calm", x_land_m: 9 }],
    heldOut: [heldOut(1, saved), heldOut(2, saved)],
  });
  return { api, ctl };
}

describe("held-out flights on the plate", () => {
  it("are a set of their own, and flight 1 of one is not flight 1 of the other", async () => {
    const { api, ctl } = plate(true);
    await ctl.showFlight(1, { view: "replay" });
    expect(ctl.getState()).toMatchObject({ flightSet: "test", flightIndex: 1, view: "replay" });
    expect(ctl.trails).toHaveLength(1);
    await ctl.showFlight(1, { set: "held_out", view: "replay" });
    expect(api.heldOut).toHaveBeenCalledWith("x", 1);
    expect(ctl.getState()).toMatchObject({ flightSet: "held_out", flightIndex: 1, drawn: 2 });
    expect(ctl.getState().replay?.kind).toBe("held_out");
    expect(ctl.trails.map((t) => t.wind)).toEqual(["seed_1", "seed_2"]);
  });

  it("are not flown again until one is opened, and only that one is then drawn", async () => {
    const { api, ctl } = plate(false);
    ctl.setFlightSet("held_out");
    ctl.setView("exposure");
    await Promise.resolve();
    expect(api.heldOut).not.toHaveBeenCalled();
    expect(ctl.getState()).toMatchObject({ drawn: 0, flightIndex: null, replay: null });
    await ctl.showFlight(2);
    expect(api.heldOut.mock.calls).toEqual([["x", 2]]);
    expect(ctl.getState()).toMatchObject({ drawn: 1, flightIndex: 2 });
    // the run's list comes in again: the path that was fetched stays
    ctl.update({ heldOut: [heldOut(1, false), { ...heldOut(2, false), x_land_m: 12.001 }] });
    expect(ctl.getState().drawn).toBe(1);
  });

  it("leaves Replay for the long exposure while the other set has no flight loaded", async () => {
    const { ctl } = plate(true);
    await ctl.showFlight(1, { view: "replay" });
    ctl.setFlightSet("held_out");
    expect(ctl.getState()).toMatchObject({ view: "exposure", replay: null, flightIndex: null });
    await ctl.showFlight(1, { keepView: true });
    expect(ctl.getState().view).toBe("replay");
  });

  it("drops a flight that arrives after the set was changed", async () => {
    const { ctl } = plate(false);
    const late = ctl.showFlight(1, { set: "held_out" });
    ctl.setFlightSet("test");
    expect(await late).toBeNull();
    expect(ctl.getState()).toMatchObject({ flightSet: "test", replay: null, loading: false });
  });

  it("tells the page which view is on when a flight can't be shown", async () => {
    const { api, ctl } = plate(false);
    vi.spyOn(console, "error").mockImplementation(() => {});
    api.heldOut.mockRejectedValueOnce(new Error("no"));
    const views: string[] = [];
    const errors: unknown[] = [];
    ctl.on("view", (v) => views.push(v));
    ctl.on("error", (e) => errors.push(e));
    ctl.setFlightSet("held_out");
    ctl.setView("replay");
    expect(await ctl.showFlight(1, { view: "replay" })).toBeNull();
    expect([errors.length, views.at(-1)]).toEqual([1, "exposure"]);
    expect(ctl.getState()).toMatchObject({ loading: false, loadingIndex: null, replay: null });
    await ctl.showFlight(1, { view: "replay" }); // a failure is not kept: asking again asks the server again
    expect(ctl.getState().view).toBe("replay");
  });
});
