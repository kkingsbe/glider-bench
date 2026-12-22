// Throwaway mockup of the Compare page. Plain DOM on purpose: phase 3 deletes it.
import { modelConfigLines, modelConfigSummary } from "../src/lib/format";
import { classRank } from "../src/lib/classes";
import {
  emptyEditions,
  madeUpEditions,
  madeUpGlider,
  madeUpPaths,
  realEditions,
  realGlider,
  realPaths,
  type Cell,
  type CellRun,
  type Column,
  type Edition,
  type Flight,
  type Glider,
} from "./data";

type Source = "real" | "full" | "empty";
type Measure = "wall_s" | "tokens" | "usd";
const q = new URLSearchParams(location.search);
const st = {
  data: (q.get("data") ?? "real") as Source,
  edition: q.get("version") ?? "",
  mode: q.get("mode") ?? "iterative",
  start: q.get("start") ?? "blank",
  cls: q.get("class") ?? "open",
  x: (q.get("x") ?? "wall_s") as Measure,
  open: new Set<string>((q.get("open") ?? "").split(",").filter(Boolean)),
  hot: null as string | null,
};
if (q.get("theme")) document.documentElement.dataset.theme = q.get("theme")!;

let editions: Edition[] = [];
const gliders = new Map<string, Glider>();
const paths = new Map<string, Flight[]>();
const page = document.getElementById("page")!;
const esc = (s: string) =>
  s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);
const m1 = (v: number) => (v === 0 ? "0" : v.toFixed(1));
const time = (s: number) => {
  const min = Math.round(s / 60);
  if (s < 90) return `${Math.round(s)} s`;
  return min < 90 ? `${min} min` : `${Math.floor(min / 60)} h ${min % 60} min`;
};
const mtok = (t: number) => `${(t / 1e6).toFixed(1)}M`;
const usd = (v: number) => `$${v.toFixed(2)}`;
const CHEV = `<svg viewBox="0 0 10 10"><path d="M3 1l4 4-4 4"/></svg>`;
const DOWN = `<svg viewBox="0 0 9 9"><path d="M1 3l3.5 3.5L8 3"/></svg>`;

/* ---- what the page shows ---- */
function shortName(model: string): { base: string; variant: string; publisher: string } {
  const [path, variant = ""] = model.split(":") as [string, string?];
  const parts = path.split("/");
  return {
    base: parts.at(-1)!.replace(/-GGUF$/i, ""),
    variant,
    publisher: parts.length > 1 ? parts[0]! : "",
  };
}
function names(ed: Edition): Map<string, string> {
  const out = new Map<string, string>();
  for (const s of ed.setups) {
    const n = shortName(s.model);
    const twins = ed.setups.filter((o) => o !== s && shortName(o.model).base === n.base);
    const add: string[] = [];
    if (twins.some((t) => shortName(t.model).publisher !== n.publisher)) add.push(n.publisher);
    if (twins.some((t) => shortName(t.model).variant !== n.variant)) add.push(n.variant);
    const same = twins.filter((t) => t.model === s.model);
    if (same.length) {
      const differs = Object.entries(s.model_config ?? {}).filter(([k, v]) =>
        same.some((t) => JSON.stringify(t.model_config?.[k]) !== JSON.stringify(v)),
      );
      add.push(modelConfigSummary(Object.fromEntries(differs)) || "default settings");
    }
    out.set(s.id, [n.base, add.filter(Boolean).join(", ")].filter(Boolean).join(" · "));
  }
  return out;
}
interface Table {
  ed: Edition;
  names: Map<string, string>;
  cols: { id: string; label: string; col: Column | null }[];
  rows: string[];
  maxM: number;
  cell: (setup: string, cls: string) => Cell | undefined;
}
function table(): Table {
  const ed = editions.find((e) => e.id === st.edition) ?? editions[0]!;
  const labels = new Map(ed.columns.map((c) => [c.class_id, c.class_label]));
  const cols = [...labels.keys()]
    .sort((a, b) => classRank(a) - classRank(b))
    .map((id) => ({
      id,
      label: labels.get(id)!,
      col:
        ed.columns.find((c) => c.class_id === id && c.mode === st.mode && c.start === st.start) ??
        null,
    }));
  if (cols.length && !labels.has(st.cls)) st.cls = cols[0]!.id;
  const cell = (s: string, cls: string) =>
    cols.find((c) => c.id === cls)?.col?.cells.find((c) => c.setup === s);
  const nm = names(ed);
  const rank = (s: string) => (cell(s, st.cls) ? 0 : cols.some((c) => cell(s, c.id)) ? 1 : 2);
  const rows = ed.setups
    .map((s) => s.id)
    .sort(
      (a, b) =>
        rank(a) - rank(b) ||
        (cell(b, st.cls)?.mean_m ?? 0) - (cell(a, st.cls)?.mean_m ?? 0) ||
        nm.get(a)!.localeCompare(nm.get(b)!),
    );
  const all = ed.columns.flatMap((c) => [
    c.reference?.score_m ?? 0,
    c.starter_m ?? 0,
    ...c.cells.map((x) => x.mean_m),
  ]);
  // Whole 5 m blocks, so the metre rule ends on a block.
  return { ed, names: nm, cols, rows, cell, maxM: Math.ceil((Math.max(10, ...all) + 1) / 5) * 5 };
}
function note(c: Cell): string {
  const n = c.runs.length;
  if (c.same_as_starter) return "same as starter";
  if (c.n_invalid === n) return "no valid design";
  if (c.n_invalid) return `${c.n_invalid} of ${n} invalid`;
  return n < 3 ? `${n} run${n > 1 ? "s" : ""}` : "";
}

/* ---- table and list ---- */
function value(c: Cell | undefined): string {
  if (!c) return `<div class="val none">–</div>`;
  const all = c.runs.length;
  const pm = c.plus_minus_m != null && c.mean_m > 0 && !c.same_as_starter;
  const say = note(c) || (pm ? `± ${m1(c.plus_minus_m!)}` : "");
  return `<div class="val">${m1(c.mean_m)}</div><div class="note${c.n_invalid === all ? " bad" : ""}">${say}</div>`;
}
const pins = (t: Table) => [
  ...(t.cols.some((c) => c.col?.reference)
    ? [
        {
          id: "ref",
          label: "Reference glider",
          v: (c: Column | null) => c?.reference?.score_m ?? null,
        },
      ]
    : []),
  ...(st.start === "starter" && t.cols.some((c) => c.col?.starter_m != null)
    ? [{ id: "starter", label: "Starter design", v: (c: Column | null) => c?.starter_m ?? null }]
    : []),
];
const nameBtn = (t: Table, s: string) =>
  `<button class="name" data-open="${s}" aria-expanded="${st.open.has(s)}">${CHEV}<span>${esc(t.names.get(s)!)}</span></button>`;

function board(t: Table): string {
  const sorted = (id: string) => (id === st.cls ? ` class="sorted"` : "");
  const head = t.cols
    .map(
      (c) =>
        `<th${c.id === st.cls ? ` aria-sort="descending"` : ""}><button class="sort" data-cls="${c.id}">${c.label}${DOWN}</button></th>`,
    )
    .join("");
  const pinned = pins(t)
    .map(
      (p) =>
        `<tr class="pin"><th>${p.label}</th>${t.cols
          .map((c) => {
            const v = p.v(c.col);
            return `<td${sorted(c.id)}><div class="val${v == null ? " none" : ""}">${v == null ? "–" : m1(v)}</div></td>`;
          })
          .join("")}<td class="plate" data-strip="${p.id}"></td></tr>`,
    )
    .join("");
  const rows = t.rows
    .map((s) => {
      const cells = t.cols.map((c) => `<td${sorted(c.id)}>${value(t.cell(s, c.id))}</td>`).join("");
      const open = st.open.has(s)
        ? `<tr class="open"><td colspan="${t.cols.length + 2}">${opened(
            t,
            s,
            t.cols.map((c) => c.id),
          )}</td></tr>`
        : "";
      return `<tr class="row" data-setup="${s}"><th scope="row">${nameBtn(t, s)}</th>${cells}<td class="plate" data-strip="${s}"></td></tr>${open}`;
    })
    .join("");
  const many = t.cols.length > 3;
  return `<table class="board${many ? " many" : ""}"><colgroup><col class="c-name">${t.cols.map(() => `<col class="c-cls">`).join("")}<col></colgroup><thead><tr><th>Model</th>${head}<td class="plate" data-strip="rule"></td></tr></thead><tbody>${pinned}${rows}</tbody></table>`;
}
function list(t: Table): string {
  const col = t.cols.find((c) => c.id === st.cls)?.col ?? null;
  const tabs = t.cols
    .map(
      (c) =>
        `<button role="tab" data-cls="${c.id}" aria-selected="${c.id === st.cls}">${c.label}</button>`,
    )
    .join("");
  const pinned = pins(t)
    .map((p) => {
      const v = p.v(col);
      return `<div class="item pin"><div class="line"><span>${p.label}</span><div class="val">${v == null ? "–" : m1(v)}</div></div><div class="plate" data-strip="${p.id}"></div></div>`;
    })
    .join("");
  const items = t.rows
    .map((s) => {
      const x = t.cell(s, st.cls);
      const det = st.open.has(s) ? `<div class="detail">${opened(t, s, [st.cls])}</div>` : "";
      return `<div class="item sorted" data-setup="${s}"><div class="line">${nameBtn(t, s)}<div class="nums">${value(x)}</div></div>${x ? `<div class="plate" data-strip="${s}"></div>` : ""}${det}</div>`;
    })
    .join("");
  return `<div class="list"><div class="tabs classes" role="tablist" aria-label="Class">${tabs}</div><div class="plate" data-strip="rule"></div>${pinned}${items}</div>`;
}

/* ---- the plate: the sorted class's flights on one metre scale ---- */
const PAD = 12;
const ALT = 5.4; // px per metre of altitude
function strip(t: Table, id: string, W: number, Hs: number): string {
  const col = t.cols.find((c) => c.id === st.cls)?.col ?? null;
  const x = (m: number) => PAD + (Math.max(-2, m) / t.maxM) * (W - 2 * PAD);
  const n = (v: number) => v.toFixed(1);
  if (id === "rule") {
    const step = W < 300 ? 20 : 10;
    let g = "";
    for (let m = 0; m < t.maxM; m += 5)
      g += `<rect class="${(m / 5) % 2 ? "gap" : "block"}" x="${n(x(m))}" y="${Hs - 5}" width="${n(x(m + 5) - x(m))}" height="4"/>`;
    for (let m = 0; m <= t.maxM; m += step)
      g += `<text class="tick" x="${n(x(m))}" y="${Hs - 11}" text-anchor="${m ? (x(m) > W - 24 ? "end" : "middle") : "start"}">${m}${m + step > t.maxM ? " m" : ""}</text>`;
    return `<svg width="${W}" height="${Hs}" aria-hidden="true">${g}</svg>`;
  }
  const c = t.cell(id, st.cls);
  let g = "";
  // The reference and starter lines begin on their own rows and run down through every model.
  const at = (v: number | null | undefined, cls: string, from: number) =>
    v == null
      ? ""
      : `<line class="${cls}" x1="${n(x(v))}" x2="${n(x(v))}" y1="${from}" y2="${Hs}"/>`;
  const flag = (v: number) => `<path class="flag" d="M${n(x(v) - 6)} 9h12l-6 10z"/>`;
  g += at(col?.reference?.score_m, "refline", id === "ref" ? 19 : 0);
  if (id !== "ref") g += at(col?.starter_m, "startline", id === "starter" ? 19 : 0);
  if (id === "ref" && col?.reference) g += flag(col.reference.score_m);
  if (id === "starter" && col?.starter_m != null) g += flag(col.starter_m);
  if (!c) return `<svg width="${W}" height="${Hs}" aria-hidden="true">${g}</svg>`;

  const ground = Hs - 9;
  const flights = c.runs.flatMap((r) => paths.get(r.run_id) ?? []);
  const alpha = Math.max(0.16, Math.min(0.5, 5 / Math.max(1, flights.length)));
  const trails = [...flights]
    .sort((a, b) => Number(b.broke) - Number(a.broke))
    .map(
      (f) =>
        `<path class="trail${f.broke ? " broke" : ""}" pathLength="1" d="M${f.points.map((p) => `${n(x(p[0]))} ${n(ground - p[1] * ALT)}`).join("L")}"/>`,
    )
    .join("");
  g += `<g style="--a:${alpha.toFixed(2)}">${trails}</g><line class="ground" x1="${PAD}" x2="${W - PAD}" y1="${ground + 0.5}" y2="${ground + 0.5}"/>`;
  if (c.n_invalid === c.runs.length)
    return `<svg width="${W}" height="${Hs}" aria-hidden="true">${g}<path class="cross" d="M${PAD - 5} ${ground - 5}l10 10m0-10l-10 10"/></svg>`;
  const mx = x(c.mean_m);
  if (c.plus_minus_m)
    g += `<line class="spread" x1="${n(x(Math.max(0, c.mean_m - c.plus_minus_m)))}" x2="${n(Math.min(W - 2, x(c.mean_m + c.plus_minus_m)))}" y1="${ground + 0.5}" y2="${ground + 0.5}"/>`;
  g += `<line class="land" x1="${n(mx)}" x2="${n(mx)}" y1="${ground - 6}" y2="${ground + 5}"/>`;
  const best = gliders.get(c.runs[0]!.run_id);
  if (best && !("missing" in best)) {
    // One scale for the class, set by the widest glider that leads a row here.
    const spans = t.rows.flatMap((r) => {
      const k = t.cell(r, st.cls)?.runs[0];
      const o = k?.valid ? gliders.get(k.run_id) : undefined;
      return o && !("missing" in o) ? [o.span, o.length] : [];
    });
    const px = Math.min(44 / Math.max(...spans), 60);
    const nose = Math.max(
      ...best.quads.flat().map((q) => q[1]),
      ...best.lines.flatMap((l) => [l.a[1], l.b[1]]),
    );
    const P = (q: number[]) => `${n((q[1]! - nose) * px)} ${n(q[0]! * px)}`;
    const body =
      best.lines.map((l) => `<path d="M${P(l.a)}L${P(l.b)}"/>`).join("") +
      best.quads.map((q) => `<path class="wing" d="M${q.map(P).join("L")}Z"/>`).join("");
    g += `<g transform="translate(${n(mx + (best.length * px) / 2)} ${n(Math.min(ground - 26, Hs / 2 - 4))})"><g class="craft" style="--from:${n(-mx)}px">${body}</g></g>`;
  }
  return `<svg width="${W}" height="${Hs}" aria-hidden="true">${g}</svg>`;
}
function strips(t: Table, only?: string, fly = false): void {
  for (const el of page.querySelectorAll<HTMLElement>("[data-strip]")) {
    if (!el.offsetParent || (only && el.dataset.strip !== only)) continue;
    el.innerHTML = strip(
      t,
      el.dataset.strip!,
      el.clientWidth,
      Number(getComputedStyle(el).getPropertyValue("--h")),
    );
    el.classList.toggle("fly", fly && !q.has("shot"));
  }
}

/* ---- opened rows ---- */
function about(t: Table, s: string): string {
  const x = t.ed.setups.find((o) => o.id === s)!;
  const lines = modelConfigLines(x.model_config);
  return `<div class="about"><b>${esc(x.model)}</b>${lines.length ? lines.map(esc).join("<br>") : "Default settings"}</div>`;
}
/** Every glider of a setup on one scale, grouped by class: 150 px for the widest, on a phone what fits. */
function opened(t: Table, s: string, classes: string[]): string {
  const groups = classes.map((id) => ({ id, c: t.cell(s, id) })).filter((k) => k.c);
  const all = groups.flatMap((k) => k.c!.runs.map((r) => gliders.get(r.run_id)));
  let px = Infinity;
  for (const g of all) if (g && !("missing" in g)) px = Math.min(px, 150 / g.span, 120 / g.length);
  const tall = Math.max(
    0,
    ...all.map((g) => (g && !("missing" in g) ? Math.ceil(g.length * px) + 2 : 0)),
  );
  const body = groups
    .map(
      (k) =>
        `<section class="group"><h2>${t.cols.find((c) => c.id === k.id)!.label}</h2><ul class="runs">${k.c!.runs.map((r) => runItem(r, px)).join("")}</ul></section>`,
    )
    .join("");
  return `<div class="sheet-in" style="--tall:${tall}px">${about(t, s)}<div class="groups">${body || "No runs in this class."}</div></div>`;
}
function runItem(r: CellRun, px: number): string {
  const bits = [
    [r.wall_s != null ? time(r.wall_s) : "", r.tokens != null ? `${mtok(r.tokens)} tokens` : ""]
      .filter(Boolean)
      .join(", "),
    r.flight_budget ? `${r.flights_used ?? "?"} of ${r.flight_budget} flights` : "",
    r.usd != null ? usd(r.usd) : "",
    ["recovered", "none"].includes(r.submission_kind)
      ? "Not submitted, scored the design it left"
      : "",
  ].filter(Boolean);
  return `<li class="run">${figure(gliders.get(r.run_id), px)}<b class="${r.valid ? "" : "bad"}">${r.valid ? `${m1(r.score_m)} m` : "No valid design"}</b>${bits.map((b) => `<span>${b}</span>`).join("")}<a href="http://localhost:8770/#/run/${encodeURIComponent(r.run_id)}" title="${esc(r.run_id)}">Open run</a></li>`;
}
function figure(g: Glider | undefined, px: number): string {
  if (!g) return `<figure class="fig"><div class="missing"></div></figure>`;
  if ("missing" in g) return `<figure class="fig"><div class="missing">${g.missing}</div></figure>`;
  const pts = [...g.quads.flat(), ...g.lines.flatMap((l) => [l.a, l.b])];
  const wide = Math.ceil(g.span * px) + 2;
  const cx = (Math.max(...pts.map((p) => p[0])) + Math.min(...pts.map((p) => p[0]))) / 2;
  const top = Math.max(...pts.map((p) => p[1]));
  const X = (p: number[]) => (wide / 2 + (p[0]! - cx) * px).toFixed(1);
  const Y = (p: number[]) => (1 + (top - p[1]!) * px).toFixed(1);
  const h = Math.ceil(g.length * px) + 2;
  const lines = g.lines
    .map(
      (l) =>
        `<path d="M${X(l.a)} ${Y(l.a)}L${X(l.b)} ${Y(l.b)}" stroke-width="${Math.max(1.2, l.w * px)}"/>`,
    )
    .join("");
  const quads = g.quads
    .map((k) => `<path d="M${k.map((p) => `${X(p)} ${Y(p)}`).join("L")}Z" class="wing"/>`)
    .join("");
  const cap = `${g.span.toFixed(2)} m span`;
  return `<figure class="fig"><svg width="${wide}" height="${h}" role="img" aria-label="Glider from above, ${cap}, ${g.length.toFixed(2)} m long">${lines}${quads}</svg><figcaption>${cap}</figcaption></figure>`;
}

/* ---- charts ---- */
const H = 400;
const ctx2d = document.createElement("canvas").getContext("2d")!;
const textW = (s: string) => {
  ctx2d.font = "500 12px 'Atkinson Hyperlegible Next', system-ui, sans-serif";
  return ctx2d.measureText(s).width;
};

/** Up to two lines, broken at a separator, the last one cut if it still doesn't fit. */
function wrap(s: string, w: number): string[] {
  if (textW(s) <= w) return [s];
  const parts = s.split(/(?<=[-\s])/);
  let a = "";
  while (parts.length && textW(a + parts[0]!) <= w) a += parts.shift()!;
  let b = parts.join("");
  if (textW(b) > w) {
    while (b.length > 1 && textW(`${b}…`) > w) b = b.slice(0, -1);
    b += "…";
  }
  return a ? [a.trim(), b] : [b];
}
/** Pushes labels apart, keeping their order, inside [top, bottom]. */
function spread(items: { y: number; h: number }[], top: number, bottom: number): number[] {
  const order = items.map((_, i) => i).sort((a, b) => items[a]!.y - items[b]!.y);
  const ys = items.map((i) => i.y);
  for (let k = 0; k < 60; k++)
    for (let j = 1; j < order.length; j++) {
      const a = order[j - 1]!;
      const b = order[j]!;
      const over = (items[a]!.h + items[b]!.h) / 2 - (ys[b]! - ys[a]!);
      if (over > 0) {
        ys[a]! -= over / 2;
        ys[b]! += over / 2;
      }
    }
  let min = top;
  for (const i of order) {
    ys[i] = Math.max(ys[i]!, min + items[i]!.h / 2);
    min = ys[i]! + items[i]!.h / 2;
  }
  let max = bottom;
  for (const i of [...order].reverse()) {
    ys[i] = Math.min(ys[i]!, max - items[i]!.h / 2);
    max = ys[i]! - items[i]!.h / 2;
  }
  return ys;
}
interface Curve {
  setup: string;
  pts: [number, number][];
  last: number;
}
function curve(c: Cell, start: string): Curve | null {
  if (c.runs.some((r) => r.flights_used == null || !r.flight_budget)) return null;
  const budget = Math.max(...c.runs.map((r) => r.flight_budget!));
  const last = Math.max(...c.runs.map((r) => r.flights_used!));
  const at = (r: CellRun, f: number) =>
    f >= r.flights_used! ? r.score_m : r.eff.find((e) => e.flights === f)?.score_m;
  const pts: [number, number][] = [];
  for (const f of [
    ...new Set([...(start === "starter" ? [0] : []), 1, 5, 10, 20, last, budget]),
  ].sort((a, b) => a - b)) {
    if (f > budget || (f === 0 && start !== "starter")) continue;
    const vs = c.runs.map((r) => (f >= last ? r.score_m : at(r, f)));
    if (vs.some((v) => v == null)) continue;
    pts.push([f, vs.reduce<number>((a, v) => a + v!, 0) / vs.length]);
  }
  return { setup: c.setup, pts, last };
}
const lead = (t: Table) => t.rows.find((s) => t.cell(s, st.cls) && t.cell(s, st.cls)!.mean_m > 0);
const who = (t: Table, s: string) => `data-setup="${s}"${s === lead(t) ? ` class="lead"` : ""}`;
function frame(t: Table, col: Column, W: number, L: number, R: number) {
  const top = 26;
  const bottom = H - 46;
  const y = (v: number) => bottom - (v / t.maxM) * (bottom - top);
  let g = "";
  for (let v = 0; v < t.maxM; v += 5)
    g += `<rect class="${(v / 5) % 2 ? "gap" : "block"}" x="${L - 10}" y="${y(v + 5)}" width="4" height="${y(v) - y(v + 5)}"/>`;
  for (let v = 0; v <= t.maxM; v += 10)
    g += `<line class="grid${v ? "" : " base"}" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="tick" x="${L - 16}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  g += `<text class="tick" x="${L - 16}" y="${top - 12}" text-anchor="end">m</text>`;
  const refs: [number, string][] = [];
  if (col.reference) refs.push([col.reference.score_m, "Reference glider"]);
  if (col.starter_m != null) refs.push([col.starter_m, "Starter design"]);
  // Drawn last, so the lines pass behind the words.
  let names = "";
  for (const [v, label] of refs) {
    g += `<line class="refline" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/>`;
    names += `<text class="halo" x="${L + 6}" y="${y(v) - 6}">${label}</text>`;
  }
  return { g, names, y, top, bottom };
}
function improvement(t: Table, col: Column, W: number): string {
  const curves = col.cells.map((c) => curve(c, col.start));
  const lines = curves.filter((c): c is Curve => c != null && c.pts.length > 0);
  const lost = curves.length - lines.length;
  if (!lines.length) return `<p class="note">${lostNote(lost)}</p>`;
  const L = 52;
  const label = (s: string) => t.names.get(s)!;
  const R = Math.min(Math.max(...lines.map((l) => textW(label(l.setup)))) + 26, W * 0.36);
  const f = frame(t, col, W, L, R);
  const budget = Math.max(...lines.map((l) => l.pts.at(-1)![0]));
  const x = (v: number) => L + 4 + (v / budget) * (W - R - L - 8);
  let g = f.g;
  for (let v = 0; v <= budget; v += 5)
    g += `<text class="tick" x="${x(v)}" y="${f.bottom + 17}" text-anchor="middle">${v}</text>`;
  g += `<text x="${(L + W - R) / 2}" y="${H - 12}" text-anchor="middle">Test flights</text>`;
  const labels = lines.map((l) => ({ l, t: wrap(label(l.setup), R - 24) }));
  const ys = spread(
    labels.map((k) => ({ y: f.y(k.l.pts.at(-1)![1]), h: 4 + 13 * k.t.length })),
    0,
    f.bottom + 12,
  );
  labels.forEach(({ l, t: text }, i) => {
    const P = (p: [number, number][]) =>
      p.map((k) => `${x(k[0]).toFixed(1)} ${f.y(k[1]).toFixed(1)}`).join("L");
    const fly = l.pts.filter((p) => p[0] <= l.last);
    const rest = l.pts.filter((p) => p[0] >= l.last);
    const ye = f.y(l.pts.at(-1)![1]);
    const xe = W - R - 4;
    const dots = fly.map((p) => `<circle cx="${x(p[0])}" cy="${f.y(p[1])}" r="2.5"/>`).join("");
    g += `<g ${who(t, l.setup)}>${fly.length > 1 ? `<path d="M${P(fly)}" class="fly-line"/>` : ""}${rest.length > 1 ? `<path d="M${P(rest)}" class="held"/>` : ""}${dots}<path d="M${xe + 2} ${ye}L${xe + 14} ${ys[i]}" class="tie"/>${text.map((s, k) => `<text class="who" x="${xe + 18}" y="${ys[i]! + 4 + 13 * (k - (text.length - 1) / 2)}">${esc(s)}</text>`).join("")}<path class="hit" d="M${P(l.pts)}"/></g>`;
  });
  return (
    svg(W, g + f.names, `Improvement by test flights, ${col.class_label}`) +
    (lost ? `<p class="note">${lostNote(lost)}</p>` : "")
  );
}
const lostNote = (n: number) =>
  `${n} model${n > 1 ? "s" : ""} not drawn: test flights weren't recorded.`;

const TICKS: Record<Measure, number[]> = {
  wall_s: [10, 30, 60, 120, 300, 600, 1200, 1800, 3600, 7200, 18000, 36000, 86400],
  tokens: [1e4, 2e4, 5e4, 1e5, 2e5, 5e5, 1e6, 2e6, 5e6, 1e7, 2e7, 5e7, 1e8],
  usd: [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100],
};
function costChart(t: Table, col: Column, W: number): string {
  const pts = col.cells.filter((c) => c[st.x] != null && c[st.x]! > 0);
  const lost = col.cells.length - pts.length;
  const what = { wall_s: "time", tokens: "tokens", usd: "a price" }[st.x];
  const missing = lost
    ? `<p class="note">${lost} model${lost > 1 ? "s" : ""} not drawn: no ${what.replace("a ", "")} recorded.</p>`
    : "";
  if (!pts.length) return missing;
  const L = 52;
  const R = 20;
  const f = frame(t, col, W, L, R);
  const v = pts.map((c) => c[st.x]!);
  const lo = Math.log(Math.min(...v) / 1.6);
  const hi = Math.log(Math.max(...v) * 1.6);
  const x = (n: number) => L + ((Math.log(n) - lo) / (hi - lo)) * (W - R - L);
  const fmt = {
    wall_s: (n: number) => (n < 60 ? `${n} s` : n < 3600 ? `${n / 60} min` : `${n / 3600} h`),
    tokens: (n: number) => (n < 1e6 ? `${n / 1e6}M` : `${n / 1e6}M`),
    usd: (n: number) => `$${n}`,
  }[st.x];
  let g = f.g;
  let free = L;
  for (const n of TICKS[st.x]) {
    if (x(n) < free || x(n) > W - R) continue;
    free = x(n) + 56;
    g += `<line class="grid" x1="${x(n)}" x2="${x(n)}" y1="${f.bottom}" y2="${f.bottom + 4}"/><text class="tick" x="${x(n)}" y="${f.bottom + 17}" text-anchor="middle">${fmt(n)}</text>`;
  }
  const title = { wall_s: "Time per run", tokens: "Tokens per run", usd: "Cost per run" }[st.x];
  g += `<text x="${(L + W - R) / 2}" y="${H - 12}" text-anchor="middle">${title}</text>`;
  let leaders = ""; // under every label, whose halo then covers them
  let marks = "";
  const taken: number[][] = pts.map((c) => [
    x(c[st.x]!) - 6,
    f.y(c.mean_m) - 6,
    x(c[st.x]!) + 6,
    f.y(c.mean_m) + 6,
  ]);
  for (const v of [col.reference?.score_m, col.starter_m])
    if (v != null) taken.push([L, f.y(v) - 17, L + 110, f.y(v)]);
  for (const c of [...pts].sort((a, b) => b.mean_m - a.mean_m)) {
    const cx = x(c[st.x]!);
    const cy = f.y(c.mean_m);
    const s = t.names.get(c.setup)!;
    const words = wrap(s, W < 520 ? 120 : 400);
    const w = Math.max(...words.map(textW));
    const tall = 14 * words.length;
    const spots = [
      [cx + 9, cy - tall / 2],
      [cx - 9 - w, cy - tall / 2],
      ...[-9 - tall, 9, -24 - tall, -39 - tall, -54 - tall].flatMap((dy) => [
        [cx - w / 2, cy + dy],
        [cx + 4, cy + dy],
        [cx - 4 - w, cy + dy],
      ]),
    ].map(([a, b]) => [a!, b!, a! + w, b! + tall]);
    const cost = (k: number[]) =>
      taken.reduce(
        (sum, o) =>
          sum +
          Math.max(0, Math.min(k[2]!, o[2]!) - Math.max(k[0]!, o[0]!)) *
            Math.max(0, Math.min(k[3]!, o[3]!) - Math.max(k[1]!, o[1]!)),
        0,
      ) +
      40 *
        (Math.max(0, L - k[0]!) + Math.max(0, k[2]! - W + 2) + Math.max(0, k[3]! - f.bottom + 1));
    const best = spots.reduce((a, b) => (cost(b) < cost(a) - 0.5 ? b : a));
    taken.push(best);
    const far = best[3]! < cy - 12;
    if (far)
      leaders += `<path class="leader" data-setup="${c.setup}" d="M${cx} ${cy - 6}V${best[3]! + 1}"/>`;
    marks += `<g ${who(t, c.setup)}><line class="stem" x1="${cx}" x2="${cx}" y1="${f.bottom}" y2="${cy}"/><circle cx="${cx}" cy="${cy}" r="5"/><rect class="under" x="${best[0]! - 3}" y="${best[1]}" width="${w + 6}" height="${tall}"/>${words.map((k, i) => `<text class="who halo" x="${best[0]}" y="${best[1]! + 11 + 14 * i}">${esc(k)}</text>`).join("")}</g>`;
  }
  return (
    svg(W, g + leaders + marks + f.names, `Distance against ${what}, ${col.class_label}`) + missing
  );
}
const svg = (W: number, g: string, label: string) =>
  `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="${label}">${g}</svg>`;

/* ---- page ---- */
const seg = (label: string, key: string, opts: [string, string][], on: string, small = false) =>
  `<div class="seg" role="group" aria-label="${label}">${opts.map(([v, s]) => `<button type="button" class="btn${small ? " small" : ""}" data-set="${key}" data-v="${v}" aria-pressed="${v === on}">${s}</button>`).join("")}</div>`;

function waiting(ed: Edition): string {
  const { queued, running } = ed.waiting;
  const bits = [
    queued ? `${queued} run${queued > 1 ? "s" : ""} queued` : "",
    running ? `${running} ${queued ? "" : "run "}running` : "",
  ].filter(Boolean);
  return bits.join(", ");
}

/** `fly`: draw the flights again, because what the plate shows has changed. */
function render(fly = false): void {
  const t = table();
  const was = rowTops();
  const modes = [...new Set(["iterative", "one_shot", ...t.ed.columns.map((c) => c.mode)])];
  if (!modes.includes(st.mode)) st.mode = "iterative";
  const label: Record<string, string> = {
    iterative: "Iterative",
    one_shot: "One-shot",
    sample_efficient: "Sample-efficient",
  };
  const head = `<div class="head"><h1>Compare</h1>${seg(
    "Mode",
    "mode",
    modes.map((m) => [m, label[m] ?? m]),
    st.mode,
  )}${seg(
    "Starting design",
    "start",
    [
      ["blank", "Blank"],
      ["starter", "Starter"],
    ],
    st.start,
  )}<label class="ver">Benchmark <select class="select" id="version">${editions.map((e) => `<option value="${e.id}"${e === t.ed ? " selected" : ""}>${e.label}</option>`).join("")}</select></label></div>`;
  const wait = waiting(t.ed);
  const col = t.cols.find((c) => c.id === st.cls)?.col;
  const hasUsd = t.cols.some((c) => c.col?.cells.some((x) => x.usd != null));
  if (st.x === "usd" && !hasUsd) st.x = "wall_s";
  let charts = "";
  if (col) {
    const measures: [string, string][] = [
      ["wall_s", "Time"],
      ["tokens", "Tokens"],
    ];
    if (hasUsd) measures.push(["usd", "Cost"]);
    charts =
      (st.mode === "one_shot"
        ? ""
        : `<section class="chart" data-chart="improve"><header><h2>${col.class_label}: improvement by test flights</h2></header><div></div></section>`) +
      `<section class="chart" data-chart="cost"><header><h2>${col.class_label}: distance against</h2>${seg("Measure", "x", measures, st.x, true)}</header><div></div></section>`;
  }
  const body = t.ed.columns.length
    ? `${board(t)}${list(t)}${wait ? `<p class="waiting">${wait}</p>` : ""}<div class="charts">${charts}</div>`
    : `<p class="waiting">No scored runs in benchmark ${t.ed.label} yet.${wait ? ` ${wait}.` : ""}</p>`;
  page.innerHTML = head + body;
  for (const el of page.querySelectorAll<HTMLElement>("[data-chart]")) {
    const W = Math.round(el.clientWidth);
    el.lastElementChild!.innerHTML =
      el.dataset.chart === "improve" ? improvement(t, col!, W) : costChart(t, col!, W);
  }
  strips(t, undefined, fly);
  slide(was);
  mark();
  void load(t);
}
const rowTops = () =>
  new Map(
    [...page.querySelectorAll<HTMLElement>("tr.row, .item[data-setup]")]
      .filter((e) => e.offsetParent)
      .map((e) => [e.dataset.setup!, e.getBoundingClientRect().top]),
  );
/** Rows glide from where they were, so a new order can be followed. */
function slide(was: Map<string, number>): void {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  for (const e of page.querySelectorAll<HTMLElement>("tr.row, .item[data-setup]")) {
    const from = was.get(e.dataset.setup!);
    if (from == null || !e.offsetParent) continue;
    const dy = from - e.getBoundingClientRect().top;
    if (Math.abs(dy) > 1)
      e.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], {
        duration: 380,
        easing: "cubic-bezier(0.16, 1, 0.3, 1)",
      });
  }
}
async function load(t: Table): Promise<void> {
  const real = st.data === "real";
  const mine = editions;
  const shown = t.rows.flatMap((id) => t.cell(id, st.cls) ?? []);
  const flown = shown.flatMap((c) => c.runs).filter((r) => r.flight_budget && !paths.has(r.run_id));
  const inRows = [...st.open].flatMap((id) => t.cols.flatMap((c) => t.cell(id, c.id)?.runs ?? []));
  const best = shown.map((c) => c.runs[0]!).filter((r) => r.valid);
  const draw = [...new Set([...inRows, ...best])].filter((r) => !gliders.has(r.run_id));
  if (!flown.length && !draw.length) return;
  await Promise.all([
    ...flown.map(async (r) =>
      paths.set(r.run_id, await (real ? realPaths(r.run_id) : madeUpPaths(r))),
    ),
    ...draw.map(async (r) =>
      gliders.set(r.run_id, await (real ? realGlider : madeUpGlider)(r.run_id)),
    ),
  ]);
  if (mine === editions) render(flown.length > 0);
}
function mark(): void {
  for (const el of page.querySelectorAll("[data-setup]"))
    el.classList.toggle("on", (el as HTMLElement).dataset.setup === st.hot);
  for (const el of page.querySelectorAll(".chart"))
    el.classList.toggle("hot", !!st.hot && !!el.querySelector(`[data-setup="${st.hot}"]`));
}
const setupAt = (e: Event) =>
  (e.target as Element).closest<HTMLElement>("[data-setup]")?.dataset.setup ?? null;
for (const ev of ["pointerover", "focusin", "click"])
  document.addEventListener(ev, (e) => {
    const s = setupAt(e);
    if (s !== st.hot) {
      st.hot = s;
      mark();
    }
  });

page.addEventListener("click", (e) => {
  const b = (e.target as Element).closest<HTMLElement>("[data-set],[data-cls],[data-open]");
  if (!b) return;
  const { set, v, cls, open } = b.dataset;
  if (set) (st as unknown as Record<string, string>)[set] = v!;
  if (cls) st.cls = cls;
  if (open && !st.open.delete(open)) st.open.add(open);
  const key = set
    ? `[data-set="${set}"][data-v="${v}"]`
    : cls
      ? `[data-cls="${cls}"]`
      : `[data-open="${open}"]`;
  render(!!cls || set === "mode" || set === "start");
  [...page.querySelectorAll<HTMLElement>(key)]
    .find((x) => x.offsetParent)
    ?.focus({ preventScroll: true });
});
page.addEventListener("change", (e) => {
  st.edition = (e.target as HTMLSelectElement).value;
  render(true);
});
document.getElementById("theme")!.addEventListener("click", () => {
  const d = document.documentElement.dataset;
  if (d.theme === "light") delete d.theme;
  else d.theme = "light";
});
let w = innerWidth;
addEventListener("resize", () => {
  if (innerWidth !== w && editions.length) {
    w = innerWidth;
    render();
  }
});

async function choose(data: Source): Promise<void> {
  st.data = data;
  gliders.clear();
  paths.clear();
  document.getElementById("mock-data")!.innerHTML = seg(
    "Data",
    "data",
    [
      ["real", "Real runs"],
      ["full", "Full grid"],
      ["empty", "Nothing scored"],
    ],
    data,
    true,
  );
  document.getElementById("mock-note")!.textContent = {
    real: "",
    full: "Every number here is made up",
    empty: "Made up",
  }[data];
  editions =
    data === "real" ? await realEditions() : data === "full" ? madeUpEditions() : emptyEditions();
  render();
}
document.getElementById("mock-data")!.addEventListener("click", (e) => {
  const v = (e.target as HTMLElement).closest<HTMLElement>("[data-v]")?.dataset.v;
  if (!v) return;
  st.open.clear();
  void choose(v as Source);
});
void document.fonts.ready.then(() => choose(st.data));
