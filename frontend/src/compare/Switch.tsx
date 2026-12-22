import s from "./Switch.module.css";

interface Props<T extends string> {
  label: string;
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  small?: boolean;
}

/** Buttons side by side, one of them pressed. */
export function Switch<T extends string>({ label, options, value, onChange, small }: Props<T>) {
  return (
    <div className={s.switch} role="group" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          className={small ? "btn small" : "btn"}
          aria-pressed={o.value === value}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
