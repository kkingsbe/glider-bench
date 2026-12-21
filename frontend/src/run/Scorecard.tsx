import { useRef } from "react";
import { useBox } from "../home/hooks";
import { landingRuleSVG, breakMarkSVG } from "../legacy/charts.js";
import { fmtMetres, fmtPercent } from "../legacy/format.js";
import { cx } from "./classes";
import { Raw } from "./common";
import { LinkIcon } from "./icons";
import { breakName, noScoreWords, replayLink, ruleHeight } from "./scorecardLogic";
import type { EvalReplay, Reference, Scorecard as ScorecardData } from "./types";
import s from "./Scorecard.module.css";

/** The 20 held-out landings on one metre rule; drawn by the legacy chart code, at the width the box has. */
function LandingRule({
  sc,
  reference,
  panelWidth,
}: {
  sc: ScorecardData;
  reference: Reference | null;
  panelWidth: number;
}) {
  const host = useRef<HTMLDivElement>(null);
  const box = useBox(host);
  const html =
    box.w > 0 && sc.seed_results
      ? landingRuleSVG(sc.seed_results, {
          score: sc.valid ? (sc.primary_score_m ?? null) : null,
          reference: reference ? (reference.primary_score_m ?? null) : null,
          width: Math.max(200, box.w),
          ...ruleHeight(panelWidth),
        })
      : "";
  return <div className={s.lr} ref={host} dangerouslySetInnerHTML={{ __html: html }} />;
}

interface Props {
  scorecard: ScorecardData | null;
  evalReplays: readonly EvalReplay[];
  reference: Reference | null;
  status: string;
}

/**
 * The scorecard: the table of 20 seeds is the subject, the summary is its caption. Wide panel: summary column left, table right.
 * Narrow panel: summary on top, table below (the panel scrolls). The switch is a container query on the dock panel.
 */
export function Scorecard({ scorecard: sc, evalReplays, reference, status }: Props) {
  if (!sc) {
    return (
      <div className={s.empty}>
        <h3>Held-out scores are not in yet</h3>
        <p className="dim">{noScoreWords(status)}</p>
      </div>
    );
  }
  if (!sc.valid) {
    return (
      <div className={s.empty}>
        <h3 className="brk">The final design was not valid</h3>
        <p className="dim">No primary score was recorded.</p>
        <pre className={s.pre}>
          {(sc.validation_errors || []).join("\n") || "No detail recorded."}
        </pre>
      </div>
    );
  }
  return <ScorecardBody sc={sc} evalReplays={evalReplays} reference={reference} />;
}

function ScorecardBody({
  sc,
  evalReplays,
  reference,
}: {
  sc: ScorecardData;
  evalReplays: readonly EvalReplay[];
  reference: Reference | null;
}) {
  const root = useRef<HTMLDivElement>(null);
  const panel = useBox(root);
  const links = evalReplays.map(replayLink);
  const caption = "Replays of the best, median and worst seeds";
  return (
    <div className={s.sc} ref={root}>
      <div className={s.scSum}>
        <div className={s.scFigs}>
          <div className={cx(s.fig, s.lead)}>
            <small>Primary score</small>
            <b>
              {fmtMetres(sc.primary_score_m)}
              <span> m</span>
            </b>
          </div>
          <div className={s.fig}>
            <small>Median</small>
            <b>
              {fmtMetres(sc.median_distance_m)}
              <span> m</span>
            </b>
          </div>
          <div className={s.fig}>
            <small>Min</small>
            <b>
              {fmtMetres(sc.min_distance_m)}
              <span> m</span>
            </b>
          </div>
          <div className={s.fig}>
            <small>Max</small>
            <b>
              {fmtMetres(sc.max_distance_m)}
              <span> m</span>
            </b>
          </div>
          <div className={s.fig}>
            <small>Break rate</small>
            <b className={(sc.structural_failure_rate ?? 0) > 0 ? "brk" : undefined}>
              {fmtPercent(sc.structural_failure_rate)}
            </b>
          </div>
        </div>
        <LandingRule sc={sc} reference={reference} panelWidth={panel.w} />
        <div className={s.scLinks}>
          <small>{caption}</small>
          <div role="group" aria-label={caption}>
            {links.length ? (
              links.map((l) => (
                <a
                  key={l.url}
                  className={s.link}
                  href={l.url}
                  target="_blank"
                  rel="noopener"
                  title={l.full}
                >
                  <LinkIcon />
                  <span className={s.lk}>
                    {l.key ? (
                      <>
                        <span className={s.lkK}>{l.key}</span>
                        {l.rest && (
                          <>
                            {" "}
                            <span className={s.lkN}>{l.rest}</span>
                          </>
                        )}
                      </>
                    ) : (
                      l.full
                    )}
                  </span>
                </a>
              ))
            ) : (
              <span className="dim">None saved</span>
            )}
          </div>
        </div>
      </div>
      <div className={s.scTw}>
        <table className={cx("data", s.scTable)}>
          <thead>
            <tr>
              <th className="n">#</th>
              <th>Seed</th>
              <th>Regime</th>
              <th className="n">Landing, m</th>
              <th className={cx("n", s.cDrift)}>Drift y, m</th>
              <th className="n">Flight time</th>
              <th className="n">Peak stress</th>
              <th>Break</th>
            </tr>
          </thead>
          <tbody>
            {(sc.seed_results || []).map((r, i) => (
              <tr key={i} className={r.structural_failure ? "brk" : undefined}>
                <td className="n">{i + 1}</td>
                <td className="mono">{r.name}</td>
                <td>{String(r.regime).replace(/_/g, " ")}</td>
                <td className="n">{fmtMetres(r.x_land_m)}</td>
                <td className={cx("n", s.cDrift)}>{fmtMetres(r.y_land_m)}</td>
                <td className="n">{`${Number(r.flight_time_s).toFixed(2)} s`}</td>
                <td className="n">{`${(Number(r.peak_stress_ratio) * 100).toFixed(0)}%`}</td>
                <td>
                  {r.structural_failure && (
                    <>
                      <Raw html={breakMarkSVG(10)} />
                      <span className="brk">{` break${r.break_component ? ", " + breakName(String(r.break_component)) : ""}`}</span>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
