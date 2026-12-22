import s from "./OpenButton.module.css";

/** A model's name, which opens and closes its row. */
export function OpenButton({
  name,
  open,
  onToggle,
}: {
  name: string;
  open: boolean;
  onToggle: () => void;
}) {
  return (
    <button type="button" className={s.name} aria-expanded={open} onClick={onToggle}>
      <svg viewBox="0 0 10 10" aria-hidden="true">
        <path d="M3 1l4 4-4 4" />
      </svg>
      <span>{name}</span>
    </button>
  );
}
