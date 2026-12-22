import { useMemo, useRef } from "react";
import { useBox } from "../lib/useBox";
import { PlotSvg } from "../lib/PlotSvg";
import { firstPlot, FIRST_H, REF_M, SCORE_NOTE } from "./signature";
import { plotStyles } from "./styles";
import s from "./Panels.module.css";

/** No runs yet: what a run is, and the empty 0-50 m plate its flights will fill. */
export function FirstPanel({ onNewRun }: { onNewRun: () => void }) {
  const plateRef = useRef<HTMLDivElement>(null);
  const { w } = useBox(plateRef, false);
  const options = useMemo(() => (w > 0 ? firstPlot(w, plotStyles) : null), [w]);
  return (
    <div className={`${s.compact} ${s.first}`}>
      <div className={s.firstText}>
        <h2>No runs yet</h2>
        <p className="dim">
          A run gives a model a flight budget to design and test a glider turn by turn, then scores
          it on 20 held-out wind seeds.
        </p>
        <button className="btn primary" type="button" onClick={onNewRun}>
          New run
        </button>
      </div>
      <div className={s.firstFig}>
        <div className={s.firstPlate}>
          <span className={s.firstRef}>classic_balsa {REF_M.toFixed(2)} m</span>
          <div ref={plateRef} className={s.firstSig} style={{ height: FIRST_H }}>
            <PlotSvg options={options} />
          </div>
        </div>
        <p className={s.firstCap}>{SCORE_NOTE}</p>
      </div>
    </div>
  );
}
