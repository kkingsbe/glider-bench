// Runs home: the in-flight panel (amber strip, 3D plate, side column), the queue, and the runs table
// whose signature column draws each run's flights and held-out landings on one shared 0-50 m rule.
import { statusHTML, statusMark, LIVE_STATUSES } from "./status.js";
import { costView, esc, fmtDuration, fmtMetres, fmtPercent, fmtMass, fmtMm, fmtUpdated, modelName, modeLabel, startingLabel, toolPreview } from "./format.js";

/** The Cost cell: "$0.412", "≥ $0.31" or a dim "—", with the breakdown or the reason in the title. */
function costCell(c) {
  const v = costView(c);
  return `<span class="${v.known ? "" : "dim"}" title="${esc(v.title)}">${esc(v.text)}</span>`;
}

const SIG_H = 49, SIG_PAD = 22;               // cell padding either side of the plot (regular tier: 14 left, so the Turns sort arrow hanging in the gutter clears the ruler; 8 right)
const SIG_PAD_C = 12, SIG_MIN_C = 224;         // compact tier (wrapper narrower than the regular minimum sum): tighter cell padding, 4.48 px/m plot
const SIG_MIN = 308, SIG_MID = 600, SIG_MAX = 900;            // plot width: 6.16 px/m at the narrowest, 18 px/m at the widest
let SIG_W = SIG_MIN, PX_PER_M = SIG_W / 50;    // 0-50 m spans the whole plot, shared by every row
const GROUND_Y = 45.5, Z_SCALE = 4;           // the ground line is the plot's bottom pixel row but three (a 3 px floor under it); one altitude scale for every row, so the fixture's 9 m flights reach ~82% of the row
const POLL_MS = 3000;
const RETRY_MS = [10000, 30000, 60000];   // a failed paths request is tried again after 10 s, then 30 s, then every 60 s (on the poll that follows)
const SLOT_MAX = 30;
const REF_M = 29.33;
const SCORE_NOTE = "Primary score is the mean landing distance over 20 held-out wind seeds, counting a backwards landing as 0 m.";   // the table footer's sentence, also the first-run plate's caption

const COLUMNS = [
  { key: "pick", label: "" },
  { key: "run", label: "Run", sort: (r) => r.run_id.toLowerCase() },
  { key: "model", label: "Model · mode", sort: (r) => modelName(r.model).toLowerCase() },
  { key: "status", label: "Status", sort: (r) => r.status },
  { key: "flights", label: "Flights", num: true, sort: (r) => r.flights_used },
  { key: "turns", label: "Turns", num: true, sort: (r) => r.turn },
  { key: "sig", label: "Flights and held-out landings, 0–50 m" },
  { key: "score", label: "Primary score", num: true, sort: (r) => r.primary_score_m },
  { key: "median", label: "Median", num: true, sort: (r) => r.median_distance_m },
  { key: "breaks", label: "Breaks", num: true, sort: (r) => r.structural_failure_rate },
  { key: "elapsed", label: "Elapsed", num: true, sort: (r) => r.elapsed_s },
  { key: "cost", label: "Cost", num: true, sort: (r) => (r.cost && r.cost.usd != null && ["complete", "lower_bound"].includes(r.cost.status) ? r.cost.usd : null) },
  { key: "updated", label: "Updated", num: true, sort: (r) => r.updated_at },
];
const COL_WIDTHS = [28, 174, 150, 120, 58, 54, SIG_MIN + SIG_PAD, 92, 64, 60, 67, 86, 74];   // minimum widths, 1357 px (numeric headers hang their sort arrow in the gutter, 12 px clear of the next label); surplus goes to the signature column first
const PIN_MIN = 520;   // a wrapper narrower than this does not pin its first two columns (188 px, see home.css)
const COL_WIDTHS_C = [28, 160, 128, 116, 52, 40, SIG_MIN_C + SIG_PAD_C, 80, 56, 50, 54, 80, 62];   // compact minimums, 1142 px; surplus restores Run/Model, then the plot, then the rest, so 1357 px lands exactly on COL_WIDTHS
const COL = Object.fromEntries(COLUMNS.map((c, i) => [c.key, i]));

/* ---------------- plate fallback (empty plate with the metre rule) ---------------- */

function plateFallbackSVG(note) {
  let labels = "", rule = "";
  for (let m = 0; m <= 32; m++) {
    const x = 40 + m * 26;
    if (m % 5 === 0) labels += `<text x="${x}" y="232" text-anchor="middle">${m}${m === 30 ? " m" : ""}</text>`;
    if (m < 32 && m % 2 === 0) rule += `<rect x="${x}" y="215" width="26" height="5" fill="var(--ink)"/>`;
  }
  return `<svg class="plate-fallback" viewBox="0 0 896 300" preserveAspectRatio="xMinYMid meet" role="img" aria-label="Empty flight plate">
    <g font-family="var(--font-mono)" font-size="10.5" fill="var(--ink-2)">
      <text x="14" y="22" font-family="var(--font-ui)" font-size="12" fill="var(--ink)">Test flights, side view, true scale</text>
      <text x="14" y="38">${esc(note)}</text>
      <path d="M40,214.5H872" stroke="var(--ink)"/>${rule}${labels}
    </g></svg>`;
}

/* ---------------- signature cell ---------------- */

const sx = (m) => Math.max(0, Math.min(SIG_W, m * PX_PER_M));
const sy = (z) => GROUND_Y - z * Z_SCALE;

// the field every plot shares: grid verticals at 10-40 m (under the header numerals), the dashed 29.33 m reference, the ground line.
// All three run the full height of the row, so the rows stack into one field; the reference's dash period (5) divides the 50 px row pitch, so its dashes tile across rows
const px = (x) => (Math.floor(x) + 0.5).toFixed(1);   // the pixel column the metre falls in, so a 1 px line is one crisp column (at most half a pixel from the header numeral)
function fieldSVG(dashedGround) {
  let g = "";
  for (let m = 10; m <= 40; m += 10) g += `M${px(m * PX_PER_M)},0V${SIG_H}`;
  return `<path d="${g}" class="s-grid"/><path d="M${px(REF_M * PX_PER_M)},0V${SIG_H}" class="s-ref"/><path d="M0,${GROUND_Y}H${SIG_W}" class="s-axis${dashedGround ? " dashed" : ""}"/>`;
}

function pathD(points, mx = (m) => m * PX_PER_M, my = sy) {   // the mappers default to the table plot's scale; the idle panel's plate passes its own
  return points.map((p, i) => `${i ? "L" : "M"}${mx(p[0]).toFixed(1)},${my(p[1]).toFixed(1)}`).join("");
}

// a flight as drawn, in segments [points, broken, tail]: a structural failure draws its flight normally up to the break and the rest from the break on in --break; one that has no usable break index is broken whole
function flightSegs(f) {
  const pts = f.points || [];
  if (pts.length < 2) return [];
  const bi = f.structural_failure && f.break_index != null ? f.break_index : null;
  if (bi != null && bi > 0) return [[pts.slice(0, bi + 1), false, false], [pts.slice(bi), true, true]];
  return [[pts, !!f.structural_failure, false]];
}

const TICK_H = 16, MARK_H = 10;   // landings rise TICK_H from the ground line; the mean is a line the full height of the row with its triangle hanging from the top edge
const WIDE_PX_M = 8;   // 2 px ticks and a 12 px mean from 8 px/m up; 1.5 px and 10 px below

function sigSVG(r, data, failed) {
  const WIDE = PX_PER_M >= WIDE_PX_M;
  // one clipPath per plot, so the document has no duplicate ids; stable for a run, so unchanged cells still diff equal
  const clip = "sig-clip-" + String(r.run_id).replace(/[^A-Za-z0-9_-]/g, (c) => "_" + c.charCodeAt(0).toString(16) + "_");
  let body = "";
  if (data) {
    const flights = data.flights || [];
    const live = LIVE_STATUSES.has(r.status);
    let paths = "";
    flights.forEach((f, i) => {
      const latest = live && i === flights.length - 1;
      for (const [seg, brk, tail] of flightSegs(f)) paths += `<path d="${pathD(seg)}" class="s-path${latest && !tail ? " latest" : ""}${brk ? " brk" : ""}"/>`;
    });
    let ticks = "";
    const hw = WIDE ? 1 : 0.75;   // half a tick's stroke: edge landings stay whole inside the plot
    for (const s of data.seeds || []) {
      const x = Math.min(SIG_W - hw, Math.max(hw, s.x_land_m * PX_PER_M));
      ticks += `<path d="M${x.toFixed(1)},${GROUND_Y - TICK_H}V${GROUND_Y}" class="s-tick${s.structural_failure ? " brk" : ""}"/>`;
    }
    let mark = "";
    if (data.primary_score_m != null) {
      const mx = sx(data.primary_score_m).toFixed(1), hwm = WIDE ? 6 : 5;   // the mean: a solid line the full height of the row, a triangle (tip down) hanging from the top edge on it
      mark = `<path d="M${mx},0V${SIG_H}" class="s-stem"/><path d="M${mx},${MARK_H}l-${hwm},-${MARK_H}h${hwm * 2}z" class="s-mark"/>`;
    }
    body += `<g clip-path="url(#${clip})">${paths}</g>${ticks}${mark}`;
  }
  const nF = data ? (data.flights || []).length : 0, nS = data ? (data.seeds || []).length : 0;
  const label = data
    ? `${nF} test flight${nF === 1 ? "" : "s"}${nS ? `, ${nS} held-out landing${nS === 1 ? "" : "s"}` : ""}`
    : failed ? "Flight paths did not load" : "Flight paths";
  return `<svg class="sig${WIDE ? " wide" : ""}" width="${SIG_W}" height="${SIG_H}" viewBox="0 0 ${SIG_W} ${SIG_H}" role="img" aria-label="${esc(label)}"><defs><clipPath id="${clip}"><rect x="0" y="0" width="${SIG_W}" height="${SIG_H}"/></clipPath></defs>${fieldSVG()}${body}</svg>`;
}

const firstLine = (s) => (s ? String(s).split("\n").filter(Boolean).pop() : "");

// the header repeats the rule: numerals at the same x as those metres in every plot below
function axisSVG() {
  let g = "";
  for (let m = 0; m <= 50; m += 10) {
    const x = Math.min(SIG_W - 0.5, Math.max(0.5, m * PX_PER_M));
    const anchor = m === 0 ? "start" : m === 50 ? "end" : "middle";
    g += `<path d="M${x.toFixed(1)},0v4" class="a-tick"/><text x="${(m === 0 ? 0 : m * PX_PER_M).toFixed(1)}" y="14" text-anchor="${anchor}" data-m="${m}">${m === 50 ? "50 m" : m}</text>`;
  }
  return `<svg class="sig-axis" width="${SIG_W}" height="15" viewBox="0 0 ${SIG_W} 15" aria-hidden="true">${g}</svg>`;
}

/* ---------------- first-run plate: the empty 0-50 m range a first run will fill ---------------- */

// drawn with the table plot's vocabulary (ground line, 10 m grid verticals, dashed reference, header numerals; the grid starts under the reference label) but in percentages of its own width, so it needs no measuring
function firstPlateSVG() {
  const p = (m) => `${(m * 2).toFixed(2)}%`;
  let rule = "", ticks = "";
  for (let m = 10; m <= 40; m += 10) rule += `<line x1="${p(m)}" x2="${p(m)}" y1="16" y2="80" class="s-grid"/>`;
  for (let m = 0; m <= 50; m += 10) {
    const edge = m === 0 ? " lo" : m === 50 ? " hi" : "";
    ticks += `<line x1="${p(m)}" x2="${p(m)}" y1="0" y2="4" class="a-tick${edge}"/><text x="${p(m)}" y="14" text-anchor="${m === 0 ? "start" : m === 50 ? "end" : "middle"}">${m === 50 ? "50 m" : m}</text>`;
  }
  return `<svg class="sig first-sig" aria-hidden="true" focusable="false">${rule}<line x1="${p(REF_M)}" x2="${p(REF_M)}" y1="0" y2="80" class="s-ref"/><line x1="0" x2="100%" y1="80.5" y2="80.5" class="s-axis"/><g class="sig-axis" transform="translate(0,90)">${ticks}</g></svg>`;
}

/* ---------------- the field so far: every test flight of every run on one plate (the idle panel) ---------------- */

// the best run: the highest primary score; a tie goes to the most recently updated
function bestRun(runs) {
  let best = null;
  for (const r of runs) {
    if (r.primary_score_m == null) continue;
    if (!best || r.primary_score_m > best.primary_score_m || (r.primary_score_m === best.primary_score_m && (r.updated_at || 0) > (best.updated_at || 0))) best = r;
  }
  return best;
}

const FP_PAD = 16, FP_AXIS = 22, FP_GRID_TOP = 20;   // plate: side margins, the ruler band under the ground line, where the grid verticals start (under the labels)
const FP_TICK_H = 18, FP_Z10 = 0.85, FP_LABEL_BASE = 10;   // best run's landings rise 18 px; 10 m of altitude reaches 85% of the height above the ground; label baseline beside the mean's triangle

// Pixel-space SVG sized to the plate's box (the caller measures it), so every 1 px line sits on whole pixels at any width; rebuilt when the box or the data changes.
// snap = {runs, data: Map(runId -> paths)}. Returns {svg, flights} (flights = how many paths are on the plate).
function fieldPlateSVG(W, H, snap) {
  if (W < 40 || H < 40) return { svg: "", flights: 0 };
  const gy = H - FP_AXIS;                                // the ground line's pixel row
  const gyc = gy + 0.5;
  const inner = W - 2 * FP_PAD;
  const xm = (m) => FP_PAD + (m * inner) / 50;
  const zpx = (FP_Z10 * gy) / 10;
  const col = (x) => Math.floor(x) + 0.5;                // the pixel column a 1 px vertical falls in
  const yz = (z) => gyc - z * zpx;
  const best = bestRun(snap.runs);
  const ref = col(xm(REF_M));
  let grid = "", ruler = "";
  for (let m = 10; m <= 40; m += 10) grid += `M${col(xm(m))},${FP_GRID_TOP}V${gy}`;
  for (let m = 0; m <= 50; m += 10) {
    const x = m === 0 ? FP_PAD : m === 50 ? W - FP_PAD : xm(m);
    ruler += `<path d="M${col(x)},${gy}v4" class="a-tick"/><text x="${x.toFixed(1)}" y="${H - 6}" text-anchor="middle" class="fp-n">${m === 50 ? "50 m" : m}</text>`;
  }
  const flightD = (f) => flightSegs(f).map(([seg, brk]) => [pathD(seg, xm, yz), brk]);
  let paths = "", top = "", n = 0;
  for (const r of snap.runs) {
    const data = snap.data.get(r.run_id);
    if (!data) continue;
    for (const f of data.flights || []) {
      const segs = flightD(f);
      if (!segs.length) continue;
      n++;
      for (const [d, brk] of segs) {
        paths += `<path d="${d}" class="s-path${brk ? " brk" : ""}"/>`;
        if (best && r.run_id === best.run_id) top += `<path d="${d}" class="s-path best${brk ? " brk" : ""}"/>`;
      }
    }
  }
  let ticks = "", marks = "", labels = "";
  const bestData = best ? snap.data.get(best.run_id) : null;
  if (bestData) {
    for (const s of bestData.seeds || []) {
      const x = Math.min(W - FP_PAD - 1, Math.max(FP_PAD + 1, xm(s.x_land_m)));
      ticks += `<path d="M${x.toFixed(1)},${gy - FP_TICK_H}V${gy}" class="s-tick${s.structural_failure ? " brk" : ""}"/>`;
    }
  }
  // the other scored runs' means: a short stem and a small triangle hanging from the top edge, no label (one per distinct column)
  const taken = new Set(best ? [col(xm(best.primary_score_m))] : []);
  const others = [];
  for (const r of snap.runs) {
    if (r.primary_score_m == null || r === best) continue;
    const x = col(xm(r.primary_score_m));
    if (taken.has(x)) continue;
    taken.add(x);
    others.push(x);
    marks += `<path d="M${x},0V16" class="fp-stem"/><path d="M${x},6l-3,-6h6z" class="fp-tri"/>`;
  }
  // the best run's mean: a solid line the full height of the plate, its triangle hanging from the top edge, the score beside the triangle
  const bx = best ? col(xm(best.primary_score_m)) : null;
  if (best) marks += `<path d="M${bx},0V${gy}" class="s-stem"/><path d="M${bx},10l-6,-10h12z" class="s-mark"/>`;
  // labels at the top: the score beside its triangle, the reference beside its dashed line; each goes to the side with room, and the two never meet
  const CW = 7.3, UW = 6.3;                              // mono and UI 12 px advance, rounded up
  const refText = `classic_balsa ${REF_M.toFixed(2)} m`;
  const bestText = best ? `${fmtMetres(best.primary_score_m)} m` : "";
  const wr = refText.length * UW, wb = (bestText.length - 2) * CW + 2 * UW;   // the unit and its space are set in the UI face
  const obstacles = [ref, ...(best ? [bx] : []), ...others];
  // each label tries (side, row) slots, the cheapest valid pair wins: same row beats a second row, the right of its line beats the left; a slot is valid if it stays on the plate and no line or marker runs through it
  const slot = (side, row, x, w, gap) => ({ side, row, a: side === "r" ? x + gap : x - gap - w, w });
  const ok = (t, own) => t.a >= 3 && t.a + t.w <= W - 3 && obstacles.every((o) => o === own || o < t.a - 2 || o > t.a + t.w + 2);
  const slots = (x, w, gap, own) => [["r", 0], ["l", 0], ["r", 1], ["l", 1]].map(([sd, rw]) => slot(sd, rw, x, w, gap)).filter((t) => ok(t, own));
  const rs = slots(ref, wr, 6, ref), bs = best ? slots(bx, wb, 9, bx) : [null];
  let pick = null, cost = Infinity;
  for (const r of rs) for (const b of bs) {
    if (b && b.row === r.row && b.a < r.a + r.w + 8 && r.a < b.a + b.w + 8) continue;   // two labels on one row keep 8 px apart
    const c = (b ? b.row * 4 + (b.side === "l") : 0) + r.row * 4 + (r.side === "l");
    if (c < cost) { cost = c; pick = { b, r }; }
  }
  if (!pick) pick = { b: best ? slot("l", 1, bx, wb, 9) : null, r: slot("r", 0, ref, wr, 6) };   // nothing fits (a very narrow plate): still drawn, never silently dropped
  const lab = (t, cls, text) => `<text x="${(t.side === "r" ? t.a : t.a + t.w).toFixed(1)}" y="${FP_LABEL_BASE + t.row * 14}" text-anchor="${t.side === "r" ? "start" : "end"}" class="${cls}">${text}</text>`;
  if (pick.b) labels += lab(pick.b, "fp-best", `${esc(fmtMetres(best.primary_score_m))}<tspan class="fp-u"> m</tspan>`);
  labels += lab(pick.r, "fp-ref", esc(refText));
  if (pick.r.row || (pick.b && pick.b.row)) grid = grid.replace(new RegExp(`,${FP_GRID_TOP}V`, "g"), `,${FP_GRID_TOP + 12}V`);   // a label on a second row: the grid starts below it
  const nRuns = snap.runs.length;
  const nFail = snap.failed ? snap.failed.size : 0;   // runs whose paths did not load: said plainly, never counted as runs without flights
  const lead = !nFail ? `All test flights from ${nRuns} run${nRuns === 1 ? "" : "s"}.` : snap.data.size === 0 ? "Flight paths could not be loaded." : `Test flights from ${nRuns - nFail} of ${nRuns} runs.`;
  const aria = `${lead} ${best ? `Best primary score ${fmtMetres(best.primary_score_m)} m, ${best.run_id}.` : "No run has been scored yet."} Reference ${refText}.`;
  const svg = `<svg class="sig fld-sig wide" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(aria)}"><g aria-hidden="true"><path d="${grid}" class="s-grid"/><path d="M${ref},0V${gy}" class="s-ref"/><path d="M0,${gyc}H${W}" class="s-axis"/>${ruler}${paths}${top}${ticks}${marks}${labels}</g></svg>`;
  return { svg, flights: n };
}

/* ---------------- page ---------------- */

export function mount(el, params, ctx) {
  const { api } = ctx;
  const S = {
    runs: null, queue: { active: null, queued: [] }, error: null,
    selected: new Set(), sort: null, filter: "",
    cache: new Map(),         // runId -> {key, data}
    visible: new Set(), pending: new Set(), fetching: new Set(), inflight: 0,
    rows: new Map(),          // runId -> {tr, cells, html}
    fresh: new Set(),
    live: null, snap: null, fw: { w: 0, h: 0 },   // snap: what the idle plate draws from; fw: the plate's measured box
    stopArmed: false, stopping: false,
    delArmed: false, deleting: false, delTimer: null,
  };
  let disposed = false;
  let pollTimer = null, tickTimer = null, panelKind = null;

  el.innerHTML = `
    <div class="home">
      <h1 class="vh">Runs</h1>
      <div class="home-error" id="home-error" role="alert" hidden></div>
      <div id="panel"></div>
      <section id="runs-section" class="runs-section" aria-labelledby="runs-heading" hidden>
        <div class="tool">
          <h2 id="runs-heading">All runs <span class="dim" id="run-count"></span></h2>
          <input id="filter" class="input" type="search" placeholder="Filter runs" aria-label="Filter runs" autocomplete="off">
          <button id="compare" class="btn" type="button" title="Compare the ticked runs, or every scored run when none is ticked">Compare</button>
          <span id="del-box" class="del-box"></span>
          <div class="lg" role="group" aria-label="Legend">
            <span><svg width="14" height="10" aria-hidden="true"><path d="M1,8C5,1 9,1 13,8" fill="none" stroke="var(--ink)" stroke-opacity=".4"/><path d="M1,8C4,3 9,2 13,8" fill="none" stroke="var(--ink)" stroke-opacity=".4"/></svg>test-flight paths</span>
            <span><svg width="8" height="12" aria-hidden="true"><path d="M4,0v12" stroke="var(--ink)" stroke-width="2"/></svg>held-out seed landing</span>
            <span><svg width="8" height="12" aria-hidden="true"><path d="M4,0v12" stroke="var(--break)" stroke-width="2"/></svg>break</span>
            <span><svg width="12" height="14" aria-hidden="true"><path d="M6,0V14" stroke="var(--ink)"/><path d="M6,9L0,0h12z" fill="var(--ink)"/></svg>primary score (mean of 20)</span>
            <span><svg width="8" height="10" aria-hidden="true"><path d="M4,0v10" stroke="var(--ink-3)" stroke-dasharray="2 2"/></svg>classic_balsa 29.33 m</span>
          </div>
        </div>
        <div class="table-area"><div class="table-wrap">
          <table class="data runs-table" aria-labelledby="runs-heading">
            <colgroup>${COL_WIDTHS.map((w) => `<col style="width:${w}px">`).join("")}</colgroup>
            <thead><tr></tr></thead>
            <tbody></tbody>
          </table>
          <p id="no-match" class="empty-note" hidden>No runs match this filter.</p>
        </div></div>
        <div class="foot"><span>${SCORE_NOTE}</span><span class="keyline"><span class="sep">Statuses: </span>${[["queued", "Queued"], ["starting", "Starting"], ["running", "Running"], ["completed", "Completed"], ["failed", "Failed"], ["stopped", "Stopped"], ["interrupted", "Interrupted"]].map(([k, w], i, a) => `<span class="sk-u"><span class="sk">${statusMark(k)}${w}</span>${i < a.length - 1 ? '<span class="sep"> · </span>' : ""}</span>`).join("")}</span></div>
      </section>
    </div>`;

  const $ = (sel) => el.querySelector(sel);
  const panel = $("#panel"), section = $("#runs-section"), tbody = $("tbody"), headRow = $("thead tr");
  const errBox = $("#home-error");

  /* ---- table head ---- */
  headRow.innerHTML = COLUMNS.map((c) => {
    if (c.key === "pick") return `<th scope="col"><label class="hit"><input type="checkbox" id="pick-all" aria-label="Select all shown runs"></label></th>`;
    const cls = c.num ? ' class="n"' : "";
    if (c.key === "sig") return `<th scope="col" class="sig-h"><span>${esc(c.label)}</span>${axisSVG()}</th>`;
    if (!c.sort) return `<th scope="col"${cls}>${esc(c.label)}</th>`;
    return `<th scope="col"${cls} data-col="${c.key}" aria-sort="none"><button type="button">${esc(c.label)}<svg class="sort-ind" width="8" height="9" viewBox="0 0 8 9" aria-hidden="true"><path d="M4,0v7M1,4.5l3,3.5l3,-3.5" fill="none" stroke="currentColor" stroke-width="1.3"/></svg></button></th>`;
  }).join("");
  const ths = [...headRow.children];

  /* ---- column widths: the signature column takes the spare width, up to a 12 px/m plot ---- */
  const cols = [...el.querySelectorAll("colgroup col")];
  const MIN_SUM = COL_WIDTHS.reduce((a, b) => a + b, 0);
  const wrap = $(".table-wrap");
  const table = $("table.runs-table");
  function fitCols(repaint) {
    const avail = Math.floor(wrap.clientWidth);
    if (!avail) return;   // section still hidden
    const compact = avail < MIN_SUM;   // below the regular minimum the tight tier applies at every width (the stacked layout too); under its 1142 px the wrapper scrolls
    table.classList.toggle("tight", compact);
    const pad = compact ? SIG_PAD_C : SIG_PAD;
    const w = (compact ? COL_WIDTHS_C : COL_WIDTHS).slice();
    if (compact) {
      let extra = avail - w.reduce((a, b) => a + b, 0);
      const give = (i, to) => { const d = Math.max(0, Math.min(extra, to - w[i])); w[i] += d; extra -= d; };
      give(COL.run, COL_WIDTHS[COL.run]); give(COL.model, COL_WIDTHS[COL.model]);
      give(COL.sig, SIG_MIN + pad);
      for (let i = 0; i < w.length; i++) if (i !== COL.sig) give(i, COL_WIDTHS[i]);
      if (extra > 0) w[COL.sig] += extra;   // a few px left between the two tiers
    } else {
      let extra = Math.max(0, avail - MIN_SUM);
      const first = Math.min(extra, 64);   // the first 64 px keep run ids and model names whole
      w[COL.run] += Math.round(first * 36 / 64);
      w[COL.model] += first - Math.round(first * 36 / 64);
      extra -= first;
      const toSig1 = Math.min(extra, SIG_MID - SIG_MIN);   // the plot grows to its first stop (as before)
      w[COL.sig] += toSig1;
      extra -= toSig1;
      const numCols = [COL.flights, COL.turns, COL.score, COL.median, COL.breaks, COL.elapsed, COL.cost, COL.updated];
      const toNum = Math.min(14, Math.floor(extra / numCols.length));   // then the numeric columns each take up to 14 px (the same for all)
      numCols.forEach((i) => { w[i] += toNum; });
      extra -= toNum * numCols.length;
      const toSig2 = Math.min(extra, SIG_MAX - SIG_MID);   // then all of the rest goes to the plot, up to its cap, before Run/Model/Status
      w[COL.sig] += toSig2;
      extra -= toSig2;
      const run = Math.floor(extra * 0.45), model = Math.floor(extra * 0.35), status = Math.floor(extra * 0.2);
      w[COL.run] += run + (extra - run - model - status);   // rounding remainder goes to Run
      w[COL.model] += model;
      w[COL.status] += status;
    }
    cols.forEach((c, i) => { const px = w[i] + "px"; if (c.style.width !== px) c.style.width = px; });
    paintMore();
    const plot = w[COL.sig] - pad;
    if (plot === SIG_W) return;
    SIG_W = plot;
    PX_PER_M = SIG_W / 50;
    ths[COL.sig].querySelector("svg").outerHTML = axisSVG();
    if (repaint) renderTable();
  }
  const area = wrap.parentElement;   // the fade is an overlay on this wrapper, so the wrap's own scrollbar stays clear
  const paintMore = () => {
    area.style.setProperty("--sbh", `${wrap.offsetHeight - wrap.clientHeight}px`);
    const over = wrap.scrollWidth - wrap.clientWidth > 1;
    area.classList.toggle("more", over && wrap.scrollLeft + wrap.clientWidth < wrap.scrollWidth - 1);
    area.classList.toggle("pin", over && wrap.clientWidth >= PIN_MIN);   // the checkbox and Run columns stay at the left edge while the rest scrolls (not in a view too narrow to spare them)
    area.classList.toggle("away", over && wrap.scrollLeft > 0);   // scrolled off its start: the pinned edge gets its rule
    const sc = ths[COL.score], plot = ths[COL.sig];   // the plot is never pinned, so its box gives the score's natural place (the score's own offsets follow its sticky position)
    const stuck = over && wrap.clientWidth >= PIN_MIN && plot.offsetLeft + plot.offsetWidth + sc.offsetWidth > wrap.scrollLeft + wrap.clientWidth + 1;   // the Primary score column is pinned to the right edge while its natural place is still off to the right
    area.classList.toggle("stuck", stuck);
    if (stuck) area.style.setProperty("--scw", `${sc.offsetWidth}px`); else area.style.removeProperty("--scw");
  };
  wrap.addEventListener("scroll", paintMore, { passive: true });
  wrap.addEventListener("focusin", (e) => {   // keyboard focus lands fully in view: clear of the right fade and of the pinned columns (Chrome only scrolls a target that is hidden altogether)
    const t = e.target;
    if (!(t instanceof Element) || !t.matches(":focus-visible") || wrap.scrollWidth - wrap.clientWidth <= 1) return;
    const cell = t.closest("th, td");
    if (area.classList.contains("pin") && cell && cell.cellIndex < 2) return;   // the pinned pair is always in view
    const stuck = area.classList.contains("stuck");
    if (stuck && cell && cell.cellIndex === COL.score) return;   // so is the score column while it is pinned to the right edge
    const wr = wrap.getBoundingClientRect(), r = t.getBoundingClientRect();
    const left = area.classList.contains("pin") ? ths[COL.run].getBoundingClientRect().right : wr.left;
    const under = stuck && cell && cell.cellIndex < COL.score ? ths[COL.score].offsetWidth : 0;   // left of the pinned score: clear of it (a control right of the score scrolls it back to its place)
    const right = wr.right - wrap.offsetWidth + wrap.clientWidth - under - 36;   // the fade is 36px; the scrollbar (if any) is not part of the view
    if (r.right + 2 > right) wrap.scrollLeft += Math.ceil(r.right + 2 - right);
    else if (r.left - 2 < left) wrap.scrollLeft -= Math.ceil(left - (r.left - 2));
  });
  const ro = new ResizeObserver(() => { if (!disposed) { fitCols(true); paintMore(); } });
  ro.observe(wrap);
  function paintSortHeads() {
    ths.forEach((th) => {
      const key = th.dataset.col;
      if (!key) return;
      const on = S.sort && S.sort.key === key;
      th.setAttribute("aria-sort", on ? (S.sort.dir === 1 ? "ascending" : "descending") : "none");
      th.classList.toggle("sorted", !!on);
      th.querySelector(".sort-ind").style.transform = on && S.sort.dir === 1 ? "scaleY(-1)" : "";
    });
  }
  headRow.addEventListener("click", (e) => {
    const th = e.target.closest("th[data-col]");
    if (!th) return;
    const key = th.dataset.col;
    const col = COLUMNS.find((c) => c.key === key);
    const first = col.num ? -1 : 1;   // numbers start best-first; third click restores the server order
    if (!S.sort || S.sort.key !== key) S.sort = { key, dir: first };
    else if (S.sort.dir === first) S.sort = { key, dir: -first };
    else S.sort = null;
    paintSortHeads();
    renderTable();
  });
  paintSortHeads();

  $("#filter").addEventListener("input", (e) => { S.filter = e.target.value.trim().toLowerCase(); renderTable(); });
  $("#pick-all").addEventListener("change", (e) => {
    for (const r of shownRuns()) e.target.checked ? S.selected.add(r.run_id) : S.selected.delete(r.run_id);
    paintSelection();
  });
  tbody.addEventListener("change", (e) => {
    const cb = e.target.closest("input[type=checkbox]");
    if (!cb) return;
    const id = cb.closest("tr").dataset.id;
    cb.checked ? S.selected.add(id) : S.selected.delete(id);
    paintSelection();
  });

  /* ---- compare the ticked runs (every scored run when none is ticked) ---- */
  $("#compare").addEventListener("click", () => {
    const ids = [...S.selected];
    ctx.navigate(ids.length ? `#/compare?runs=${ids.map(encodeURIComponent).join(",")}` : "#/compare");
  });

  /* ---- delete the selected runs ---- */
  // Only rows that are shown and selected count, and of those only runs that can go (finished or interrupted);
  // live and queued rows are left alone. Two steps: Delete N, then the question.
  const deletable = () => shownRuns().filter((r) => S.selected.has(r.run_id) && r.can_delete).map((r) => r.run_id);
  function disarmDelete() { S.delArmed = false; clearTimeout(S.delTimer); }
  let delSig = "";
  function paintDelete() {
    const box = $("#del-box");
    const ids = deletable();
    const nSel = shownRuns().filter((r) => S.selected.has(r.run_id)).length;
    if (!ids.length && S.delArmed) disarmDelete();
    const sig = [nSel, ids.length, S.delArmed, S.deleting].join("|");
    if (sig === delSig) return;
    delSig = sig;
    if (!nSel) { box.replaceChildren(); return; }
    const n = ids.length, what = `${n} run${n === 1 ? "" : "s"}`;
    if (S.delArmed) {
      box.innerHTML = `<span class="del-q">Delete ${what}?</span>` +
        `<button type="button" class="btn danger solid" data-del-go ${S.deleting ? "disabled" : ""}>${S.deleting ? "Deleting…" : `Delete ${what}`}</button>` +
        `<button type="button" class="btn" data-del-cancel ${S.deleting ? "disabled" : ""}>Cancel</button>`;
      if (!S.deleting) box.querySelector("[data-del-go]").focus();
      return;
    }
    const skip = nSel - n;
    const title = !n ? "None of the selected runs can be deleted: stop a live run first, and take a queued run off the queue with Remove."
      : skip ? `${skip} selected run${skip === 1 ? " is" : "s are"} live or queued and will be left alone.` : "Move the selected runs to the trash";
    box.innerHTML = `<button type="button" class="btn danger" data-del ${n ? "" : "disabled"} title="${esc(title)}">Delete ${n}</button>`;
  }
  $("#del-box").addEventListener("click", async (e) => {
    if (e.target.closest("[data-del]")) {
      S.delArmed = true;
      clearTimeout(S.delTimer);
      S.delTimer = setTimeout(() => { if (!S.deleting) { disarmDelete(); paintDelete(); } }, 6000);
      paintDelete();
    } else if (e.target.closest("[data-del-cancel]")) {
      disarmDelete();
      paintDelete();
      $("#del-box [data-del]")?.focus();
    } else if (e.target.closest("[data-del-go]")) {
      const ids = deletable();
      clearTimeout(S.delTimer);
      S.deleting = true;
      paintDelete();
      try {
        const gone = await ctx.deleteRuns(ids);
        for (const id of gone) S.selected.delete(id);
      } catch (err) {
        ctx.toast?.(err.message);
      }
      if (disposed) return;
      S.deleting = false;
      disarmDelete();
      poll();
    }
  });
  tbody.addEventListener("click", (e) => {
    if (e.target.closest("input, a, button, label")) return;
    const tr = e.target.closest("tr");
    if (tr) ctx.navigate(`#/run/${encodeURIComponent(tr.dataset.id)}`);
  });

  /* ---- data ---- */
  async function poll() {
    clearTimeout(pollTimer);
    try {
      const d = await api.runs();
      if (disposed) return;
      S.runs = d.runs || [];
      S.queue = d.queue || { active: null, queued: [] };
      S.error = null;
    } catch (e) {
      if (disposed) return;
      S.error = e.message;
    }
    renderAll();
    if (!disposed) pollTimer = setTimeout(poll, POLL_MS);
  }

  const runById = (id) => (S.runs || []).find((r) => r.run_id === id);

  function renderAll() {
    if (errBox.hidden !== !S.error) errBox.hidden = !S.error;
    if (S.error) setText(errBox,  `${S.error} Retrying every few seconds; what is shown may be out of date.`);
    renderPanel();
    renderTable();
  }

  /* ---- panel: live / idle / first / loading ---- */
  function setPanel(kind, html) {
    const same = panelKind === kind;
    panelKind = kind;
    if (same && panel.dataset.html === html) return;
    panel.dataset.html = html;
    const st = focusState(panel);
    panel.innerHTML = html;
    restoreFocus(panel, st);
  }

  /* ---- focus survives a re-render: remember what had focus inside a host, put it back on the equivalent control ---- */
  function focusState(host) {
    const a = document.activeElement;
    if (a && a !== host && host.contains(a)) {
      if (a.dataset.remove) return { rm: a.dataset.remove, idx: [...host.querySelectorAll("[data-remove]")].indexOf(a) };
      if (a.dataset.act) return { act: a.dataset.act };
      if (a.hasAttribute("data-new")) return { nw: true };
      return { other: true };
    }
    const p = S.rmPending;   // a Remove button that was disabled by its own click may already have dropped focus
    if (p && p.host === host && Date.now() - p.t < 10000 && (!a || a === document.body)) { S.rmPending = null; return { rm: p.id, idx: p.idx }; }
    return null;
  }
  function restoreFocus(host, st) {
    if (!st) return;
    const one = (sel) => host.querySelector(sel);
    const removes = [...host.querySelectorAll("[data-remove]")];
    let t = null;
    if (st.rm) t = removes.find((b) => b.dataset.remove === st.rm) || removes[Math.min(Math.max(st.idx, 0), removes.length - 1)] || null;
    else if (st.act) t = one(`[data-act="${st.act}"]`) || (st.act === "stop" ? one('[data-act="keep"]') : st.act === "keep" ? one('[data-act="stop"]') : null);   // arming moves focus to the safe choice, not to the destructive one
    else if (st.nw) t = one("[data-new]");
    if (!t) t = one('[data-act="stop"]') || one(".acts a") || one("[data-new]") || one(".q h2") || one("h2");
    if (!t) return;
    if (!t.matches("button, a, input")) t.setAttribute("tabindex", "-1");
    t.focus({ preventScroll: true });
  }
  const setHTML = (el, html) => { if (el._h !== html) { el._h = html; el.innerHTML = html; } };   // write only what changed: selection, hover and screen-reader reading are not interrupted
  const setText = (el, text) => { if (el.textContent !== text) el.textContent = text; };

  function renderPanel() {
    if (S.runs === null) {
      teardownLive();
      setPanel("loading", S.error ? "" : `<div class="compact"><span class="dim">Loading runs…</span></div>`);
      return;
    }
    if (S.runs.length === 0) {
      teardownLive();
      setPanel("first", `<div class="compact first">
        <div class="first-text"><h2>No runs yet</h2>
        <p class="dim">A run gives a model a flight budget to design and test a glider turn by turn, then scores it on 20 held-out wind seeds.</p>
        <button class="btn primary" type="button" data-new>New run</button></div>
        <div class="first-fig"><div class="first-plate"><span class="first-ref">classic_balsa 29.33 m</span>${firstPlateSVG()}</div>
        <p class="first-cap">${SCORE_NOTE}</p></div></div>`);
      return;
    }
    const activeId = S.queue.active;
    if (activeId && runById(activeId)) {
      if (!S.live || S.live.id !== activeId) startLive(activeId);
      updateLive();
      return;
    }
    teardownLive();
    const queued = S.queue.queued.map(runById).filter(Boolean);
    // the plate draws from a snapshot of the runs and their fetched paths, taken while no fetch is pending or in flight: a table still loading its rows does not redraw the plate on every arrival
    if (!S.snap || (S.pending.size === 0 && S.inflight === 0)) {
      const data = new Map();
      for (const r of S.runs) { const d = S.cache.get(r.run_id)?.data; if (d) data.set(r.run_id, d); }
      const failed = new Set();
      for (const r of S.runs) { const c = S.cache.get(r.run_id); if (c && c.failed && r.status !== "queued") failed.add(r.run_id); }
      S.snap = { runs: S.runs, data, failed };
    }
    for (const r of S.runs) ensureSig(r);   // the plate is every run's flights: fetch the paths of rows below the fold too (same endpoint, cache and 3-at-a-time pump as the table; once per sigKey)
    const plate = fieldPlateSVG(S.fw.w, S.fw.h, S.snap);
    const best = bestRun(S.runs);
    const nFail = S.snap.failed.size;
    const nRuns = S.runs.length, nScored = S.runs.filter((r) => r.primary_score_m != null).length;
    let standing;
    if (best) {
      const diff = REF_M - best.primary_score_m, who = best.model ? modelName(best.model) : "Auto-detect";
      const gap = Math.abs(diff) < 0.005 ? `Level with classic_balsa (<span class="mono">${fmtMetres(REF_M)}</span> m)` : `<span class="mono">${fmtMetres(Math.abs(diff))}</span> m ${diff > 0 ? "short of" : "past"} classic_balsa (<span class="mono">${fmtMetres(REF_M)}</span> m)`;
      standing = `<b class="fld-num" role="group" aria-labelledby="fld-best-l">${fmtMetres(best.primary_score_m)}<span class="u"> m</span></b>
        <p class="fld-who"><a class="mono rid" href="#/run/${encodeURIComponent(best.run_id)}" title="${esc(best.run_id)}">${esc(best.run_id)}</a><span class="dim"> · </span><span class="fld-m" title="${esc(best.model || "Auto-detect the loaded model")}">${esc(who)}</span></p>
        <p class="fld-gap">${gap}</p>`;
    } else standing = `<b class="fld-num none" role="group" aria-labelledby="fld-best-l"><span class="dim">—</span></b><p class="fld-gap">No run has been scored yet.</p>`;
    const say = queued.length
      ? `<div class="fld-say"><h2>Next run starts within a second or two</h2><p class="dim">Nothing is running right now. Runs go one at a time.</p></div>`
      : `<div class="fld-say"><h2>Nothing running</h2><p class="dim">Queue a run, or a batch of models, to watch its flights land here.</p></div><button class="btn" type="button" data-new>New run</button>`;
    setPanel("idle", `<section class="fld idle${queued.length ? " q-on" : ""}" aria-label="Field so far">
      <div class="fld-plate">${plate.svg}</div>
      <div class="fld-side">
        <small id="fld-best-l">Best primary score</small>
        ${standing}
        <div class="nums fld-facts"><div><small>Runs scored</small><b>${nScored}<span> of ${nRuns}</span></b></div><div><small>Test flights on the plate</small><b>${plate.flights}${nFail ? `<span class="miss"> · paths for ${nFail} run${nFail === 1 ? "" : "s"} did not load</span>` : ""}</b></div></div>
        <div class="fld-act${queued.length ? " has-q" : ""}">${say}${queued.length ? `<div class="q-slot fld-q">${queueHTML(queued)}</div>` : ""}</div>
      </div></section>`);
    panel.querySelectorAll(".fld-q").forEach((qs) => {   // the list is as tall as its heading plus three whole rows: up to three queued runs show in full, more scroll under the fade
      const li = qs.querySelector("li"), ul = qs.querySelector("ul");
      if (li && ul) { const mh = `${Math.round((ul.getBoundingClientRect().top - qs.getBoundingClientRect().top + 3 * li.getBoundingClientRect().height) * 10) / 10}px`; if (qs.style.maxHeight !== mh) qs.style.maxHeight = mh; }
      paintQueueCue(qs);
    });
    const pl = panel.querySelector(".fld-plate");   // the plate is sized to its box: measure it, and draw again at that size (once; an unchanged size draws nothing new)
    if (pl && (pl.clientWidth !== S.fw.w || pl.clientHeight !== S.fw.h)) { S.fw = { w: pl.clientWidth, h: pl.clientHeight }; renderPanel(); }
  }

  // the plate is drawn at the size of its box: a width change (or the breakpoint tiers) draws it again; the queue under the standing fades while it scrolls
  const panelRO = new ResizeObserver(() => { if (!disposed && panelKind === "idle") renderPanel(); });
  panelRO.observe(panel);
  panel.addEventListener("scroll", (e) => { if (e.target.classList?.contains("fld-q")) paintQueueCue(e.target); }, true);

  panel.addEventListener("click", async (e) => {
    const t = e.target.closest("button");
    if (!t) return;
    if (t.hasAttribute("data-new")) window.dispatchEvent(new Event("mc:new-run"));
    else if (t.dataset.remove) {
      const host = t.closest(".q-slot") || panel;
      S.rmPending = { host, id: t.dataset.remove, idx: [...host.querySelectorAll("[data-remove]")].indexOf(t), t: Date.now() };
      t.disabled = true;
      try { await api.stopRun(t.dataset.remove); } catch (err) { ctx.toast?.(err.message); }
      poll();
    } else if (t.dataset.act === "stop") {
      S.stopArmed = true; paintActions();
      setTimeout(() => { if (S.stopArmed) { S.stopArmed = false; paintActions(); } }, 6000);
    } else if (t.dataset.act === "keep") { S.stopArmed = false; paintActions(); }
    else if (t.dataset.act === "confirm") {
      const id = S.live.id;
      S.stopping = true; S.stopArmed = false; paintActions();
      try { await api.stopRun(id); } catch (err) { S.stopping = false; ctx.toast?.(err.message); paintActions(); return; }
      poll();
    }
  });

  function queueHTML(queued) {
    return `<div class="q"><h2>Up next <span class="dim">· ${queued.length} queued, one run at a time</span></h2>
      <ul>${queued.map((r) => {
        const desc = `${r.model ? modelName(r.model) : "Auto-detect model"} · ${modeLabel(r.mode)} · ${startingLabel(r.starting_design)} · ${r.flight_budget} flight${r.flight_budget === 1 ? "" : "s"}`;
        return `<li><b class="mono" title="${esc(r.run_id)}">${esc(r.run_id)}</b>
        <span class="dim q-desc" title="${esc(desc)}">${esc(desc)}</span>
        <button class="btn small quiet" type="button" data-remove="${esc(r.run_id)}" aria-label="Remove ${esc(r.run_id)} from the queue">Remove</button></li>`;
      }).join("")}</ul></div>`;
  }

  /* ---- live panel ---- */
  function startLive(id) {
    teardownLive();
    S.stopArmed = false; S.stopping = false;
    panelKind = "live";
    panel.dataset.html = "";
    S.refocus = focusState(panel);   // restored once the strip and queue are filled in (updateLive)
    panel.innerHTML = `<section class="live" aria-label="Run in flight">
      <div class="strip on-live">
        <i class="pulse" aria-hidden="true"></i><b>In flight</b>
        <a class="mono rid" href="#/run/${encodeURIComponent(id)}"></a>
        <span class="who"></span>
        <span class="mono activity" aria-live="off"></span>
        <span class="grow"></span>
        <span class="mono elapsed"></span>
        <span class="acts"></span>
      </div>
      <div class="live-body">
        <div class="plate"><div class="plate-host"></div></div>
        <div class="side">
          <div class="nums">
            <div class="hl"><small>Best test flight</small><b class="v-best"></b></div>
            <div class="hl"><small>Latest test flight</small><b class="v-latest"></b></div>
            <div class="pg"><small>Turn</small><b class="v-turn"></b><i class="tmeter" aria-hidden="true" hidden></i></div>
            <div class="pg"><small>Test flights</small><b class="v-flights"></b><div class="slots" aria-hidden="true"></div></div>
          </div>
          <div class="des"><small>Current design</small><span class="mono v-design"></span><span class="v-check"></span></div>
        </div>
        <div class="q-slot"></div>
      </div>
    </section>`;
    const root = panel.querySelector(".live");
    const L = S.live = { id, root, meta: null, design: null, paths: null, plate: null, closeStream: null, q: (s) => root.querySelector(s) };
    L.q(".plate").insertAdjacentHTML("afterbegin", plateFallbackSVG("No test flights yet"));
    paintActions();
    L.closeStream = api.stream(id, 0, {
      meta: (m) => { L.meta = m; if (S.live === L) updateLive(); },
      design: (d) => { L.design = d; updateSide(); L.plate?.update?.({ design: d }); },
      flights: () => refreshLivePaths(),
    });
    mountPlate(L);
  }

  async function mountPlate(L) {
    try {
      const mod = await import("./plate3d.js");
      if (disposed || S.live !== L) return;
      const plate = await mod.createPlate(L.q(".plate-host"), { api, runId: L.id, mode: "home" });
      if (disposed || S.live !== L) { plate?.dispose?.(); return; }
      L.plate = plate;
      L.q(".plate-fallback")?.remove();
      L.q(".plate").classList.add("is-3d");
      plate.update?.({ paths: L.paths || undefined, design: L.design || undefined, flights: L.paths?.flights });
    } catch (e) {
      console.warn("3D plate unavailable", e);
      if (disposed || S.live !== L) return;
      if (!L.q(".plate-note")) L.q(".plate").insertAdjacentHTML("beforeend", `<p class="plate-note">3D view unavailable offline</p>`);
    }
  }

  async function refreshLivePaths() {
    const L = S.live;
    if (!L) return;
    try {
      const p = await api.paths(L.id);
      if (S.live !== L) return;
      L.paths = p;
      updateSide();
      L.plate?.update?.({ paths: p, design: L.design || undefined, flights: p.flights });
    } catch { /* the next flights event retries */ }
  }

  function teardownLive() {
    const L = S.live;
    if (!L) return;
    S.live = null;
    L.closeStream?.();
    try { L.plate?.dispose?.(); } catch (e) { console.error(e); }
  }

  function activityText(m) {
    switch (m.phase) {
      case "thinking": return "Thinking";
      case "responding": return "Responding";
      case "tool_running": return m.active_tool ? `${m.active_tool} ${m.active_tool_args ? toolPreview(m.active_tool, m.active_tool_args) : ""}`.trim() : "Running a tool";
      case "evaluating": return "20-seed eval";
      case "idle": return "Between turns";
      case "loading_model": return "Loading the model";
      default: return m.status === "starting" || m.phase === "starting" ? "Starting" : (m.phase || "");
    }
  }

  const liveMeta = () => S.live && (S.live.meta || runById(S.live.id));
  const elapsedFor = (m) => (m.started_at ? Date.now() / 1000 - m.started_at : m.elapsed_s);

  function updateLive() {
    const L = S.live;
    if (!L) return;
    const m = liveMeta();
    if (!m) return;
    setText(L.q(".rid"), L.id);
    if (L.q(".rid").title !== L.id) L.q(".rid").title = L.id;
    const who = `${m.model ? modelName(m.model) : "Auto-detect model"} · ${modeLabel(m.mode)} · ${startingLabel(m.starting_design)}`;
    setText(L.q(".who"), who);
    if (L.q(".who").title !== who) L.q(".who").title = who;
    const act = L.q(".activity");
    const text = activityText(m);
    if (act.textContent !== text) { act.textContent = text; act.title = text; }
    setText(L.q(".elapsed"), `elapsed ${fmtDuration(elapsedFor(m))}`);
    updateSide();
    const queued = S.queue.queued.map(runById).filter(Boolean);
    const qs = L.q(".q-slot");
    const html = queued.length ? queueHTML(queued) : `<div class="q"><h2>Up next <span class="dim">· queue empty</span></h2></div>`;
    if (qs.dataset.html !== html) { qs.dataset.html = html; const st = focusState(qs); qs.innerHTML = html; restoreFocus(qs, st); }
    if (!qs._cue) {   // a queue longer than the slot scrolls: fade its bottom edge while there is more below
      qs._cue = true;
      qs.addEventListener("scroll", () => paintQueueCue(qs), { passive: true });
      new ResizeObserver(() => paintQueueCue(qs)).observe(qs);
    }
    paintQueueCue(qs);
    if (S.stopping && !LIVE_STATUSES.has(m.status)) S.stopping = false;
    paintActions();
    if (S.refocus) { restoreFocus(L.root, S.refocus); S.refocus = null; }
  }

  function paintQueueCue(qs) {
    const pad = qs.classList.contains("scrolls") ? 8 : 0;   // the 8px the class adds below the list does not count as overflow
    const over = qs.scrollHeight - pad > qs.clientHeight + 1;
    qs.classList.toggle("scrolls", over);
    qs.classList.toggle("more", over && qs.scrollTop + qs.clientHeight < qs.scrollHeight - 1);
  }

  function paintActions() {
    const L = S.live;
    if (!L) return;
    const acts = L.q(".acts");
    let html;
    if (S.stopping) html = `<button class="btn solid" type="button" disabled>Stopping…</button>`;
    else if (S.stopArmed) html = `<button class="btn solid" type="button" data-act="confirm">Stop this run</button><button class="btn" type="button" data-act="keep">Keep running</button>`;
    else html = `<button class="btn solid" type="button" data-act="stop">Stop</button>`;
    html += `<a class="btn" href="#/run/${encodeURIComponent(L.id)}">Open run</a>`;
    if (acts.dataset.html !== html) { acts.dataset.html = html; const st = focusState(acts); acts.innerHTML = html; restoreFocus(acts, st); }
  }

  function updateSide() {
    const L = S.live;
    if (!L) return;
    const m = liveMeta() || {};
    setHTML(L.q(".v-turn"), `${m.turn ?? 0}<span> / ${m.max_turns ?? "—"}</span>`);
    const tm = L.q(".tmeter"), tp = m.max_turns > 0 ? Math.min(100, Math.max(0, (m.turn ?? 0) / m.max_turns * 100)).toFixed(1) : "";   // decorative meter: guarded writes, nothing on an unchanged tick
    if (tm.hidden !== (tp === "")) tm.hidden = tp === "";
    if (tp !== "" && tm.style.getPropertyValue("--p") !== tp) tm.style.setProperty("--p", tp);
    const budget = m.flight_budget ?? 0, used = m.flights_used ?? 0;
    setHTML(L.q(".v-flights"), budget ? `${used}<span> / ${budget}</span>` : `${used}<span> · one-shot</span>`);
    const fl = (L.paths && L.paths.flights) || [];
    const slots = L.q(".slots");
    if (budget && budget <= SLOT_MAX) {
      let h = "";
      for (let i = 0; i < budget; i++) {
        const f = fl.find((x) => x.index === i + 1);
        h += `<u class="${i < used ? (f && f.structural_failure ? "b" : "x") : ""}"></u>`;
      }
      setHTML(slots, h);
    } else setHTML(slots, "");
    const done = fl.filter((f) => f.points && f.points.length);
    const fmt = (f) => `${f.x_land_m.toFixed(1)}<span class="u"> m</span><span class="mt"><i> · </i>#${f.index} ${esc(f.wind)}${f.structural_failure ? " · break" : ""}</span>`;
    if (done.length) {
      const best = done.reduce((a, b) => (b.x_land_m > a.x_land_m ? b : a));
      setHTML(L.q(".v-best"), fmt(best));
      setHTML(L.q(".v-latest"), fmt(done[done.length - 1]));
    } else {
      setHTML(L.q(".v-best"), `<span class="dim">—</span>`);
      setHTML(L.q(".v-latest"), `<span class="dim">—</span>`);
    }
    const d = L.design, dEl = L.q(".v-design"), cEl = L.q(".v-check");
    if (d && d.exists) {
      setText(dEl, `${d.name} · ${fmtMass(d.mass_kg)} · span ${d.span_m != null ? d.span_m.toFixed(2) + " m" : "—"} · CG ${d.cg_m ? fmtMm(d.cg_m[0]) : "—"}`);
      if (dEl.title !== dEl.textContent) dEl.title = dEl.textContent;
      if (dEl.classList.contains("dim")) dEl.classList.remove("dim");
      setText(cEl, d.valid ? "Static check passed" : "Static check failed");
      const cls = `v-check ${d.valid ? "ok" : "bad"}`;
      if (cEl.className !== cls) cEl.className = cls;
      const tip = d.valid ? "" : (d.errors || []).join("\n");
      if (cEl.title !== tip) cEl.title = tip;
    } else {
      setText(dEl, "No design yet");
      if (!dEl.classList.contains("dim")) dEl.classList.add("dim");
      setText(cEl, "");
    }
  }

  /* ---- table ---- */
  const norm = (s) => String(s ?? "").toLowerCase();
  function shownRuns() {
    let rows = (S.runs || []).slice();
    if (S.filter) {
      rows = rows.filter((r) => [r.run_id, r.model, modelName(r.model), r.mode, modeLabel(r.mode), r.status, r.endpoint].some((v) => norm(v).includes(S.filter)));
    }
    if (S.sort) {
      const col = COLUMNS.find((c) => c.key === S.sort.key);
      const dir = S.sort.dir;
      rows = rows.map((r, i) => [r, i]).sort(([a, ai], [b, bi]) => {
        const va = col.sort(a), vb = col.sort(b);
        const na = va == null, nb = vb == null;
        if (na || nb) return na === nb ? ai - bi : na ? 1 : -1;   // missing values last in either direction
        if (va < vb) return -dir;
        if (va > vb) return dir;
        return ai - bi;
      }).map(([r]) => r);
    }
    return rows;
  }

  const sigKey = (r) => `${r.status}|${r.flights_used}|${r.primary_score_m}`;

  // break opportunities after path/identifier separators (added after escaping; the separators never occur inside an entity), so a long path fills the line before it wraps; textContent is unchanged
  const softBreaks = (s) => s.replace(/[\\/.:_=,-]/g, "$&<wbr>");

  function cellHTML(r) {
    const next = S.queue.queued[0] === r.run_id ? " · next" : "";
    const ce = S.cache.get(r.run_id), data = ce?.data;
    const hasScore = r.primary_score_m != null;
    const live = LIVE_STATUSES.has(r.status);
    const queued = r.status === "queued";
    const failedEmpty = r.status === "failed" && !r.flights_used;
    const dash = `<span class="dim">—</span>`;
    const elapsed = live
      ? `<span data-tick="${r.started_at || ""}" data-base="${r.elapsed_s}">${fmtDuration(elapsedFor(r))}</span>`
      : (queued || !r.elapsed_s ? dash : fmtDuration(r.elapsed_s));
    return {
      run: `<a class="mono rid" href="#/run/${encodeURIComponent(r.run_id)}" title="${esc(r.run_id)}">${esc(r.run_id)}</a>`,
      model: `<span class="m2" title="${esc(r.model || "Auto-detect the loaded model")}">${esc(r.model ? modelName(r.model) : "Auto-detect")}<small>v${r.design_version === 2 ? 2 : 1} · ${modeLabel(r.mode)}${r.starting_design === "blank" ? " · blank-slate" : ""}</small></span>`,
      status: statusHTML(r.status, next),
      flights: `${r.flights_used}/${r.flight_budget}`,
      turns: queued ? dash : String(r.turn),
      sig: failedEmpty
        ? `<div class="sig-fail" style="width:${SIG_W}px"><svg class="sig" width="${SIG_W}" height="${SIG_H}" viewBox="0 0 ${SIG_W} ${SIG_H}" aria-hidden="true">${fieldSVG(true)}</svg><span class="err mono" title="${esc(r.error || "")}"><span class="knock">No flights · ${softBreaks(esc(firstLine(r.error) || "failed before the first flight"))}</span></span></div>`
        : queued ? `<div class="sig-empty" role="img" aria-label="Not started" style="width:${SIG_W}px"><svg class="sig" width="${SIG_W}" height="${SIG_H}" viewBox="0 0 ${SIG_W} ${SIG_H}" aria-hidden="true">${fieldSVG(true)}</svg></div>` : sigSVG(r, data, !!(ce && ce.failed)),
      score: hasScore ? fmtMetres(r.primary_score_m) : dash,
      median: hasScore ? fmtMetres(r.median_distance_m) : dash,
      breaks: hasScore ? fmtPercent(r.structural_failure_rate) : dash,
      elapsed,
      cost: queued ? dash : costCell(r.cost),
      updated: fmtUpdated(r.updated_at),
    };
  }

  function makeRow(id) {
    const tr = document.createElement("tr");
    tr.dataset.id = id;
    const cells = COLUMNS.map((c) => {
      const td = document.createElement("td");
      td.dataset.k = c.key;
      td.className = c.key === "score" ? "n sc" : c.num ? "n" : "";
      if (c.key === "pick") td.innerHTML = `<label class="hit"><input type="checkbox" aria-label="Select ${esc(id)}"></label>`;
      tr.appendChild(td);
      return td;
    });
    const rec = { tr, cells, html: {} };
    S.rows.set(id, rec);
    io.observe(tr);
    return rec;
  }

  function renderTable() {
    const all = S.runs || [];
    section.hidden = all.length === 0;
    if (!all.length) return;
    fitCols(false);
    const rows = shownRuns();
    setText($("#run-count"), S.filter ? `· ${rows.length} of ${all.length}` : `· ${all.length}`);
    if ($("#no-match").hidden !== rows.length > 0) $("#no-match").hidden = rows.length > 0;
    const keep = new Set(all.map((r) => r.run_id));
    for (const [id, rec] of S.rows) {
      if (!keep.has(id)) { io.unobserve(rec.tr); rec.tr.remove(); S.rows.delete(id); S.visible.delete(id); S.selected.delete(id); }
    }
    const order = [];
    for (const r of rows) {
      const rec = S.rows.get(r.run_id) || makeRow(r.run_id);
      const h = cellHTML(r);
      COLUMNS.forEach((c, i) => {
        if (c.key === "pick") return;
        if (c.key === "elapsed") {   // a running row's elapsed cell keeps its span between polls: only the text moves
          const live = LIVE_STATUSES.has(r.status), tk = live ? `${r.started_at || ""}|${r.elapsed_s}` : null, sp = rec.cells[i].firstElementChild;
          if (live && rec.tk === tk && sp && sp.hasAttribute("data-tick")) { setText(sp, fmtDuration(elapsedFor(r))); rec.html.elapsed = h.elapsed; return; }
          rec.tk = tk;
        }
        if (rec.html[c.key] !== h[c.key]) { rec.cells[i].innerHTML = h[c.key]; rec.html[c.key] = h[c.key]; }
      });
      rec.tr.classList.toggle("live", LIVE_STATUSES.has(r.status));
      rec.tr.classList.toggle("fresh", S.fresh.has(r.run_id)); rec.tr.classList.toggle("queued", r.status === "queued");
      rec.tr.classList.toggle("noscore", r.status !== "queued" && !LIVE_STATUSES.has(r.status) && r.primary_score_m == null);
      order.push(rec.tr);
      if (S.visible.has(r.run_id)) ensureSig(r);
    }
    // touch the DOM order only when it changed, so focus and hover survive the 3 s poll
    const cur = [...tbody.children];
    if (cur.length !== order.length || cur.some((n, i) => n !== order[i])) tbody.replaceChildren(...order);
    paintSelection();
  }

  function paintSelection() {
    const shown = shownRuns();
    for (const [id, rec] of S.rows) rec.cells[0].querySelector("input").checked = S.selected.has(id);
    const all = $("#pick-all");
    const n = shown.filter((r) => S.selected.has(r.run_id)).length;
    all.checked = shown.length > 0 && n === shown.length;
    all.indeterminate = n > 0 && n < shown.length;
    setText($("#compare"), S.selected.size ? `Compare ${S.selected.size}` : "Compare");
    paintDelete();
  }

  /* ---- lazy path fetching ---- */
  const io = new IntersectionObserver((entries) => {
    for (const en of entries) {
      const id = en.target.dataset.id;
      if (en.isIntersecting) { S.visible.add(id); const r = runById(id); if (r) ensureSig(r); } else S.visible.delete(id);
    }
  }, { rootMargin: "200px" });

  function ensureSig(r) {
    if (r.status === "queued") return;
    const c = S.cache.get(r.run_id);
    if (c && c.key === sigKey(r) && !(c.failed && Date.now() - c.at >= RETRY_MS[Math.min(c.tries, RETRY_MS.length) - 1])) return;   // cached; a failure is tried again once its backoff has passed
    if (S.pending.has(r.run_id) || S.fetching.has(r.run_id)) return;   // queued, or on its way: one request per run and sigKey
    S.pending.add(r.run_id);
    pump();
  }
  function pump() {
    while (S.inflight < 3 && S.pending.size && !disposed) {
      const id = S.pending.values().next().value;
      S.pending.delete(id);
      const r = runById(id);
      if (!r) continue;
      const key = sigKey(r);
      S.inflight++; S.fetching.add(id);
      api.paths(id)
        .then((data) => S.cache.set(id, { key, data }))
        .catch(() => { const p = S.cache.get(id); S.cache.set(id, { key, data: null, failed: true, tries: (p && p.failed && p.key === key ? p.tries : 0) + 1, at: Date.now() }); })
        .finally(() => {
          S.inflight--; S.fetching.delete(id);
          if (disposed) return;
          const cur = runById(id), rec = S.rows.get(id);
          if (cur && rec) {
            const h = cellHTML(cur);
            if (rec.html.sig !== h.sig) { rec.cells[COL.sig].innerHTML = h.sig; rec.html.sig = h.sig; }
          }
          pump();
          if (panelKind === "idle" && !S.pending.size && !S.inflight) renderPanel();   // the set of paths has settled: draw the plate
        });
    }
  }

  /* ---- ticking elapsed ---- */
  tickTimer = setInterval(() => {
    const now = Date.now() / 1000;
    for (const n of el.querySelectorAll("[data-tick]")) {
      const start = parseFloat(n.dataset.tick);
      setText(n, fmtDuration(start ? now - start : parseFloat(n.dataset.base)));
    }
    const m = liveMeta();
    if (m && S.live) setText(S.live.q(".elapsed"), `elapsed ${fmtDuration(elapsedFor(m))}`);
  }, 1000);

  /* ---- new runs: refresh + highlight ---- */
  function onCreated(ev) {
    for (const id of ev.detail.ids) S.fresh.add(id);
    setTimeout(() => { S.fresh.clear(); for (const rec of S.rows.values()) rec.tr.classList.remove("fresh"); }, 2600);
    poll();
  }
  window.addEventListener("mc:runs-created", onCreated);
  window.addEventListener("mc:runs-changed", poll);

  poll();

  return () => {
    disposed = true;
    clearTimeout(pollTimer);
    clearInterval(tickTimer);
    clearTimeout(S.delTimer);
    window.removeEventListener("mc:runs-created", onCreated);
    window.removeEventListener("mc:runs-changed", poll);
    io.disconnect();
    ro.disconnect();
    panelRO.disconnect();
    teardownLive();
  };
}
