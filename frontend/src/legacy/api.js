// Every request Mission Control makes. All functions return parsed JSON and throw ApiError.

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.message = message;
  }
}

async function request(method, url, body) {
  const init = { method, headers: {} };
  if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(url, init);
  } catch (e) {
    throw new ApiError(0, "Can't reach Mission Control. Is `gliderbench ui` still running?");
  }
  let data = null;
  try { data = await res.json(); } catch { /* empty or non-JSON body */ }
  if (!res.ok) throw new ApiError(res.status, (data && data.error) || `${res.status} ${res.statusText}`);
  return data;
}

const enc = encodeURIComponent;

const api = {
  runs: () => request("GET", "/api/runs"),
  state: (runId) => request("GET", `/api/run/${enc(runId)}/state`),
  paths: (runId) => request("GET", `/api/run/${enc(runId)}/paths`),
  flight: (runId, n) => request("GET", `/api/run/${enc(runId)}/flight/${enc(n)}`),
  createRuns: (body) => request("POST", "/api/runs", body),
  stopRun: (runId) => request("POST", `/api/run/${enc(runId)}/stop`, {}),
  /** Moves finished/interrupted runs to the trash: {deleted: [{run_id, trash_id}], skipped: [{run_id, reason}]}. */
  deleteRuns: (runIds) => request("POST", "/api/runs/delete", { run_ids: runIds }),
  /** Undo for deleteRuns: {restored: [run_id], skipped: [{trash_id, reason}]}. */
  restoreRuns: (trashIds) => request("POST", "/api/runs/restore", { trash_ids: trashIds }),
  endpoints: () => request("GET", "/api/endpoints"),
  saveEndpoint: (body) => request("POST", "/api/endpoints", body),
  deleteEndpoint: (name) => request("DELETE", `/api/endpoints/${enc(name)}`),
  /** App-wide cost settings: {usd_per_kwh}. */
  saveCostSettings: (body) => request("POST", "/api/cost-settings", body),
  /** Prices from the bundled LiteLLM snapshot: {endpoint | base_url, models: [ids]}. */
  priceSuggestions: (body) => request("POST", "/api/endpoints/price-suggestions", body),
  /** `bodyOrName`: a profile name, or {base_url, api_key?}. */
  models: (bodyOrName) =>
    request("POST", "/api/endpoints/models", typeof bodyOrName === "string" ? { endpoint: bodyOrName } : bodyOrName),
  /** Bounds, presets saved here, and what an Unsloth Studio endpoint has saved for `model`. */
  modelSettings: (endpoint, model) => request("POST", "/api/endpoints/model-settings", { endpoint, model: model || null }),
  /** The config as the server will store it (sparse, extra arguments split), or a 400 naming the bad key. */
  validateModelConfig: (config) => request("POST", "/api/model-config/validate", { config }),
  savePreset: (name, config) => request("POST", "/api/model-presets", { name, config }),
  deletePreset: (name) => request("DELETE", `/api/model-presets/${enc(name)}`),

  /**
   * Live stream for one run. `handlers` has one optional function per event name:
   * meta, design, flights, messages, error. Reconnects after a drop with the latest `since`
   * (the count of messages already received). Returns close().
   */
  stream(runId, since, handlers = {}) {
    let es = null, timer = null, closed = false, got = Math.max(0, since || 0);
    const call = (name, arg) => { try { handlers[name]?.(arg); } catch (e) { console.error(`stream ${name} handler`, e); } };
    const open = () => {
      if (closed) return;
      es = new EventSource(`/api/run/${enc(runId)}/stream?since=${got}`);
      for (const name of ["meta", "design", "flights"]) {
        es.addEventListener(name, (ev) => call(name, JSON.parse(ev.data)));
      }
      es.addEventListener("messages", (ev) => {
        const d = JSON.parse(ev.data);
        got = d.reset ? d.messages.length : d.start + d.messages.length;
        call("messages", d);
      });
      es.onerror = (ev) => {
        es.close();
        es = null;
        call("error", ev);
        if (!closed) timer = setTimeout(open, 1500);
      };
    };
    open();
    return () => {
      closed = true;
      clearTimeout(timer);
      es?.close();
    };
  },
};

export default api;
