"""Interactive HTML Leaderboard Dashboard with failure-mode tags, regime charts, and learning curves.

Runs are ranked only against runs made under the same experimental conditions (track, split,
mode and flight budget, sensors, construction class, tools, turn limit). Each set of conditions
gets its own leaderboard; nothing is ranked across them. Within a leaderboard, repeated runs
of one model are also summarised together (mean, run-to-run spread, submission rate).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Sequence

from gliderbench.config import condition_key, condition_label, infer_conditions
from gliderbench.ledger_paths import recorded_path
from gliderbench.seeds import get_eval_seeds
from gliderbench.stats import summarize_repeats
from soarsim.ghost_race import generate_ghost_race_html


def _read_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _extract_learning_curve(run_dir: Path) -> tuple[list[dict[str, Any]], set[str]]:
    ledger_dir = run_dir / "_ledger"
    ws_dir = run_dir / "workspace"
    if not ledger_dir.exists():
        return [], set()
    cands = sorted(ledger_dir.glob("ledger_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not cands:
        return [], set()
    ledger = _read_json(cands[0]) or {}
    pts: list[dict[str, Any]] = []
    winds_tested: set[str] = set()
    for r in ledger.get("runs") or []:
        w = str(r.get("wind", "calm"))
        winds_tested.add(w)
        x_land: float | None = None
        if r.get("x_end_m") is not None:
            # Recorded by the evaluator at flight time; the workspace copy can be edited later.
            try:
                x_land = float(r["x_end_m"])
            except (TypeError, ValueError):
                x_land = None
        if x_land is None:
            x_land = 0.0
            out_p = recorded_path(r.get("out_dir", ""))
            if not out_p.is_absolute():
                out_p = (ws_dir / out_p).resolve()
            csv_p = out_p / "telemetry.csv"
            if csv_p.exists():
                try:
                    last = None
                    with csv_p.open("r", encoding="utf-8", newline="") as f:
                        for row in csv.DictReader(f):
                            last = row
                    if last is not None:
                        x_land = float(last.get("x", 0.0))
                except (OSError, ValueError):
                    pass
        pts.append({"idx": int(r.get("run_index", len(pts) + 1)), "wind": w, "x": round(max(0.0, x_land), 2)})
    return pts, winds_tested


def _diagnose_failure_modes(summary: dict[str, Any], sc: dict[str, Any], winds_tested: set[str]) -> list[str]:
    tags: list[str] = []
    if not sc.get("valid", False):
        tags.append("invalid-design")
        return tags
    if float(sc.get("structural_failure_rate", 0.0)) > 0.0:
        tags.append("spar-snap")
    if winds_tested and winds_tested == {"calm"}:
        tags.append("calm-only-overfit")
    if float(sc.get("rms_lateral_drift_m", 0.0)) > 14.0:
        tags.append("weathercock-drift")
    if summary and summary.get("submitted") is False:
        tags.append("no-submit")
    seeds = sc.get("seed_results") or []
    if any(float(sr.get("x_land_m", 0.0)) < -1.0 for sr in seeds):
        tags.append("headwind-blowback")
    not_landed = {k: v for k, v in (sc.get("termination_counts") or {}).items() if k != "ground_contact" and v}
    if not_landed.get("time_limit"):
        tags.append("time-limit")
    if not_landed.get("numerical_failure"):
        tags.append("numerical-failure")
    integrity = (summary or {}).get("integrity") or {}
    if integrity.get("sandbox_denials"):
        tags.append("sandbox-denials")
    if integrity.get("ledger_tamper_events"):
        tags.append("ledger-tamper")
    if not tags:
        tags.append("clean")
    return tags


def _intact_score(sc: dict[str, Any]) -> float:
    """Mean distance with broken flights counted as zero (recomputed for scorecards saved without it)."""
    if sc.get("intact_score_m") is not None:
        return float(sc["intact_score_m"])
    seeds = [r for r in (sc.get("seed_results") or []) if isinstance(r, dict)]
    if not seeds:
        return float(sc.get("primary_score_m", 0.0))
    total = sum(0.0 if r.get("structural_failure") else float(r.get("score_m", max(0.0, float(r.get("x_land_m", 0.0))))) for r in seeds)
    return round(total / len(seeds), 4)


def _entry_cost(summary: dict[str, Any]) -> dict[str, Any]:
    """A run's cost fields for the leaderboard; usd is None unless the run was priced."""
    c = summary.get("cost") if isinstance(summary.get("cost"), dict) else None
    if not c:
        return {"cost_usd": None, "cost_status": None, "cost_basis": None, "tokens": None, "llm_s": None}
    tok = c.get("tokens") or {}
    priced = c.get("status") in ("complete", "lower_bound") and c.get("usd") is not None
    reported = int((c.get("calls_by_usage") or {}).get("reported") or 0)
    return {
        "cost_usd": float(c["usd"]) if priced else None,
        "cost_status": c.get("status"),
        "cost_basis": c.get("basis"),
        # None, not 0, when the server never reported usage: a count nobody gave is unknown.
        "tokens": int(tok.get("prompt") or 0) + int(tok.get("output") or 0) if reported else None,
        "llm_s": c.get("llm_s"),
    }


def _cost_fields(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Cost summary over one model's runs. Unpriced runs are left out of the dollar figures
    (never counted as $0); ``n_priced`` says how many runs the figures cover."""
    priced = [r for r in runs if r.get("cost_usd") is not None]
    with_usage = [r for r in runs if r.get("tokens") is not None]
    timed = [r for r in runs if r.get("llm_s") is not None]
    bases = {r.get("cost_basis") for r in priced if r.get("cost_basis")}
    out: dict[str, Any] = {
        "n_priced": len(priced),
        # runs whose endpoint tracks cost at all (priced or not): "0/N priced" only means something for these
        "n_tracked": sum(1 for r in runs if r.get("cost_status") not in (None, "untracked")),
        "mean_usd": None,
        "score_per_usd": None,
        "cost_lower_bound": any(r.get("cost_status") == "lower_bound" for r in priced),
        "cost_basis": (bases.pop() if len(bases) == 1 else "mixed") if bases else None,
        "mean_tokens": round(sum(r["tokens"] for r in with_usage) / len(with_usage)) if with_usage else None,
        # model time is measured here, so it is known even when the server reported no token counts
        "mean_llm_s": (
            round(sum(float(r["llm_s"]) for r in timed) / len(timed), 1) if timed else None
        ),
        "pareto": False,
    }
    if priced:
        mean_usd = sum(r["cost_usd"] for r in priced) / len(priced)
        out["mean_usd"] = round(mean_usd, 6)
        # Score per dollar over the same priced runs, so the two figures describe one set of runs.
        mean_score = sum((r["primary_score_m"] if r["valid"] else 0.0) for r in priced) / len(priced)
        out["mean_score_priced"] = round(mean_score, 4)
        out["score_per_usd"] = round(mean_score / mean_usd, 2) if mean_usd > 0 else None
    return out


def _mark_pareto(rows: list[dict[str, Any]]) -> None:
    """Flag the models no other model beats on both cost (lower) and score (higher)."""
    pts = [r for r in rows if r.get("mean_usd") is not None and r.get("mean_score_priced") is not None]
    for r in pts:
        r["pareto"] = not any(
            o is not r
            and o["mean_usd"] <= r["mean_usd"]
            and o["mean_score_priced"] >= r["mean_score_priced"]
            and (o["mean_usd"] < r["mean_usd"] or o["mean_score_priced"] > r["mean_score_priced"])
            for o in pts
        )


def _model_rows(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per model within a leaderboard: mean score and run-to-run spread over its runs."""
    by_model: dict[str, list[dict[str, Any]]] = {}
    for e in entries:
        by_model.setdefault(str(e["model"]), []).append(e)
    rows: list[dict[str, Any]] = []
    for model, runs in by_model.items():
        # An invalid final design is a real outcome of a run and counts as zero distance.
        stats = summarize_repeats([r["primary_score_m"] if r["valid"] else 0.0 for r in runs])
        improvements = [r["vs_starter"]["mean_delta_m"] for r in runs if r.get("vs_starter")]
        rows.append(
            {
                "model": model,
                **stats,
                "mean_intact": round(sum(r["intact_score_m"] if r["valid"] else 0.0 for r in runs) / len(runs), 4),
                "mean_improvement": round(sum(improvements) / len(improvements), 4) if improvements else None,
                "submit_rate": round(sum(1 for r in runs if r["submission_kind"] == "explicit") / len(runs), 4),
                "valid_rate": round(sum(1 for r in runs if r["valid"]) / len(runs), 4),
                **_cost_fields(runs),
            }
        )
    rows.sort(key=lambda r: r["mean"] if r["mean"] is not None else -1.0, reverse=True)
    _mark_pareto(rows)
    return rows


def generate_leaderboard_dashboard(
    runs_dir: str | Path,
    out_dir: str | Path,
    *,
    ghost_race_seed_id: int = 12,
    extra_designs: Sequence[tuple[str, Path]] = (),
    exclude: Sequence[str] = (),
) -> Path:
    """Compile all runs in `runs_dir` into an interactive HTML leaderboard dashboard + 3D Ghost Race.

    Runs are grouped by their experimental conditions and ranked within a group only.
    Directories whose name starts with ``_`` or ``.`` and those named in ``exclude`` are ignored.
    """
    rdir = Path(runs_dir).resolve()
    odir = Path(out_dir).resolve()
    odir.mkdir(parents=True, exist_ok=True)

    groups: dict[str, dict[str, Any]] = {}
    race_entrants: list[tuple[str, Path]] = []
    skip = set(exclude)

    if rdir.exists():
        for d in sorted(rdir.iterdir()):
            if not d.is_dir() or d.name.startswith(("_", ".")) or d.name in skip:
                continue
            summary = _read_json(d / "run_summary.json") or {}
            sc = summary.get("scorecard") or _read_json(d / "eval" / "scorecard.json")
            if not isinstance(sc, dict):
                continue
            curve, winds_tested = _extract_learning_curve(d)
            tags = _diagnose_failure_modes(summary, sc, winds_tested)
            conditions = infer_conditions(summary, sc)
            legacy = bool(conditions.pop("_legacy", False))
            submission = summary.get("submission") if isinstance(summary.get("submission"), dict) else {}
            kind = submission.get("kind")
            if kind is None:
                # Runs saved before submissions were frozen: the flag is all there is.
                kind = "explicit" if summary.get("submitted") else ("recovered" if "submitted" in summary else "unknown")
            frozen = submission.get("design_path")
            design_p = Path(frozen) if frozen and Path(frozen).exists() else d / "workspace" / "design.yaml"
            if design_p.exists() and sc.get("valid") and conditions.get("track") == "standard":
                race_entrants.append((d.name, design_p))
            entry = {
                "id": d.name,
                "model": summary.get("model") or sc.get("design_name") or d.name,
                "design_name": sc.get("design_name", d.name),
                "valid": bool(sc.get("valid", False)),
                "primary_score_m": float(sc.get("primary_score_m", 0.0)),
                "intact_score_m": _intact_score(sc),
                "median_distance_m": float(sc.get("median_distance_m", 0.0)),
                "min_distance_m": float(sc.get("min_distance_m", 0.0)),
                "max_distance_m": float(sc.get("max_distance_m", 0.0)),
                "break_rate_pct": round(float(sc.get("structural_failure_rate", 0.0)) * 100.0, 1),
                "calm_ld": float(sc.get("calm_steady_glide_ratio", sc.get("mean_effective_glide_ratio", 0.0))),
                "rms_y": float(sc.get("rms_lateral_drift_m", 0.0)),
                "flights_used": summary.get("flights_used"),
                "flight_budget": summary.get("flight_budget"),
                "elapsed_s": summary.get("elapsed_s"),
                **_entry_cost(summary),
                "submission_kind": kind,
                "submission_reason": submission.get("reason"),
                "vs_starter": sc.get("vs_starter") if isinstance(sc.get("vs_starter"), dict) else None,
                "efficiency": summary.get("efficiency") or [],
                "regime_breakdown": sc.get("regime_breakdown") or {},
                "learning_curve": curve,
                "tags": tags,
            }
            key = condition_key(conditions) + ("|legacy" if legacy else "")
            group = groups.setdefault(
                key,
                {
                    "key": key,
                    "label": condition_label(conditions),
                    "conditions": conditions,
                    "legacy": legacy,
                    "entries": [],
                },
            )
            group["entries"].append(entry)

    for label, dp in extra_designs:
        if dp.exists():
            race_entrants.append((label, dp))

    group_list = sorted(groups.values(), key=lambda g: (g["legacy"], -len(g["entries"]), g["label"]))
    for g in group_list:
        # Ranked within the group only: these runs share one set of conditions.
        g["entries"].sort(key=lambda e: (e["valid"], e["primary_score_m"]), reverse=True)
        g["models"] = _model_rows(g["entries"])

    ghost_href: str | None = None
    if len(race_entrants) >= 2:
        seeds = get_eval_seeds(track="standard", split="val")
        chosen = next((s for s in seeds if s.seed_id == ghost_race_seed_id), seeds[0])
        race_path = odir / f"ghost_race_{chosen.name}.html"
        generate_ghost_race_html(
            race_entrants[:6],
            chosen.to_wind_field(),
            race_path,
            title=f"GliderBench Ghost Race — {chosen.name}",
            wind_label=f"{chosen.mean_speed_mps:.1f}m/s @ {chosen.heading_deg:.0f}deg",
        )
        ghost_href = race_path.name

    payload = {
        "groups": group_list,
        # Flat list kept for anything that read the old payload. It carries no cross-group rank.
        "entries": [e for g in group_list for e in g["entries"]],
        "ghost_href": ghost_href,
    }
    # "</" must not appear inside the inline <script> block.
    html_out = _DASHBOARD_HTML.replace("__DASH_PAYLOAD__", json.dumps(payload, separators=(",", ":")).replace("</", "<\\/"))
    out_path = odir / "dashboard.html"
    out_path.write_text(html_out, encoding="utf-8")
    (odir / "dashboard_data.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out_path


_DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>GliderBench Leaderboard Dashboard</title>
<style>
  :root { --bg:#0b0f16; --surf:#111722; --surf2:#172030; --border:#243247; --text:#e6eef8; --muted:#93a7c2; --sky:#38bdf8; --green:#22c55e; --amber:#f59e0b; --red:#ef4444; }
  * { box-sizing:border-box; margin:0; padding:0; }
  body { background:var(--bg); color:var(--text); font-family:Inter,-apple-system,Segoe UI,sans-serif; font-size:13px; padding:22px 26px; }
  .head { display:flex; align-items:center; justify-content:space-between; margin-bottom:18px; border-bottom:1px solid var(--border); padding-bottom:12px; }
  h1 { font-size:18px; font-weight:600; }
  h2 { font-size:15px; font-weight:600; margin:26px 0 4px; }
  .cond { color:var(--muted); font-size:12px; margin-bottom:12px; }
  .note { color:var(--muted); font-size:12px; margin:0 0 14px; max-width:980px; line-height:1.5; }
  .btn { display:inline-block; padding:6px 12px; border-radius:6px; border:1px solid var(--sky); background:rgba(56,189,248,0.15); color:#e0f6ff; text-decoration:none; font-weight:600; font-size:12px; }
  .panel { background:var(--surf); border:1px solid var(--border); border-radius:8px; margin-bottom:18px; overflow-x:auto; }
  .panel-title { padding:9px 14px; background:var(--surf2); border-bottom:1px solid var(--border); font-weight:600; font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:0.04em; }
  table { width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums; }
  th,td { padding:9px 12px; border-bottom:1px solid var(--border); text-align:right; white-space:nowrap; }
  th.l,td.l { text-align:left; }
  th { background:var(--surf2); color:var(--muted); font-size:11.5px; }
  td small { color:var(--muted); }
  .tag { display:inline-block; padding:2px 6px; border-radius:4px; font-size:10.5px; font-family:monospace; border:1px solid var(--border); margin-right:4px; }
  .tag.clean { border-color:rgba(34,197,94,0.5); background:rgba(34,197,94,0.14); color:#86efac; }
  .tag.warn { border-color:rgba(245,158,11,0.5); background:rgba(245,158,11,0.14); color:#fde68a; }
  .tag.err { border-color:rgba(239,68,68,0.5); background:rgba(239,68,68,0.14); color:#fca5a5; }
  .grid2 { display:grid; grid-template-columns:1fr 1fr; gap:18px; }
  .basis { display:inline-block; padding:1px 5px; border-radius:4px; font-size:10px; font-weight:600; letter-spacing:0.03em; border:1px solid var(--border); color:var(--muted); margin-left:6px; vertical-align:1px; }
  .basis.api { border-color:rgba(56,189,248,0.5); color:#7dd3fc; }
  .basis.energy { border-color:rgba(245,158,11,0.5); color:#fcd34d; }
  .basis.mixed { border-color:rgba(167,139,250,0.5); color:#c4b5fd; }
  svg { width:100%; height:240px; display:block; }
  @media (max-width:960px) { .grid2 { grid-template-columns:1fr; } }
</style>
</head>
<body>
<div class="head">
  <div>
    <h1>GliderBench Leaderboard &amp; Failure-Mode Dashboard</h1>
    <div style="color:var(--muted); font-size:12px; margin-top:3px;" id="sub"></div>
  </div>
  <div id="race-link"></div>
</div>
<p class="note">Each leaderboard below holds runs made under one set of conditions. Ranks mean something only inside a leaderboard; scores from different leaderboards are not comparable. Improvement over the starter is paired on identical seeds, with a bootstrap 95% interval: an interval that includes zero means the design is not distinguishable from the unmodified starter.</p>
<div id="groups"></div>

<script id="dash-data" type="application/json">__DASH_PAYLOAD__</script>
<script>
(() => {
  const DATA = JSON.parse(document.getElementById("dash-data").textContent);
  const COLORS = ["#38bdf8", "#f59e0b", "#22c55e", "#f472b6", "#a78bfa", "#fb7185"];
  const groups = DATA.groups || [];
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (v, d = 2) => (v == null || Number.isNaN(Number(v)) ? "\u2014" : Number(v).toFixed(d));
  const usd = (v) => {
    if (v == null || Number.isNaN(Number(v))) return "\u2014";
    v = Number(v);
    if (v === 0) return "$0";
    if (v < 0.0001) return "< $0.0001";
    return v < 0.01 ? "$" + v.toFixed(4) : v < 10 ? "$" + v.toFixed(3) : "$" + v.toFixed(2);
  };
  const count = (n) => (n == null ? "\u2014" : n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e4 ? (n / 1e3).toFixed(0) + "K" : String(n));
  const BASIS = { api: "API", energy: "Energy", mixed: "Mixed" };
  const basisTag = (b) => (b ? `<span class="basis ${esc(b)}" title="${b === "api" ? "Priced per API token" : b === "energy" ? "Priced by electricity: model time \u00d7 watts \u00d7 $/kWh" : "Some runs priced per token, some by electricity"}">${BASIS[b] || esc(b)}</span>` : "");
  const signed = (v, d = 2) => (v == null ? "\u2014" : (Number(v) >= 0 ? "+" : "") + Number(v).toFixed(d));
  const nRuns = groups.reduce((a, g) => a + g.entries.length, 0);
  document.getElementById("sub").textContent = `${nRuns} evaluated run${nRuns === 1 ? "" : "s"} in ${groups.length} leaderboard${groups.length === 1 ? "" : "s"}`;
  if (DATA.ghost_href) {
    document.getElementById("race-link").innerHTML = `<a class="btn" href="${esc(DATA.ghost_href)}" target="_blank">Launch 3D Ghost Race</a>`;
  }
  const W = 540, H = 230, pad = { l: 38, r: 14, t: 24, b: 30 };

  function modelTable(g) {
    const rows = g.models.map((m, i) => `<tr>
      <td>${i + 1}</td>
      <td class="l"><strong>${esc(m.model)}</strong></td>
      <td>${m.n_runs}</td>
      <td><strong style="color:#38bdf8">${num(m.mean)}</strong></td>
      <td>${m.std == null ? "\u2014" : "\u00b1" + num(m.std)}</td>
      <td>${m.ci95_low == null ? "\u2014" : num(m.ci95_low) + " to " + num(m.ci95_high)}</td>
      <td>${num(m.min)} to ${num(m.max)}</td>
      <td>${signed(m.mean_improvement)}</td>
      <td>${num(m.mean_intact)}</td>
      <td>${(m.submit_rate * 100).toFixed(0)}%</td>
      <td>${(m.valid_rate * 100).toFixed(0)}%</td>
      <td>${m.mean_usd == null ? "\u2014" : (m.cost_lower_bound ? "\u2265 " : "") + usd(m.mean_usd)}${basisTag(m.cost_basis)}${m.n_priced && m.n_priced < m.n_runs ? ` <small>${m.n_priced}/${m.n_runs} priced</small>` : ""}${!m.n_priced && m.n_tracked ? ` <small>0/${m.n_runs} priced</small>` : ""}</td>
      <td>${m.score_per_usd == null ? "\u2014" : num(m.score_per_usd, m.score_per_usd >= 100 ? 0 : 1)}</td>
      <td>${count(m.mean_tokens)}</td>
      <td>${m.mean_llm_s == null ? "\u2014" : num(m.mean_llm_s, 0) + " s"}</td>
    </tr>`).join("");
    const few = g.models.some((m) => m.n_runs < 5);
    return `<div class="panel">
      <div class="panel-title">Models (mean over independent runs)</div>
      <table><thead><tr><th>#</th><th class="l">Model</th><th>Runs</th><th>Mean primary (m)</th><th>Run-to-run SD</th><th>95% CI of mean</th><th>Range</th><th>Mean vs starter (m)</th><th>Mean intact (m)</th><th>Submitted</th><th>Valid</th><th title="Mean cost per run over the runs that have a known cost">Mean $ / run</th><th title="Mean primary score of the priced runs divided by their mean cost">Score (m) per $</th><th>Mean tokens / run</th><th title="Time spent waiting on the model, per run">Mean model time</th></tr></thead>
      <tbody>${rows}</tbody></table>
    </div>${g.models.some((m) => m.mean_tokens != null) ? `<p class="note">Cost: API models are charged for the tokens they used at the endpoint's prices; local models for the seconds the model spent answering \u00d7 watts \u00d7 $/kWh. A run with unknown cost (no price set, or the server did not report usage) is left out of the dollar figures, not counted as $0; \u201cn/N priced\u201d says how many runs they cover. \u201c\u2265\u201d marks a run cut off before its usage arrived.</p>` : ""}${few ? `<p class="note">Some models here have fewer than 5 runs. One run does not show run-to-run variation; treat single-run ranks as provisional.</p>` : ""}`;
  }

  function runTable(g) {
    const rows = g.entries.map((e, i) => {
      const tagsHtml = (e.tags || []).map((t) => {
        const cls = t === "clean" ? "clean" : (/snap|invalid|blowback|tamper|numerical/.test(t) ? "err" : "warn");
        return `<span class="tag ${cls}">${esc(t)}</span>`;
      }).join("");
      const fl = e.flights_used != null ? `${e.flights_used}/${e.flight_budget}` : "\u2014";
      const vs = e.vs_starter;
      const vsTxt = vs ? `${signed(vs.mean_delta_m)} <small>(${signed(vs.ci95_low_m)} to ${signed(vs.ci95_high_m)})</small>` : "\u2014";
      const sub = e.submission_kind === "explicit" ? "submitted" : (e.submission_kind === "recovered" ? `recovered${e.submission_reason ? " (" + esc(String(e.submission_reason).replace(/_/g, " ")) + ")" : ""}` : esc(e.submission_kind));
      const eff = (e.efficiency || []).filter((p) => p.flights > 0).map((p) => (p.reached && p.improvement_m != null ? signed(p.improvement_m, 1) : "\u2014")).join(" / ") || "\u2014";
      return `<tr>
        <td>${e.valid ? i + 1 : "\u2014"}</td>
        <td class="l"><strong>${esc(e.id)}</strong></td>
        <td class="l">${esc(e.model)}</td>
        <td><strong style="color:#38bdf8">${num(e.primary_score_m)}</strong></td>
        <td>${vsTxt}</td>
        <td>${num(e.intact_score_m)}</td>
        <td>${num(e.median_distance_m)}</td>
        <td>${num(e.break_rate_pct, 1)}%</td>
        <td>${fl}</td>
        <td>${e.cost_usd == null ? (e.cost_status && e.cost_status !== "untracked" ? `<small title="${esc(e.cost_status)}">unknown</small>` : "\u2014") : (e.cost_status === "lower_bound" ? "\u2265 " : "") + usd(e.cost_usd)}${basisTag(e.cost_basis)}</td>
        <td>${eff}</td>
        <td class="l">${sub}</td>
        <td class="l">${tagsHtml}</td>
      </tr>`;
    }).join("");
    return `<div class="panel">
      <div class="panel-title">Runs</div>
      <table><thead><tr><th>#</th><th class="l">Run</th><th class="l">Model</th><th>Primary (m)</th><th>vs starter (m, 95% CI)</th><th>Intact (m)</th><th>Median (m)</th><th>Breaks</th><th>Flights</th><th>Cost</th><th>\u0394 vs starter after 1 / 5 / 10 / 20 flights</th><th class="l">Entry</th><th class="l">Diagnostics</th></tr></thead>
      <tbody>${rows}</tbody></table>
    </div>`;
  }

  function regimeChart(entries) {
    const regimes = [...new Set(entries.flatMap((e) => Object.keys(e.regime_breakdown || {})))];
    if (!regimes.length) return "";
    let maxR = 20;
    entries.forEach((e) => regimes.forEach((rg) => { const v = e.regime_breakdown?.[rg]?.mean_distance_m || 0; if (v > maxR) maxR = v; }));
    const gw = (W - pad.l - pad.r) / regimes.length;
    const bw = Math.min(26, (gw - 16) / Math.max(1, entries.length));
    const rp = [];
    regimes.forEach((rg, ri) => {
      const gx = pad.l + ri * gw + 8;
      rp.push(`<text x="${gx + (gw - 16) / 2}" y="${H - 8}" text-anchor="middle" fill="#93a7c2" font-size="10.5">${esc(rg)}</text>`);
      entries.forEach((e, ei) => {
        const val = Number(e.regime_breakdown?.[rg]?.mean_distance_m || 0);
        const bh = (val / (maxR * 1.12)) * (H - pad.t - pad.b);
        rp.push(`<rect x="${gx + ei * (bw + 3)}" y="${H - pad.b - bh}" width="${bw}" height="${bh}" rx="2" fill="${COLORS[ei % COLORS.length]}"><title>${esc(e.id)} (${esc(rg)}): ${val.toFixed(1)}m</title></rect>`);
      });
    });
    entries.slice(0, 3).forEach((e, ei) => {
      rp.push(`<rect x="${pad.l + ei * 165}" y="5" width="9" height="9" rx="2" fill="${COLORS[ei % COLORS.length]}" /><text x="${pad.l + ei * 165 + 13}" y="13" fill="#cdd9ea" font-size="10">${esc(e.id.slice(0, 22))}</text>`);
    });
    return `<svg viewBox="0 0 ${W} ${H}">${rp.join("")}</svg>`;
  }

  function costChart(models) {
    const pts = models.filter((m) => m.mean_usd != null && m.mean_usd > 0 && m.mean_score_priced != null);
    if (!pts.length) return "";
    const xs = pts.map((m) => Math.log10(m.mean_usd));
    let x0 = Math.floor(Math.min(...xs)), x1 = Math.ceil(Math.max(...xs));
    if (x1 - x0 < 1) x1 = x0 + 1;
    let maxY = 10;
    pts.forEach((m) => { if (m.mean_score_priced > maxY) maxY = m.mean_score_priced; });
    const sx = (v) => pad.l + 16 + ((Math.log10(v) - x0) / (x1 - x0)) * (W - pad.l - pad.r - 32);
    const sy = (v) => H - pad.b - (v / (maxY * 1.15)) * (H - pad.t - pad.b);
    const out = [];
    for (let k = 0; k <= 4; k++) {
      const val = (k / 4) * maxY * 1.15, y = sy(val);
      out.push(`<line x1="${pad.l}" y1="${y}" x2="${W - pad.r}" y2="${y}" stroke="#1c2739" /><text x="${pad.l - 5}" y="${y + 3}" text-anchor="end" fill="#647996" font-size="10">${val.toFixed(0)}m</text>`);
    }
    for (let e = x0; e <= x1; e++) {
      const x = sx(Math.pow(10, e));
      out.push(`<line x1="${x}" y1="${pad.t}" x2="${x}" y2="${H - pad.b}" stroke="#1c2739" /><text x="${x}" y="${H - 10}" text-anchor="middle" fill="#647996" font-size="10">${usd(Math.pow(10, e))}</text>`);
    }
    const front = pts.filter((m) => m.pareto).sort((a, b) => a.mean_usd - b.mean_usd);
    if (front.length > 1) {
      const d = front.map((m, i) => `${i ? "L" : "M"}${sx(m.mean_usd).toFixed(1)},${sy(m.mean_score_priced).toFixed(1)}`).join(" ");
      out.push(`<path d="${d}" fill="none" stroke="#22c55e" stroke-width="1.5" stroke-dasharray="4 3" opacity="0.8" />`);
    }
    pts.forEach((m, i) => {
      const x = sx(m.mean_usd), y = sy(m.mean_score_priced), c = COLORS[i % COLORS.length];
      const tip = `<title>${esc(m.model)}: ${usd(m.mean_usd)} per run, ${num(m.mean_score_priced)} m (${m.n_priced} priced run${m.n_priced === 1 ? "" : "s"})${m.pareto ? " \u00b7 on the cost/score front" : ""}</title>`;
      const shape = m.cost_basis === "energy"
        ? `<rect x="${x - 5}" y="${y - 5}" width="10" height="10" fill="${c}" stroke="${m.pareto ? "#22c55e" : "none"}" stroke-width="2">${tip}</rect>`
        : m.cost_basis === "mixed"
          ? `<path d="M${x},${y - 6.5}L${x + 6.5},${y}L${x},${y + 6.5}L${x - 6.5},${y}Z" fill="${c}" stroke="${m.pareto ? "#22c55e" : "none"}" stroke-width="2">${tip}</path>`
          : `<circle cx="${x}" cy="${y}" r="5.5" fill="${c}" stroke="${m.pareto ? "#22c55e" : "none"}" stroke-width="2">${tip}</circle>`;
      out.push(shape, `<text x="${x + 9}" y="${y + 3.5}" fill="#cdd9ea" font-size="10">${esc(String(m.model).split("/").pop().slice(0, 26))}</text>`);
    });
    out.push(`<text x="${pad.l}" y="13" fill="#93a7c2" font-size="10">\u25cf API \u00a0 \u25a0 Energy \u00a0 \u25c6 Mixed \u00a0 green outline and dashed line: cost/score front</text>`);
    return `<div class="panel"><div class="panel-title">Cost vs score (mean $ per run, log scale)</div><div style="padding:10px;"><svg viewBox="0 0 ${W} ${H}">${out.join("")}</svg></div></div>`;
  }

  function curveChart(entries) {
    let maxX = 5, maxY = 20;
    entries.forEach((e) => (e.learning_curve || []).forEach((pt) => { if (pt.idx > maxX) maxX = pt.idx; if (pt.x > maxY) maxY = pt.x; }));
    const sx = (v) => pad.l + ((v - 1) / Math.max(1, maxX - 1)) * (W - pad.l - pad.r);
    const sy = (v) => H - pad.b - (v / (maxY * 1.12)) * (H - pad.t - pad.b);
    const cp = [];
    for (let k = 0; k <= 4; k++) {
      const val = (k / 4) * maxY * 1.12;
      const y = sy(val);
      cp.push(`<line x1="${pad.l}" y1="${y}" x2="${W - pad.r}" y2="${y}" stroke="#1c2739" /><text x="${pad.l - 5}" y="${y + 3}" text-anchor="end" fill="#647996" font-size="10">${val.toFixed(0)}m</text>`);
    }
    entries.forEach((e, ei) => {
      const pts = e.learning_curve || [];
      if (!pts.length) return;
      const d = pts.map((p, i) => `${i === 0 ? "M" : "L"}${sx(p.idx).toFixed(1)},${sy(p.x).toFixed(1)}`).join(" ");
      cp.push(`<path d="${d}" fill="none" stroke="${COLORS[ei % COLORS.length]}" stroke-width="2" />`);
      pts.forEach((p) => cp.push(`<circle cx="${sx(p.idx)}" cy="${sy(p.x)}" r="3" fill="${COLORS[ei % COLORS.length]}"><title>${esc(e.id)} flight #${p.idx} (${esc(p.wind)}): ${p.x}m</title></circle>`));
    });
    return `<svg viewBox="0 0 ${W} ${H}">${cp.join("")}</svg>`;
  }

  document.getElementById("groups").innerHTML = groups.map((g) => `
    <h2>${esc(g.label)}</h2>
    <div class="cond">${g.entries.length} run${g.entries.length === 1 ? "" : "s"}${g.legacy ? " \u00b7 saved before conditions were recorded: track, split, mode and budget are reconstructed, the rest is unknown" : ""}</div>
    ${modelTable(g)}
    ${costChart(g.models)}
    ${runTable(g)}
    <div class="grid2">
      <div class="panel"><div class="panel-title">Per-Regime Mean Distance (m)</div><div style="padding:10px;">${regimeChart(g.entries)}</div></div>
      <div class="panel"><div class="panel-title">Test-Flight Distance by Flight # (each flight's own wind)</div><div style="padding:10px;">${curveChart(g.entries)}</div></div>
    </div>`).join("") || `<p class="note">No evaluated runs found.</p>`;
})();
</script>
</body>
</html>
"""
