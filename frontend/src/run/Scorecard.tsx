import { useRef } from "react";
import { useBox } from "../lib/useBox";
import { fmtMetres, fmtPercent } from "../lib/format";
import { BreakMark } from "./charts/marks";
import { LandingRule } from "./charts/LandingRule";
import { cx, sr } from "./classes";
import { LinkIcon, PlayIcon } from "./icons";
import { breakName, noScoreWords, replayLink, ruleHeight } from "./scorecardLogic";
import type { EvalReplay, Reference, Scorecard as ScorecardData, SeedResult } from "./types";
import s from "./Scorecard.module.css";

/** Scorecards from before seeds had ids list them in id order. */
const seedId = (r: SeedResult, i: number): number => r.seed_id ?? i + 1;

/** The 20 held-out landings on one metre rule, at the width the box has. */
function RuleBox({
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
  return (
    <div className={s.lr} ref={host}>
      {box.w > 0 && sc.seed_results && (
        <LandingRule
          seeds={sc.seed_results}
          score={sc.valid ? (sc.primary_score_m ?? null) : null}
          reference={reference ? (reference.primary_score_m ?? null) : null}
          width={Math.max(200, box.w)}
          {...ruleHeight(panelWidth)}
        />
      )}
    </div>
  );
}

interface Props {
  scorecard: ScorecardData | null;
  evalReplays: readonly EvalReplay[];
  reference: Reference | null;
  status: string;
  /** The held-out flight on the 3D view, by its seed's id. */
  selected: number | null;
  onReplay: (seedId: number) => void;
}

/**
 * The scorecard: the table of 20 seeds is the subject, the summary is its caption. Wide panel: summary column left, table right.
 * Narrow panel: summary on top, table below (the panel scrolls). The switch is a container query on the dock panel.
 */
export function Scorecard({ status, ...rest }: Props) {
  const sc = rest.scorecard;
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
  return <ScorecardBody {...rest} sc={sc} />;
}

function ScorecardBody({
  sc,
  evalReplays,
  reference,
  selected,
  onReplay,
}: Omit<Props, "scorecard" | "status"> & { sc: ScorecardData }) {
  const root = useRef<HTMLDivElement>(null);
  const panel = useBox(root);
  const links = evalReplays.map(replayLink);
  const caption = "Best, median and worst as separate pages";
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
        <RuleBox sc={sc} reference={reference} panelWidth={panel.w} />
        {links.length > 0 && (
          <div className={s.scLinks}>
            <small>{caption}</small>
            <div role="group" aria-label={caption}>
              {links.map((l) => (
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
              ))}
            </div>
          </div>
        )}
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
              // The button is the row's control; its click bubbles, so the whole row works for a mouse.
              <tr
                key={i}
                className={cx(s.seed, r.structural_failure && "brk")}
                data-selected={seedId(r, i) === selected ? "1" : undefined}
                onClick={() => onReplay(seedId(r, i))}
              >
                <td className="n">{i + 1}</td>
                <td className="mono">
                  <button
                    type="button"
                    className={s.seedBtn}
                    aria-pressed={seedId(r, i) === selected}
                    title="Replay this flight in the 3D view"
                  >
                    <PlayIcon />
                    <span className={sr}>Replay </span>
                    {r.name}
                  </button>
                </td>
                <td>{String(r.regime).replace(/_/g, " ")}</td>
                <td className="n">{fmtMetres(r.x_land_m)}</td>
                <td className={cx("n", s.cDrift)}>{fmtMetres(r.y_land_m)}</td>
                <td className="n">{`${Number(r.flight_time_s).toFixed(2)} s`}</td>
                <td className="n">{`${(Number(r.peak_stress_ratio) * 100).toFixed(0)}%`}</td>
                <td>
                  {r.structural_failure && (
                    <>
                      <BreakMark />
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
