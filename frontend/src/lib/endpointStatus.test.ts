import { describe, expect, it } from "vitest";
import {
  endpointStatusView,
  fetchEndpointStatus,
  pickProfile,
  type EndpointStatus,
} from "./endpointStatus";

const profile = { name: "local", base_url: "http://localhost:1234/v1/", has_key: false };
const view = (s: EndpointStatus) => endpointStatusView(s);

describe("endpointStatusView", () => {
  it("shows checking, none and unreachable states", () => {
    expect(view({ kind: "checking" })).toMatchObject({
      className: "ep-status",
      label: "Checking endpoint…",
    });
    expect(view({ kind: "none" })).toMatchObject({
      className: "ep-status",
      label: "No endpoint configured",
    });
    expect(view({ kind: "unreachable" })).toMatchObject({
      className: "ep-status bad",
      label: "Mission Control unreachable",
    });
  });

  it("counts loaded models and names them in the title", () => {
    const v = view({
      kind: "ok",
      profile,
      models: [
        { id: "org/Alpha", loaded: true },
        { id: "org/Beta", loaded: true },
        { id: "Gamma" },
      ],
    });
    expect(v.className).toBe("ep-status ok");
    expect(v.label).toBe("local · localhost:1234/v1 · 2 models loaded");
    expect(v.title).toBe("Alpha, Beta");
  });

  it("singularises and falls back to the model total when none is loaded", () => {
    expect(view({ kind: "ok", profile, models: [{ id: "a", loaded: true }] }).label).toBe(
      "local · localhost:1234/v1 · 1 model loaded",
    );
    const none = view({ kind: "ok", profile, models: [{ id: "a" }, { id: "b" }] });
    expect(none.label).toBe("local · localhost:1234/v1 · 2 models");
    expect(none.title).toBe("Manage endpoints");
    expect(view({ kind: "ok", profile, models: [{ id: "a" }] }).label).toMatch(/1 model$/);
  });

  it("treats HTTP 401/403 as a key problem, other errors as unreachable", () => {
    const needs = view({ kind: "error", profile, message: "HTTP 401 Unauthorized" });
    expect(needs.className).toBe("ep-status bad");
    expect(needs.label).toBe("local · localhost:1234/v1 · needs an API key");
    expect(needs.title).toMatch(/refused the request/);
    expect(
      view({ kind: "error", profile: { ...profile, has_key: true }, message: "HTTP 403" }).label,
    ).toMatch(/key rejected$/);
    const down = view({ kind: "error", profile, message: "connection refused" });
    expect(down.label).toMatch(/unreachable$/);
    expect(down.title).toBe("connection refused");
    expect(view({ kind: "error", profile, message: "HTTP 4010" }).label).toMatch(/unreachable$/);
  });
});

describe("pickProfile", () => {
  const profiles = [profile, { name: "other", base_url: "http://x" }];
  it("prefers the last used endpoint, else the first", () => {
    expect(pickProfile(profiles, "other")?.name).toBe("other");
    expect(pickProfile(profiles, "gone")?.name).toBe("local");
    expect(pickProfile(profiles, undefined)?.name).toBe("local");
    expect(pickProfile([], "x")).toBeUndefined();
  });
});

describe("fetchEndpointStatus", () => {
  it("returns none without profiles", async () => {
    const api = { endpoints: async () => ({ profiles: [] }), models: async () => ({ models: [] }) };
    expect(await fetchEndpointStatus(api, () => undefined)).toEqual({ kind: "none" });
  });

  it("captures a models failure as an error status and lets endpoint failures reject", async () => {
    const failing = {
      endpoints: async () => ({ profiles: [profile] }),
      models: async () => {
        throw new Error("HTTP 401");
      },
    };
    expect(await fetchEndpointStatus(failing, () => "local")).toEqual({
      kind: "error",
      profile,
      message: "HTTP 401",
    });
    const down = {
      endpoints: async () => {
        throw new Error("nope");
      },
      models: async () => ({ models: [] }),
    };
    await expect(fetchEndpointStatus(down, () => undefined)).rejects.toThrow("nope");
  });
});
