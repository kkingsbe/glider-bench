/* GliderBench brochure — rendering + the one authored motion (the self-drawing throw). */
(function () {
  "use strict";
  var GB = window.GB;
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var SVGNS = "http://www.w3.org/2000/svg";

  function el(name, attrs, parent) {
    var e = document.createElementNS(SVGNS, name);
    if (attrs) for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function txt(parent, x, y, str, cls, attrs) {
    var t = el("text", Object.assign({ x: x, y: y, class: cls || "" }, attrs || {}), parent);
    t.textContent = str;
    return t;
  }

  /* ---------- theme ---------- */
  var themeBtn = document.getElementById("theme-btn");
  var root = document.documentElement;
  function setTheme(light) {
    root.setAttribute("data-theme", light ? "light" : "dark");
    themeBtn.setAttribute("aria-label", light ? "Switch to night theme" : "Switch to print theme");
    try { localStorage.setItem("gb-theme", light ? "light" : "dark"); } catch (e) {}
  }
  var saved = null;
  try { saved = localStorage.getItem("gb-theme"); } catch (e) {}
  if (saved === "light") setTheme(true);
  themeBtn.addEventListener("click", function () {
    setTheme(root.getAttribute("data-theme") !== "light");
  });

  /* ---------- hero ---------- */
  var heroSvg = document.getElementById("hero-svg");
  var HERO = { groundY: 380, originX: 60, sx: 32, sz: 30 };
  var flight = GB.flights[GB.flights.length - 1]; // v3_calm — the best test flight
  var hero = { svg: heroSvg, g: null, trail: null, gliders: [], cap: document.getElementById("hero-caption") };

  function hx(m) { return HERO.originX + m * HERO.sx; }
  function hy(z) { return HERO.groundY - z * HERO.sz; }

  function buildHero() {
    var svg = hero.svg;
    svg.innerHTML = "";
    var g = el("g", {}, svg); hero.g = g;

    // faint vertical metre guides + ground line
    for (var m = 0; m <= 35; m += 5) {
      el("line", { x1: hx(m), y1: HERO.groundY - 1, x2: hx(m), y2: HERO.groundY + 10, class: "tick-label" }, g)
        .setAttribute("stroke", "var(--line)");
      txt(g, hx(m), HERO.groundY + 26, m + "m", "tick-label", { "text-anchor": "middle" });
    }
    el("line", { x1: 20, y1: HERO.groundY, x2: 1180, y2: HERO.groundY, class: "ground-line", stroke: "var(--line-strong)" }, g);

    // trail path (smooth polyline)
    var d = "M" + flight.pts.map(function (p) { return hx(p[0]).toFixed(1) + "," + hy(p[1]).toFixed(1); }).join(" L");
    hero.trail = el("path", { d: d, class: "trail" }, g);

    // strobed glider glyphs every ~0.4 s
    var n = 12;
    for (var i = 0; i < n; i++) {
      var frac = i / (n - 1);
      var idx = Math.min(flight.pts.length - 1, Math.round(frac * (flight.pts.length - 1)));
      var p = flight.pts[idx];
      var p2 = flight.pts[Math.min(idx + 1, flight.pts.length - 1)];
      var ang = Math.atan2(-(p2[1] - p[1]), p2[0] - p[0]) * 180 / Math.PI;
      var gg = el("g", { transform: "translate(" + hx(p[0]).toFixed(1) + "," + hy(p[1]).toFixed(1) + ") rotate(" + ang.toFixed(1) + ")", class: "glider-wrap" }, g);
      el("path", { d: "M10,0 L-7,-4.2 L-3.4,0 L-7,4.2 Z", class: i === n - 1 ? "glider live" : "glider" }, gg);
      hero.gliders.push(gg);
    }

    // landing tick + score
    var land = el("g", { class: "land-mark" }, g);
    el("line", { x1: hx(flight.max_x), y1: HERO.groundY - 14, x2: hx(flight.max_x), y2: HERO.groundY + 6, stroke: "var(--live)", "stroke-width": 2 }, land);
    txt(land, hx(flight.max_x), HERO.groundY - 24, flight.max_x.toFixed(2) + " m", "score-flag", { fill: "var(--live-text)", "text-anchor": "middle", "font-size": 15 });
    hero.land = land;

    // caption
    hero.cap.textContent = "FIG. 1 — " + flight.id + " · test flight " + flight.n + " of 11 · " +
      flight.t.toFixed(2) + " s · " + flight.max_x.toFixed(2) + " m downrange · strobed every 0.4 s";

    animateHero();
  }

  function animateHero() {
    if (reduce) {
      hero.trail.style.strokeDasharray = "none";
      hero.gliders.forEach(function (g) { g.style.opacity = 1; });
      hero.land.style.opacity = 1;
      return;
    }
    var len = hero.trail.getTotalLength();
    hero.trail.style.strokeDasharray = len;
    hero.trail.style.strokeDashoffset = len;
    hero.gliders.forEach(function (g) { g.style.opacity = 0; });
    hero.land.style.opacity = 0;

    requestAnimationFrame(function () {
      hero.trail.style.transition = "stroke-dashoffset 2.4s cubic-bezier(.16,1,.3,1)";
      hero.trail.style.strokeDashoffset = 0;
      hero.gliders.forEach(function (g, i) {
        var frac = i / (hero.gliders.length - 1);
        g.style.transition = "opacity .35s ease " + (frac * 2.4).toFixed(2) + "s";
        g.style.opacity = 1;
      });
      hero.land.style.transition = "opacity .5s ease 2.5s";
      hero.land.style.opacity = 1;
    });
  }

  /* ---------- leaderboard ---------- */
  function buildLeaderboard() {
    var body = document.getElementById("lb-body");
    var ref = GB.ref_score;
    GB.leaderboard.forEach(function (row) {
      var tr = document.createElement("tr");
      var isModel = row.entry.indexOf("Qwen") === 0 || row.entry.indexOf("LFM") === 0;
      var isRef = row.type === "Reference baseline";
      var isFloor = row.entry === "starter_glider";
      if (isModel) tr.className = "model"; else if (isRef) tr.className = "ref"; else if (isFloor) tr.className = "floor";

      var tdEntry = document.createElement("td");
      tdEntry.innerHTML = '<span class="entry">' + row.entry + '</span><div class="type">' + row.type + '</div>';
      var tdScore = document.createElement("td");
      tdScore.innerHTML = '<span class="score">' + row.score.toFixed(2) + '<span class="u"> m</span></span>';
      tdScore.style.textAlign = "right";
      var tdBar = document.createElement("td");
      tdBar.className = "bar";
      var w = Math.max(2, row.score / ref * 100);
      tdBar.innerHTML = '<div class="track"><div class="fill" style="width:' + w + '%"></div></div>';
      var tdMass = document.createElement("td"); tdMass.innerHTML = '<span class="mono">' + row.mass.toFixed(1) + ' g</span>';
      var tdBrk = document.createElement("td"); tdBrk.className = "brk-cell";
      tdBrk.innerHTML = '<span class="' + (row.br > 0 ? "brk" : "") + '">' + row.br.toFixed(1) + '%</span>';
      var tdNote = document.createElement("td"); tdNote.innerHTML = '<span class="note">' + row.note + '</span>';

      tr.appendChild(tdEntry); tr.appendChild(tdScore); tr.appendChild(tdBar);
      tr.appendChild(tdMass); tr.appendChild(tdBrk); tr.appendChild(tdNote);
      body.appendChild(tr);
    });
  }

  /* ---------- flights plate ---------- */
  function buildFlights() {
    var svg = document.getElementById("flights-svg");
    svg.innerHTML = "";
    var F = { groundY: 360, originX: 40, sx: 26, sz: 40 };
    function fx(m) { return F.originX + m * F.sx; }
    function fy(z) { return F.groundY - z * F.sz; }

    // metre ticks
    for (var m = 0; m <= 40; m += 10) {
      el("line", { x1: fx(m), y1: F.groundY, x2: fx(m), y2: F.groundY + 6, stroke: "var(--line)" }, svg);
      txt(svg, fx(m), F.groundY + 20, m + "m", "tick-label", { "text-anchor": "middle" });
    }
    el("line", { x1: 20, y1: F.groundY, x2: 980, y2: F.groundY, stroke: "var(--line-strong)" }, svg);

    GB.flights.forEach(function (f) {
      var best = f.id === "v3_calm";
      var first = f.n === 1;
      el("path", {
        d: "M" + f.pts.map(function (p) { return fx(p[0]).toFixed(1) + "," + fy(p[1]).toFixed(1); }).join(" L"),
        fill: "none",
        stroke: best ? "var(--live)" : "var(--ink-3)",
        "stroke-width": best ? 2 : 1.2,
        opacity: best ? 1 : (first ? 0.8 : 0.4)
      }, svg);
    });
    // labels
    txt(svg, fx(32.5) - 4, fy(0.136) - 10, "v3_calm · 32.50 m", "score-flag", { fill: "var(--live-text)", "font-size": 12, "text-anchor": "end" });
    txt(svg, fx(21.42) + 4, fy(0.16) + 20, "st_t1 · 21.42 m (first test)", "tick-label", { "font-size": 11 });
  }

  /* ---------- seeds grid ---------- */
  function buildSeeds() {
    var grid = document.getElementById("seed-grid");
    grid.innerHTML = "";
    var max = 44;
    GB.seeds.forEach(function (s) {
      var cell = document.createElement("div");
      cell.className = "seed-cell" + (s.broken ? " broken" : "");
      cell.title = s.name + " · " + s.wind + " · " + (s.broken ? "BROKEN " + s.part : s.x.toFixed(2) + " m");
      var h = Math.max(2, s.x / max * 100);
      var tick = document.createElement("div"); tick.className = "tick";
      tick.style.height = h + "%";
      var lbl = document.createElement("div"); lbl.className = "lbl"; lbl.textContent = s.n;
      cell.appendChild(tick); cell.appendChild(lbl);
      grid.appendChild(cell);
    });
  }

  /* ---------- mission control fig ---------- */
  function buildMcFig() {
    var host = document.getElementById("mc-fig");
    var svg = el("svg", { viewBox: "0 0 420 300", role: "img", "aria-label": "Stylised Mission Control console" }, null);
    host.appendChild(svg);
    // frame
    el("rect", { x: 4, y: 4, width: 412, height: 292, rx: 4, fill: "var(--plate)", stroke: "var(--line-strong)" }, svg);
    // app bar
    el("rect", { x: 4, y: 4, width: 412, height: 26, rx: 4, fill: "var(--raised)", stroke: "var(--line)" }, svg);
    el("circle", { cx: 18, cy: 17, r: 3, fill: "var(--ink-3)" }, svg);
    txt(svg, 30, 21, "MISSION CONTROL", "tick-label", { "font-size": 10, "letter-spacing": ".1em" });
    el("circle", { cx: 396, cy: 17, r: 4, fill: "var(--live)" }, svg); // live dot
    // left: reasoning trace lines
    for (var i = 0; i < 9; i++) {
      el("rect", { x: 18, y: 44 + i * 16, width: (i % 3 === 0 ? 150 : i % 3 === 1 ? 110 : 130), height: 4, rx: 2, fill: "var(--ink-3)", opacity: i === 8 ? 1 : 0.45 }, svg);
    }
    // right top: 3D viewport
    el("rect", { x: 214, y: 40, width: 188, height: 120, rx: 3, fill: "var(--ground)", stroke: "var(--line)" }, svg);
    // a glider silhouette in the viewport
    el("path", { d: "M232,120 L320,96 L390,104 L320,108 Z", fill: "var(--ink)", opacity: 0.9 }, svg);
    el("path", { d: "M300,100 L330,78 L338,80 L312,102 Z", fill: "var(--ink-2)" }, svg);
    txt(svg, 220, 56, "3D GEOMETRY", "tick-label", { "font-size": 9 });
    // right bottom: telemetry + distance chart
    el("rect", { x: 214, y: 170, width: 188, height: 110, rx: 3, fill: "var(--ground)", stroke: "var(--line)" }, svg);
    el("polyline", { points: "222,262 240,240 258,228 276,210 294,196 312,188 330,182 348,178 366,180 384,176", fill: "none", stroke: "var(--live)", "stroke-width": 1.6 }, svg);
    txt(svg, 220, 186, "DISTANCE / FLIGHT", "tick-label", { "font-size": 9 });
    // bottom strip: flight credits
    el("rect", { x: 18, y: 280, width: 384, height: 10, rx: 2, fill: "var(--ground)", stroke: "var(--line)" }, svg);
    el("rect", { x: 18, y: 280, width: 384 * 0.55, height: 10, rx: 2, fill: "var(--ink-3)" }, svg);
  }

  /* ---------- copy button ---------- */
  var copyBtn = document.getElementById("copy-btn");
  copyBtn.addEventListener("click", function () {
    var cmd = copyBtn.getAttribute("data-cmd");
    var done = function () { copyBtn.textContent = "Copied"; setTimeout(function () { copyBtn.textContent = "Copy"; }, 1400); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(cmd).then(done, done);
    } else {
      var ta = document.createElement("textarea"); ta.value = cmd; document.body.appendChild(ta);
      ta.select(); try { document.execCommand("copy"); } catch (e) {} document.body.removeChild(ta); done();
    }
  });

  /* ---------- init ---------- */
  function init() {
    buildHero();
    buildLeaderboard();
    buildFlights();
    buildSeeds();
    buildMcFig();
  }
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(init).catch(init);
  } else {
    init();
  }
  // re-run hero animation if the page becomes visible again after a hidden load
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && reduce === false) { /* no-op: animation runs once */ }
  });
})();