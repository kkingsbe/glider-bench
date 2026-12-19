// Model settings sheet: how one model is loaded and sampled for a run. The same settings as the
// Run settings panel of Unsloth Studio, plus the presets saved here and the ones saved there.
import { closeBtn, makeDialog } from "./dialog.js";
import { esc, fmtTokens, modelConfigLines, modelConfigSummary } from "./format.js";

const SPEC_LABELS = { auto: "Auto", off: "Off", mtp: "MTP", "mtp+ngram": "MTP + Ngram", ngram: "Ngram", dspark: "DSpark", dflash: "DFlash" };
const LOAD_MODE_LABELS = { none: "None", mmap: "mmap", mlock: "mlock", "mmap+mlock": "mmap+mlock", dio: "DirectIO" };
const DRAFT_TYPES = new Set(["mtp", "mtp+ngram", "draft-mtp", "dspark", "draft-dspark", "dflash", "draft-dflash", "eagle3"]);
const DEFAULT_CTX_MAX = 262144;

/* key -> [input id, hint for the tooltip] for the plain whole-number settings */
const INTS = {
  gpu_layers: "#ms-layers", n_cpu_moe: "#ms-moe", spec_draft_n_max: "#ms-draft", n_parallel: "#ms-par",
  n_batch: "#ms-batch", n_ubatch: "#ms-ubatch", reasoning_budget: "#ms-rb", ctx_checkpoints: "#ms-ckpt", cache_ram: "#ms-cram",
};
const SAMPLING = { temperature: "#ms-temp", top_p: "#ms-topp", top_k: "#ms-topk", min_p: "#ms-minp", repetition_penalty: "#ms-rep", presence_penalty: "#ms-pres", seed: "#ms-seed" };

/** Join argument tokens back into one line, quoting the ones that hold a space. */
function joinArgs(args) {
  if (!Array.isArray(args)) return typeof args === "string" ? args : "";
  return args.map((t) => (/[\s"']/.test(t) ? (t.includes('"') ? `'${t}'` : `"${t}"`) : t)).join(" ");
}
/** Order- and spelling-independent form of a config, to tell whether two are the same settings. */
function canon(c) {
  const o = {};
  for (const k of Object.keys(c || {}).sort()) {
    const v = c[k];
    o[k] = k === "llama_extra_args" ? joinArgs(v) : k === "sampling" ? canon(v) : k === "vram_budget" ? Math.round(v * 100) : v;
  }
  return JSON.stringify(o);
}
const same = (a, b) => canon(a) === canon(b);

/**
 * `config` is the model's current config (or null). `onApply(config | null)` gets the config as the
 * server normalised it; null means no settings, so the server loads the model its own way.
 */
export function openModelSettings({ api, endpoint, model, config, onApply }) {
  const S = { cat: null, catError: "", source: "", busy: false, templateOpen: false, naming: false };
  const row = (id, label, tip, control, cls = "") =>
    `<div class="ms-row ${cls}"><label for="${id}" title="${esc(tip)}">${label}</label><div class="ms-c">${control}</div></div>`;
  const num = (id, ph, min, max, step = 1) =>
    `<input class="input ms-num" id="${id}" type="number" inputmode="decimal" min="${min}" max="${max}" step="${step}" placeholder="${ph}" autocomplete="off">`;

  const dlg = makeDialog(`
    <form id="ms" novalidate>
      <div class="sheet-head"><div class="ms-title"><h2>Model settings</h2><span class="mono" title="${esc(model)}">${esc(model)}</span></div>${closeBtn}</div>
      <div class="ms-body">
        <div class="banner-err" id="ms-top" role="alert"></div>
        <div class="ms-preset">
          <label for="ms-source">Start from</label>
          <select class="select" id="ms-source" disabled><option>Loading presets…</option></select>
          <button type="button" class="btn" id="ms-save-as">Save as preset…</button>
          <button type="button" class="btn danger" id="ms-del" hidden>Delete</button>
        </div>
        <div class="ms-naming" id="ms-naming" hidden>
          <label for="ms-name">Preset name</label>
          <input class="input" id="ms-name" maxlength="80" autocomplete="off" spellcheck="false">
          <button type="button" class="btn primary" id="ms-name-ok">Save preset</button>
          <button type="button" class="btn" id="ms-name-cancel">Cancel</button>
        </div>
        <p class="ms-note" id="ms-note"></p>

        <fieldset id="ms-load">
          <section class="ms-sec first">
            <div class="ms-row ms-ctx"><label for="ms-ctx" title="Context window in tokens. Blank lets the server size it to the model and the GPU.">Context</label>
              <div class="ms-c"><input type="range" id="ms-ctx-range" min="0" step="1024" aria-label="Context length">${num("ms-ctx", "Auto", 1, 1048576)}</div></div>
            ${row("ms-lora", "LoRA adapter", "A LoRA adapter GGUF made from this base model, applied with --lora. A path on the server's machine.", `<input class="input mono ms-wide" id="ms-lora" placeholder="Path to LoRA" autocomplete="off" spellcheck="false">`)}
          </section>
          <section class="ms-sec"><h3>Memory</h3>
            ${row("ms-kv", "KV cache dtype", "Lower KV cache precision saves VRAM at some cost to quality. f16 is the default; q8_0 to iq4_nl are quantized.", `<select class="select" id="ms-kv"></select>`)}
            ${row("ms-gpumode", "GPU memory", "Default: the server fits the model and context to your GPUs. Manual: set GPU layers yourself.", `<select class="select" id="ms-gpumode"><option value="">Default</option><option value="manual">Manual</option></select>`)}
            ${row("ms-layers", "GPU layers", "Layers offloaded to the GPU. Blank hands layer and context sizing to llama.cpp's --fit.", num("ms-layers", "auto", 0, 100000), "sub manual")}
            ${row("ms-moe", "CPU MoE layers", "Keep the first N MoE expert layers on the CPU to save VRAM. Needs GPU layers set.", num("ms-moe", "0", 0, 100000), "sub manual")}
            <div class="ms-row"><label for="ms-vram" title="Share of VRAM a load may use. This is a setting of the whole server, not of one model: the run changes it there before loading.">VRAM budget</label>
              <div class="ms-c"><input type="range" id="ms-vram-range" min="10" max="100" step="1" aria-label="VRAM budget percent">${num("ms-vram", "server", 10, 100)}<span class="ms-unit">%</span></div></div>
            <p class="ms-hint" id="ms-vram-hint"></p>
            ${row("ms-vision", "Vision", "Load the model's vision projector. Off saves memory on a text-only run.", `<input type="checkbox" id="ms-vision" checked>`)}
          </section>
          <section class="ms-sec"><h3>Speed</h3>
            ${row("ms-spec", "Speculative decoding", "Faster generation. Auto picks the best strategy for the model; choose one to force it. MTP and ngram do not change output.", `<select class="select" id="ms-spec"></select>`)}
            ${row("ms-draft", "Draft tokens", "Most tokens drafted per step (1 to 16). Blank lets the server tune it.", num("ms-draft", "auto", 1, 16), "sub draft")}
            ${row("ms-par", "Parallel slots", "Requests decoded at once (--parallel). A run uses one; each slot gets its share of the context.", num("ms-par", "auto", 1, 64))}
            ${row("ms-batch", "Batch size", "Logical prompt batch size (--batch-size). Blank for the default.", num("ms-batch", "2048", 1, 65536))}
            ${row("ms-ubatch", "Micro-batch size", "Physical prompt micro-batch size (--ubatch-size). Larger is faster and uses more VRAM; capped at the batch size.", num("ms-ubatch", "512", 1, 65536))}
            ${row("ms-tp", "Tensor parallelism", "Speeds up dense models across several GPUs. No effect on one GPU.", `<input type="checkbox" id="ms-tp">`)}
          </section>
          <section class="ms-sec"><h3>Output</h3>
            ${row("ms-rb", "Reasoning budget", "Most thinking tokens per reply (--reasoning-budget). Blank is unlimited; 0 turns thinking off.", num("ms-rb", "unlimited", 0, 2147483647))}
            ${row("ms-rbmsg", "Reasoning budget message", "Text added before the end-of-thinking tag when the budget runs out.", `<input class="input ms-wide" id="ms-rbmsg" placeholder="None" autocomplete="off">`)}
            <div class="ms-row"><span class="ms-l" title="A Jinja chat template used instead of the model's own.">Chat template</span>
              <div class="ms-c"><span class="dim" id="ms-tpl-state">Default</span><button type="button" class="btn" id="ms-tpl-edit" aria-expanded="false" aria-controls="ms-tpl">Edit</button></div></div>
            <textarea class="input mono ms-area" id="ms-tpl" rows="7" spellcheck="false" aria-label="Chat template (Jinja)" placeholder="Jinja chat template. Leave empty for the model's own." hidden></textarea>
          </section>
          <section class="ms-sec"><h3>Server</h3>
            ${row("ms-lm", "Mmap/Mlock", "How the weights are read off disk (--load-mode). mmap maps the file, mlock keeps it in RAM, DirectIO streams it.", `<select class="select" id="ms-lm"></select>`)}
            ${row("ms-ckpt", "Checkpoints", "Context checkpoints kept per slot (--ctx-checkpoints). Blank for the default; 0 disables them.", num("ms-ckpt", "auto", 0, 256))}
            ${row("ms-cram", "Cache RAM", "Host memory in MiB for cached prompt state (--cache-ram). Blank for the default; 0 disables it, -1 lifts the limit.", num("ms-cram", "auto", -1, 1048576))}
            <div class="ms-row top"><label for="ms-args" title="Passed to llama-server as written. Flags the server manages itself (model, port, auth) are refused.">Extra arguments</label></div>
            <textarea class="input mono ms-area" id="ms-args" rows="3" spellcheck="false" placeholder="--rope-scaling yarn --yarn-orig-ctx 32768"></textarea>
          </section>
        </fieldset>
        <section class="ms-sec"><h3>Sampling</h3>
          <div class="ms-grid">
            <label class="field"><span class="lbl" title="Overrides the run's temperature for this model.">Temperature</span>${num("ms-temp", "run's", 0, 2, 0.05)}</label>
            <label class="field"><span class="lbl">Top P</span>${num("ms-topp", "default", 0, 1, 0.01)}</label>
            <label class="field"><span class="lbl">Top K</span>${num("ms-topk", "default", 0, 1000)}</label>
            <label class="field"><span class="lbl">Min P</span>${num("ms-minp", "default", 0, 1, 0.01)}</label>
            <label class="field"><span class="lbl">Repetition penalty</span>${num("ms-rep", "default", 0, 3, 0.01)}</label>
            <label class="field"><span class="lbl">Presence penalty</span>${num("ms-pres", "default", -2, 2, 0.01)}</label>
            <label class="field"><span class="lbl">Seed</span>${num("ms-seed", "random", 0, 2147483647)}</label>
          </div>
          <p class="ms-hint">Sent with every request of the run. Blank leaves a value to the endpoint.</p>
        </section>
      </div>
      <div class="sheet-foot">
        <button type="button" class="btn quiet" id="ms-reset">Reset all</button>
        <span class="summary" id="ms-summary" aria-live="polite"></span>
        <button type="button" class="btn" data-close>Cancel</button>
        <button type="submit" class="btn primary" id="ms-apply">Apply</button>
      </div>
    </form>`, "ms");
  const $ = (s) => dlg.querySelector(s);

  /* ---- static choices ---- */
  function fillSelect(sel, pairs, current) {
    const have = new Set(pairs.map(([v]) => v));
    if (current && !have.has(current)) pairs = [...pairs, [current, current]];   // a spelling saved elsewhere
    sel.innerHTML = pairs.map(([v, label]) => `<option value="${esc(v)}">${esc(label)}</option>`).join("");
    sel.value = current || "";
  }
  function paintChoices(cfg) {
    const sc = S.cat?.schema;
    fillSelect($("#ms-kv"), [["", "f16 (default)"], ...(sc?.kv_cache_dtypes || ["f32", "bf16", "q8_0", "q5_1", "q5_0", "q4_1", "q4_0", "iq4_nl"]).filter((d) => d !== "f16").map((d) => [d, d])], cfg.kv_cache_dtype === "f16" ? "" : cfg.kv_cache_dtype);
    fillSelect($("#ms-spec"), [["", "Server default"], ...(sc?.speculative_types || Object.keys(SPEC_LABELS)).map((t) => [t, SPEC_LABELS[t] || t])], cfg.speculative_type);
    fillSelect($("#ms-lm"), [["", "Auto"], ...(sc?.load_modes || Object.keys(LOAD_MODE_LABELS)).map((t) => [t, LOAD_MODE_LABELS[t] || t])], cfg.load_mode);
  }

  /* ---- config <-> controls ---- */
  function ctxMax(cfg) {
    const l = S.cat?.studio?.loaded;
    const native = l && l.model === model ? (l.native_context_length || l.max_context_length) : null;
    return Math.max(native || DEFAULT_CTX_MAX, cfg?.context_length || 0);
  }
  function fill(cfg) {
    cfg = cfg || {};
    paintChoices(cfg);
    $("#ms-ctx").value = cfg.context_length ?? "";
    $("#ms-ctx-range").max = ctxMax(cfg);
    $("#ms-ctx-range").value = cfg.context_length || 0;
    $("#ms-lora").value = cfg.lora_path || "";
    $("#ms-gpumode").value = cfg.gpu_memory_mode === "manual" ? "manual" : "";
    for (const [k, id] of Object.entries(INTS)) $(id).value = cfg[k] ?? "";
    $("#ms-vram").value = cfg.vram_budget != null ? Math.round(cfg.vram_budget * 100) : "";
    $("#ms-vision").checked = !cfg.disable_vision;
    $("#ms-tp").checked = !!cfg.tensor_parallel;
    $("#ms-rbmsg").value = cfg.reasoning_budget_message || "";
    $("#ms-tpl").value = cfg.chat_template_override || "";
    $("#ms-args").value = joinArgs(cfg.llama_extra_args);
    for (const [k, id] of Object.entries(SAMPLING)) $(id).value = cfg.sampling?.[k] ?? "";
    paintDerived();
  }
  function collect() {
    const c = {};
    const put = (key, id, target = c) => { const v = $(id).value.trim(); if (v !== "" && !isNaN(Number(v))) target[key] = Number(v); };
    if (!$("#ms-load").disabled) {
      put("context_length", "#ms-ctx");
      if ($("#ms-lora").value.trim()) c.lora_path = $("#ms-lora").value.trim();
      if ($("#ms-kv").value) c.kv_cache_dtype = $("#ms-kv").value;
      if ($("#ms-gpumode").value === "manual") { c.gpu_memory_mode = "manual"; put("gpu_layers", "#ms-layers"); put("n_cpu_moe", "#ms-moe"); }
      const vram = $("#ms-vram").value.trim();
      if (vram !== "" && !isNaN(Number(vram))) c.vram_budget = Number(vram) / 100;
      if (!$("#ms-vision").checked) c.disable_vision = true;
      if ($("#ms-spec").value) c.speculative_type = $("#ms-spec").value;
      if (DRAFT_TYPES.has(c.speculative_type)) put("spec_draft_n_max", "#ms-draft");
      for (const k of ["n_parallel", "n_batch", "n_ubatch", "reasoning_budget", "ctx_checkpoints", "cache_ram"]) put(k, INTS[k]);
      if ($("#ms-tp").checked) c.tensor_parallel = true;
      if ($("#ms-rbmsg").value.trim()) c.reasoning_budget_message = $("#ms-rbmsg").value.trim();
      if ($("#ms-tpl").value.trim()) c.chat_template_override = $("#ms-tpl").value;
      if ($("#ms-args").value.trim()) c.llama_extra_args = $("#ms-args").value.trim();
    }
    const sampling = {};
    for (const [k, id] of Object.entries(SAMPLING)) put(k, id, sampling);
    if (Object.keys(sampling).length) c.sampling = sampling;
    return c;
  }

  function paintDerived() {
    const manual = $("#ms-gpumode").value === "manual";
    dlg.querySelectorAll(".ms-row.manual").forEach((n) => { n.hidden = !manual; });
    dlg.querySelectorAll(".ms-row.draft").forEach((n) => { n.hidden = !DRAFT_TYPES.has($("#ms-spec").value); });
    const hasTpl = !!$("#ms-tpl").value.trim();
    $("#ms-tpl-state").textContent = hasTpl ? "Custom" : "Default";
    $("#ms-tpl").hidden = !(S.templateOpen || hasTpl);
    $("#ms-tpl-edit").textContent = $("#ms-tpl").hidden ? "Edit" : hasTpl ? "Clear" : "Hide";
    $("#ms-tpl-edit").setAttribute("aria-expanded", String(!$("#ms-tpl").hidden));

    const vb = S.cat?.studio?.vram_budget;
    const vram = $("#ms-vram").value.trim();
    $("#ms-vram-range").value = vram !== "" ? vram : vb ? Math.round(vb.fraction * 100) : 97;
    $("#ms-vram-hint").textContent = vb
      ? vram === ""
        ? `Server-wide. Left at the server's ${Math.round(vb.fraction * 100)}%${vb.default ? ` (its default is ${Math.round(vb.default * 100)}%)` : ""}.`
        : Number(vram) === Math.round(vb.fraction * 100)
          ? `Server-wide. The server is already at ${vram}%.`
          : `Server-wide: the run sets the server to ${vram}% before loading (now ${Math.round(vb.fraction * 100)}%).`
      : "Server-wide. Blank leaves the server's own value.";

    const cfg = collect();
    const n = modelConfigLines(cfg).length;
    const loads = Object.keys(cfg).some((k) => k !== "sampling");
    $("#ms-summary").textContent = !n
      ? "No settings: the server loads the model its own way"
      : `${n} setting${n === 1 ? "" : "s"}${loads ? " · loaded before the first turn" : " · sampling only"}`;
    $("#ms-summary").title = modelConfigLines(cfg).join("\n");
    $("#ms-reset").disabled = !n;
  }

  /* ---- presets ---- */
  // Option values: "" (none), "mc:<name>", "st-model", "st-preset:<name>", "st-row:<key>", "current", "custom".
  function sources() {
    const st = S.cat?.studio, out = new Map();
    out.set("", { label: "Server default (no settings)", config: {} });
    if (config && Object.keys(config).length) out.set("current", { label: "This model's current settings", config });
    for (const p of S.cat?.presets || []) out.set(`mc:${p.name}`, { label: p.name, config: p.config, group: "Saved in Mission Control", mine: p.name });
    if (st?.supported) {
      const own = st.saved.find((r) => r.key === st.resolved_key);
      if (own) out.set("st-model", { label: `Saved for this model (${modelConfigSummary(own.config) || "no settings"})`, config: own.config, group: "Unsloth Studio" });
      for (const p of st.presets) out.set(`st-preset:${p.name}`, { label: p.name, config: p.config, group: "Unsloth Studio presets" });
      for (const r of st.saved) if (r !== own) out.set(`st-row:${r.key}`, { label: r.key, config: r.config, group: "Unsloth Studio, saved for other models" });
    }
    return out;
  }
  function paintSources() {
    const sel = $("#ms-source"), src = sources(), groups = new Map();
    let html = "";
    for (const [value, s] of src) {
      const opt = `<option value="${esc(value)}">${esc(s.label)}</option>`;
      if (!s.group) html += opt; else groups.set(s.group, (groups.get(s.group) || "") + opt);
    }
    for (const [g, opts] of groups) html += `<optgroup label="${esc(g)}">${opts}</optgroup>`;
    html += `<option value="custom" hidden>Custom</option>`;
    sel.innerHTML = html;
    sel.disabled = false;
    // Show which source the form matches, if any, so reopening a sheet reads back what was picked.
    const now = collect();
    let match = src.has(S.source) && same(src.get(S.source).config, now) ? S.source : null;
    if (match == null) for (const [value, s] of src) if (same(s.config, now)) { match = value; break; }
    setSource(match ?? "custom");
  }
  function setSource(value) {
    S.source = value;
    const sel = $("#ms-source");
    sel.querySelector('option[value="custom"]').hidden = value !== "custom";
    sel.value = value;
    $("#ms-del").hidden = !value.startsWith("mc:");
    S.confirmDelete = false;
    $("#ms-del").textContent = "Delete";
  }
  function paintNote() {
    const st = S.cat?.studio, note = $("#ms-note");
    $("#ms-load").disabled = !!S.cat && !st?.supported;
    if (S.catError) { note.textContent = `Could not read the endpoint's settings: ${S.catError}`; note.className = "ms-note bad"; return; }
    note.className = "ms-note";
    if (!S.cat) { note.textContent = ""; return; }
    if (!st.supported) {
      note.textContent = st.reason && st.reason !== "not_studio"
        ? `This endpoint would not share its load settings (${st.reason}). Sampling still applies.`
        : "This endpoint is not Unsloth Studio, so a run cannot choose how the model is loaded. Sampling still applies.";
      return;
    }
    const own = st.saved.find((r) => r.key === st.resolved_key);
    const loaded = st.loaded?.model === model ? `Loaded now with a ${fmtTokens(st.loaded.context_length || 0)} context. ` : "";
    note.textContent = loaded + (own
      ? `With no settings, Unsloth Studio loads this model with the settings saved there (${modelConfigSummary(own.config) || "none"}). Any setting here replaces all of them.`
      : "With no settings, Unsloth Studio loads this model with its defaults.");
  }

  async function loadCatalog(keepForm = true) {
    try {
      S.cat = await api.modelSettings(endpoint, model);
      S.catError = "";
    } catch (e) {
      S.cat = null;
      S.catError = e.message;
      $("#ms-source").innerHTML = `<option>Presets unavailable</option>`;
    }
    if (!dlg.isConnected) return;
    const now = collect();
    if (keepForm) fill(now);    // repaint choices and bounds with what the endpoint reports
    paintNote();
    if (S.cat) paintSources();
    paintDerived();
  }

  /* ---- events ---- */
  const form = $("#ms");
  form.addEventListener("input", (e) => {
    const id = e.target.id;
    if (id === "ms-name" || id === "ms-source") return;
    if (id === "ms-ctx-range") $("#ms-ctx").value = Number(e.target.value) > 0 ? e.target.value : "";
    if (id === "ms-ctx") $("#ms-ctx-range").value = e.target.value || 0;
    if (id === "ms-vram-range") $("#ms-vram").value = e.target.value;
    if (S.cat) setSource("custom");
    paintDerived();
    if (S.cat) {   // back on a known preset if the edit happens to equal one
      const now = collect();
      for (const [value, s] of sources()) if (same(s.config, now)) { setSource(value); break; }
    }
  });
  $("#ms-source").addEventListener("change", (e) => {
    const s = sources().get(e.target.value);
    if (!s) return;
    S.templateOpen = false;
    fill(s.config);
    setSource(e.target.value);
    $("#ms-top").textContent = "";
  });
  $("#ms-tpl-edit").addEventListener("click", () => {
    const area = $("#ms-tpl");
    if (!area.hidden && area.value.trim()) { area.value = ""; S.templateOpen = true; }   // Clear
    else S.templateOpen = area.hidden;
    form.dispatchEvent(new Event("input", { bubbles: true }));
    if (!area.hidden) area.focus();
  });
  $("#ms-reset").addEventListener("click", () => { S.templateOpen = false; fill({}); if (S.cat) setSource(""); });

  $("#ms-save-as").addEventListener("click", () => {
    $("#ms-naming").hidden = false;
    $("#ms-name").value = S.source.startsWith("mc:") ? S.source.slice(3) : "";
    $("#ms-name").focus();
  });
  $("#ms-name-cancel").addEventListener("click", () => { $("#ms-naming").hidden = true; $("#ms-save-as").focus(); });
  async function savePreset() {
    const name = $("#ms-name").value.trim();
    $("#ms-top").textContent = "";
    if (!name) { $("#ms-name").focus(); return; }
    try {
      const saved = await api.savePreset(name, collect());
      $("#ms-naming").hidden = true;
      S.source = `mc:${saved.name}`;
      await loadCatalog(false);
      fill(saved.config);
      setSource(`mc:${saved.name}`);
    } catch (e) { $("#ms-top").textContent = e.message; }
  }
  $("#ms-name-ok").addEventListener("click", savePreset);
  $("#ms-name").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); savePreset(); }
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); $("#ms-name-cancel").click(); }
  });
  $("#ms-del").addEventListener("click", async () => {
    const name = S.source.startsWith("mc:") ? S.source.slice(3) : null;
    if (!name) return;
    if (!S.confirmDelete) { S.confirmDelete = true; $("#ms-del").textContent = "Confirm delete"; return; }
    try {
      await api.deletePreset(name);
      await loadCatalog(true);
    } catch (e) { $("#ms-top").textContent = e.message; }
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (S.busy) return;
    S.busy = true;
    $("#ms-top").textContent = "";
    $("#ms-apply").disabled = true;
    try {
      const { config: clean } = await api.validateModelConfig(collect());
      const has = clean && Object.keys(clean).length > 0;
      dlg.close();
      onApply?.(has ? clean : null);
    } catch (err) {
      $("#ms-top").textContent = err.message;
      $("#ms-top").scrollIntoView?.({ block: "nearest" });
    } finally {
      S.busy = false;
      if (dlg.isConnected) $("#ms-apply").disabled = false;
    }
  });

  fill(config || {});
  dlg.showModal();
  loadCatalog(true);
  return dlg;
}
