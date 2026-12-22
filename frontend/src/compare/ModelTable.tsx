import { fmtMetres } from "../lib/format";
import { ciText, costText, pct } from "./format";
import { modelLabel } from "./labels";
import { ModelTag } from "./parts";
import { unfinishedNote } from "./select";
import type { Group } from "./types";
import s from "./ModelTable.module.css";
import { panelTitle } from "./panels";

/** Exact numbers for a condition group: one row per model group. */
export function ModelTable({ group }: { group: Group }) {
  const notes = group.models
    .map((m) => ({ m, note: unfinishedNote(m.n_unfinished) }))
    .filter((x) => x.note !== null);
  return (
    <div className={s.wrap}>
      <table className={s.table}>
        <caption className={s.cap}>Exact numbers, {panelTitle(group)}</caption>
        <thead>
          <tr>
            <th scope="col">Model</th>
            <th scope="col" className={s.n}>
              Runs
            </th>
            <th scope="col" className={s.n}>
              Mean m
            </th>
            <th scope="col" className={s.n}>
              95% CI m
            </th>
            <th scope="col" className={s.n} title="Mean over the landings that did not break">
              Intact m
            </th>
            <th
              scope="col"
              className={s.n}
              title="Share of runs that submitted a design themselves"
            >
              Submit
            </th>
            <th scope="col" className={s.n} title="Share of runs with a valid design">
              Valid
            </th>
            <th scope="col" className={s.n}>
              Cost / run
            </th>
          </tr>
        </thead>
        <tbody>
          {group.models.map((m) => {
            const cost = costText(m);
            const ci = ciText(m);
            return (
              <tr
                key={m.id}
                data-mg={m.id}
                tabIndex={0}
                aria-label={`${modelLabel(m).full}: mean ${fmtMetres(m.score.mean, 1)} m over ${m.score.n} runs`}
              >
                <th scope="row" className={s.model}>
                  <ModelTag model={m} />
                </th>
                <td className={s.n}>
                  {m.score.n}
                  {m.n_unfinished > 0 && (
                    <span className={s.plus} title={unfinishedNote(m.n_unfinished) ?? ""}>
                      {" "}
                      +{m.n_unfinished}
                    </span>
                  )}
                </td>
                <td className={`${s.n} ${s.strong}`}>{fmtMetres(m.score.mean, 1)}</td>
                <td className={`${s.n} ${m.score.ci95_low == null ? s.dim : ""}`}>{ci}</td>
                <td className={s.n}>{fmtMetres(m.mean_intact_m, 1)}</td>
                <td className={s.n}>{pct(m.submit_rate)}</td>
                <td className={s.n}>{pct(m.valid_rate)}</td>
                <td className={s.n} title={cost.note ?? undefined}>
                  {cost.text}
                  {cost.note && <span className={s.dim}> ({cost.note})</span>}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {notes.length > 0 && (
        <ul className={s.notes}>
          {notes.map(({ m, note }) => (
            <li key={m.id} data-mg={m.id}>
              <span className={s.noteTag}>{modelLabel(m).full}:</span> {note}, so{" "}
              {m.n_unfinished === 1 ? "it is" : "they are"} not in these numbers.
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
