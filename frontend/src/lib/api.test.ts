import { afterEach, describe, expect, it, vi } from "vitest";
import api, { ApiError } from "./api";
import { recordRequests, recordStream } from "./apiScenario";
import requestsGolden from "./apiRequestsGolden.json";
import streamGolden from "./apiStreamGolden.json";

afterEach(() => vi.unstubAllGlobals());

// The two golden files are what the original JS module (before it was ported to TypeScript) did in the same
// scenarios: every method's request, each failure mode, and the stream's dispatch and reconnects.
const viaJson = (v: unknown) => JSON.parse(JSON.stringify(v));

describe("api requests", () => {
  it("match the recorded method, URL, headers and body for every call and failure", async () => {
    expect(viaJson(await recordRequests(api, ApiError as never))).toEqual(requestsGolden);
  });
  it("sends a JSON body only when there is one", async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      statusText: "OK",
      json: async () => ({}),
    }));
    vi.stubGlobal("fetch", fetchMock);
    await api.runs();
    await api.stopRun("a b");
    expect(fetchMock.mock.calls).toEqual([
      ["/api/runs", { method: "GET", headers: {} }],
      [
        "/api/run/a%20b/stop",
        { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" },
      ],
    ]);
  });
  it("turns failures into ApiError", async () => {
    const reply = (res: unknown) => vi.stubGlobal("fetch", async () => res);
    reply({
      ok: false,
      status: 400,
      statusText: "Bad Request",
      json: async () => ({ error: "bad key" }),
    });
    await expect(api.runs()).rejects.toMatchObject({
      name: "ApiError",
      status: 400,
      message: "bad key",
    });
    reply({
      ok: false,
      status: 500,
      statusText: "Server Error",
      json: async () => Promise.reject(new Error("html")),
    });
    await expect(api.runs()).rejects.toMatchObject({ status: 500, message: "500 Server Error" });
    vi.stubGlobal("fetch", async () => Promise.reject(new TypeError("Failed to fetch")));
    const e = await api.runs().catch((x: unknown) => x);
    expect(e).toBeInstanceOf(ApiError);
    expect(e).toMatchObject({
      status: 0,
      message: "Can't reach Mission Control. Is `gliderbench ui` still running?",
    });
    reply({
      ok: true,
      status: 204,
      statusText: "No Content",
      json: async () => Promise.reject(new Error("empty")),
    });
    await expect(api.runs()).resolves.toBeNull();
  });
});

describe("api.stream", () => {
  it("matches the recorded dispatch, since bookkeeping, 1500 ms reconnect and close", () => {
    expect(viaJson(recordStream(api))).toEqual(streamGolden);
  });
});
