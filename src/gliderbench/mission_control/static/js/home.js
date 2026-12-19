// Runs home: the in-flight panel (amber strip, 3D plate, side column), the queue, and the runs table
// whose signature column draws each run's flights and held-out landings on one shared 0-50 m rule.
import { statusHTML, LIVE_STATUSES } from "./status.js";
import { esc, fmtDuration, fmtMetres, fmtPercent, fmtMass, fmtMm, fmtUpdated, modelName, modeLabel, toolPreview } from "./format.js";

const SIG_W = 308, SIG_H = 38, PX_PER_M = 6;   // 300 px = 0-50 m, shared by every row
const GROUND_Y = 29, Z_SCALE = 4;
const POLL_MS = 3000;
const SLOT_MAX = 30;
const REF_M = 29.33;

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
  { key: "updated", label: "Updated", num: true, sort: (r) => r.updated_at },
];
const COL_WIDTHS = [28, 184, 150, 120, 58, 48, 324, 80, 64, 58, 64, 64];   // ~1240 px: fits 1280 with the page padding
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

function ruleSVG() {
  let d = "";
  for (let i = 0; i < 10; i += 2) d += `M${i * 30},30h30v3h-30z`;
  return `<path d="M0,${GROUND_Y}H${SIG_W}" class="s-axis"/><path d="${d}" class="s-rule"/>`;
}

function pathD(points) {
  return points.map((p, i) => `${i ? "L" : "M"}${(p[0] * PX_PER_M).toFixed(1)},${sy(p[1]).toFixed(1)}`).join("");
}

function sigSVG(r, data) {
  let body = `<path d="M${(REF_M * PX_PER_M).toFixed(1)},2V36" class="s-ref"/>`;
  if (data) {
    const flights = data.flights || [];
    const live = LIVE_STATUSES.has(r.status);
    let paths = "";
    flights.forEach((f, i) => {
      const pts = f.points || [];
      if (pts.length < 2) return;
      const latest = live && i === flights.length - 1;
      const bi = f.structural_failure && f.break_index != null ? f.break_index : null;
      if (bi != null && bi > 0) {
        paths += `<path d="${pathD(pts.slice(0, bi + 1))}" class="s-path${latest ? " latest" : ""}"/>`;
        paths += `<path d="${pathD(pts.slice(bi))}" class="s-path brk"/>`;
      } else {
        paths += `<path d="${pathD(pts)}" class="s-path${latest ? " latest" : ""}${f.structural_failure ? " brk" : ""}"/>`;
      }
    });
    let ticks = "";
    for (const s of data.seeds || []) {
      const x = Math.min(SIG_W - 1, Math.max(0.75, s.x_land_m * PX_PER_M));
      ticks += `<path d="M${x.toFixed(1)},20v9" class="s-tick${s.structural_failure ? " brk" : ""}"/>`;
    }
    let mark = "";
    if (data.primary_score_m != null) mark = `<path d="M${sx(data.primary_score_m).toFixed(1)},19l-5,-9h10z" class="s-mark"/>`;
    body += `<g clip-path="url(#clip0)">${paths}</g>${ticks}${mark}`;
  }
  const label = data
    ? `${(data.flights || []).length} test flights${(data.seeds || []).length ? `, ${data.seeds.length} held-out landings` : ""}`
    : "Flight paths";
  return `<svg class="sig" width="${SIG_W}" height="${SIG_H}" viewBox="0 0 ${SIG_W} ${SIG_H}" role="img" aria-label="${esc(label)}"><defs><clipPath id="clip0"><rect x="0" y="0" width="${SIG_W}" height="${SIG_H}"/></clipPath></defs>${ruleSVG()}${body}</svg>`;
}

const firstLine = (s) => (s ? String(s).split("\n").filter(Boolean).pop() : "");

/* ---------------- page ---------------- */

export function mount(el, params, ctx) {
  const { api } = ctx;
  const S = {
    runs: null, queue: { active: null, queued: [] }, error: null,
    selected: new Set(), sort: null, filter: "",
    cache: new Map(),         // runId -> {key, data}
    visible: new Set(), pending: new Set(), inflight: 0,
    rows: new Map(),          // runId -> {tr, cells, html}
    fresh: new Set(),
    live: null,
    stopArmed: false, stopping: false,
  };
  let disposed = false;
  let pollTimer = null, tickTimer = null, panelKind = null;

  el.innerHTML = `
    <div class="home">
      <div class="home-error" id="home-error" role="alert" hidden></div>
      <div id="panel"></div>
      <section id="runs-section" class="runs-section" hidden>
        <div class="tool">
          <h2>All runs <span class="dim" id="run-count"></span></h2>
          <input id="filter" class="input" type="search" placeholder="Filter runs" aria-label="Filter runs" autocomplete="off">
          <button id="compare" class="btn" type="button" disabled title="Comparing runs arrives in Phase 2">Compare</button>
          <div class="lg" aria-label="Legend">
            <span><svg width="14" height="10" aria-hidden="true"><path d="M1,8C5,1 9,1 13,8" fill="none" stroke="var(--ink-3)"/></svg>test-flight paths</span>
            <span><svg width="8" height="10" aria-hidden="true"><path d="M4,1v8" stroke="var(--ink)" stroke-width="1.5"/></svg>held-out seed landing</span>
            <span><svg width="8" height="10" aria-hidden="true"><path d="M4,1v8" stroke="var(--break)" stroke-width="1.5"/></svg>break</span>
            <span><svg width="10" height="10" aria-hidden="true"><path d="M5,9L1,1h8z" fill="var(--live)"/></svg>primary score (mean of 20)</span>
            <span><svg width="8" height="10" aria-hidden="true"><path d="M4,0v10" stroke="var(--ink-3)" stroke-dasharray="2 2"/></svg>classic_balsa 29.33 m</span>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data runs-table">
            <colgroup>${COL_WIDTHS.map((w) => `<col style="width:${w}px">`).join("")}</colgroup>
            <thead><tr></tr></thead>
            <tbody></tbody>
          </table>
          <p id="no-match" class="empty-note" hidden>No runs match this filter.</p>
        </div>
        <div class="foot"><span>Primary score is the mean landing distance over 20 held-out wind seeds, counting a backwards landing as 0 m.</span><span>Statuses: Queued · Starting · Running · Completed · Failed · Stopped · Interrupted</span></div>
      </section>
    </div>`;

  const $ = (sel) => el.querySelector(sel);
  const panel = $("#panel"), section = $("#runs-section"), tbody = $("tbody"), headRow = $("thead tr");
  const errBox = $("#home-error");

  /* ---- table head ---- */
  headRow.innerHTML = COLUMNS.map((c) => {
    if (c.key === "pick") return `<th><input type="checkbox" id="pick-all" aria-label="Select all shown runs"></th>`;
    const cls = c.num ? ' class="n"' : "";
    if (!c.sort) return `<th${cls}>${esc(c.label)}</th>`;
    return `<th${cls} data-col="${c.key}" aria-sort="none"><button type="button">${esc(c.label)}<svg class="sort-ind" width="8" height="9" viewBox="0 0 8 9" aria-hidden="true"><path d="M4,0v7M1,4.5l3,3.5l3,-3.5" fill="none" stroke="currentColor" stroke-width="1.3"/></svg></button></th>`;
  }).join("");
  const ths = [...headRow.children];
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
  tbody.addEventListener("click", (e) => {
    if (e.target.closest("input, a, button")) return;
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
    errBox.hidden = !S.error;
    if (S.error) errBox.textContent = `${S.error} Retrying every few seconds; what is shown may be out of date.`;
    renderPanel();
    renderTable();
  }

  /* ---- panel: live / idle / first / loading ---- */
  function setPanel(kind, html) {
    const same = panelKind === kind;
    panelKind = kind;
    if (same && panel.dataset.html === html) return;
    panel.dataset.html = html;
    panel.innerHTML = html;
  }

  function renderPanel() {
    if (S.runs === null) {
      teardownLive();
      setPanel("loading", S.error ? "" : `<div class="compact"><span class="dim">Loading runs…</span></div>`);
      return;
    }
    if (S.runs.length === 0) {
      teardownLive();
      setPanel("first", `<div class="compact first">
        <div><h2>No runs yet</h2>
        <p class="dim">A run gives a model a flight budget to design and test a glider turn by turn, then scores it on 20 held-out wind seeds.</p></div>
        <button class="btn primary" type="button" data-new>New run</button></div>`);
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
    setPanel("idle", `<section class="compact idle" aria-label="No run in flight">
      ${queued.length
        ? `<div><h2>Next run starts within a second or two</h2><p class="dim">Nothing is running right now. Runs go one at a time.</p></div>`
        : `<div><h2>Nothing running</h2><p class="dim">Queue a run, or a batch of models, to watch its flights land here.</p></div><button class="btn primary" type="button" data-new>New run</button>`}
      ${queued.length ? queueHTML(queued) : ""}</section>`);
  }

  panel.addEventListener("click", async (e) => {
    const t = e.target.closest("button");
    if (!t) return;
    if (t.hasAttribute("data-new")) window.dispatchEvent(new Event("mc:new-run"));
    else if (t.dataset.remove) {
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
      <ul>${queued.map((r) => `<li><b class="mono" title="${esc(r.run_id)}">${esc(r.run_id)}</b>
        <span class="dim q-desc">${esc(r.model ? modelName(r.model) : "Auto-detect model")} · ${modeLabel(r.mode)} · ${r.flight_budget} flight${r.flight_budget === 1 ? "" : "s"}</span>
        <button class="btn small quiet" type="button" data-remove="${esc(r.run_id)}" aria-label="Remove ${esc(r.run_id)} from the queue">Remove</button></li>`).join("")}</ul></div>`;
  }

  /* ---- live panel ---- */
  function startLive(id) {
    teardownLive();
    S.stopArmed = false; S.stopping = false;
    panelKind = "live";
    panel.dataset.html = "";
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
            <div><small>Turn</small><b class="v-turn"></b></div>
            <div><small>Test flights</small><b class="v-flights"></b><div class="slots" aria-hidden="true"></div></div>
            <div class="hl"><small>Best test flight</small><b class="v-best"></b></div>
            <div class="hl"><small>Latest test flight</small><b class="v-latest"></b></div>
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
    L.q(".rid").textContent = L.id;
    L.q(".who").textContent = `${m.model ? modelName(m.model) : "Auto-detect model"} · ${modeLabel(m.mode)}`;
    const act = L.q(".activity");
    const text = activityText(m);
    if (act.textContent !== text) { act.textContent = text; act.title = text; }
    L.q(".elapsed").textContent = `elapsed ${fmtDuration(elapsedFor(m))}`;
    updateSide();
    const queued = S.queue.queued.map(runById).filter(Boolean);
    const qs = L.q(".q-slot");
    const html = queued.length ? queueHTML(queued) : `<div class="q"><h2>Up next <span class="dim">· queue empty</span></h2></div>`;
    if (qs.dataset.html !== html) { qs.dataset.html = html; qs.innerHTML = html; }
    if (S.stopping && !LIVE_STATUSES.has(m.status)) S.stopping = false;
    paintActions();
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
    if (acts.dataset.html !== html) { acts.dataset.html = html; acts.innerHTML = html; }
  }

  function updateSide() {
    const L = S.live;
    if (!L) return;
    const m = liveMeta() || {};
    L.q(".v-turn").innerHTML = `${m.turn ?? 0}<span> / ${m.max_turns ?? "—"}</span>`;
    const budget = m.flight_budget ?? 0, used = m.flights_used ?? 0;
    L.q(".v-flights").innerHTML = budget ? `${used}<span> / ${budget}</span>` : `${used}<span> · one-shot</span>`;
    const fl = (L.paths && L.paths.flights) || [];
    const slots = L.q(".slots");
    if (budget && budget <= SLOT_MAX) {
      let h = "";
      for (let i = 0; i < budget; i++) {
        const f = fl.find((x) => x.index === i + 1);
        h += `<u class="${i < used ? (f && f.structural_failure ? "b" : "x") : ""}"></u>`;
      }
      slots.innerHTML = h;
    } else slots.innerHTML = "";
    const done = fl.filter((f) => f.points && f.points.length);
    const fmt = (f) => `${f.x_land_m.toFixed(1)}<span> m · #${f.index} ${esc(f.wind)}${f.structural_failure ? " · break" : ""}</span>`;
    if (done.length) {
      const best = done.reduce((a, b) => (b.x_land_m > a.x_land_m ? b : a));
      L.q(".v-best").innerHTML = fmt(best);
      L.q(".v-latest").innerHTML = fmt(done[done.length - 1]);
    } else {
      L.q(".v-best").innerHTML = L.q(".v-latest").innerHTML = `<span class="dim">—</span>`;
    }
    const d = L.design, dEl = L.q(".v-design"), cEl = L.q(".v-check");
    if (d && d.exists) {
      dEl.textContent = `${d.name} · ${fmtMass(d.mass_kg)} · span ${d.span_m != null ? d.span_m.toFixed(2) + " m" : "—"} · CG ${d.cg_m ? fmtMm(d.cg_m[0]) : "—"}`;
      dEl.title = dEl.textContent;
      dEl.classList.remove("dim");
      cEl.textContent = d.valid ? "Static check passed" : "Static check failed";
      cEl.className = `v-check ${d.valid ? "ok" : "bad"}`;
      cEl.title = d.valid ? "" : (d.errors || []).join("\n");
    } else {
      dEl.textContent = "No design yet";
      dEl.classList.add("dim");
      cEl.textContent = "";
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

  function cellHTML(r) {
    const next = S.queue.queued[0] === r.run_id ? " · next" : "";
    const data = S.cache.get(r.run_id)?.data;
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
      model: `<span class="m2" title="${esc(r.model || "Auto-detect the loaded model")}">${esc(r.model ? modelName(r.model) : "Auto-detect")}<small>${modeLabel(r.mode)}</small></span>`,
      status: statusHTML(r.status, next),
      flights: `${r.flights_used}/${r.flight_budget}`,
      turns: queued ? dash : String(r.turn),
      sig: failedEmpty
        ? `<span class="err mono" title="${esc(r.error || "")}">No flights · ${esc(firstLine(r.error) || "failed before the first flight")}</span>`
        : queued ? `<div class="sig-empty" role="img" aria-label="Not started"></div>` : sigSVG(r, data),
      score: hasScore ? fmtMetres(r.primary_score_m) : dash,
      median: hasScore ? fmtMetres(r.median_distance_m) : dash,
      breaks: hasScore ? fmtPercent(r.structural_failure_rate) : dash,
      elapsed,
      updated: fmtUpdated(r.updated_at),
      _failedEmpty: failedEmpty,
    };
  }

  function makeRow(id) {
    const tr = document.createElement("tr");
    tr.dataset.id = id;
    const cells = COLUMNS.map((c) => {
      const td = document.createElement("td");
      td.dataset.k = c.key;
      td.className = c.key === "score" ? "n sc" : c.num ? "n" : "";
      if (c.key === "pick") td.innerHTML = `<input type="checkbox" aria-label="Select ${esc(id)}">`;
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
    const rows = shownRuns();
    $("#run-count").textContent = S.filter ? `· ${rows.length} of ${all.length}` : `· ${all.length}`;
    $("#no-match").hidden = rows.length > 0;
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
        if (rec.html[c.key] !== h[c.key]) { rec.cells[i].innerHTML = h[c.key]; rec.html[c.key] = h[c.key]; }
      });
      rec.cells[COL.sig].colSpan = h._failedEmpty ? 4 : 1;
      [COL.score, COL.median, COL.breaks].forEach((i) => { rec.cells[i].style.display = h._failedEmpty ? "none" : ""; });
      rec.tr.classList.toggle("live", LIVE_STATUSES.has(r.status));
      rec.tr.classList.toggle("fresh", S.fresh.has(r.run_id));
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
    $("#compare").textContent = S.selected.size ? `Compare ${S.selected.size}` : "Compare";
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
    if (c && c.key === sigKey(r)) return;
    if (S.pending.has(r.run_id)) return;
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
      S.inflight++;
      api.paths(id)
        .then((data) => S.cache.set(id, { key, data }))
        .catch(() => S.cache.set(id, { key, data: null }))
        .finally(() => {
          S.inflight--;
          if (disposed) return;
          const cur = runById(id), rec = S.rows.get(id);
          if (cur && rec) {
            const h = cellHTML(cur);
            if (rec.html.sig !== h.sig) { rec.cells[COL.sig].innerHTML = h.sig; rec.html.sig = h.sig; }
          }
          pump();
        });
    }
  }

  /* ---- ticking elapsed ---- */
  tickTimer = setInterval(() => {
    const now = Date.now() / 1000;
    for (const n of el.querySelectorAll("[data-tick]")) {
      const start = parseFloat(n.dataset.tick);
      n.textContent = fmtDuration(start ? now - start : parseFloat(n.dataset.base));
    }
    const m = liveMeta();
    if (m) S.live.q(".elapsed").textContent = `elapsed ${fmtDuration(elapsedFor(m))}`;
  }, 1000);

  /* ---- new runs: refresh + highlight ---- */
  function onCreated(ev) {
    for (const id of ev.detail.ids) S.fresh.add(id);
    setTimeout(() => { S.fresh.clear(); for (const rec of S.rows.values()) rec.tr.classList.remove("fresh"); }, 2600);
    poll();
  }
  window.addEventListener("mc:runs-created", onCreated);

  poll();

  return () => {
    disposed = true;
    clearTimeout(pollTimer);
    clearInterval(tickTimer);
    window.removeEventListener("mc:runs-created", onCreated);
    io.disconnect();
    teardownLive();
  };
}
