// charts.js: the 2D charts of the run page. Landing distances on a shared metre scale
// (progression, held-out landing rule) and the four synced telemetry plots.
// Colours come from CSS custom properties, so the light theme needs no code.

const SVGNS = "http://www.w3.org/2000/svg";

export function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// ---------------------------------------------------------------- wind marks
// Wind is told by shape, never by colour: colour roles are reserved (live, break, ok).

const WIND_SHAPES = ["circle", "diamond", "square", "triangle", "ring", "bar"];
const KNOWN_WINDS = { calm: "circle", light_breeze: "diamond", crosswind: "square", gusty: "triangle" };
const shapeCache = new Map();

export function windShape(wind) {
  const w = String(wind || "calm");
  if (KNOWN_WINDS[w]) return KNOWN_WINDS[w];
  if (!shapeCache.has(w)) {
    let h = 0;
    for (const ch of w) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    shapeCache.set(w, WIND_SHAPES[4 + (h % 2)]);
  }
  return shapeCache.get(w);
}

/** SVG path/element markup for a wind mark centred on (cx, cy) with half-size r. */
export function windMarkInner(wind, cx, cy, r) {
  cx = +cx; cy = +cy;
  switch (windShape(wind)) {
    case "circle": return `<circle cx="${cx}" cy="${cy}" r="${r}"/>`;
    case "diamond": return `<path d="M${cx},${cy - r * 1.25}L${cx + r * 1.25},${cy}L${cx},${cy + r * 1.25}L${cx - r * 1.25},${cy}Z"/>`;
    case "square": return `<rect x="${cx - r * 0.9}" y="${cy - r * 0.9}" width="${r * 1.8}" height="${r * 1.8}"/>`;
    case "triangle": return `<path d="M${cx},${cy - r * 1.2}L${cx + r * 1.15},${cy + r * 0.9}L${cx - r * 1.15},${cy + r * 0.9}Z"/>`;
    case "ring": return `<circle cx="${cx}" cy="${cy}" r="${r * 0.8}" fill="none" stroke="currentColor" stroke-width="1.6"/>`;
    default: return `<rect x="${cx - r * 1.1}" y="${cy - r * 0.35}" width="${r * 2.2}" height="${r * 0.7}"/>`;
  }
}

/** A small standalone wind mark (flight strip chips, legends). */
export function windMarkSVG(wind, size = 10) {
  const c = size / 2;
  return `<svg class="wind-mark" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" fill="currentColor" aria-hidden="true">${windMarkInner(wind, c, c, size * 0.32)}</svg>`;
}

export function breakMarkSVG(size = 10) {
  return `<svg class="break-mark" width="${size}" height="${size}" viewBox="0 0 10 10" aria-hidden="true"><path d="M1.5,1.5l7,7M8.5,1.5l-7,7" stroke="var(--break)" stroke-width="1.8" stroke-linecap="round" fill="none"/></svg>`;
}

// ---------------------------------------------------------------- scales

function niceStep(span, target = 5) {
  const raw = span / target;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const n = raw / mag;
  return (n < 1.5 ? 1 : n < 3.5 ? 2 : n < 7.5 ? 5 : 10) * mag;
}

/**
 * niceStep, then coarsened until neighbouring ticks are at least minPx apart on screen
 * (px = length of the axis in pixels, span = the data range it shows). Only ever coarsens:
 * where the old step already clears minPx the result is the old step.
 */
function stepForPx(span, target, px, minPx) {
  let s = niceStep(span, target);
  for (let guard = 0; guard < 8 && (s * px) / span < minPx; guard++) {
    const mag = Math.pow(10, Math.floor(Math.log10(s * 1.0001)));
    const m = Math.round(s / mag);
    s = (m < 2 ? 2 : m < 5 ? 5 : 10) * mag;
  }
  return s;
}

// ---------------------------------------------------------------- progression chart (SVG)

/**
 * Landing distance of every test flight on a metre rule. One stem per flight from the ground
 * line to where it landed; marker shape = wind; red ring = break. Dashed lines: the reference
 * design and, once scored, the 20-seed mean.
 */
export function createProgression(host, { onSelect } = {}) {
  const svg = document.createElementNS(SVGNS, "svg");
  svg.setAttribute("class", "pg-svg");
  svg.setAttribute("role", "group");
  svg.setAttribute("aria-label", "Landing distance of each test flight");
  host.appendChild(svg);
  let data = { flights: [], score: null, reference: null, selected: null, budget: null };
  let w = 0, h = 0;
  let disposed = false;
  let rove = null;   // flight index of the one Tab stop; null = follow the selection (else the first flight)

  function draw() {
    if (disposed) return;
    // the chart is redrawn as a whole: keep keyboard focus on the same flight across it
    const ae = document.activeElement;
    const focusedI = ae && svg.contains(ae) && ae.dataset ? ae.dataset.i : undefined;
    const refocus = () => {
      if (focusedI === undefined) return;
      const el = svg.querySelector(`.pg-hit[data-i="${focusedI}"]`);
      if (el) el.focus({ preventScroll: true });
    };
    w = Math.max(240, host.clientWidth);
    h = Math.max(150, host.clientHeight);
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.setAttribute("width", w);
    svg.setAttribute("height", h);
    const { flights, score, reference, selected } = data;
    if (!flights.length) {
      svg.innerHTML = `<text class="pg-empty" x="${w / 2}" y="${h / 2}" text-anchor="middle">No test flights yet. Each landing is drawn here as it happens.</text>`;
      return;
    }
    // reference / held-out mean lines, highest first. Labels live in a right-hand gutter when the
    // plot stays wide enough, otherwise above their line at the left end.
    const lines = [];
    if (reference != null) lines.push({ v: reference, cls: "pg-ref", a: String(data.referenceName || "reference"), b: `${data.referenceName ? "reference " : ""}${reference.toFixed(2)} m`, one: `reference ${data.referenceName || ""} ${reference.toFixed(2)} m`.replace(/\s+/g, " ") });
    if (score != null) lines.push({ v: score, cls: "pg-mean", a: "held-out mean", b: `${score.toFixed(2)} m`, one: `held-out mean ${score.toFixed(2)} m` });
    lines.sort((a, b) => b.v - a.v);
    const CH = 6.6; // mono 11px advance
    const gutterW = lines.length ? Math.ceil(Math.max(...lines.map((l) => Math.max(l.a.length, l.b.length))) * CH) + 16 : 0;
    const gutter = lines.length > 0 && w - 58 - gutterW >= 520;
    // Narrow plot (no gutter): the two line labels leave the plot and go in the legend row, right-aligned, each after a 14px sample of its own line.
    // Full names first; if the wind legend would touch them the reference drops its name ("ref 29.33 m"); if even that does not fit, the wind legend takes a second row.
    const winds = [...new Set(flights.map((f) => f.wind))];
    const hasBreak = flights.some((f) => f.structural_failure);
    const windLegendW = winds.reduce((a, wd) => a + 22 + String(wd).length * CH, 0) + (hasBreak ? 16 + 5 * CH : 0);
    let keyEntries = [], keyW = 0, wrapWind = false;
    if (!gutter && lines.length) {
      const refLine = lines.find((l) => l.cls === "pg-ref"), meanLine = lines.find((l) => l.cls === "pg-mean");
      const build = (shortRef) => [
        refLine && { cls: refLine.cls, text: `${shortRef ? "ref" : (data.referenceName || "reference")} ${refLine.v.toFixed(2)} m` },
        meanLine && { cls: meanLine.cls, text: `held-out mean ${meanLine.v.toFixed(2)} m` },
      ].filter(Boolean);
      const widthOf = (es) => es.reduce((a, e) => a + 14 + 5 + e.text.length * CH, 0) + Math.max(0, es.length - 1) * 14;
      const room = w - 22 - (58 + windLegendW + 16);
      keyEntries = build(false);
      if (widthOf(keyEntries) > room) keyEntries = build(true);
      if (widthOf(keyEntries) > room) { wrapWind = true; keyEntries = build(false); }   // the wind legend takes row 2; row 1 is the key's alone, with the full name
      keyW = widthOf(keyEntries);
    }
    const pad = { l: 58, r: gutter ? gutterW : 22, t: wrapWind ? 46 : 30, b: 24 };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    const budget = Number(data.budget) > 0 ? Math.floor(Number(data.budget)) : 0;
    const ys = flights.map((f) => f.x_land_m);
    if (score != null) ys.push(score);
    if (reference != null) ys.push(reference);
    let yMax = Math.max(10, ...ys);
    let yMin = Math.min(0, ...ys);
    const step = niceStep(yMax - yMin, Math.max(3, Math.floor(ph / 38)));
    yMax = Math.ceil((yMax * 1.04) / step) * step;
    yMin = Math.floor(yMin / step) * step;
    const sy = (v) => pad.t + ph - ((v - yMin) / (yMax - yMin)) * ph;
    const n = flights.length;
    const slots = budget ? Math.max(budget, n) : n;
    const slot = pw / Math.max(slots, 1);
    const sx = (i) => pad.l + slot * (i + 0.5);

    const out = [];
    // legend: wind shapes present, then break
    const wy = wrapWind ? 28 : 12;   // centre line of the wind legend row (a second row only when the narrow key cannot share the first)
    let lx = pad.l;
    out.push(`<g class="pg-legend">`);
    for (const wd of winds) {
      out.push(`<g fill="currentColor">${windMarkInner(wd, lx + 5, wy, 3.6)}</g><text x="${lx + 14}" y="${wy + 4}">${esc(String(wd).replace(/_/g, " "))}</text>`);
      lx += 22 + String(wd).length * 6.6;
    }
    if (hasBreak) {
      out.push(`<circle class="pg-ring" cx="${lx + 5}" cy="${wy}" r="5.5"/><text x="${lx + 16}" y="${wy + 4}" class="brk">break</text>`);
    }
    out.push(`</g>`);
    // narrow key: sample + label per line, right-aligned in the first legend row
    let kx = w - pad.r - keyW;
    for (const e of keyEntries) {
      out.push(`<line class="${e.cls}" x1="${kx.toFixed(1)}" y1="12" x2="${(kx + 14).toFixed(1)}" y2="12"/><text class="pg-line-label ${e.cls}-t" x="${(kx + 19).toFixed(1)}" y="16">${esc(e.text)}</text>`);
      kx += 14 + 5 + e.text.length * CH + 14;
    }
    const selF = flights.findIndex((f) => f.index === selected);
    if (selF >= 0) {
      const bw = Math.min(slot, 40);
      out.push(`<rect class="pg-selband" x="${(sx(selF) - bw / 2).toFixed(1)}" y="${pad.t - 4}" width="${bw.toFixed(1)}" height="${ph + 8}"/>`);
    }

    // metre rule on the left: alternating blocks every `step` metres
    const ruleX = pad.l - 12;
    for (let v = Math.ceil(yMin / step) * step, i = 0; v < yMax - 1e-6; v += step, i++) {
      const y0 = sy(v), y1 = sy(Math.min(v + step, yMax));
      const idx = Math.round(v / step);
      out.push(`<rect class="${idx % 2 === 0 ? "pg-rule-a" : "pg-rule-b"}" x="${ruleX}" y="${y1.toFixed(1)}" width="5" height="${Math.max(0, y0 - y1).toFixed(1)}"/>`);
    }
    for (let v = Math.ceil(yMin / step) * step; v <= yMax + 1e-6; v += step) {
      const y = sy(v);
      out.push(`<line class="${Math.abs(v) < 1e-9 ? "pg-zero" : "pg-grid"}" x1="${pad.l - 4}" y1="${y.toFixed(1)}" x2="${w - pad.r}" y2="${y.toFixed(1)}"/>`);
      out.push(`<text class="pg-tick" x="${ruleX - 5}" y="${(y + 4).toFixed(1)}" text-anchor="end">${v}${v === Math.ceil(yMin / step) * step ? "" : ""}</text>`);
    }
    // unit sits above the axis, in the legend row, clear of the top tick
    out.push(`<text class="pg-unit" x="${ruleX - 5}" y="15" text-anchor="end">m</text>`);

    // reference and held-out mean
    const plotR = w - pad.r;

    const ly = lines.map((ln) => sy(ln.v));
    if (gutter) {
      // two-line labels in the gutter, each aligned to its own line; nudged apart with a leader
      const BLOCK = 32, lo = pad.t + 8, hi = pad.t + ph - 8;
      const py = ly.map((y) => Math.min(hi, Math.max(lo, y)));
      if (py.length === 2 && py[1] - py[0] < BLOCK) {
        const mid = (py[0] + py[1]) / 2;
        py[0] = mid - BLOCK / 2; py[1] = mid + BLOCK / 2;
        if (py[0] < lo) { py[0] = lo; py[1] = lo + BLOCK; }
        if (py[1] > hi) { py[1] = hi; py[0] = hi - BLOCK; }
      }
      lines.forEach((ln, k) => {
        const y = ly[k];
        out.push(`<line class="${ln.cls}" x1="${pad.l - 4}" y1="${y.toFixed(1)}" x2="${plotR}" y2="${y.toFixed(1)}"/>`);
        if (Math.abs(py[k] - y) > 2) out.push(`<path class="pg-grid" style="stroke:var(--ink-3)" d="M${plotR},${y.toFixed(1)}L${plotR + 6},${py[k].toFixed(1)}"/>`);
        out.push(`<text class="pg-line-label ${ln.cls}-t" x="${plotR + 9}" y="${(py[k] - 3).toFixed(1)}">${esc(ln.a)}</text>`);
        out.push(`<text class="pg-line-label ${ln.cls}-t" x="${plotR + 9}" y="${(py[k] + 11).toFixed(1)}">${esc(ln.b)}</text>`);
      });
    } else {
      // narrow: the lines are named in the legend row above (the key), nothing is written over the data
      lines.forEach((ln, k) => {
        const y = ly[k];
        out.push(`<line class="${ln.cls}" x1="${pad.l - 4}" y1="${y.toFixed(1)}" x2="${plotR}" y2="${y.toFixed(1)}"/>`);
      });
    }

    // budget slots not flown yet: a faint tick on the ground line and their number
    const every = slots > 22 ? 2 : 1;
    const y0 = sy(0);
    for (let i = n; i < slots; i++) {
      const cx = sx(i);
      out.push(`<line class="pg-grid" x1="${cx.toFixed(1)}" y1="${(y0 - 3).toFixed(1)}" x2="${cx.toFixed(1)}" y2="${(y0 + 3).toFixed(1)}"/>`);
      if (i % every === 0) out.push(`<text class="pg-xt" x="${cx.toFixed(1)}" y="${h - 7}" text-anchor="middle">${i + 1}</text>`);
    }

    // flights. One Tab stop for the chart: the flight chosen by the arrow keys, else the selected one, else the first.
    const stop = flights.some((f) => f.index === rove) ? rove : flights.some((f) => f.index === selected) ? selected : flights[0].index;
    flights.forEach((f, i) => {
      const cx = sx(i), cy = sy(f.x_land_m);
      const sel = f.index === selected;
      const brk = !!f.structural_failure;
      const cls = brk ? "pg-brk" : sel ? "pg-sel" : "pg-pt";
      out.push(`<line class="pg-stem ${cls}" x1="${cx.toFixed(1)}" y1="${y0.toFixed(1)}" x2="${cx.toFixed(1)}" y2="${cy.toFixed(1)}"/>`);
      out.push(`<g class="pg-mark ${cls}" fill="currentColor">${windMarkInner(f.wind, cx.toFixed(1), cy.toFixed(1), sel ? 5.4 : 4.4)}</g>`);
      if (brk) out.push(`<circle class="pg-ring" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="8"/>`);
      // flown numbers read --ink, the slots still to fly --ink-2 (both pass 4.5:1 in both themes)
      if (i % every === 0 || sel) out.push(`<text class="pg-xt pg-xt-f${sel ? " pg-xt-sel" : ""}" x="${cx.toFixed(1)}" y="${h - 7}" text-anchor="middle">${f.index}</text>`);
      const title = `Test flight ${f.index}, ${String(f.wind).replace(/_/g, " ")}: landed ${f.x_land_m.toFixed(2)} m${brk ? `, break${f.break_component ? " at " + f.break_component : ""}` : ""}`;
      out.push(`<circle class="pg-hit" data-i="${f.index}" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="11" tabindex="${f.index === stop ? 0 : -1}" role="button" aria-label="${esc(title + ". Replay this flight")}"><title>${esc(title)}</title></circle>`);
    });
    svg.innerHTML = out.join("");
    refocus();
  }

  function onClick(e) {
    const t = e.target.closest && e.target.closest(".pg-hit");
    if (t && onSelect) onSelect(Number(t.dataset.i));
  }
  function onKey(e) {
    if (!e.target.classList || !e.target.classList.contains("pg-hit") || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (onSelect) onSelect(Number(e.target.dataset.i));
      return;
    }
    // Left/Right step through the flights, Home/End jump to the ends; the other keys are not ours
    const hits = [...svg.querySelectorAll(".pg-hit")];
    const at = hits.indexOf(e.target);
    const to = e.key === "ArrowRight" ? at + 1 : e.key === "ArrowLeft" ? at - 1 : e.key === "Home" ? 0 : e.key === "End" ? hits.length - 1 : null;
    if (to === null) return;
    e.preventDefault();
    const next = hits[Math.max(0, Math.min(hits.length - 1, to))];
    if (!next || next === e.target) return;
    for (const hit of hits) hit.setAttribute("tabindex", hit === next ? "0" : "-1");
    rove = Number(next.dataset.i);
    next.focus({ preventScroll: true });
  }
  svg.addEventListener("click", onClick);
  svg.addEventListener("keydown", onKey);
  const ro = new ResizeObserver(() => draw());
  ro.observe(host);
  const onWinResize = () => draw();
  window.addEventListener("resize", onWinResize);

  return {
    update(next) {
      if (next.selected !== undefined && next.selected !== data.selected) rove = null;   // the Tab stop follows the selection
      data = { ...data, ...next };
      draw();
    },
    resize: draw,
    dispose() {
      disposed = true;
      ro.disconnect();
      window.removeEventListener("resize", onWinResize);
      svg.removeEventListener("click", onClick);
      svg.removeEventListener("keydown", onKey);
      svg.remove();
    },
  };
}

// ---------------------------------------------------------------- held-out landing rule (SVG string)

/**
 * The 20 held-out landings on one 0..max metre rule, the way the runs table draws them:
 * bone tick per seed, red for a break, a triangle for the primary score, dashed line for the reference.
 * compact: the same drawing with shorter ticks and marker (use height 44), for a narrow summary band.
 */
export function landingRuleSVG(seeds, { score = null, reference = null, referenceName = "", width = 640, height = 58, compact = false } = {}) {
  const vals = seeds.map((s) => s.x_land_m);
  const max = Math.max(50, Math.ceil(Math.max(...vals, score || 0, reference || 0) / 5) * 5);
  const min = Math.min(0, Math.floor(Math.min(...vals) / 5) * 5);
  const padL = 14, padR = 14;
  const sx = (v) => padL + ((v - min) / (max - min)) * (width - padL - padR);
  const base = compact ? 24 : 34;
  const tickH = compact ? 11 : 16, capY = compact ? 17 : 22, triTip = compact ? 14 : 18, triH = compact ? 8 : 9, lblY = compact ? 16 : 17;
  const breaks = seeds.filter((s) => s.structural_failure).length;
  const o = [];
  o.push(`<svg class="lr-svg" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="Held-out landings from ${min} to ${max} metres${breaks ? `. Break rate ${Math.round((breaks / seeds.length) * 100)}%` : ""}">`);
  // alternating metre rule: 5 m blocks
  for (let v = min, i = 0; v < max; v += 5, i++) {
    o.push(`<rect class="${i % 2 === 0 ? "pg-rule-a" : "pg-rule-b"}" x="${sx(v).toFixed(1)}" y="${base + 1}" width="${(sx(v + 5) - sx(v)).toFixed(1)}" height="4"/>`);
  }
  o.push(`<line class="pg-zero" x1="${padL}" y1="${base}" x2="${width - padR}" y2="${base}"/>`);
  for (let v = Math.ceil(min / 10) * 10; v <= max; v += 10) {
    o.push(`<text class="pg-tick" x="${sx(v).toFixed(1)}" y="${base + lblY}" text-anchor="middle">${v}${v === max ? " m" : ""}</text>`);
  }
  if (reference != null) {
    o.push(`<line class="pg-ref" x1="${sx(reference).toFixed(1)}" y1="2" x2="${sx(reference).toFixed(1)}" y2="${base}"/>`);
  }
  for (const s of seeds) {
    const x = sx(s.x_land_m).toFixed(1);
    o.push(`<line class="${s.structural_failure ? "lr-tick brk" : "lr-tick"}" x1="${x}" y1="${base - tickH}" x2="${x}" y2="${base - 1}"><title>${esc(s.name)} ${s.x_land_m.toFixed(2)} m${s.structural_failure ? ", break" : ""}</title></line>`);
    // a break is also told by a cross cap on its tick, so it does not rest on red alone
    if (s.structural_failure) o.push(`<path class="lr-cap" d="M${(sx(s.x_land_m) - 2.5).toFixed(1)},${base - capY}l5,5m0,-5l-5,5"/>`);
  }
  if (score != null) {
    const x = sx(score);
    o.push(`<path class="lr-score" d="M${x.toFixed(1)},${base - triTip}l-5,-${triH}h10z"><title>Primary score ${score.toFixed(2)} m</title></path>`);
  }
  o.push(`</svg>`);
  return o.join("");
}

// ---------------------------------------------------------------- telemetry (canvas)

const PLOTS = [
  { id: "pos", a: { key: "z", label: "Altitude", unit: "m", fmt: (v) => v.toFixed(2) }, b: { key: "x", label: "Downrange", unit: "m", fmt: (v) => v.toFixed(1) } },
  { id: "spd", a: { key: "airspeed", label: "Airspeed", unit: "m/s", fmt: (v) => v.toFixed(2) } },
  { id: "ang", a: { key: "alpha_deg", label: "Alpha", unit: "deg", fmt: (v) => v.toFixed(1) }, b: { key: "beta_deg", label: "Beta", unit: "deg", fmt: (v) => v.toFixed(1) } },
  { id: "str", a: { key: "peak_stress_ratio", label: "Stress", unit: "ratio", fmt: (v) => v.toFixed(2), limit: 1 }, b: { key: "load_factor_g", label: "Load", unit: "g", fmt: (v) => v.toFixed(2) } },
];

function cssVar(name, fallback) {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

/**
 * Four synced plots. setFrames(frames) draws a flight, setCursor(i) moves the cursor on all
 * four and updates the readouts, dragging on any plot calls onSeek(frameIndex).
 */
export function createTelemetry(host, { onSeek } = {}) {
  host.classList.add("tele");
  const grid = document.createElement("div");   // the plots' own grid: the host is the scroll container and the size container
  grid.className = "tele-grid";
  host.appendChild(grid);
  const boxes = PLOTS.map((p) => {
    const box = document.createElement("div");
    box.className = "tele-box";
    const ser = (x, cls) => `<span class="tele-ser"><i class="sw ${cls}"></i><span class="tele-l">${esc(x.label)}</span><span class="tele-v num"></span><span class="tele-u dim">${esc(x.unit)}</span></span>`;
    box.innerHTML = `<div class="tele-head">${ser(p.a, "a")}${p.b ? ser(p.b, "b") : ""}</div>
      <div class="tele-plot"><canvas class="tele-base"></canvas><canvas class="tele-cursor"></canvas></div>`;
    grid.appendChild(box);
    return { p, box, base: box.querySelector(".tele-base"), cur: box.querySelector(".tele-cursor"), vals: box.querySelectorAll(".tele-v"), plot: box.querySelector(".tele-plot"), geom: null };
  });
  const empty = document.createElement("div");
  empty.className = "tele-empty";
  empty.innerHTML = `<p><b>No flight selected.</b></p><p class="dim">Pick a test flight in the strip above the plots, or press Replay 3D in the trace.</p>`;
  host.appendChild(empty);

  let frames = [];
  let cursor = 0;
  let disposed = false;
  // While the panel is hidden (another dock tab is showing) nothing is drawn: the latest cursor is remembered and
  // everything is painted when the panel is shown again (resize()) or the size changes.
  const hidden = () => !!host.closest("[hidden]");
  let dirty = false;
  let drawnCursor = -1;                       // the frame the cursor line and readouts currently show
  let C = null;                               // colours, resolved once per full draw (and so again after a theme change or a resize), never per frame
  const shown = [];                           // readout text on screen, so a frame writes only what changed
  const pad = { l: 38, r: 38, t: 6, b: 17 };

  function fit(canvas, host2) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(60, Math.floor(host2.clientWidth));
    const hgt = Math.max(40, Math.floor(host2.clientHeight));
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(hgt * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(hgt * dpr);
    }
    canvas.style.width = w + "px";
    canvas.style.height = hgt + "px";
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h: hgt };
  }

  function range(key) {
    let lo = Infinity, hi = -Infinity;
    for (const f of frames) { const v = f[key]; if (!Number.isFinite(v)) continue; if (v < lo) lo = v; if (v > hi) hi = v; }
    if (!isFinite(lo)) { lo = 0; hi = 1; }
    if (hi - lo < 1e-4) { lo -= 0.5; hi += 0.5; }
    const padv = (hi - lo) * 0.06;
    return [lo - padv, hi + padv];
  }

  const fourAcross = () => getComputedStyle(grid).gridTemplateColumns.trim().split(/\s+/).length === 4;   // set by the container query on the dock panel (run/Dock.module.css)

  function drawBase(b) {
    const { ctx, w, h } = fit(b.base, b.plot);
    fit(b.cur, b.plot);
    ctx.clearRect(0, 0, w, h);
    b.geom = null;
    if (frames.length < 2) return;
    const { ink, ink2, ink3, line, brk, mono } = C;
    if (b.p.id === "ang" && frames.every(f => f.alpha_deg == null && f.beta_deg == null)) {
      ctx.font = `11px ${mono}`;
      ctx.fillStyle = ink2;
      ctx.textAlign = "center";
      ctx.fillText("Angles unavailable", w / 2, h / 2);
      return;
    }
    const t0 = Number(frames[0].t) || 0, t1 = Number(frames[frames.length - 1].t) || 1;
    const py0 = pad.t, py1 = h - pad.b;
    const ra = range(b.p.a.key);
    const rb = b.p.b ? range(b.p.b.key) : null;
    ctx.font = `11px ${mono}`;
    const lab = (v) => (Math.abs(v) < 1e-9 ? "0" : String(+v.toFixed(2)));
    const ticksOf = (r) => { const st = stepForPx(r[1] - r[0], 3, py1 - py0, 14); const o = []; for (let v = Math.ceil(r[0] / st) * st; v <= r[1]; v += st) o.push(v); return o; };   // labels never closer than 14px centre to centre
    const tka = ticksOf(ra), tkb = rb ? ticksOf(rb) : [];
    // axis gutters: 38px each side, except in the four-across layout where the plots are narrow and each gutter is sized to its widest label
    let gl = pad.l, gr = rb ? pad.r : 6;
    if (fourAcross()) {
      const wid = (a) => a.reduce((m, v) => Math.max(m, ctx.measureText(lab(v)).width), 0);
      gl = Math.ceil(wid(tka)) + 6;
      gr = Math.max(rb ? Math.ceil(wid(tkb)) + 6 : 6, Math.ceil(ctx.measureText(`${Math.floor(t1)} s`).width / 2) + 2);   // room for the last time label and its unit
    }
    const px0 = gl, px1 = w - gr;
    const sx = (t) => px0 + ((t - t0) / Math.max(1e-6, t1 - t0)) * (px1 - px0);
    const sya = (v) => py1 - ((v - ra[0]) / (ra[1] - ra[0])) * (py1 - py0);
    const syb = rb ? (v) => py1 - ((v - rb[0]) / (rb[1] - rb[0])) * (py1 - py0) : null;

    ctx.lineWidth = 1;
    // grid and left ticks (series a)
    ctx.textAlign = "right"; ctx.textBaseline = "middle";
    for (const v of tka) {
      const y = Math.round(sya(v)) + 0.5;
      ctx.strokeStyle = line;
      ctx.beginPath(); ctx.moveTo(px0, y); ctx.lineTo(px1, y); ctx.stroke();
      ctx.fillStyle = ink2;
      ctx.fillText(lab(v), px0 - 5, y);
    }
    if (rb) {
      ctx.textAlign = "left";
      for (const v of tkb) {
        ctx.fillStyle = ink2;   // tick labels are text: --ink-2 in both themes (--ink-3 stays for the dashed series line)
        ctx.fillText(lab(v), px1 + 5, Math.round(syb(v)) + 0.5);
      }
    }
    // time axis
    ctx.textAlign = "center"; ctx.textBaseline = "top";
    const ts = stepForPx(t1 - t0, Math.max(2, Math.floor((px1 - px0) / 70)), px1 - px0, 28);
    ctx.fillStyle = ink2;
    for (let t = Math.ceil(t0 / ts) * ts; t <= t1 + 1e-6; t += ts) {
      const x = Math.round(sx(t)) + 0.5;
      ctx.strokeStyle = line;
      ctx.beginPath(); ctx.moveTo(x, py1); ctx.lineTo(x, py1 + 3); ctx.stroke();
      ctx.fillText(`${+t.toFixed(2)}${t + ts > t1 + 1e-6 ? " s" : ""}`, x, py1 + 4);
    }
    // limit line (stress eta = 1)
    if (b.p.a.limit != null && b.p.a.limit >= ra[0] && b.p.a.limit <= ra[1]) {
      const y = Math.round(sya(b.p.a.limit)) + 0.5;
      ctx.strokeStyle = brk; ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(px0, y); ctx.lineTo(px1, y); ctx.stroke(); ctx.setLineDash([]);
    }
    // series
    const stroke = (key, sy, color, width, dash) => {
      ctx.strokeStyle = color; ctx.lineWidth = width; ctx.setLineDash(dash || []);
      ctx.beginPath();
      let connected = false;
      for (const f of frames) {
        if (!Number.isFinite(f[key])) { connected = false; continue; }
        const x = sx(f.t), y = sy(f[key]);
        if (connected) ctx.lineTo(x, y); else ctx.moveTo(x, y);
        connected = true;
      }
      ctx.stroke(); ctx.setLineDash([]); ctx.lineWidth = 1;
    };
    if (rb) stroke(b.p.b.key, syb, ink3, 1.4, [5, 3]);
    stroke(b.p.a.key, sya, ink, 1.7);
    b.geom = { px0, px1, py0, py1, t0, t1, sx, w, h };
  }

  function drawCursor(b) {
    const { ctx, w, h } = fit(b.cur, b.plot);
    ctx.clearRect(0, 0, w, h);
    if (!b.geom || !frames[cursor]) return;
    const f = frames[cursor];
    const x = Math.round(b.geom.sx(Number(f.t) || 0)) + 0.5;
    ctx.strokeStyle = C.ink;
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x, b.geom.py0); ctx.lineTo(x, b.geom.py1); ctx.stroke();
  }

  function readout(b) {
    const f = frames[cursor];
    const defs = b.p.b ? [b.p.a, b.p.b] : [b.p.a];
    defs.forEach((d, i) => setText(b, i, Number.isFinite(f?.[d.key]) ? d.fmt(f[d.key]) : "—"));
  }
  function setText(b, i, s) {
    const key = boxes.indexOf(b) * 2 + i;
    if (shown[key] !== s || b.vals[i].textContent !== s) { shown[key] = s; b.vals[i].textContent = s; }
  }
  const resolveColors = () => {
    C = { ink: cssVar("--ink", "#ece5d6"), ink2: cssVar("--ink-2", "#a59d8e"), ink3: cssVar("--ink-3", "#8a8377"), line: cssVar("--line", "#2e2a25"), brk: cssVar("--break", "#e5484d"), mono: cssVar("--font-mono", "monospace") };
  };

  function drawAll() {
    if (disposed) return;
    if (hidden()) { dirty = true; return; }
    dirty = false;
    const has = frames.length >= 2;
    empty.style.display = has ? "none" : "";
    if (has) resolveColors();
    for (const b of boxes) {
      b.box.classList.toggle("off", !has);
      if (has) { drawBase(b); drawCursor(b); readout(b); } else b.vals.forEach((v, i) => setText(b, i, ""));
    }
    drawnCursor = has ? cursor : -1;
  }

  function seekFromEvent(b, e) {
    if (!b.geom || !onSeek) return;
    const r = b.plot.getBoundingClientRect();
    const x = e.clientX - r.left;
    const t = b.geom.t0 + ((x - b.geom.px0) / (b.geom.px1 - b.geom.px0)) * (b.geom.t1 - b.geom.t0);
    let lo = 0, hi = frames.length - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if ((Number(frames[m].t) || 0) < t) lo = m + 1; else hi = m; }
    if (lo > 0 && Math.abs((Number(frames[lo - 1].t) || 0) - t) < Math.abs((Number(frames[lo].t) || 0) - t)) lo--;
    onSeek(Math.max(0, Math.min(frames.length - 1, lo)));
  }
  const handlers = boxes.map((b) => {
    let down = false;
    const d = (e) => { down = true; b.cur.setPointerCapture(e.pointerId); seekFromEvent(b, e); };
    const m = (e) => { if (down) seekFromEvent(b, e); };
    const u = () => { down = false; };
    b.cur.addEventListener("pointerdown", d); b.cur.addEventListener("pointermove", m);
    b.cur.addEventListener("pointerup", u); b.cur.addEventListener("pointercancel", u);
    b.cur.style.touchAction = "none";
    return () => { b.cur.removeEventListener("pointerdown", d); b.cur.removeEventListener("pointermove", m); b.cur.removeEventListener("pointerup", u); b.cur.removeEventListener("pointercancel", u); };
  });

  const ro = new ResizeObserver(() => drawAll());
  ro.observe(host);
  const onTheme = () => drawAll();
  window.addEventListener("themechange", onTheme);
  drawAll();

  return {
    setFrames(f) { frames = f || []; cursor = 0; drawAll(); },
    setCursor(i) {
      cursor = Math.max(0, Math.min(frames.length - 1, i | 0));
      if (frames.length < 2 || hidden()) return;   // hidden: remembered only; drawn when shown again (resize())
      if (dirty) { drawAll(); return; }
      if (cursor === drawnCursor) return;
      drawnCursor = cursor;
      for (const b of boxes) { drawCursor(b); readout(b); }
    },
    resize: drawAll,
    dispose() {
      disposed = true;
      ro.disconnect();
      window.removeEventListener("themechange", onTheme);
      handlers.forEach((f) => f());
      host.replaceChildren();
      host.classList.remove("tele");
    },
  };
}
