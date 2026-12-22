// New run (and Run again): endpoint, models, repeats, mode, budget, advanced options.
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import api from "../lib/api";
import { classAfterVersionChange, classesForVersion, useClasses } from "../lib/classes";
import { modelConfigLines, modelConfigSummary } from "../lib/format";
import { EndpointsDialog } from "./EndpointsDialog";
import { ModelSettingsDialog } from "./ModelSettingsDialog";
import {
  ADVANCED_KEYS,
  budgetPlaceholder,
  buildBody,
  classHint,
  errorField,
  hintLine,
  INHERITED,
  loadConfigs,
  loadSaved,
  nextName,
  parseNumbers,
  resolveSourceEndpoint,
  saveConfigs,
  saveSettings,
  savedAfterQueue,
  sourceSettings,
  summaryLine,
  withConfig,
  type ConfigStore,
  type FieldKey,
  type NewRunValues,
} from "./newRunLogic";
import { CloseButton, Sheet } from "./Sheet";
import sheet from "./Sheet.module.css";
import type { EndpointModel, EndpointProfile, ModelConfig, SourceMeta } from "./types";
import n from "./NewRun.module.css";

interface Props {
  /** A run's meta: the dialog then becomes Run again, filled in with that run's settings. */
  from: SourceMeta | null;
  onCreated: (ids: string[]) => void;
  onClosed: () => void;
}

type ListedModel = EndpointModel & { unlisted?: boolean };
type ModelsState = "loading" | "ok" | "error";

const FIELD_INPUT: Record<FieldKey, string> = {
  endpoint: "nr-endpoint",
  models: "nr-models",
  repeats: "nr-repeats",
  budget: "nr-budget",
  max_turns: "nr-turns",
  temperature: "nr-temp",
  max_tokens: "nr-tokens",
  name: "nr-name",
};

const msg = (err: unknown) => (err instanceof Error ? err.message : String(err));

export function NewRunDialog({ from, onCreated, onClosed }: Props) {
  const dlg = useRef<HTMLDialogElement>(null);
  const topRef = useRef<HTMLDivElement>(null);
  // Run again: the form starts from the source run; nothing is remembered until it is queued.
  const [src] = useState(() => (from ? sourceSettings(from) : null));
  const [saved] = useState(() => src ?? loadSaved());

  const [profiles, setProfiles] = useState<EndpointProfile[]>([]);
  const [endpoint, setEndpoint] = useState<string | null>(saved.endpoint);
  const [profilesReady, setProfilesReady] = useState(false);
  const [needPick, setNeedPick] = useState(false);
  const [models, setModels] = useState<ListedModel[]>([]);
  const [modelsState, setModelsState] = useState<ModelsState>("loading");
  const [modelsError, setModelsError] = useState("");
  const [picked, setPicked] = useState<string[]>(() => [...(saved.models || [])]);
  const [filter, setFilter] = useState("");
  const [existing, setExisting] = useState<ReadonlySet<string>>(() => new Set());
  const [nameTouched, setNameTouched] = useState(false);
  const [typedName, setTypedName] = useState("");
  const [busy, setBusy] = useState(false);
  const [configs, setConfigs] = useState<ConfigStore>(() => loadConfigs());
  // Run again: the source's model gets exactly the source's settings, none included (never the ones remembered for that model).
  const [srcCfg, setSrcCfg] = useState(() =>
    src ? { model: src.models[0] ?? null, cfg: src.model_config } : null,
  );

  const [repeats, setRepeats] = useState(String(saved.repeats));
  const [mode, setMode] = useState(() =>
    saved.mode === "one_shot"
      ? "one_shot"
      : src && saved.mode === "sample_efficient"
        ? "sample_efficient"
        : "iterative",
  );
  const [startingDesign, setStartingDesign] = useState(
    saved.starting_design === "blank" ? "blank" : "starter",
  );
  const [designVersion, setDesignVersion] = useState(String(src?.design_version ?? 2));
  const [chosenClass, setChosenClass] = useState(saved.construction_class);
  const classes = useClasses();
  const offered = classesForVersion(classes.data, designVersion);
  // Until the server has answered, the remembered class stands; once it has, a class this format does not offer is Open.
  const constructionClass = classes.isPending
    ? chosenClass
    : classAfterVersionChange(chosenClass, classes.data, designVersion);
  const [budget, setBudget] = useState(() =>
    saved.mode === "one_shot" ? "" : String(saved.budget ?? ""),
  );
  const [maxTurns, setMaxTurns] = useState(String(saved.max_turns));
  const [temperature, setTemperature] = useState(String(saved.temperature));
  const [maxTokens, setMaxTokens] = useState(String(saved.max_tokens));
  const [allowPython, setAllowPython] = useState(!!saved.allow_python);
  const [stream, setStream] = useState(!!saved.stream);

  const [top, setTop] = useState("");
  const [errors, setErrors] = useState<Partial<Record<FieldKey, string>>>({});
  const [invalid, setInvalid] = useState<ReadonlySet<FieldKey>>(() => new Set());

  const [settingsFor, setSettingsFor] = useState<string | null>(null);
  const [managing, setManaging] = useState(false);

  const modelsToken = useRef(0);
  const epResolved = useRef(!src);
  const latest = useRef({ endpoint, needPick });
  useEffect(() => {
    latest.current = { endpoint, needPick };
  });
  const focusModel = useRef<string | null>(null);
  useEffect(() => {
    if (focusModel.current !== null)
      document
        .querySelector<HTMLElement>(
          `#nr-models [data-settings="${CSS.escape(focusModel.current)}"]`,
        )
        ?.focus();
    focusModel.current = null;
  });
  useEffect(() => {
    if (top) topRef.current?.scrollIntoView?.({ block: "nearest" });
  }, [top]);

  const cfgOf = useCallback(
    (model: string | null): ModelConfig | null =>
      (srcCfg && srcCfg.model === model
        ? srcCfg.cfg
        : configs[String(endpoint)]?.[model as string]) || null,
    [srcCfg, configs, endpoint],
  );
  function setCfg(model: string, cfg: ModelConfig | null) {
    if (srcCfg && srcCfg.model === model) {
      setSrcCfg({ model, cfg: cfg && Object.keys(cfg).length ? cfg : null });
      return;
    }
    const all = withConfig(configs, endpoint, model, cfg);
    setConfigs(all);
    saveConfigs(all);
  }

  /* --- derived: budget field, run name, summary --- */
  const one = mode === "one_shot";
  const repeatCount = parseInt(repeats, 10) || 1;
  const total = Math.max(1, picked.length) * repeatCount;
  const shownName =
    nameTouched || total !== 1 ? typedName : nextName(picked[0] ?? null, mode, existing);
  const values: NewRunValues = {
    endpoint,
    picked,
    repeats,
    mode,
    startingDesign,
    designVersion,
    constructionClass,
    budget: one ? "" : budget,
    maxTurns,
    temperature,
    maxTokens,
    allowPython,
    stream,
    name: shownName,
  };

  /* --- errors --- */
  function showErrors(list: { key: FieldKey | null; message: string }[]) {
    const bad = new Set<FieldKey>();
    const next: Partial<Record<FieldKey, string>> = {};
    let focusId: string | null = null;
    for (const { key, message } of list) {
      if (!key) {
        setTop(message);
        continue;
      }
      next[key] = message;
      bad.add(key);
      if (ADVANCED_KEYS.has(key)) {
        const adv = document.getElementById("nr-adv") as HTMLDetailsElement | null;
        if (adv) adv.open = true;
      }
      focusId = FIELD_INPUT[key];
    }
    setErrors((e) => ({ ...e, ...next }));
    setInvalid((s) => new Set([...s, ...bad]));
    if (focusId) document.getElementById(focusId)?.focus?.();
  }
  const showServerError = (message: string) => showErrors([{ key: errorField(message), message }]);

  /* --- endpoints and models --- */
  /** Reloads the profiles and settles which endpoint is picked. Resolves to what the models list should load for. */
  async function refreshProfiles() {
    let list: EndpointProfile[];
    try {
      list = (await api.endpoints()).profiles;
    } catch (err) {
      list = [];
      setTop(msg(err));
    }
    let ep = latest.current.endpoint;
    let need = latest.current.needPick;
    // Run again, once the profiles are in: use the source's endpoint, or for a run started without a saved one
    // (CLI, sweep) a profile at the same address; otherwise leave the picker empty until one is chosen.
    if (src && !epResolved.current) {
      epResolved.current = true;
      const r = resolveSourceEndpoint(src, list);
      ep = r.endpoint;
      need = r.needPick;
      if (r.needPick) {
        setErrors((e) => ({ ...e, endpoint: r.note }));
        setInvalid((s) => new Set([...s, "endpoint"]));
      }
    }
    if (!(need && list.length) && !list.some((p) => p.name === ep)) ep = list[0]?.name ?? null;
    latest.current = { endpoint: ep, needPick: need };
    setProfiles(list);
    setProfilesReady(true);
    setEndpoint(ep);
    setNeedPick(need);
    return { ep, need };
  }

  async function loadModels(ep: string | null, need: boolean) {
    const token = ++modelsToken.current;
    setModelsState("loading");
    if (!ep) {
      setModelsState("error");
      setModelsError(need ? "Pick an endpoint to list its models." : "Add an endpoint first.");
      return;
    }
    try {
      const res = await api.models(ep);
      if (token !== modelsToken.current) return;
      // Run again: the source's model is asked for by name even if this endpoint does not list it
      const listed = new Set(res.models.map((m) => m.id));
      const all: ListedModel[] = [
        ...res.models,
        ...(src ? src.models : [])
          .filter((id) => !listed.has(id))
          .map((id) => ({ id, unlisted: true })),
      ];
      const ids = new Set(all.map((m) => m.id));
      setModels(all);
      setModelsState("ok");
      setPicked((p) => p.filter((id) => ids.has(id)));
    } catch (err) {
      if (token !== modelsToken.current) return;
      setModelsState("error");
      setModelsError(msg(err));
    }
  }

  useEffect(() => {
    let live = true;
    api
      .runs()
      .then((d) => {
        if (live) setExisting(new Set(d.runs.map((r) => r.run_id)));
      })
      .catch(() => {});
    void (async () => {
      const { ep, need } = await refreshProfiles();
      if (live) void loadModels(ep, need);
    })();
    return () => {
      live = false;
    };
    // The dialog loads its data once, when it opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function onEndpoint(ev: ChangeEvent<HTMLSelectElement>) {
    const ep = ev.target.value;
    setEndpoint(ep);
    latest.current = { endpoint: ep, needPick: false };
    if (needPick) {
      setNeedPick(false);
      setErrors((e) => ({ ...e, endpoint: "" }));
      setInvalid((s) => {
        const c = new Set(s);
        c.delete("endpoint");
        return c;
      });
    }
    if (!src) setPicked([]); // Run again keeps the source's model picked on any endpoint
    void loadModels(ep, false);
  }

  function toggleModel(id: string, on: boolean) {
    setPicked((p) => (on ? (p.includes(id) ? p : [...p, id]) : p.filter((x) => x !== id)));
  }

  function onDesignVersion(version: string) {
    setDesignVersion(version);
    setChosenClass(classAfterVersionChange(constructionClass, classes.data, version));
  }

  function onMode(value: string) {
    setMode(value);
    if (value === "one_shot") setBudget("");
  }

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (busy || needPick) return;
    setTop("");
    setErrors({});
    setInvalid(new Set());
    const numbers = parseNumbers(values);
    if (!numbers.ok) {
      showErrors(numbers.problems);
      return;
    }
    const body = buildBody({ values, numbers, cfgOf, total, src });
    setBusy(true);
    try {
      const { run_ids } = await api.createRuns(body);
      saveSettings(savedAfterQueue(values, numbers));
      dlg.current?.close();
      onCreated(run_ids);
    } catch (err) {
      showServerError(msg(err));
    } finally {
      setBusy(false);
    }
  }

  const f = filter.toLowerCase();
  const shown = useMemo(
    () => models.filter((m) => !f || m.id.toLowerCase().includes(f)),
    [models, f],
  );
  const customCount = picked.filter((id) => cfgOf(id)).length;
  const autoCfg = cfgOf(null);
  const sampleEff = !!src && src.mode === "sample_efficient";
  const err = (k: FieldKey) => (
    <span className={sheet.fieldErr} data-err={k}>
      {errors[k] ?? ""}
    </span>
  );
  const bad = (k: FieldKey) => (invalid.has(k) ? true : undefined);

  return (
    <>
      <Sheet ref={dlg} onClosed={onClosed}>
        <form id="nr" noValidate onSubmit={(ev) => void submit(ev)}>
          <div className={sheet.head}>
            <h2>
              {src ? (
                <>
                  Run again <span className="dim mono">{`from ${src.run_id}`}</span>
                </>
              ) : (
                "New run"
              )}
            </h2>
            <CloseButton dialog={dlg} />
          </div>
          <div className={sheet.body}>
            <div className={sheet.bannerErr} id="nr-top" role="alert" ref={topRef}>
              {top}
            </div>
            <div className={sheet.field}>
              <label className={sheet.lbl} htmlFor="nr-endpoint">
                Endpoint
              </label>
              <div className={sheet.row}>
                <select
                  className="select"
                  id="nr-endpoint"
                  aria-invalid={bad("endpoint")}
                  value={needPick && profiles.length ? "" : (endpoint ?? "")}
                  onChange={onEndpoint}
                >
                  {needPick && profiles.length ? (
                    <option value="" disabled>
                      Pick an endpoint
                    </option>
                  ) : null}
                  {profiles.length ? (
                    profiles.map((p) => (
                      <option key={p.name} value={p.name}>
                        {p.name} · {p.base_url.replace(/^https?:\/\//, "")}
                      </option>
                    ))
                  ) : profilesReady ? (
                    <option value="">No endpoints</option>
                  ) : null}
                </select>
                <button
                  type="button"
                  className="btn"
                  id="nr-manage"
                  onClick={() => setManaging(true)}
                >
                  Manage endpoints…
                </button>
              </div>
              {err("endpoint")}
            </div>
            <div className={sheet.field}>
              <span className={sheet.lbl} id="nr-models-lbl">
                Models
              </span>
              <input
                className="input"
                id="nr-mfilter"
                type="search"
                placeholder="Filter models"
                aria-label="Filter models"
                hidden={!(modelsState === "ok" && models.length > 8)}
                value={filter}
                onChange={(ev) => setFilter(ev.target.value)}
              />
              <div
                className={n.modelsBox}
                id="nr-models"
                role="group"
                aria-labelledby="nr-models-lbl"
                aria-busy={modelsState === "loading" ? true : undefined}
                aria-invalid={bad("models")}
              >
                {modelsState === "loading" ? (
                  <div className={n.note}>Loading models…</div>
                ) : modelsState === "error" ? (
                  needPick ? (
                    <div className={n.note}>{modelsError}</div>
                  ) : (
                    <div className={n.note}>
                      <span className={sheet.fieldErr}>{modelsError}</span>
                      <br />
                      <button
                        type="button"
                        className="btn small"
                        style={{ marginTop: 8 }}
                        onClick={() => void loadModels(endpoint, needPick)}
                      >
                        Retry
                      </button>
                    </div>
                  )
                ) : !models.length ? (
                  <div className={n.note}>The endpoint lists no models.</div>
                ) : shown.length ? (
                  shown.map((m) => {
                    const cfg = cfgOf(m.id);
                    const sum = modelConfigSummary(cfg);
                    const tip = sum
                      ? modelConfigLines(cfg).join("\n")
                      : "Context, KV cache, speculative decoding, extra arguments, sampling";
                    return (
                      <div className={n.mRow} key={m.id}>
                        <label>
                          <input
                            type="checkbox"
                            value={m.id}
                            checked={picked.includes(m.id)}
                            onChange={(ev) => toggleModel(m.id, ev.target.checked)}
                          />
                          <span className="mono" title={m.id}>
                            {m.id}
                          </span>
                          {m.loaded ? <span className={n.loaded}>loaded</span> : null}
                          {m.unlisted ? (
                            <span
                              className="dim"
                              title="This endpoint does not list this model. The run asks for it by name anyway."
                            >
                              not listed
                            </span>
                          ) : null}
                        </label>
                        <button
                          type="button"
                          className={`btn small quiet ${n.mSet} ${sum ? n.on : ""}`}
                          data-settings={m.id}
                          title={tip}
                          aria-label={`Model settings for ${m.id}${sum ? `: ${sum}` : ""}`}
                          onClick={() => setSettingsFor(m.id)}
                        >
                          {sum || "Settings"}
                        </button>
                      </div>
                    );
                  })
                ) : (
                  <div className={n.note}>No model matches.</div>
                )}
              </div>
              <span className={sheet.hint} id="nr-mhint">
                {hintLine(
                  picked.length,
                  customCount,
                  !picked.length && autoCfg ? modelConfigSummary(autoCfg) : "",
                )}
              </span>
              {err("models")}
            </div>
            <div className={sheet.grid3}>
              <label className={sheet.field}>
                <span className={sheet.lbl}>Repeats</span>
                <input
                  className="input"
                  id="nr-repeats"
                  type="number"
                  min={1}
                  max={20}
                  step={1}
                  aria-invalid={bad("repeats")}
                  value={repeats}
                  onChange={(ev) => setRepeats(ev.target.value)}
                />
                {err("repeats")}
              </label>
              <fieldset className={sheet.field}>
                <legend>Mode</legend>
                <div
                  className={`${sheet.seg} ${sampleEff ? sheet.segTight : ""}`}
                  role="radiogroup"
                  aria-label="Mode"
                >
                  <label>
                    <input
                      type="radio"
                      name="mode"
                      value="iterative"
                      checked={mode === "iterative"}
                      onChange={() => onMode("iterative")}
                    />
                    Iterative
                  </label>
                  {sampleEff ? (
                    <label title="Sample-efficient">
                      <input
                        type="radio"
                        name="mode"
                        value="sample_efficient"
                        checked={mode === "sample_efficient"}
                        onChange={() => onMode("sample_efficient")}
                      />
                      Sample-eff.
                    </label>
                  ) : null}
                  <label>
                    <input
                      type="radio"
                      name="mode"
                      value="one_shot"
                      checked={mode === "one_shot"}
                      onChange={() => onMode("one_shot")}
                    />
                    One-shot
                  </label>
                </div>
                <span className={sheet.fieldErr} data-err="mode"></span>
              </fieldset>
              <label className={sheet.field}>
                <span className={sheet.lbl}>Flight budget</span>
                <input
                  className="input"
                  id="nr-budget"
                  type="number"
                  min={0}
                  max={200}
                  step={1}
                  disabled={one}
                  placeholder={budgetPlaceholder(mode)}
                  aria-invalid={bad("budget")}
                  value={one ? "" : budget}
                  onChange={(ev) => setBudget(ev.target.value)}
                />
                {err("budget")}
              </label>
            </div>
            <fieldset className={sheet.field}>
              <legend>Design format</legend>
              <div className={sheet.seg} role="radiogroup" aria-label="Design format">
                <label>
                  <input
                    type="radio"
                    name="design_version"
                    value="2"
                    checked={designVersion === "2"}
                    onChange={() => onDesignVersion("2")}
                  />
                  v2 · Member graph
                </label>
                <label>
                  <input
                    type="radio"
                    name="design_version"
                    value="1"
                    checked={designVersion === "1"}
                    onChange={() => onDesignVersion("1")}
                  />
                  v1 · Legacy
                </label>
              </div>
              <span className={sheet.fieldErr} data-err="design_version"></span>
            </fieldset>
            <fieldset className={sheet.field}>
              <legend>Class</legend>
              <div className={`${sheet.seg} ${sheet.segFit}`} role="radiogroup" aria-label="Class">
                {offered.map((c) => (
                  <label key={c.id} title={c.label}>
                    <input
                      type="radio"
                      name="construction_class"
                      value={c.id}
                      checked={constructionClass === c.id}
                      onChange={() => setChosenClass(c.id)}
                    />
                    {c.label}
                  </label>
                ))}
              </div>
              {classHint(offered.find((c) => c.id === constructionClass)) ? (
                <span className={sheet.hint}>
                  {classHint(offered.find((c) => c.id === constructionClass))}
                </span>
              ) : null}
              <span className={sheet.fieldErr} data-err="construction_class"></span>
            </fieldset>
            <fieldset className={sheet.field}>
              <legend>Starting design</legend>
              <div className={sheet.seg} role="radiogroup" aria-label="Starting design">
                <label>
                  <input
                    type="radio"
                    name="starting_design"
                    value="starter"
                    checked={startingDesign === "starter"}
                    onChange={() => setStartingDesign("starter")}
                  />
                  Starter
                </label>
                <label>
                  <input
                    type="radio"
                    name="starting_design"
                    value="blank"
                    checked={startingDesign === "blank"}
                    onChange={() => setStartingDesign("blank")}
                  />
                  Blank
                </label>
              </div>
              <span className={sheet.hint}>
                Both starts include the full schema. Blank leaves design.yaml for the agent to
                create.
              </span>
              <span className={sheet.fieldErr} data-err="starting_design"></span>
            </fieldset>
            <details className={n.adv} id="nr-adv">
              <summary>Advanced</summary>
              <div className={n.advBody}>
                <div className={sheet.grid3}>
                  <label className={sheet.field}>
                    <span className={sheet.lbl}>Max turns</span>
                    <input
                      className="input"
                      id="nr-turns"
                      type="number"
                      min={1}
                      max={500}
                      step={1}
                      aria-invalid={bad("max_turns")}
                      value={maxTurns}
                      onChange={(ev) => setMaxTurns(ev.target.value)}
                    />
                    {err("max_turns")}
                  </label>
                  <label className={sheet.field}>
                    <span className={sheet.lbl}>Temperature</span>
                    <input
                      className="input"
                      id="nr-temp"
                      type="number"
                      min={0}
                      max={2}
                      step={0.1}
                      aria-invalid={bad("temperature")}
                      value={temperature}
                      onChange={(ev) => setTemperature(ev.target.value)}
                    />
                    {err("temperature")}
                  </label>
                  <label className={sheet.field}>
                    <span className={sheet.lbl}>Max tokens</span>
                    <input
                      className="input"
                      id="nr-tokens"
                      type="number"
                      min={256}
                      max={65536}
                      step={256}
                      aria-invalid={bad("max_tokens")}
                      value={maxTokens}
                      onChange={(ev) => setMaxTokens(ev.target.value)}
                    />
                    {err("max_tokens")}
                  </label>
                </div>
                <div className={n.checks}>
                  <label className={`check ${sheet.check}`}>
                    <input
                      type="checkbox"
                      id="nr-python"
                      checked={allowPython}
                      onChange={(ev) => setAllowPython(ev.target.checked)}
                    />{" "}
                    Allow run_python
                  </label>
                  <label className={`check ${sheet.check}`}>
                    <input
                      type="checkbox"
                      id="nr-stream"
                      checked={stream}
                      onChange={(ev) => setStream(ev.target.checked)}
                    />{" "}
                    Stream tokens
                  </label>
                </div>
              </div>
            </details>
            {src && Object.keys(src.inherited).length ? (
              <div className={sheet.field}>
                <span className={sheet.lbl}>{`Also from ${src.run_id}`}</span>
                <span className="mono">
                  {INHERITED.filter(([k]) => k in src.inherited)
                    .map(([k, fmt]) => fmt(src.inherited[k]))
                    .join(" · ")}
                </span>
                <span className={sheet.hint}>
                  The form has no field for these; the new run keeps them as they were.
                </span>
              </div>
            ) : null}
            <label className={sheet.field} id="nr-name-wrap" hidden={total !== 1}>
              <span className={sheet.lbl}>Run name</span>
              <input
                className="input mono"
                id="nr-name"
                autoComplete="off"
                spellCheck={false}
                aria-invalid={bad("name")}
                value={shownName}
                onChange={(ev) => {
                  setNameTouched(true);
                  setTypedName(ev.target.value);
                }}
              />
              {err("name")}
            </label>
          </div>
          <div className={sheet.foot}>
            <span className={sheet.summary} id="nr-summary" aria-live="polite">
              {summaryLine(picked.length, repeatCount, total)}
            </span>
            <button type="button" className="btn" onClick={() => dlg.current?.close()}>
              Cancel
            </button>
            <button
              type="submit"
              className="btn primary"
              id="nr-submit"
              disabled={busy || needPick}
            >
              {total === 1 ? "Queue run" : `Queue ${total} runs`}
            </button>
          </div>
        </form>
      </Sheet>
      {settingsFor !== null ? (
        <ModelSettingsDialog
          endpoint={endpoint}
          model={settingsFor}
          config={cfgOf(settingsFor)}
          onApply={(cfg) => {
            const model = settingsFor;
            setCfg(model, cfg);
            if (cfg) toggleModel(model, true); // settings are for a run of this model
            focusModel.current = model;
          }}
          onClosed={() => setSettingsFor(null)}
        />
      ) : null}
      {managing ? (
        <EndpointsDialog
          onChange={() => {
            void (async () => {
              const { ep, need } = await refreshProfiles();
              void loadModels(ep, need);
            })();
          }}
          onClosed={() => setManaging(false)}
        />
      ) : null}
    </>
  );
}
