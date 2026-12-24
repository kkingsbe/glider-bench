/**
 * Lays out what needs the drawn text and moves the marked model's marks. It runs after every
 * render, on the SVG React has made: a render that changes nothing writes nothing, and the frames
 * of a movement never go through React.
 */
import { useLayoutEffect, useRef, useState, type RefObject } from "react";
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
import {
  between,
  clock,
  DECIDE,
  DURATION,
  ease,
  entrance,
  LATE,
  lateLength,
  type Clock,
  type Entrance,
  type Pose,
} from "./fieldMotion";
import { lineUnder, type Held } from "./fieldPlace";
import { metres } from "./table";
import type { Landing } from "./types";

/** What of the marked model the movement and the number need. */
export interface Subject {
  setup: string;
  /** Metres; null when no run has a valid design. */
  score: number | null;
  plusMinus: number | null;
  landings: readonly Landing[];
  hasTracks: boolean;
  /** Its tracks, px. */
  tracks: readonly (readonly (readonly [number, number])[])[];
  /** Whether more tracks are still to be answered. */
  loading: boolean;
  /** Half the room its glider takes across the line, px; 0 without one. */
  span: number;
  /** Whether its glider is still on the way. */
  gliderPending: boolean;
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

/** Where the number stands beside its line: `off` is from the line to the big digits. */
interface Stand {
  off: number;
  top: number;
  align: number;
}

interface State extends Entrance {
  clock: Clock;
  /** Late flights' own movement, and how long it is; 0 while there is none. */
  reveal: Clock;
  length: number;
  /** The number's own movement: from where to where, and how long. */
  mover: Clock;
  from: Stand | null;
  goal: Stand | null;
  moving: number;
  /** Where the number is now; null before it has had a place. */
  at: Stand | null;
  /** Whether this subject's place is settled, the end of the wait for it, and its timer. */
  decided: boolean;
  due: boolean;
  timer: number;
  /**
   * The place it was given, what for, and whether it was given without all there is to keep
   * clear of. Such a place is kept unless it turns out to collide; any other is worked out
   * afresh, so that it is the same however the answers came in.
   */
  number: { key: string; held: Held; early: boolean } | null;
  /** What is on show now, where the movement set out from, and what it is showing. */
  now: Pose | null;
  line: Pose | null;
  start: Pose | null;
  scene: string;
  setup: string;
  size: string;
}

const fresh = (): State => ({
  clock: clock(),
  reveal: clock(),
  length: 0,
  mover: clock(),
  from: null,
  goal: null,
  moving: 0,
  at: null,
  decided: false,
  due: false,
  timer: 0,
  number: null,
  now: null,
  line: null,
  start: null,
  scene: "",
  setup: "",
  size: "",
  rest: 0,
  dotsGrow: true,
  awaited: false,
});

const halt = (s: State) => {
  s.clock.stop();
  s.reveal.stop();
  s.mover.stop();
  clearTimeout(s.timer);
};

export function useFieldMotion(
  sheet: RefObject<SVGSVGElement | null>,
  heading: RefObject<HTMLElement | null>,
  motion: Motion,
): void {
  const state = useRef<State | null>(null);
  const [, redraw] = useState(0);

  // Gone with the page: no frame or timer outlives it, and a remount starts afresh.
  useLayoutEffect(
    () => () => {
      if (state.current) halt(state.current);
      state.current = null;
    },
    [],
  );

  useLayoutEffect(() => {
    const root = sheet.current;
    const { geo, subject, scene, standings } = motion;
    if (!root || !geo) return;
    const s = (state.current ??= fresh());

    const changed = !!subject && (s.scene !== scene || s.setup !== subject.setup);
    const resized = s.size !== "" && s.size !== motion.window;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (changed) {
      Object.assign(s, entrance(s.scene === scene, subject.loading, subject.hasTracks));
      s.reveal.stop();
      s.length = 0;
      s.number = null;
      s.decided = false;
      s.due = false;
      s.goal = null;
      s.mover.stop();
      clearTimeout(s.timer);
      s.timer = window.setTimeout(() => {
        s.due = true;
        redraw((n) => n + 1);
      }, DECIDE);
    }
    // The number takes its place once what it must keep clear of is known, or it has waited.
    // Without movement it doesn't wait: it would have to be hidden until then.
    const known = !!subject && !subject.loading && !subject.gliderPending;
    const deciding = !!subject && !s.decided && (still || resized || s.due || known);
    if (deciding) {
      s.decided = true;
      clearTimeout(s.timer);
    }

    const end = subject && poseOf(geo, subject);
    // A new size, a new run or a new score is a new question; anything else keeps the place.
    const key = subject && [motion.window, subject.landings.length, subject.score].join("|");
    const asked = !!s.number && s.number.key === key;
    const held = asked && s.number!.early ? s.number!.held : null;
    const placed =
      subject && end ? lay(root, heading.current, geo, motion, subject, end, held) : null;
    if (key && s.decided && placed?.held) {
      const early = asked ? s.number!.early : subject!.loading || subject!.gliderPending;
      s.number = { key, held: placed.held, early };
    }
    const cover: Box[] = placed?.cover ?? [];
    const message = part<SVGTextElement>(root, "message");
    if (message) {
      const width = message.getComputedTextLength();
      cover.push({ left: (geo.width - width) / 2, top: geo.height / 2 - 10, width, height: 22 });
    }
    if (!subject || !placed || !end) {
      placeLineNames(root, geo, cover, standings);
      halt(s);
      s.now = null;
      s.at = null;
      s.setup = "";
      return;
    }

    // Names are placed against the drawing as it will stand, so not again while that is open.
    placed.draw(end);
    placed.grow(1, true);
    if (changed || s.decided || !s.at) placeLineNames(root, geo, cover, standings);

    // Flights that were waited for grow by themselves; the line and the number keep their time.
    const arrived = !changed && s.awaited && subject.hasTracks;
    s.scene = scene;
    s.setup = subject.setup;
    s.size = motion.window;

    const snap = resized || document.hidden || still;
    const passed = s.clock.passed();
    const running = changed || passed < DURATION;
    if (changed) {
      const x0 = geo.x(0);
      s.start = s.now ?? { ...end, x: x0, value: 0, from: x0, to: x0 };
    }

    const render = () => {
      const line = s.line!;
      const at = s.at;
      placed.showNumber(!!at);
      // Until it has its new place the number rides beside the line, on the field.
      const left = !at
        ? end.left
        : at === s.goal && line.x === end.x
          ? end.left
          : Math.max(8, Math.min(line.x + at.off, geo.width - placed.wide - 8));
      s.now = { ...line, left, top: at?.top ?? end.top, align: at?.align ?? end.align };
      placed.draw(s.now);
    };

    s.line = snap || !running ? end : changed ? s.start! : (s.line ?? end);

    // The number: its own way to the place it is given.
    const goal = { off: end.left - end.x, top: end.top, align: end.align };
    const same =
      !!s.goal && s.goal.off === goal.off && s.goal.top === goal.top && s.goal.align === goal.align;
    if (s.decided && !same) {
      // With the line when decided in time; a late collision is left in one short movement.
      const length =
        changed || deciding ? DURATION - (changed ? 0 : Math.min(passed, DURATION)) : LATE;
      s.goal = goal;
      // From where it is now, and from the start of the new way.
      s.mover.stop();
      // New figures under a number at rest are simply there.
      if (snap || (!deciding && !asked) || length <= 0) {
        s.at = goal;
        s.moving = 0;
      } else {
        const x = changed ? s.start!.x : s.line.x;
        s.from = s.at ?? { ...goal, off: Math.max(8 - x, goal.off) };
        s.at = s.from;
        s.moving = length;
      }
    } else if (s.decided) {
      if (s.at === s.goal) s.at = goal;
      s.goal = goal;
    }
    if (arrived) {
      s.awaited = false;
      s.length = lateLength(passed);
    }
    if (snap) {
      s.clock.stop();
      s.reveal.stop();
      s.mover.stop();
      // Still open: better not there for a moment than shown in one place and then in another.
      s.at = s.decided ? goal : null;
      s.line = end;
      render();
      return;
    }

    if (running) {
      const from = s.start!;
      const frame = (ms: number) => {
        s.line = ms >= DURATION ? end : between(from, end, ease(ms / DURATION));
        render();
        // Late flights are the other clock's.
        if (!s.length)
          placed.grow(ms >= DURATION ? 1 : ease((ms - s.rest) / (DURATION - s.rest)), s.dotsGrow);
      };
      // Drawn again under way: the same movement, from its own moment.
      s.clock.play(frame, changed ? 0 : passed);
    }

    const gone = s.mover.passed();
    const fromStand = s.from;
    const to = s.goal;
    if (s.decided && fromStand && to && s.at !== to && s.moving > 0) {
      const length = s.moving;
      s.mover.play(
        (ms) => {
          const e = ms >= length ? 1 : ease(ms / length);
          const mix = (k: keyof Stand) => fromStand[k] + (to[k] - fromStand[k]) * e;
          s.at = e === 1 ? to : { off: mix("off"), top: mix("top"), align: mix("align") };
          render();
        },
        gone < length ? gone : 0,
        length,
      );
    }
    render();

    const shown = arrived ? 0 : s.reveal.passed();
    if (shown < s.length) {
      const { length } = s;
      // Never before the pointer's rest is over.
      const wait = Math.max(0, s.rest - (Number.isFinite(passed) ? passed : DURATION));
      s.reveal.play(
        (ms) => placed.grow(ms >= length ? 1 : ease((ms - wait) / (length - wait)), false),
        shown,
        length,
      );
    }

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
  held: Held | null,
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
    number = placeBlock(
      block,
      cuts,
      {
        geo,
        at,
        clear: Math.max(16, span + 16),
        standings,
        dots: subject.landings.map(spot),
        tracks: subject.tracks,
        grey: grey.map(spot),
      },
      held,
    );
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
    const top = lineUnder(p.x, standings)
      ? Math.min(standings!.top + standings!.height + 4, p.cy - span - 9)
      : 0;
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

  const showNumber = (on: boolean) => {
    for (const el of [block, cuts, tie]) {
      if (!on) set(el, "visibility", "hidden");
      else if (el?.hasAttribute("visibility")) el.removeAttribute("visibility");
    }
  };

  return { cover, draw, grow, showNumber, held: number?.held, wide: number?.box.width ?? 0 };
}
