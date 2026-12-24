/**
 * Lays out what needs the drawn text and moves the marked model's marks. It runs after every
 * render, on the SVG React has made: a render that changes nothing writes nothing, and the frames
 * of a movement never go through React.
 */
import { useLayoutEffect, useRef, type RefObject } from "react";
import { markPoint, type Box, type Geometry } from "./field";
import {
  part,
  parts,
  placeBlock,
  placeLineNames,
  set,
  show,
  TIE,
  write,
  type Placed,
} from "./fieldLayout";
import { between, clock, DURATION, ease, REST, type Clock, type Pose } from "./fieldMotion";
import { metres } from "./table";
import type { Landing } from "./types";

/** What of the marked model the movement and the number need. */
export interface Subject {
  setup: string;
  /** Metres; null when no run has a valid design. */
  score: number | null;
  plusMinus: number | null;
  landings: readonly Landing[];
  /** Its tracks, px. */
  tracks: readonly (readonly (readonly [number, number])[])[];
  /** Whether more tracks are still to be answered. */
  loading: boolean;
  /** Half the room its glider takes across the line, px; 0 without one. */
  span: number;
}

export interface Motion {
  geo: Geometry | null;
  /** What the page shows: version, mode, start, settings and class. */
  scene: string;
  subject: Subject | null;
  /** Everyone else's landings. */
  grey: readonly Landing[];
  standings: Box | null;
  /** The window's size: when it changes everything is simply there. */
  window: string;
}

interface State {
  clock: Clock;
  /** What is on show now, and what it is showing: the same again moves nothing. */
  now: Pose | null;
  start: Pose | null;
  scene: string;
  setup: string;
  size: string;
  /** How long the flights wait, and whether the landings appear as they reach them. */
  rest: number;
  dotsGrow: boolean;
  /** The flights were not yet there when this subject came. */
  awaited: boolean;
}

const fresh = (): State => ({
  clock: clock(),
  now: null,
  start: null,
  scene: "",
  setup: "",
  size: "",
  rest: 0,
  dotsGrow: true,
  awaited: false,
});

export function useFieldMotion(
  sheet: RefObject<SVGSVGElement | null>,
  heading: RefObject<HTMLElement | null>,
  motion: Motion,
): void {
  const state = useRef<State | null>(null);

  // Gone with the page: no frame or timer outlives it, and a remount starts afresh.
  useLayoutEffect(
    () => () => {
      state.current?.clock.stop();
      state.current = null;
    },
    [],
  );

  useLayoutEffect(() => {
    const root = sheet.current;
    const { geo, subject, scene, standings } = motion;
    if (!root || !geo) return;
    const s = (state.current ??= fresh());

    const end = subject && poseOf(geo, subject);
    const placed = subject && end ? lay(root, heading.current, geo, motion, subject, end) : null;
    const cover: Box[] = placed?.cover ?? [];
    const message = part<SVGTextElement>(root, "message");
    if (message) {
      const width = message.getComputedTextLength();
      cover.push({ left: (geo.width - width) / 2, top: geo.height / 2 - 10, width, height: 22 });
    }
    if (!subject || !placed || !end) {
      placeLineNames(root, geo, cover, standings);
      s.clock.stop();
      s.now = null;
      s.setup = "";
      return;
    }

    // Names are placed against the drawing as it will stand.
    placed.draw(end);
    placed.grow(1, true);
    placeLineNames(root, geo, cover, standings);

    const changed = s.scene !== scene || s.setup !== subject.setup;
    const resized = s.size !== "" && s.size !== motion.window;
    const has = subject.tracks.length > 0;
    // Tracks that were waited for get a movement of their own, from wherever things are.
    const arrived = !changed && s.awaited && has;
    if (changed) {
      // Only the pointer changes the model and nothing else: it may still be passing.
      s.rest = s.scene === scene ? REST : 0;
      s.dotsGrow = !subject.loading;
      s.awaited = subject.loading && !has;
    } else if (arrived) {
      s.rest = 0;
      s.dotsGrow = false;
      s.awaited = false;
    }
    s.scene = scene;
    s.setup = subject.setup;
    s.size = motion.window;

    const passed = s.clock.passed();
    const snap =
      resized || document.hidden || matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (snap || (!changed && !arrived && passed >= DURATION)) {
      s.clock.stop();
      s.now = end;
      // Already drawn above.
      return;
    }
    if (changed || arrived) {
      const x0 = geo.x(0);
      s.start = s.now ?? {
        ...end,
        x: x0,
        value: 0,
        left: Math.max(8, end.left - (end.x - x0)),
        from: x0,
        to: x0,
      };
    }
    const from = s.start!;
    const frame = (ms: number) => {
      s.now = ms >= DURATION ? end : between(from, end, ease(ms / DURATION));
      placed.draw(s.now);
      placed.grow(ms >= DURATION ? 1 : ease((ms - s.rest) / (DURATION - s.rest)), s.dotsGrow);
    };
    // Drawn again under way: the same movement, from its own moment.
    s.clock.play(frame, changed || arrived ? 0 : passed);

    function poseOf(g: Geometry, m: Subject): Pose {
      const at = m.score === null ? g.x(0) : g.x(m.score);
      const pm = m.score === null ? null : m.plusMinus;
      return {
        x: at,
        value: m.score ?? 0,
        cy: g.height / 2,
        left: 0,
        top: 0,
        align: 0,
        from: pm ? g.x(Math.max(0, m.score! - pm)) : at,
        to: pm ? g.x(Math.min(g.end, m.score! + pm)) : at,
      };
    }
  });
}

/**
 * Places the number for the pose at the end, which it completes, and returns what the marks cover
 * and how to draw them at any point of the way.
 */
function lay(
  root: SVGSVGElement,
  heading: HTMLElement | null,
  geo: Geometry,
  { grey, standings }: Motion,
  subject: Subject,
  end: Pose,
) {
  const { score, span } = subject;
  const { height, width } = geo;
  const block = part(root, "block");
  const cuts = part(root, "cuts")!;
  const value = part(root, "value");
  const headValue = heading && part(heading, "value");
  const at = end.x;
  const cover: Box[] = [];

  // Measured with the final number, whatever a movement under way shows.
  const final = score === null ? "" : metres(score);
  write(value, final);
  write(headValue, final);

  let number: Placed | null = null;
  if (block) {
    const spot = (l: Landing) => markPoint(geo, l);
    number = placeBlock(block, cuts, {
      geo,
      at,
      clear: Math.max(16, span + 16),
      standings,
      dots: subject.landings.map(spot),
      tracks: subject.tracks,
      grey: grey.map(spot),
    });
    end.left = number.left;
    end.top = number.box.top;
    end.align = number.align;
    cover.push(number.box);
    // A number far from its line is joined to it, at the middle of the big digits.
    if (number.away > TIE && score !== null) {
      const from = number.align ? number.box.left + number.box.width : at;
      cover.push({ left: from, top: number.box.top + 36, width: number.away, height: 5 });
    }
  }
  if (score !== null) cover.push({ left: at - 2, top: 0, width: 4, height });

  const line = part(root, "line");
  const upper = part(root, "upper");
  const lower = part(root, "lower");
  const body = part(root, "craft");
  const tie = part(root, "tie");
  const band = part(root, "band");
  const tracks = part(root, "tracks");
  const front = part(root, "front");
  const dots = parts(root, "dot");

  const draw = (p: Pose) => {
    set(line, "transform", `translate(${p.x} 0)`);
    // The line starts under the standings rather than run behind them.
    const under = standings && p.x >= standings.left && p.x <= standings.left + standings.width;
    const top = under ? Math.min(standings.top + standings.height + 4, p.cy - span - 9) : 0;
    set(upper, "y1", top);
    set(upper, "y2", span ? p.cy - span - 9 : height);
    set(lower, "y1", p.cy + span + 9);
    set(body, "transform", `translate(0 ${p.cy})`);
    set(band, "x", p.from);
    set(band, "width", Math.max(0, p.to - p.from));
    const moved = `translate(${p.left} ${p.top})`;
    set(block, "transform", moved);
    set(cuts, "transform", moved);
    if (number) {
      number.slide(p.align);
      const right = p.left + number.big / 2 > p.x;
      // Up to the digits, or to past the "m".
      const near = right ? p.left - 8 : p.left + number.big + 8;
      set(tie, "x1", p.x);
      set(tie, "x2", near);
      set(tie, "y1", p.top + 38);
      set(tie, "y2", p.top + 38);
      show(tie, score !== null && number.away > TIE && Math.abs(near - p.x) > 8);
    }
    if (score === null) return;
    // At rest the words are the score's own rounding, not the pose's.
    const words = metres(p.value === end.value ? score : Number(p.value.toFixed(1)));
    write(value, words);
    write(headValue, words);
  };

  /** Shows the flights as far out as `share` of the way across the field. */
  const grow = (share: number, andDots: boolean) => {
    const reached = share >= 1 ? Infinity : geo.x(0) + share * (width - geo.x(0));
    if (share >= 1) {
      if (tracks?.hasAttribute("clip-path")) tracks.removeAttribute("clip-path");
    } else {
      set(tracks, "clip-path", `url(#${front?.parentElement?.id})`);
      set(front, "width", share > 0 ? reached : 0);
    }
    // Each landing shows as its flight gets there.
    for (const d of dots)
      show(d, !andDots || share >= 1 || (share > 0 && Number(d.dataset.at) <= reached));
  };

  return { cover, draw, grow };
}
