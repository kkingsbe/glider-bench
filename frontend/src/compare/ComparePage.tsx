import { useEffect, useMemo, useRef, useState, type FocusEvent, type PointerEvent } from "react";
import { Link, useSearchParams } from "react-router";
import {
  ARCHIVE_NOTE,
  effectiveView,
  parseView,
  withView,
  type BenchmarkView,
} from "../lib/benchmark";
import { ViewSwitch } from "../lib/ViewSwitch";
import { useCompare } from "./api";
import { CostPanel } from "./Cost";
import { Legend, FarthestPanel } from "./Farthest";
import {
  applyHighlight,
  highlightFromTarget,
  HighlightContext,
  NO_HIGHLIGHT,
  type Highlight,
} from "./highlight";
import { ImprovementPanel, NotApplicable } from "./Improvement";
import { defaultMeasure, MEASURES, measureCount, measureDef } from "./measures";
import { CostNumbers, ImprovementNumbers } from "./Numbers";
import { orderByClass, panelTitle } from "./panels";
import { PairReadout } from "./Pair";
import { colorsRepeat, modelIndex } from "./palette";
import { Readout } from "./Readout";
import { RegimePanel } from "./RegimeGrid";
import { indexRuns } from "./runs";
import { costDomain, flightsMax, metreMax } from "./scale";
import { filterByView, parseRuns, selectionNotes, versionCounts } from "./select";
import type { CompareResponse, Group, MeasureKey } from "./types";
import s from "./ComparePage.module.css";

function Section({
  id,
  n,
  title,
  blurb,
  children,
}: {
  id: string;
  n: number;
  title: string;
  blurb: string;
  children: React.ReactNode;
}) {
  return (
    <section className={s.section} aria-labelledby={id}>
      <div className={s.sectionHead}>
        <h2 id={id}>
          <span className={s.n}>{n}</span> {title}
        </h2>
        <p>{blurb}</p>
      </div>
      {children}
    </section>
  );
}

function PanelHead({ group }: { group: Group }) {
  const n = group.runs.length;
  return (
    <header className={s.panelHead}>
      <h3>{panelTitle(group)}</h3>
      <span className={s.meta}>
        {n} {n === 1 ? "run" : "runs"} · {group.models.length} model{" "}
        {group.models.length === 1 ? "group" : "groups"}
        {group.legacy && (
          <span
            className={s.legacy}
            title="These runs were saved before their conditions were recorded; the conditions are inferred."
          >
            {" "}
            · conditions inferred
          </span>
        )}
      </span>
    </header>
  );
}

function Panels({
  groups,
  children,
}: {
  groups: Group[];
  children: (g: Group) => React.ReactNode;
}) {
  return (
    <div className={s.panels}>
      {groups.map((g) => (
        <div key={g.key} className={s.panel}>
          <PanelHead group={g} />
          {children(g)}
        </div>
      ))}
    </div>
  );
}

function Body({
  data,
  ids,
  view,
  bar,
}: {
  data: CompareResponse;
  ids: string[] | null;
  view: BenchmarkView;
  bar: React.ReactNode;
}) {
  const [hl, setHl] = useState<Highlight>(NO_HIGHLIGHT);
  const [picked, setPicked] = useState<MeasureKey | null>(null);
  const groups = useMemo(() => orderByClass(data.groups), [data.groups]);
  const runs = useMemo(() => indexRuns(data), [data]);
  const models = useMemo(() => modelIndex(groups), [groups]);
  const max = useMemo(() => metreMax(groups), [groups]);
  const fMax = useMemo(() => flightsMax(groups), [groups]);
  const dflt = useMemo(() => defaultMeasure(groups), [groups]);
  const measure = picked ?? dflt.key;
  const domain = useMemo(() => costDomain(groups, measure), [groups, measure]);
  const roles = useMemo(() => {
    const m = new Map<string, "A" | "B">();
    if (data.pair) {
      m.set(data.pair.a, "A");
      m.set(data.pair.b, "B");
    }
    return m;
  }, [data.pair]);
  const total = groups.reduce((n, g) => n + g.runs.length, 0);
  const iterative = groups.filter((g) => g.iterative);
  const def = measureDef(measure);

  const mgOfRun = (run: string) => runs.get(run)?.model.id ?? null;
  const over = (e: PointerEvent | FocusEvent) => setHl(highlightFromTarget(e.target, mgOfRun));
  const rootRef = useRef<HTMLDivElement>(null);
  // Covers everything under the page root (tables, side lists); charts also re-apply it after each redraw.
  useEffect(() => {
    if (rootRef.current) applyHighlight(rootRef.current, hl);
  });
  const notes = selectionNotes(data.selection);
  const pending = data.unfinished.length;

  return (
    <HighlightContext value={hl}>
      <div
        ref={rootRef}
        onPointerOver={over}
        onPointerLeave={() => setHl(NO_HIGHLIGHT)}
        onFocus={over}
        onBlur={() => setHl(NO_HIGHLIGHT)}
      >
        <Readout hl={hl} runs={runs} models={models} />
        <div className={s.page}>
          <header className={s.head}>
            <div className={s.headRow}>
              <h1>Compare</h1>
              {bar}
            </div>
            {view === "archive" && !ids && <p className={s.dim}>{ARCHIVE_NOTE}</p>}
            <p className={s.summary}>
              {ids
                ? `${total} selected ${total === 1 ? "run" : "runs"}`
                : `Every ${view === "archive" ? "archived " : ""}scored run: ${total}`}{" "}
              · {groups.length} {groups.length === 1 ? "set of conditions" : "sets of conditions"} ·{" "}
              {models.size} model {models.size === 1 ? "group" : "groups"}. Runs are only compared
              within their own conditions, and nothing is averaged across them.
              {ids && (
                <>
                  {" "}
                  <Link to="/compare">Show every scored run</Link>
                </>
              )}
            </p>
            {notes.map((n) => (
              <p key={n} className={s.warn} role="status">
                {n}
              </p>
            ))}
            {pending > 0 && (
              <p className={s.dim}>
                {pending} {pending === 1 ? "run has" : "runs have"} no scorecard (queued, running,
                stopped or failed) and {pending === 1 ? "is" : "are"} counted but not drawn.
              </p>
            )}
            {colorsRepeat(groups) && (
              <p className={s.dim}>
                More than eight model groups: colours repeat, so read the labels.
              </p>
            )}
          </header>

          {data.pair && <PairReadout pair={data.pair} runs={runs} />}

          <Section
            id="s-farthest"
            n={1}
            title="Who flies farthest"
            blurb="Each run's 20 held-out landings on one metre scale, its score as the marker. Panels share the scale, so a model reads the same across conditions."
          >
            <Legend />
            <Panels groups={groups}>
              {(g) => <FarthestPanel group={g} max={max} roles={roles} />}
            </Panels>
          </Section>

          <Section
            id="s-improve"
            n={2}
            title="How fast it improves"
            blurb="Held-out score of the design after N test flights, from the starter at 0. Faint lines are runs; the bold line is the model group's mean."
          >
            {iterative.length === 0 ? (
              <p className={s.dim}>Does not apply: every set of conditions here is one-shot.</p>
            ) : null}
            <Panels groups={groups}>
              {(g) =>
                g.iterative ? (
                  <ImprovementPanel group={g} yMax={max} flightsMax={fMax} />
                ) : (
                  <NotApplicable group={g} />
                )
              }
            </Panels>
            <ImprovementNumbers groups={groups} />
          </Section>

          <Section
            id="s-cost"
            n={3}
            title="What the score costs"
            blurb="Score against what the run spent, on a log axis. Rings are model-group means; the step line joins runs nothing else beats on both cost and score."
          >
            <div className={s.controls} role="group" aria-label="Cost measure">
              {MEASURES.map((m) => {
                const count = measureCount(groups, m.key);
                return (
                  <button
                    key={m.key}
                    type="button"
                    className="btn small"
                    aria-pressed={measure === m.key}
                    disabled={count === 0}
                    title={
                      count === 0
                        ? `No run here has a ${m.label.toLowerCase()} figure`
                        : `${count} of ${total} runs`
                    }
                    onClick={() => setPicked(m.key)}
                  >
                    {m.label}
                  </button>
                );
              })}
              {dflt.fellBack && picked === null && (
                <span className={s.dim}>
                  No run here has a USD price (local models are not priced unless you set one), so
                  this starts on {def.label.toLowerCase()}.
                </span>
              )}
            </div>
            <Panels groups={groups}>
              {(g) => <CostPanel group={g} measure={measure} domain={domain} yMax={max} />}
            </Panels>
            <CostNumbers groups={groups} />
          </Section>

          <Section
            id="s-regimes"
            n={4}
            title="Where it wins or fails"
            blurb="Mean landing distance per wind regime on the same metre scale; ✕ marks the share of that regime's seeds that broke."
          >
            <Panels groups={groups}>{(g) => <RegimePanel group={g} max={max} />}</Panels>
          </Section>
        </div>
      </div>
    </HighlightContext>
  );
}

function Empty({
  title,
  children,
  bar = null,
  back = "/",
}: {
  title: string;
  children: React.ReactNode;
  bar?: React.ReactNode;
  back?: string;
}) {
  return (
    <div className={s.page}>
      <header className={s.head}>
        <div className={s.headRow}>
          <h1>Compare</h1>
          {bar}
        </div>
      </header>
      <div className={s.empty}>
        <h2>{title}</h2>
        {children}
        <p>
          <Link to={back}>Back to runs</Link>
        </p>
      </div>
    </div>
  );
}

export default function ComparePage() {
  const [params] = useSearchParams();
  const ids = useMemo(() => parseRuns(params.get("runs")), [params]);
  const q = useCompare(ids);
  const [, setParams] = useSearchParams();
  const wanted = parseView(params.get("view"));
  // named runs are drawn whatever their version, and then there is no switch
  const counts = useMemo(() => (q.data && !ids ? versionCounts(q.data) : null), [q.data, ids]);
  const view = counts ? effectiveView(wanted, counts.archive) : "current";
  const data = useMemo(
    () => (q.data && !ids ? filterByView(q.data, view) : q.data),
    [q.data, ids, view],
  );
  const bar =
    counts && counts.archive > 0 ? (
      <ViewSwitch
        view={view}
        nCurrent={counts.current}
        nArchive={counts.archive}
        label="scored runs"
        onChange={(v) => setParams((p) => withView(p, v))}
      />
    ) : null;

  if (q.isPending)
    return (
      <div className={s.page}>
        <p className={s.dim} role="status">
          Loading comparison…
        </p>
      </div>
    );
  if (q.isError && !q.data) {
    return (
      <Empty title="The comparison could not be loaded">
        <p className={s.dim}>{q.error.message}. It tries again every 15 seconds.</p>
      </Empty>
    );
  }
  if (!data) return null;
  const archived = counts?.archive ?? 0;
  if (data.groups.length === 0) {
    const notes = selectionNotes(data.selection);
    return (
      <Empty
        title={
          ids
            ? "None of the selected runs has a score"
            : archived > 0
              ? "No current scored runs yet"
              : "No scored runs yet"
        }
        bar={bar}
        back={view === "archive" ? "/?view=archive" : "/"}
      >
        {notes.map((n) => (
          <p key={n} className={s.warn}>
            {n}
          </p>
        ))}
        <p className={s.dim}>
          A run is compared once it has a scorecard.{" "}
          {data.unfinished.length > 0
            ? `${data.unfinished.length} run${data.unfinished.length === 1 ? " is" : "s are"} still without one.`
            : "Finish a run and it appears here."}
        </p>
        {archived > 0 && view === "current" && (
          <p>
            Runs scored before the construction classes and the corrected aerodynamics are in the
            archive: {archived} scored {archived === 1 ? "run" : "runs"}.{" "}
            <Link to="/compare?view=archive">Show the archive</Link>
          </p>
        )}
        {ids && (
          <p>
            <Link to="/compare">Show every scored run</Link>
          </p>
        )}
      </Empty>
    );
  }
  return <Body data={data} ids={ids} view={view} bar={bar} />;
}
