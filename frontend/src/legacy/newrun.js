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
const MODE_TAGS = { iterative: "iter", sample_efficient: "sampleeff", one_shot: "oneshot" };
function nextName(model, mode, existing) {
  const tag = MODE_TAGS[mode] || "iter";
  let n = 1, name;
  do { name = `${slugOf(model)}_${tag}_${String(n).padStart(2, "0")}`; n++; } while (existing.has(name));
  return name;
}

/* Settings a run records that the form has no field for (CLI and sweep runs); Run again carries them over unchanged. */
const INHERITED = [
  ["track", (v) => `track ${v}`],
  ["split", (v) => `split ${v}`],
  ["noisy_sensors", (v) => `noisy sensors ${v ? "on" : "off"}`],
  ["construction_class", (v) => `class ${String(v).replace(/_/g, " ")}`],
  ["python_sandbox", (v) => `Python sandbox ${v}`],
];
const normUrl = (u) => String(u || "").trim().toLowerCase().replace(/\/+$/, "").replace(/\/v1$/, "");

/** The form values for queueing `meta`'s run again: its params, falling back to what the run page knows. */
function sourceSettings(meta) {
  const p = meta.params || {};
  const pick = (v, d) => (v === undefined || v === null ? d : v);
  const mode = pick(p.mode, meta.mode) || "iterative";
  const model = pick(p.model, meta.model && meta.model !== "unknown" ? meta.model : null);
  const inherited = Object.fromEntries(INHERITED.map(([k]) => [k, p[k]]).filter(([, v]) => v !== undefined && v !== null));
  return {
    run_id: meta.run_id, endpoint: p.endpoint || null, base_url: p.base_url || meta.base_url || "",
    models: model ? [model] : [], repeats: 1, mode,
    starting_design: pick(p.starting_design, meta.starting_design) === "blank" ? "blank" : "starter",
    design_version: p.design_version ?? meta.design_version ?? 1,
    budget: mode === "one_shot" || p.budget == null ? "" : p.budget,
    max_turns: pick(p.max_turns, meta.max_turns ?? DEFAULTS.max_turns),
    temperature: pick(p.temperature, DEFAULTS.temperature), max_tokens: pick(p.max_tokens, DEFAULTS.max_tokens),
    allow_python: pick(p.allow_python, true), stream: pick(p.stream, true),
    model_config: p.model_config && Object.keys(p.model_config).length ? p.model_config : null,
    inherited,
  };
}

/* ================= New run ================= */

/** `from`: a run's meta. The dialog then becomes Run again, filled in with that run's settings; nothing is remembered until it is queued. */
export function openNewRun({ api, onCreated, from = null }) {
  const src = from ? sourceSettings(from) : null;
  const saved = src || loadSaved();
  const S = {
    profiles: [], endpoint: saved.endpoint, models: [], modelsState: "loading", modelsError: "",
    picked: new Set(saved.models || []), existing: new Set(), nameTouched: false, filter: "", token: 0, busy: false,
    configs: loadConfigs(),   // { endpoint: { model id: model config } }
    // Run again: the source's model stays offered even when the endpoint does not list it, and its
    // settings apply to it (kept here, not in the remembered per-model settings).
    keep: new Set(src ? src.models : []),
    // Run again: the source's model gets exactly the source's settings, none included (never the ones remembered for that model)
    srcCfg: src ? { model: src.models[0] ?? null, cfg: src.model_config } : null,
    needPick: false, epResolved: !src,
  };
  const cfgOf = (model) => (S.srcCfg && S.srcCfg.model === model ? S.srcCfg.cfg : S.configs[S.endpoint]?.[model]) || null;
  function setCfg(model, cfg) {
    if (S.srcCfg && S.srcCfg.model === model) { S.srcCfg.cfg = cfg && Object.keys(cfg).length ? cfg : null; return; }
    const forEndpoint = { ...(S.configs[S.endpoint] || {}) };
    if (cfg && Object.keys(cfg).length) forEndpoint[model] = cfg; else delete forEndpoint[model];
    S.configs = { ...S.configs, [S.endpoint]: forEndpoint };
    saveConfigs(S.configs);
  }
  const dlg = makeDialog(`
    <form id="nr" novalidate>
      <div class="sheet-head"><h2>${src ? `Run again <span class="dim mono">from ${esc(src.run_id)}</span>` : "New run"}</h2>${closeBtn}</div>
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
            <div class="seg${src && src.mode === "sample_efficient" ? " seg-tight" : ""}" role="radiogroup" aria-label="Mode">
              <label><input type="radio" name="mode" value="iterative">Iterative</label>
              ${src && src.mode === "sample_efficient" ? `<label title="Sample-efficient"><input type="radio" name="mode" value="sample_efficient">Sample-eff.</label>` : ""}
              <label><input type="radio" name="mode" value="one_shot">One-shot</label>
            </div><span class="field-err" data-err="mode"></span></fieldset>
          <label class="field"><span class="lbl">Flight budget</span><input class="input" id="nr-budget" type="number" min="0" max="200" step="1"><span class="field-err" data-err="budget"></span></label>
        </div>
        <fieldset class="field"><legend>Design format</legend>
          <div class="seg" role="radiogroup" aria-label="Design format">
            <label><input type="radio" name="design_version" value="2">v2 · Member graph</label>
            <label><input type="radio" name="design_version" value="1">v1 · Legacy</label>
          </div>
          <span class="field-err" data-err="design_version"></span>
        </fieldset>
        <fieldset class="field"><legend>Starting design</legend>
          <div class="seg" role="radiogroup" aria-label="Starting design">
            <label><input type="radio" name="starting_design" value="starter">Starter</label>
            <label><input type="radio" name="starting_design" value="blank">Blank</label>
          </div>
          <span class="hint">Both starts include the full schema. Blank leaves design.yaml for the agent to create.</span>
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
        ${src && Object.keys(src.inherited).length ? `<div class="field"><span class="lbl">Also from ${esc(src.run_id)}</span>
          <span class="mono">${esc(INHERITED.filter(([k]) => k in src.inherited).map(([k, f]) => f(src.inherited[k])).join(" · "))}</span>
          <span class="hint">The form has no field for these; the new run keeps them as they were.</span></div>` : ""}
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
  form.elements.mode.value = saved.mode === "one_shot" ? "one_shot" : src && saved.mode === "sample_efficient" ? "sample_efficient" : "iterative";
  form.elements.starting_design.value = saved.starting_design === "blank" ? "blank" : "starter";
  form.elements.design_version.value = String(src?.design_version ?? 2);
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
  /* Run again, once the profiles are in: use the source's endpoint, or for a run started without a saved one
     (CLI, sweep) a profile at the same address; otherwise leave the picker empty until one is chosen. */
  function resolveSourceEndpoint() {
    if (S.epResolved) return;
    S.epResolved = true;
    if (S.profiles.some((p) => p.name === S.endpoint)) return;
    const match = !src.endpoint && src.base_url ? S.profiles.find((p) => normUrl(p.base_url) === normUrl(src.base_url)) : null;
    if (match) { S.endpoint = match.name; return; }
    S.endpoint = null;
    S.needPick = true;
    const note = dlg.querySelector('[data-err="endpoint"]');
    note.textContent = src.endpoint
      ? `Endpoint '${src.endpoint}' no longer exists. Pick one to run on.`
      : `${src.run_id} ran on ${src.base_url || "an address"} directly, not a saved endpoint. Pick one to run on.`;
    $("#nr-endpoint").setAttribute("aria-invalid", "true");
  }
  function paintEndpoints() {
    const sel = $("#nr-endpoint");
    const opts = S.profiles.map((p) => `<option value="${esc(p.name)}">${esc(p.name)} · ${esc(p.base_url.replace(/^https?:\/\//, ""))}</option>`).join("");
    if (S.needPick && opts) {
      sel.innerHTML = `<option value="" disabled selected>Pick an endpoint</option>${opts}`;
      sel.value = "";
      paintDerived();
      return;
    }
    sel.innerHTML = opts || `<option value="">No endpoints</option>`;
    if (!S.profiles.some((p) => p.name === S.endpoint)) S.endpoint = S.profiles[0]?.name ?? null;
    sel.value = S.endpoint ?? "";
  }

  async function loadModels() {
    const token = ++S.token;
    S.modelsState = "loading";
    paintModels();
    if (!S.endpoint) { S.modelsState = "error"; S.modelsError = S.needPick ? "Pick an endpoint to list its models." : "Add an endpoint first."; paintModels(); return; }
    try {
      let { models } = await api.models(S.endpoint);
      if (token !== S.token) return;
      // Run again: the source's model is asked for by name even if this endpoint does not list it
      const listed = new Set(models.map((m) => m.id));
      models = [...models, ...[...S.keep].filter((id) => !listed.has(id)).map((id) => ({ id, unlisted: true }))];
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
        box.innerHTML = S.needPick
          ? `<div class="note">${esc(S.modelsError)}</div>`
          : `<div class="note"><span class="field-err">${esc(S.modelsError)}</span><br><button type="button" class="btn small" data-retry style="margin-top:8px">Retry</button></div>`;
      } else if (!S.models.length) box.innerHTML = `<div class="note">The endpoint lists no models.</div>`;
      else {
        const f = S.filter.toLowerCase();
        const shown = S.models.filter((m) => !f || m.id.toLowerCase().includes(f));
        box.innerHTML = shown.map((m) => {
          const cfg = cfgOf(m.id), sum = modelConfigSummary(cfg);
          const tip = sum ? modelConfigLines(cfg).join("\n") : "Context, KV cache, speculative decoding, extra arguments, sampling";
          return `<div class="m-row"><label><input type="checkbox" value="${esc(m.id)}" ${S.picked.has(m.id) ? "checked" : ""}><span class="mono" title="${esc(m.id)}">${esc(m.id)}</span>${m.loaded ? `<span class="loaded">loaded</span>` : ""}${m.unlisted ? `<span class="dim" title="This endpoint does not list this model. The run asks for it by name anyway.">not listed</span>` : ""}</label>` +
            `<button type="button" class="btn small quiet m-set${sum ? " on" : ""}" data-settings="${esc(m.id)}" title="${esc(tip)}" aria-label="Model settings for ${esc(m.id)}${sum ? `: ${esc(sum)}` : ""}">${sum ? esc(sum) : "Settings"}</button></div>`;
        }).join("") || `<div class="note">No model matches.</div>`;
      }
    }
    paintHint();
  }
  function paintHint() {
    const n = S.picked.size;
    const custom = picked().filter((id) => cfgOf(id)).length;
    const autoCfg = !n && cfgOf(null) ? ` · settings ${modelConfigSummary(cfgOf(null))}` : "";
    $("#nr-mhint").textContent = n
      ? `${n} model${n === 1 ? "" : "s"} selected${custom ? `, ${custom} with its own settings` : ""}.`
      : `Auto-detect the loaded model${autoCfg}`;
    paintDerived();
  }

  /* --- derived: budget field, run name, summary --- */
  function paintDerived() {
    const one = mode() === "one_shot";
    const b = $("#nr-budget");
    b.disabled = one;
    if (one) b.value = "";
    b.placeholder = one ? "0" : mode() === "sample_efficient" ? "5" : "20";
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
    $("#nr-submit").disabled = S.busy || S.needPick;
  }

  /* --- events --- */
  $("#nr-endpoint").addEventListener("change", (e) => {
    S.endpoint = e.target.value;
    if (S.needPick) {
      S.needPick = false;
      dlg.querySelector('[data-err="endpoint"]').textContent = "";
      e.target.removeAttribute("aria-invalid");
      paintEndpoints();
      paintDerived();
    }
    if (!src) S.picked.clear();   // Run again keeps the source's model picked on any endpoint
    loadModels();
  });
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
    if (S.busy || S.needPick) return;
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
      design_version: Number(form.elements.design_version.value),
      budget: one ? 0 : bv === "" ? null : Number(bv),
      max_turns, temperature, max_tokens, allow_python: $("#nr-python").checked, stream: $("#nr-stream").checked,
    };
    if (total() === 1) body.name = $("#nr-name").value.trim();
    const configs = Object.fromEntries(picked().map((id) => [id, cfgOf(id)]).filter(([, c]) => c));
    if (Object.keys(configs).length) body.model_configs = configs;
    if (!picked().length && cfgOf(null)) body.model_config = cfgOf(null);   // Run again of an auto-detected model that had settings
    if (src) { Object.assign(body, src.inherited); body.copied_from = src.run_id; }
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
    resolveSourceEndpoint();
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
  const S = { profiles: [], settings: {}, current: null /* name, or null for a new profile */, confirmDelete: false, testToken: 0, changed: false };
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
        <fieldset class="ep-cost">
          <legend>Cost</legend>
          <div class="seg" role="radiogroup" aria-label="How runs on this endpoint are charged">
            <label><input type="radio" name="ep-cost-mode" value="">Not tracked</label>
            <label><input type="radio" name="ep-cost-mode" value="tokens">API tokens</label>
            <label><input type="radio" name="ep-cost-mode" value="energy">Electricity</label>
          </div>
          <p class="hint" id="ep-cost-hint"></p>
          <div class="grid-2" id="ep-energy">
            <label class="field"><span class="lbl">Power draw while the model answers (W)</span><input class="input mono" id="ep-watts" inputmode="decimal" placeholder="e.g. 450" autocomplete="off"><span class="field-err" data-err="watts"></span></label>
            <label class="field"><span class="lbl">Electricity price for this endpoint ($/kWh)</span><input class="input mono" id="ep-kwh" inputmode="decimal" autocomplete="off"><span class="field-err" data-err="usd_per_kwh"></span></label>
          </div>
          <div class="ep-prices" id="ep-prices">
            <div class="ep-prices-head"><span class="lbl" id="ep-prices-lbl"></span>
              <span class="row"><button type="button" class="btn small" id="ep-load-models">Add listed models</button><button type="button" class="btn small" id="ep-prefill">Prefill prices</button><button type="button" class="btn small" id="ep-add-row">Add model</button></span></div>
            <table class="ep-price-table"><thead></thead><tbody id="ep-price-rows"></tbody></table>
            <p class="hint" id="ep-prices-note" role="status"></p>
          </div>
        </fieldset>
      </form>
    </div>
    <div class="sheet-foot">
      <button type="button" class="btn danger" id="ep-delete" hidden>Delete endpoint</button>
      <span class="summary" id="ep-msg" role="status"></span>
      <button type="button" class="btn" data-close>Done</button>
      <button type="submit" form="ep-form" class="btn primary" id="ep-save">Save endpoint</button>
    </div>`, "ep");
  const $ = (s) => dlg.querySelector(s);
  const cur = () => S.profiles.find((p) => p.name === S.current) || null;

  function paintList() {
    $("#ep-list").innerHTML =
      S.profiles.map((p) => `<button type="button" class="ep-item" role="listitem" data-name="${esc(p.name)}" aria-current="${p.name === S.current}"><b>${esc(p.name)}</b>${p.has_key ? ` <span class="dim">· key saved</span>` : ""}<span class="sub mono">${esc(p.base_url)}</span></button>`).join("") +
      `<div style="padding:8px 16px"><button type="button" class="btn small" data-new>Add endpoint</button></div>` +
      `<form class="ep-global" id="ep-global" novalidate><label class="field"><span class="lbl">Electricity price, all endpoints ($/kWh)</span>
        <span class="row"><input class="input mono" id="ep-gkwh" inputmode="decimal" placeholder="e.g. 0.15" value="${esc(S.settings.usd_per_kwh ?? "")}" autocomplete="off"><button type="submit" class="btn small">Save</button></span></label>
        <span class="hint">Used by every endpoint charged for electricity that has no price of its own.</span></form>`;
  }

  /* ---- cost section ---- */
  const COST_HINT = {
    "": "Runs on this endpoint still record tokens and model time, but no dollar cost.",
    tokens: "Each model call is charged for the tokens it used at the prices below ($ per 1M tokens). A model with no input or output price shows its cost as —. When the provider reports its own charge (OpenRouter does), that number is used.",
    energy: "Each run is charged for the seconds the model spends answering × watts × $/kWh. Simulator and evaluation time are not counted.",
  };
  const costMode = () => dlg.querySelector("input[name=ep-cost-mode]:checked")?.value || "";
  const numStr = (v) => (v == null ? "" : String(v));
  function priceRowHTML(id, r = {}) {
    const cell = (f, label) => `<td><input class="input mono" data-f="${f}" inputmode="decimal" value="${esc(numStr(r[f]))}" aria-label="${label} for ${esc(id || "new model")}" autocomplete="off"></td>`;
    return `<tr><td><input class="input mono" data-f="id" value="${esc(id)}" placeholder="model id" aria-label="Model id" spellcheck="false" autocomplete="off"></td>` +
      `${cell("input", "Input price")}${cell("output", "Output price")}${cell("cache_read", "Cache read price")}${cell("cache_write", "Cache write price")}${cell("watts", "Watts")}` +
      `<td><button type="button" class="btn quiet small" data-rm aria-label="Remove ${esc(id || "row")}">×</button></td></tr>`;
  }
  function paintCostMode() {
    const mode = costMode();
    $("#ep-cost-hint").textContent = COST_HINT[mode];
    $("#ep-energy").hidden = mode !== "energy";
    $("#ep-prices").hidden = mode === "";
    $("#ep-prices").dataset.mode = mode;
    $("#ep-prefill").hidden = mode !== "tokens";
    $("#ep-prices-lbl").textContent = mode === "energy" ? "Per-model power draw (W), overrides the endpoint's" : "Per-model prices, $ per 1M tokens";
    dlg.querySelector(".ep-price-table thead").innerHTML = mode === "energy"
      ? `<tr><th>Model</th><th class="f-watts">Watts</th><th></th></tr>`
      : `<tr><th>Model</th><th>Input</th><th>Output</th><th>Cache read</th><th>Cache write</th><th></th></tr>`;
    const g = S.settings.usd_per_kwh;
    $("#ep-kwh").placeholder = g != null ? `App-wide: $${g}` : "Set an app-wide price, or one here";
  }
  function paintCost(p) {
    const c = (p && p.cost) || {};
    const mode = c.mode || "";
    dlg.querySelectorAll("input[name=ep-cost-mode]").forEach((r) => { r.checked = r.value === mode; });
    $("#ep-watts").value = numStr(c.watts);
    $("#ep-kwh").value = numStr(c.usd_per_kwh);
    const models = Object.entries(c.models || {}).filter(([id]) => id !== "*");
    $("#ep-price-rows").innerHTML = models.map(([id, r]) => priceRowHTML(id, r)).join("");
    $("#ep-prices-note").textContent = "";
    paintCostMode();
  }
  const rowIds = () => [...dlg.querySelectorAll("#ep-price-rows input[data-f=id]")].map((n) => n.value.trim()).filter(Boolean);
  function readCost() {
    const num = (v, what) => {
      const t = String(v).trim();
      if (t === "") return null;
      const n = Number(t);
      if (!isFinite(n) || n < 0) throw new Error(`${what} must be a number of 0 or more`);
      return n;
    };
    const cost = { mode: costMode() || null, watts: num($("#ep-watts").value, "Watts"), usd_per_kwh: num($("#ep-kwh").value, "Electricity price"), models: {} };
    for (const tr of dlg.querySelectorAll("#ep-price-rows tr")) {
      const id = tr.querySelector("[data-f=id]").value.trim();
      const r = {};
      for (const f of ["input", "output", "cache_read", "cache_write", "watts"]) r[f] = num(tr.querySelector(`[data-f=${f}]`).value, `${id || "A model"}'s ${f.replace("_", " ")}`);
      if (!id) { if (Object.values(r).some((v) => v != null)) throw new Error("A price row has no model id"); continue; }
      cost.models[id] = r;
    }
    return cost;
  }

  dlg.addEventListener("change", (e) => { if (e.target.name === "ep-cost-mode") paintCostMode(); });
  $("#ep-price-rows").addEventListener("click", (e) => { const b = e.target.closest("[data-rm]"); if (b) b.closest("tr").remove(); });
  $("#ep-add-row").addEventListener("click", () => {
    $("#ep-price-rows").insertAdjacentHTML("beforeend", priceRowHTML(""));
    $("#ep-price-rows tr:last-child input").focus();
  });
  $("#ep-load-models").addEventListener("click", async () => {
    const note = $("#ep-prices-note"), p = cur(), url = $("#ep-url").value.trim(), key = $("#ep-key").value;
    note.textContent = "Listing models…";
    try {
      const { models } = p && url === p.base_url && !key ? await api.models(p.name) : await api.models({ base_url: url, api_key: key || undefined });
      const have = new Set(rowIds());
      const add = models.map((m) => m.id).filter((id) => !have.has(id));
      $("#ep-price-rows").insertAdjacentHTML("beforeend", add.map((id) => priceRowHTML(id)).join(""));
      note.textContent = add.length ? `Added ${add.length} model${add.length === 1 ? "" : "s"}. Rows left blank are not saved.` : "Every listed model already has a row.";
    } catch (err) { note.textContent = err.message; }
  });
  $("#ep-prefill").addEventListener("click", async () => {
    const note = $("#ep-prices-note"), ids = rowIds();
    if (!ids.length) { note.textContent = "Add the models first (Add listed models), then prefill their prices."; return; }
    try {
      const res = await api.priceSuggestions({ base_url: $("#ep-url").value.trim(), models: ids });
      if (!res.source) { note.textContent = "No price snapshot is bundled with this install; enter prices by hand."; return; }
      let filled = 0;
      for (const tr of dlg.querySelectorAll("#ep-price-rows tr")) {
        const sug = res.prices[tr.querySelector("[data-f=id]").value.trim()];
        if (!sug) continue;
        let any = false;
        for (const f of ["input", "output", "cache_read", "cache_write"]) {
          const inp = tr.querySelector(`[data-f=${f}]`);
          if (inp.value.trim() === "" && sug[f] != null) { inp.value = String(sug[f]); any = true; }
        }
        if (any) { filled++; tr.title = `Prefilled from ${sug.source_key}`; }
      }
      const missed = ids.length - Object.keys(res.prices).length;
      note.textContent = `Filled empty prices for ${filled} model${filled === 1 ? "" : "s"} from LiteLLM's price table (snapshot ${res.snapshot_date || "undated"}). Check them against your provider before saving.` +
        (missed ? ` No match for ${missed}.` : "");
    } catch (err) { note.textContent = err.message; }
  });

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
    paintCost(p);
    clearMsgs();
  }
  function clearMsgs() {
    $("#ep-top").textContent = "";
    dlg.querySelectorAll("[data-err]").forEach((n) => { n.textContent = ""; });
    $("#ep-result").textContent = ""; $("#ep-result").className = "test-result";
    $("#ep-msg").textContent = "";
  }

  async function reload(select) {
    try { ({ profiles: S.profiles, settings: S.settings = {} } = await api.endpoints()); } catch (e) { S.profiles = []; $("#ep-top").textContent = e.message; }
    if (select !== undefined) S.current = select;
    if (S.current && !cur()) S.current = null;
    if (select === undefined && S.current === null && S.profiles.length && !S.initDone) S.current = S.profiles[0].name;
    S.initDone = true;
    paintList();
    paintForm();
  }

  $("#ep-list").addEventListener("submit", async (e) => {
    if (e.target.id !== "ep-global") return;
    e.preventDefault();
    const t = $("#ep-gkwh").value.trim();
    try {
      ({ settings: S.settings } = await api.saveCostSettings({ usd_per_kwh: t === "" ? null : Number(t) }));
      paintCostMode();
      $("#ep-msg").textContent = t === "" ? "App-wide electricity price cleared." : `App-wide electricity price saved: $${S.settings.usd_per_kwh}/kWh.`;
    } catch (err) { $("#ep-top").textContent = err.message; }
  });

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
    try { body.cost = readCost(); } catch (err) { $("#ep-top").textContent = err.message; return; }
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
