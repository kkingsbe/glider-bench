import { PassIcon, FailIcon } from "./icons";
import { cx } from "./classes";
import { hudFor, type HudClass, type HudInput } from "./hudRows";
import { usePlateFrame, type PlateStore } from "./plateStore";
import s from "./Hud.module.css";

const cellClass = (cls: HudClass | undefined): string | undefined =>
  cls === "note" ? s.note : cls || undefined;

interface Props {
  store: PlateStore;
  input: Omit<HudInput, "frameIdx">;
  compact: boolean;
}

/** The numbers over the 3D view. In the Replay view they follow the frame on screen, so this is the one component that renders every frame while a flight plays. */
export function Hud({ store, input, compact }: Props) {
  const frameIdx = usePlateFrame(store);
  const { rows, tail } = hudFor({ ...input, frameIdx });
  return (
    <div className={cx("rd-hud", s.hud)} aria-live="off" data-compact={compact ? "1" : ""}>
      <dl>
        {rows.map((r) => (
          <div key={r.k} className={cx(s.hudRow, r.core && s.core)}>
            <dt>{r.k}</dt>
            <dd className={cellClass(r.cls)}>
              {r.icon === "pass" ? <PassIcon /> : r.icon === "fail" ? <FailIcon /> : null}
              {r.v}
            </dd>
          </div>
        ))}
      </dl>
      {tail && <div className={s.hudErr}>{tail}</div>}
    </div>
  );
}
