import { modeLabel } from "../lib/format";
import type { Edition } from "./types";
import { modesOf, settingsOf, STARTS, type View } from "./view";
import s from "./ViewControls.module.css";

interface SwitchProps<T extends string> {
  label: string;
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}

function Switch<T extends string>({ label, options, value, onChange }: SwitchProps<T>) {
  return (
    <div className={s.switch} role="group" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          className="btn"
          aria-pressed={o.value === value}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function Menu({ label, options, value, onChange }: SwitchProps<string>) {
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
