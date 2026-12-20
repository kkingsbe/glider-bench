import { fmtMetres } from "../legacy/format.js";
import type { RunEntry } from "./runs";
import { runHref } from "./runs";
import { signed } from "./format";
import { ModelTag } from "./parts";
import type { Pair } from "./types";
import s from "./Pair.module.css";

function Side({ role, id, entry }: { role: "A" | "B"; id: string; entry: RunEntry | undefined }) {
  return (
    <div className={s.side} data-run={id} data-mg={entry?.model.id}>
      <span className={s.role}>{role}</span>
      <div className={s.sideText}>
        <a className={s.id} href={runHref(id)}>
          {id}
        </a>
        {entry && <ModelTag model={entry.model} />}
      </div>
      <span className={s.score}>{entry ? `${fmtMetres(entry.run.score_m, 1)} m` : ""}</span>
    </div>
  );
}

/** The paired per-seed difference between exactly two selected runs (B minus A). */
export function PairReadout({ pair, runs }: { pair: Pair; runs: Map<string, RunEntry> }) {
  const a = runs.get(pair.a);
  const b = runs.get(pair.b);
  const ok =
    pair.comparable &&
    pair.mean_delta_m != null &&
    pair.ci95_low_m != null &&
    pair.ci95_high_m != null;
  const delta = pair.mean_delta_m ?? 0;
  const lo = pair.ci95_low_m ?? 0;
  const hi = pair.ci95_high_m ?? 0;
  const span = Math.max(2, Math.abs(lo), Math.abs(hi), Math.abs(delta)) * 1.15;
  const x = (v: number) => `${((v + span) / (2 * span)) * 100}%`;
  return (
    <section className={s.pair} aria-labelledby="pair-h">
      <h2 id="pair-h" className={s.h}>
        A against B
      </h2>
      <div className={s.sides}>
        <Side role="A" id={pair.a} entry={a} />
        <Side role="B" id={pair.b} entry={b} />
      </div>
      {ok ? (
        <div className={s.result}>
          <p className={s.verdict}>
            {pair.distinguishable
              ? `B ${delta > 0 ? "beats" : "trails"} A by ${fmtMetres(Math.abs(delta), 1)} m on the same ${pair.n_seeds} seeds, and the interval excludes zero.`
              : `No distinguishable difference over ${pair.n_seeds} seeds: the interval includes zero.`}
          </p>
          <svg
            className={s.axis}
            height="46"
            role="img"
            aria-label={`Paired difference B minus A: mean ${signed(delta, 2)} m, 95% interval ${signed(lo, 2)} to ${signed(hi, 2)} m`}
          >
            <line className={s.zero} x1={x(0)} x2={x(0)} y1="0" y2="34" />
            <line className={s.base} x1="0" x2="100%" y1="34.5" y2="34.5" />
            <line className={s.ci} x1={x(lo)} x2={x(hi)} y1="17" y2="17" />
            <line className={s.cap} x1={x(lo)} x2={x(lo)} y1="11" y2="23" />
            <line className={s.cap} x1={x(hi)} x2={x(hi)} y1="11" y2="23" />
            <svg x={x(delta)} y="17" overflow="visible">
              <path className={s.mean} d="M0,-7 l6,7 l-6,7 l-6,-7 z" />
            </svg>
            <text
              className={s.t}
              x="0"
              y="45"
              textAnchor="start"
            >{`A better  ← ${fmtMetres(-span, 0)} m`}</text>
            <text className={s.t} x={x(0)} y="45" textAnchor="middle">
              0
            </text>
            <text
              className={s.t}
              x="100%"
              y="45"
              textAnchor="end"
            >{`+${fmtMetres(span, 0)} m →  B better`}</text>
          </svg>
          <dl className={s.nums}>
            <div>
              <dt>Mean difference</dt>
              <dd>{signed(delta, 2)} m</dd>
            </div>
            <div>
              <dt>95% interval</dt>
              <dd>
                {signed(lo, 2)} to {signed(hi, 2)} m
              </dd>
            </div>
            <div>
              <dt>B wins</dt>
              <dd>{pair.wins}</dd>
            </div>
            <div>
              <dt>A wins</dt>
              <dd>{pair.losses}</dd>
            </div>
            <div>
              <dt>Ties</dt>
              <dd>{pair.ties}</dd>
            </div>
          </dl>
        </div>
      ) : (
        <p className={s.verdict}>
          These two runs cannot be compared: {pair.reason ?? "unknown reason"}.
        </p>
      )}
    </section>
  );
}
