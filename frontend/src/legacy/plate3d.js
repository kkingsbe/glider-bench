// plate3d.js: every Three.js object in Mission Control lives here.
//
//   createPlate(container, { api, runId, mode })   mode "home" | "detail"
//
// "home"   one fixed side-on frame of every test-flight trail on a metre rule, the latest flight
//          strobed every 0.4 s. No render loop: it draws on update, resize and theme change only.
// "detail" the full viewport: glider model, 3D replay and the long-exposure view. It runs a
//          frame loop only while something moves (auto-rotate, playback, a camera easing).
//
// Coordinates, ported from the old UI: body is FRD (+x fwd, +y right, +z down), Earth is Z-up
// (+x downrange, +y left, +z up), Three.js is Y-up. The replay quaternion (qw,qx,qy,qz) is
// FLU to Earth-Z-up and is applied as three.quaternion.set(qx, qz, -qy, qw).

const STYLE_ID = "plate3d-style";
const CSS = `
:where(.plate3d) { position: relative; overflow: hidden; background: var(--plate); }
.plate3d > canvas.pl-canvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; touch-action: none; }
.plate3d > canvas.pl-canvas.grab { cursor: grab; }
.plate3d > canvas.pl-canvas.grabbing { cursor: grabbing; }
.plate3d > canvas.pl-canvas:focus-visible { outline: 2px solid var(--focus); outline-offset: -2px; }
.plate3d .pl-labels { position: absolute; inset: 0; overflow: hidden; pointer-events: none; }
.plate3d .pl-label { position: absolute; left: 0; top: 0; white-space: nowrap; will-change: transform;
  font: 400 12px/14px var(--font-mono); color: var(--ink-2); }
.plate3d .pl-label.ink { color: var(--ink); }
.plate3d .pl-label.brk { color: var(--break-text); }
.plate3d .pl-label.dim { color: var(--ink-3); }
.plate3d .pl-label.idx { color: var(--ink-2); font-size: 10.5px; line-height: 12px; }
.plate3d .pl-label.big { font: 500 13px/16px var(--font-mono); }
.plate3d .pl-note { position: absolute; inset: 0; display: none; place-items: center; text-align: center;
  padding: var(--s4); color: var(--ink-2); font: 400 var(--fs-s)/var(--lh) var(--font-ui); pointer-events: none; }
.plate3d .pl-note.on { display: grid; }
.plate3d .pl-note.pl-corner { place-items: start; text-align: left; } /* clear of the projected reference label */
`;

function injectStyle() {
  if (document.getElementById(STYLE_ID)) return;
  const s = document.createElement("style");
  s.id = STYLE_ID;
  s.textContent = CSS;
  document.head.appendChild(s);
}

// ---------------------------------------------------------------- library loading

let libPromise = null;
function loadLib() {
  if (!libPromise) {
    libPromise = (async () => {
      const THREE = await import("three");
      const [l2, lm, lg, ls, lsg] = await Promise.all([
        import("three/addons/lines/Line2.js"),
        import("three/addons/lines/LineMaterial.js"),
        import("three/addons/lines/LineGeometry.js"),
        import("three/addons/lines/LineSegments2.js"),
        import("three/addons/lines/LineSegmentsGeometry.js"),
      ]);
      return {
        THREE,
        Line2: l2.Line2,
        LineMaterial: lm.LineMaterial,
        LineGeometry: lg.LineGeometry,
        LineSegments2: ls.LineSegments2,
        LineSegmentsGeometry: lsg.LineSegmentsGeometry,
      };
    })().catch((e) => { libPromise = null; throw e; });
  }
  return libPromise;
}

function offlinePlate(container, message) {
  container.classList.add("plate3d");
  const note = document.createElement("div");
  note.className = "pl-note on";
  note.textContent = message || "3D view unavailable offline";
  container.appendChild(note);
  const none = () => {};
  const state = { view: "model", camera: "chase", autoRotate: false, wind: true, playing: false, speed: 1,
    frameIdx: 0, frameCount: 0, flightIndex: null, loading: false, replay: null, available: false };
  return {
    available: false,
    update: none, showFlight: async () => null, setView: none, onFrame: () => none, on: () => none,
    setCamera: none, setAutoRotate: none, resetView: none, setWind: none, play: none, pause: none,
    toggle: none, restart: none, seek: none, setSpeed: none, resize: none,
    getState: () => state,
    dispose() { note.remove(); container.classList.remove("plate3d"); },
  };
}

// ---------------------------------------------------------------- pure helpers

// FRD body -> Three (x fwd, y up, z right)
const b2t = (x, y, z) => [x, -z, y];
// Earth Z-up -> Three
const p2t = (x, y, z) => [x, z, -y];

const ROLE_VARS = {
  ink: "--ink", ink2: "--ink-2", ink3: "--ink-3", old: "--path-old", brk: "--break", ok: "--ok",
  line: "--line", strong: "--line-strong", plate: "--plate",
};
const FALLBACK = {
  ink: "#ece5d6", ink2: "#a59d8e", ink3: "#8a8377", old: "#857d70", brk: "#e5484d", ok: "#8fc98a",
  line: "#2e2a25", strong: "#5a5349", plate: "#0a0908",
};

function eventList(ev) {
  if (Array.isArray(ev)) return ev;
  if (ev && Array.isArray(ev.events)) return ev.events;
  return [];
}
function breakEvents(replay) {
  const out = [];
  for (const ev of eventList(replay && replay.events)) {
    if ((ev.event || ev.type) === "structural_failure") {
      out.push({ t: Number(ev.t_s ?? ev.t ?? 0), component: ev.component || null, detached: ev.detached || [] });
    }
  }
  return out.sort((a, b) => a.t - b.t);
}

// Where the airframe's body-frame points are drawn from. Telemetry is the centre of gravity's path,
// so in flight the mesh hangs from its CG. A design may sit anywhere in its own body frame (a boom
// at z = 1.8 m is legal), so the model inspector centres the airframe's bounds on the stage instead.
const STAGE_CENTRE = [-0.1, 0, -0.05]; // FRD body point the inspector camera looks at
function meshBoundsCentre(spec) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  const eat = (p) => {
    if (!p || p.length < 3) return;
    for (let k = 0; k < 3; k++) { const v = Number(p[k]); if (Number.isFinite(v)) { lo[k] = Math.min(lo[k], v); hi[k] = Math.max(hi[k], v); } }
  };
  for (const b of (spec && spec.booms) || []) { eat(b.start); eat(b.end); }
  for (const p of (spec && spec.panels) || []) for (const q of p.quad || []) eat(q);
  for (const pod of (spec && spec.pods) || []) eat(pod.centroid);
  if (!lo.every(Number.isFinite) || !hi.every(Number.isFinite)) return null;
  return [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2];
}
function meshOrigin(spec, mode) {
  if (!spec) return [0, 0, 0];
  if (mode === "stage") {
    const c = meshBoundsCentre(spec);
    return c ? [c[0] - STAGE_CENTRE[0], c[1] - STAGE_CENTRE[1], c[2] - STAGE_CENTRE[2]] : [0, 0, 0];
  }
  const cg = spec.cg_m;
  return Array.isArray(cg) && cg.length === 3 && cg.every(Number.isFinite) ? cg : [0, 0, 0];
}

function meshSignature(spec) {
  if (!spec) return "none";
  try { return JSON.stringify(spec); } catch { return String(Math.random()); }
}

const FALLBACK_SPEC = {
  name: "glyph",
  booms: [{ name: "fuselage", start: [0.4, 0, 0], end: [-0.65, 0, 0], radius: 0.006, material: "balsa" }],
  pods: [],
  panels: [
    { component: "surface:main_wing:right", quad: [[0.02, 0, 0], [-0.12, 0, 0], [-0.1, 0.45, 0], [0.005, 0.45, 0]] },
    { component: "surface:main_wing:left", quad: [[0.02, 0, 0], [-0.12, 0, 0], [-0.1, -0.45, 0], [0.005, -0.45, 0]] },
    { component: "surface:tail:right", quad: [[-0.55, 0, 0], [-0.65, 0, 0], [-0.65, 0.16, 0], [-0.6, 0.16, 0]] },
    { component: "surface:tail:left", quad: [[-0.55, 0, 0], [-0.65, 0, 0], [-0.65, -0.16, 0], [-0.6, -0.16, 0]] },
  ],
};

/** Downsample frames to at most `max` [x, altitude] points; always keeps the last frame. */
function framesToPoints(frames, max = 110) {
  const n = frames.length;
  const step = Math.max(1, Math.ceil(n / max));
  const pts = [];
  for (let i = 0; i < n; i += step) pts.push([frames[i].x, frames[i].z]);
  const last = frames[n - 1];
  const lp = pts[pts.length - 1];
  if (!lp || lp[0] !== last.x || lp[1] !== last.z) pts.push([last.x, last.z]);
  return pts;
}

function ceil5(v) { return Math.ceil(v / 5) * 5; }
// Gliders in the strobe and the long-exposure view are drawn larger than life so they read at 15 px/m.
const GHOST_SCALE = 1.7;

// ---------------------------------------------------------------- createPlate

export async function createPlate(container, { api, runId, mode = "detail" } = {}) {
  injectStyle();
  const detail = mode === "detail";
  let lib;
  try {
    lib = await loadLib();
  } catch (err) {
    console.warn("3D library unavailable:", err);
    return offlinePlate(container, "3D view unavailable offline");
  }
  const { THREE, Line2, LineMaterial, LineGeometry, LineSegments2, LineSegmentsGeometry } = lib;

  container.classList.add("plate3d");
  const canvas = document.createElement("canvas");
  canvas.className = "pl-canvas" + (detail ? " grab" : "");
  if (detail) {
    canvas.tabIndex = 0;
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", "3D viewport. Drag to orbit, scroll to zoom, arrow keys to orbit.");
  } else {
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", "Test-flight paths over a metre rule");
  }
  const labelsEl = document.createElement("div");
  labelsEl.className = "pl-labels";
  const noteEl = document.createElement("div");
  noteEl.className = "pl-note pl-corner";
  container.append(canvas, labelsEl, noteEl);

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "default" });
  } catch (err) {
    console.warn("WebGL unavailable:", err);
    canvas.remove(); labelsEl.remove(); noteEl.remove();
    return offlinePlate(container, "3D view unavailable: this browser could not start WebGL");
  }

  let disposed = false;
  const size = { w: 1, h: 1 };
  const reducedMotion = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---- palette -----------------------------------------------------------------------------
  const pal = {};
  function readPalette() {
    const cs = getComputedStyle(document.documentElement);
    for (const [k, v] of Object.entries(ROLE_VARS)) pal[k] = cs.getPropertyValue(v).trim() || FALLBACK[k];
    const pc = new THREE.Color(pal.plate);
    pal.light = pc.r + pc.g + pc.b > 1.5;   // light plate, dark ink: the home exposure needs a different opacity
  }
  readPalette();

  const roleMats = new Set();
  const fatMats = new Set();

  function reg(m, role) {
    m.userData.role = role;
    roleMats.add(m);
    m.color.set(pal[role]);
    return m;
  }
  const basicMat = (role, opts = {}) => reg(new THREE.MeshBasicMaterial(opts), role);
  const lambertMat = (role, opts = {}) => reg(new THREE.MeshLambertMaterial(opts), role);
  const lineMat = (role, opts = {}) => reg(new THREE.LineBasicMaterial(opts), role);
  function fatMat(role, linewidth, opts = {}) {
    const m = new LineMaterial({ linewidth, worldUnits: false, ...opts });
    m.resolution.set(size.w, size.h);
    fatMats.add(m);
    return reg(m, role);
  }
  function disposeTree(obj) {
    obj.traverse((o) => {
      if (o.geometry) o.geometry.dispose();
      const ms = o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : [];
      for (const m of ms) { roleMats.delete(m); fatMats.delete(m); m.dispose(); }
      if (o.isInstancedMesh) o.dispose();
      if (o.isArrowHelper && o.dispose) o.dispose();
    });
  }
  function clearGroup(g) {
    for (const c of [...g.children]) { g.remove(c); disposeTree(c); }
  }

  // ---- renderer, scene, camera -------------------------------------------------------------
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(detail ? 40 : 26, 1, 0.02, 600);
  scene.add(new THREE.AmbientLight(0xffffff, 1.9));
  const sun = new THREE.DirectionalLight(0xffffff, 2.1);
  sun.position.set(-3, 9, 6);
  scene.add(sun);

  const world = new THREE.Group();      // ground, rule, reference plane, trails
  const stage = new THREE.Group();      // model-inspector floor and scale bar
  const flightG = new THREE.Group();    // replay ribbons
  const windG = new THREE.Group();
  const trailsG = new THREE.Group();
  const strobeG = new THREE.Group();
  const groundG = new THREE.Group();
  const refG = new THREE.Group();
  const gliderSlot = new THREE.Group(); // holds the current glider group
  world.add(groundG, refG, trailsG, strobeG);
  scene.add(world, stage, flightG, windG, gliderSlot);

  // ---- labels (HTML, projected) -------------------------------------------------------------
  const labels = [];
  const labelGroups = { world: true, stage: false };
  const tmpV = new THREE.Vector3();
  function addLabel(text, v, { group = "world", anchor = "c", cls = "", dy = 0, prio = 0, declutter = false } = {}) {
    const el = document.createElement("span");
    el.className = "pl-label " + cls;
    el.textContent = text;
    el.style.visibility = "hidden";
    labelsEl.appendChild(el);
    const l = { el, v: v.clone(), group, anchor, dy, prio, declutter, w: 0, h: 0 };
    labels.push(l);
    return l;
  }
  function clearLabels(group) {
    for (let i = labels.length - 1; i >= 0; i--) {
      if (labels[i].group === group) { labels[i].el.remove(); labels.splice(i, 1); }
    }
  }
  function updateLabels() {
    const placed = [];
    const order = labels.filter((l) => labelGroups[l.group]).sort((a, b) => b.prio - a.prio);
    for (const l of labels) if (!labelGroups[l.group]) l.el.style.visibility = "hidden";
    for (const l of order) {
      tmpV.copy(l.v).project(camera);
      const x = (tmpV.x * 0.5 + 0.5) * size.w;
      const y = (-tmpV.y * 0.5 + 0.5) * size.h + l.dy;
      if (!l.w) { const r = l.el.getBoundingClientRect(); l.w = r.width || 20; l.h = r.height || 14; }
      const raw = l.anchor === "c" ? x - l.w / 2 : l.anchor === "r" ? x - l.w : x;
      const off = tmpV.z > 1 || x < -20 || x > size.w + 20 || y < -4 || y > size.h + 4;
      const left = Math.max(4, Math.min(size.w - l.w - 4, raw));
      let hide = off;
      if (!hide && l.declutter) {
        for (const p of placed) {
          if (left < p.x1 + 6 && left + l.w > p.x0 - 6 && Math.abs(y - p.y) < l.h + 2) { hide = true; break; }
        }
      }
      if (hide) { l.el.style.visibility = "hidden"; continue; }
      if (l.declutter) placed.push({ x0: left, x1: left + l.w, y });
      l.el.style.visibility = "visible";
      l.el.style.transform = `translate(${left.toFixed(1)}px, ${y.toFixed(1)}px)`;
    }
  }

  // ---- state -------------------------------------------------------------------------------
  const listeners = new Map();
  function on(ev, cb) {
    if (!listeners.has(ev)) listeners.set(ev, new Set());
    listeners.get(ev).add(cb);
    return () => listeners.get(ev).delete(cb);
  }
  function emit(ev, ...args) {
    const set = listeners.get(ev);
    if (set) for (const cb of [...set]) { try { cb(...args); } catch (e) { console.error(e); } }
  }

  const S = {
    view: detail ? "model" : "exposure",
    camera: "chase",
    autoRotate: detail && !reducedMotion,
    wind: true,
    playing: true,
    speed: 1,
    replay: null,
    flightIndex: null,
    frameIdx: 0,
    simTime: 0,
    loading: false,
    design: null,
    paths: null,
    flights: [],
    dragging: false,
  };
  const orbit = {
    model: { yaw: 0.65, pitch: 0.36, dist: 2.0, pan: new THREE.Vector3() },
    orbit: { yaw: 0.65, pitch: 0.36, dist: 5.5, pan: new THREE.Vector3() },
    exposure: { yaw: Math.PI / 2 + 0.1, pitch: 0.24, dist: 40, fit: true, pan: new THREE.Vector3() },
  };
  const HUD_INSET = 230; // px: the page's HUD box at the stage's top-left in detail mode
  const camSnap = { v: true };

  // ---- glider ------------------------------------------------------------------------------
  let glider = null;          // THREE.Group
  let gliderSig = "";
  let gliderComps = new Map(); // component -> { fill, wire }
  let cgMarker = null;
  const ghostMats = {
    fill: lambertMat("ink", { transparent: true, opacity: 0.5, side: THREE.DoubleSide }),
    wire: fatMat("ink", 1.4),
    boom: fatMat("ink", 1.8),
  };

  function buildGlider(spec, { ghost = false, cg = null, glyph = true, origin = "cg" } = {}) {
    // root is what callers pose; g holds the body-frame geometry, shifted so the chosen origin
    // (the CG in flight, the bounds centre on the inspector stage) lands on root's own origin.
    const root = new THREE.Group();
    const g = new THREE.Group();
    root.add(g);
    const comps = new Map();
    const src = spec || (glyph ? FALLBACK_SPEC : { booms: [], panels: [], pods: [] });
    const o = meshOrigin(spec, origin);
    const oT = b2t(o[0], o[1], o[2]);
    g.position.set(-oT[0], -oT[1], -oT[2]);
    const boomRole = { balsa: "ink2", spruce: "ink", carbon: "ink3" };

    // booms: a fat centre line (reads at any scale) plus a cylinder (reads when close)
    const boomPts = [];
    const boomMatsByRole = {};
    for (const b of src.booms || []) {
      const a = new THREE.Vector3(...b2t(b.start[0], b.start[1], b.start[2]));
      const c = new THREE.Vector3(...b2t(b.end[0], b.end[1], b.end[2]));
      const dir = new THREE.Vector3().subVectors(c, a);
      const len = dir.length();
      if (len < 1e-5) continue;
      boomPts.push(a.x, a.y, a.z, c.x, c.y, c.z);
      if (ghost) continue;
      const rad = Math.max(0.004, Number(b.radius || 0.007));
      const role = boomRole[b.material] || "ink2";
      const bm = boomMatsByRole[role] || (boomMatsByRole[role] = lambertMat(role));
      const m = new THREE.Mesh(new THREE.CylinderGeometry(rad, rad, len, 10), bm);
      m.position.copy(a).addScaledVector(dir, 0.5);
      m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
      g.add(m);
    }
    if (boomPts.length) {
      const geo = new LineSegmentsGeometry();
      geo.setPositions(boomPts);
      g.add(new LineSegments2(geo, ghost ? ghostMats.boom : fatMat("ink", 1.8)));
    }
    if (!ghost) {
      const podMat = lambertMat("ink3");
      for (const pod of src.pods || []) {
        const ax = new THREE.Vector3(...b2t(pod.axis[0], pod.axis[1], pod.axis[2])).normalize();
        const geo = new THREE.SphereGeometry(0.5, 20, 14);
        geo.scale(Number(pod.max_diameter_m || 0.03), Number(pod.length_m || 0.2), Number(pod.max_diameter_m || 0.03));
        const m = new THREE.Mesh(geo, podMat);
        m.position.set(...b2t(pod.centroid[0], pod.centroid[1], pod.centroid[2]));
        m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), ax);
        g.add(m);
      }
    }

    // The inspector shows the ordered spar and local upper face of each v2 panel.
    if (!ghost && origin !== "cg") {
      const marks = [];
      const point = v => new THREE.Vector3(...b2t(...v));
      for (const p of src.panels || []) {
        if (!p.spar || !p.normal) continue;
        const [a, b] = p.spar.map(point);
        const from = a.clone().lerp(b, 0.5);
        const tip = from.clone().addScaledVector(point(p.normal), 0.035);
        const back = from.clone().lerp(tip, 0.70);
        const width = b.clone().sub(a).normalize().multiplyScalar(0.005);
        marks.push(...a.toArray(), ...b.toArray(), ...from.toArray(), ...tip.toArray());
        for (const sign of [-1, 1]) marks.push(...tip.toArray(), ...back.clone().addScaledVector(width, sign).toArray());
      }
      if (marks.length) {
        const lines = new LineSegmentsGeometry();
        lines.setPositions(marks);
        g.add(new LineSegments2(lines, fatMat("ink", 1.6)));
      }
      for (const xyz of src.joints || []) {
        const dot = new THREE.Mesh(new THREE.SphereGeometry(0.006, 10, 8), basicMat("ink"));
        dot.position.copy(point(xyz));
        g.add(dot);
      }
    }

    // panels grouped by component: one fill mesh and one outline per component
    const byComp = new Map();
    for (const p of src.panels || []) {
      if (!p.quad || p.quad.length < 4) continue;
      const key = p.component || `${p.surface}:${p.side}`;
      if (!byComp.has(key)) byComp.set(key, []);
      byComp.get(key).push(p.quad.map((q) => b2t(q[0], q[1], q[2])));
    }
    for (const [key, quads] of byComp) {
      const tri = [];
      const seg = [];
      for (const v of quads) {
        tri.push(...v[0], ...v[1], ...v[2], ...v[0], ...v[2], ...v[3]);
        seg.push(...v[0], ...v[1], ...v[1], ...v[2], ...v[2], ...v[3], ...v[3], ...v[0]);
      }
      const fg = new THREE.BufferGeometry();
      fg.setAttribute("position", new THREE.BufferAttribute(new Float32Array(tri), 3));
      fg.computeVertexNormals();
      const wg = new LineSegmentsGeometry();
      wg.setPositions(seg);
      const fill = ghost ? ghostMats.fill : lambertMat("ink", { transparent: true, opacity: 0.58, side: THREE.DoubleSide });
      const wire = ghost ? ghostMats.wire : fatMat("ink", 1.4);
      g.add(new THREE.Mesh(fg, fill), new LineSegments2(wg, wire));
      if (!ghost) comps.set(key, { fill, wire });
    }

    if (!ghost && cg && cg.length === 3) {
      const grp = new THREE.Group();
      const p = b2t(cg[0], cg[1], cg[2]);
      grp.position.set(p[0], p[1], p[2]);
      const dot = new THREE.Mesh(new THREE.SphereGeometry(0.012, 16, 12), basicMat("ink"));
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.034, 0.0022, 8, 40), basicMat("ink"));
      ring.rotation.y = Math.PI / 2;
      const ring2 = new THREE.Mesh(new THREE.TorusGeometry(0.034, 0.0022, 8, 40), basicMat("ink"));
      ring2.rotation.x = Math.PI / 2;
      grp.add(dot, ring, ring2);
      g.add(grp);
      cgMarker = grp;
    }
    root.userData.comps = comps;
    return root;
  }

  function currentSpec() {
    if (S.view === "model" || !S.replay) return S.design ? S.design.mesh : null;
    return S.replay.mesh || (S.design && S.design.mesh) || null;
  }
  function syncGlider() {
    const spec = currentSpec();
    const wantCg = S.view === "model" ? (S.design && S.design.cg_m) || null : null;
    const origin = S.view === "model" ? "stage" : "cg";
    const sig = meshSignature(spec) + "|" + origin + "|" + (wantCg ? wantCg.join(",") : "") + (spec ? "" : "|glyph");
    if (glider && sig === gliderSig) return;
    if (glider) { gliderSlot.remove(glider); disposeTree(glider); }
    cgMarker = null;
    brokenSig = "";
    glider = buildGlider(spec, { cg: wantCg, glyph: S.view !== "model", origin });
    gliderComps = glider.userData.comps;
    gliderSig = sig;
    gliderSlot.add(glider);
    applyPalette();
    if (S.view !== "model") applyFrame(S.frameIdx, false); else poseGliderForModel();
  }
  function poseGliderForModel() {
    gliderSlot.position.set(0, 0, 0);
    gliderSlot.quaternion.identity();
    gliderSlot.scale.setScalar(1);
    if (cgMarker) cgMarker.visible = true;
    setBroken(new Set());
  }

  let brokenSig = "";
  function setBroken(set) {
    const sig = [...set].sort().join("|");
    if (sig === brokenSig) return;
    brokenSig = sig;
    for (const [comp, { fill, wire }] of gliderComps) {
      const isBroken = set.has(comp) || set.has(`surface:${comp}`);
      fill.userData.role = isBroken ? "brk" : "ink";
      wire.userData.role = isBroken ? "brk" : "ink";
      fill.opacity = isBroken ? 0.4 : 0.58;
      fill.color.set(pal[fill.userData.role]);
      wire.color.set(pal[wire.userData.role]);
    }
  }

  // ---- ground, rule and reference plane ------------------------------------------------------
  const geo = { xMin: 0, xMax: 35, maxAlt: 5, ref: null };
  let gridNear = null, gridFar = null, ruleG = null, refPlane = null, refMat = null;
  const HOME_VERTICALS = false;   // faint verticals every 10 m on the home plate
  const HOME_REF_OVER = 0.8;      // m: how far the reference line runs above the tallest flight
  const altG = new THREE.Group();
  groundG.add(altG);
  let groundSig = "";

  function makeGrid(x0, x1, zHalf, step, role) {
    const pts = [];
    for (let x = Math.ceil(x0 / step) * step; x <= x1 + 1e-6; x += step) pts.push(x, 0, -zHalf, x, 0, zHalf);
    for (let z = -zHalf; z <= zHalf + 1e-6; z += step) pts.push(x0, 0, z, x1, 0, z);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pts), 3));
    return new THREE.LineSegments(g, lineMat(role));
  }

  function buildRule(x0, x1, unit, h, d, z0) {
    // alternating ink / dark blocks, one per `unit`
    const n = Math.max(1, Math.round((x1 - x0) / unit));
    const box = new THREE.BoxGeometry(unit, h, d);
    const evenN = Math.ceil(n / 2), oddN = Math.floor(n / 2);
    const a = new THREE.InstancedMesh(box, basicMat("ink"), evenN);
    const b = new THREE.InstancedMesh(box, basicMat("line"), Math.max(oddN, 1));
    const m = new THREE.Matrix4();
    let ia = 0, ib = 0;
    for (let i = 0; i < n; i++) {
      m.makeTranslation(x0 + (i + 0.5) * unit, h / 2, z0 + d / 2);
      if (i % 2 === 0) a.setMatrixAt(ia++, m); else b.setMatrixAt(ib++, m);
    }
    a.count = ia; b.count = ib;
    a.instanceMatrix.needsUpdate = true; b.instanceMatrix.needsUpdate = true;
    const g = new THREE.Group();
    g.add(a, b);
    // baseline: a hairline along the rule's far edge so the dark blocks stay legible
    const lg = new THREE.BufferGeometry();
    lg.setAttribute("position", new THREE.BufferAttribute(new Float32Array([x0, h, z0, x1, h, z0, x0, 0, z0 + d, x1, 0, z0 + d]), 3));
    g.add(new THREE.LineSegments(lg, lineMat("ink3")));
    return g;
  }

  // home: a quiet field, not a rule. A 1 px ground line, a short tick every 5 m, and a faint vertical every 10 m.
  function buildHomeGround(x0, x1, top) {
    const tick = 0.22;
    const g = new THREE.Group();
    const ground = [x0, 0, 0, x1, 0, 0];
    const ticks = [];
    const verts = [];
    for (let x = Math.ceil(x0 / 5) * 5; x <= x1 + 1e-6; x += 5) {
      ticks.push(x, 0, 0, x, -tick, 0);
      if (x % 10 === 0 && x > x0 + 1e-6) verts.push(x, 0, 0, x, top, 0);
    }
    const seg = (pts, role) => {
      const bg = new THREE.BufferGeometry();
      bg.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pts), 3));
      return new THREE.LineSegments(bg, lineMat(role));
    };
    if (HOME_VERTICALS && verts.length) g.add(seg(verts, "line"));
    g.add(seg(ground.concat(ticks), "ink3"));
    return g;
  }

  function buildGround() {
    const sig = [geo.xMin, geo.xMax, geo.ref, Math.round(geo.maxAlt * 2)].join("|");
    if (sig === groundSig) return;
    groundSig = sig;
    clearGroup(groundG); clearGroup(refG); clearLabels("world-ground"); clearLabels("world-alt");
    groundG.add(altG); clearGroup(altG); refPlane = null;
    const { xMin, xMax } = geo;
    refMat = null;
    if (detail) {
      gridNear = makeGrid(xMin, xMax, 3, 5, "line");
      gridFar = makeGrid(Math.min(xMin, -5) - 5, xMax + 10, 30, 5, "line");
      groundG.add(gridNear, gridFar);
      ruleG = buildRule(xMin, xMax, 1, 0.14, 0.4, 0.05);
      groundG.add(ruleG);
    } else {
      groundG.add(buildHomeGround(xMin, xMax, Math.max(4, Math.ceil(geo.maxAlt / 2) * 2)));
    }
    labelsDirtyGround();
    // altitude scale: a tick every 2 m at the left end of the ground
    {
      const top = Math.max(4, Math.ceil(geo.maxAlt / 2) * 2);
      const pts = [];
      for (let y = 2; y <= top; y += 2) {
        pts.push(xMin, y, 0, xMin + 0.3, y, 0);
        // label sits left of the axis, so the tick can't be misread as a minus sign
        addLabel(y === top ? `${y} m` : String(y), new THREE.Vector3(xMin - 0.25, y, 0), { group: "world-alt", anchor: "r", dy: -7, cls: "dim", prio: 0.5 + (top - y) * 0.01, declutter: true });
      }
      pts.push(xMin, 0, 0, xMin, top, 0);   // thin axis line the ticks hang off
      const ag = new THREE.BufferGeometry();
      ag.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pts), 3));
      altG.add(new THREE.LineSegments(ag, lineMat("ink3")));
    }
    // home: the reference is one dashed vertical, the line to beat, with its label at the top
    if (!detail) {
      if (geo.ref != null) {
        const H = geo.maxAlt + HOME_REF_OVER;
        const lg = new LineGeometry();
        lg.setPositions([geo.ref, 0, 0, geo.ref, H, 0]);
        refMat = fatMat("ink3", 1.2, { dashed: true, dashSize: 0.1, gapSize: 0.14, transparent: true, depthTest: false, depthWrite: false });
        const line = new Line2(lg, refMat);
        line.computeLineDistances();
        line.renderOrder = 1;
        refG.add(line);
        const name = (S.paths && S.paths.reference && S.paths.reference.name) || "reference";
        addLabel(`${name} ${geo.ref.toFixed(2)} m`, new THREE.Vector3(geo.ref, H, 0), { group: "world-ground", anchor: "c", dy: -19, cls: "dim", prio: 2 });
      }
    } else
    // reference plane
    if (geo.ref != null) {
      const H = Math.max(6, geo.maxAlt * 1.35);
      const zH = 2.5;
      const pts = [geo.ref, 0, -zH, geo.ref, 0, zH, geo.ref, H, zH, geo.ref, H, -zH, geo.ref, 0, -zH];
      const lg = new LineGeometry();
      lg.setPositions(pts);
      const line = new Line2(lg, fatMat("ink3", 1, { dashed: true, dashSize: 0.3, gapSize: 0.3 }));
      line.computeLineDistances();
      refG.add(line);
      const pg = new THREE.PlaneGeometry(zH * 2, H);
      const plane = new THREE.Mesh(pg, basicMat("ink3", { transparent: true, opacity: 0.07, side: THREE.DoubleSide, depthWrite: false }));
      plane.rotation.y = Math.PI / 2;
      plane.position.set(geo.ref, H / 2, 0);
      refG.add(plane);
      refPlane = plane;
      const name = (S.paths && S.paths.reference && S.paths.reference.name) || "reference";
      addLabel(`reference ${name} · ${geo.ref.toFixed(2)} m`, new THREE.Vector3(geo.ref, H, 0), { group: "world-ground", anchor: "r", dy: -16, cls: "dim" });
    }
    applyPalette();
  }
  function labelsDirtyGround() {
    labelGroups["world-ground"] = labelGroups.world;
    for (let x = Math.ceil(geo.xMin / 5) * 5; x <= geo.xMax + 1e-6; x += 5) {
      const last = x + 5 > geo.xMax + 1e-6;
      addLabel(last ? `${x} m` : String(x), new THREE.Vector3(x, 0, detail ? 0.5 : 0), { group: "world-ground", anchor: "c", dy: detail ? 5 : 8, cls: "dim" });
    }
  }

  // ---- model stage ---------------------------------------------------------------------------
  function buildStage() {
    const g = new THREE.LineSegments(
      (() => {
        const pts = [];
        const half = 1.2, y = -0.35, step = 0.1;
        for (let v = -half; v <= half + 1e-6; v += step) pts.push(v, y, -half, v, y, half, -half, y, v, half, y, v);
        const bg = new THREE.BufferGeometry();
        bg.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pts), 3));
        return bg;
      })(),
      lineMat("line"),
    );
    stage.add(g);
    // 10 cm scale bar along the front edge
    const bar = buildRule(-0.5, 0.5, 0.1, 0.012, 0.03, 0.5);
    bar.position.y = -0.35;
    stage.add(bar);
    addLabel("0", new THREE.Vector3(-0.5, -0.35, 0.53), { group: "stage", dy: 6, cls: "dim" });
    addLabel("1 m", new THREE.Vector3(0.5, -0.35, 0.53), { group: "stage", dy: 6, cls: "dim" });
  }
  if (detail) buildStage();

  // ---- trails --------------------------------------------------------------------------------
  let trailData = [];      // { index, wind, x_land_m, structural_failure, break_component, points, breakAt }
  let trailObjs = [];      // { index, solid:[Line2], post:Line2|null, cross:[Line2] }
  let trailSig = "";
  const flightCache = new Map();

  function getFlight(index) {
    if (!flightCache.has(index)) {
      const p = Promise.resolve(api.flight(runId, index)).catch((e) => { flightCache.delete(index); throw e; });
      flightCache.set(index, p);
    }
    return flightCache.get(index);
  }

  function trailFromPayload(f, payload) {
    const frames = payload.frames || [];
    const points = frames.length ? framesToPoints(frames) : [];
    let breakAt = null;
    const be = breakEvents(payload);
    if (be.length && frames.length) {
      const fr = frames.find((q) => q.t >= be[0].t) || frames[frames.length - 1];
      breakAt = { x: fr.x, z: fr.z, t: be[0].t, component: be[0].component };
    }
    return { ...f, points, breakAt };
  }

  function normaliseTrails() {
    const list = [];
    if (S.paths && Array.isArray(S.paths.flights)) {
      for (const f of S.paths.flights) {
        const known = trailData.find((t) => t.index === f.index && t.points.length && t.fromFetch);
        const pts = f.points || [];
        const bp = f.break_index != null ? pts[f.break_index] : null;
        const fromPaths = bp ? { x: bp[0], z: bp[1], t: null, component: f.break_component } : null;
        list.push(known && f.structural_failure && !fromPaths ? { ...f, points: known.points, breakAt: known.breakAt, fromFetch: true } : { ...f, points: pts, breakAt: fromPaths });
      }
    } else {
      for (const f of S.flights || []) {
        const known = trailData.find((t) => t.index === f.index && t.fromFetch);
        list.push(known || { index: f.index, wind: f.wind, x_land_m: f.x_land_m, structural_failure: !!f.structural_failure, break_component: f.break_component, points: [], breakAt: null });
      }
    }
    list.sort((a, b) => a.index - b.index);
    trailData = list;
  }

  let fetchQueue = 0;
  function ensureDetails() {
    // fetch full telemetry only where the paths summary is not enough: no paths at all, or a break
    for (const t of trailData) {
      const needs = (!S.paths && !t.fromFetch) || (t.structural_failure && !t.breakAt && !t.fromFetch);
      if (!needs || t.fetching || fetchQueue >= 3) continue;
      t.fetching = true;
      fetchQueue++;
      getFlight(t.index).then((payload) => {
        if (disposed) return;
        const done = trailFromPayload(t, payload);
        const slot = trailData.findIndex((q) => q.index === t.index);
        if (slot >= 0) trailData[slot] = { ...done, fromFetch: true };
        refresh({ trails: true });
      }).catch(() => { t.fetching = false; t.fetchFailed = true; }).finally(() => { fetchQueue--; if (!disposed) ensureDetails(); });
    }
  }

  function trailPositions(points, from = 0, to = points.length - 1) {
    const out = [];
    for (let i = from; i <= to; i++) out.push(points[i][0], Math.max(0, points[i][1]), 0);
    return out;
  }

  function buildTrails() {
    clearGroup(trailsG); clearLabels("world-trails");
    labelGroups["world-trails"] = labelGroups.world;
    trailObjs = [];
    if (!trailData.length) return;
    const latest = trailData[trailData.length - 1].index;
    const best = trailData.reduce((m, t) => (t.x_land_m > (m ? m.x_land_m : -Infinity) ? t : m), null);
    let breakLabels = 0;
    for (const t of trailData) {
      if (!t.points || t.points.length < 2) continue;
      const obj = { index: t.index, solid: [], post: null, cross: [] };
      const broke = t.structural_failure;
      const bi = broke && t.breakAt ? nearestPoint(t.points, t.breakAt.x, t.breakAt.z) : -1;
      const mk = (pos, dashed) => {
        const lg = new LineGeometry();
        lg.setPositions(pos);
        const m = fatMat(broke ? "brk" : detail ? "old" : "ink", detail ? 1.2 : 1.4,
          { ...(dashed ? { dashed: true, dashSize: 0.22, gapSize: 0.26 } : {}), ...(detail ? {} : { transparent: true, depthTest: false, depthWrite: false }) });
        const l = new Line2(lg, m);
        if (dashed) l.computeLineDistances();
        trailsG.add(l);
        return l;
      };
      if (bi > 0 && bi < t.points.length - 1) {
        obj.solid.push(mk(trailPositions(t.points, 0, bi), false));
        obj.post = mk(trailPositions(t.points, bi, t.points.length - 1), true);
      } else {
        obj.solid.push(mk(trailPositions(t.points), false));
      }
      if (broke && t.breakAt) {
        const { x, z } = t.breakAt;
        const s = 0.42;
        for (const [dx, dz] of [[1, 1], [1, -1]]) {
          const lg = new LineGeometry();
          lg.setPositions([x - dx * s, z - dz * s, 0, x + dx * s, z + dz * s, 0]);
          const l = new Line2(lg, fatMat("brk", 2, detail ? {} : { transparent: true, depthTest: false, depthWrite: false }));
          if (!detail) l.renderOrder = 5;
          trailsG.add(l);
          obj.cross.push(l);
        }
        if (breakLabels < 3) {
          breakLabels++;
          const comp = (t.breakAt.component || t.break_component || "").replace(/^surface:/, "").replace(/:/g, " ").replace(/_/g, " ");
          addLabel(`#${t.index} ${t.wind} · break${comp ? ", " + comp : ""} · ${t.x_land_m.toFixed(1)} m`,
            new THREE.Vector3(x, z + 0.9, 0), { group: "world-trails", anchor: "l", dy: -8, cls: "brk", prio: 3, declutter: true });
        }
      }
      trailObjs.push(obj);
    }
    // landing labels: latest and best in full, every other flight as a small "#n" that declutters first
    const lat = trailData[trailData.length - 1];
    for (const t of trailData) {
      if (t === lat || t === best || !(t.points && t.points.length > 1)) continue;
      addLabel(`#${t.index}`, new THREE.Vector3(t.x_land_m, 0, detail ? 0.5 : 0), { group: "world-trails", anchor: "c", dy: detail ? 22 : 27, cls: "dim idx", prio: 1, declutter: true });
    }
    const lab = (t, text, cls, prio, dy) => addLabel(text, new THREE.Vector3(t.x_land_m, 0, detail ? 0.5 : 0),
      { group: "world-trails", anchor: "c", dy, cls, prio, declutter: true });
    if (best && best !== lat && best.x_land_m > 0) {
      // second row when it sits close to the latest label, so "best" always survives
      const near = lat && Math.abs(best.x_land_m - lat.x_land_m) < 14;
      lab(best, `#${best.index} ${best.wind} · best ${best.x_land_m.toFixed(1)} m`, "", 3.5, detail ? (near ? 38 : 22) : (near ? 47 : 26));
    }
    if (lat) lab(lat, `#${lat.index} ${lat.wind} · ${lat.x_land_m.toFixed(1)} m`, detail ? "ink" : "ink big", 4, detail ? 22 : 26);
    restyleTrails();
  }
  function nearestPoint(points, x, z) {
    let bi = -1, bd = Infinity;
    for (let i = 0; i < points.length; i++) {
      const d = (points[i][0] - x) ** 2 + (points[i][1] - z) ** 2;
      if (d < bd) { bd = d; bi = i; }
    }
    return bi;
  }
  // home: a long exposure. Flights are bone ink at low opacity so overlaps build up; the best flight and the
  // latest are full strength, breaks stay red. Draw order: latest, best, breaks, the rest.
  const HOME_OLD_A = { dark: 0.48, light: 0.42 };
  function restyleHomeTrails() {
    const latest = trailData[trailData.length - 1].index;
    const best = trailData.reduce((m, t) => (t.x_land_m > (m ? m.x_land_m : -Infinity) ? t : m), null);
    for (const o of trailObjs) {
      const t = trailData.find((q) => q.index === o.index);
      const broke = t && t.structural_failure;
      const isLatest = o.index === latest;
      const isBest = !!best && o.index === best.index;
      let role = "ink", w = 1.5, a = pal.light ? HOME_OLD_A.light : HOME_OLD_A.dark, order = 1;
      if (isLatest) { w = 2.4; a = 1; order = 4; }
      else if (isBest) { w = 2; a = 1; order = 3; }
      if (broke) { role = "brk"; a = 1; if (!isLatest) { w = Math.max(w, 1.6); order = Math.max(order, 2); } }
      for (const l of [...o.solid, o.post].filter(Boolean)) {
        l.material.userData.role = role;
        l.material.linewidth = w;
        l.material.opacity = a;
        l.material.color.set(pal[role]);
        l.renderOrder = order;
      }
    }
  }
  function restyleTrails() {
    if (!trailData.length) return;
    if (!detail) { restyleHomeTrails(); return; }
    const latest = trailData[trailData.length - 1].index;
    for (const o of trailObjs) {
      const t = trailData.find((q) => q.index === o.index);
      const broke = t && t.structural_failure;
      const selected = o.index === S.flightIndex && detail;
      const isLatest = o.index === latest;
      const role = broke ? "brk" : (selected || isLatest) ? "ink" : "old";
      const w = selected ? 2.4 : isLatest ? 1.8 : 1.2;
      for (const l of [...o.solid, o.post].filter(Boolean)) {
        l.material.userData.role = role;
        l.material.linewidth = w;
        l.material.color.set(pal[role]);
        l.renderOrder = selected ? 3 : isLatest ? 2 : 1;
      }
    }
  }

  // ---- strobes (home) -------------------------------------------------------------------------
  let strobeIdx = -1;
  let strobePayload = null;
  function buildStrobes() {
    clearGroup(strobeG);
    const src = detail ? S.replay : strobePayload;
    if (!src || (!detail && !trailData.length)) return;
    const frames = src.frames || [];
    if (!frames.length) return;
    // The flight's own recorded airframe first: the current design may have changed since it flew.
    const spec = src.mesh || (S.design && S.design.mesh) || null;
    const last = frames[frames.length - 1].t;
    let fi = 0;
    for (let tk = 0; tk <= last + 1e-6; tk += 0.4) {
      while (fi < frames.length - 1 && frames[fi].t < tk - 1e-6) fi++;
      const f = frames[fi];
      const gl = buildGlider(spec, { ghost: true });
      gl.scale.setScalar(GHOST_SCALE);
      gl.position.set(f.x, Math.max(0.02, f.z), 0);
      gl.quaternion.set(f.qx, f.qz, -f.qy, f.qw);
      strobeG.add(gl);
    }
    applyPalette();
  }
  function ensureStrobes() {
    if (detail || !trailData.length) return;
    const latest = trailData[trailData.length - 1].index;
    if (latest === strobeIdx) return;
    strobeIdx = latest;
    getFlight(latest).then((p) => {
      if (disposed || strobeIdx !== latest) return;
      strobePayload = p;
      buildStrobes();
      requestRender();
    }).catch(() => {});
  }

  // ---- replay ribbons and wind -----------------------------------------------------------------
  let ribbons = null; // { full3, done3, shadow, fullFlat, doneFlat, n }
  function buildRibbons() {
    if (ribbons) { for (const k of ["full3", "done3", "shadow", "fullFlat", "doneFlat"]) { flightG.remove(ribbons[k]); disposeTree(ribbons[k]); } ribbons = null; }
    const frames = S.replay && S.replay.frames;
    if (!frames || frames.length < 2) return;
    const p3 = [], pf = [], ps = [];
    for (const f of frames) {
      const a = p2t(f.x, f.y, f.z);
      p3.push(a[0], a[1], a[2]);
      pf.push(f.x, Math.max(0, f.z), 0);
      ps.push(f.x, 0.01, a[2]);
    }
    const mk = (pos, role, w, extra = {}) => {
      const lg = new LineGeometry();
      lg.setPositions(pos);
      const l = new Line2(lg, fatMat(role, w, extra));
      if (extra.dashed) l.computeLineDistances();
      flightG.add(l);
      return l;
    };
    ribbons = {
      full3: mk(p3, "old", 1.2),
      done3: mk(p3, "ink", 2.2),
      shadow: mk(ps, "strong", 1, { dashed: true, dashSize: 0.3, gapSize: 0.3 }),
      fullFlat: mk(pf, "old", 1.2),
      doneFlat: mk(pf, "ink", 2.4),
      n: frames.length,
    };
    ribbons.done3.renderOrder = 2; ribbons.doneFlat.renderOrder = 2;
    applyPalette();
    updateRibbonVisibility();
  }
  function updateRibbonVisibility() {
    if (!ribbons) return;
    const rep = S.view === "replay", exp = S.view === "exposure";
    ribbons.full3.visible = ribbons.done3.visible = ribbons.shadow.visible = rep;
    ribbons.fullFlat.visible = ribbons.doneFlat.visible = exp;
  }
  function setRibbonProgress(i) {
    if (!ribbons) return;
    const k = Math.max(0, Math.min(ribbons.n - 1, i));
    ribbons.done3.geometry.instanceCount = k;
    ribbons.doneFlat.geometry.instanceCount = k;
  }

  const arrows = [];
  for (let i = 0; i < 5; i++) {
    const a = new THREE.ArrowHelper(new THREE.Vector3(1, 0, 0), new THREE.Vector3(), 1, 0xffffff, 0.2, 0.12);
    a.visible = false;
    windG.add(a);
    arrows.push(a);
  }
  function updateWind(i) {
    const probes = S.replay && S.replay.wind_probes && S.replay.wind_probes[i];
    const show = S.view === "replay" && S.wind && probes && probes.length;
    for (let k = 0; k < arrows.length; k++) {
      const a = arrows[k];
      const pr = show ? probes[k] : null;
      if (!pr) { a.visible = false; continue; }
      const orig = new THREE.Vector3(...p2t(pr[0], pr[1], pr[2]));
      const dir = new THREE.Vector3(...p2t(pr[3], pr[4], pr[5]));
      const mag = dir.length();
      if (mag < 0.08) { a.visible = false; continue; }
      const len = Math.min(2.6, 0.35 + mag * 0.32);
      a.position.copy(orig);
      a.setDirection(dir.normalize());
      a.setLength(len, Math.min(0.45, len * 0.28), 0.14);
      a.visible = true;
    }
  }

  // ---- replay frames ---------------------------------------------------------------------------
  const frameCbs = new Set();
  function applyFrame(idx, syncTime = true) {
    const rep = S.replay;
    if (!rep || !rep.frames || !rep.frames.length) return;
    const i = Math.max(0, Math.min(rep.frames.length - 1, Math.round(idx)));
    S.frameIdx = i;
    const f = rep.frames[i];
    if (syncTime) S.simTime = Number(f.t) || 0;
    if (S.view !== "model" && glider) {
      gliderSlot.scale.setScalar(S.view === "exposure" ? GHOST_SCALE : 1);
      if (S.view === "exposure") gliderSlot.position.set(f.x, Math.max(0, f.z), 0);
      else gliderSlot.position.set(...p2t(f.x, f.y, f.z));
      gliderSlot.quaternion.set(f.qx, f.qz, -f.qy, f.qw);
      if (cgMarker) cgMarker.visible = false;
      const broken = new Set();
      for (const ev of breakEvents(rep)) if (ev.t <= f.t && ev.component) {
        broken.add(ev.component);
        for (const id of ev.detached) broken.add(id);
      }
      setBroken(broken);
    }
    updateWind(i);
    setRibbonProgress(i);
    for (const cb of [...frameCbs]) { try { cb(i, f, rep); } catch (e) { console.error(e); } }
    requestRender();
  }

  // ---- view switching ----------------------------------------------------------------------------
  function applyView() {
    const v = S.view;
    const worldOn = v !== "model";
    world.visible = worldOn;
    stage.visible = v === "model";
    flightG.visible = worldOn;
    windG.visible = v === "replay";
    trailsG.visible = v === "exposure";
    strobeG.visible = !detail || v === "exposure";
    gliderSlot.visible = detail ? (v === "model" || !!S.replay) : false;
    refG.visible = worldOn;
    if (refPlane) refPlane.visible = v !== "replay";   // Replay keeps only the dashed edge
    if (ruleG) ruleG.visible = v !== "replay";         // and the grid + tick labels, not the metre blocks
    altG.visible = v === "exposure" || !detail;
    labelGroups["world-alt"] = altG.visible;
    if (gridNear) gridNear.visible = v !== "replay";
    if (gridFar) gridFar.visible = v === "replay";
    labelGroups.world = worldOn;
    labelGroups["world-ground"] = worldOn;
    labelGroups["world-trails"] = v === "exposure" || !detail;
    labelGroups.stage = v === "model";
    updateRibbonVisibility();
    updateWind(S.frameIdx);
  }

  function setView(v) {
    if (!detail) return;
    if (!["model", "replay", "exposure"].includes(v)) return;
    if (v === "replay" && !S.replay) { pendingView = "replay"; emit("state", getState()); return; }
    S.view = v;
    syncGlider();
    applyView();
    if (v === "model") poseGliderForModel(); else applyFrame(S.frameIdx, false);
    camSnap.v = true;
    layoutCamera();
    requestRender();
    emit("view", v);
    emit("state", getState());
  }
  let pendingView = null;

  // ---- camera -------------------------------------------------------------------------------------
  const desiredPos = new THREE.Vector3();
  const desiredLook = new THREE.Vector3();
  const lookNow = new THREE.Vector3();
  let homeFit = null;
  const HOME_EL = 7;   // degrees of camera elevation on the home plate

  function orbitPos(o, target, out) {
    return out.set(
      target.x + o.dist * Math.cos(o.pitch) * Math.cos(o.yaw),
      target.y + o.dist * Math.sin(o.pitch),
      target.z + o.dist * Math.cos(o.pitch) * Math.sin(o.yaw),
    );
  }
  function exposureInset() { return detail && S.view === "exposure" && size.w >= 720 ? HUD_INSET : 0; }
  function fitDistance(inset = 0) {
    const w = geo.xMax - geo.xMin + 3;
    const vf = THREE.MathUtils.degToRad(camera.fov);
    const aspect = camera.aspect * Math.max(0.3, (size.w - inset) / size.w);
    const dW = (w / 2) / (Math.tan(vf / 2) * aspect);
    const dH = ((geo.maxAlt * 1.3 + 1.5) / 0.7 / 2) / Math.tan(vf / 2);
    return Math.max(dW, dH) * 1.03;
  }
  function layoutCamera() {
    if (!detail) {
      // fixed side-on frame that fills the plate: 0 m near the left edge (room for the altitude numerals), the last
      // metre near the right edge, the ground line high enough to leave the landing labels below it, and the tallest
      // flight (plus the reference label) under the top edge. Whichever of width and height binds sets the scale.
      const W = size.w, H = size.h;
      const reserve = H < 260 ? 62 : 74;                         // px under the ground line: tick numerals, landing labels
      const groundY0 = Math.min(H * 0.84, H - reserve);
      const mL = 44, mR = 22, topPad = 46;
      const xr = Math.max(1, geo.xMax - geo.xMin);
      const pxW = (W - mL - mR) / xr;
      const pxH = Math.max(1, groundY0 - topPad) / Math.max(4, geo.maxAlt);
      const px = Math.max(1, Math.min(pxW, pxH));
      // a tall plate (width binds): lift the ground so the spare height is not all above the flights
      const groundY = groundY0 - Math.max(0, groundY0 - topPad - Math.max(4, geo.maxAlt) * px - 30) * 0.5;
      const left0 = mL + Math.max(0, (W - mL - mR - xr * px) / 2);   // centre the field when height binds
      const vf = THREE.MathUtils.degToRad(camera.fov);
      const dist = (H / px) / 2 / Math.tan(vf / 2);
      const cx = geo.xMin + (W / 2 - left0) / px;
      const cy = (groundY - H / 2) / px;
      const el = THREE.MathUtils.degToRad(HOME_EL);
      camera.position.set(cx, cy + Math.sin(el) * dist, Math.cos(el) * dist);
      camera.lookAt(cx, cy, 0);
      camera.updateMatrixWorld();
      if (refMat) { refMat.dashSize = 2 / px; refMat.gapSize = 3 / px; }   // the table's reference dash: 2 px on, 3 px off
      return;
    }
    if (S.view === "exposure" && orbit.exposure.fit) orbit.exposure.dist = fitDistance(exposureInset());
  }
  function exposureTarget(out) {
    const vf = THREE.MathUtils.degToRad(camera.fov);
    const visH = 2 * orbit.exposure.dist * Math.tan(vf / 2);
    // keep the trails clear of the HUD box: centre them in the viewport minus the left inset
    const shift = (exposureInset() / 2 / size.w) * visH * camera.aspect;
    return out.set((geo.xMin + geo.xMax) / 2 - shift, Math.max(1.6, visH * 0.3), 0).add(orbit.exposure.pan);
  }

  const tmpA = new THREE.Vector3();
  /** Returns true while the camera is still easing toward its target. */
  function stepCamera(dt) {
    if (!detail) return false;
    let busy = false;
    const snap = camSnap.v;
    camSnap.v = false;
    if (S.view === "model") {
      if (S.autoRotate && !S.dragging) { orbit.model.yaw += dt * 0.42; busy = true; }
      tmpA.set(-0.1, 0, 0).add(orbit.model.pan);
      orbitPos(orbit.model, tmpA, desiredPos);
      desiredPos.y += 0.08;
      camera.position.copy(desiredPos);
      camera.lookAt(tmpA);
      return busy;
    }
    if (S.view === "exposure") {
      exposureTarget(tmpA);
      orbitPos(orbit.exposure, tmpA, desiredPos);
      camera.position.copy(desiredPos);
      camera.lookAt(tmpA);
      return false;
    }
    // replay
    const rep = S.replay;
    if (!rep || !rep.frames.length) return false;
    const f = rep.frames[S.frameIdx];
    const pos = new THREE.Vector3(...p2t(f.x, f.y, f.z));
    desiredLook.copy(pos);
    if (S.camera === "orbit") desiredLook.add(orbit.orbit.pan);
    if (S.camera === "chase") {
      desiredPos.set(pos.x - 3.6, pos.y + 1.5, pos.z + 2.8);
      const k = snap ? 1 : 1 - Math.pow(1 - 0.14, Math.min(dt, 0.1) * 60);
      camera.position.lerp(desiredPos, k);
      if (camera.position.distanceToSquared(desiredPos) > 1e-4) busy = true;
    } else if (S.camera === "side") {
      camera.position.set(pos.x, Math.max(2.0, pos.y + 1.0), pos.z + 10.5);
    } else if (S.camera === "top") {
      camera.position.set(pos.x, pos.y + 18, pos.z + 0.1);
    } else {
      const o = orbit.orbit;
      const r = Math.max(3, o.dist);
      camera.position.set(
        desiredLook.x + r * Math.cos(o.pitch) * Math.cos(o.yaw),
        Math.max(0.5, desiredLook.y + r * Math.sin(o.pitch)),
        desiredLook.z + r * Math.cos(o.pitch) * Math.sin(o.yaw),
      );
    }
    camera.lookAt(desiredLook);
    return busy;
  }

  // ---- render loop --------------------------------------------------------------------------------
  let raf = 0;
  let lastT = 0;
  function step(dt) {
    let busy = false;
    const rep = S.replay;
    if (detail && S.view !== "model" && rep && rep.frames.length > 1 && S.playing) {
      const frames = rep.frames;
      const t0 = Number(frames[0].t) || 0;
      const t1 = Number(frames[frames.length - 1].t) || 0;
      S.simTime += dt * S.speed;
      if (S.simTime >= t1) {
        S.simTime = t0;
        applyFrame(0, false);
      } else {
        let n = S.frameIdx;
        if (n >= frames.length - 1 || (Number(frames[n].t) || 0) > S.simTime) n = 0;
        while (n < frames.length - 1 && (Number(frames[n + 1].t) || 0) <= S.simTime) n++;
        if (n !== S.frameIdx) applyFrame(n, false);
      }
      busy = true;
    }
    if (stepCamera(dt)) busy = true;
    return busy;
  }
  function frame(now) {
    raf = 0;
    if (disposed) return;
    const dt = lastT ? Math.min(0.1, (now - lastT) / 1000) : 0;
    lastT = now;
    const busy = step(dt);
    renderer.render(scene, camera);
    updateLabels();
    if (busy) { if (!raf) raf = requestAnimationFrame(frame); } else lastT = 0;
  }
  function requestRender() {
    if (!raf && !disposed) raf = requestAnimationFrame(frame);
  }

  // ---- palette application -------------------------------------------------------------------------
  function applyPalette() {
    for (const m of roleMats) {
      const r = m.userData.role;
      if (r && pal[r]) m.color.set(pal[r]);
    }
    for (const a of arrows) a.setColor(new THREE.Color(pal.ink2));
    renderer.setClearColor(new THREE.Color(pal.plate), 1);
  }
  function onTheme() {
    readPalette();
    if (!detail) restyleTrails();
    applyPalette();
    requestRender();
  }
  window.addEventListener("themechange", onTheme);
  applyPalette();

  // ---- sizing --------------------------------------------------------------------------------------
  function resize() {
    if (disposed) return;
    const w = Math.max(1, Math.floor(container.clientWidth));
    const h = Math.max(1, Math.floor(container.clientHeight));
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h, false);
    size.w = w; size.h = h;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    for (const m of fatMats) m.resolution.set(w, h);
    for (const l of labels) l.w = 0;
    layoutCamera();
    camSnap.v = true;
    requestRender();
  }
  const ro = new ResizeObserver(() => resize());
  ro.observe(container);
  window.addEventListener("resize", resize);

  // ---- interaction (detail) ---------------------------------------------------------------------------
  function activeOrbit() {
    if (S.view === "model") return orbit.model;
    if (S.view === "exposure") return orbit.exposure;
    if (S.view === "replay" && S.camera === "orbit") return orbit.orbit;
    return null;
  }
  let dragX = 0, dragY = 0, dragPan = false;
  const distRange = () => (S.view === "exposure" ? [0.6, 120] : S.view === "replay" ? [3, 40] : [0.6, 40]);
  // Replay in Chase/Side/Top: start orbiting from exactly where the camera is now, so the drag has no jump.
  function seedOrbitFromCamera() {
    const rep = S.replay;
    if (!rep || !rep.frames || !rep.frames.length) return false;
    const f = rep.frames[S.frameIdx];
    const look = new THREE.Vector3(...p2t(f.x, f.y, f.z));
    const d = camera.position.clone().sub(look);
    const r = Math.max(1e-3, d.length());
    const o = orbit.orbit;
    o.yaw = Math.atan2(d.z, d.x);
    o.pitch = Math.max(-0.2, Math.min(1.45, Math.asin(Math.max(-1, Math.min(1, d.y / r)))));
    o.dist = Math.max(3, Math.min(40, r));
    o.pan.set(0, 0, 0);
    S.camera = "orbit";
    camSnap.v = true;
    emit("state", getState());
    return true;
  }
  function onDown(e) {
    S.dragging = true;
    dragX = e.clientX; dragY = e.clientY;
    dragPan = e.button === 2 || (e.button === 0 && e.shiftKey);
    canvas.classList.add("grabbing");
    if (S.view === "replay" && S.camera !== "orbit") seedOrbitFromCamera();
    if (S.view === "model" && S.autoRotate) { S.autoRotate = false; emit("state", getState()); }
    try { canvas.setPointerCapture(e.pointerId); } catch { /* not capturable */ }
  }
  const panR = new THREE.Vector3(), panU = new THREE.Vector3();
  function onMove(e) {
    if (!S.dragging) return;
    const o = activeOrbit();
    const dx = e.clientX - dragX, dy = e.clientY - dragY;
    dragX = e.clientX; dragY = e.clientY;
    if (!o) return;
    if (dragPan) {
      // screen-space pan, scaled so the scene follows the pointer at the orbit distance
      camera.updateMatrixWorld();
      panR.setFromMatrixColumn(camera.matrixWorld, 0);
      panU.setFromMatrixColumn(camera.matrixWorld, 1);
      const k = (2 * o.dist * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2)) / Math.max(1, size.h);
      o.pan.addScaledVector(panR, -dx * k).addScaledVector(panU, dy * k);
      requestRender();
      return;
    }
    // Same feel as three's OrbitControls (what the old viewer used): grab the scene and turn it with the
    // pointer, one full turn per viewport height. yaw runs opposite to OrbitControls' theta (x = cos yaw,
    // z = sin yaw), hence += here where OrbitControls subtracts.
    const k = (2 * Math.PI) / Math.max(1, size.h);
    o.yaw += dx * k;
    o.pitch = Math.max(-0.2, Math.min(1.45, o.pitch + dy * k));
    requestRender();
  }
  function onUp() { S.dragging = false; dragPan = false; canvas.classList.remove("grabbing"); }
  function onContext(e) { e.preventDefault(); }
  function onWheel(e) {
    const o = activeOrbit();
    if (!o) return;
    e.preventDefault();
    const [lo, hi] = distRange();
    o.dist = Math.max(lo, Math.min(hi, o.dist * (1 + Math.sign(e.deltaY) * 0.12)));
    if (o.fit) o.fit = false;
    requestRender();
  }
  function onKey(e) {
    const o = activeOrbit();
    if (!o) return;
    const k = e.key;
    const [lo, hi] = distRange();
    if (k === "ArrowLeft") o.yaw -= 0.08;   // as if dragging the scene left
    else if (k === "ArrowRight") o.yaw += 0.08;
    else if (k === "ArrowUp") o.pitch = Math.min(1.45, o.pitch + 0.06);
    else if (k === "ArrowDown") o.pitch = Math.max(-0.2, o.pitch - 0.06);
    else if (k === "+" || k === "=") o.dist = Math.max(lo, o.dist * 0.88);
    else if (k === "-") o.dist = Math.min(hi, o.dist * 1.12);
    else return;
    if (o.fit) o.fit = false;
    if (S.view === "model" && S.autoRotate) { S.autoRotate = false; emit("state", getState()); }
    e.preventDefault();
    requestRender();
  }
  if (detail) {
    canvas.addEventListener("pointerdown", onDown);
    canvas.addEventListener("pointermove", onMove);
    canvas.addEventListener("pointerup", onUp);
    canvas.addEventListener("pointercancel", onUp);
    canvas.addEventListener("contextmenu", onContext);
    canvas.addEventListener("wheel", onWheel, { passive: false });
    canvas.addEventListener("keydown", onKey);
  }

  // ---- data -> scene --------------------------------------------------------------------------------------
  function recomputeGeo() {
    let xMin = 0, xMax = 35, maxAlt = 4;
    for (const t of trailData) {
      xMax = Math.max(xMax, t.x_land_m);
      xMin = Math.min(xMin, t.x_land_m);
      for (const p of t.points || []) { xMax = Math.max(xMax, p[0]); xMin = Math.min(xMin, p[0]); maxAlt = Math.max(maxAlt, p[1]); }
    }
    const ref = S.paths && S.paths.reference && Number.isFinite(S.paths.reference.primary_score_m) ? S.paths.reference.primary_score_m : null;
    if (ref != null) xMax = Math.max(xMax, ref * 1.03);
    geo.xMax = ceil5(xMax + 0.01);
    geo.xMin = xMin < -0.01 ? -ceil5(-xMin + 0.01) : 0;
    geo.maxAlt = maxAlt;
    geo.ref = ref;
  }

  function refresh({ trails = false } = {}) {
    if (disposed) return;
    const sig = JSON.stringify(trailData.map((t) => [t.index, t.points.length, t.x_land_m, t.structural_failure, t.breakAt && t.breakAt.x]));
    recomputeGeo();
    buildGround();
    if (trails || sig !== trailSig) {
      trailSig = sig;
      buildTrails();
      if (!detail) { strobeIdx = -1; ensureStrobes(); }
    }
    const empty = !trailData.length;
    if (!detail) {
      noteEl.textContent = empty ? "No test flights yet. Their paths will draw here as they land." : "";
      noteEl.classList.toggle("on", empty);
    }
    applyView();
    layoutCamera();
    requestRender();
  }

  let lastSig = { paths: "", design: "", flights: "" };
  function update({ paths, design, flights } = {}) {
    if (disposed) return;
    let changed = false;
    if (design !== undefined) {
      const ds = design ? meshSignature(design.mesh) + (design.cg_m || "") : "";
      if (ds !== lastSig.design) { lastSig.design = ds; S.design = design; changed = true; syncGlider(); if (!detail) { strobeIdx = -1; ensureStrobes(); } else buildStrobes(); }
      else S.design = design;
    }
    if (flights !== undefined) {
      const fs = JSON.stringify((flights || []).map((f) => [f.index, f.x_land_m, f.structural_failure]));
      if (fs !== lastSig.flights) { lastSig.flights = fs; S.flights = flights || []; changed = true; }
    }
    if (paths !== undefined) {
      const ps = paths ? JSON.stringify([paths.reference, paths.flights && paths.flights.map((f) => [f.index, f.x_land_m, f.structural_failure, f.points && f.points.length])]) : "";
      if (ps !== lastSig.paths) { lastSig.paths = ps; S.paths = paths; changed = true; }
    }
    if (changed) {
      normaliseTrails();
      refresh({ trails: true });
      ensureDetails();
      ensureStrobes();
      emit("state", getState());
    }
    if (pendingView === "replay" && S.replay) { pendingView = null; setView("replay"); }
  }

  async function showFlight(index, opts = {}) {
    if (!detail || disposed) return null;
    const token = ++loadToken;
    S.loading = true;
    emit("state", getState());
    let payload;
    try {
      payload = await getFlight(index);
    } catch (e) {
      S.loading = false;
      emit("error", e);
      emit("state", getState());
      return null;
    }
    if (disposed || token !== loadToken) return null;
    S.loading = false;
    S.replay = payload;
    S.flightIndex = index;
    S.frameIdx = 0;
    S.simTime = payload.frames && payload.frames.length ? Number(payload.frames[0].t) || 0 : 0;
    S.playing = true;
    buildRibbons();
    buildStrobes();
    restyleTrails();
    if (opts.view) S.view = opts.view;
    else if (!opts.keepView && (S.view === "model" || pendingView === "replay")) S.view = "replay";
    pendingView = null;
    syncGlider();
    applyView();
    applyFrame(0, false);
    camSnap.v = true;
    layoutCamera();
    requestRender();
    emit("flight", payload);
    emit("view", S.view);
    emit("state", getState());
    return payload;
  }
  let loadToken = 0;

  // ---- controls ------------------------------------------------------------------------------------------
  function getState() {
    return {
      available: true,
      view: S.view, camera: S.camera, autoRotate: S.autoRotate, wind: S.wind, playing: S.playing, speed: S.speed,
      frameIdx: S.frameIdx, frameCount: S.replay && S.replay.frames ? S.replay.frames.length : 0,
      flightIndex: S.flightIndex, loading: S.loading, replay: S.replay,
    };
  }
  const api3d = {
    available: true,
    update, showFlight, setView, getState, on, resize,
    onFrame(cb) { frameCbs.add(cb); return () => frameCbs.delete(cb); },
    setCamera(name) {
      if (!["chase", "orbit", "side", "top"].includes(name)) return;
      S.camera = name; camSnap.v = true; requestRender(); emit("state", getState());
    },
    setAutoRotate(b) { S.autoRotate = !!b; requestRender(); emit("state", getState()); },
    resetView() {
      if (S.view === "model") Object.assign(orbit.model, { yaw: 0.65, pitch: 0.36, dist: 2.0 });
      else if (S.view === "exposure") Object.assign(orbit.exposure, { yaw: Math.PI / 2 + 0.1, pitch: 0.24, fit: true });
      else Object.assign(orbit.orbit, { yaw: 0.65, pitch: 0.36, dist: 5.5 });
      for (const o of Object.values(orbit)) o.pan.set(0, 0, 0);
      camSnap.v = true; layoutCamera(); requestRender();
    },
    setWind(b) { S.wind = !!b; updateWind(S.frameIdx); requestRender(); emit("state", getState()); },
    play() {
      if (!S.replay) return;
      const n = S.replay.frames.length;
      if (S.frameIdx >= n - 1) applyFrame(0);
      S.playing = true; requestRender(); emit("state", getState());
    },
    pause() { S.playing = false; emit("state", getState()); },
    toggle() { if (S.playing) api3d.pause(); else api3d.play(); },
    restart() { applyFrame(0); requestRender(); },
    seek(i) { S.playing = false; applyFrame(i); emit("state", getState()); },
    setSpeed(x) { S.speed = Number(x) || 1; emit("state", getState()); },
    dispose() {
      if (disposed) return;
      disposed = true;
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
      window.removeEventListener("themechange", onTheme);
      window.removeEventListener("resize", resize);
      ro.disconnect();
      canvas.removeEventListener("pointerdown", onDown);
      canvas.removeEventListener("pointermove", onMove);
      canvas.removeEventListener("pointerup", onUp);
      canvas.removeEventListener("pointercancel", onUp);
      canvas.removeEventListener("contextmenu", onContext);
      canvas.removeEventListener("wheel", onWheel);
      canvas.removeEventListener("keydown", onKey);
      listeners.clear(); frameCbs.clear();
      disposeTree(scene);
      for (const m of [...roleMats]) m.dispose();
      roleMats.clear(); fatMats.clear();
      scene.clear();
      renderer.dispose();
      renderer.forceContextLoss();
      canvas.remove(); labelsEl.remove(); noteEl.remove();
      container.classList.remove("plate3d");
    },
    // for tests: GPU resource counts
    info() { return { geometries: renderer.info.memory.geometries, textures: renderer.info.memory.textures, programs: renderer.info.programs ? renderer.info.programs.length : 0 }; },
  };

  // first layout
  buildGround();
  applyView();
  resize();
  if (!detail) refresh({ trails: true });
  return api3d;
}
