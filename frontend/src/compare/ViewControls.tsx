import { modeLabel } from "../lib/format";
import { Switch } from "./Switch";
import type { Edition } from "./types";
import { classesOf, modesOf, settingsOf, STARTS, type View } from "./view";
import s from "./ViewControls.module.css";

interface MenuProps {
  label: string;
  options: readonly { value: string; label: string }[];
  value: string;
  onChange: (value: string) => void;
}

function Menu({ label, options, value, onChange }: MenuProps) {
  return (
    <label className={s.menu}>
      {label}
      <select className="select" value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

interface Props {
  editions: readonly Edition[];
  edition: Edition;
  view: View;
  onChange: (patch: Partial<View>) => void;
}

/** The page's heading, with everything that chooses which table is shown. */
export function ViewControls({ editions, edition, view, onChange }: Props) {
  const settings = settingsOf(edition);
  const classes = classesOf(edition);
  return (
    <header className={s.head}>
      <h1>Compare</h1>
      <Switch
        label="Mode"
        options={modesOf(edition).map((m) => ({ value: m, label: modeLabel(m) }))}
        value={view.mode}
        onChange={(mode) => onChange({ mode })}
      />
      <Switch
        label="Starting design"
        options={STARTS.map((v) => ({ value: v, label: v === "blank" ? "Blank" : "Starter" }))}
        value={view.start}
        onChange={(start) => onChange({ start })}
      />
      {classes.length > 0 && (
        <Switch
          label="Class"
          options={classes.map((c) => ({ value: c.id, label: c.label }))}
          value={view.classId}
          onChange={(classId) => onChange({ classId })}
        />
      )}
      <Menu
        label="Benchmark"
        options={editions.map((e) => ({ value: e.id, label: e.label }))}
        value={edition.id}
        onChange={(id) => onChange({ edition: id })}
      />
      {settings.length > 1 && (
        <Menu
          label="Settings"
          options={settings.map((v) => ({ value: v, label: v || "Default" }))}
          value={view.settings}
          onChange={(v) => onChange({ settings: v })}
        />
      )}
    </header>
  );
}
