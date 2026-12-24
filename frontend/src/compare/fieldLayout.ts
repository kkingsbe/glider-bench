/**
 * The parts of the field that depend on how long its words turn out: where the large number
 * stands and where the reference's and the starter's names go. Both need the drawn text, so they
 * work on the SVG React has made. Every write is skipped when nothing would change, so that a
 * refresh with the same runs leaves the page untouched.
 */
import { overlaps, type Box, type Geometry } from "./field";
import { heldAt, holdSpot, placeNumber, type Ground, type Held } from "./fieldPlace";

export function set(el: Element | null | undefined, name: string, value: string | number): void {
  if (el && el.getAttribute(name) !== String(value)) el.setAttribute(name, String(value));
}

export function show(el: SVGElement | null | undefined, on: boolean): void {
  const display = on ? "" : "none";
  if (el && el.style.display !== display) el.style.display = display;
}

export function write(el: Element | null | undefined, words: string): void {
  if (el && el.textContent !== words) el.textContent = words;
}

export const parts = <E extends Element = SVGElement>(root: Element, name: string): E[] => [
  ...root.querySelectorAll<E>(`[data-part="${name}"]`),
];

export const part = <E extends Element = SVGElement>(root: Element, name: string): E | null =>
  root.querySelector<E>(`[data-part="${name}"]`);

/** Beyond this from its line, px, the number is joined to it by a rule. */
export const TIE = 40;

export interface Placed {
  box: Box;
  /** The big number's left edge. */
  left: number;
  /** 1 when it stands left of its line, its lines flush right. */
  align: number;
  /** How far the big number stands from the line, px, and its width. */
  away: number;
  big: number;
  held: Held;
  /** Slides the lines and their cuts between flush left and flush right. */
  slide(align: number): void;
}

/**
 * The room each line takes, from the big number's left edge. `lengths` are the lines' own, the
 * first the number's; `align` slides the others from flush left to right.
 */
function lineBoxes(texts: readonly SVGTextElement[], lengths: number[], align: number): Box[] {
  return texts.map((t, i) => {
    const big = t.dataset.big !== undefined;
    return {
      left: align * (lengths[0]! - lengths[i]!) - 5,
      top: Number(t.getAttribute("y")) - (big ? 56 : 15),
      width: lengths[i]! + 10,
      height: big ? 62 : 20,
    };
  });
}

/**
 * Stands the number at the end of its way, in the place it had if it can. `cuts` holds one rect
 * behind each line of text.
 */
export function placeBlock(
  block: Element,
  cuts: Element,
  o: Pick<Ground, "geo" | "at" | "clear" | "standings" | "dots" | "tracks" | "grey">,
  held: Held | null,
): Placed {
  const texts = [...block.querySelectorAll("text")];
  const lengths = texts.map((t) => t.getComputedTextLength());
  const width = Math.ceil(Math.max(...lengths));
  const height = Math.ceil(Number(texts.at(-1)!.getAttribute("y")) + 5);
  // The big number's left edge: at the block's, or at its far end.
  const edge = (left: boolean) => (left ? width - lengths[0]! : 0);
  const cut = (left: boolean) =>
    lineBoxes(texts, lengths, left ? 1 : 0).map((l) => ({ ...l, left: l.left + edge(left) }));
  const ground: Ground = { ...o, width, height, lines: [cut(false), cut(true)] };
  const pick = (held && holdSpot(ground, held)) || placeNumber(ground);
  const rects = [...cuts.children];
  lineBoxes(texts, lengths, 0).forEach((l, i) => {
    set(rects[i], "y", l.top);
    set(rects[i], "width", l.width);
    set(rects[i], "height", l.height);
  });
  return {
    box: pick.box,
    left: pick.box.left + edge(pick.left),
    align: pick.left ? 1 : 0,
    away: pick.left ? o.at - pick.box.left - width : pick.box.left - o.at,
    big: lengths[0]!,
    held: heldAt(o.at, pick),
    slide(align) {
      texts.forEach((t, i) => {
        const x = align * (lengths[0]! - lengths[i]!);
        set(t, "x", x);
        set(rects[i], "x", x - 5);
      });
    },
  };
}

/**
 * The reference's and the starter's names, low down, clear of the text and lines there.
 * `cover` is what the number, the lines and any message take; `cuts` gets the room of each name.
 */
export function placeLineNames(
  root: Element,
  geo: Geometry,
  cover: readonly Box[],
  standings: Box | null,
): void {
  const names = parts<SVGTextElement>(root, "linename");
  const cuts = part(root, "namecuts")!.children;
  const arrows = [...root.querySelectorAll<SVGPathElement>("path[data-landing]")]
    .filter((a) => a.style.display !== "none")
    .map((a) => a.getBBox());
  // Text is never covered. A line or an arrowhead may be, when a narrow strip leaves no room.
  const lines = cover.filter((box) => box.width <= 4);
  const text: Box[] = [...cover.filter((box) => box.width > 4), ...(standings ? [standings] : [])];
  const marks: Box[] = [
    ...lines,
    ...arrows.map((b) => ({ left: b.x, top: b.y, width: b.width, height: b.height })),
    ...names.map((t) => ({ left: Number(t.dataset.x) - 1, top: 0, width: 2, height: geo.height })),
  ];
  names.forEach((t, i) => {
    const at = Number(t.dataset.x);
    const width = t.getComputedTextLength();
    // Low down first; at the top when the number stands down there.
    const low = [0, 1, 2, 3, 4, 5, 6, 7].map((row) => geo.height - 20 - row * 18);
    const tries = [...low, 6, 24, 42, 60].flatMap((top) =>
      [at + 6, at - 6 - width].map((left) => ({ left, top, width, height: 15 })),
    );
    const clear = (box: Box, from: readonly Box[]) =>
      box.left >= 4 && box.left + width <= geo.width - 4 && !from.some((o) => overlaps(box, o, 5));
    const ok =
      tries.find((box) => clear(box, [...text, ...marks])) ?? tries.find((box) => clear(box, text));
    // Hidden, not gone, so that it can still be measured.
    set(t, "visibility", ok ? "visible" : "hidden");
    // Nothing runs behind a name.
    set(cuts[i], "width", ok ? width + 8 : 0);
    if (!ok) return;
    set(t, "x", ok.left);
    set(t, "y", ok.top + 11);
    text.push(ok);
    set(cuts[i], "x", ok.left - 4);
    set(cuts[i], "y", ok.top - 2);
    set(cuts[i], "height", ok.height + 3);
  });
}
