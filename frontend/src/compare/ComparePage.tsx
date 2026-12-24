import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { useCompare, useFlights, useGliders } from "./api";
import { ClassList } from "./ClassList";
import { CompareTable } from "./CompareTable";
import { CostChart } from "./CostChart";
import { markedSetup } from "./field";
import { useMarked } from "./highlight";
import { ImprovementChart } from "./ImprovementChart";
import { LandingField } from "./LandingField";
import { flownRuns, shownGliders } from "./plate";
import { tableModel, waitingText } from "./table";
import type { CompareResponse } from "./types";
import { useMedia } from "./useMedia";
import { columnsOf, editionOf, measuresOf, readView, writeView, type View } from "./view";
import { ViewControls } from "./ViewControls";
import c from "./Charts.module.css";
import s from "./ComparePage.module.css";

/** Kept while the app is open, so rows are still open on the way back from a run. */
let lastOpen: ReadonlySet<string> = new Set();

function Body({ data }: { data: CompareResponse }) {
  const [params, setParams] = useSearchParams();
  const view = useMemo(() => readView(params, data), [params, data]);
  const model = useMemo(() => tableModel(data, view), [data, view]);
  const { pointed, kept, keep } = useMarked();
  const board = useRef<HTMLDivElement>(null);
  const toTable = useCallback(() => {
    board.current?.focus({ preventScroll: true });
    board.current?.scrollIntoView();
  }, []);
  const [open, setOpen] = useState(lastOpen);
  useEffect(() => {
    lastOpen = open;
  }, [open]);
  const narrow = useMedia("(max-width: 760px)");
  const edition = editionOf(data, view.edition);
  const sorted = model.columns.findIndex((col) => col.classId === view.classId);
  const flights = useFlights(useMemo(() => flownRuns(model.rows, sorted), [model, sorted]));
  const gliders = useGliders(
    useMemo(() => shownGliders(model.rows, sorted, open, !narrow), [model, sorted, open, narrow]),
  );

  const scene = [view.edition, view.mode, view.start, view.settings, view.classId].join("|");

  const change = (patch: Partial<View>) => {
    const next = writeView({ ...view, ...patch }, data);
    if (next.toString() !== writeView(view, data).toString()) setParams(next);
  };
  const toggle = (setup: string) =>
    setOpen((was) => {
      const next = new Set(was);
      if (!next.delete(setup)) next.add(setup);
      return next;
    });
  const waiting = waitingText(edition.waiting);
  const Board = narrow ? ClassList : CompareTable;
  const column = model.columns[sorted];
  // The rows and charts follow what is pointed at, else a kept model that this class has.
  const lit =
    pointed ?? (model.rows.some((r) => r.setup === kept && r.cells[sorted]) ? kept : null);
  const chart = column && { rows: model.rows, sorted, column, maxM: model.maxM, lit };
  return (
    <>
      <div className={s.top}>
        <ViewControls editions={data.editions} edition={edition} view={view} onChange={change} />
      </div>
      {column && (
        <LandingField
          rows={model.rows}
          sorted={sorted}
          column={column}
          maxM={model.maxM}
          starter={view.start === "starter"}
          scene={scene}
          marked={markedSetup(model.rows, sorted, pointed, kept)}
          kept={kept}
          gliders={gliders}
          onKeep={keep}
          onMore={toTable}
        />
      )}
      <div className={s.rest}>
        {model.columns.length > 0 ? (
          <div ref={board} tabIndex={-1} className={s.board}>
            <Board
              model={model}
              sorted={sorted}
              flights={flights}
              gliders={gliders}
              scene={scene}
              lit={lit}
              onSort={(classId) => change({ classId })}
              open={open}
              onToggle={toggle}
            />
            {waiting && <p className={s.waiting}>{waiting}</p>}
          </div>
        ) : (
          <p className={s.waiting}>
            No scored runs in benchmark {edition.label} yet.{waiting && ` ${waiting}.`}
          </p>
        )}
        {chart && model.rows.some((r) => r.cells[sorted]) && (
          <div className={c.charts}>
            {view.mode !== "one_shot" && <ImprovementChart {...chart} />}
            <CostChart
              {...chart}
              measure={view.x}
              measures={measuresOf(columnsOf(edition, view))}
              onMeasure={(x) => change({ x })}
            />
          </div>
        )}
      </div>
    </>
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
