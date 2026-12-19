// Shell: hash router, theme toggle, endpoint status in the app bar, New run / endpoints dialogs.
import api from "./api.js";
import { modelName, shortUrl } from "./format.js";

const view = document.getElementById("view");
const $ = (id) => document.getElementById(id);
let cleanup = null;
let renderToken = 0;

/* ---------- theme ---------- */
const SUN = `<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="3"/><path d="M8 1.5v1.8M8 12.7v1.8M1.5 8h1.8M12.7 8h1.8M3.4 3.4l1.3 1.3M11.3 11.3l1.3 1.3M3.4 12.6l1.3-1.3M11.3 4.7l1.3-1.3"/></svg>`;
const MOON = `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M13.5 9.6A5.8 5.8 0 0 1 6.4 2.5a5.8 5.8 0 1 0 7.1 7.1z"/></svg>`;
const theme = () => (document.documentElement.dataset.theme === "light" ? "light" : "dark");
function paintThemeButton() {
  const light = theme() === "light";
  const b = $("theme-toggle");
  b.innerHTML = light ? MOON : SUN;
  b.setAttribute("aria-label", light ? "Switch to dark theme" : "Switch to light theme");
  b.title = light ? "Dark theme" : "Light print theme";
}
$("theme-toggle").addEventListener("click", () => {
  const next = theme() === "light" ? "dark" : "light";
  if (next === "light") document.documentElement.dataset.theme = "light"; else delete document.documentElement.dataset.theme;
  try { localStorage.setItem("mc-theme", next); } catch { /* private mode */ }
  paintThemeButton();
  window.dispatchEvent(new CustomEvent("themechange", { detail: { theme: next } }));
});
paintThemeButton();

/* ---------- toast ---------- */
let toastTimer;
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 3200);
}

/* ---------- router ---------- */
function navigate(hash) {
  if (location.hash === hash) render(); else location.hash = hash;
}
const ctx = { api, navigate, theme, toast };

function parseRoute() {
  const h = decodeURIComponent(location.hash || "#/");
  const m = h.match(/^#\/run\/(.+)$/);
  if (m) return { name: "run", params: { runId: m[1] } };
  return { name: "home", params: {} };
}

async function render() {
  const token = ++renderToken;
  if (cleanup) { try { cleanup(); } catch (e) { console.error(e); } cleanup = null; }
  const route = parseRoute();
  if (route.name === "home" && location.hash && location.hash !== "#/" && location.hash !== "#") history.replaceState(null, "", "#/");
  view.replaceChildren();
  $("tab-runs").setAttribute("aria-current", "page");
  document.title = route.name === "run" ? `${route.params.runId} · GliderBench Mission Control` : "Runs · GliderBench Mission Control";
  let mod;
  try {
    mod = await import(route.name === "run" ? "./run.js" : "./home.js");
  } catch (e) {
    console.error(e);
    view.innerHTML = `<div class="page-note"><h2>This page failed to load</h2><p class="dim">${route.name === "run" ? "The run page module could not be loaded." : "The runs page module could not be loaded."} Reload to try again.</p></div>`;
    return;
  }
  if (token !== renderToken) return;
  const fn = mod.mount(view, route.params, ctx);
  cleanup = typeof fn === "function" ? fn : null;
  if (route.name === "run") view.focus({ preventScroll: true });
}
window.addEventListener("hashchange", render);

/* ---------- dialogs ---------- */
let newrunMod = null;
async function loadNewrun() { return (newrunMod ||= await import("./newrun.js")); }
async function openNewRun() {
  const m = await loadNewrun();
  m.openNewRun({
    api,
    onCreated: (ids) => {
      toast(ids.length === 1 ? `Queued ${ids[0]}` : `Queued ${ids.length} runs`);
      if (parseRoute().name !== "home") navigate("#/");
      window.dispatchEvent(new CustomEvent("mc:runs-created", { detail: { ids } }));
      refreshEndpointStatus();
    },
  });
}
async function openEndpoints() {
  const m = await loadNewrun();
  m.openEndpointManager({ api, onChange: refreshEndpointStatus });
}
$("new-run").addEventListener("click", openNewRun);
$("tab-endpoints").addEventListener("click", openEndpoints);
$("ep-status").addEventListener("click", openEndpoints);
window.addEventListener("mc:new-run", openNewRun);

/* ---------- endpoint status ---------- */
async function refreshEndpointStatus() {
  const el = $("ep-status");
  const label = el.querySelector("span");
  try {
    const { profiles } = await api.endpoints();
    let last = null;
    try { last = JSON.parse(localStorage.getItem("mc-newrun") || "{}").endpoint; } catch { /* ignore */ }
    const p = profiles.find((x) => x.name === last) || profiles[0];
    if (!p) { el.className = "ep-status"; label.textContent = "No endpoint configured"; return; }
    try {
      const { models } = await api.models(p.name);
      const loaded = models.filter((m) => m.loaded);
      el.className = "ep-status ok";
      label.textContent = `${p.name} · ${shortUrl(p.base_url)} · ${loaded.length ? `${loaded.length} model${loaded.length === 1 ? "" : "s"} loaded` : `${models.length} model${models.length === 1 ? "" : "s"}`}`;
      el.title = loaded.length ? loaded.map((m) => modelName(m.id)).join(", ") : "Manage endpoints";
    } catch (e) {
      // A 401/403 means the server answered: it wants a key, it is not down.
      const auth = /HTTP 40[13]\b/.test(e.message || "");
      el.className = "ep-status bad";
      label.textContent = `${p.name} · ${shortUrl(p.base_url)} · ${auth ? (p.has_key ? "key rejected" : "needs an API key") : "unreachable"}`;
      el.title = auth ? "The server answered but refused the request. Add or update the key in Endpoints." : e.message;
    }
  } catch (e) {
    el.className = "ep-status bad";
    label.textContent = "Mission Control unreachable";
  }
}
refreshEndpointStatus();
setInterval(() => { if (!document.hidden) refreshEndpointStatus(); }, 30000);

if (!location.hash) history.replaceState(null, "", "#/");
render();
