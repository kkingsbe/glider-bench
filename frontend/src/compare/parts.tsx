import { catVar } from "./palette";
import { modelLabel } from "./labels";
import { Fragment } from "react";
import type { ModelGroup } from "./types";
import s from "./parts.module.css";

export function Swatch({ color }: { color: number }) {
  return <span className={s.swatch} style={{ background: catVar(color) }} aria-hidden="true" />;
}

/** Swatch, model name and (when the settings differ from default) the variant. */
export function ModelTag({ model, count }: { model: ModelGroup; count?: number }) {
  const label = modelLabel(model);
  return (
    <span className={s.tag} title={label.full}>
      <Swatch color={model.color_index} />
      <span className={s.stack}>
        <span className={s.line}>
          <span className={s.name}>{label.name}</span>
          {count !== undefined && <span className={s.count}>n={count}</span>}
        </span>
        {label.variant && <span className={s.variant}>{label.variant}</span>}
      </span>
    </span>
  );
}

/** A run id that wraps after underscores instead of mid-word. */
export function RunId({ id }: { id: string }) {
  return (
    <>
      {id.split(/(?<=_)/).map((part, i) => (
        <Fragment key={i}>
          {i > 0 && <wbr />}
          {part}
        </Fragment>
      ))}
    </>
  );
}
