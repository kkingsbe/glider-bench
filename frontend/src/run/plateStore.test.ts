import { describe, expect, it } from "vitest";
import { ApiError } from "../lib/api";
import type { Plate } from "../plate/types";
import { NO_PLATE, PlateStore } from "./plateStore";

function attached() {
  const on = new Map<string, (v: unknown) => void>();
  const store = new PlateStore();
  store.attach({
    getState: () => NO_PLATE,
    on: (name: string, cb: (v: unknown) => void) => (on.set(name, cb), () => {}),
    onFrame: () => () => {},
  } as unknown as Plate);
  return { store, fail: (e: unknown) => on.get("error")!(e) };
}

describe("a flight that could not be loaded", () => {
  it("gives the server's reason when the flight can't be replayed, and plain words otherwise", () => {
    const { store, fail } = attached();
    expect(store.getError()).toBe("");
    fail(new ApiError(409, "Held-out flight 3 can't be replayed."));
    expect(store.getError()).toBe("Held-out flight 3 can't be replayed.");
    fail(new ApiError(500, "Traceback"));
    expect(store.getError()).toBe("Could not load that flight.");
    store.clearError();
    expect(store.getError()).toBe("");
  });
});
