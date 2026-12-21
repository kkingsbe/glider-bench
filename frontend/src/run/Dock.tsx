import { useEffect, useRef } from "react";
import {
  createProgression,
  createTelemetry,
  type Progression,
  type Telemetry,
} from "../legacy/charts.js";
import { cx } from "./classes";
import { CopyButton, Tablist } from "./common";
import { usePlateFrame, usePlateSnap, type PlateStore } from "./plateStore";
import { Scorecard } from "./Scorecard";
import { DOCK_TABS, type DockTab } from "./scorecardLogic";
import type { RunData } from "./useRunData";
import s from "./Dock.module.css";

interface Props {
  data: RunData;
  store: PlateStore;
  tab: DockTab;
  onTab: (tab: DockTab) => void;
  onSelectFlight: (index: number) => void;
}

/** Landing distance of every test flight, drawn by the legacy chart code (rebuilt in Observable Plot in pass B). */
function ProgressionPanel({
  data,
  active,
  selected,
  onSelect,
}: {
  data: RunData;
  active: boolean;
  selected: number | null;
  onSelect: (i: number) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<Progression | null>(null);
  const pick = useRef(onSelect);
  useEffect(() => {
    pick.current = onSelect;
  });
  useEffect(() => {
    if (!host.current) return;
    const c = createProgression(host.current, { onSelect: (i) => pick.current(i) });
    chart.current = c;
    return () => {
      c.dispose();
      chart.current = null;
    };
  }, []);
  const reference = data.paths && data.paths.reference ? data.paths.reference : null;
  const score =
    data.scorecard && data.scorecard.valid ? (data.scorecard.primary_score_m ?? null) : null;
  const refScore = reference ? (reference.primary_score_m ?? null) : null;
  const refName = reference ? (reference.name ?? "") : "";
  useEffect(() => {
    chart.current?.update({
      flights: data.flights,
      score,
      reference: refScore,
      referenceName: refName,
      selected,
      budget: data.meta.flight_budget,
    });
  }, [data.flights, score, refScore, refName, selected, data.meta.flight_budget]);
  useEffect(() => {
    if (active) chart.current?.resize();
  }, [active]);
  return (
    <div
      className={cx(s.panel, s.panelProgression)}
      id="rd-p-progression"
      role="tabpanel"
      aria-labelledby="rd-tab-d-progression"
      hidden={!active}
      ref={host}
    />
  );
}

/** The four telemetry plots, synced to the replay's frame; drawn by the legacy chart code. */
function TelemetryPanel({ store, active }: { store: PlateStore; active: boolean }) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<Telemetry | null>(null);
  const st = usePlateSnap(store);
  const frame = usePlateFrame(store);
  useEffect(() => {
    if (!host.current) return;
    const c = createTelemetry(host.current, { onSeek: (i) => store.plate?.seek(i) });
    chart.current = c;
    return () => {
      c.dispose();
      chart.current = null;
    };
  }, [store]);
  const frames = st.replay ? st.replay.frames : null;
  useEffect(() => {
    if (frames) chart.current?.setFrames(frames);
  }, [frames]);
  useEffect(() => {
    chart.current?.setCursor(frame);
  }, [frame, frames]);
  useEffect(() => {
    if (active) chart.current?.resize();
  }, [active]);
  return (
    <div
      className={cx(s.panel, s.panelTelemetry)}
      id="rd-p-telemetry"
      role="tabpanel"
      aria-labelledby="rd-tab-d-telemetry"
      tabIndex={0}
      hidden={!active}
      ref={host}
    />
  );
}

function YamlPanel({ text }: { text: string }) {
  const shown = text || "No design.yaml has been written yet.";
  return (
    <>
      <div className={s.yamlBar}>
        <span className="dim">design.yaml as the agent last wrote it</span>
        <CopyButton getText={() => shown} label="Copy" />
      </div>
      <pre className={cx(s.yaml, !text && s.yamlEmpty)} tabIndex={0} aria-label="design.yaml">
        {shown}
      </pre>
    </>
  );
}

/** The charts and the scorecard under the 3D view, one tab at a time. */
export function Dock({ data, store, tab, onTab, onSelectFlight }: Props) {
  const st = usePlateSnap(store);
  // If the four tabs ever outgrow the bar they scroll; the chosen one is kept in view.
  useEffect(() => {
    const b = document.getElementById(`rd-tab-d-${tab}`);
    const host = b?.parentElement;
    if (!b || !host || host.scrollWidth <= host.clientWidth + 1) return;
    const hb = host.getBoundingClientRect();
    const bb = b.getBoundingClientRect();
    if (bb.left < hb.left) host.scrollLeft += bb.left - hb.left;
    else if (bb.right > hb.right) host.scrollLeft += bb.right - hb.right;
  }, [tab]);
  const reference = data.paths && data.paths.reference ? data.paths.reference : null;
  return (
    <>
      <div className={s.dockBar}>
        <Tablist
          className="tabs rd-dtabs"
          items={DOCK_TABS}
          selected={tab}
          onSelect={onTab}
          label="Dock"
          idPrefix="rd-tab-d"
          panelId={(id) => `rd-p-${id}`}
        />
      </div>
      <ProgressionPanel
        data={data}
        active={tab === "progression"}
        selected={st.flightIndex}
        onSelect={onSelectFlight}
      />
      <TelemetryPanel store={store} active={tab === "telemetry"} />
      <div
        className={cx(s.panel, s.scroll, s.panelScorecard)}
        id="rd-p-scorecard"
        role="tabpanel"
        aria-labelledby="rd-tab-d-scorecard"
        hidden={tab !== "scorecard"}
      >
        <Scorecard
          scorecard={data.scorecard}
          evalReplays={data.evalReplays}
          reference={reference}
          status={data.meta.status}
        />
      </div>
      <div
        className={cx(s.panel, s.scroll)}
        id="rd-p-yaml"
        role="tabpanel"
        aria-labelledby="rd-tab-d-yaml"
        hidden={tab !== "yaml"}
      >
        <YamlPanel text={data.design.yaml_text || ""} />
      </div>
    </>
  );
}
