import { useMemo, useState, type FocusEvent, type PointerEvent } from "react";
import { useSearchParams } from "react-router";
import { useCompare, useFlights } from "./api";
import { ClassList } from "./ClassList";
import { CompareTable } from "./CompareTable";
import { HighlightContext, highlightFromTarget, NO_HIGHLIGHT } from "./highlight";
import { flownRuns } from "./plate";
import { tableModel, waitingText } from "./table";
import type { CompareResponse } from "./types";
import { useMedia } from "./useMedia";
import { editionOf, readView, writeView, type View } from "./view";
import { ViewControls } from "./ViewControls";
import s from "./ComparePage.module.css";

function Body({ data }: { data: CompareResponse }) {
  const [params, setParams] = useSearchParams();
  const view = useMemo(() => readView(params, data), [params, data]);
  const model = useMemo(() => tableModel(data, view), [data, view]);
  const [hl, setHl] = useState(NO_HIGHLIGHT);
  const narrow = useMedia("(max-width: 760px)");
  const edition = editionOf(data, view.edition);
  const sorted = model.columns.findIndex((c) => c.classId === view.classId);
  const runs = useMemo(() => flownRuns(model.rows, sorted), [model, sorted]);
  const flights = useFlights(runs);

  const change = (patch: Partial<View>) => {
    const next = writeView({ ...view, ...patch }, data);
    if (next.toString() !== writeView(view, data).toString()) setParams(next);
  };
  const point = (e: PointerEvent | FocusEvent) => {
    const next = highlightFromTarget(e.target, () => null);
    setHl((was) => (was.mg === next.mg && was.run === next.run ? was : next));
  };
  const waiting = waitingText(edition.waiting);
  const Board = narrow ? ClassList : CompareTable;
  return (
    <HighlightContext value={hl}>
      <div
        className={s.page}
        onPointerOver={point}
        onPointerLeave={() => setHl(NO_HIGHLIGHT)}
        onFocus={point}
        onBlur={() => setHl(NO_HIGHLIGHT)}
      >
        <ViewControls editions={data.editions} edition={edition} view={view} onChange={change} />
        {model.columns.length > 0 ? (
          <>
            <Board
              model={model}
              sorted={sorted}
              flights={flights}
              scene={[view.edition, view.mode, view.start, view.settings, view.classId].join("|")}
              lit={hl.mg}
              onSort={(classId) => change({ classId })}
            />
            {waiting && <p className={s.waiting}>{waiting}</p>}
          </>
        ) : (
          <p className={s.waiting}>
            No scored runs in benchmark {edition.label} yet.{waiting && ` ${waiting}.`}
          </p>
        )}
      </div>
    </HighlightContext>
  );
}

export default function ComparePage() {
  const q = useCompare();
  if (q.data) return <Body data={q.data} />;
  return (
    <div className={s.page}>
      {q.isError ? (
        <>
          <h1>Compare</h1>
          <h2>The comparison could not be loaded</h2>
          <p className={s.waiting}>{q.error.message}. It tries again every 15 seconds.</p>
        </>
      ) : (
        <p className={s.waiting} role="status">
          Loading comparison…
        </p>
      )}
    </div>
  );
}
