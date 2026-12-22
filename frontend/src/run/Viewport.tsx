import { useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import type { Api } from "../lib/api";
import { useBox } from "../lib/useBox";
import { cx } from "./classes";
import { Tablist, type TabItem } from "./common";
import { FlightStrip } from "./FlightStrip";
import { Hud } from "./Hud";
import { hudCompact } from "./hudRows";
import {
  CollapseIcon,
  ExpandIcon,
  PartsIcon,
  ResetIcon,
  RotateIcon,
  WindIcon,
  XrayIcon,
} from "./icons";
import { PartsList } from "./PartsList";
import { partsRows } from "./partsRows";
import { PlateHost } from "./PlateHost";
import { PlayBar } from "./PlayBar";
import { usePlateError, usePlateSnap, type PlateStore } from "./plateStore";
import type { PlateFeed } from "./useRunData";
import type { Design, Flight, PlateView, Reference } from "./types";
import type { CameraName, Plate } from "../plate/types";
import s from "./Viewport.module.css";

const VIEWS: TabItem<PlateView>[] = [
  { id: "model", label: "Model" },
  { id: "replay", label: "Replay" },
  { id: "exposure", label: "Long exposure" },
];

const CAMERAS: [CameraName, string][] = [
  ["chase", "Chase"],
  ["orbit", "Orbit"],
  ["side", "Side"],
  ["top", "Top"],
];

/** A tool button: its name stays in aria-label and title when the column is too narrow for the word. `pressed` makes it a toggle with its square mark. */
function Tool({
  cls,
  text,
  icon,
  pressed,
  k,
  onClick,
}: {
  cls: string;
  text: string;
  icon: ReactNode;
  pressed?: boolean;
  k?: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={cx("btn small", s.tool, cls)}
      aria-label={text}
      title={text}
      data-k={k}
      aria-pressed={pressed}
      onClick={onClick}
    >
      {icon}
      <span className={s.lbl}>
        {pressed !== undefined && <span className={s.mark} aria-hidden="true" />}
        {text}
      </span>
    </button>
  );
}

interface Props {
  api: Api;
  runId: string;
  store: PlateStore;
  view: PlateView;
  onView: (id: PlateView) => void;
  flights: readonly Flight[];
  design: Design;
  reference: Reference | null;
  feed: PlateFeed | null;
  failed: boolean;
  expanded: boolean;
  onToggleExpand: () => void;
  onSelectFlight: (index: number) => void;
  onPlateReady: (plate: Plate) => void;
  onPlateFail: () => void;
}

/** The 3D view with its bar (Model / Replay / Long exposure and the tools), HUD, notes, play bar and the strip of test flights. */
export function Viewport(p: Props) {
  const { store, view, flights, design } = p;
  const st = usePlateSnap(store);
  const flightFailed = usePlateError(store);
  const plate = store.plate;
  const stage = useRef<HTMLDivElement>(null);
  const box = useBox(stage);
  const compact = hudCompact(box.w, box.h);
  const parts = useMemo(() => partsRows(design), [design]);
  // Open on a normal stage, closed on a small one. A choice made by hand holds until the stage goes from one to the other.
  const [chosen, setChosen] = useState<{ compact: boolean; open: boolean } | null>(null);
  const partsOpen = chosen && chosen.compact === compact ? chosen.open : !compact;

  let note = "";
  if (p.failed) note = "The 3D view failed to start.";
  else if (view !== "model" && !flights.length)
    note = "No test flights yet. Replay and Long exposure fill in as the run flies them.";
  else if (view === "model" && !(design && design.exists && design.mesh))
    note =
      design && design.exists
        ? "design.yaml does not describe a glider yet."
        : "No design.yaml yet.";
  else if (plate && st.loading) note = "Loading flight…";
  else if (flightFailed) note = "Could not load that flight.";

  // space toggles playback while the viewport has focus
  const onStageKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (
      e.key === " " &&
      plate &&
      view !== "model" &&
      (e.target as HTMLElement).tagName === "CANVAS"
    ) {
      e.preventDefault();
      plate.toggle();
    }
  };

  const reset = (
    <Tool
      cls={s.reset ?? ""}
      text="Reset view"
      icon={<ResetIcon />}
      onClick={() => plate?.resetView()}
    />
  );

  return (
    <div className={cx("rd-view", s.view)}>
      <div className={s.vbar} data-view={view}>
        <Tablist
          className={cx("tabs", "rd-vtabs")}
          items={VIEWS}
          selected={view}
          onSelect={p.onView}
          label="Viewport mode"
          idPrefix="rd-tab-v"
          panelId={() => "rd-stage"}
        />
        <div className={s.vtools}>
          <div className={s.vctl} data-view={view}>
            {view === "model" ? (
              <>
                <Tool
                  cls={s.rotate ?? ""}
                  text="Auto-rotate"
                  icon={<RotateIcon />}
                  k="autorotate"
                  pressed={st.autoRotate}
                  onClick={() => plate?.setAutoRotate(!plate.getState().autoRotate)}
                />
                <Tool
                  cls={s.xray ?? ""}
                  text="X-ray"
                  icon={<XrayIcon />}
                  k="xray"
                  pressed={st.xray}
                  onClick={() => plate?.setXray(!plate.getState().xray)}
                />
                {parts && (
                  <Tool
                    cls={s.partsTool ?? ""}
                    text="Parts"
                    icon={<PartsIcon />}
                    k="parts"
                    pressed={partsOpen}
                    onClick={() => setChosen({ compact, open: !partsOpen })}
                  />
                )}
                {reset}
              </>
            ) : view === "replay" ? (
              <>
                <div className={s.seg} role="group" aria-label="Camera">
                  {CAMERAS.map(([id, text]) => (
                    <button
                      key={id}
                      type="button"
                      className="btn small"
                      data-k={`cam:${id}`}
                      aria-pressed={st.camera === id}
                      onClick={() => plate?.setCamera(id)}
                    >
                      {text}
                    </button>
                  ))}
                </div>
                <Tool
                  cls={s.wind ?? ""}
                  text="Wind"
                  icon={<WindIcon />}
                  k="wind"
                  pressed={st.wind}
                  onClick={() => plate?.setWind(!plate.getState().wind)}
                />
                {reset}
              </>
            ) : (
              reset
            )}
          </div>
          <button
            type="button"
            id="rd-expand"
            className={cx("btn small quiet", s.tool, s.expand)}
            aria-pressed={p.expanded}
            aria-label={p.expanded ? "Restore" : "Expand"}
            title={
              p.expanded
                ? "Show the trace and charts again (F or Esc)"
                : "Give the whole page to the 3D view (F)"
            }
            onClick={p.onToggleExpand}
          >
            {p.expanded ? <CollapseIcon /> : <ExpandIcon />}
            <span className={s.lbl}>{p.expanded ? "Restore" : "Expand"}</span>
          </button>
        </div>
      </div>
      <div
        className={s.stage}
        id="rd-stage"
        role="tabpanel"
        aria-labelledby={`rd-tab-v-${view}`}
        ref={stage}
        onKeyDown={onStageKey}
      >
        <PlateHost
          api={p.api}
          runId={p.runId}
          store={store}
          design={design}
          feed={p.feed}
          onReady={p.onPlateReady}
          onFail={p.onPlateFail}
        />
        <div className={s.over} data-compact={compact ? "1" : ""}>
          <Hud
            store={store}
            compact={compact}
            input={{
              view,
              flights,
              design,
              reference: p.reference,
              replay: st.replay,
              flightIndex: st.flightIndex,
            }}
          />
          {view === "model" && parts && partsOpen && <PartsList plate={plate} parts={parts} />}
        </div>
        <div className={s.stageNote} hidden={!note}>
          {note}
        </div>
      </div>
      <PlayBar store={store} view={view} />
      <FlightStrip flights={flights} selected={st.flightIndex} onSelect={p.onSelectFlight} />
    </div>
  );
}
