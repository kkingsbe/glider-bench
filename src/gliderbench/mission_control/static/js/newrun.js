// New run dialog (endpoint, models, repeats, mode, budget, advanced) and the endpoint manager.
import { closeBtn, makeDialog } from "./dialog.js";
import { esc, modelConfigLines, modelConfigSummary, modelName } from "./format.js";
import { openModelSettings } from "./modelsettings.js";

const STORE_KEY = "mc-newrun";
const DEFAULTS = { endpoint: null, models: [], repeats: 1, mode: "iterative", starting_design: "starter", budget: "", max_turns: 100, temperature: 0.6, max_tokens: 4096, allow_python: true, stream: true };

function loadSaved() {
  try { return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(STORE_KEY) || "{}") }; } catch { return { ...DEFAULTS }; }
}
function saveSettings(s) {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(s)); } catch { /* storage unavailable */ }
}

/* Model settings chosen in the sheet, remembered per endpoint and model across dialogs. */
const CONFIG_KEY = "mc-model-configs";
function loadConfigs() {
  try { const v = JSON.parse(localStorage.getItem(CONFIG_KEY) || "{}"); return v && typeof v === "object" ? v : {}; } catch { return {}; }
}
function saveConfigs(all) {
  try { localStorage.setItem(CONFIG_KEY, JSON.stringify(all)); } catch { /* storage unavailable */ }
}

/* the server's naming pattern: <model slug>_<iter|oneshot>_<nn> */
function slugOf(model) {
  if (!model) return "auto";
  const last = String(model).replace(/\\/g, "/").replace(/\/+$/, "").split("/").pop().toLowerCase();
  return last.replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40).replace(/_+$/, "") || "model";
}
function nextName(model, mode, existing) {
  const tag = mode === "iterative" ? "iter" : "oneshot";
  let n = 1, name;
  do { name = `${slugOf(model)}_${tag}_${String(n).padStart(2, "0")}`; n++; } while (existing.has(name));
  return name;
}

/* ================= New run ================= */

export function openNewRun({ api, onCreated }) {
  const saved = loadSaved();
  const S = {
    profiles: [], endpoint: saved.endpoint, models: [], modelsState: "loading", modelsError: "",
    picked: new Set(saved.models || []), existing: new Set(), nameTouched: false, filter: "", token: 0, busy: false,
    configs: loadConfigs(),   // { endpoint: { model id: model config } }
  };
  const cfgOf = (model) => S.configs[S.endpoint]?.[model] || null;
  function setCfg(model, cfg) {
    const forEndpoint = { ...(S.configs[S.endpoint] || {}) };
    if (cfg && Object.keys(cfg).length) forEndpoint[model] = cfg; else delete forEndpoint[model];
    S.configs = { ...S.configs, [S.endpoint]: forEndpoint };
    saveConfigs(S.configs);
  }
  const dlg = makeDialog(`
    <form id="nr" novalidate>
      <div class="sheet-head"><h2>New run</h2>${closeBtn}</div>
      <div class="sheet-body">
        <div class="banner-err" id="nr-top" role="alert"></div>
        <div class="field">
          <label class="lbl" for="nr-endpoint">Endpoint</label>
          <div class="row"><select class="select" id="nr-endpoint"></select><button type="button" class="btn" id="nr-manage">Manage endpoints…</button></div>
          <div class="field-err" data-err="endpoint"></div>
        </div>
        <div class="field">
          <span class="lbl" id="nr-models-lbl">Models</span>
          <input class="input" id="nr-mfilter" type="search" placeholder="Filter models" aria-label="Filter models" hidden>
          <div class="models-box" id="nr-models" role="group" aria-labelledby="nr-models-lbl"></div>
          <span class="hint" id="nr-mhint"></span>
          <div class="field-err" data-err="models"></div>
        </div>
        <div class="grid-3">
          <label class="field"><span class="lbl">Repeats</span><input class="input" id="nr-repeats" type="number" min="1" max="20" step="1"><span class="field-err" data-err="repeats"></span></label>
          <fieldset class="field"><legend>Mode</legend>
            <div class="seg" role="radiogroup" aria-label="Mode">
              <label><input type="radio" name="mode" value="iterative">Iterative</label>
              <label><input type="radio" name="mode" value="one_shot">One-shot</label>
            </div><span class="field-err" data-err="mode"></span></fieldset>
          <label class="field"><span class="lbl">Flight budget</span><input class="input" id="nr-budget" type="number" min="0" max="200" step="1"><span class="field-err" data-err="budget"></span></label>
        </div>
        <fieldset class="field"><legend>Starting design</legend>
          <div class="seg" role="radiogroup" aria-label="Starting design">
            <label><input type="radio" name="starting_design" value="starter">Starter</label>
            <label><input type="radio" name="starting_design" value="blank">Blank</label>
          </div>
          <span class="hint">Blank starts with no design.yaml; README.md and DESIGN_SCHEMA.md are still provided.</span>
          <span class="field-err" data-err="starting_design"></span>
        </fieldset>
        <details class="adv" id="nr-adv"><summary>Advanced</summary>
          <div class="adv-body">
            <div class="grid-3">
              <label class="field"><span class="lbl">Max turns</span><input class="input" id="nr-turns" type="number" min="1" max="500" step="1"><span class="field-err" data-err="max_turns"></span></label>
              <label class="field"><span class="lbl">Temperature</span><input class="input" id="nr-temp" type="number" min="0" max="2" step="0.1"><span class="field-err" data-err="temperature"></span></label>
              <label class="field"><span class="lbl">Max tokens</span><input class="input" id="nr-tokens" type="number" min="256" max="65536" step="256"><span class="field-err" data-err="max_tokens"></span></label>
            </div>
            <div class="checks">
              <label class="check"><input type="checkbox" id="nr-python"> Allow run_python</label>
              <label class="check"><input type="checkbox" id="nr-stream"> Stream tokens</label>
            </div>
          </div>
        </details>
        <label class="field" id="nr-name-wrap" hidden><span class="lbl">Run name</span><input class="input mono" id="nr-name" autocomplete="off" spellcheck="false"><span class="field-err" data-err="name"></span></label>
      </div>
      <div class="sheet-foot">
        <span class="summary" id="nr-summary" aria-live="polite"></span>
        <button type="button" class="btn" data-close>Cancel</button>
        <button type="submit" class="btn primary" id="nr-submit">Queue run</button>
      </div>
    </form>`);
  const $ = (s) => dlg.querySelector(s);
  const form = $("#nr");

  /* --- initial control values --- */
  $("#nr-repeats").value = saved.repeats;
  form.elements.mode.value = saved.mode === "one_shot" ? "one_shot" : "iterative";
  form.elements.starting_design.value = saved.starting_design === "blank" ? "blank" : "starter";
  $("#nr-budget").value = saved.budget ?? "";
  $("#nr-turns").value = saved.max_turns;
  $("#nr-temp").value = saved.temperature;
  $("#nr-tokens").value = saved.max_tokens;
  $("#nr-python").checked = !!saved.allow_python;
  $("#nr-stream").checked = !!saved.stream;

  const mode = () => form.elements.mode.value;
  const picked = () => [...S.picked];
  const total = () => Math.max(1, S.picked.size) * (parseInt($("#nr-repeats").value, 10) || 1);

  function clearErrors() {
    $("#nr-top").textContent = "";
    dlg.querySelectorAll("[data-err]").forEach((n) => { n.textContent = ""; });
    dlg.querySelectorAll("[aria-invalid]").forEach((n) => n.removeAttribute("aria-invalid"));
  }
  const FIELD_INPUT = { endpoint: "#nr-endpoint", models: "#nr-models", repeats: "#nr-repeats", budget: "#nr-budget", max_turns: "#nr-turns", temperature: "#nr-temp", max_tokens: "#nr-tokens", name: "#nr-name" };
  function showError(msg) {
    const m = /'(\w+)'/.exec(msg);
    const key = m && FIELD_INPUT[m[1]] ? m[1] : /already exists/.test(msg) ? "name" : /Unknown endpoint/.test(msg) ? "endpoint" : null;
    if (!key) { $("#nr-top").textContent = msg; $("#nr-top").scrollIntoView?.({ block: "nearest" }); return; }
    const slot = dlg.querySelector(`[data-err="${key}"]`);
    slot.textContent = msg;
    const input = $(FIELD_INPUT[key]);
    if (input.closest("details")) input.closest("details").open = true;
    input.setAttribute("aria-invalid", "true");
    input.focus?.();
  }

  /* --- endpoints and models --- */
  function paintEndpoints() {
    const sel = $("#nr-endpoint");
    sel.innerHTML = S.profiles.map((p) => `<option value="${esc(p.name)}">${esc(p.name)} · ${esc(p.base_url.replace(/^https?:\/\//, ""))}</option>`).join("") || `<option value="">No endpoints</option>`;
    if (!S.profiles.some((p) => p.name === S.endpoint)) S.endpoint = S.profiles[0]?.name ?? null;
    sel.value = S.endpoint ?? "";
  }

  async function loadModels() {
    const token = ++S.token;
    S.modelsState = "loading";
    paintModels();
    if (!S.endpoint) { S.modelsState = "error"; S.modelsError = "Add an endpoint first."; paintModels(); return; }
    try {
      const { models } = await api.models(S.endpoint);
      if (token !== S.token) return;
      S.models = models;
      S.modelsState = "ok";
      const ids = new Set(models.map((m) => m.id));
      for (const id of [...S.picked]) if (!ids.has(id)) S.picked.delete(id);
    } catch (e) {
      if (token !== S.token) return;
      S.modelsState = "error";
      S.modelsError = e.message;
    }
    paintModels();
  }

  function paintModels() {
    const box = $("#nr-models"), fil = $("#nr-mfilter");
    fil.hidden = !(S.modelsState === "ok" && S.models.length > 8);
    if (S.modelsState === "loading") { box.innerHTML = `<div class="note">Loading models…</div>`; box.setAttribute("aria-busy", "true"); }
    else {
      box.removeAttribute("aria-busy");
      if (S.modelsState === "error") {
        box.innerHTML = `<div class="note"><span class="field-err">${esc(S.modelsError)}</span><br><button type="button" class="btn small" data-retry style="margin-top:8px">Retry</button></div>`;
      } else if (!S.models.length) box.innerHTML = `<div class="note">The endpoint lists no models.</div>`;
      else {
        const f = S.filter.toLowerCase();
        const shown = S.models.filter((m) => !f || m.id.toLowerCase().includes(f));
        box.innerHTML = shown.map((m) => {
          const cfg = cfgOf(m.id), sum = modelConfigSummary(cfg);
          const tip = sum ? modelConfigLines(cfg).join("\n") : "Context, KV cache, speculative decoding, extra arguments, sampling";
          return `<div class="m-row"><label><input type="checkbox" value="${esc(m.id)}" ${S.picked.has(m.id) ? "checked" : ""}><span class="mono" title="${esc(m.id)}">${esc(m.id)}</span>${m.loaded ? `<span class="loaded">loaded</span>` : ""}</label>` +
            `<button type="button" class="btn small quiet m-set${sum ? " on" : ""}" data-settings="${esc(m.id)}" title="${esc(tip)}" aria-label="Model settings for ${esc(m.id)}${sum ? `: ${esc(sum)}` : ""}">${sum ? esc(sum) : "Settings"}</button></div>`;
        }).join("") || `<div class="note">No model matches.</div>`;
      }
    }
    paintHint();
  }
  function paintHint() {
    const n = S.picked.size;
    const custom = picked().filter((id) => cfgOf(id)).length;
    $("#nr-mhint").textContent = n
      ? `${n} model${n === 1 ? "" : "s"} selected${custom ? `, ${custom} with its own settings` : ""}.`
      : "Auto-detect the loaded model";
    paintDerived();
  }

  /* --- derived: budget field, run name, summary --- */
  function paintDerived() {
    const one = mode() === "one_shot";
    const b = $("#nr-budget");
    b.disabled = one;
    if (one) b.value = "";
    b.placeholder = one ? "0" : "20";
    const n = S.picked.size, r = parseInt($("#nr-repeats").value, 10) || 1, t = total();
    const wrap = $("#nr-name-wrap");
    wrap.hidden = t !== 1;
    if (t === 1 && !S.nameTouched) $("#nr-name").value = nextName(picked()[0] ?? null, mode(), S.existing);
    let what;
    if (n > 1 && r > 1) what = `${n} models × ${r} repeats`;
    else if (n > 1) what = `${n} models`;
    else if (r > 1) what = `${r} repeats of ${n === 1 ? "1 model" : "the loaded model"}`;
    else what = n === 1 ? "1 model" : "the loaded model";
    $("#nr-summary").textContent = t === 1 ? `Queues 1 run on ${what}` : `Queues ${t} runs: ${what}, one at a time`;
    $("#nr-submit").textContent = t === 1 ? "Queue run" : `Queue ${t} runs`;
  }

  /* --- events --- */
  $("#nr-endpoint").addEventListener("change", (e) => { S.endpoint = e.target.value; S.picked.clear(); loadModels(); });
  $("#nr-models").addEventListener("change", (e) => {
    if (e.target.type !== "checkbox") return;
    e.target.checked ? S.picked.add(e.target.value) : S.picked.delete(e.target.value);
    paintHint();
  });
  $("#nr-models").addEventListener("click", (e) => {
    if (e.target.closest("[data-retry]")) { loadModels(); return; }
    const btn = e.target.closest("[data-settings]");
    if (!btn) return;
    const model = btn.dataset.settings;
    openModelSettings({
      api, endpoint: S.endpoint, model, config: cfgOf(model),
      onApply: (cfg) => {
        setCfg(model, cfg);
        if (cfg) S.picked.add(model);   // settings are for a run of this model
        paintModels();
        $("#nr-models").querySelector(`[data-settings="${CSS.escape(model)}"]`)?.focus();
      },
    });
  });
  $("#nr-mfilter").addEventListener("input", (e) => { S.filter = e.target.value; paintModels(); });
  form.addEventListener("input", (e) => { if (e.target.id === "nr-name") S.nameTouched = true; });
  form.addEventListener("change", (e) => { if (e.target.id === "nr-repeats" || e.target.name === "mode") paintDerived(); });
  $("#nr-repeats").addEventListener("input", paintDerived);
  $("#nr-manage").addEventListener("click", () => {
    openEndpointManager({ api, onChange: async () => { await refreshProfiles(); loadModels(); } });
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (S.busy) return;
    clearErrors();
    const num = (id, label, key) => {
      const v = $(id).value.trim();
      if (v === "" || isNaN(Number(v))) { showError(`'${key}' must be a number`); return undefined; }
      return Number(v);
    };
    const repeats = num("#nr-repeats", "Repeats", "repeats");
    const max_turns = num("#nr-turns", "Max turns", "max_turns");
    const temperature = num("#nr-temp", "Temperature", "temperature");
    const max_tokens = num("#nr-tokens", "Max tokens", "max_tokens");
    if ([repeats, max_turns, temperature, max_tokens].includes(undefined)) return;
    const one = mode() === "one_shot";
    const bv = $("#nr-budget").value.trim();
    const body = {
      endpoint: S.endpoint, models: picked(), repeats, mode: mode(),
      starting_design: form.elements.starting_design.value,
      budget: one ? 0 : bv === "" ? null : Number(bv),
      max_turns, temperature, max_tokens, allow_python: $("#nr-python").checked, stream: $("#nr-stream").checked,
    };
    if (total() === 1) body.name = $("#nr-name").value.trim();
    const configs = Object.fromEntries(picked().map((id) => [id, cfgOf(id)]).filter(([, c]) => c));
    if (Object.keys(configs).length) body.model_configs = configs;
    S.busy = true;
    const btn = $("#nr-submit");
    btn.disabled = true;
    try {
      const { run_ids } = await api.createRuns(body);
      saveSettings({ endpoint: S.endpoint, models: picked(), repeats, mode: mode(), starting_design: body.starting_design, budget: one ? "" : bv, max_turns, temperature, max_tokens, allow_python: body.allow_python, stream: body.stream });
      dlg.close();
      onCreated?.(run_ids);
    } catch (err) {
      showError(err.message);
    } finally {
      S.busy = false;
      btn.disabled = false;
    }
  });

  async function refreshProfiles() {
    try { S.profiles = (await api.endpoints()).profiles; } catch (e) { S.profiles = []; $("#nr-top").textContent = e.message; }
    paintEndpoints();
  }

  paintDerived();
  dlg.showModal();
  (async () => {
    api.runs().then((d) => { S.existing = new Set(d.runs.map((r) => r.run_id)); if (!S.nameTouched) paintDerived(); }).catch(() => {});
    await refreshProfiles();
    loadModels();
  })();
  return dlg;
}

/* ================= Endpoint manager ================= */

export function openEndpointManager({ api, onChange }) {
  const S = { profiles: [], current: null /* name, or null for a new profile */, confirmDelete: false, testToken: 0, changed: false };
  const dlg = makeDialog(`
    <div class="sheet-head"><h2>Endpoints</h2>${closeBtn}</div>
    <div class="ep-layout">
      <div class="ep-list" id="ep-list" role="list" aria-label="Saved endpoints"></div>
      <form class="ep-form" id="ep-form" novalidate autocomplete="off">
        <div class="banner-err" id="ep-top" role="alert"></div>
        <label class="field"><span class="lbl">Name</span><input class="input" id="ep-name" autocomplete="off" spellcheck="false"><span class="field-err" data-err="name"></span></label>
        <label class="field"><span class="lbl">Base URL</span><input class="input mono" id="ep-url" placeholder="http://localhost:8888/v1" autocomplete="off" spellcheck="false"><span class="field-err" data-err="base_url"></span></label>
        <label class="field"><span class="lbl">API key</span>
          <span class="row"><input class="input" id="ep-key" type="password" autocomplete="new-password"><button type="button" class="btn" id="ep-rmkey" hidden>Remove key</button></span></label>
        <label class="field"><span class="lbl">Default model</span><input class="input mono" id="ep-model" placeholder="Optional" autocomplete="off" spellcheck="false"></label>
        <div class="row"><button type="button" class="btn" id="ep-test">Test connection</button><span class="test-result" id="ep-result" role="status"></span></div>
      </form>
    </div>
    <div class="sheet-foot">
      <button type="button" class="btn danger" id="ep-delete" hidden>Delete endpoint</button>
      <span class="summary" id="ep-msg" role="status"></span>
      <button type="button" class="btn" data-close>Done</button>
      <button type="submit" form="ep-form" class="btn primary" id="ep-save">Save endpoint</button>
    </div>`);
  const $ = (s) => dlg.querySelector(s);
  const cur = () => S.profiles.find((p) => p.name === S.current) || null;

  function paintList() {
    $("#ep-list").innerHTML =
      S.profiles.map((p) => `<button type="button" class="ep-item" role="listitem" data-name="${esc(p.name)}" aria-current="${p.name === S.current}"><b>${esc(p.name)}</b>${p.has_key ? ` <span class="dim">· key saved</span>` : ""}<span class="sub mono">${esc(p.base_url)}</span></button>`).join("") +
      `<div style="padding:8px 16px"><button type="button" class="btn small" data-new>Add endpoint</button></div>`;
  }

  function paintForm() {
    const p = cur();
    $("#ep-name").value = p ? p.name : "";
    $("#ep-name").readOnly = !!p;
    $("#ep-url").value = p ? p.base_url : "";
    $("#ep-key").value = "";
    $("#ep-key").placeholder = p && p.has_key ? "Saved — leave blank to keep" : "Optional";
    $("#ep-model").value = p ? p.default_model || "" : "";
    $("#ep-rmkey").hidden = !(p && p.has_key);
    $("#ep-delete").hidden = !p;
    $("#ep-delete").textContent = "Delete endpoint";
    S.confirmDelete = false;
    $("#ep-save").textContent = p ? "Save changes" : "Add endpoint";
    clearMsgs();
  }
  function clearMsgs() {
    $("#ep-top").textContent = "";
    dlg.querySelectorAll("[data-err]").forEach((n) => { n.textContent = ""; });
    $("#ep-result").textContent = ""; $("#ep-result").className = "test-result";
    $("#ep-msg").textContent = "";
  }

  async function reload(select) {
    try { S.profiles = (await api.endpoints()).profiles; } catch (e) { S.profiles = []; $("#ep-top").textContent = e.message; }
    if (select !== undefined) S.current = select;
    if (S.current && !cur()) S.current = null;
    if (select === undefined && S.current === null && S.profiles.length && !S.initDone) S.current = S.profiles[0].name;
    S.initDone = true;
    paintList();
    paintForm();
  }

  $("#ep-list").addEventListener("click", (e) => {
    const item = e.target.closest(".ep-item");
    if (item) { S.current = item.dataset.name; paintList(); paintForm(); }
    else if (e.target.closest("[data-new]")) { S.current = null; paintList(); paintForm(); $("#ep-name").focus(); }
  });

  $("#ep-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    clearMsgs();
    const p = cur();
    const body = { name: $("#ep-name").value.trim(), base_url: $("#ep-url").value.trim(), default_model: $("#ep-model").value.trim() };
    const key = $("#ep-key").value;
    if (key) body.api_key = key;
    if (!body.name) { dlg.querySelector("[data-err=name]").textContent = "Give the endpoint a name."; $("#ep-name").focus(); return; }
    if (!body.base_url) { dlg.querySelector("[data-err=base_url]").textContent = "Enter the base URL, e.g. http://localhost:8888/v1"; $("#ep-url").focus(); return; }
    try {
      await api.saveEndpoint(body);
      S.changed = true;
      await reload(body.name);
      $("#ep-msg").textContent = p ? "Changes saved." : "Endpoint added.";
    } catch (err) {
      const slot = /name/i.test(err.message) ? "name" : /url/i.test(err.message) ? "base_url" : null;
      if (slot) dlg.querySelector(`[data-err=${slot}]`).textContent = err.message; else $("#ep-top").textContent = err.message;
    }
  });

  $("#ep-rmkey").addEventListener("click", async () => {
    const p = cur();
    if (!p) return;
    try {
      await api.saveEndpoint({ name: p.name, base_url: p.base_url, default_model: p.default_model || "", api_key: "" });
      S.changed = true;
      await reload(p.name);
      $("#ep-msg").textContent = "Key removed.";
    } catch (err) { $("#ep-top").textContent = err.message; }
  });

  $("#ep-delete").addEventListener("click", async () => {
    const p = cur();
    if (!p) return;
    if (!S.confirmDelete) {
      S.confirmDelete = true;
      $("#ep-delete").textContent = `Confirm: delete ${p.name}`;
      setTimeout(() => { if (S.confirmDelete) { S.confirmDelete = false; $("#ep-delete").textContent = "Delete endpoint"; } }, 5000);
      return;
    }
    try {
      await api.deleteEndpoint(p.name);
      S.changed = true;
      await reload(null);
      $("#ep-msg").textContent = `Deleted ${p.name}.`;
    } catch (err) { $("#ep-top").textContent = err.message; }
  });

  $("#ep-test").addEventListener("click", async () => {
    const res = $("#ep-result");
    const url = $("#ep-url").value.trim(), key = $("#ep-key").value, p = cur();
    if (!url) { res.className = "test-result bad"; res.textContent = "Enter a base URL first."; return; }
    const token = ++S.testToken;
    res.className = "test-result"; res.textContent = "Testing…";
    try {
      // an unchanged saved profile with no new key is tested by name so its saved key is used
      const { models } = p && url === p.base_url && !key ? await api.models(p.name) : await api.models({ base_url: url, api_key: key || undefined });
      if (token !== S.testToken) return;
      const loaded = models.filter((m) => m.loaded).length;
      res.className = "test-result ok";
      res.textContent = `Reachable · ${models.length} model${models.length === 1 ? "" : "s"}${loaded ? `, ${loaded} loaded` : ""}`;
    } catch (err) {
      if (token !== S.testToken) return;
      res.className = "test-result bad";
      res.textContent = err.message;
    }
  });

  dlg.addEventListener("close", () => { onChange?.(); });
  dlg.showModal();
  reload();
  return dlg;
}
