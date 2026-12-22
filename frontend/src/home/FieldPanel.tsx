import { useMemo, useRef } from "react";
import { fmtMetres, modelName } from "../lib/format";
import { useBox } from "../lib/useBox";
import { PlotSvg } from "../lib/PlotSvg";
import { QueueSlot } from "./Queue";
import { bestRun, fieldPlot, REF_M, type FieldSnap } from "./signature";
import { fieldPlotClass, plotStyles } from "./styles";
import type { Run } from "./types";
import type { ClearQueue } from "./useClearQueue";
import s from "./Panels.module.css";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

interface Props {
  /** What the plate draws from (see `useSettled`). */
  snap: FieldSnap;
  /** The runs as of now, for the standing and the counts. */
  runs: readonly Run[];
  queued: readonly Run[];
  onNewRun: () => void;
  onRemove: (id: string) => Promise<void>;
  clear: ClearQueue;
  /** True when keyboard focus was last in the panel. */
  hadFocus: () => boolean;
}

/** The idle panel: every test flight of every run on one plate, and the best run's standing beside it. */
export function FieldPanel({ snap, runs, queued, onNewRun, onRemove, clear, hadFocus }: Props) {
  const plateRef = useRef<HTMLDivElement>(null);
  const box = useBox(plateRef);
  const plate = useMemo(() => fieldPlot(box.w, box.h, snap, plotStyles), [box.w, box.h, snap]);
  const best = bestRun(runs);
  const nFail = snap.failed.size;
  const nRuns = runs.length;
  const nScored = runs.filter((r) => r.primary_score_m != null).length;

  let standing;
  if (best) {
    const diff = REF_M - best.primary_score_m!;
    const who = best.model ? modelName(best.model) : "Auto-detect";
    const ref = (
      <>
        {" "}
        classic_balsa (<span className="mono">{fmtMetres(REF_M)}</span> m)
      </>
    );
    const gap =
      Math.abs(diff) < 0.005 ? (
        <>
          Level with classic_balsa (<span className="mono">{fmtMetres(REF_M)}</span> m)
        </>
      ) : (
        <>
          <span className="mono">{fmtMetres(Math.abs(diff))}</span> m{" "}
          {diff > 0 ? "short of" : "past"}
          {ref}
        </>
      );
    standing = (
      <>
        <b className={s.fldNum} role="group" aria-labelledby="fld-best-l">
          {fmtMetres(best.primary_score_m)}
          <span className={s.u}> m</span>
        </b>
        <p className={s.fldWho}>
          <a
            className={cx("mono", s.rid)}
            href={`#/run/${encodeURIComponent(best.run_id)}`}
            title={best.run_id}
          >
            {best.run_id}
          </a>
          <span className="dim"> · </span>
          <span className={s.fldM} title={best.model || "Auto-detect the loaded model"}>
            {who}
          </span>
        </p>
        <p className={s.fldGap}>{gap}</p>
      </>
    );
  } else {
    standing = (
      <>
        <b className={cx(s.fldNum, s.none)} role="group" aria-labelledby="fld-best-l">
          <span className="dim">—</span>
        </b>
        <p className={s.fldGap}>No run has been scored yet.</p>
      </>
    );
  }

  const say = queued.length ? (
    <div className={s.fldSay}>
      <h2>Next run starts within a second or two</h2>
      <p className="dim">Nothing is running right now. Runs go one at a time.</p>
    </div>
  ) : (
    <>
      <div className={s.fldSay}>
        <h2>Nothing running</h2>
        <p className="dim">Queue a run, or a batch of models, to watch its flights land here.</p>
      </div>
      <button className="btn" type="button" onClick={onNewRun}>
        New run
      </button>
    </>
  );

  return (
    <section className={cx(s.fld, queued.length > 0 && s.qOn)} aria-label="Field so far">
      <div className={s.fldPlate} ref={plateRef}>
        <PlotSvg
          className={cx(s.fldPlot, fieldPlotClass)}
          options={plate?.options ?? null}
          label={plate?.label}
        />
      </div>
      <div className={s.fldSide}>
        <small id="fld-best-l">Best primary score</small>
        {standing}
        <div className={cx(s.nums, s.fldFacts)}>
          <div>
            <small>Runs scored</small>
            <b>
              {nScored}
              <span> of {nRuns}</span>
            </b>
          </div>
          <div>
            <small>Test flights on the plate</small>
            <b>
              {plate?.flights ?? 0}
              {nFail > 0 && (
                <span className={s.miss}>
                  {" "}
                  · paths for {nFail} run{nFail === 1 ? "" : "s"} did not load
                </span>
              )}
            </b>
          </div>
        </div>
        <div className={cx(s.fldAct, queued.length > 0 && s.hasQ)}>
          {say}
          {queued.length > 0 && (
            <QueueSlot
              queued={queued}
              where="field"
              onRemove={onRemove}
              clear={clear}
              hadFocus={hadFocus}
            />
          )}
        </div>
      </div>
    </section>
  );
}
