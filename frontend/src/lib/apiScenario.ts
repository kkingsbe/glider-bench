// Drives an `api` object against a mocked fetch and a fake EventSource and records everything
// it does, so the recording can be compared with another implementation or written out.
import { vi } from "vitest";
import type { Api } from "./api";

interface Call {
  url: string;
  method?: string;
  headers?: unknown;
  body?: unknown;
  keys: string[];
}
type Reply =
  { ok: boolean; status: number; statusText: string; json: () => Promise<unknown> } | Error;

const ok = (data: unknown, status = 200): Reply => ({
  ok: true,
  status,
  statusText: "OK",
  json: async () => data,
});
const bad = (status: number, statusText: string, data: () => Promise<unknown>): Reply => ({
  ok: false,
  status,
  statusText,
  json: data,
});

class FakeEventSource {
  static all: FakeEventSource[] = [];
  listeners = new Map<string, ((ev: { data: string }) => void)[]>();
  onerror: ((ev: Event) => void) | null = null;
  closed = false;
  constructor(public url: string) {
    FakeEventSource.all.push(this);
  }
  addEventListener(name: string, fn: (ev: { data: string }) => void) {
    this.listeners.set(name, [...(this.listeners.get(name) ?? []), fn]);
  }
  close() {
    this.closed = true;
  }
  emit(name: string, payload: unknown) {
    for (const fn of this.listeners.get(name) ?? []) fn({ data: JSON.stringify(payload) });
  }
}

export async function recordRequests(
  api: Api,
  ErrorClass: new (...a: never[]) => Error,
): Promise<unknown> {
  const calls: Call[] = [];
  let reply: Reply = ok({ ok: 1 });
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    calls.push({
      url,
      method: init?.method,
      headers: init?.headers,
      body: init?.body,
      keys: Object.keys(init ?? {}),
    });
    if (reply instanceof Error) throw reply;
    return reply;
  });
  const out: Record<string, unknown> = {};
  const weird = "a b/c?d&e=ü#%";
  const cases: [string, () => Promise<unknown>][] = [
    ["runs", () => api.runs()],
    ["state", () => api.state("run 1")],
    ["state-weird", () => api.state(weird)],
    ["paths", () => api.paths("r/2")],
    ["flight", () => api.flight("r", 3)],
    ["flight-zero", () => api.flight("r", 0)],
    ["heldOut", () => api.heldOut("r", 16)],
    ["createRuns", () => api.createRuns({ model: "m", n: 2, nested: { a: [1, null] } })],
    ["stopRun", () => api.stopRun(weird)],
    ["deleteRuns", () => api.deleteRuns(["a", "b"])],
    ["deleteRuns-empty", () => api.deleteRuns([])],
    ["restoreRuns", () => api.restoreRuns(["t1"])],
    ["endpoints", () => api.endpoints()],
    ["saveEndpoint", () => api.saveEndpoint({ name: "x", base_url: "http://h", api_key: null })],
    ["deleteEndpoint", () => api.deleteEndpoint(weird)],
    ["saveCostSettings", () => api.saveCostSettings({ usd_per_kwh: 0.15 })],
    ["saveCostSettings-null", () => api.saveCostSettings({ usd_per_kwh: null })],
    ["priceSuggestions", () => api.priceSuggestions({ base_url: "http://h", models: ["a", "b"] })],
    ["models-name", () => api.models("my endpoint" as never)],
    ["models-name-empty", () => api.models("" as never)],
    ["models-body", () => api.models({ base_url: "http://h", api_key: "k" } as never)],
    ["modelSettings", () => api.modelSettings("ep", "org/model")],
    ["modelSettings-nulls", () => api.modelSettings(null, null)],
    ["modelSettings-empty-model", () => api.modelSettings("ep", "")],
    ["validateModelConfig", () => api.validateModelConfig({ context_length: 1024 })],
    ["savePreset", () => api.savePreset("p 1", { seed: 3 })],
    ["deletePreset", () => api.deletePreset(weird)],
  ];
  for (const [name, fn] of cases) {
    calls.length = 0;
    reply = ok({ result: name });
    const value = await fn();
    out[name] = { value, calls: structuredClone(calls) };
  }

  const failures: [string, Reply][] = [
    ["network", new Error("connection refused")],
    ["json-error", bad(400, "Bad Request", async () => ({ error: "bad key: temperature" }))],
    ["json-error-empty", bad(400, "Bad Request", async () => ({ error: "" }))],
    ["json-no-error-key", bad(502, "Bad Gateway", async () => ({ detail: "x" }))],
    ["json-null", bad(500, "Internal Server Error", async () => null)],
    ["json-zero", bad(500, "", async () => 0)],
    ["json-string", bad(418, "Teapot", async () => "oops")],
    ["json-number-error", bad(400, "Bad", async () => ({ error: 42 }))],
    [
      "non-json",
      bad(500, "Server Error", async () => Promise.reject(new SyntaxError("Unexpected token <"))),
    ],
    ["non-json-no-text", bad(503, "", async () => Promise.reject(new SyntaxError("x")))],
    ["empty-204", ok(undefined, 204)],
    [
      "empty-ok-nonjson",
      {
        ok: true,
        status: 200,
        statusText: "OK",
        json: async () => Promise.reject(new SyntaxError("x")),
      },
    ],
    ["ok-null", ok(null)],
    ["ok-false", ok(false)],
    ["ok-list", ok([1, 2])],
  ];
  const errs: Record<string, unknown> = {};
  for (const [name, r] of failures) {
    reply = r;
    try {
      errs[name] = { resolved: await api.runs() };
    } catch (e) {
      errs[name] = {
        threw: true,
        isApiError: e instanceof ErrorClass,
        isError: e instanceof Error,
        name: (e as Error).name,
        status: (e as { status?: number }).status,
        message: (e as Error).message,
        ownKeys: Object.keys(e as object).sort(),
      };
    }
  }
  // the same through a POST (headers/body are built before the failure)
  reply = bad(409, "Conflict", async () => ({ error: "already queued" }));
  try {
    await api.stopRun("r");
  } catch (e) {
    errs["post-error"] = {
      status: (e as { status?: number }).status,
      message: (e as Error).message,
    };
  }
  out.failures = errs;
  vi.unstubAllGlobals();
  return out;
}

export function recordStream(api: Api): unknown {
  vi.useFakeTimers();
  FakeEventSource.all = [];
  vi.stubGlobal("EventSource", FakeEventSource);
  const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
  const log: unknown[] = [];
  const snap = () => FakeEventSource.all.map((e) => ({ url: e.url, closed: e.closed }));
  const handlers = {
    meta: (v: unknown) => log.push(["meta", v]),
    design: (v: unknown) => log.push(["design", v]),
    flights: (v: unknown) => log.push(["flights", v]),
    messages: (v: unknown) => log.push(["messages", v]),
    error: (v: unknown) => log.push(["error", (v as { type?: string }).type ?? "evt"]),
  };
  const err = { type: "error" } as Event;

  // since values
  const sinceUrls: string[] = [];
  for (const since of [
    0,
    7,
    -3,
    undefined as unknown as number,
    null as unknown as number,
    NaN,
    2.5,
  ]) {
    const close = api.stream("run x/1", since, {});
    sinceUrls.push(FakeEventSource.all[FakeEventSource.all.length - 1]!.url);
    close();
  }

  // dispatch + since bookkeeping + reconnect
  FakeEventSource.all = [];
  const close = api.stream("r1", 5, handlers);
  const first = FakeEventSource.all[0]!;
  first.emit("meta", { status: "running" });
  first.emit("design", { v: 1 });
  first.emit("flights", { start: 0, flights: [] });
  first.emit("messages", { reset: false, start: 5, messages: [{ i: 1 }, { i: 2 }, { i: 3 }] });
  first.emit("messages", { start: 8, messages: [{ i: 4 }] });
  first.onerror?.(err);
  const afterError = snap();
  vi.advanceTimersByTime(1499);
  const before1500 = snap();
  vi.advanceTimersByTime(1);
  const second = FakeEventSource.all[1]!;
  const at1500 = snap();
  second.emit("messages", { reset: true, start: 0, messages: [{ i: 1 }, { i: 2 }] });
  second.emit("meta", { status: "completed" });
  second.onerror?.(err);
  vi.advanceTimersByTime(1500);
  const third = FakeEventSource.all[2]!;
  third.emit("messages", { start: 2, messages: [] });
  third.emit("messages", { reset: true, start: 9, messages: [] });
  third.onerror?.(err);
  vi.advanceTimersByTime(1500);
  const urls = FakeEventSource.all.map((e) => e.url);
  const fourth = FakeEventSource.all[3]!;
  close();
  const afterClose = snap();
  fourth.onerror?.(err);
  vi.advanceTimersByTime(10_000);
  const afterCloseErr = snap();

  // close while the reconnect timer is pending
  FakeEventSource.all = [];
  const close2 = api.stream("r2", 0, handlers);
  FakeEventSource.all[0]!.onerror?.(err);
  close2();
  vi.advanceTimersByTime(10_000);
  const pendingClosed = snap();

  // handler that throws, missing handlers, unknown events
  FakeEventSource.all = [];
  errorSpy.mockClear();
  const throwing = {
    meta: () => {
      throw new Error("meta boom");
    },
    messages: () => {
      throw new Error("msg boom");
    },
  };
  const close3 = api.stream("r3", 1, throwing);
  const es3 = FakeEventSource.all[0]!;
  es3.emit("meta", {});
  es3.emit("design", {});
  es3.emit("messages", { start: 1, messages: [1, 2] });
  es3.onerror?.(err);
  vi.advanceTimersByTime(1500);
  const throwUrls = FakeEventSource.all.map((e) => e.url);
  const logged = errorSpy.mock.calls.map((c) => [c[0], (c[1] as Error).message]);
  close3();
  const listenerNames = [...es3.listeners.keys()];

  // default handlers argument
  FakeEventSource.all = [];
  const close4 = api.stream("r4", 0);
  FakeEventSource.all[0]!.emit("meta", {});
  FakeEventSource.all[0]!.onerror?.(err);
  close4();

  errorSpy.mockRestore();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  return {
    sinceUrls,
    log,
    afterError,
    before1500,
    at1500,
    urls,
    afterClose,
    afterCloseErr,
    pendingClosed,
    throwUrls,
    logged,
    listenerNames,
  };
}
