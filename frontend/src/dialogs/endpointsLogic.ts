/** Endpoint-manager logic with no DOM: the cost form <-> cost block, price rows, suggestions and test results. */
import type {
  CostMode,
  EndpointCost,
  EndpointModel,
  EndpointProfile,
  PriceSuggestionsResponse,
} from "./types";

export const COST_HINT: Record<CostMode, string> = {
  "": "Runs on this endpoint still record tokens and model time, but no dollar cost.",
  tokens:
    "Each model call is charged for the tokens it used at the prices below ($ per 1M tokens). A model with no input or output price shows its cost as —. When the provider reports its own charge (OpenRouter does), that number is used.",
  energy:
    "Each run is charged for the seconds the model spends answering × watts × $/kWh. Simulator and evaluation time are not counted.",
};

export const PRICE_FIELDS = ["input", "output", "cache_read", "cache_write"] as const;
export const ROW_FIELDS = [...PRICE_FIELDS, "watts"] as const;
export type RowField = (typeof ROW_FIELDS)[number];

/** One editable row of the per-model price table; `key` is stable across edits, `labelId` names its inputs. */
export interface PriceRow {
  key: number;
  id: string;
  labelId: string;
  input: string;
  output: string;
  cache_read: string;
  cache_write: string;
  watts: string;
  /** Set when a price was prefilled: where from. */
  title?: string;
}

export const numStr = (v: unknown): string => (v == null ? "" : String(v));

let rowKey = 0;
export function newRow(id: string, r: Partial<Record<RowField, number | null>> = {}): PriceRow {
  return {
    key: ++rowKey,
    id,
    labelId: id,
    input: numStr(r.input),
    output: numStr(r.output),
    cache_read: numStr(r.cache_read),
    cache_write: numStr(r.cache_write),
    watts: numStr(r.watts),
  };
}

export function rowsFromCost(cost: EndpointCost | null | undefined): PriceRow[] {
  return Object.entries(cost?.models || {})
    .filter(([id]) => id !== "*")
    .map(([id, r]) => newRow(id, r));
}

export const rowIds = (rows: readonly PriceRow[]): string[] =>
  rows.map((r) => r.id.trim()).filter(Boolean);

export interface CostForm {
  mode: CostMode;
  watts: string;
  kwh: string;
  rows: readonly PriceRow[];
}

export interface CostBody {
  mode: CostMode | null;
  watts: number | null;
  usd_per_kwh: number | null;
  models: Record<string, Record<RowField, number | null>>;
}

/** The cost block to save; throws an Error with the message to show when a value is not a price. */
export function readCost(f: CostForm): CostBody {
  const num = (v: string, what: string): number | null => {
    const t = String(v).trim();
    if (t === "") return null;
    const n = Number(t);
    if (!isFinite(n) || n < 0) throw new Error(`${what} must be a number of 0 or more`);
    return n;
  };
  const cost: CostBody = {
    mode: f.mode || null,
    watts: num(f.watts, "Watts"),
    usd_per_kwh: num(f.kwh, "Electricity price"),
    models: {},
  };
  for (const row of f.rows) {
    const id = row.id.trim();
    const r = {} as Record<RowField, number | null>;
    for (const field of ROW_FIELDS)
      r[field] = num(row[field], `${id || "A model"}'s ${field.replace("_", " ")}`);
    if (!id) {
      if (Object.values(r).some((v) => v != null)) throw new Error("A price row has no model id");
      continue;
    }
    cost.models[id] = r;
  }
  return cost;
}

/** Rows with the empty prices of each filled from the suggestions; returns how many rows got something. */
export function applySuggestions(
  rows: readonly PriceRow[],
  res: PriceSuggestionsResponse,
): { rows: PriceRow[]; filled: number } {
  let filled = 0;
  const next = rows.map((row) => {
    const sug = res.prices[row.id.trim()];
    if (!sug) return row;
    const copy = { ...row };
    let any = false;
    for (const f of PRICE_FIELDS) {
      const v = sug[f];
      if (copy[f].trim() === "" && v != null) {
        copy[f] = String(v);
        any = true;
      }
    }
    if (!any) return row;
    filled++;
    copy.title = `Prefilled from ${sug.source_key}`;
    return copy;
  });
  return { rows: next, filled };
}

export function prefillNote(res: PriceSuggestionsResponse, filled: number, asked: number): string {
  const missed = asked - Object.keys(res.prices).length;
  return (
    `Filled empty prices for ${filled} model${filled === 1 ? "" : "s"} from LiteLLM's price table (snapshot ${res.snapshot_date || "undated"}). Check them against your provider before saving.` +
    (missed ? ` No match for ${missed}.` : "")
  );
}

export function listedNote(added: number): string {
  return added
    ? `Added ${added} model${added === 1 ? "" : "s"}. Rows left blank are not saved.`
    : "Every listed model already has a row.";
}

export function testSummary(models: readonly EndpointModel[]): string {
  const loaded = models.filter((m) => m.loaded).length;
  return `Reachable · ${models.length} model${models.length === 1 ? "" : "s"}${loaded ? `, ${loaded} loaded` : ""}`;
}

/** An unchanged saved profile with no new key is asked by name so its saved key is used. */
export function modelsRequest(
  p: EndpointProfile | null,
  url: string,
  key: string,
): string | { base_url: string; api_key: string | undefined } {
  return p && url === p.base_url && !key ? p.name : { base_url: url, api_key: key || undefined };
}

/** Which field a save error is about. */
export function saveErrorSlot(message: string): "name" | "base_url" | null {
  return /name/i.test(message) ? "name" : /url/i.test(message) ? "base_url" : null;
}
