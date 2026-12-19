"""3D Multi-Glider Ghost-Race interactive HTML replay generator.

Simulates 2+ glider designs simultaneously in the exact same seeded 3D wind field
and renders a standalone Three.js race viewer with distinct liveries, synchronized
trajectory ribbons, live distance standings, structural-snap indicators, and camera presets.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from soarsim.aero import AeroModel
from soarsim.airfoils import validate_airfoil
from soarsim.schema import GliderDesign, load_design
from soarsim.sim import simulate_flight
from soarsim.structure import validate_design
from soarsim.viewer import _extract_mesh_from_sim_or_design
from soarsim.wind import WindField

RACER_COLORS = ["#38bdf8", "#f59e0b", "#22c55e", "#f472b6", "#a78bfa", "#fb7185", "#2dd4bf", "#facc15"]


def _downsample_frames(telemetry: list[dict[str, Any]], max_frames: int = 900) -> list[dict[str, Any]]:
    if not telemetry:
        return []
    step = max(1, len(telemetry) // max_frames)
    out = []
    for i in range(0, len(telemetry), step):
        r = telemetry[i]
        out.append(
            {
                "t": round(float(r.get("t", 0.0)), 4),
                "x": round(float(r.get("x", 0.0)), 3),
                "y": round(float(r.get("y", 0.0)), 3),
                "z": round(float(r.get("z", 0.0)), 3),
                "airspeed": round(float(r.get("airspeed", 0.0)), 2),
                "peak_stress_ratio": round(float(r.get("peak_stress_ratio", 0.0)), 3),
                "qw": round(float(r.get("qw", 1.0)), 5),
                "qx": round(float(r.get("qx", 0.0)), 5),
                "qy": round(float(r.get("qy", 0.0)), 5),
                "qz": round(float(r.get("qz", 0.0)), 5),
            }
        )
    if step > 1 and telemetry[-1]["t"] != out[-1]["t"]:
        r = telemetry[-1]
        out.append(
            {
                "t": round(float(r.get("t", 0.0)), 4),
                "x": round(float(r.get("x", 0.0)), 3),
                "y": round(float(r.get("y", 0.0)), 3),
                "z": round(float(r.get("z", 0.0)), 3),
                "airspeed": round(float(r.get("airspeed", 0.0)), 2),
                "peak_stress_ratio": round(float(r.get("peak_stress_ratio", 0.0)), 3),
                "qw": round(float(r.get("qw", 1.0)), 5),
                "qx": round(float(r.get("qx", 0.0)), 5),
                "qy": round(float(r.get("qy", 0.0)), 5),
                "qz": round(float(r.get("qz", 0.0)), 5),
            }
        )
    return out


def generate_ghost_race_html(
    entrants: Sequence[tuple[str, GliderDesign | str | Path]],
    wind_field: WindField,
    out_path: str | Path,
    *,
    title: str = "GliderBench 3D Ghost Race",
    wind_label: str = "custom",
) -> Path:
    """Simulate all entrants in `wind_field` and write a standalone 3D Ghost-Race HTML file."""
    racers: list[dict[str, Any]] = []
    max_t = 0.0

    for idx, (label, d_or_p) in enumerate(entrants):
        design = load_design(d_or_p) if isinstance(d_or_p, (str, Path)) else d_or_p
        val = validate_design(design, airfoil_validator=validate_airfoil)
        if not val.valid:
            continue
        aero = AeroModel.from_design(design, val)
        sim = simulate_flight(design, wind_field, validation=val, aero_model=aero)
        frames = _downsample_frames(sim.telemetry)
        if frames:
            max_t = max(max_t, frames[-1]["t"])
        mesh = _extract_mesh_from_sim_or_design(design, sim)
        breaks = [
            {
                "t": round(float(e.get("t", 0.0)), 4),
                "component": str(e.get("component", "")),
                "stress_ratio": round(float(e.get("stress_ratio", 0.0)), 3),
            }
            for e in (sim.events or [])
            if str(e.get("type", e.get("event", ""))).lower() == "structural_failure"
        ]
        racers.append(
            {
                "label": label,
                "design_name": design.name,
                "color": RACER_COLORS[idx % len(RACER_COLORS)],
                "mass_g": round(val.mass_kg * 1e3, 1),
                "x_land_m": round(sim.x_land_m, 2),
                "y_land_m": round(sim.y_land_m, 2),
                "flight_time_s": round(sim.flight_time_s, 2),
                "structural_failure": bool(sim.structural_failure),
                "breaks": breaks,
                "mesh": mesh,
                "frames": frames,
            }
        )

    if not racers:
        raise ValueError("No valid entrants could be simulated for ghost race.")

    # Sample ambient 3D wind grid along race corridor
    wind_arrows: list[list[float]] = []
    if not wind_field.is_zero:
        xs = np.linspace(2.0, max(28.0, max(r["x_land_m"] for r in racers)), 9)
        ys = np.array([-8.0, 0.0, 8.0])
        pts = np.array([[x, y, 3.0] for x in xs for y in ys], dtype=float)
        vecs = wind_field.sample(pts, 1.0)
        for p, v in zip(pts, vecs):
            wind_arrows.append([round(float(p[0]), 2), round(float(p[1]), 2), round(float(p[2]), 2), round(float(v[0]), 2), round(float(v[1]), 2), round(float(v[2]), 2)])

    payload = {
        "title": title,
        "wind_label": wind_label,
        "max_t": round(max_t, 3),
        "racers": racers,
        "wind_arrows": wind_arrows,
    }
    html_text = _GHOST_RACE_TEMPLATE.replace("__RACE_PAYLOAD__", json.dumps(payload, separators=(",", ":")))
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_text, encoding="utf-8")
    return out


_GHOST_RACE_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>GliderBench 3D Ghost Race</title>
<style>
  :root { --bg:#0b0f16; --surf:#111824; --surf2:#172132; --border:#253349; --text:#e6eef8; --muted:#93a7c2; --sky:#38bdf8; }
  * { box-sizing:border-box; margin:0; padding:0; }
  html,body { height:100%; background:var(--bg); color:var(--text); font-family:Inter,-apple-system,Segoe UI,sans-serif; overflow:hidden; font-size:13px; }
  .shell { display:grid; grid-template-rows:48px 1fr 48px; height:100vh; }
  .top { display:flex; align-items:center; justify-content:space-between; padding:0 16px; background:var(--surf); border-bottom:1px solid var(--border); }
  .top-left { display:flex; align-items:center; gap:10px; font-weight:600; font-size:14px; }
  .tag { font-size:11px; padding:2px 8px; border:1px solid var(--border); border-radius:4px; background:var(--surf2); color:#bae6fd; font-family:monospace; }
  .cams { display:flex; gap:5px; }
  button,select { background:var(--surf2); color:var(--text); border:1px solid var(--border); border-radius:5px; padding:4px 9px; font-size:12px; cursor:pointer; }
  button.active { border-color:var(--sky); background:rgba(56,189,248,0.16); color:#e0f6ff; }
  .stage { position:relative; min-height:0; background:radial-gradient(circle at 50% 40%, #141e30 0%, #090d14 100%); }
  #c { width:100%; height:100%; display:block; }
  .hud { position:absolute; top:12px; left:12px; background:rgba(11,15,22,0.88); border:1px solid var(--border); border-radius:8px; padding:10px 12px; min-width:290px; }
  .hud h3 { font-size:11px; text-transform:uppercase; letter-spacing:0.05em; color:var(--muted); margin-bottom:7px; }
  .racer-row { display:grid; grid-template-columns:14px 1fr auto auto; gap:8px; align-items:center; padding:4px 0; border-bottom:1px solid rgba(37,51,73,0.55); font-size:12px; font-variant-numeric:tabular-nums; }
  .racer-row:last-child { border-bottom:none; }
  .swatch { width:10px; height:10px; border-radius:50%; }
  .snap { color:#fca5a5; font-size:10.5px; font-family:monospace; font-weight:600; }
  .bar { display:flex; align-items:center; gap:10px; padding:0 16px; background:var(--surf); border-top:1px solid var(--border); }
  .bar input[type=range] { flex:1; accent-color:var(--sky); }
  .num { font-family:ui-monospace,Consolas,monospace; font-variant-numeric:tabular-nums; }
</style>
</head>
<body>
<div class="shell">
  <header class="top">
    <div class="top-left">
      <span id="race-title">3D Ghost Race</span>
      <span id="wind-tag" class="tag"></span>
    </div>
    <div class="cams">
      <button class="cam active" data-cam="chase">Chase Leader</button>
      <button class="cam" data-cam="side">Side</button>
      <button class="cam" data-cam="top">Top</button>
      <button class="cam" data-cam="orbit">Orbit</button>
      <button id="wind-btn" class="active">Wind</button>
    </div>
  </header>
  <div class="stage">
    <canvas id="c"></canvas>
    <div class="hud">
      <h3>Live Standings (Downrange +x)</h3>
      <div id="standings"></div>
    </div>
  </div>
  <footer class="bar">
    <button id="play-btn">Pause</button>
    <button id="rst-btn">Reset</button>
    <select id="spd"><option value="0.25">0.25x</option><option value="0.5">0.5x</option><option value="1" selected>1.0x</option><option value="2">2.0x</option></select>
    <input id="scrub" type="range" min="0" max="1000" value="0" />
    <span id="t-read" class="num" style="min-width:74px;text-align:right;color:var(--muted);">0.00 s</span>
  </footer>
</div>
<script id="race-data" type="application/json">__RACE_PAYLOAD__</script>
<script src="https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.min.js"></script>
<script>
(() => {
  const DATA = JSON.parse(document.getElementById("race-data").textContent);
  document.getElementById("race-title").textContent = DATA.title;
  document.getElementById("wind-tag").textContent = `wind: ${DATA.wind_label}`;

  const b2t = (x, y, z) => [x, -z, y];
  const p2t = (x, y, z) => [x, z, -y];

  const canvas = document.getElementById("c");
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.05, 600);
  scene.add(new THREE.AmbientLight(0xcbd5e1, 0.9));
  const dl = new THREE.DirectionalLight(0xffffff, 1.1);
  dl.position.set(12, 24, 14);
  scene.add(dl);

  const grid = new THREE.GridHelper(200, 100, 0x2a3b55, 0x151e2d);
  grid.position.set(35, 0, 0);
  scene.add(grid);

  const windGroup = new THREE.Group();
  for (const w of (DATA.wind_arrows || [])) {
    const o = new THREE.Vector3(...p2t(w[0], w[1], w[2]));
    const d = new THREE.Vector3(...p2t(w[3], w[4], w[5]));
    const mag = d.length();
    if (mag > 0.1) windGroup.add(new THREE.ArrowHelper(d.normalize(), o, Math.min(3.0, 0.4 + mag * 0.35), 0x22d3ee, 0.35, 0.15));
  }
  scene.add(windGroup);

  function buildRacerMesh(mesh, hexColor) {
    const g = new THREE.Group();
    const col = new THREE.Color(hexColor);
    const boomMat = new THREE.MeshStandardMaterial({ color: 0xd4a373, roughness: 0.7 });
    for (const b of (mesh.booms || [])) {
      const a = new THREE.Vector3(...b2t(...b.start)), c = new THREE.Vector3(...b2t(...b.end));
      const dir = new THREE.Vector3().subVectors(c, a);
      const len = dir.length();
      if (len < 1e-4) continue;
      const m = new THREE.Mesh(new THREE.CylinderGeometry(Math.max(0.005, b.radius || 0.007), Math.max(0.005, b.radius || 0.007), len, 8), boomMat);
      m.position.copy(a).addScaledVector(dir, 0.5);
      m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
      g.add(m);
    }
    const pMat = new THREE.MeshStandardMaterial({ color: col, roughness: 0.4, transparent: true, opacity: 0.86, side: THREE.DoubleSide });
    for (const p of (mesh.panels || [])) {
      const v = p.quad.map((pt) => b2t(...pt));
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array([...v[0], ...v[1], ...v[2], ...v[0], ...v[2], ...v[3]]), 3));
      geo.computeVertexNormals();
      g.add(new THREE.Mesh(geo, pMat.clone()));
    }
    return g;
  }

  const actors = DATA.racers.map((r) => {
    const group = buildRacerMesh(r.mesh || {}, r.color);
    scene.add(group);
    const pts = (r.frames || []).map((f) => new THREE.Vector3(...p2t(f.x, f.y, f.z)));
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: r.color, transparent: true, opacity: 0.75 }));
    scene.add(line);
    return { r, group };
  });

  function sampleFrame(frames, t) {
    if (!frames || !frames.length) return { t:0, x:0, y:0, z:1.8, airspeed:0, qw:1, qx:0, qy:0, qz:0 };
    if (t <= frames[0].t) return frames[0];
    if (t >= frames[frames.length - 1].t) return frames[frames.length - 1];
    let lo = 0, hi = frames.length - 1;
    while (lo + 1 < hi) { const mid = (lo + hi) >> 1; if (frames[mid].t <= t) lo = mid; else hi = mid; }
    return frames[lo];
  }

  let curT = 0, playing = true, speed = 1.0, camMode = "chase", yaw = 0.7, pitch = 0.35, dist = 16, lastMs = performance.now();
  const maxT = Math.max(0.5, Number(DATA.max_t || 5));

  function resize() {
    const rect = canvas.parentElement.getBoundingClientRect();
    renderer.setSize(rect.width, rect.height, false);
    camera.aspect = rect.width / Math.max(1, rect.height);
    camera.updateProjectionMatrix();
  }
  window.addEventListener("resize", resize);
  resize();

  function update(t) {
    curT = t;
    document.getElementById("scrub").value = String(Math.round((t / maxT) * 1000));
    document.getElementById("t-read").textContent = `${t.toFixed(2)} s`;

    const board = [];
    let leadPos = new THREE.Vector3(0, 2, 0), bestX = -1e9;
    for (const a of actors) {
      const f = sampleFrame(a.r.frames, t);
      const pos = new THREE.Vector3(...p2t(f.x, f.y, f.z));
      a.group.position.copy(pos);
      a.group.quaternion.set(f.qx, f.qz, -f.qy, f.qw);
      const snapped = (a.r.breaks || []).some((b) => b.t <= t);
      if (f.x > bestX) { bestX = f.x; leadPos = pos; }
      board.push({ label: a.r.label, color: a.r.color, x: f.x, z: f.z, snapped, done: t >= a.r.flight_time_s });
    }
    board.sort((a, b) => b.x - a.x);
    document.getElementById("standings").innerHTML = board.map((b) => `
      <div class="racer-row">
        <span class="swatch" style="background:${b.color}"></span>
        <span>${b.label}${b.snapped ? ' <span class="snap">[SNAP]</span>' : ''}</span>
        <span class="num">${b.x.toFixed(1)}m</span>
        <span class="num" style="color:var(--muted)">z=${b.z.toFixed(1)}</span>
      </div>
    `).join("");

    if (camMode === "chase") { camera.position.lerp(new THREE.Vector3(leadPos.x - 6.5, leadPos.y + 3.2, leadPos.z + 5.5), 0.12); camera.lookAt(leadPos); }
    else if (camMode === "side") { camera.position.set(leadPos.x, 4.0, 24.0); camera.lookAt(leadPos); }
    else if (camMode === "top") { camera.position.set(leadPos.x, 38.0, 0.1); camera.lookAt(leadPos); }
    else { yaw += 0.005; camera.position.set(leadPos.x + dist * Math.cos(pitch) * Math.cos(yaw), Math.max(1, leadPos.y + dist * Math.sin(pitch)), leadPos.z + dist * Math.cos(pitch) * Math.sin(yaw)); camera.lookAt(leadPos); }
  }

  function loop(now) {
    requestAnimationFrame(loop);
    const dt = Math.min(0.1, (now - lastMs) / 1000);
    lastMs = now;
    if (playing) {
      curT += dt * speed;
      if (curT > maxT + 0.6) curT = 0;
    }
    update(Math.min(curT, maxT));
    renderer.render(scene, camera);
  }

  document.getElementById("play-btn").onclick = (e) => { playing = !playing; e.target.textContent = playing ? "Pause" : "Play"; };
  document.getElementById("rst-btn").onclick = () => { curT = 0; };
  document.getElementById("spd").onchange = (e) => { speed = Number(e.target.value) || 1; };
  document.getElementById("scrub").oninput = (e) => { playing = false; document.getElementById("play-btn").textContent = "Play"; update((Number(e.target.value) / 1000) * maxT); };
  document.getElementById("wind-btn").onclick = (e) => { windGroup.visible = !windGroup.visible; e.target.classList.toggle("active", windGroup.visible); };
  document.querySelectorAll(".cam").forEach((b) => b.onclick = () => { camMode = b.dataset.cam; document.querySelectorAll(".cam").forEach((x) => x.classList.toggle("active", x === b)); });

  requestAnimationFrame(loop);
})();
</script>
</body>
</html>
"""
