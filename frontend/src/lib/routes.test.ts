import { describe, expect, it } from "vitest";
import { HOME_TITLE, hashToPath, runTitle } from "./routes";

describe("routes", () => {
  it("maps legacy hashes to router paths", () => {
    expect(hashToPath("#/")).toBe("/");
    expect(hashToPath("#/run/abc")).toBe("/run/abc");
    expect(hashToPath("#")).toBe("/");
    expect(hashToPath("")).toBe("/");
  });

  it("builds document titles", () => {
    expect(HOME_TITLE).toBe("Runs · GliderBench Mission Control");
    expect(runTitle("r1")).toBe("r1 · GliderBench Mission Control");
  });
});
