// Playback clock. Time-based: simulation time advances by dt x speed and the frame shown is the last one at or before it. Pure.

export interface Clock {
  simTime: number;
  frameIdx: number;
}

export interface ClockStep extends Clock {
  /** The frame on screen changes (or the flight looped): apply it. */
  apply: boolean;
}

/** One tick of a playing flight. `times` are the frames' timestamps. */
export function advanceClock(
  clock: Clock,
  times: readonly number[],
  dt: number,
  speed: number,
): ClockStep {
  const t0 = Number(times[0]) || 0;
  const t1 = Number(times[times.length - 1]) || 0;
  const simTime = clock.simTime + dt * speed;
  if (simTime >= t1) return { simTime: t0, frameIdx: 0, apply: true };
  let n = clock.frameIdx;
  if (n >= times.length - 1 || (Number(times[n]) || 0) > simTime) n = 0;
  while (n < times.length - 1 && (Number(times[n + 1]) || 0) <= simTime) n++;
  return { simTime, frameIdx: n, apply: n !== clock.frameIdx };
}

/** A frame index clamped into [0, count - 1] and rounded. */
export const clampFrame = (idx: number, count: number): number =>
  Math.max(0, Math.min(count - 1, Math.round(idx)));
