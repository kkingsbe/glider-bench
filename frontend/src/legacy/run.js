// Run detail page, #/run/<id>: header, agent trace (left), 3D viewport and dock (right).
// The trace is incremental: messages are appended to the DOM as they arrive and never rebuilt
// (except on a stream `reset`), so anything the reader opened stays open.

import { statusHTML, LIVE_STATUSES } from "./status.js";
import { costView, esc, fmtDuration, fmtMetres, fmtPercent, modelConfigLines, modelConfigSummary, modelName, modeLabel, startingLabel } from "./format.js";
import { createPlate } from "./plate3d.js";
import { createProgression, createTelemetry, landingRuleSVG, windMarkSVG, breakMarkSVG } from "./charts.js";

// ---------------------------------------------------------------- tiny helpers

function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(kid));
  return el;
}

const ICON = (body, size = 14) =>
  `<svg class="ico" width="${size}" height="${size}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
const ICONS = {
  back: ICON(`<path d="M10 3 5 8l5 5"/>`),
  play: ICON(`<path d="M5 3.2v9.6L13 8z" fill="currentColor"/>`),
  pause: ICON(`<path d="M5.5 3.5v9M10.5 3.5v9"/>`),
  restart: ICON(`<path d="M3.5 3.5v4h4"/><path d="M3.8 7.5A5 5 0 1 1 5 11.6"/>`),
  copy: ICON(`<rect x="5.5" y="5.5" width="8" height="8" rx="1"/><path d="M10.5 3.5v-.5a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h.5"/>`),
  check: ICON(`<path d="M3 8.5l3.2 3L13 4.5"/>`),
  stop: ICON(`<rect x="3.5" y="3.5" width="9" height="9" rx="1" fill="currentColor"/>`),
  rotate: ICON(`<path d="M13 8a5 5 0 1 1-1.6-3.7"/><path d="M13 2.5v3h-3"/>`),
  reset: ICON(`<circle cx="8" cy="8" r="2.2"/><path d="M8 1.5v2.3M8 12.2v2.3M1.5 8h2.3M12.2 8h2.3"/>`),
  wind: ICON(`<path d="M2 6h7a2 2 0 1 0-2-2M2 10h9a2 2 0 1 1-2 2"/>`),
  chevron: ICON(`<path d="M6 3.5 10.5 8 6 12.5"/>`, 12),
  expand: ICON(`<path d="M9.5 2.5h4v4M13.5 2.5 9 7M6.5 13.5h-4v-4M2.5 13.5 7 9"/>`),
  collapse: ICON(`<path d="M13.5 6.5h-4v-4M9.5 6.5l4.5-4.5M2.5 9.5h4v4M6.5 9.5 2 14"/>`),
  link: ICON(`<path d="M9.5 3H13v3.5M13 3 7.5 8.5M11 9.5V12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h2.5"/>`, 12),
  pass: `<svg class="ico" width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 6.3l2.6 2.6L10 3.3"/></svg>`,
  fail: `<svg class="ico" width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M2.5 2.5l7 7M9.5 2.5l-7 7"/></svg>`,
};

const num = (v, d = 1) => (v == null || !isFinite(v) ? "—" : Number(v).toFixed(d));
const normPath = (p) => String(p || "").replace(/\\/g, "/").replace(/^\.\//, "").replace(/\/+$/, "");
const BIG = 20000;
const clip = (s) => (s.length > BIG ? s.slice(0, BIG) + `\n… ${s.length - BIG} more characters not shown` : s);

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = h("textarea", { class: "rd-sr", "aria-hidden": "true" });
    ta.value = text;
    document.body.append(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch { /* blocked */ }
    ta.remove();
    return ok;
  }
}

/** Copy button that flips to "Copied" for a moment. */
function copyButton(getText, label = "Copy") {
  const btn = h("button", { type: "button", class: "btn small", html: `${ICONS.copy}<span>${label}</span>` });
  let t = 0;
  btn.addEventListener("click", async () => {
    const ok = await copyText(getText());
    const span = btn.querySelector("span");
    btn.firstElementChild.outerHTML = ok ? ICONS.check : ICONS.copy;
    span.textContent = ok ? "Copied" : "Copy failed";
    clearTimeout(t);
    t = setTimeout(() => { btn.querySelector(".ico").outerHTML = ICONS.copy; btn.querySelector("span").textContent = label; }, 1600);
  });
  return btn;
}

/** Roving-tabindex tablist. items: [{id, label, count?}] */
function makeTablist(host, items, { label, onSelect, panelId, idPrefix, onMark }) {
  host.setAttribute("role", "tablist");
  host.setAttribute("aria-label", label);
  const btns = new Map();
  let cur = null;
  function select(id, focus = false, silent = false) {
    cur = id;
    for (const [bid, b] of btns) {
      const on = bid === id;
      b.setAttribute("aria-selected", on ? "true" : "false");
      b.tabIndex = on ? 0 : -1;
    }
    if (onMark) onMark(id, btns.get(id));
    if (focus) btns.get(id).focus();
    if (!silent) onSelect(id);
  }
  for (const it of items) {
    const b = h("button", { type: "button", role: "tab", "aria-selected": "false", tabindex: "-1", "aria-controls": panelId ? panelId(it.id) : null, id: idPrefix ? `${idPrefix}-${it.id}` : null, onclick: () => select(it.id) }, it.label);
    btns.set(it.id, b);
    host.append(b);
  }
  host.addEventListener("keydown", (e) => {
    const ids = items.map((i) => i.id);
    const i = ids.indexOf(cur);
    let n = null;
    if (e.key === "ArrowRight") n = ids[(i + 1) % ids.length];
    else if (e.key === "ArrowLeft") n = ids[(i - 1 + ids.length) % ids.length];
    else if (e.key === "Home") n = ids[0];
    else if (e.key === "End") n = ids[ids.length - 1];
    if (n) { e.preventDefault(); select(n, true); }
  });
  return { select, current: () => cur, button: (id) => btns.get(id) };
}

function lazyFill(details, fill) {
  let done = false;
  const go = () => { if (done || !details.open) return; done = true; fill(); };
  details.addEventListener("toggle", go);
  if (details.open) go();
}

// ---------------------------------------------------------------- mount

export function mount(el, params, ctx) {
  const runId = params.runId;
  const api = ctx.api;
  let disposed = false;
  const cleanups = [];
  const onCleanup = (fn) => cleanups.push(fn);

  el.replaceChildren();
  const root = h("div", { class: "rd", "aria-busy": "true" });
  el.append(root);
  root.append(h("div", { class: "rd-state" }, h("p", { class: "dim", text: `Loading ${runId}…` })));

  load();

  return () => {
    disposed = true;
    for (const fn of cleanups.reverse()) { try { fn(); } catch (e) { console.error(e); } }
    cleanups.length = 0;
    el.replaceChildren();
  };

  async function load() {
    let state;
    try {
      state = await api.state(runId);
    } catch (e) {
      if (disposed) return;
      root.removeAttribute("aria-busy");
      const missing = e && e.status === 404;
      root.replaceChildren(
        h("div", { class: "rd-state" },
          h("h2", { text: missing ? "Run not found" : "Can't load this run" }),
          h("p", { class: "dim", text: missing ? `There is no run called ${runId}. It may have been removed, or the id is mistyped.` : (e && e.message) || "Mission Control did not answer." }),
          h("div", { class: "rd-state-actions" },
            h("a", { class: "btn", href: "#/", html: `${ICONS.back}<span>Back to runs</span>` }),
            missing ? null : h("button", { class: "btn primary", type: "button", text: "Try again", onclick: () => { root.replaceChildren(h("div", { class: "rd-state" }, h("p", { class: "dim", text: `Loading ${runId}…` }))); load(); } })),
        ),
      );
      return;
    }
    if (disposed) return;
    root.removeAttribute("aria-busy");
    build(state);
  }

  // ------------------------------------------------------------ build the page
  function build(state) {
    const R = {
      meta: state.meta,
      design: state.design,
      flights: state.flights || [],
      scorecard: state.scorecard || null,
      evalReplays: state.eval_replays || [],
      paths: null,
      msgCount: (state.messages || []).length,
      metaAt: performance.now(),
      userPickedFlight: false,
      stopRequested: false,
    };
    const isLive = () => LIVE_STATUSES.has(R.meta.status);

    root.replaceChildren();
    root.innerHTML = `
      <nav class="rd-skip" aria-label="Skip links">
        <a href="#" data-skip="trace">Skip to trace</a><a href="#" data-skip="view">Skip to 3D view</a><a href="#" data-skip="charts">Skip to charts</a>
      </nav>
      <header class="rd-head">
        <div class="rd-bar">
          <a class="rd-back" href="#/" aria-label="Back to runs">${ICONS.back}<span>Runs</span></a>
          <h1 class="rd-id mono" title=""></h1>
          <span class="rd-status"></span>
          <span class="rd-who dim"></span>
          <div class="rd-nums"></div>
          <div class="rd-actions"></div>
        </div>
        <div class="rd-strip on-live" hidden></div>
        <div class="rd-err" hidden></div>
      </header>
      <div class="rd-work">
        <section class="rd-trace" aria-label="Agent trace">
          <div class="rd-trace-head">
            <h2>Agent trace <span class="dim rd-trace-count"></span></h2>
            <div class="rd-trace-tools">
              <span class="rd-conn dim" hidden>Connection lost. Retrying…</span>
              <div class="rd-filters" role="group" aria-label="Filter the trace"></div>
              <button type="button" class="btn small rd-follow" aria-pressed="false"><span class="rd-mark" aria-hidden="true"></span>Follow</button>
            </div>
          </div>
          <div class="rd-feed" data-filter="all" tabindex="0" role="region" aria-label="Agent trace messages"></div>
        </section>
        <section class="rd-viz" aria-label="Viewport and charts">
          <div class="rd-view">
            <div class="rd-vbar"><div class="tabs rd-vtabs"></div><div class="rd-vtools"><div class="rd-vctl"></div><button type="button" class="btn small quiet rd-tool rd-expand" aria-pressed="false"></button></div></div>
            <div class="rd-stage" role="tabpanel">
              <div class="rd-plate"></div>
              <div class="rd-hud" aria-live="off"></div>
              <div class="rd-stage-note" hidden></div>
            </div>
            <div class="rd-play" hidden></div>
            <div class="rd-fstrip" role="group" aria-label="Test flights"><span class="rd-fs-label"></span><div class="rd-fs-wrap"><div class="rd-fs-list" tabindex="-1"></div><span class="rd-fs-cue" data-side="start" aria-hidden="true" hidden></span><span class="rd-fs-cue" data-side="end" aria-hidden="true" hidden></span></div></div>
          </div>
          <div class="rd-split" role="separator" aria-orientation="horizontal" aria-label="Resize the 3D view against the charts" tabindex="0"></div>
          <div class="rd-dock">
            <div class="rd-dock-bar"><div class="tabs rd-dtabs"></div></div>
            <div class="rd-panel" id="rd-p-progression" role="tabpanel" aria-labelledby="rd-tab-d-progression"></div>
            <div class="rd-panel" id="rd-p-telemetry" role="tabpanel" aria-labelledby="rd-tab-d-telemetry" tabindex="0" hidden></div>
            <div class="rd-panel rd-scroll" id="rd-p-scorecard" role="tabpanel" aria-labelledby="rd-tab-d-scorecard" hidden></div>
            <div class="rd-panel rd-scroll" id="rd-p-yaml" role="tabpanel" aria-labelledby="rd-tab-d-yaml" hidden></div>
          </div>
        </section>
      </div>
      <div class="rd-sr rd-announce" role="status" aria-live="polite"></div>`;
    const $ = (sel) => root.querySelector(sel);

    // ------------------------------------------------------------ header
    const header = (() => {
      const idEl = $(".rd-id"), statusEl = $(".rd-status"), whoEl = $(".rd-who"), numsEl = $(".rd-nums");
      const actionsEl = $(".rd-actions"), stripEl = $(".rd-strip"), errEl = $(".rd-err");
      let stopUI = { confirming: false, busy: false, error: "" };
      let lastStopSig = "";
      // Run again and Delete sit beside Stop in the bar; Stop keeps its own slot so the two re-render apart.
      const stopSlot = h("span", { class: "rd-act-stop" }), moreSlot = h("span", { class: "rd-act-more" });
      actionsEl.append(stopSlot, moreSlot);
      let delUI = { confirming: false, busy: false, error: "" };
      let lastMoreSig = "";
      let errSig = "";
      let numsSig = "";
      let whoSigLast = "";
      let fitNow = false, fitSig = null, settled = false;
      function settle() { if (!settled) { settled = true; fitWho(); } }
      let stripBuilt = false;
      let actEl, stripActions;

      function activity() {
        const m = R.meta;
        if (R.stopRequested) return "Stop requested. Finishing the current step.";
        if (m.phase === "loading_model") return "Loading the model with this run's settings";
        if (m.status === "starting") return "Starting the worker";
        switch (m.phase) {
          case "thinking": return m.streaming_reasoning ? `Thinking · ${m.streaming_reasoning.length.toLocaleString()} characters so far` : "Thinking";
          case "responding": return "Responding";
          case "tool_running": return `Tool · ${m.active_tool || "tool"}${m.active_tool_args ? " " + m.active_tool_args : ""}`;
          case "evaluating": return "Scoring the 20 held-out seeds";
          case "idle": return "Between turns";
          default: return "Working";
        }
      }
      function elapsedNow() {
        const base = R.meta.elapsed_s || 0;
        return isLive() ? base + (performance.now() - R.metaAt) / 1000 : base;
      }
      function renderStop() {
        const m = R.meta;
        const live = isLive();
        const sig = [m.can_stop, live, stopUI.confirming, stopUI.busy, stopUI.error, R.stopRequested, delUI.confirming].join("|");
        if (sig === lastStopSig) return;
        lastStopSig = sig;
        const host = live ? stripActions : stopSlot;
        (live ? stopSlot : stripActions)?.replaceChildren();
        if (!host) return;
        host.replaceChildren();
        if (stopUI.error) host.append(h("span", { class: "rd-stop-err", role: "alert", text: stopUI.error }));
        if (!m.can_stop || R.stopRequested || delUI.confirming) return;   // the Delete question has the bar to itself
        if (stopUI.confirming) {
          host.append(
            h("span", { class: "rd-confirm-q", text: m.status === "queued" ? "Remove this queued run?" : "Stop this run?" }),
            h("button", { type: "button", class: "btn danger small rd-stop-go solid", disabled: stopUI.busy, text: stopUI.busy ? "Stopping…" : m.status === "queued" ? "Remove" : "Stop run", onclick: doStop }),
            h("button", { type: "button", class: "btn small", disabled: stopUI.busy, text: "Keep running", onclick: () => { stopUI = { confirming: false, busy: false, error: "" }; renderStop(); renderMore(); } }),
          );
          const first = host.querySelector(".rd-stop-go");
          if (first && !stopUI.busy) queueMicrotask(() => first.focus());
        } else {
          host.append(h("button", { type: "button", class: "btn small rd-stop" + (live ? " solid" : " danger"), html: `${ICONS.stop}<span>Stop</span>`, onclick: () => { stopUI = { confirming: true, busy: false, error: "" }; renderStop(); renderMore(); } }));
        }
      }
      async function doStop() {
        stopUI = { confirming: true, busy: true, error: "" };
        renderStop();
        try {
          const res = await api.stopRun(runId);
          if (disposed) return;
          if (res && res.status === "removed") {
            ctx.toast?.(`Removed ${runId} from the queue`);
            ctx.navigate("#/");
            return;
          }
          R.stopRequested = res && res.status === "stopping";
          stopUI = { confirming: false, busy: false, error: "" };
          ctx.toast?.(res && res.status === "stopped" ? `${runId} marked stopped` : `Stopping ${runId}`);
        } catch (e) {
          stopUI = { confirming: true, busy: false, error: (e && e.message) || "Could not stop the run" };
        }
        lastStopSig = "";
        renderStop();
        renderMore();
      }

      function renderMore() {
        const m = R.meta;
        const stopAsking = stopUI.confirming && !isLive();   // the Stop question has the bar to itself
        const sig = [m.can_delete, delUI.confirming, delUI.busy, delUI.error, stopAsking].join("|");
        if (sig === lastMoreSig) return;
        lastMoreSig = sig;
        moreSlot.replaceChildren();
        if (delUI.error) moreSlot.append(h("span", { class: "rd-stop-err", role: "alert", text: delUI.error }));
        if (delUI.confirming) {
          moreSlot.append(
            h("span", { class: "rd-confirm-q", text: "Delete this run?" }),
            h("button", { type: "button", class: "btn danger small rd-del-go solid", disabled: delUI.busy, text: delUI.busy ? "Deleting…" : "Delete", onclick: doDelete }),
            h("button", { type: "button", class: "btn small", disabled: delUI.busy, text: "Cancel", onclick: () => setDel({ confirming: false, busy: false, error: "" }) }),
          );
          const go = moreSlot.querySelector(".rd-del-go");
          if (go && !delUI.busy) queueMicrotask(() => go.focus());
          return;
        }
        if (stopAsking) return;
        moreSlot.append(h("button", { type: "button", class: "btn small rd-again", text: "Run again", title: "Open New run with this run's settings", onclick: () => ctx.runAgain?.(R.meta) }));
        if (m.can_delete) {
          moreSlot.append(h("button", { type: "button", class: "btn small danger rd-del", text: "Delete", title: "Move this run to the trash", onclick: () => setDel({ confirming: true, busy: false, error: "" }) }));
        }
      }
      function setDel(next) {
        delUI = next;
        renderStop();
        renderMore();
      }
      async function doDelete() {
        setDel({ confirming: true, busy: true, error: "" });
        try {
          const gone = await ctx.deleteRuns([runId]);
          if (disposed) return;
          if (gone.includes(runId)) { ctx.navigate("#/"); return; }
          setDel({ confirming: false, busy: false, error: "" });   // skipped: the toast says why
        } catch (e) {
          if (disposed) return;
          setDel({ confirming: true, busy: false, error: (e && e.message) || "Could not delete the run" });
        }
      }

      function buildStrip() {
        stripEl.innerHTML = `<i class="pulse" aria-hidden="true"></i><b>In flight</b><span class="rd-act"></span><span class="grow"></span><span class="rd-strip-actions"></span>`;
        actEl = stripEl.querySelector(".rd-act");
        stripActions = stripEl.querySelector(".rd-strip-actions");
        stripBuilt = true;
      }

      // The who-line gives way whole, never as a stump, and always before the run id does. Decided from the header's own width,
      // data-who = how many parts show, counting the model: the parts after it (.rd-wp) leave least needed first; 1 = the model alone
      // (it may end in an ellipsis while 9 characters or more of it show); 0 = none. A part that goes is visually hidden with .rd-sr,
      // so it stays in the accessibility tree, and the id's title carries the whole line.
      const barEl = $(".rd-bar"), backEl = $(".rd-back"), actionsBox = $(".rd-actions");
      const textW = (el) => { const r = document.createRange(); r.selectNodeContents(el); return r.getBoundingClientRect().width; };
      // Two hidden probes live in the bar (aria-hidden, visibility hidden): 9ch in the who-line's own type, and the widest reference figure a lead has shown in the fixtures.
      const probeMin = h("span", { class: "rd-fitprobe rd-who dim", "aria-hidden": "true" });
      // Reserves room for a reference figure of typical length ("vs <13-character name> 00.00 m"), whatever the run.
      const probeRef = h("span", { class: "rd-fitprobe rd-fitref", "aria-hidden": "true", text: "vs " + "z".repeat(13) + " 00.00 m" });
      barEl.append(probeMin, probeRef);
      function fitWho() {
        const model = whoEl.querySelector(".rd-model");
        if (!model) return;
        // the parts after the model, most needed first (data-keep), whatever their order on screen
        const byKeep = [...whoEl.querySelectorAll(".rd-wp")].sort((a, b) => a.dataset.keep - b.dataset.keep);
        const bs = getComputedStyle(barEl);
        let level = byKeep.length + 1;
        if (bs.flexWrap === "nowrap") {
          // Natural widths come from text ranges, so nothing is shown or hidden to measure and a refit that changes nothing writes nothing.
          const gap = parseFloat(bs.columnGap) || 0;
          const items = [backEl, statusEl, numsEl, ...(getComputedStyle(actionsBox).display === "none" ? [] : [actionsBox])];
          const nGaps = items.length + 1;   // between the id and who included
          let used = Math.ceil(textW(idEl)) + (parseFloat(getComputedStyle(backEl).marginLeft) || 0);
          for (const it of items) used += it.getBoundingClientRect().width;
          // The reference figure beside the lead arrives with the paths request, after the first paint: until then keep room for it
          // (the probe is display:none where .rd-ref is, so it reserves nothing there). Once settled, the real figure is in the numbers.
          const lead = numsEl.querySelector(".rd-lead");
          if (!settled && lead && !lead.classList.contains("prov") && !lead.querySelector(".rd-ref")) {
            used += Math.ceil(textW(probeRef)) + (parseFloat(getComputedStyle(lead).columnGap) || 0) * (textW(probeRef) ? 1 : 0);
          }
          // Fallback fonts are measured until the web fonts arrive (the figures and the id grow by about a tenth): widen every measured width by that
          // much meanwhile, so the first state is never wider than the settled one and parts can only be added when the fonts land.
          const k = document.fonts?.check('16px "Atkinson Hyperlegible Next"') && document.fonts?.check('16px "Atkinson Hyperlegible Mono"') ? 1 : 1.12;
          const avail = barEl.clientWidth - parseFloat(bs.paddingLeft) - parseFloat(bs.paddingRight) - used * k - nGaps * gap - 3;
          const wm = textW(model) * k, widths = byKeep.map((p) => textW(p) * k);
          const min = probeMin.getBoundingClientRect().width;
          // keep as many parts as fit, the least needed going first; then the model alone, ellipsised down to its minimum; then nothing
          let n = byKeep.length, total = wm + widths.reduce((a, b) => a + b, 0);
          while (n > 0 && total > avail) total -= widths[--n];
          level = total <= avail ? n + 1 : avail >= Math.min(wm, min) ? 1 : 0;
        }
        // While the page is still loading, a part that is on screen is never taken away by a transient measurement: the level only rises until settle().
        if (!settled && bs.flexWrap === "nowrap" && barEl.dataset.who != null && level < +barEl.dataset.who) level = +barEl.dataset.who;
        const lv = String(level);
        if (barEl.dataset.who !== lv) barEl.dataset.who = lv;
        byKeep.forEach((p, i) => p.classList.toggle("rd-sr", level < i + 2));
        whoEl.classList.toggle("rd-sr", level < 1);
      }
      const fitRO = new ResizeObserver(() => { cancelAnimationFrame(fitRaf); fitRaf = requestAnimationFrame(fitWho); });
      let fitRaf = 0;
      for (const el of [barEl, numsEl, statusEl, backEl, idEl, actionsBox]) fitRO.observe(el);
      // web fonts change every width: measure again once they are in
      let fitDead = false;
      const refit = () => { if (fitDead) return; cancelAnimationFrame(fitRaf); fitRaf = requestAnimationFrame(fitWho); };
      document.fonts?.ready.then(refit);
      document.fonts?.addEventListener?.("loadingdone", refit);
      onCleanup(() => { fitDead = true; fitRO.disconnect(); cancelAnimationFrame(fitRaf); document.fonts?.removeEventListener?.("loadingdone", refit); });

      function update() {
        const m = R.meta;
        const idText = m.run_id || runId;
        if (idEl.textContent !== idText) idEl.textContent = idText;
        statusEl.innerHTML = statusHTML(m.status);
        const modelText = modelName(m.model) || "model not detected";
        const mcfg = m.params && m.params.model_config;
        const mcfgSum = modelConfigSummary(mcfg);
        // The who-line after the model, in display order, each with how long it stays (keep: 0 stays longest). As the header runs out
        // of room fitWho hides whole parts in this order: endpoint, model settings (also in the who-line's title), starting design, mode;
        // the model goes after them and the id is the last to shorten.
        const rest = [
          mcfgSum ? ["rd-cfg", `settings ${mcfgSum}`, 2] : null,
          ["rd-mode", modeLabel(m.mode), 0],
          ["rd-start", `v${m.design_version ?? 1} · ${startingLabel(m.starting_design)}`, 1],
          ["rd-ep", m.endpoint ? `endpoint ${m.endpoint}` : (m.base_url || ""), 4],
          // queued with Run again: links back to its source while that run is still there (outlasts the endpoint)
          m.copied_from ? ["rd-from", `re-run of ${m.copied_from}`, 3, m.copied_from_exists ? m.copied_from : null] : null,
        ].filter((p) => p && p[1]);
        const whoSig = [modelText, ...rest.map((p) => `${p[1]}${p[3] ? "\u0002" : ""}`)].join("\u0001");
        if (whoSig !== whoSigLast) {
          whoSigLast = whoSig;
          whoEl.replaceChildren(
            h("span", { class: "rd-model", title: modelText, text: modelText }),
            ...rest.map(([cls, text, keep, linkTo]) => linkTo
              ? h("span", { class: `rd-wp ${cls}`, "data-keep": String(keep) }, " · re-run of ", h("a", { href: `#/run/${encodeURIComponent(linkTo)}`, class: "mono", text: linkTo }))
              : h("span", { class: `rd-wp ${cls}`, "data-keep": String(keep), text: ` · ${text}` })));
          fitNow = true;
        }
        // The full line stays on the id (a part that is hidden is also still in the accessibility tree, see fitWho).
        const idTitle = `${idText}\n${[modelText, ...rest.map((p) => p[1])].join(" · ")}`;
        if (idEl.title !== idTitle) idEl.title = idTitle;
        const whoTitle = [m.base_url || "", mcfgSum ? `Model settings\n${modelConfigLines(mcfg).join("\n")}` : ""].filter(Boolean).join("\n\n");
        if (whoEl.title !== whoTitle) whoEl.title = whoTitle;
        const sc = R.scorecard && R.scorecard.valid ? R.scorecard.primary_score_m : null;
        const ref = R.paths && R.paths.reference && R.paths.reference.primary_score_m != null ? R.paths.reference : null;
        let best = null;
        if (sc == null) for (const f of R.flights) if (f.x_land_m != null && isFinite(f.x_land_m) && (!best || f.x_land_m > best.x_land_m)) best = f;
        const sig = [m.turn, m.max_turns, m.flights_used, m.flight_budget, sc, ref && ref.name, ref && ref.primary_score_m, best && best.index, best && best.x_land_m, best && best.wind, JSON.stringify(m.cost || null)].join("|");
        if (sig !== numsSig) {
          numsSig = sig;
          let lead = "";
          if (sc != null) {
            lead = `<dl class="rd-lead"><dt>Primary score</dt><dd class="rd-fig">${fmtMetres(sc)}<span> m</span></dd>${ref ? `<dd class="rd-ref"><span class="rd-sr">, versus </span><span aria-hidden="true">vs </span>${ref.name ? esc(ref.name) + " " : ""}${fmtMetres(ref.primary_score_m)} m</dd>` : ""}</dl>`;
          } else if (best) {
            lead = `<dl class="rd-lead prov"><dt>Best test flight</dt><dd class="rd-fig">${best.x_land_m.toFixed(1)}<span> m</span></dd><dd class="rd-ref">#${best.index} ${esc(String(best.wind).replace(/_/g, " "))}</dd></dl>`;
          }
          numsEl.innerHTML = `
            <dl class="rd-prog">
              <div><dt>Turn</dt><dd>${m.turn}<span> / ${m.max_turns}</span></dd></div>
              <div><dt>Test flights</dt><dd>${m.flights_used}<span> / ${m.flight_budget}</span></dd></div>
              <div><dt>Elapsed</dt><dd class="rd-elapsed">${fmtDuration(elapsedNow())}</dd></div>
              ${costHTML(m.cost)}
            </dl>${lead}`;
        }
        // first paint and any change of the who-line or the numbers: decide what fits now, not a frame later
        if (fitNow || sig !== fitSig) { fitNow = false; fitSig = sig; fitWho(); }
        // live strip
        const live = isLive();
        stripEl.hidden = !live;
        if (live) {
          if (!stripBuilt) buildStrip();
          actEl.textContent = activity();
          actEl.title = actEl.textContent;
        }
        // failed / interrupted
        const bad = m.status === "failed" || m.status === "interrupted";
        const msg = bad ? (m.error || (m.status === "interrupted" ? "The worker stopped sending heartbeats before it finished. It was probably closed or crashed. The transcript and flights it recorded are kept below." : "No error text was recorded.")) : "";
        const esig = bad + "|" + msg + "|" + m.status;
        if (esig !== errSig) {
          errSig = esig;
          errEl.hidden = !bad;
          errEl.replaceChildren();
          if (bad) {
            const pre = h("pre", { class: "rd-err-pre", tabindex: "0", text: msg });
            errEl.append(
              h("div", { class: "rd-err-head" },
                h("h2", { class: "brk", html: `${statusHTML(m.status)}` }),
                h("span", { class: "dim", text: m.status === "failed" ? "The worker raised an error and exited." : "The worker is gone and did not report a result." }),
                copyButton(() => msg, "Copy error")),
              pre,
            );
          }
        }
        renderStop();
        renderMore();
      }
      function costHTML(c) {
        const v = costView(c);
        const basis = c && c.basis === "energy" ? "electricity" : c && c.basis === "api" ? "API" : "";
        return `<div class="rd-cost" title="${esc(v.title)}"><dt>Cost${basis ? ` <span class="rd-basis">${basis}</span>` : ""}</dt><dd${v.known ? "" : ' class="dim"'}>${esc(v.text)}</dd></div>`;
      }
      function tick() {
        if (isLive()) {
          const e = fmtDuration(elapsedNow());
          const d = numsEl.querySelector(".rd-elapsed");
          if (d) d.textContent = e;
        }
      }
      function finalElapsed() {
        const d = numsEl.querySelector(".rd-elapsed");
        if (d) d.textContent = fmtDuration(elapsedNow());
      }
      return { update, tick, finalElapsed, settle, statusText: () => statusEl.textContent.trim() };
    })();

    // ------------------------------------------------------------ trace
    const trace = (() => {
      const feed = $(".rd-feed");
      const filtersEl = $(".rd-filters");
      const followBtn = $(".rd-follow");
      const countEl = $(".rd-trace-count");
      const T = {
        n: 0, turns: 0, items: new Map(), fly: [], pending: new Set(),
        counts: { all: 0, reasoning: 0, tools: 0, flights: 0 },
        filter: "all", follow: isLive(), queue: [], pumping: false,
      };
      let flightsByOut = new Map();
      let selectedFlight = null;
      let liveVisible = false;
      let liveParts = null;

      const note = h("div", { class: "rd-feed-note" });
      const liveBox = h("article", { class: "rd-turn rd-livebox", hidden: true });
      feed.append(note, liveBox);

      // filters
      const FILTERS = [["all", "All"], ["reasoning", "Reasoning"], ["tools", "Tools"], ["flights", "Flights"]];
      for (const [id, label] of FILTERS) {
        filtersEl.append(h("button", { type: "button", class: "btn small", "aria-pressed": id === "all" ? "true" : "false", "data-f": id, text: label, onclick: () => setFilter(id) }));
      }
      function setFilter(id) {
        T.filter = id;
        feed.dataset.filter = id;
        for (const b of filtersEl.children) b.setAttribute("aria-pressed", b.dataset.f === id ? "true" : "false");
        updateNote();
        if (T.follow) scrollEnd();
      }

      // follow
      function paintFollow() { followBtn.setAttribute("aria-pressed", T.follow ? "true" : "false"); }
      function scrollEnd() {
        if (disposed) return;
        requestAnimationFrame(() => {
          if (disposed) return;
          feed.scrollTop = feed.scrollHeight;
        });
      }
      followBtn.addEventListener("click", () => { T.follow = !T.follow; paintFollow(); if (T.follow) scrollEnd(); });
      // Only the operator turns Follow off. A scroll event counts as theirs when it follows a wheel, touch,
      // key or pointer press (scrollbar drag) on the feed; a scroll caused by content changing height does not.
      let inputUntil = 0;     // wheel / touch / key / press seen on the feed: its scroll events are the operator's for a moment
      let pressUntil = 0;     // a click or key on the feed (opening a turn, say): do not re-pin under their hands
      let pointerHeld = false;
      const noteInput = () => { inputUntil = performance.now() + 600; };
      const notePress = () => { noteInput(); pressUntil = performance.now() + 1000; };
      const onPointerDown = () => { pointerHeld = true; notePress(); };
      const onPointerUp = () => { pointerHeld = false; };
      const onFeedScroll = () => {
        if (!pointerHeld && performance.now() > inputUntil) return;
        const gap = feed.scrollHeight - feed.scrollTop - feed.clientHeight;
        if (gap > 6 && T.follow) { T.follow = false; paintFollow(); }
        else if (gap < 6 && !T.follow && isLive()) { T.follow = true; paintFollow(); }
      };
      // While Follow is on the feed stays on the last line as content settles (off-screen turns replace their
      // placeholder height when they render) or arrives.
      const repin = () => {
        if (disposed || !T.follow || pointerHeld || performance.now() < pressUntil) return;
        if (feed.scrollHeight - feed.scrollTop - feed.clientHeight > 0) feed.scrollTop = feed.scrollHeight;
      };
      const sizeRO = new ResizeObserver(repin);
      const watchTurns = () => { for (const c of feed.children) sizeRO.observe(c); };
      const turnMO = new MutationObserver(watchTurns);
      sizeRO.observe(feed);
      watchTurns();
      turnMO.observe(feed, { childList: true });
      feed.addEventListener("scroll", onFeedScroll, { passive: true });
      feed.addEventListener("wheel", noteInput, { passive: true });
      feed.addEventListener("touchstart", noteInput, { passive: true });
      feed.addEventListener("touchmove", noteInput, { passive: true });
      feed.addEventListener("keydown", notePress);
      feed.addEventListener("pointerdown", onPointerDown);
      window.addEventListener("pointerup", onPointerUp);
      window.addEventListener("pointercancel", onPointerUp);
      onCleanup(() => {
        sizeRO.disconnect(); turnMO.disconnect();
        feed.removeEventListener("scroll", onFeedScroll);
        feed.removeEventListener("wheel", noteInput);
        feed.removeEventListener("touchstart", noteInput);
        feed.removeEventListener("touchmove", noteInput);
        feed.removeEventListener("keydown", notePress);
        feed.removeEventListener("pointerdown", onPointerDown);
        window.removeEventListener("pointerup", onPointerUp);
        window.removeEventListener("pointercancel", onPointerUp);
      });
      paintFollow();

      function updateNote() {
        const total = T.counts.all;
        let msg = "";
        if (!total && !liveVisible) msg = isLive() || R.meta.status === "queued" || R.meta.status === "starting" ? "Waiting for the first turn. Reasoning, tool calls and their output appear here as they happen." : "This run recorded no messages.";
        else if (T.filter !== "all" && !T.counts[T.filter]) msg = { reasoning: "No reasoning recorded for this run.", tools: "No tool calls yet.", flights: "No test flights flown yet." }[T.filter];
        note.textContent = msg;
        note.hidden = !msg;
        countEl.textContent = total ? `${T.n.toLocaleString()} messages` : "";
      }

      // ---- building blocks
      function textBlock(text, cls) {
        const long = text.length > 800 || text.split("\n").length > 14;
        const box = h("div", { class: "rd-textwrap" });
        const p = h("div", { class: "rd-text " + (cls || "") + (long ? " clamped" : ""), text });
        box.append(p);
        if (long) {
          const b = h("button", { type: "button", class: "btn small quiet rd-more", "aria-expanded": "false", text: "Show all", onclick: () => {
            const open = p.classList.toggle("clamped") === false;
            b.textContent = open ? "Show less" : "Show all";
            b.setAttribute("aria-expanded", open ? "true" : "false");
          } });
          box.append(b);
        }
        return box;
      }

      function preDetails({ cls, label, preview, meta, text, open = false }) {
        const d = h("details", { class: "rd-item " + cls },
          h("summary", null,
            h("span", { class: "rd-chev", html: ICONS.chevron }),
            h("span", { class: "rd-lbl", text: label }),
            preview ? h("span", { class: "rd-prev", text: preview }) : null,
            meta ? h("span", { class: "rd-meta num dim", text: meta }) : null),
        );
        if (open) d.open = true;
        lazyFill(d, () => d.append(h("pre", { class: "rd-pre", text: clip(text) })));
        return d;
      }

      function toolItem(tc) {
        const fn = tc.function || {};
        const name = fn.name || "tool";
        let args = {};
        try { args = JSON.parse(fn.arguments || "{}"); } catch { /* keep raw */ }
        let preview = "";
        let outDir = "";
        let isFly = false;
        if (name === "run_soarsim") {
          preview = `${args.command || ""} ${(args.args || []).join(" ")}`.trim();
          if (args.command === "fly") {
            isFly = true;
            const a = args.args || [];
            const i = a.indexOf("--out");
            outDir = i >= 0 ? normPath(a[i + 1]) : "";
          }
        } else if (name === "read_file" || name === "write_file" || name === "list_files") {
          preview = args.path || ".";
        } else if (name === "run_python") {
          preview = (args.code || "").split("\n").find((l) => l.trim()) || "";
        } else preview = fn.arguments || "";
        const d = h("details", { class: "rd-item it-tool" + (isFly ? " it-fly" : "") });
        const right = h("span", { class: "rd-right" });
        d.append(h("summary", null,
          h("span", { class: "rd-chev", html: ICONS.chevron }),
          h("span", { class: "rd-tname mono", text: name }),
          h("span", { class: "rd-targ mono", text: preview.slice(0, 160) }),
          right));
        const rec = { d, right, name, args, raw: fn.arguments || "", out: null, outPre: null, badge: null, outDir, isFly, btn: null };
        lazyFill(d, () => {
          let inputBlock;
          if (name === "run_python") inputBlock = [h("div", { class: "rd-cap", text: "Python" }), h("pre", { class: "rd-pre code", text: clip(args.code || "") })];
          else if (name === "write_file") inputBlock = [h("div", { class: "rd-cap", text: `Written to ${args.path || "file"} · ${(args.content || "").length.toLocaleString()} characters` }), h("pre", { class: "rd-pre code", text: clip(args.content || "") })];
          else inputBlock = [h("div", { class: "rd-cap", text: "Arguments" }), h("pre", { class: "rd-pre", text: typeof args === "object" && Object.keys(args).length ? JSON.stringify(args, null, 2) : rec.raw })];
          rec.outPre = h("pre", { class: "rd-pre" + (rec.out == null ? " pending" : ""), text: rec.out == null ? pendingText() : clip(rec.out) });
          d.append(h("div", { class: "rd-detail" }, ...inputBlock, h("div", { class: "rd-cap", text: "Output" }), rec.outPre));
        });
        return rec;
      }
      const pendingText = () => (isLive() ? "Waiting for the tool to finish…" : "No output was recorded for this call.");

      function paintBadge(rec) {
        rec.right.querySelector(".rd-badge")?.remove();
        let b;
        if (rec.out == null) {
          if (!isLive()) return;
          b = h("span", { class: "rd-badge run", html: `<i class="pulse" aria-hidden="true"></i>running` });
        } else {
          const m = rec.out.match(/^exit_code=(-?\d+)/);
          if (!m) return;
          const ok = m[1] === "0";
          b = h("span", { class: "rd-badge " + (ok ? "ok" : "err"), html: `${ok ? ICONS.pass : ICONS.fail}<span>${ok ? "exit 0" : "exit " + m[1]}</span>` });
        }
        rec.right.append(b);
        rec.badge = b;
      }

      function setOutput(rec, text) {
        rec.out = text;
        if (rec.outPre) { rec.outPre.className = "rd-pre"; rec.outPre.textContent = clip(text); }
        paintBadge(rec);
      }

      function attachReplay(rec) {
        if (!rec.isFly || rec.btn) return;
        const f = flightsByOut.get(rec.outDir);
        if (!f) return;
        const brk = !!f.structural_failure;
        const dist = `${f.x_land_m.toFixed(1)} m`;
        const windWord = String(f.wind).replace(/_/g, " ");
        const btn = h("button", { type: "button", class: "btn small rd-replay" + (brk ? " brk" : ""), "data-index": f.index, "aria-pressed": f.index === selectedFlight ? "true" : "false", title: `Replay test flight ${f.index} in 3D · ${windWord}`,
          "aria-label": `Replay #${f.index} in 3D, ${windWord}, landed ${dist}${brk ? ", break" : ""}`,
          html: `<span class="rd-rp-l" data-t="Replay #${f.index}">Replay #${f.index}</span>${windMarkSVG(f.wind, 10)}${brk ? `${breakMarkSVG(10)}<span class="rd-rp-b">break</span>` : ""}<b class="rd-rp-d num">${dist}</b>`,
          onclick: (e) => { e.preventDefault(); e.stopPropagation(); callbacks.onReplay(f.index); },
          onkeydown: (e) => e.stopPropagation(), onkeyup: (e) => e.stopPropagation() });
        rec.btn = btn;
        rec.right.prepend(btn);
        markSelectedTurns();
      }

      // the turn that holds the selected flight's fly call gets a rule on its left edge
      function markSelectedTurns() {
        for (const rec of T.fly) rec.turnEl?.classList.toggle("is-flight-selected", !!rec.btn && Number(rec.btn.dataset.index) === selectedFlight);
      }

      // ---- message rendering
      function renderMessage(msg) {
        const idx = T.n++;
        if (msg.role === "tool") {
          const rec = T.items.get(msg.tool_call_id);
          T.pending.delete(msg.tool_call_id);
          if (rec) { setOutput(rec, String(msg.content ?? "")); return null; }
          const el = h("article", { class: "rd-turn orphan has-tools" },
            h("header", { class: "rd-turn-head" }, h("span", { class: "rd-turn-no", text: "Tool result" }), h("span", { class: "dim mono", text: msg.name || "" })),
            h("div", { class: "rd-turn-body" }, preDetails({ cls: "it-tool", label: msg.name || "tool", preview: String(msg.content || "").split("\n")[0].slice(0, 120), text: String(msg.content ?? "") })));
          T.counts.tools++;
          return el;
        }
        if (msg.role === "user") {
          const content = String(msg.content ?? "");
          const el = h("article", { class: "rd-turn user" },
            h("header", { class: "rd-turn-head" }, h("span", { class: "rd-turn-no", text: "Task prompt" }), h("span", { class: "dim", text: `${content.length.toLocaleString()} characters` })),
            h("div", { class: "rd-turn-body" }, preDetails({ cls: "it-user", label: "Brief", preview: content.replace(/\s+/g, " ").slice(0, 140), text: content })));
          return el;
        }
        // assistant
        T.turns++;
        const reasoning = String(msg.reasoning_content || "");
        const content = String(msg.content || "").trim();
        const tcs = msg.tool_calls || [];
        const body = h("div", { class: "rd-turn-body" });
        const el = h("article", { class: "rd-turn assistant", "data-turn": T.turns }, null, body);
        let hasFly = false;
        if (reasoning) {
          body.append(preDetails({ cls: "it-reasoning", label: "Reasoning", preview: reasoning.replace(/\s+/g, " ").slice(0, 160), meta: `${reasoning.length.toLocaleString()} chars`, text: reasoning }));
          el.classList.add("has-reasoning");
          T.counts.reasoning++;
        }
        if (content) {
          const tb = textBlock(content, "it-content");
          tb.classList.add("it-content");
          body.append(tb);
        }
        for (const tc of tcs) {
          const rec = toolItem(tc);
          if (tc.id) T.items.set(tc.id, rec);
          if (tc.id) { T.pending.add(tc.id); }
          body.append(rec.d);
          paintBadge(rec);
          rec.turnEl = el;
          if (rec.isFly) { T.fly.push(rec); hasFly = true; attachReplay(rec); }
        }
        if (tcs.length) { el.classList.add("has-tools"); T.counts.tools++; }
        if (hasFly) { el.classList.add("has-fly"); T.counts.flights++; }
        if (!reasoning && !content && !tcs.length) body.append(h("div", { class: "dim", text: "Empty response." }));
        el.insertBefore(h("header", { class: "rd-turn-head" },
          h("span", { class: "rd-turn-no", title: tcs.length ? `${tcs.length} tool call${tcs.length > 1 ? "s" : ""}` : "response", html: `<span class="rd-sr">Turn </span>${String(T.turns).padStart(2, "0")}` }),
          h("span", { class: "dim num rd-sr", text: tcs.length ? `${tcs.length} tool call${tcs.length > 1 ? "s" : ""}` : "response" })), body);
        return el;
      }

      function pump(budgetMs = 10) {
        T.pumping = false;
        const t0 = performance.now();
        const frag = document.createDocumentFragment();
        let any = false;
        while (T.queue.length && performance.now() - t0 < budgetMs) {
          const m = T.queue.shift();
          const node = renderMessage(m);
          T.counts.all++;
          if (node) { frag.append(node); any = true; }
        }
        if (any) feed.insertBefore(frag, liveBox);
        updateNote();
        if (T.queue.length) { T.pumping = true; requestAnimationFrame(() => !disposed && pump(12)); }
        else { for (const rec of T.fly) attachReplay(rec); }
        if (T.follow) scrollEnd();
      }

      function append(start, list) {
        if (start > T.n + T.queue.length) { callbacks.onGap(); return; }
        const have = T.n + T.queue.length;
        const fresh = start < have ? list.slice(have - start) : list;
        if (!fresh.length) return;
        T.queue.push(...fresh);
        R.msgCount = have + fresh.length;
        if (!T.pumping) pump(T.queue.length > 40 ? 12 : 40);
      }

      function reset(list) {
        for (const n of [...feed.querySelectorAll(":scope > .rd-turn:not(.rd-livebox)")]) n.remove();
        T.n = 0; T.turns = 0; T.items.clear(); T.fly = []; T.pending.clear(); T.queue = [];
        T.counts = { all: 0, reasoning: 0, tools: 0, flights: 0 };
        append(0, list);
      }

      // ---- live block
      function buildLive() {
        liveBox.innerHTML = `<header class="rd-turn-head"><span class="rd-turn-no"><i class="pulse" aria-hidden="true"></i><span class="rd-live-title"></span></span><span class="num rd-live-phase"></span></header>
          <div class="rd-turn-body">
            <details class="rd-item it-reasoning rd-live-reasoning" open hidden><summary><span class="rd-chev">${ICONS.chevron}</span><span class="rd-lbl">Reasoning, streaming</span><span class="rd-meta num dim"></span></summary><pre class="rd-pre"></pre></details>
            <div class="rd-text rd-live-content" hidden></div>
            <div class="rd-live-tool mono" hidden></div>
            <div class="rd-live-wait dim" hidden></div>
          </div>`;
        liveParts = {
          title: liveBox.querySelector(".rd-live-title"), phase: liveBox.querySelector(".rd-live-phase"),
          rd: liveBox.querySelector(".rd-live-reasoning"), rdPre: liveBox.querySelector(".rd-live-reasoning pre"), rdMeta: liveBox.querySelector(".rd-live-reasoning .rd-meta"),
          content: liveBox.querySelector(".rd-live-content"), tool: liveBox.querySelector(".rd-live-tool"), wait: liveBox.querySelector(".rd-live-wait"),
        };
      }
      function updateLive() {
        const m = R.meta;
        const active = isLive() && ["thinking", "responding", "tool_running", "evaluating"].includes(m.phase);
        if (active && !liveParts) buildLive();
        if (active !== liveVisible) { liveVisible = active; liveBox.hidden = !active; updateNote(); }
        if (!active) { return; }
        const p = liveParts;
        p.title.textContent = m.phase === "evaluating" ? "Scoring" : `Turn ${String(Math.max(m.turn, T.turns)).padStart(2, "0")} · live`;
        p.phase.textContent = { thinking: "thinking", responding: "responding", tool_running: "tool running", evaluating: "evaluating" }[m.phase];
        const sr = m.streaming_reasoning || "";
        p.rd.hidden = !sr;
        if (sr && p.rdPre.dataset.n !== String(sr.length)) {
          const stick = p.rdPre.scrollHeight - p.rdPre.scrollTop - p.rdPre.clientHeight < 24;
          p.rdPre.textContent = sr;
          p.rdPre.dataset.n = String(sr.length);
          p.rdMeta.textContent = `${sr.length.toLocaleString()} chars`;
          if (stick) p.rdPre.scrollTop = p.rdPre.scrollHeight;
        }
        const sc = m.streaming_content || "";
        p.content.hidden = !sc;
        if (sc && p.content.textContent !== sc) p.content.textContent = sc;
        const tool = m.phase === "tool_running" && m.active_tool;
        p.tool.hidden = !tool;
        if (tool) p.tool.textContent = `Running ${m.active_tool}(${m.active_tool_args || ""})`;
        const waiting = m.phase === "evaluating" ? "Flying the 20 held-out seeds. The scorecard appears in the dock when it finishes." : m.phase === "thinking" && !sr ? "The model is thinking. Nothing has streamed yet." : "";
        p.wait.hidden = !waiting;
        p.wait.textContent = waiting;
        if (T.follow) scrollEnd();
      }

      const callbacks = { onReplay: () => {}, onGap: () => {} };
      return {
        callbacks, append, reset, updateLive, updateNote,
        setFlights(flights) {
          flightsByOut = new Map(flights.map((f) => [normPath(f.out_dir), f]));
          for (const rec of T.fly) attachReplay(rec);
          updateNote();
        },
        setSelected(idx) {
          selectedFlight = idx;
          for (const rec of T.fly) if (rec.btn) rec.btn.setAttribute("aria-pressed", Number(rec.btn.dataset.index) === idx ? "true" : "false");
          markSelectedTurns();
        },
        refreshPending() { for (const id of T.pending) { const rec = T.items.get(id); if (rec) { paintBadge(rec); if (rec.outPre && rec.out == null) rec.outPre.textContent = pendingText(); } } },
        count: () => T.n + T.queue.length,
      };
    })();

    // ------------------------------------------------------------ viewport + plate
    const vtabs = makeTablist($(".rd-vtabs"), [{ id: "model", label: "Model" }, { id: "replay", label: "Replay" }, { id: "exposure", label: "Long exposure" }],
      { label: "Viewport mode", onSelect: (id) => chooseView(id), panelId: () => "rd-stage", idPrefix: "rd-tab-v",
        onMark: (id, b) => $(".rd-stage").setAttribute("aria-labelledby", b.id) });
    $(".rd-stage").id = "rd-stage";
    vtabs.select("model", false, true);

    let plate = null;
    let plateReady = false;
    const hud = $(".rd-hud");
    const stageNote = $(".rd-stage-note");
    const vctl = $(".rd-vctl");
    const vbar = $(".rd-vbar");
    const playBar = $(".rd-play");
    const fstrip = $(".rd-fstrip");
    const fslabel = $(".rd-fs-label");
    const fscroll = $(".rd-fs-list");
    const fswrap = $(".rd-fs-wrap");
    const fscueS = $(".rd-fs-cue[data-side=start]"), fscueE = $(".rd-fs-cue[data-side=end]");

    // playback bar
    playBar.innerHTML = `
      <button type="button" class="btn quiet rd-ico rd-playbtn" aria-label="Pause" title="Pause (space)"></button>
      <button type="button" class="btn quiet rd-ico rd-restart" aria-label="Restart flight" title="Restart">${ICONS.restart}</button>
      <label class="rd-speed"><span class="rd-sr">Playback speed</span><select class="select rd-speedsel" aria-label="Playback speed"><option value="0.25">0.25×</option><option value="0.5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option></select></label>
      <span class="rd-scrubw"><input type="range" class="rd-scrub" min="0" max="1" step="1" value="0" aria-label="Flight timeline"></span>
      <span class="rd-time num"></span>`;
    const playBtn = playBar.querySelector(".rd-playbtn");
    const scrub = playBar.querySelector(".rd-scrub");
    const timeEl = playBar.querySelector(".rd-time");
    playBtn.addEventListener("click", () => plate && plate.toggle());
    playBar.querySelector(".rd-restart").addEventListener("click", () => plate && plate.restart());
    playBar.querySelector(".rd-speedsel").addEventListener("change", (e) => plate && plate.setSpeed(e.target.value));
    // the played part of the track follows the value (drawn by the wrapper, see .rd-scrubw)
    // Each write is made only when its value differs from the last one written, so a paused replay costs no DOM writes.
    let lastP = null, lastVT = null, lastTime = null;
    const paintScrub = () => {
      const mx = Number(scrub.max) || 1;
      const pv = String(Math.min(1, Math.max(0, Number(scrub.value) / mx)));
      if (pv !== lastP) { lastP = pv; scrub.parentNode.style.setProperty("--p", pv); }
      // the same two numbers as the readout beside it, in words: "2.94 of 5.02 seconds"
      const rep = plate && plate.getState().replay;
      if (rep && rep.frames.length) {
        const f = rep.frames[Math.min(Math.max(0, Number(scrub.value) || 0), rep.frames.length - 1)];
        const vt = `${f.t.toFixed(2)} of ${rep.frames[rep.frames.length - 1].t.toFixed(2)} seconds`;
        if (vt !== lastVT) { lastVT = vt; scrub.setAttribute("aria-valuetext", vt); }
      } else if (lastVT !== null) { lastVT = null; scrub.removeAttribute("aria-valuetext"); }
    };
    scrub.addEventListener("input", () => { paintScrub(); plate && plate.seek(Number(scrub.value)); });

    function seg(label, items, onPick) {
      const g = h("div", { class: "rd-seg", role: "group", "aria-label": label });
      for (const [id, text] of items) g.append(h("button", { type: "button", class: "btn small", "data-k": `cam:${id}`, "aria-pressed": "false", text, onclick: () => onPick(id) }));
      return g;
    }
    function paintControls() {
      const st = plate ? plate.getState() : { camera: "chase", autoRotate: false, wind: true, playing: false, frameCount: 0 };
      const view = vtabs.current();
      if (vctl.dataset.view !== view) {
        vctl.dataset.view = view;
        vctl.replaceChildren();
        // Tools give up their words as the column narrows (container query on .rd-viz); the name stays in aria-label and title.
        const tool = (cls, text, icon, extra) => h("button", { type: "button", class: `btn small rd-tool ${cls}`, "aria-label": text, title: text, html: `${icon}<span class="rd-lbl">${extra && extra["aria-pressed"] ? `<span class="rd-mark" aria-hidden="true"></span>` : ""}${text}</span>`, ...extra });
        vbar.dataset.view = view;
        const reset = () => tool("rd-reset", "Reset view", ICONS.reset, { onclick: () => plate && plate.resetView() });
        if (view === "model") {
          vctl.append(tool("rd-rotate", "Auto-rotate", ICONS.rotate, { "data-k": "autorotate", "aria-pressed": "false", onclick: () => plate && plate.setAutoRotate(!plate.getState().autoRotate) }), reset());
        } else if (view === "replay") {
          vctl.append(
            seg("Camera", [["chase", "Chase"], ["orbit", "Orbit"], ["side", "Side"], ["top", "Top"]], (id) => plate && plate.setCamera(id)),
            tool("rd-wind", "Wind", ICONS.wind, { "data-k": "wind", "aria-pressed": "false", onclick: () => plate && plate.setWind(!plate.getState().wind) }),
            reset());
        } else vctl.append(reset());
      }
      for (const b of vctl.querySelectorAll("[data-k]")) {
        const k = b.dataset.k;
        const on = k === "autorotate" ? st.autoRotate : k === "wind" ? st.wind : k.startsWith("cam:") ? st.camera === k.slice(4) : false;
        b.setAttribute("aria-pressed", on ? "true" : "false");
      }
      playBar.hidden = view === "model" || !(st.frameCount > 0);
      const icon = st.playing ? ICONS.pause : ICONS.play;
      if (playBtn.dataset.icon !== String(st.playing)) {
        playBtn.dataset.icon = String(st.playing);
        playBtn.innerHTML = icon;
      }
      playBtn.setAttribute("aria-label", st.playing ? "Pause" : "Play");
      playBtn.title = st.playing ? "Pause (space)" : "Play (space)";
      scrub.max = String(Math.max(0, (st.frameCount || 1) - 1));
      paintScrub();
      paintStageNote();
    }
    function paintStageNote() {
      const view = vtabs.current();
      let msg = "";
      if (view !== "model" && !R.flights.length) msg = "No test flights yet. Replay and Long exposure fill in as the run flies them.";
      else if (view === "model" && !(R.design && R.design.exists && R.design.mesh)) msg = R.design && R.design.exists ? "design.yaml does not describe a glider yet." : "No design.yaml yet.";
      else if (plate && plate.getState().loading) msg = "Loading flight…";
      stageNote.textContent = msg;
      stageNote.hidden = !msg;
    }

    function chooseView(id) {
      if (!plate) { paintControls(); paintHud(); return; }
      if (id !== "model" && !plate.getState().replay && R.flights.length) {
        const target = lastFlight().index;
        plate.showFlight(target, { view: id });
        R.userPickedFlight = false;
        vtabs.select(id, false, true);
        paintControls(); paintHud();
        return;
      }
      plate.setView(id);
      paintControls(); paintHud();
    }
    const lastFlight = () => R.flights[R.flights.length - 1];

    function selectFlight(index, { fromUser = true } = {}) {
      if (fromUser) R.userPickedFlight = true;
      if (!plate) return;
      const view = vtabs.current();
      const opts = fromUser ? (view === "model" ? { view: "replay" } : { view }) : { keepView: true };
      plate.showFlight(index, opts).then((p) => {
        if (!p || disposed) return;
        if (fromUser && view === "model") vtabs.select("replay", false, true);
        syncSelected();
      });
      if (fromUser && view === "model") vtabs.select("replay", false, true);
      paintControls();
    }

    // HUD
    // `core` names the rows that stay when the stage is too small to spare the room (hud[data-compact]); omit it and every row is core.
    function hudRows(rows, core, live) {
      return rows.map(([k, v, cls]) => `<div class="rd-hud-row${!core || core.includes(k) ? " core" : ""}"><dt>${esc(k)}</dt><dd class="${live ? "" : cls || ""}">${live ? "" : v}</dd></div>`).join("");
    }
    // Decided by the stage's own size, not the window's.
    const stageEl = $(".rd-stage");
    const hudFit = () => { hud.dataset.compact = stageEl.clientHeight < 420 || stageEl.clientWidth < 520 ? "1" : ""; };
    const hudRO = new ResizeObserver(hudFit);
    hudRO.observe(stageEl);
    hudFit();
    onCleanup(() => hudRO.disconnect());
    // The rows are built once per structure. In the Replay view the values change on every frame, so those rows
    // (`live`) carry plain text and only the text nodes whose string changed are written; the other views are static
    // and rebuild when any of their content changes, as before.
    let hudSig = "";
    let hudCells = [];
    function hudRender(rows, core, tail, live) {
      const sig = `${live ? "L" : "S"}|${core ? core.join(",") : "*"}|${tail}|${rows.map(([k, v, c]) => (live ? k : `${k}\u0001${v}\u0001${c || ""}`)).join("\u0002")}`;
      if (sig !== hudSig) {
        hudSig = sig;
        hud.innerHTML = `<dl>${hudRows(rows, core, live)}${tail}</dl>`;
        hudCells = live ? [...hud.querySelectorAll(".rd-hud-row dd")].map((dd) => { const t = document.createTextNode(""); dd.append(t); return { dd, t, cls: "" }; }) : [];
      }
      if (live) {
        rows.forEach(([, v, c], i) => {
          const cell = hudCells[i];
          if (cell.t.data !== v) cell.t.data = v;
          if (cell.cls !== (c || "")) { cell.cls = c || ""; cell.dd.className = cell.cls; }
        });
      }
    }
    function paintHud() {
      const view = vtabs.current();
      const st = plate ? plate.getState() : null;
      let html = "";
      let tail = "";   // static views only: markup that follows the <dl>
      let live = null;
      if (view !== "model" && !R.flights.length) {
        html = hudRows([["Test flights", "None yet"]]);
      } else if (view === "replay" && st && st.replay && st.replay.frames.length) {
        const rep = st.replay, f = rep.frames[Math.min(st.frameIdx, rep.frames.length - 1)];
        const stress = f.peak_stress_ratio >= 1 ? "brk" : "";
        live = [
          ["Flight", `#${rep.index} ${String(rep.wind).replace(/_/g, " ")}`],
          ["t", `${f.t.toFixed(2)} s`],
          ["x / y / z", `${f.x.toFixed(2)} / ${f.y.toFixed(2)} / ${f.z.toFixed(2)} m`],
          ["Airspeed", `${f.airspeed.toFixed(2)} m/s`],
          ["alpha / beta", [f.alpha_deg, f.beta_deg].map(v => v == null ? "—" : `${v.toFixed(1)}°`).join(" / ")],
          ["Roll / pitch / yaw", `${f.roll_deg.toFixed(0)}° / ${f.pitch_deg.toFixed(0)}° / ${f.yaw_deg.toFixed(0)}°`],
          ["Load / stress", `${f.load_factor_g.toFixed(2)} g / ${(f.peak_stress_ratio * 100).toFixed(0)}%`, stress],
          // Flights logged before airframes were recorded can only be shown with the current design.
          ["Airframe", rep.airframe_source === "flight_record" ? "as flown" : "current design\n(not recorded for this flight)", rep.airframe_source === "flight_record" ? "" : "note"],
          ...(rep.termination && rep.termination !== "ground_contact" ? [["Ended", String(rep.termination).replace(/_/g, " "), "brk"]] : []),
        ];
      } else if (view === "exposure") {
        const sel = st && st.flightIndex != null ? R.flights.find((f) => f.index === st.flightIndex) : null;
        const ref = R.paths && R.paths.reference;
        const rows = [["Test flights", `${R.flights.length}`]];
        if (R.flights.length) {
          const best = R.flights.reduce((m, f) => (f.x_land_m > m.x_land_m ? f : m), R.flights[0]);
          rows.push(["Best", `${best.x_land_m.toFixed(1)} m · #${best.index}`]);
        }
        if (ref && ref.primary_score_m != null) rows.push([`${esc(ref.name)}`, `${ref.primary_score_m.toFixed(2)} m`]);
        if (sel) {
          rows.push(["Playing", `#${sel.index} ${esc(String(sel.wind).replace(/_/g, " "))}`]);
          // Only a ground contact is a landing; a flight cut off by the time limit or a solver failure is not.
          const notLanded = sel.termination && sel.termination !== "ground_contact";
          rows.push([notLanded ? "Reached" : "Landed", `${sel.x_land_m.toFixed(2)} m`]);
          if (notLanded) rows.push(["Ended", esc(String(sel.termination).replace(/_/g, " ")), "brk"]);
          rows.push(["Peak stress", `${(sel.peak_stress_ratio * 100).toFixed(0)}%`]);
          rows.push(["Break", sel.structural_failure ? esc(String(sel.break_component || "yes").replace(/^surface:/, "").replace(/:/g, " ")) : "none", sel.structural_failure ? "brk" : ""]);
        }
        html = hudRows(rows, R.flights.length ? ["Best", "Playing", "Landed", "Reached", "Ended"] : null);
      } else {
        const d = R.design;
        if (!d || !d.exists) html = hudRows([["Design", "No design.yaml yet"]]);
        else {
          // the error text is a sibling of the <dl>, not a child of it (a bare div is not valid inside a dl)
          tail = !d.valid && d.errors && d.errors.length ? `<div class="rd-hud-err">${esc(d.errors.slice(0, 2).join("; "))}</div>` : "";
          html = hudRows([
            ["Design", esc(d.name || "unnamed")],
            ["Static check", d.valid ? `${ICONS.pass} passed` : `${ICONS.fail} failed`, d.valid ? "ok" : "brk"],
            ["Mass", d.mass_kg != null ? `${(d.mass_kg * 1000).toFixed(1)} g` : "—"],
            ["v_max", d.v_max_mps != null ? `${d.v_max_mps.toFixed(1)} m/s` : "—"],
            ["Span", d.span_m != null ? `${d.span_m.toFixed(2)} m` : "—"],
            ["Length", d.length_m != null ? `${d.length_m.toFixed(2)} m` : "—"],
            ["CG x", (d.cg_frame_m || d.cg_m) ? `${((d.cg_frame_m || d.cg_m)[0] * 1000).toFixed(1)} mm` : "—"],
            ["Launch", d.launch ? `${d.launch.speed_mps.toFixed(1)} m/s @ ${d.launch.elevation_deg.toFixed(1)}°` : "—"],
          ], ["Design", "Static check", "Mass"]);
        }
      }
      if (live) hudRender(live, ["Flight", "t", "Airspeed", "Ended"], "", true);
      else if (html + "\u0003" + tail !== hudSig) { hudSig = html + "\u0003" + tail; hud.innerHTML = `<dl>${html}</dl>${tail}`; hudCells = []; }
    }

    // flight strip
    let stripSig = "";
    function paintStrip() {
      const sig = JSON.stringify(R.flights.map((f) => [f.index, f.wind, f.x_land_m, f.structural_failure]));
      if (sig !== stripSig) {
        stripSig = sig;
        fscroll.replaceChildren();
        chipM = null;
        if (!R.flights.length) {
          fslabel.textContent = "Test flights";
          fscroll.append(h("span", { class: "dim", text: "None yet. Each one appears here when it lands." }));
        } else {
          // the break count sits in the pinned label (plain text; the comma is for screen readers)
          const nb = R.flights.filter((f) => f.structural_failure).length;
          fslabel.innerHTML = `Test flights ${R.flights.length}` + (nb ? `<span class="rd-sr">, </span><span class="rd-fs-brk">${breakMarkSVG(10)}<span><span class="num">${nb}</span> break${nb === 1 ? "" : "s"}</span></span>` : "");
          for (const f of R.flights) {
            const brk = f.structural_failure;
            fscroll.append(h("button", { type: "button", class: "rd-chip" + (brk ? " brk" : ""), "data-index": f.index, "aria-pressed": "false",
              title: `Test flight ${f.index}, ${String(f.wind).replace(/_/g, " ")}, landed ${f.x_land_m.toFixed(2)} m${brk ? `, break${f.break_component ? " at " + f.break_component : ""}` : ""}. Replay it.`,
              html: `${windMarkSVG(f.wind, 10)}<span class="num">${f.index}</span><span class="dim">${esc(String(f.wind).replace(/_/g, " "))}</span><b class="num">${f.x_land_m.toFixed(1)}</b>${brk ? breakMarkSVG(10) + `<span class="rd-sr">break</span>` : ""}`,
              onclick: () => selectFlight(f.index) }));
          }
          measureFull();
          applyDense(fullW > fscroll.clientWidth + 1);
        }
      }
      syncSelected();
      paintStripEdges();
    }
    // Dense chips: when the chips do not all fit at full size the wind word is visually hidden (still in the accessible name).
    // The decision compares the chips' natural FULL-size width (measured with the word showing, cached) to the list's width, which does not
    // depend on the chips, so it cannot flip back and forth. Re-decided on resize and whenever a flight is added.
    let fullW = 0, dense = false, chipM = null;
    function applyDense(on) {
      if (on === dense && fscroll.classList.contains("dense") === on) return;
      dense = on;
      fscroll.classList.toggle("dense", on);
      for (const w of fscroll.querySelectorAll(".rd-chip .dim")) w.classList.toggle("rd-sr", on);
      chipM = null;
    }
    function measureFull() {
      const was = dense;
      applyDense(false);
      const last = fscroll.lastElementChild;
      fullW = last && last.classList.contains("rd-chip") ? last.offsetLeft + last.offsetWidth : 0;
      applyDense(was);
    }
    document.fonts && document.fonts.ready.then(() => { if (!disposed && fscroll.querySelector(".rd-chip")) { cueW1 = 0; measureFull(); applyDense(fullW > fscroll.clientWidth + 1); restStrip(false); paintStripEdges(); } });
    // Cues for the chips scrolled out of sight: an opaque cell over each edge that has some, with the count (a count only; which one broke is for the chips and the chart).
    // A cell is its content wide at least (cueNeed) and grows to the next chip edge, so a chip beside a cue is always whole. Chip geometry is cached; scrolling only reads scrollLeft.
    // edges(s) is the one description of what the strip shows at scroll position s; the painter, the resting rule and the focus rule all read it.
    // Fractional edges from the rects (offsetWidth rounds, which could leave a chip a fraction of a pixel under a cell); .w is the list's own width.
    const metrics = () => {
      if (chipM) return chipM;
      const lr = fscroll.getBoundingClientRect(), s = fscroll.scrollLeft;
      chipM = [...fscroll.querySelectorAll(".rd-chip")].map((c) => { const r = c.getBoundingClientRect(); return { l: r.left - lr.left + s, r: r.right - lr.left + s }; });
      chipM.w = lr.width;
      return chipM;
    };
    const CHEV = (d) => `<svg class="rd-fs-chev" width="6" height="10" viewBox="0 0 6 10" aria-hidden="true"><path d="${d}" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
    const cueHTML = (side, n) => side === "start" ? `${CHEV("M5 1L1 5l4 4")}<span class="num">${n}</span>` : `<span class="num">${n}</span>${CHEV("M1 1l4 4-4 4")}`;
    // The natural width of a cell for a one- and a two-digit count, measured once (the font decides it; re-measured when fonts arrive).
    let cueW1 = 0, cueW2 = 0, cueSig = "";
    function measureCue() {
      const was = [fscueS.hidden, fscueS.style.width, fscueS.innerHTML];
      fscueS.hidden = false; fscueS.style.width = "auto";
      fscueS.innerHTML = cueHTML("start", 1); cueW1 = Math.ceil(fscueS.offsetWidth);
      fscueS.innerHTML = cueHTML("start", 10); cueW2 = Math.ceil(fscueS.offsetWidth);
      fscueS.hidden = was[0]; fscueS.style.width = was[1]; fscueS.innerHTML = was[2];
      cueSig = "";
    }
    const cueNeed = (n) => { if (!cueW1) measureCue(); return cueW1 + (String(n).length - 1) * (cueW2 - cueW1); };
    const EPS = 0.05;   // sub-pixel slack in the geometry above
    function edges(s) {
      const m = metrics(), cw = m.w, n = m.length;
      let L = 0, wl = 0, R = 0, wr = 0;
      if (n && s > 1) {
        let i = 0;
        while (i < n && m[i].l < s + cueNeed(i) - EPS) i++;
        L = i; wl = i < n ? Math.max(cueNeed(i), Math.ceil(m[i].l - s)) : cueNeed(i);
      }
      if (n && m[n - 1].r > s + cw + 1) {
        let j = n - 1;
        while (j >= 0 && m[j].r > s + cw - cueNeed(n - 1 - j) + EPS) j--;
        R = n - 1 - j; wr = j >= 0 ? Math.max(cueNeed(R), Math.ceil(s + cw - m[j].r)) : cueNeed(R);
      }
      return { L, wl, R, wr, lo: s + (L ? wl : 0), hi: s + cw - (R ? wr : 0) };
    }
    function paintStripEdges() {
      const e = edges(fscroll.scrollLeft);
      const sig = `${e.L}|${e.wl}|${e.R}|${e.wr}`;
      if (sig === cueSig) return;
      cueSig = sig;
      const paint = (el, side, n, w) => {
        el.hidden = !n;
        if (!n) { el.innerHTML = ""; return; }
        el.style.width = w + "px";
        el.innerHTML = cueHTML(side, n);
      };
      paint(fscueS, "start", e.L, e.wl);
      paint(fscueE, "end", e.R, e.wr);
    }
    let edgeRaf = 0;
    fscroll.addEventListener("scroll", () => { if (!edgeRaf) edgeRaf = requestAnimationFrame(() => { edgeRaf = 0; paintStripEdges(); }); }, { passive: true });
    onCleanup(() => { if (edgeRaf) cancelAnimationFrame(edgeRaf); });
    // The cells overlay the list, so a wheel or trackpad scroll over one is forwarded to the list (they stay inert for clicks: a click must not reach a chip hidden under a cell).
    const cueWheel = (e) => {
      const d = (Math.abs(e.deltaX) >= Math.abs(e.deltaY) ? e.deltaX : e.deltaY) * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? fscroll.clientWidth : 1);
      const before = fscroll.scrollLeft;
      fscroll.scrollLeft = before + d;
      if (fscroll.scrollLeft !== before) e.preventDefault();   // at either end the page keeps the gesture
    };
    for (const c of [fscueS, fscueE]) { c.addEventListener("wheel", cueWheel, { passive: false }); onCleanup(() => c.removeEventListener("wheel", cueWheel)); }
    // Placing a chip: when the chips overflow, the chip is always completely visible between the cues. If it is not, the list scrolls so it is centred
    // (clamped, so the last chip ends flush with the right edge: no blank tail). One rule for the selected chip (restStrip) and a chip that takes focus.
    // Among the scroll positions that show it whole, prefer one that is near the centred one and leaves the least empty room in the cells: a chip edge
    // sits exactly beside a cell's content, so any spare room falls in the cell at the other end (or nowhere, at the ends of the list).
    function placeChip(c, force) {
      const m = metrics(), cw = m.w;
      if (!cw || !m.length) return;
      if (m[m.length - 1].r <= cw + 1) { if (fscroll.scrollLeft) fscroll.scrollLeft = 0; return; }
      if (!c) return;
      const max = fscroll.scrollWidth - fscroll.clientWidth, s = fscroll.scrollLeft;
      const cr = c.getBoundingClientRect(), lr = fscroll.getBoundingClientRect();
      const l = cr.left - lr.left + s, r = cr.right - lr.left + s;
      if (!force) { const e = edges(s); if (l >= e.lo - EPS && r <= e.hi + EPS) return; }
      const mid = Math.max(0, Math.min(max, Math.round((l + r) / 2 - cw / 2)));
      let best = mid, bestCost = Infinity;
      const cands = [mid, 0, max];   // whole pixels, rounded away from the cell so a chip is never a fraction under it
      m.forEach((k, i) => cands.push(Math.ceil(k.l - cueNeed(i)), Math.floor(k.r + cueNeed(m.length - 1 - i) - cw)));
      for (let t of cands) {
        t = Math.max(0, Math.min(max, t));
        const e = edges(t);
        if (l < e.lo - EPS || r > e.hi + EPS) continue;
        const spare = (e.L ? e.wl - cueNeed(e.L) : 0) + (e.R ? e.wr - cueNeed(e.R) : 0);
        const cost = Math.abs(t - mid) + spare;
        if (cost < bestCost) { bestCost = cost; best = t; }
      }
      fscroll.scrollLeft = best;
      paintStripEdges();
    }
    const restStrip = (force) => placeChip(fscroll.querySelector(`.rd-chip[aria-pressed="true"]`), force);
    const stripFocus = (e) => { const c = e.target.closest && e.target.closest(".rd-chip"); if (c) placeChip(c, false); };
    fscroll.addEventListener("focusin", stripFocus);
    onCleanup(() => fscroll.removeEventListener("focusin", stripFocus));
    const stripRO = new ResizeObserver(() => { chipM = null; if (fscroll.querySelector(".rd-chip")) applyDense(fullW > fscroll.clientWidth + 1); restStrip(false); paintStripEdges(); });
    stripRO.observe(fscroll);
    onCleanup(() => stripRO.disconnect());
    function syncSelected() {
      const idx = plate ? plate.getState().flightIndex : null;
      let changed = false;
      for (const c of fscroll.querySelectorAll(".rd-chip")) {
        const on = Number(c.dataset.index) === idx;
        c.setAttribute("aria-pressed", on ? "true" : "false");
        if (!on) c._seen = null;
        else if (c._seen !== idx) { c._seen = idx; changed = true; }
      }
      if (changed) restStrip(false);
      trace.setSelected(idx);
      progression.update({ selected: idx });
    }

    // ------------------------------------------------------------ dock
    const dock = (() => {
      const host = $(".rd-dtabs");
      const tabs = makeTablist(host, [{ id: "progression", label: "Flight progression" }, { id: "telemetry", label: "Flight telemetry" }, { id: "scorecard", label: "Scorecard" }, { id: "yaml", label: "design.yaml" }],
        { label: "Dock", panelId: (id) => `rd-p-${id}`, idPrefix: "rd-tab-d", onSelect: (id) => {
          // If the four tabs ever outgrow the bar they scroll; the chosen one is kept in view.
          const b = tabs.button(id);
          if (b && host.scrollWidth > host.clientWidth + 1) {
            const hb = host.getBoundingClientRect(), bb = b.getBoundingClientRect();
            if (bb.left < hb.left) host.scrollLeft += bb.left - hb.left;
            else if (bb.right > hb.right) host.scrollLeft += bb.right - hb.right;
          }
          for (const p of root.querySelectorAll(".rd-panel")) p.hidden = p.id !== `rd-p-${id}`;
          if (id === "progression") progression.resize();
          if (id === "telemetry") tele.resize();
          if (id === "scorecard") drawLandingRule();
        } });
      tabs.select("progression", false, true);
      return { tabs };
    })();
    const progression = createProgression($("#rd-p-progression"), { onSelect: (i) => selectFlight(i) });
    const tele = createTelemetry($("#rd-p-telemetry"), { onSeek: (i) => plate && plate.seek(i) });
    onCleanup(() => { progression.dispose(); tele.dispose(); });

    // yaml
    const yamlPanel = $("#rd-p-yaml");
    const yamlPre = h("pre", { class: "rd-yaml", tabindex: "0", "aria-label": "design.yaml" });
    yamlPanel.append(h("div", { class: "rd-yaml-bar" }, h("span", { class: "dim", text: "design.yaml as the agent last wrote it" }), copyButton(() => yamlPre.textContent, "Copy")), yamlPre);
    function paintYaml() {
      const t = (R.design && R.design.yaml_text) || "";
      if (yamlPre.dataset.sig !== String(t.length) + t.slice(0, 40)) {
        yamlPre.dataset.sig = String(t.length) + t.slice(0, 40);
        yamlPre.textContent = t || "";
        yamlPre.classList.toggle("empty", !t);
        if (!t) yamlPre.textContent = "No design.yaml has been written yet.";
      }
    }

    // scorecard
    const scPanel = $("#rd-p-scorecard");
    let lrObserver = null;
    function drawLandingRule() {
      const host = scPanel.querySelector(".rd-lr");
      const sc = R.scorecard;
      if (!host || !sc || !sc.seed_results) return;
      const w = Math.max(200, Math.floor(host.clientWidth));
      const compactRule = scPanel.clientWidth < 640;   // summary band of a narrow panel: the rule is 10px shorter (see run.css)
      if (!host.clientWidth) return;   // panel hidden: the dock's onSelect redraws when the tab is shown
      host.innerHTML = landingRuleSVG(sc.seed_results, { score: sc.valid ? sc.primary_score_m : null, reference: R.paths && R.paths.reference ? R.paths.reference.primary_score_m : null, width: w, height: compactRule ? 44 : 54, compact: compactRule });
    }
    let scSig = "";
    function paintScorecard() {
      const sc = R.scorecard;
      const links = R.evalReplays;
      const sig = JSON.stringify([sc && sc.primary_score_m, sc && sc.seed_results && sc.seed_results.length, links.length, sc && sc.valid, R.paths && R.paths.reference]);
      if (sig === scSig) return;
      scSig = sig;
      if (lrObserver) { lrObserver.disconnect(); lrObserver = null; }
      if (!sc) {
        const st = R.meta.status;
        scPanel.innerHTML = `<div class="rd-empty"><h3>Held-out scores are not in yet</h3><p class="dim">${st === "failed" || st === "stopped" || st === "interrupted" ? `This run ${st === "failed" ? "failed" : st === "stopped" ? "was stopped" : "was interrupted"} before the 20 held-out seeds were flown, so there is no primary score.` : "The 20 held-out wind seeds are flown when the run submits or finishes. The scorecard appears here by itself."}</p></div>`;
        return;
      }
      if (!sc.valid) {
        scPanel.innerHTML = `<div class="rd-empty"><h3 class="brk">The final design was not valid</h3><p class="dim">No primary score was recorded.</p><pre class="rd-pre">${esc((sc.validation_errors || []).join("\n") || "No detail recorded.")}</pre></div>`;
        return;
      }
      const rows = (sc.seed_results || []).map((r, i) => `<tr${r.structural_failure ? ' class="brk"' : ""}>
          <td class="n">${i + 1}</td><td class="mono">${esc(r.name)}</td><td>${esc(String(r.regime).replace(/_/g, " "))}</td>
          <td class="n">${fmtMetres(r.x_land_m)}</td><td class="n c-drift">${fmtMetres(r.y_land_m)}</td><td class="n">${Number(r.flight_time_s).toFixed(2)} s</td>
          <td class="n">${(Number(r.peak_stress_ratio) * 100).toFixed(0)}%</td>
          <td>${r.structural_failure ? `${breakMarkSVG(10)}<span class="brk"> break${r.break_component ? ", " + esc(String(r.break_component).replace(/^surface:/, "").replace(/:/g, " ")) : ""}</span>` : ""}</td></tr>`).join("");
      // "best 20" / "median 16" / "worst 13" stay whole; the seed name after it is what gives way (ellipsis) when the three links share one row
      const lk = links.map((r) => {
        const full = r.name.replace(/\.html$/, "").replace(/_/g, " ");
        const m = /^(\S+ \d+)(?: (.*))?$/.exec(full);
        return `<a class="rd-link" href="${esc(r.url)}" target="_blank" rel="noopener" title="${esc(full)}">${ICONS.link}<span class="lk">${m ? `<span class="lk-k">${esc(m[1])}</span>${m[2] ? ` <span class="lk-n">${esc(m[2])}</span>` : ""}` : esc(full)}</span></a>`;
      }).join("");
      // The table is the subject; the summary is its caption. Wide panel: summary column left, table right.
      // Narrow panel: summary on top, table below (the panel scrolls). The switch is a container query on #rd-p-scorecard.
      scPanel.innerHTML = `
        <div class="rd-sc">
          <div class="rd-sc-sum">
            <div class="rd-sc-figs">
              <div class="rd-fig lead"><small>Primary score</small><b>${fmtMetres(sc.primary_score_m)}<span> m</span></b></div>
              <div class="rd-fig"><small>Median</small><b>${fmtMetres(sc.median_distance_m)}<span> m</span></b></div>
              <div class="rd-fig"><small>Min</small><b>${fmtMetres(sc.min_distance_m)}<span> m</span></b></div>
              <div class="rd-fig"><small>Max</small><b>${fmtMetres(sc.max_distance_m)}<span> m</span></b></div>
              <div class="rd-fig"><small>Break rate</small><b${sc.structural_failure_rate > 0 ? ' class="brk"' : ""}>${fmtPercent(sc.structural_failure_rate)}</b></div>
            </div>
            <div class="rd-lr"></div>
            <div class="rd-sc-links"><small>Replays of the best, median and worst seeds</small><div role="group" aria-label="Replays of the best, median and worst seeds">${lk || '<span class="dim">None saved</span>'}</div></div>
          </div>
          <div class="rd-sc-tw"><table class="data rd-sc-table"><thead><tr><th class="n">#</th><th>Seed</th><th>Regime</th><th class="n">Landing, m</th><th class="n c-drift">Drift y, m</th><th class="n">Flight time</th><th class="n">Peak stress</th><th>Break</th></tr></thead><tbody>${rows}</tbody></table></div>
        </div>`;
      drawLandingRule();
      const lr = scPanel.querySelector(".rd-lr");
      lrObserver = new ResizeObserver(() => drawLandingRule());
      lrObserver.observe(lr);
    }
    onCleanup(() => lrObserver && lrObserver.disconnect());

    // ------------------------------------------------------------ data in
    function pushProgression() {
      progression.update({
        flights: R.flights,
        score: R.scorecard && R.scorecard.valid ? R.scorecard.primary_score_m : null,
        reference: R.paths && R.paths.reference ? R.paths.reference.primary_score_m : null,
        referenceName: R.paths && R.paths.reference ? R.paths.reference.name : "",
        selected: plate ? plate.getState().flightIndex : null,
        budget: R.meta.flight_budget,
      });
    }

    let pathsBusy = false, pathsAgain = false, pathsGone = false;
    async function refreshPaths() {
      if (disposed) return;
      if (pathsGone) { if (plate) plate.update({ flights: R.flights }); return; }
      if (pathsBusy) { pathsAgain = true; return; }
      pathsBusy = true;
      try {
        const p = await api.paths(runId);
        if (disposed) return;
        R.paths = p;
        header.update();   // the reference score arrives with the paths
        if (plate) plate.update({ paths: p, flights: R.flights });
        pushProgression();
        scSig = "";
        paintScorecard();
        paintHud();
      } catch (e) {
        if (e && (e.status === 404 || e.status === 405)) pathsGone = true;
        // no paths endpoint (or it failed): the plate draws trails from the individual flights
        if (plate && !disposed) plate.update({ flights: R.flights });
      } finally {
        pathsBusy = false;
        if (!disposed) header.settle();
        if (pathsAgain && !disposed) { pathsAgain = false; refreshPaths(); }
      }
    }

    let flightsSig = "";
    function applyFlights(part) {
      R.flights = part.flights || R.flights;
      R.scorecard = part.scorecard !== undefined ? part.scorecard : R.scorecard;
      R.evalReplays = part.eval_replays || R.evalReplays;
      if (!scoreAnnounced && scoreWords()) { scoreAnnounced = true; announce(scoreWords()); }
      const sig = JSON.stringify(R.flights.map((f) => [f.index, f.x_land_m, f.structural_failure, f.wind]));
      const changed = sig !== flightsSig;
      flightsSig = sig;
      if (changed) {
        trace.setFlights(R.flights);
        paintStrip();
        refreshPaths();
        // while the run is live, the newest flight plays unless the reader picked one
        if (plate && plateReady && R.flights.length && !R.userPickedFlight) {
          const latest = lastFlight().index;
          if (plate.getState().flightIndex !== latest) selectFlight(latest, { fromUser: false });
        }
        paintStageNote();
      }
      pushProgression();
      paintScorecard();
      header.update();
      paintHud();
    }
    function applyDesign(design) {
      R.design = design;
      if (plate) plate.update({ design });
      paintYaml();
      paintHud();
      paintStageNote();
    }
    // One polite live region. It speaks only when the status changes after first paint, and once when
    // the scorecard arrives; never turn-by-turn activity or elapsed time.
    const announceEl = $(".rd-announce");
    const announce = (text) => { if (!disposed && text) announceEl.textContent = text; };
    const scoreWords = () => (R.scorecard && R.scorecard.valid && R.scorecard.primary_score_m != null ? `Primary score ${fmtMetres(R.scorecard.primary_score_m)} m.` : "");
    let scoreAnnounced = !!scoreWords();
    let lastStatus = R.meta.status;
    function applyMeta(meta) {
      R.meta = meta;
      R.metaAt = performance.now();
      if (R.stopRequested && !isLive()) R.stopRequested = false;
      header.update();
      trace.updateLive();
      if (lastStatus !== meta.status) {
        lastStatus = meta.status;
        const lead = scoreWords();
        if (lead) scoreAnnounced = true;
        announce(`${header.statusText()}.${lead ? " " + lead : ""}`);
        trace.refreshPending();
        trace.updateNote();
        header.finalElapsed();
        scSig = "";
        paintScorecard();
      }
    }

    trace.callbacks.onReplay = (i) => selectFlight(i);
    trace.callbacks.onGap = () => {
      // we missed messages: take the full state once, rebuild once
      api.state(runId).then((s) => { if (!disposed) { trace.reset(s.messages || []); } }).catch(() => {});
    };

    // ------------------------------------------------------------ first paint
    header.update();
    trace.setFlights(R.flights);
    trace.append(0, state.messages || []);
    trace.updateLive();
    paintStrip();
    paintYaml();
    paintScorecard();
    paintControls();
    paintHud();
    flightsSig = JSON.stringify(R.flights.map((f) => [f.index, f.x_land_m, f.structural_failure, f.wind]));
    pushProgression();

    // the 3D plate arrives when three.js has loaded; the rest of the page does not wait for it
    (async () => {
      const p = await createPlate($(".rd-plate"), { api, runId, mode: "detail" });
      if (disposed) { p.dispose(); return; }
      plate = p;
      plateReady = true;
      onCleanup(() => p.dispose());
      p.update({ design: R.design });
      await refreshPaths();
      if (disposed) return;
      p.on("state", () => { paintControls(); paintHud(); syncSelected(); paintStageNote(); });
      p.on("flight", (payload) => {
        tele.setFrames(payload.frames);
        tele.setCursor(p.getState().frameIdx);
        scrub.value = "0"; paintScrub();
        paintStrip(); paintHud();
      });
      p.on("view", (v) => { vtabs.select(v, false, true); paintControls(); paintHud(); });
      p.on("error", () => { stageNote.textContent = "Could not load that flight."; stageNote.hidden = false; });
      const timeFmt = (st) => {
        const rep = st.replay;
        if (!rep || !rep.frames.length) return "";
        const f = rep.frames[Math.min(st.frameIdx, rep.frames.length - 1)];
        return `${f.t.toFixed(2)} / ${rep.frames[rep.frames.length - 1].t.toFixed(2)} s`;
      };
      p.onFrame((i, f) => {
        tele.setCursor(i);
        if (scrub.value !== String(i)) scrub.value = String(i);
        paintScrub();
        const tt = timeFmt(p.getState());
        if (tt !== lastTime) { lastTime = tt; timeEl.textContent = tt; }
        if (vtabs.current() === "replay") paintHud();
      });
      // open on the signature view when there is something to show
      if (R.flights.length) {
        vtabs.select("exposure", false, true);
        p.setView("exposure");
        selectFlight(lastFlight().index, { fromUser: false });
      }
      paintControls();
      paintHud();
      paintStageNote();
    })().catch((e) => { console.error(e); stageNote.textContent = "The 3D view failed to start."; stageNote.hidden = false; });

    // ------------------------------------------------------------ viewport size: splitter + expand
    (() => {
      const work = $(".rd-work"), viz = $(".rd-viz"), split = $(".rd-split"), btn = $(".rd-expand");
      const KEY = "mc-run-split", MIN_VIEW = 220, MIN_DOCK = 160;
      let frac = 0.64;
      try { const v = parseFloat(localStorage.getItem(KEY)); if (v > 0.2 && v < 0.9) frac = v; } catch { /* storage unavailable */ }
      const apply = () => {
        const total = viz.clientHeight - split.offsetHeight;
        if (total <= 0) return;
        const px = Math.round(Math.max(MIN_VIEW, Math.min(total - MIN_DOCK, frac * total)));
        viz.style.setProperty("--rd-view-h", `${px}px`);
        split.setAttribute("aria-valuenow", String(Math.round(frac * 100)));
      };
      const save = () => { try { localStorage.setItem(KEY, frac.toFixed(3)); } catch { /* storage unavailable */ } };
      const setFrac = (f) => { frac = Math.max(0.2, Math.min(0.9, f)); apply(); };
      split.setAttribute("aria-valuemin", "20");
      split.setAttribute("aria-valuemax", "90");
      split.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        split.setPointerCapture(e.pointerId);
        split.classList.add("dragging");
        const top = viz.getBoundingClientRect().top, total = viz.clientHeight - split.offsetHeight;
        const move = (ev) => setFrac((ev.clientY - top) / total);
        const up = () => { split.classList.remove("dragging"); split.removeEventListener("pointermove", move); save(); };
        split.addEventListener("pointermove", move);
        split.addEventListener("pointerup", up, { once: true });
        split.addEventListener("pointercancel", up, { once: true });
      });
      split.addEventListener("keydown", (e) => {
        const step = e.shiftKey ? 0.1 : 0.03;
        if (e.key === "ArrowUp") { e.preventDefault(); setFrac(frac - step); save(); }
        else if (e.key === "ArrowDown") { e.preventDefault(); setFrac(frac + step); save(); }
      });
      split.addEventListener("dblclick", () => { setFrac(0.64); save(); });
      const ro = new ResizeObserver(apply);
      ro.observe(viz);
      onCleanup(() => ro.disconnect());

      const paintExpand = () => {
        const on = work.classList.contains("is-expanded");
        btn.setAttribute("aria-pressed", on ? "true" : "false");
        btn.innerHTML = `${on ? ICONS.collapse : ICONS.expand}<span class="rd-lbl">${on ? "Restore" : "Expand"}</span>`;
        btn.setAttribute("aria-label", on ? "Restore" : "Expand");
        btn.title = on ? "Show the trace and charts again (F or Esc)" : "Give the whole page to the 3D view (F)";
      };
      const toggle = (force) => {
        work.classList.toggle("is-expanded", force);
        paintExpand();
        // The trace and dock are hidden while expanded: if focus was inside them it would fall to <body>.
        const a = document.activeElement;
        if (a && a !== document.body && a !== btn && a.getClientRects().length === 0) btn.focus();
        requestAnimationFrame(apply);
      };
      btn.addEventListener("click", () => toggle());
      const onKey = (e) => {
        if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
        const t = e.target;
        if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
        if (document.querySelector("dialog[open]")) return;
        if (e.key === "f" || e.key === "F") { e.preventDefault(); toggle(); }
        else if (e.key === "Escape" && work.classList.contains("is-expanded")) toggle(false);
      };
      window.addEventListener("keydown", onKey);
      onCleanup(() => window.removeEventListener("keydown", onKey));
      paintExpand();
      apply();
    })();

    // space toggles playback while the viewport has focus
    $(".rd-stage").addEventListener("keydown", (e) => {
      if (e.key === " " && plate && vtabs.current() !== "model" && e.target.tagName === "CANVAS") { e.preventDefault(); plate.toggle(); }
    });

    // skip links: move focus with preventDefault so the hash router never sees them
    for (const a of root.querySelectorAll(".rd-skip a")) {
      a.setAttribute("href", location.hash || "#/");
      a.addEventListener("click", (e) => {
        e.preventDefault();
        const to = a.dataset.skip;
        const target = to === "trace" ? $(".rd-feed") : to === "view" ? vtabs.button(vtabs.current()) : dock.tabs.button(dock.tabs.current());
        target.focus();
        if (document.activeElement !== target) $(".rd-expand").focus();   // expanded view hides the trace and charts
      });
    }

    // ------------------------------------------------------------ stream
    const connEl = $(".rd-conn");
    const closeStream = api.stream(runId, trace.count(), {
      meta: (m) => { connEl.hidden = true; applyMeta(m); },
      design: (d) => { connEl.hidden = true; applyDesign(d); },
      flights: (f) => { connEl.hidden = true; applyFlights(f); },
      messages: (d) => {
        connEl.hidden = true;
        if (d.reset) trace.reset(d.messages || []); else trace.append(d.start, d.messages || []);
      },
      error: () => { connEl.hidden = false; },
    });
    onCleanup(closeStream);

    const timer = setInterval(() => header.tick(), 1000);
    onCleanup(() => clearInterval(timer));
  }
}
