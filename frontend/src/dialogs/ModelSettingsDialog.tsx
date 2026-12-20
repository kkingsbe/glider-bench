// Model settings sheet: how one model is loaded and sampled for a run. The same settings as the
// Run settings panel of Unsloth Studio, plus the presets saved here and the ones saved there.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import api from "../legacy/api.js";
import { modelConfigLines } from "../legacy/format.js";
import {
  buildSources,
  catalogNote,
  configToForm,
  ctxMax,
  DEFAULT_KV_TYPES,
  DRAFT_TYPES,
  firstMatch,
  formToConfig,
  INT_KEYS,
  LOAD_MODE_LABELS,
  matchSource,
  SAMPLING_KEYS,
  SPEC_LABELS,
  summaryText,
  vramHint,
  vramRangeValue,
  type MsForm,
} from "./modelConfig";
import { CloseButton, Sheet } from "./Sheet";
import sheet from "./Sheet.module.css";
import type { ModelConfig, ModelSettingsCatalog } from "./types";
import m from "./ModelSettings.module.css";

interface Props {
  endpoint: string | null;
  model: string;
  /** The model's current config, or null. */
  config: ModelConfig | null;
  /** Gets the config as the server normalised it; null means no settings, so the server loads the model its own way. */
  onApply: (config: ModelConfig | null) => void;
  onClosed: () => void;
}

type IntKey = (typeof INT_KEYS)[number];

function NumInput(props: {
  id: string;
  value: string;
  onChange: (v: string) => void;
  ph: string;
  min: number;
  max: number;
  step?: number;
}) {
  return (
    <input
      className={`input ${m.num}`}
      id={props.id}
      type="number"
      inputMode="decimal"
      min={props.min}
      max={props.max}
      step={props.step ?? 1}
      placeholder={props.ph}
      autoComplete="off"
      value={props.value}
      onChange={(e) => props.onChange(e.target.value)}
    />
  );
}

function Row(props: {
  id: string;
  label: string;
  tip: string;
  /** An indented row that belongs to the one above. */
  sub?: boolean;
  hidden?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={`${m.row} ${props.sub ? m.sub : ""}`} hidden={props.hidden}>
      <label htmlFor={props.id} title={props.tip}>
        {props.label}
      </label>
      <div className={m.c}>{props.children}</div>
    </div>
  );
}

/** <option>s for a select whose current value may be a spelling the list does not know. */
function Options({ pairs, current }: { pairs: [string, string][]; current: string }) {
  const have = new Set(pairs.map(([v]) => v));
  const all =
    current && !have.has(current) ? [...pairs, [current, current] as [string, string]] : pairs;
  return all.map(([v, label]) => (
    <option key={v} value={v}>
      {label}
    </option>
  ));
}

export function ModelSettingsDialog({
  endpoint,
  model,
  config: initial,
  onApply,
  onClosed,
}: Props) {
  const [config] = useState(initial); // the sheet starts from the config it was opened with
  const dlg = useRef<HTMLDialogElement>(null);
  const tplRef = useRef<HTMLTextAreaElement>(null);
  const nameRef = useRef<HTMLInputElement>(null);
  const topRef = useRef<HTMLDivElement>(null);
  const [form, setForm] = useState<MsForm>(() => configToForm(config));
  const [ctxCap, setCtxCap] = useState(() => ctxMax(config, null, model));
  const [cat, setCat] = useState<ModelSettingsCatalog | null>(null);
  const [catError, setCatError] = useState("");
  const [source, setSourceState] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [templateOpen, setTemplateOpen] = useState(false);
  const [naming, setNaming] = useState(false);
  const [presetName, setPresetName] = useState("");
  const [top, setTop] = useState("");
  const [busy, setBusy] = useState(false);

  // The latest values, for the code that continues after a request.
  const latest = useRef({ form, source });
  useEffect(() => {
    latest.current = { form, source };
  });
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const focusLater = useRef<"tpl" | "name" | null>(null);
  useEffect(() => {
    if (focusLater.current === "tpl") tplRef.current?.focus();
    if (focusLater.current === "name") nameRef.current?.focus();
    focusLater.current = null;
  });

  const loadEnabled = !(cat && !cat.studio?.supported);
  const sources = useMemo(() => buildSources(cat, config), [cat, config]);
  const cfg = useMemo(() => formToConfig(form, loadEnabled), [form, loadEnabled]);

  const setSource = useCallback((value: string) => {
    latest.current.source = value;
    setSourceState(value);
    setConfirmDelete(false);
  }, []);

  /** Replaces every control with `c` (and the context slider's range with it). */
  const fill = useCallback(
    (c: ModelConfig | null, forCat: ModelSettingsCatalog | null) => {
      const next = configToForm(c);
      latest.current.form = next;
      setForm(next);
      setCtxCap(ctxMax(c, forCat, model));
    },
    [model],
  );

  const loadCatalog = useCallback(
    async (keepForm = true): Promise<ModelSettingsCatalog | null> => {
      let next: ModelSettingsCatalog | null = null;
      let error = "";
      try {
        next = await api.modelSettings(endpoint, model);
      } catch (e) {
        error = e instanceof Error ? e.message : String(e);
      }
      if (!mounted.current) return null;
      setCat(next);
      setCatError(error);
      const enabled = !(next && !next.studio?.supported);
      const now = formToConfig(latest.current.form, enabled);
      if (keepForm) fill(now, next); // repaint choices and bounds with what the endpoint reports
      // Show which source the form matches, if any, so reopening a sheet reads back what was picked.
      if (next) setSource(matchSource(buildSources(next, config), latest.current.source, now));
      return next;
    },
    [endpoint, model, config, fill, setSource],
  );

  useEffect(() => {
    // The catalog is fetched once the sheet is open; the setStates run after the request, not in the effect.
    void loadCatalog(true);
  }, [loadCatalog]);

  /** An edit by the user: the form no longer matches the source it was started from, unless it equals another. */
  const edit = (patch: (f: MsForm) => MsForm) => {
    const next = patch(form);
    latest.current.form = next;
    setForm(next);
    if (cat) setSource(firstMatch(sources, formToConfig(next, loadEnabled)) ?? "custom");
  };
  const setField = <K extends keyof MsForm>(key: K, value: MsForm[K]) =>
    edit((f) => ({ ...f, [key]: value }));
  const setInt = (key: IntKey, value: string) =>
    edit((f) => ({ ...f, ints: { ...f.ints, [key]: value } }));
  const setSampling = (key: (typeof SAMPLING_KEYS)[number], value: string) =>
    edit((f) => ({ ...f, sampling: { ...f.sampling, [key]: value } }));

  const hasTpl = !!form.tpl.trim();
  const tplHidden = !(templateOpen || hasTpl);
  const manual = form.gpumode === "manual";
  const draft = DRAFT_TYPES.has(form.spec);
  const note = catalogNote(cat, catError, model);
  const sc = cat?.schema;
  const nLines = modelConfigLines(cfg).length;
  const mineName = source.startsWith("mc:") ? source.slice(3) : null;

  const groups = new Map<string, [string, string][]>();
  const plain: [string, string][] = [];
  for (const [value, s] of sources) {
    if (!s.group) plain.push([value, s.label]);
    else groups.set(s.group, [...(groups.get(s.group) ?? []), [value, s.label]]);
  }

  const toggleTemplate = () => {
    const clearing = !tplHidden && hasTpl;
    const open = clearing ? true : tplHidden; // Edit opens, Clear empties and stays open, Hide closes
    setTemplateOpen(open);
    edit((f) => ({ ...f, tpl: clearing ? "" : f.tpl }));
    if (open) focusLater.current = "tpl";
  };

  const startNaming = () => {
    setNaming(true);
    setPresetName(mineName ?? "");
    focusLater.current = "name";
  };
  const cancelNaming = () => {
    setNaming(false);
    document.getElementById("ms-save-as")?.focus();
  };
  const savePreset = async () => {
    const name = presetName.trim();
    setTop("");
    if (!name) {
      nameRef.current?.focus();
      return;
    }
    try {
      const saved = await api.savePreset(name, cfg);
      setNaming(false);
      setSource(`mc:${saved.name}`);
      const next = await loadCatalog(false);
      if (!mounted.current) return;
      fill(saved.config, next);
      setSource(`mc:${saved.name}`);
    } catch (e) {
      setTop(e instanceof Error ? e.message : String(e));
    }
  };
  const deletePreset = async () => {
    if (!mineName) return;
    if (!confirmDelete) {
      setConfirmDelete(true);
      return;
    }
    try {
      await api.deletePreset(mineName);
      await loadCatalog(true);
    } catch (e) {
      setTop(e instanceof Error ? e.message : String(e));
    }
  };

  const submit = async () => {
    if (busy) return;
    setBusy(true);
    setTop("");
    try {
      const { config: clean } = await api.validateModelConfig(cfg);
      const has = clean && Object.keys(clean).length > 0;
      dlg.current?.close();
      onApply(has ? clean : null);
    } catch (err) {
      setTop(err instanceof Error ? err.message : String(err));
      topRef.current?.scrollIntoView?.({ block: "nearest" });
    } finally {
      if (mounted.current) setBusy(false);
    }
  };

  return (
    <Sheet ref={dlg} className={m.ms} onClosed={onClosed}>
      <form
        id="ms"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <div className={sheet.head}>
          <div className={m.title}>
            <h2>Model settings</h2>
            <span className="mono" title={model}>
              {model}
            </span>
          </div>
          <CloseButton dialog={dlg} />
        </div>
        <div className={m.body}>
          <div className={`${sheet.bannerErr} ${m.banner}`} id="ms-top" role="alert" ref={topRef}>
            {top}
          </div>
          <div className={m.preset}>
            <label htmlFor="ms-source">Start from</label>
            <select
              className="select"
              id="ms-source"
              disabled={!cat}
              value={cat ? source : ""}
              onChange={(e) => {
                const s = sources.get(e.target.value);
                if (!s) return;
                setTemplateOpen(false);
                fill(s.config, cat);
                setSource(e.target.value);
                setTop("");
              }}
            >
              {!cat ? (
                <option>{catError ? "Presets unavailable" : "Loading presets…"}</option>
              ) : (
                <>
                  {plain.map(([v, label]) => (
                    <option key={v} value={v}>
                      {label}
                    </option>
                  ))}
                  {[...groups].map(([g, opts]) => (
                    <optgroup key={g} label={g}>
                      {opts.map(([v, label]) => (
                        <option key={v} value={v}>
                          {label}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                  <option value="custom" hidden={source !== "custom"}>
                    Custom
                  </option>
                </>
              )}
            </select>
            <button type="button" className="btn" id="ms-save-as" onClick={startNaming}>
              Save as preset…
            </button>
            <button
              type="button"
              className="btn danger"
              id="ms-del"
              hidden={!mineName}
              onClick={() => void deletePreset()}
            >
              {confirmDelete ? "Confirm delete" : "Delete"}
            </button>
          </div>
          <div className={m.naming} id="ms-naming" hidden={!naming}>
            <label htmlFor="ms-name">Preset name</label>
            <input
              className="input"
              id="ms-name"
              maxLength={80}
              autoComplete="off"
              spellCheck={false}
              ref={nameRef}
              value={presetName}
              onChange={(e) => setPresetName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  void savePreset();
                }
                if (e.key === "Escape") {
                  e.preventDefault();
                  e.stopPropagation();
                  cancelNaming();
                }
              }}
            />
            <button
              type="button"
              className="btn primary"
              id="ms-name-ok"
              onClick={() => void savePreset()}
            >
              Save preset
            </button>
            <button type="button" className="btn" id="ms-name-cancel" onClick={cancelNaming}>
              Cancel
            </button>
          </div>
          <p className={`${m.note} ${note.bad ? m.bad : ""}`} id="ms-note">
            {note.text}
          </p>

          <fieldset id="ms-load" disabled={!loadEnabled}>
            <section className={`${m.sec} ${m.first}`}>
              <div className={m.row}>
                <label
                  htmlFor="ms-ctx"
                  title="Context window in tokens. Blank lets the server size it to the model and the GPU."
                >
                  Context
                </label>
                <div className={m.c}>
                  <input
                    type="range"
                    id="ms-ctx-range"
                    min={0}
                    max={ctxCap}
                    step={1024}
                    aria-label="Context length"
                    value={form.ctx || 0}
                    onChange={(e) =>
                      setField("ctx", Number(e.target.value) > 0 ? e.target.value : "")
                    }
                  />
                  <NumInput
                    id="ms-ctx"
                    value={form.ctx}
                    onChange={(v) => setField("ctx", v)}
                    ph="Auto"
                    min={1}
                    max={1048576}
                  />
                </div>
              </div>
              <Row
                id="ms-lora"
                label="LoRA adapter"
                tip="A LoRA adapter GGUF made from this base model, applied with --lora. A path on the server's machine."
              >
                <input
                  className={`input mono ${m.wide}`}
                  id="ms-lora"
                  placeholder="Path to LoRA"
                  autoComplete="off"
                  spellCheck={false}
                  value={form.lora}
                  onChange={(e) => setField("lora", e.target.value)}
                />
              </Row>
            </section>
            <section className={m.sec}>
              <h3>Memory</h3>
              <Row
                id="ms-kv"
                label="KV cache dtype"
                tip="Lower KV cache precision saves VRAM at some cost to quality. f16 is the default; q8_0 to iq4_nl are quantized."
              >
                <select
                  className="select"
                  id="ms-kv"
                  value={form.kv}
                  onChange={(e) => setField("kv", e.target.value)}
                >
                  <Options
                    current={form.kv}
                    pairs={[
                      ["", "f16 (default)"],
                      ...(sc?.kv_cache_dtypes || DEFAULT_KV_TYPES)
                        .filter((d) => d !== "f16")
                        .map((d): [string, string] => [d, d]),
                    ]}
                  />
                </select>
              </Row>
              <Row
                id="ms-gpumode"
                label="GPU memory"
                tip="Default: the server fits the model and context to your GPUs. Manual: set GPU layers yourself."
              >
                <select
                  className="select"
                  id="ms-gpumode"
                  value={form.gpumode}
                  onChange={(e) => setField("gpumode", e.target.value === "manual" ? "manual" : "")}
                >
                  <option value="">Default</option>
                  <option value="manual">Manual</option>
                </select>
              </Row>
              <Row
                id="ms-layers"
                label="GPU layers"
                tip="Layers offloaded to the GPU. Blank hands layer and context sizing to llama.cpp's --fit."
                sub
                hidden={!manual}
              >
                <NumInput
                  id="ms-layers"
                  value={form.ints.gpu_layers}
                  onChange={(v) => setInt("gpu_layers", v)}
                  ph="auto"
                  min={0}
                  max={100000}
                />
              </Row>
              <Row
                id="ms-moe"
                label="CPU MoE layers"
                tip="Keep the first N MoE expert layers on the CPU to save VRAM. Needs GPU layers set."
                sub
                hidden={!manual}
              >
                <NumInput
                  id="ms-moe"
                  value={form.ints.n_cpu_moe}
                  onChange={(v) => setInt("n_cpu_moe", v)}
                  ph="0"
                  min={0}
                  max={100000}
                />
              </Row>
              <div className={m.row}>
                <label
                  htmlFor="ms-vram"
                  title="Share of VRAM a load may use. This is a setting of the whole server, not of one model: the run changes it there before loading."
                >
                  VRAM budget
                </label>
                <div className={m.c}>
                  <input
                    type="range"
                    id="ms-vram-range"
                    min={10}
                    max={100}
                    step={1}
                    aria-label="VRAM budget percent"
                    value={vramRangeValue(cat, form.vram.trim())}
                    onChange={(e) => setField("vram", e.target.value)}
                  />
                  <NumInput
                    id="ms-vram"
                    value={form.vram}
                    onChange={(v) => setField("vram", v)}
                    ph="server"
                    min={10}
                    max={100}
                  />
                  <span className={m.unit}>%</span>
                </div>
              </div>
              <p className={m.hint} id="ms-vram-hint">
                {vramHint(cat, form.vram.trim())}
              </p>
              <Row
                id="ms-vision"
                label="Vision"
                tip="Load the model's vision projector. Off saves memory on a text-only run."
              >
                <input
                  type="checkbox"
                  id="ms-vision"
                  checked={form.vision}
                  onChange={(e) => setField("vision", e.target.checked)}
                />
              </Row>
            </section>
            <section className={m.sec}>
              <h3>Speed</h3>
              <Row
                id="ms-spec"
                label="Speculative decoding"
                tip="Faster generation. Auto picks the best strategy for the model; choose one to force it. MTP and ngram do not change output."
              >
                <select
                  className="select"
                  id="ms-spec"
                  value={form.spec}
                  onChange={(e) => setField("spec", e.target.value)}
                >
                  <Options
                    current={form.spec}
                    pairs={[
                      ["", "Server default"],
                      ...(sc?.speculative_types || Object.keys(SPEC_LABELS)).map(
                        (t): [string, string] => [t, SPEC_LABELS[t] || t],
                      ),
                    ]}
                  />
                </select>
              </Row>
              <Row
                id="ms-draft"
                label="Draft tokens"
                tip="Most tokens drafted per step (1 to 16). Blank lets the server tune it."
                sub
                hidden={!draft}
              >
                <NumInput
                  id="ms-draft"
                  value={form.ints.spec_draft_n_max}
                  onChange={(v) => setInt("spec_draft_n_max", v)}
                  ph="auto"
                  min={1}
                  max={16}
                />
              </Row>
              <Row
                id="ms-par"
                label="Parallel slots"
                tip="Requests decoded at once (--parallel). A run uses one; each slot gets its share of the context."
              >
                <NumInput
                  id="ms-par"
                  value={form.ints.n_parallel}
                  onChange={(v) => setInt("n_parallel", v)}
                  ph="auto"
                  min={1}
                  max={64}
                />
              </Row>
              <Row
                id="ms-batch"
                label="Batch size"
                tip="Logical prompt batch size (--batch-size). Blank for the default."
              >
                <NumInput
                  id="ms-batch"
                  value={form.ints.n_batch}
                  onChange={(v) => setInt("n_batch", v)}
                  ph="2048"
                  min={1}
                  max={65536}
                />
              </Row>
              <Row
                id="ms-ubatch"
                label="Micro-batch size"
                tip="Physical prompt micro-batch size (--ubatch-size). Larger is faster and uses more VRAM; capped at the batch size."
              >
                <NumInput
                  id="ms-ubatch"
                  value={form.ints.n_ubatch}
                  onChange={(v) => setInt("n_ubatch", v)}
                  ph="512"
                  min={1}
                  max={65536}
                />
              </Row>
              <Row
                id="ms-tp"
                label="Tensor parallelism"
                tip="Speeds up dense models across several GPUs. No effect on one GPU."
              >
                <input
                  type="checkbox"
                  id="ms-tp"
                  checked={form.tp}
                  onChange={(e) => setField("tp", e.target.checked)}
                />
              </Row>
            </section>
            <section className={m.sec}>
              <h3>Output</h3>
              <Row
                id="ms-rb"
                label="Reasoning budget"
                tip="Most thinking tokens per reply (--reasoning-budget). Blank is unlimited; 0 turns thinking off."
              >
                <NumInput
                  id="ms-rb"
                  value={form.ints.reasoning_budget}
                  onChange={(v) => setInt("reasoning_budget", v)}
                  ph="unlimited"
                  min={0}
                  max={2147483647}
                />
              </Row>
              <Row
                id="ms-rbmsg"
                label="Reasoning budget message"
                tip="Text added before the end-of-thinking tag when the budget runs out."
              >
                <input
                  className={`input ${m.wide}`}
                  id="ms-rbmsg"
                  placeholder="None"
                  autoComplete="off"
                  value={form.rbmsg}
                  onChange={(e) => setField("rbmsg", e.target.value)}
                />
              </Row>
              <div className={m.row}>
                <span
                  className={m.l}
                  title="A Jinja chat template used instead of the model's own."
                >
                  Chat template
                </span>
                <div className={m.c}>
                  <span className="dim" id="ms-tpl-state">
                    {hasTpl ? "Custom" : "Default"}
                  </span>
                  <button
                    type="button"
                    className="btn"
                    id="ms-tpl-edit"
                    aria-expanded={!tplHidden}
                    aria-controls="ms-tpl"
                    onClick={toggleTemplate}
                  >
                    {tplHidden ? "Edit" : hasTpl ? "Clear" : "Hide"}
                  </button>
                </div>
              </div>
              <textarea
                className={`input mono ${m.area}`}
                id="ms-tpl"
                rows={7}
                spellCheck={false}
                aria-label="Chat template (Jinja)"
                placeholder="Jinja chat template. Leave empty for the model's own."
                hidden={tplHidden}
                ref={tplRef}
                value={form.tpl}
                onChange={(e) => setField("tpl", e.target.value)}
              />
            </section>
            <section className={m.sec}>
              <h3>Server</h3>
              <Row
                id="ms-lm"
                label="Mmap/Mlock"
                tip="How the weights are read off disk (--load-mode). mmap maps the file, mlock keeps it in RAM, DirectIO streams it."
              >
                <select
                  className="select"
                  id="ms-lm"
                  value={form.lm}
                  onChange={(e) => setField("lm", e.target.value)}
                >
                  <Options
                    current={form.lm}
                    pairs={[
                      ["", "Auto"],
                      ...(sc?.load_modes || Object.keys(LOAD_MODE_LABELS)).map(
                        (t): [string, string] => [t, LOAD_MODE_LABELS[t] || t],
                      ),
                    ]}
                  />
                </select>
              </Row>
              <Row
                id="ms-ckpt"
                label="Checkpoints"
                tip="Context checkpoints kept per slot (--ctx-checkpoints). Blank for the default; 0 disables them."
              >
                <NumInput
                  id="ms-ckpt"
                  value={form.ints.ctx_checkpoints}
                  onChange={(v) => setInt("ctx_checkpoints", v)}
                  ph="auto"
                  min={0}
                  max={256}
                />
              </Row>
              <Row
                id="ms-cram"
                label="Cache RAM"
                tip="Host memory in MiB for cached prompt state (--cache-ram). Blank for the default; 0 disables it, -1 lifts the limit."
              >
                <NumInput
                  id="ms-cram"
                  value={form.ints.cache_ram}
                  onChange={(v) => setInt("cache_ram", v)}
                  ph="auto"
                  min={-1}
                  max={1048576}
                />
              </Row>
              <div className={`${m.row} ${m.top}`}>
                <label
                  htmlFor="ms-args"
                  title="Passed to llama-server as written. Flags the server manages itself (model, port, auth) are refused."
                >
                  Extra arguments
                </label>
              </div>
              <textarea
                className={`input mono ${m.area}`}
                id="ms-args"
                rows={3}
                spellCheck={false}
                placeholder="--rope-scaling yarn --yarn-orig-ctx 32768"
                value={form.args}
                onChange={(e) => setField("args", e.target.value)}
              />
            </section>
          </fieldset>
          <section className={m.sec}>
            <h3>Sampling</h3>
            <div className={m.grid}>
              <label className={sheet.field}>
                <span className={sheet.lbl} title="Overrides the run's temperature for this model.">
                  Temperature
                </span>
                <NumInput
                  id="ms-temp"
                  value={form.sampling.temperature}
                  onChange={(v) => setSampling("temperature", v)}
                  ph="run's"
                  min={0}
                  max={2}
                  step={0.05}
                />
              </label>
              <label className={sheet.field}>
                <span className={sheet.lbl}>Top P</span>
                <NumInput
                  id="ms-topp"
                  value={form.sampling.top_p}
                  onChange={(v) => setSampling("top_p", v)}
                  ph="default"
                  min={0}
                  max={1}
                  step={0.01}
                />
              </label>
              <label className={sheet.field}>
                <span className={sheet.lbl}>Top K</span>
                <NumInput
                  id="ms-topk"
                  value={form.sampling.top_k}
                  onChange={(v) => setSampling("top_k", v)}
                  ph="default"
                  min={0}
                  max={1000}
                />
              </label>
              <label className={sheet.field}>
                <span className={sheet.lbl}>Min P</span>
                <NumInput
                  id="ms-minp"
                  value={form.sampling.min_p}
                  onChange={(v) => setSampling("min_p", v)}
                  ph="default"
                  min={0}
                  max={1}
                  step={0.01}
                />
              </label>
              <label className={sheet.field}>
                <span className={sheet.lbl}>Repetition penalty</span>
                <NumInput
                  id="ms-rep"
                  value={form.sampling.repetition_penalty}
                  onChange={(v) => setSampling("repetition_penalty", v)}
                  ph="default"
                  min={0}
                  max={3}
                  step={0.01}
                />
              </label>
              <label className={sheet.field}>
                <span className={sheet.lbl}>Presence penalty</span>
                <NumInput
                  id="ms-pres"
                  value={form.sampling.presence_penalty}
                  onChange={(v) => setSampling("presence_penalty", v)}
                  ph="default"
                  min={-2}
                  max={2}
                  step={0.01}
                />
              </label>
              <label className={sheet.field}>
                <span className={sheet.lbl}>Seed</span>
                <NumInput
                  id="ms-seed"
                  value={form.sampling.seed}
                  onChange={(v) => setSampling("seed", v)}
                  ph="random"
                  min={0}
                  max={2147483647}
                />
              </label>
            </div>
            <p className={m.hint}>
              Sent with every request of the run. Blank leaves a value to the endpoint.
            </p>
          </section>
        </div>
        <div className={`${sheet.foot} ${m.foot}`}>
          <button
            type="button"
            className="btn quiet"
            id="ms-reset"
            disabled={!nLines}
            onClick={() => {
              setTemplateOpen(false);
              fill({}, cat);
              if (cat) setSource("");
            }}
          >
            Reset all
          </button>
          <span
            className={`${sheet.summary} ${m.summary}`}
            id="ms-summary"
            aria-live="polite"
            title={modelConfigLines(cfg).join("\n")}
          >
            {summaryText(cfg)}
          </span>
          <button type="button" className="btn" onClick={() => dlg.current?.close()}>
            Cancel
          </button>
          <button type="submit" className="btn primary" id="ms-apply" disabled={busy}>
            Apply
          </button>
        </div>
      </form>
    </Sheet>
  );
}
