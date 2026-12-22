import type { BenchmarkView } from "./benchmark";
import s from "./ViewSwitch.module.css";

interface Props {
  view: BenchmarkView;
  nCurrent: number;
  nArchive: number;
  onChange: (view: BenchmarkView) => void;
  /** What the two sets are, for the group's name: "runs" or "scored runs". */
  label?: string;
}

/** The two-way "Current" / "Archive" switch, each side with its count. Rendered only while an archive exists. */
export function ViewSwitch({ view, nCurrent, nArchive, onChange, label = "runs" }: Props) {
  const side = (id: BenchmarkView, text: string, n: number) => (
    <button
      type="button"
      className="btn small"
      aria-pressed={view === id}
      data-view={id}
      onClick={() => view !== id && onChange(id)}
    >
      {text}
      <span className={s.n}>{n}</span>
    </button>
  );
  return (
    <div className={s.switch} role="group" aria-label={`Which ${label} to show`}>
      {side("current", "Current", nCurrent)}
      {side("archive", "Archive", nArchive)}
    </div>
  );
}
