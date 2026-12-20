import { fmtDuration, fmtMetres, fmtUsd } from "../legacy/format.js";
import { fmtCount } from "../legacy/format.js";
import type { Highlight } from "./highlight";
import { modelLabel } from "./labels";
import { pct } from "./format";
import type { RunEntry } from "./runs";
import type { ModelGroup } from "./types";
import s from "./Readout.module.css";

const costBits = (r: RunEntry["run"]) =>
  [
    r.cost.usd != null ? fmtUsd(r.cost.usd) : null,
    r.cost.tokens != null ? `${fmtCount(r.cost.tokens)} tokens` : null,
    r.cost.llm_s != null ? `${fmtDuration(r.cost.llm_s)} model` : null,
    r.cost.wall_s != null ? `${fmtDuration(r.cost.wall_s)} wall` : null,
  ].filter(Boolean);

/** The numbers for whatever is hovered or focused; a fixed strip, so nothing floats over the charts. */
export function Readout({
  hl,
  runs,
  models,
}: {
  hl: Highlight;
  runs: Map<string, RunEntry>;
  models: Map<string, ModelGroup>;
}) {
  const entry = hl.run ? runs.get(hl.run) : undefined;
  const model = entry?.model ?? (hl.mg ? models.get(hl.mg) : undefined);
  let body;
  if (entry && model) {
    const r = entry.run;
    body = (
      <>
        <span className={s.id}>{r.run_id}</span>
        <span>{modelLabel(model).full}</span>
        <b>{r.valid ? `${fmtMetres(r.score_m, 2)} m` : "invalid, 0 m"}</b>
        <span>intact {fmtMetres(r.intact_score_m, 1)}</span>
        <span>median {fmtMetres(r.median_distance_m, 1)}</span>
        <span>{pct(r.break_rate)} broke</span>
        <span>{r.submission_kind === "explicit" ? "submitted" : r.submission_kind}</span>
        <span>{costBits(r).join(" · ") || "no cost recorded"}</span>
      </>
    );
  } else if (model) {
    body = (
      <>
        <span className={s.id}>{modelLabel(model).full}</span>
        <b>{fmtMetres(model.score.mean, 1)} m mean</b>
        <span>
          {model.score.n} {model.score.n === 1 ? "run" : "runs"}
        </span>
        <span>
          {model.score.ci95_low == null
            ? "needs 3 runs for an interval"
            : `95% ${fmtMetres(model.score.ci95_low, 1)} to ${fmtMetres(model.score.ci95_high, 1)} m`}
        </span>
        <span>valid {pct(model.valid_rate)}</span>
      </>
    );
  } else {
    body = (
      <span className={s.hint}>
        Hover or focus a run or a model group to follow it through every chart.
      </span>
    );
  }
  return (
    <div className={s.readout} aria-live="off">
      {body}
    </div>
  );
}
