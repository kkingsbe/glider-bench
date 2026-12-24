/**
 * The field's one movement: the line, the glider and the number travel to the new score, and the
 * flights grow out from the thrower behind them. One clock for all of it, so that a change halfway
 * starts from wherever things are and nothing queues.
 */

/** As the table's strips: 760 ms, cubic-bezier(0.16, 1, 0.3, 1). */
export const DURATION = 760;
/** How long the pointer rests on a model before its flights are fetched and drawn. */
export const REST = 120;

export interface Pose {
  /** The score line, px from the field's left edge. */
  x: number;
  /** The number on show, metres. */
  value: number;
  /** The centre line, px. */
  cy: number;
  /** The big number's left edge and the block's top, px. */
  left: number;
  top: number;
  /** 0 with the block's lines flush left, at the number; 1 flush right. */
  align: number;
  /** The 95% band's edges, px; equal when there is none. */
  from: number;
  to: number;
}

const bezier = (a: number, b: number, s: number) =>
  3 * a * s * (1 - s) * (1 - s) + 3 * b * s * s * (1 - s) + s * s * s;

export function ease(t: number): number {
  if (t <= 0) return 0;
  if (t >= 1) return 1;
  let low = 0;
  let high = 1;
  for (let i = 0; i < 24; i++) {
    const mid = (low + high) / 2;
    if (bezier(0.16, 0.3, mid) < t) low = mid;
    else high = mid;
  }
  return bezier(1, 1, low);
}

export const between = (a: Pose, b: Pose, e: number): Pose => {
  const at = (k: keyof Pose) => a[k] + (b[k] - a[k]) * e;
  return {
    x: at("x"),
    value: at("value"),
    cy: at("cy"),
    left: at("left"),
    top: at("top"),
    align: at("align"),
    from: at("from"),
    to: at("to"),
  };
};

export interface Clock {
  /** Plays from `from` ms: `frame` gets the time passed, the last call exactly `DURATION`. */
  play(frame: (ms: number) => void, from?: number): void;
  /** Where the movement under way stands, or `DURATION` when none is. */
  passed(): number;
  stop(): void;
}

export function clock(): Clock {
  let raf = 0;
  let late = 0;
  let began: number | null = null;
  const stop = () => {
    cancelAnimationFrame(raf);
    clearTimeout(late);
    began = null;
  };
  return {
    play(frame, from = 0) {
      stop();
      began = performance.now() - from;
      const done = () => {
        stop();
        frame(DURATION);
      };
      const step = () => {
        const ms = performance.now() - began!;
        if (ms >= DURATION) return done();
        frame(ms);
        raf = requestAnimationFrame(step);
      };
      frame(from);
      raf = requestAnimationFrame(step);
      // A page that isn't being drawn gets no frames: it must still end up right.
      late = window.setTimeout(done, DURATION - from + 80);
    },
    passed: () => (began === null ? DURATION : Math.min(DURATION, performance.now() - began)),
    stop,
  };
}
