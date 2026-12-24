/** What is drawn on the ground for the models: landings, tracks and the marked one's score. */
import { landingSpot, type Geometry } from "./field";
import { arrowPath, trackOpacity, trackPath, trackWidth, type NumberLine } from "./fieldText";
import { craft, type Drawing } from "./outline";
import type { Landing, RunTracks } from "./types";
import s from "./LandingField.module.css";

interface MarkProps {
  geo: Geometry;
  landing: Landing;
  /** The marked model's are larger and bright, and red where a flight broke. */
  marked: boolean;
}

/** A dot where a flight came down, or an arrowhead on the edge it went past. */
export function LandingMark({ geo, landing, marked }: MarkProps) {
  const spot = landingSpot(geo, landing);
  const cls = marked ? `${s.landing} ${s.mine} ${landing.broke ? s.broke : ""}` : s.landing;
  // Smaller on the phone's strip, where a metre is only a few px.
  const size = marked ? (geo.phone ? 7 : 9) : geo.phone ? 5 : 6;
  const r = marked ? (geo.phone ? 2.2 : 3.2) : geo.phone ? 1.4 : 2.1;
  // The marked flights' dots come out with their tracks (useFieldMotion).
  const data = {
    "data-landing": true,
    "data-part": marked ? "dot" : undefined,
    "data-at": marked ? geo.x(landing.x_m) : undefined,
  };
  return spot.arrow ? (
    <path className={cls} d={arrowPath(spot, size)} {...data} />
  ) : (
    <circle className={cls} cx={spot.x.toFixed(1)} cy={spot.y.toFixed(1)} r={r} {...data} />
  );
}

export interface Track {
  key: string;
  broke: boolean;
  points: Extract<RunTracks, { flights: unknown }>["flights"][number]["points"];
}

export function Tracks({ geo, tracks }: { geo: Geometry; tracks: readonly Track[] }) {
  const style = {
    "--a": trackOpacity(tracks.length).toFixed(3),
    "--w": trackWidth(tracks.length),
  } as React.CSSProperties;
  // Broken flights first: on top they would turn the whole bundle at the throw red.
  return (
    <g data-part="tracks" style={style}>
      {[...tracks]
        .sort((a, b) => Number(b.broke) - Number(a.broke))
        .map((t) => (
          <path
            key={t.key}
            className={t.broke ? `${s.track} ${s.broke}` : s.track}
            d={trackPath(t.points, geo.x, geo.y)}
          />
        ))}
    </g>
  );
}

interface ScoreProps {
  geo: Geometry;
  glider: Drawing | null;
  run: string | null;
  /** Null when the model has no valid design: then there is no line. */
  score: number | null;
  lines: readonly NumberLine[];
}

/**
 * The line at the score, the glider on it and the large number beside it. Where they stand is set
 * by useFieldMotion, which needs the drawn text for it. A phone has the number above the strip.
 */
export function Score({ geo, glider, run, score, lines }: ScoreProps) {
  const paths = glider ? craft(glider, geo.px) : [];
  return (
    <>
      <g data-part="line">
        {score !== null && <line className={s.score} data-part="upper" />}
        {glider && (
          <>
            <line className={s.score} data-part="lower" y2={geo.height} />
            <g className={s.craft} data-part="craft" data-run={run}>
              {/* A rim of plate under it, so the tracks don't run into its outline. */}
              {paths.map((p, i) => (
                <path key={i} className={s.rim} d={p.d} />
              ))}
              {paths.map((p, i) => (
                <path key={i} d={p.d} />
              ))}
            </g>
          </>
        )}
      </g>
      {!geo.phone && (
        <>
          <line className={s.tie} data-part="tie" />
          <g data-part="block">
            {score !== null && (
              <text className={s.big} y={62} data-big>
                <tspan data-part="value" />
                <tspan className={s.unit} dx={6}>
                  m
                </tspan>
              </text>
            )}
            {lines.map((l, i) => (
              <text key={i} className={s[l.kind]} y={l.y}>
                {l.text}
              </text>
            ))}
          </g>
        </>
      )}
    </>
  );
}
