import { fmtMetres } from "../lib/format";
import { modelLabel } from "./labels";
import { panelTitle } from "./panels";
import { MEASURES } from "./measures";
import { runHref } from "./runs";
import type { Group } from "./types";
import s from "./Numbers.module.css";

/** Table view for the improvement chart: the model-group mean at each checkpoint. */
export function ImprovementNumbers({ groups }: { groups: Group[] }) {
  const its = groups.filter((g) => g.iterative && g.models.some((m) => m.efficiency_mean));
  if (!its.length) return null;
  return (
    <details className={s.details}>
      <summary>Numbers behind this chart</summary>
      {its.map((g) => (
        <table key={g.key} className={s.table}>
          <caption>{panelTitle(g)}: mean held-out score (m) after N test flights</caption>
          <thead>
            <tr>
              <th scope="col">Model group</th>
              {g.checkpoints.map((c) => (
                <th scope="col" key={c} className={s.n}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {g.models
              .filter((m) => m.efficiency_mean)
              .map((m) => (
                <tr key={m.id} data-mg={m.id}>
                  <th scope="row">{modelLabel(m).full}</th>
                  {g.checkpoints.map((c) => {
                    const p = m.efficiency_mean?.find((x) => x.flights === c);
                    return (
                      <td key={c} className={s.n} title={p ? `${p.n} runs` : undefined}>
                        {p ? fmtMetres(p.score_m, 1) : "—"}
                      </td>
                    );
                  })}
                </tr>
              ))}
          </tbody>
        </table>
      ))}
    </details>
  );
}

/** Table view for the cost chart: every run's score beside all four cost measures. */
export function CostNumbers({ groups }: { groups: Group[] }) {
  return (
    <details className={s.details}>
      <summary>Numbers behind this chart</summary>
      {groups.map((g) => {
        const models = new Map(g.models.map((m) => [m.id, m]));
        return (
          <table key={g.key} className={s.table}>
            <caption>{panelTitle(g)}: every run</caption>
            <thead>
              <tr>
                <th scope="col">Run</th>
                <th scope="col">Model group</th>
                <th scope="col" className={s.n}>
                  Score m
                </th>
                {MEASURES.map((m) => (
                  <th scope="col" key={m.key} className={s.n}>
                    {m.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {g.runs.map((r) => {
                const m = models.get(r.model_group);
                return (
                  <tr key={r.run_id} data-run={r.run_id} data-mg={r.model_group}>
                    <th scope="row">
                      <a href={runHref(r.run_id)}>{r.run_id}</a>
                    </th>
                    <td>{m ? modelLabel(m).full : ""}</td>
                    <td className={s.n}>{fmtMetres(r.score_m, 1)}</td>
                    {MEASURES.map((d) => {
                      const v = d.run(r);
                      return (
                        <td key={d.key} className={s.n}>
                          {v == null ? "—" : d.format(v)}
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        );
      })}
    </details>
  );
}
