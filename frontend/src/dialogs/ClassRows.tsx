import { classLabel, classRank, type ClassInfo } from "../lib/classes";
import { modeLabel } from "../lib/format";
import { classHint } from "./newRunLogic";
import {
  DEFAULT_ROW,
  MODES,
  STARTS,
  toggleClass,
  toggleMode,
  toggleStart,
  type GridRow,
} from "./runGrid";
import sheet from "./Sheet.module.css";
import n from "./NewRun.module.css";

interface Props {
  /** The classes of the chosen design format; null until the server has listed them. */
  offered: readonly ClassInfo[] | null;
  rows: readonly GridRow[];
  /** Offer sample-efficient mode too (Run again of such a run). */
  sampleEff: boolean;
  /** The new rows, and the class that was ticked or changed. */
  onChange: (rows: GridRow[], id: string) => void;
}

interface ToggleProps {
  /** What the row's toggles set, for assistive technology: "Foamie, Mode". */
  name: string;
  classText: string;
  values: readonly string[];
  on: readonly string[];
  label: (value: string) => string;
  enabled: boolean;
  /** Said on the only value that is on, which can't be switched off. */
  lastTip: string;
  onToggle: (value: string) => void;
}

function Toggles(p: ToggleProps) {
  return (
    <div
      className={`${sheet.seg} ${n.toggles}`}
      role="group"
      aria-label={`${p.classText}, ${p.name}`}
    >
      {p.values.map((v) => {
        const on = p.on.includes(v);
        return (
          <label
            key={v}
            title={
              p.enabled && on && p.on.length === 1
                ? p.lastTip
                : v === "sample_efficient"
                  ? modeLabel(v)
                  : undefined
            }
          >
            <input
              type="checkbox"
              value={v}
              aria-label={`${p.classText}, ${p.label(v)}`}
              checked={on}
              disabled={!p.enabled}
              onChange={() => p.onToggle(v)}
            />
            {p.label(v)}
          </label>
        );
      })}
    </div>
  );
}

/** One row per class: its tick box, its modes, its starting designs and how many combinations they make. */
export function ClassRows({ offered, rows, sampleEff, onChange }: Props) {
  const modes = MODES.filter((m) => m !== "sample_efficient" || sampleEff);
  const classes: readonly Pick<ClassInfo, "id" | "label" | "intent" | "rules">[] =
    offered ??
    rows
      .map((r) => r.construction_class)
      .sort((a, b) => classRank(a) - classRank(b))
      .map((id) => ({ id, label: classLabel(id), intent: "", rules: null }));
  return (
    <div className={n.classRows} id="nr-grid" role="group" aria-label="Classes to queue">
      <div className={n.cHead} aria-hidden="true">
        <span>Class</span>
        <span>Mode</span>
        <span>Starting design</span>
        <span title="Per model and repeat">Runs</span>
      </div>
      {classes.map((c) => {
        const row = rows.find((r) => r.construction_class === c.id);
        const shown = row ?? DEFAULT_ROW;
        const only = !!row && rows.length === 1;
        return (
          <div className={`${n.cRow} ${row ? "" : n.cOff}`} key={c.id} data-class={c.id}>
            <label
              className={`check ${sheet.check} ${n.cName}`}
              title={[classHint(c), only ? "At least one class is needed." : ""]
                .filter(Boolean)
                .join("\n")}
            >
              <input
                type="checkbox"
                value={c.id}
                checked={!!row}
                onChange={() => onChange(toggleClass(rows, c.id), c.id)}
              />
              {c.label}
            </label>
            <Toggles
              name="Mode"
              classText={c.label}
              values={modes}
              on={shown.modes}
              label={(m) => (m === "sample_efficient" ? "Sample-eff." : modeLabel(m))}
              enabled={!!row}
              lastTip="At least one mode is needed."
              onToggle={(m) => onChange(toggleMode(rows, c.id, m), c.id)}
            />
            <Toggles
              name="Starting design"
              classText={c.label}
              values={STARTS}
              on={shown.starts}
              label={(v) => (v === "blank" ? "Blank" : "Starter")}
              enabled={!!row}
              lastTip="At least one starting design is needed."
              onToggle={(v) => onChange(toggleStart(rows, c.id, v), c.id)}
            />
            <span className={`mono ${n.cRuns}`} title="Per model and repeat">
              {row ? row.modes.length * row.starts.length : "—"}
            </span>
          </div>
        );
      })}
    </div>
  );
}
