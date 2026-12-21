import type { CSSProperties } from "react";
import { cx, sr } from "./classes";
import { PauseIcon, PlayIcon, RestartIcon } from "./icons";
import { usePlateFrame, usePlateSnap, type PlateStore } from "./plateStore";
import s from "./PlayBar.module.css";

/** Play, restart, speed and the timeline of the flight on the 3D view. Shown in the Replay and Long exposure views once a flight is loaded. */
export function PlayBar({ store, view }: { store: PlateStore; view: string }) {
  const st = usePlateSnap(store);
  const frame = usePlateFrame(store);
  const rep = st.replay;
  const last = rep && rep.frames.length ? rep.frames[rep.frames.length - 1] : undefined;
  const cur =
    rep && last ? rep.frames[Math.min(Math.max(0, frame), rep.frames.length - 1)] : undefined;
  const max = Math.max(0, (st.frameCount || 1) - 1);
  const value = Math.min(frame, max);
  // the played part of the track follows the value (drawn by the wrapper, see .scrubw)
  const p = Math.min(1, Math.max(0, value / (max || 1)));
  // the same two numbers as the readout beside it, in words: "2.94 of 5.02 seconds"
  const valueText = cur && last ? `${cur.t.toFixed(2)} of ${last.t.toFixed(2)} seconds` : undefined;
  const plate = store.plate;
  return (
    <div className={cx("rd-play", s.play)} hidden={view === "model" || !(st.frameCount > 0)}>
      <button
        type="button"
        className={cx("btn quiet", s.ico)}
        aria-label={st.playing ? "Pause" : "Play"}
        title={st.playing ? "Pause (space)" : "Play (space)"}
        onClick={() => plate?.toggle()}
      >
        {st.playing ? <PauseIcon /> : <PlayIcon />}
      </button>
      <button
        type="button"
        className={cx("btn quiet", s.ico)}
        aria-label="Restart flight"
        title="Restart"
        onClick={() => plate?.restart()}
      >
        <RestartIcon />
      </button>
      <label className={s.speed}>
        <span className={sr}>Playback speed</span>
        <select
          className="select"
          aria-label="Playback speed"
          defaultValue="1"
          onChange={(e) => plate?.setSpeed(e.target.value)}
        >
          <option value="0.25">0.25×</option>
          <option value="0.5">0.5×</option>
          <option value="1">1×</option>
          <option value="2">2×</option>
        </select>
      </label>
      <span className={s.scrubw} style={{ "--p": String(p) } as CSSProperties}>
        <input
          type="range"
          className={s.scrub}
          min={0}
          max={max}
          step={1}
          value={value}
          aria-label="Flight timeline"
          aria-valuetext={valueText}
          onChange={(e) => plate?.seek(Number(e.target.value))}
        />
      </span>
      <span className={cx(s.time, "num")}>
        {cur && last ? `${cur.t.toFixed(2)} / ${last.t.toFixed(2)} s` : ""}
      </span>
    </div>
  );
}
