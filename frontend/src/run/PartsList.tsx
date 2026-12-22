import { useEffect, useState } from "react";
import type { Plate } from "../plate/types";
import type { PartsRows } from "./partsRows";
import s from "./PartsList.module.css";

/** What the glider is made of, over the 3D view. Pointing at a row, or reaching it with Tab, picks its parts out in 3D. */
export function PartsList({ plate, parts }: { plate: Plate | null; parts: PartsRows }) {
  const [pointed, setPointed] = useState<string | null>(null);
  const [focused, setFocused] = useState<string | null>(null);
  const picked = parts.lines.find((l) => l.id === (pointed ?? focused));

  useEffect(() => {
    if (!picked) return;
    plate?.highlight(picked.components);
    return () => plate?.highlight(null);
  }, [plate, picked]);

  return (
    <section className={s.parts} id="rd-parts" aria-label="Parts and masses">
      <ul>
        {parts.lines.map((l) => (
          <li
            key={l.id}
            tabIndex={0}
            data-picked={l.id === picked?.id ? "1" : undefined}
            onPointerEnter={() => setPointed(l.id)}
            onPointerLeave={() => setPointed(null)}
            // a click focuses the row too, but should not keep it picked after the pointer has left
            onFocus={(e) => e.currentTarget.matches(":focus-visible") && setFocused(l.id)}
            onBlur={() => setFocused(null)}
          >
            <span
              className={s.swatch}
              style={{ background: `var(${l.swatch.color})`, opacity: l.swatch.opacity }}
              aria-hidden="true"
            />
            <span className={s.what}>
              <span className={s.label}>{l.label}</span>
              <span className={s.detail}>{l.detail}</span>
            </span>
            <span className={s.mass}>{l.mass}</span>
          </li>
        ))}
      </ul>
      <div className={s.total}>
        <span>Total</span>
        <span className={s.mass}>{parts.total}</span>
      </div>
    </section>
  );
}
