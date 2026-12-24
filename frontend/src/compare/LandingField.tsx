/**
 * The landing field: the ground from straight above, thrower at the left, one metre the same
 * length both ways. The marked model's flights are in bright ink, every other model's landings
 * are grey dots. What it shows comes from field.ts and fieldText.ts; useFieldMotion.ts places the
 * number and moves things, outside React's render.
 */
import { memo, useId, useMemo, useRef } from "react";
import { useTracks } from "./api";
import { fieldGeometry, fieldReach, RULER, standings } from "./field";
import { DistanceLines, Grid, LineNames, Ruler, type Line } from "./FieldGround";
import { LandingMark, Score, Tracks, type Track } from "./FieldMarks";
import {
  emptyText,
  facts,
  landingsOf,
  numberLines,
  sentence,
  tracksLoading,
  validRuns,
  type Model,
} from "./fieldText";
import { bestRun, isDrawn, type Gliders } from "./outline";
import { Standings } from "./Standings";
import { noDesign, type TableColumn, type TableRow } from "./table";
import { useFieldMotion, type Subject } from "./useFieldMotion";
import { useMedia } from "./useMedia";
import { useStage } from "./useStage";
import s from "./LandingField.module.css";

/** As many names as the standings hold. */
const NAMES = 8;

interface Props {
  /** The table on show, and which of its classes. */
  rows: readonly TableRow[];
  sorted: number;
  column: TableColumn;
  /** The end of every distance scale on the page. */
  maxM: number;
  /** Whether the starter's distance is a line. */
  starter: boolean;
  /** Version, mode, start, settings and class: a change of these draws the flights again. */
  scene: string;
  marked: string | null;
  kept: string | null;
  gliders: Gliders;
  onKeep: (setup: string | null) => void;
  onMore: () => void;
}

export const LandingField = memo(function LandingField(props: Props) {
  const { rows, sorted, column, maxM, starter, scene, marked, kept, gliders } = props;
  const id = useId().replace(/\W/g, "");
  const field = useRef<HTMLElement>(null);
  const board = useRef<HTMLDivElement>(null);
  const sheet = useRef<SVGSVGElement>(null);
  const heading = useRef<HTMLDivElement>(null);
  const phone = useMedia("(max-width: 760px)");
  const stage = useStage(field, board);

  const models = useMemo(
    () =>
      rows.flatMap((r): Model[] => {
        const cell = r.cells[sorted];
        return cell ? [{ setup: r.setup, name: r.name, cell }] : [];
      }),
    [rows, sorted],
  );
  const model = models.find((m) => m.setup === marked);
  const runIds = useMemo(() => (model ? validRuns(model.cell).map((r) => r.run_id) : []), [model]);
  const answers = useTracks(runIds, scene);
  const reach = useMemo(() => fieldReach(rows), [rows]);

  const geo = stage?.width
    ? fieldGeometry({
        width: stage.width,
        windowHeight: stage.windowHeight,
        top: stage.top,
        end: maxM,
        reach,
        standings: stage.standings ? stage.standings.height + 12 : 0,
        phone,
      })
    : null;

  const run = model ? bestRun(model.cell) : null;
  const found = run ? gliders[run] : undefined;
  const score = model && !noDesign(model.cell) ? model.cell.mean_m : null;
  const glider = score !== null && isDrawn(found) ? found : null;
  const tracks: Track[] = (model ? validRuns(model.cell) : []).flatMap((r) => {
    const got = answers.tracks[r.run_id];
    if (!got || !("flights" in got)) return [];
    const broke = new Set(r.landings.filter((l) => l.broke).map((l) => l.seed));
    return got.flights.map((f) => ({
      key: `${r.run_id}:${f.seed}`,
      broke: broke.has(f.seed),
      points: f.points,
    }));
  });
  const about = model && facts(model.cell, answers);
  const others = models.filter((m) => m.setup !== model?.setup);
  const where = column.label;
  const empty = model ? "" : emptyText(where, models);
  const lines: Line[] = [
    ...(column.reference !== null ? [{ kind: "reference" as const, m: column.reference }] : []),
    ...(starter && column.starter !== null
      ? [{ kind: "starter" as const, m: column.starter }]
      : []),
  ];

  const subject: Subject | null =
    geo && model
      ? {
          setup: model.setup,
          score,
          plusMinus: model.cell.plus_minus_m,
          landings: landingsOf(model.cell),
          hasTracks: tracks.length > 0,
          tracks: tracks.map((t) =>
            t.points.map(([d, side]): [number, number] => [geo.x(d), geo.y(side)]),
          ),
          loading: tracksLoading(model.cell, answers),
          span: glider ? (glider.span_m * geo.px) / 2 : 0,
          gliderPending: !!run && score !== null && found === undefined,
        }
      : null;
  useFieldMotion(sheet, heading, {
    geo,
    scene,
    subject,
    grey: others.flatMap((m) => landingsOf(m.cell)),
    standings: stage?.standings ?? null,
    window: stage?.window ?? "",
  });

  const top = standings(rows, sorted, NAMES);
  return (
    <section ref={field} className={s.field} aria-label="Landing field">
      <div ref={heading} className={s.heading}>
        {phone && model && about && (
          <>
            {score === null ? (
              <p className={s.bad}>no valid design</p>
            ) : (
              <p className={s.big}>
                <span data-part="value" />
                <span className={s.unit}> m</span>
              </p>
            )}
            <p className={s.name}>{model.name}</p>
            {[about.flights, ...about.notes].filter(Boolean).map((t) => (
              <p key={t} className={s.sub}>
                {t}
              </p>
            ))}
          </>
        )}
      </div>
      {!phone && models.length > 0 && (
        <Standings
          ref={board}
          title={where}
          shown={top.shown}
          more={top.more}
          marked={marked}
          kept={kept}
          onKeep={props.onKeep}
          onMore={props.onMore}
        />
      )}
      {geo && (
        <svg
          ref={sheet}
          className={s.ground}
          width={geo.width}
          height={geo.height + RULER}
          role="img"
          aria-label={sentence(where, models, model, answers)}
        >
          <clipPath id={`${id}plot`}>
            <rect width={geo.width} height={geo.height} />
          </clipPath>
          <clipPath id={`${id}front`}>
            <rect data-part="front" height={geo.height} />
          </clipPath>
          <mask
            id={`${id}cut`}
            maskUnits="userSpaceOnUse"
            x={0}
            y={0}
            width={geo.width}
            height={geo.height}
          >
            <rect className={s.keep} width={geo.width} height={geo.height} />
            <g className={s.cut} data-part="cuts">
              {model &&
                about &&
                !phone &&
                [...(score === null ? [] : [null]), ...numberLines(model, about)].map((_, i) => (
                  <rect key={i} />
                ))}
            </g>
            <g className={s.cut} data-part="namecuts">
              {lines.map((l) => (
                <rect key={l.kind} />
              ))}
            </g>
          </mask>

          <g mask={`url(#${id}cut)`}>
            <Grid geo={geo} />
          </g>
          {model && (
            <rect
              key={`band ${model.setup}`}
              className={s.band}
              data-part="band"
              height={geo.height}
            />
          )}
          <g mask={`url(#${id}cut)`}>
            <DistanceLines geo={geo} lines={lines} />
          </g>
          <g clipPath={`url(#${id}plot)`} mask={`url(#${id}cut)`}>
            {model && <Tracks key={model.setup} geo={geo} tracks={tracks} />}
          </g>
          <g mask={`url(#${id}cut)`}>
            {others.map((m) => (
              <g key={m.setup} data-setup={m.setup}>
                {m.cell.runs.flatMap((r) =>
                  r.landings.map((l) => (
                    <LandingMark
                      key={`${r.run_id}:${l.seed}`}
                      geo={geo}
                      landing={l}
                      marked={false}
                    />
                  )),
                )}
              </g>
            ))}
          </g>
          <g mask={`url(#${id}cut)`}>
            {model && (
              <g key={model.setup} data-setup={model.setup}>
                {model.cell.runs.flatMap((r) =>
                  r.landings.map((l) => (
                    <LandingMark key={`${r.run_id}:${l.seed}`} geo={geo} landing={l} marked />
                  )),
                )}
              </g>
            )}
          </g>
          {model && about && (
            <Score
              key={`score ${model.setup}`}
              geo={geo}
              glider={glider}
              run={run}
              score={score}
              lines={numberLines(model, about)}
            />
          )}
          <LineNames geo={geo} lines={lines} />
          <Ruler geo={geo} />
          {empty && (
            <text
              className={s.message}
              data-part="message"
              x={geo.width / 2}
              y={geo.height / 2 + 6}
              textAnchor="middle"
            >
              {empty}
            </text>
          )}
        </svg>
      )}
    </section>
  );
});
