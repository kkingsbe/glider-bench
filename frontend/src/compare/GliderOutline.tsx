import { figure, isDrawn } from "./outline";
import type { Glider } from "./types";
import s from "./GliderOutline.module.css";

/** A glider from above at `px` per metre, or the sentence that says why there is none. Empty until it arrives. */
export function GliderOutline({ glider, px }: { glider: Glider | undefined; px: number }) {
  if (!isDrawn(glider)) {
    return <div className={s.fig}>{glider && <p className={s.missing}>{glider.missing}</p>}</div>;
  }
  const { width, height, paths } = figure(glider, px);
  const span = `${glider.span_m.toFixed(2)} m span`;
  return (
    <figure className={s.fig}>
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`Glider from above, ${span}, ${glider.length_m.toFixed(2)} m long`}
      >
        {paths.map((p, i) => (
          <path key={i} className={p.kind === "member" ? undefined : s.skin} d={p.d} />
        ))}
      </svg>
      <figcaption>{span}</figcaption>
    </figure>
  );
}
