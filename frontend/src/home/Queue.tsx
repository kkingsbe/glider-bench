import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { modeLabel, modelName, startingLabel } from "../lib/format";
import { classToShow } from "../lib/classes";
import type { Run } from "./types";
import type { ClearQueue } from "./useClearQueue";
import s from "./Panels.module.css";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

interface Cue {
  scrolls: boolean;
  more: boolean;
}

/** The bottom fade of a list taller than its slot: `scrolls` while it overflows, `more` until it is scrolled to its end. */
function useCue(ref: React.RefObject<HTMLElement | null>, depKey: number, maxH: string) {
  const [cue, setCue] = useState<Cue>({ scrolls: false, more: false });
  const cueRef = useRef(cue);
  const paint = useCallback(() => {
    const qs = ref.current;
    if (!qs) return;
    const pad = cueRef.current.scrolls ? 8 : 0; // the 8px the class adds below the list does not count as overflow
    const over = qs.scrollHeight - pad > qs.clientHeight + 1;
    const next = {
      scrolls: over,
      more: over && qs.scrollTop + qs.clientHeight < qs.scrollHeight - 1,
    };
    cueRef.current = next;
    setCue((p) => (p.scrolls === next.scrolls && p.more === next.more ? p : next));
  }, [ref]);
  useLayoutEffect(() => {
    paint();
  }, [paint, maxH, depKey]);
  useLayoutEffect(() => {
    const qs = ref.current;
    if (!qs) return;
    const ro = new ResizeObserver(paint);
    ro.observe(qs);
    return () => ro.disconnect();
  }, [ref, paint]);
  return { cue, paint };
}

interface Props {
  /** The queue, in order. */
  queued: readonly Run[];
  /** "field": under the standing in the idle panel; "live": the in-flight panel's slot. */
  where: "field" | "live";
  /** Takes the run off the queue; resolves once the list has been refreshed. */
  onRemove: (runId: string) => Promise<void>;
  /** Takes every listed run off the queue, after a question. */
  clear: ClearQueue;
  /** True when keyboard focus was last in the panel. */
  hadFocus: () => boolean;
}

/**
 * "Up next". Remove calls `onRemove`; focus stays on an equivalent control when the row it was
 * on goes away (the same run's button if it is still listed, else the one now at its place, else
 * the last).
 */
export function QueueSlot({ queued, where, onRemove, clear, hadFocus }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [removing, setRemoving] = useState<ReadonlySet<string>>(new Set());
  const pending = useRef<{ id: string; idx: number } | null>(null);
  const field = where === "field";

  // the list is as tall as its heading plus three whole rows: up to three queued runs show in full, more scroll under the fade
  const [maxH, setMaxH] = useState("");
  const ids = queued.map((r) => r.run_id).join("\n");
  const measureMax = useCallback(() => {
    const qs = ref.current;
    if (!field || !qs) return;
    const li = qs.querySelector("li");
    const ul = qs.querySelector("ul");
    if (!li || !ul) return;
    const mh = `${Math.round((ul.getBoundingClientRect().top - qs.getBoundingClientRect().top + 3 * li.getBoundingClientRect().height) * 10) / 10}px`;
    setMaxH((p) => (p === mh ? p : mh));
  }, [field]);
  useLayoutEffect(() => {
    measureMax();
  }, [measureMax, ids]);
  useLayoutEffect(() => {
    const qs = ref.current;
    if (!qs) return;
    const ro = new ResizeObserver(measureMax); // the rows are taller in a narrow box (a container query)
    ro.observe(qs);
    return () => ro.disconnect();
  }, [measureMax]);
  const { cue, paint } = useCue(ref, queued.length, maxH);

  // a Remove that was clicked: when its row is gone, focus moves to an equivalent control
  useLayoutEffect(() => {
    const p = pending.current;
    const qs = ref.current;
    if (!p || !qs) return;
    const a = document.activeElement;
    if (a && a !== document.body && qs.contains(a)) return; // focus is still on a control of the list
    const buttons = [...qs.querySelectorAll<HTMLButtonElement>("button[data-remove]")];
    const t =
      buttons.find((b) => b.dataset.remove === p.id) ??
      buttons[Math.min(Math.max(p.idx, 0), buttons.length - 1)];
    pending.current = null;
    t?.focus({ preventScroll: true });
  }, [ids]);

  const remove = async (id: string, idx: number) => {
    pending.current = { id, idx };
    setTimeout(() => {
      if (pending.current?.id === id) pending.current = null; // a click that no re-render answered within 10 s is forgotten
    }, 10000);
    setRemoving((p) => new Set(p).add(id));
    try {
      await onRemove(id);
    } finally {
      setRemoving((p) => {
        const n = new Set(p);
        n.delete(id);
        return n;
      });
    }
  };

  // the question takes focus when it opens, and again when the next run starting has replaced the panel around it
  const goRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const lost = !document.activeElement || document.activeElement === document.body;
    if (clear.asking && !clear.busy && lost && hadFocus())
      goRef.current?.focus({ preventScroll: true });
  }, [clear.asking, clear.busy, hadFocus]);
  const runs = `${clear.count} runs`;

  const style = field && maxH ? { maxHeight: maxH } : undefined;
  return (
    <div
      ref={ref}
      className={cx(s.qSlot, field && s.fldQ, cue.scrolls && s.scrolls, cue.more && s.more)}
      style={style}
      onScroll={paint}
    >
      {queued.length ? (
        <div className={s.q}>
          <div className={s.qHead}>
            <h2>
              Up next{" "}
              {!clear.asking && (
                <span className="dim">· {queued.length} queued, one run at a time</span>
              )}
            </h2>
            {clear.asking ? (
              <>
                <span className={s.qAsk}>Remove {runs}?</span>
                <button
                  ref={goRef}
                  className="btn small danger solid"
                  type="button"
                  disabled={clear.busy}
                  onClick={() => void clear.confirm()}
                >
                  {clear.busy ? "Removing…" : `Remove ${runs}`}
                </button>
                <button
                  className="btn small"
                  type="button"
                  disabled={clear.busy}
                  onClick={clear.cancel}
                >
                  Cancel
                </button>
              </>
            ) : queued.length > 1 ? (
              <button className="btn small quiet" type="button" data-clear onClick={clear.ask}>
                Clear queue
              </button>
            ) : null}
          </div>
          <ul>
            {queued.map((r, i) => {
              const desc = `${r.model ? modelName(r.model) : "Auto-detect model"} · ${classToShow(r.construction_class) ? `${classToShow(r.construction_class)} · ` : ""}${modeLabel(r.mode)} · ${startingLabel(r.starting_design)} · ${r.flight_budget} flight${r.flight_budget === 1 ? "" : "s"}`;
              return (
                <li key={r.run_id}>
                  <b className="mono" title={r.run_id}>
                    {r.run_id}
                  </b>
                  <span className={cx("dim", s.qDesc)} title={desc}>
                    {desc}
                  </span>
                  <button
                    className="btn small quiet"
                    type="button"
                    data-remove={r.run_id}
                    aria-label={`Remove ${r.run_id} from the queue`}
                    disabled={removing.has(r.run_id)}
                    onClick={() => void remove(r.run_id, i)}
                  >
                    Remove
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      ) : (
        <div className={s.q}>
          <h2>
            Up next <span className="dim">· queue empty</span>
          </h2>
        </div>
      )}
    </div>
  );
}
