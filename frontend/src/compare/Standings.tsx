import type { Ref } from "react";
import { moreText, type Standing } from "./field";
import { metres } from "./table";
import s from "./Standings.module.css";

interface Props {
  ref: Ref<HTMLDivElement>;
  /** The class on show. */
  title: string;
  shown: readonly Standing[];
  more: number;
  marked: string | null;
  kept: string | null;
  /** Holds a model marked, or lets the held one go. */
  onKeep: (setup: string | null) => void;
  /** Takes the reader to the table, which has every model. */
  onMore: () => void;
}

/** The class's models, best first, in the corner of the field that the tracks leave free. */
export function Standings({ ref, title, shown, more, marked, kept, onKeep, onMore }: Props) {
  return (
    <div ref={ref} className={s.standings}>
      <h2>{title}</h2>
      <ol>
        {shown.map((m) => (
          <li key={m.setup}>
            <button
              type="button"
              data-mg={m.setup}
              data-on={m.setup === marked ? "" : undefined}
              aria-pressed={m.setup === kept}
              title={m.name}
              onClick={() => onKeep(m.setup === kept ? null : m.setup)}
            >
              <span>{m.name}</span>
              {m.score === null ? <em>no valid design</em> : <b>{metres(m.score)} m</b>}
            </button>
          </li>
        ))}
      </ol>
      {more > 0 && (
        <button type="button" className={s.more} onClick={onMore}>
          {moreText(more)}
        </button>
      )}
    </div>
  );
}
