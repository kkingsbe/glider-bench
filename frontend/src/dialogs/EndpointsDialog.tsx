// The endpoint manager: saved profiles, their cost settings and the app-wide electricity price.
import { useEffect, useRef, useState, type FormEvent } from "react";
import api from "../legacy/api.js";
import {
  applySuggestions,
  COST_HINT,
  listedNote,
  modelsRequest,
  newRow,
  numStr,
  prefillNote,
  readCost,
  rowIds,
  rowsFromCost,
  saveErrorSlot,
  testSummary,
  type PriceRow,
  type RowField,
} from "./endpointsLogic";
import { CloseButton, Sheet } from "./Sheet";
import sheet from "./Sheet.module.css";
import type { CostMode, EndpointProfile, EndpointSettings } from "./types";
import e from "./Endpoints.module.css";

interface Props {
  /** Called when the dialog closes: the saved endpoints may have changed. */
  onChange: () => void;
  onClosed: () => void;
}

const msg = (err: unknown) => (err instanceof Error ? err.message : String(err));

const CELLS: [Exclude<RowField, "watts">, string][] = [
  ["input", "Input price"],
  ["output", "Output price"],
  ["cache_read", "Cache read price"],
  ["cache_write", "Cache write price"],
];

interface Fields {
  name: string;
  url: string;
  key: string;
  model: string;
  mode: CostMode;
  watts: string;
  kwh: string;
  rows: PriceRow[];
}

const BLANK: Fields = {
  name: "",
  url: "",
  key: "",
  model: "",
  mode: "",
  watts: "",
  kwh: "",
  rows: [],
};

function fieldsOf(p: EndpointProfile | null): Fields {
  const c = p?.cost || {};
  return {
    name: p ? p.name : "",
    url: p ? p.base_url : "",
    key: "",
    model: p ? p.default_model || "" : "",
    mode: c.mode || "",
    watts: numStr(c.watts),
    kwh: numStr(c.usd_per_kwh),
    rows: rowsFromCost(c),
  };
}

export function EndpointsDialog({ onChange, onClosed }: Props) {
  const dlg = useRef<HTMLDialogElement>(null);
  const nameRef = useRef<HTMLInputElement>(null);
  const rowsRef = useRef<HTMLTableSectionElement>(null);
  const [profiles, setProfiles] = useState<EndpointProfile[]>([]);
  const [settings, setSettings] = useState<EndpointSettings>({});
  /** The profile being edited by name, or null for a new one. */
  const [current, setCurrent] = useState<string | null>(null);
  const [f, setF] = useState<Fields>(BLANK);
  const [gkwh, setGkwh] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [top, setTop] = useState("");
  const [errName, setErrName] = useState("");
  const [errUrl, setErrUrl] = useState("");
  const [result, setResult] = useState<{ text: string; cls: "" | "ok" | "bad" }>({
    text: "",
    cls: "",
  });
  const [note, setNote] = useState("");
  const [info, setInfo] = useState("");

  const latest = useRef({ current, profiles });
  useEffect(() => {
    latest.current = { current, profiles };
  });
  const initDone = useRef(false);
  const testToken = useRef(0);
  const focus = useRef<"name" | "row" | null>(null);
  useEffect(() => {
    if (focus.current === "name") nameRef.current?.focus();
    if (focus.current === "row")
      rowsRef.current?.querySelector<HTMLInputElement>("tr:last-child input")?.focus();
    focus.current = null;
  });

  const cur = profiles.find((p) => p.name === current) ?? null;
  const set = (patch: Partial<Fields>) => setF((x) => ({ ...x, ...patch }));

  /** Fills every control from `p` (a saved profile, or null for a new one) and clears the messages. */
  function paintForm(p: EndpointProfile | null, st: EndpointSettings) {
    setF(fieldsOf(p));
    setGkwh(numStr(st.usd_per_kwh));
    setConfirmDelete(false);
    setNote("");
    setTop("");
    setErrName("");
    setErrUrl("");
    setResult({ text: "", cls: "" });
    setInfo("");
  }

  async function reload(select?: string | null) {
    let list: EndpointProfile[];
    let st: EndpointSettings = settings;
    let error = "";
    try {
      const r = await api.endpoints();
      list = r.profiles;
      st = r.settings ?? {};
    } catch (err) {
      list = [];
      error = msg(err);
    }
    let next = latest.current.current;
    if (select !== undefined) next = select;
    if (next && !list.some((p) => p.name === next)) next = null;
    if (select === undefined && next === null && list.length && !initDone.current)
      next = list[0]!.name;
    initDone.current = true;
    latest.current = { current: next, profiles: list };
    setProfiles(list);
    setSettings(st);
    setCurrent(next);
    paintForm(list.find((p) => p.name === next) ?? null, st);
    if (error) setTop(error);
  }

  useEffect(() => {
    // Load the saved endpoints once the sheet is open; the state is set after the request.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!confirmDelete) return;
    const t = setTimeout(() => setConfirmDelete(false), 5000);
    return () => clearTimeout(t);
  }, [confirmDelete]);

  const select = (name: string | null) => {
    setCurrent(name);
    latest.current.current = name;
    paintForm(profiles.find((p) => p.name === name) ?? null, settings);
    if (name === null) focus.current = "name";
  };

  const setRow = (key: number, patch: Partial<PriceRow>) =>
    setF((x) => ({ ...x, rows: x.rows.map((r) => (r.key === key ? { ...r, ...patch } : r)) }));

  async function listModels() {
    const url = f.url.trim();
    setNote("Listing models…");
    try {
      const { models } = await api.models(modelsRequest(cur, url, f.key));
      const have = new Set(rowIds(f.rows));
      const add = models.map((x) => x.id).filter((id) => !have.has(id));
      setF((x) => ({ ...x, rows: [...x.rows, ...add.map((id) => newRow(id))] }));
      setNote(listedNote(add.length));
    } catch (err) {
      setNote(msg(err));
    }
  }

  async function prefill() {
    const ids = rowIds(f.rows);
    if (!ids.length) {
      setNote("Add the models first (Add listed models), then prefill their prices.");
      return;
    }
    try {
      const res = await api.priceSuggestions({ base_url: f.url.trim(), models: ids });
      if (!res.source) {
        setNote("No price snapshot is bundled with this install; enter prices by hand.");
        return;
      }
      const out = applySuggestions(f.rows, res);
      setF((x) => ({ ...x, rows: out.rows }));
      setNote(prefillNote(res, out.filled, ids.length));
    } catch (err) {
      setNote(msg(err));
    }
  }

  async function saveGlobal(ev: FormEvent) {
    ev.preventDefault();
    const t = gkwh.trim();
    try {
      const r = await api.saveCostSettings({ usd_per_kwh: t === "" ? null : Number(t) });
      setSettings(r.settings);
      setInfo(
        t === ""
          ? "App-wide electricity price cleared."
          : `App-wide electricity price saved: $${r.settings.usd_per_kwh}/kWh.`,
      );
    } catch (err) {
      setTop(msg(err));
    }
  }

  async function save(ev: FormEvent) {
    ev.preventDefault();
    setTop("");
    setErrName("");
    setErrUrl("");
    setResult({ text: "", cls: "" });
    setInfo("");
    const p = cur;
    const body: Record<string, unknown> = {
      name: f.name.trim(),
      base_url: f.url.trim(),
      default_model: f.model.trim(),
    };
    if (f.key) body.api_key = f.key;
    if (!body.name) {
      setErrName("Give the endpoint a name.");
      nameRef.current?.focus();
      return;
    }
    if (!body.base_url) {
      setErrUrl("Enter the base URL, e.g. http://localhost:8888/v1");
      document.getElementById("ep-url")?.focus();
      return;
    }
    try {
      body.cost = readCost({ mode: f.mode, watts: f.watts, kwh: f.kwh, rows: f.rows });
    } catch (err) {
      setTop(msg(err));
      return;
    }
    try {
      await api.saveEndpoint(body);
      await reload(body.name as string);
      setInfo(p ? "Changes saved." : "Endpoint added.");
    } catch (err) {
      const slot = saveErrorSlot(msg(err));
      if (slot === "name") setErrName(msg(err));
      else if (slot === "base_url") setErrUrl(msg(err));
      else setTop(msg(err));
    }
  }

  async function removeKey() {
    if (!cur) return;
    try {
      await api.saveEndpoint({
        name: cur.name,
        base_url: cur.base_url,
        default_model: cur.default_model || "",
        api_key: "",
      });
      await reload(cur.name);
      setInfo("Key removed.");
    } catch (err) {
      setTop(msg(err));
    }
  }

  async function remove() {
    if (!cur) return;
    if (!confirmDelete) {
      setConfirmDelete(true);
      return;
    }
    try {
      await api.deleteEndpoint(cur.name);
      await reload(null);
      setInfo(`Deleted ${cur.name}.`);
    } catch (err) {
      setTop(msg(err));
    }
  }

  async function test() {
    const url = f.url.trim();
    if (!url) {
      setResult({ text: "Enter a base URL first.", cls: "bad" });
      return;
    }
    const token = ++testToken.current;
    setResult({ text: "Testing…", cls: "" });
    try {
      // an unchanged saved profile with no new key is tested by name so its saved key is used
      const { models } = await api.models(modelsRequest(cur, url, f.key));
      if (token !== testToken.current) return;
      setResult({ text: testSummary(models), cls: "ok" });
    } catch (err) {
      if (token !== testToken.current) return;
      setResult({ text: msg(err), cls: "bad" });
    }
  }

  const energy = f.mode === "energy";
  const g = settings.usd_per_kwh;

  return (
    <Sheet
      ref={dlg}
      className={e.ep}
      onClosed={() => {
        onChange();
        onClosed();
      }}
    >
      <div className={sheet.head}>
        <h2>Endpoints</h2>
        <CloseButton dialog={dlg} />
      </div>
      <div className={e.layout}>
        <div className={e.list} id="ep-list" role="list" aria-label="Saved endpoints">
          {profiles.map((p) => (
            <button
              key={p.name}
              type="button"
              className={e.item}
              role="listitem"
              aria-current={p.name === current}
              onClick={() => select(p.name)}
            >
              <b>{p.name}</b>
              {p.has_key ? (
                <>
                  {" "}
                  <span className="dim">· key saved</span>
                </>
              ) : null}
              <span className={`${e.sub} mono`}>{p.base_url}</span>
            </button>
          ))}
          <div className={e.addRow}>
            <button type="button" className="btn small" onClick={() => select(null)}>
              Add endpoint
            </button>
          </div>
          <form
            className={e.global}
            id="ep-global"
            noValidate
            onSubmit={(ev) => void saveGlobal(ev)}
          >
            <label className={sheet.field}>
              <span className={sheet.lbl}>Electricity price, all endpoints ($/kWh)</span>
              <span className={sheet.row}>
                <input
                  className="input mono"
                  id="ep-gkwh"
                  inputMode="decimal"
                  placeholder="e.g. 0.15"
                  autoComplete="off"
                  value={gkwh}
                  onChange={(ev) => setGkwh(ev.target.value)}
                />
                <button type="submit" className="btn small">
                  Save
                </button>
              </span>
            </label>
            <span className={e.hint}>
              Used by every endpoint charged for electricity that has no price of its own.
            </span>
          </form>
        </div>
        <form
          className={e.form}
          id="ep-form"
          noValidate
          autoComplete="off"
          onSubmit={(ev) => void save(ev)}
        >
          <div className={sheet.bannerErr} id="ep-top" role="alert">
            {top}
          </div>
          <label className={sheet.field}>
            <span className={sheet.lbl}>Name</span>
            <input
              className="input"
              id="ep-name"
              autoComplete="off"
              spellCheck={false}
              ref={nameRef}
              readOnly={!!cur}
              value={f.name}
              onChange={(ev) => set({ name: ev.target.value })}
            />
            <span className={sheet.fieldErr} data-err="name">
              {errName}
            </span>
          </label>
          <label className={sheet.field}>
            <span className={sheet.lbl}>Base URL</span>
            <input
              className="input mono"
              id="ep-url"
              placeholder="http://localhost:8888/v1"
              autoComplete="off"
              spellCheck={false}
              value={f.url}
              onChange={(ev) => set({ url: ev.target.value })}
            />
            <span className={sheet.fieldErr} data-err="base_url">
              {errUrl}
            </span>
          </label>
          <label className={sheet.field}>
            <span className={sheet.lbl}>API key</span>
            <span className={sheet.row}>
              <input
                className="input"
                id="ep-key"
                type="password"
                autoComplete="new-password"
                placeholder={cur?.has_key ? "Saved — leave blank to keep" : "Optional"}
                value={f.key}
                onChange={(ev) => set({ key: ev.target.value })}
              />
              <button
                type="button"
                className="btn"
                id="ep-rmkey"
                hidden={!cur?.has_key}
                onClick={() => void removeKey()}
              >
                Remove key
              </button>
            </span>
          </label>
          <label className={sheet.field}>
            <span className={sheet.lbl}>Default model</span>
            <input
              className="input mono"
              id="ep-model"
              placeholder="Optional"
              autoComplete="off"
              spellCheck={false}
              value={f.model}
              onChange={(ev) => set({ model: ev.target.value })}
            />
          </label>
          <div className={sheet.row}>
            <button type="button" className="btn" id="ep-test" onClick={() => void test()}>
              Test connection
            </button>
            <span
              className={`${e.testResult} ${result.cls ? e[result.cls] : ""}`}
              id="ep-result"
              role="status"
            >
              {result.text}
            </span>
          </div>
          <fieldset className={e.cost}>
            <legend>Cost</legend>
            <div
              className={`${sheet.seg} ${e.costSeg}`}
              role="radiogroup"
              aria-label="How runs on this endpoint are charged"
            >
              {(
                [
                  ["", "Not tracked"],
                  ["tokens", "API tokens"],
                  ["energy", "Electricity"],
                ] as [CostMode, string][]
              ).map(([value, label]) => (
                <label key={value}>
                  <input
                    type="radio"
                    name="ep-cost-mode"
                    value={value}
                    checked={f.mode === value}
                    onChange={() => set({ mode: value })}
                  />
                  {label}
                </label>
              ))}
            </div>
            <p className={e.hint} id="ep-cost-hint">
              {COST_HINT[f.mode]}
            </p>
            <div className={sheet.grid2} id="ep-energy" hidden={!energy}>
              <label className={sheet.field}>
                <span className={sheet.lbl}>Power draw while the model answers (W)</span>
                <input
                  className="input mono"
                  id="ep-watts"
                  inputMode="decimal"
                  placeholder="e.g. 450"
                  autoComplete="off"
                  value={f.watts}
                  onChange={(ev) => set({ watts: ev.target.value })}
                />
                <span className={sheet.fieldErr} data-err="watts"></span>
              </label>
              <label className={sheet.field}>
                <span className={sheet.lbl}>Electricity price for this endpoint ($/kWh)</span>
                <input
                  className="input mono"
                  id="ep-kwh"
                  inputMode="decimal"
                  autoComplete="off"
                  placeholder={g != null ? `App-wide: $${g}` : "Set an app-wide price, or one here"}
                  value={f.kwh}
                  onChange={(ev) => set({ kwh: ev.target.value })}
                />
                <span className={sheet.fieldErr} data-err="usd_per_kwh"></span>
              </label>
            </div>
            <div className={e.prices} id="ep-prices" data-mode={f.mode} hidden={f.mode === ""}>
              <div className={e.pricesHead}>
                <span className={e.lbl} id="ep-prices-lbl">
                  {energy
                    ? "Per-model power draw (W), overrides the endpoint's"
                    : "Per-model prices, $ per 1M tokens"}
                </span>
                <span className={sheet.row}>
                  <button
                    type="button"
                    className="btn small"
                    id="ep-load-models"
                    onClick={() => void listModels()}
                  >
                    Add listed models
                  </button>
                  <button
                    type="button"
                    className="btn small"
                    id="ep-prefill"
                    hidden={f.mode !== "tokens"}
                    onClick={() => void prefill()}
                  >
                    Prefill prices
                  </button>
                  <button
                    type="button"
                    className="btn small"
                    id="ep-add-row"
                    onClick={() => {
                      setF((x) => ({ ...x, rows: [...x.rows, newRow("")] }));
                      focus.current = "row";
                    }}
                  >
                    Add model
                  </button>
                </span>
              </div>
              <table className={e.priceTable}>
                <thead>
                  {energy ? (
                    <tr>
                      <th>Model</th>
                      <th className={e.fWatts}>Watts</th>
                      <th></th>
                    </tr>
                  ) : (
                    <tr>
                      <th>Model</th>
                      <th>Input</th>
                      <th>Output</th>
                      <th>Cache read</th>
                      <th>Cache write</th>
                      <th></th>
                    </tr>
                  )}
                </thead>
                <tbody id="ep-price-rows" ref={rowsRef}>
                  {f.rows.map((r) => (
                    <tr key={r.key} title={r.title}>
                      <td>
                        <input
                          className="input mono"
                          data-f="id"
                          value={r.id}
                          placeholder="model id"
                          aria-label="Model id"
                          spellCheck={false}
                          autoComplete="off"
                          onChange={(ev) => setRow(r.key, { id: ev.target.value })}
                        />
                      </td>
                      {CELLS.map(([field, label]) => (
                        <td key={field}>
                          <input
                            className="input mono"
                            data-f={field}
                            inputMode="decimal"
                            value={r[field]}
                            aria-label={`${label} for ${r.labelId || "new model"}`}
                            autoComplete="off"
                            onChange={(ev) => setRow(r.key, { [field]: ev.target.value })}
                          />
                        </td>
                      ))}
                      <td>
                        <input
                          className="input mono"
                          data-f="watts"
                          inputMode="decimal"
                          value={r.watts}
                          aria-label={`Watts for ${r.labelId || "new model"}`}
                          autoComplete="off"
                          onChange={(ev) => setRow(r.key, { watts: ev.target.value })}
                        />
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn quiet small"
                          aria-label={`Remove ${r.labelId || "row"}`}
                          onClick={() =>
                            setF((x) => ({ ...x, rows: x.rows.filter((q) => q.key !== r.key) }))
                          }
                        >
                          ×
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className={e.hint} id="ep-prices-note" role="status">
                {note}
              </p>
            </div>
          </fieldset>
        </form>
      </div>
      <div className={sheet.foot}>
        <button
          type="button"
          className="btn danger"
          id="ep-delete"
          hidden={!cur}
          onClick={() => void remove()}
        >
          {confirmDelete && cur ? `Confirm: delete ${cur.name}` : "Delete endpoint"}
        </button>
        <span className={sheet.summary} id="ep-msg" role="status">
          {info}
        </span>
        <button type="button" className="btn" onClick={() => dlg.current?.close()}>
          Done
        </button>
        <button type="submit" form="ep-form" className="btn primary" id="ep-save">
          {cur ? "Save changes" : "Add endpoint"}
        </button>
      </div>
    </Sheet>
  );
}
