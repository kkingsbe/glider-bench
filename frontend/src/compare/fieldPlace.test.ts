import { describe, expect, it } from "vitest";
import { fieldGeometry, holds, overlaps, type Box } from "./field";
import { heldAt, holdSpot, lineUnder, placeNumber, type Ground, type Spot } from "./fieldPlace";

const geo = fieldGeometry({
  width: 1264,
  windowHeight: 800,
  top: 100,
  end: 50,
  reach: 7,
  standings: 180,
  phone: false,
});

/** A number, a name and a note: their lengths, tops and heights in the block. */
const LINES = [
  [200, 6, 62],
  [150, 73, 20],
  [90, 92, 20],
] as const;
const cut = (align: number): Box[] =>
  LINES.map(([length, top, height]) => ({
    left: align * (200 - length) - 5,
    top,
    width: length + 10,
    height,
  }));

const STANDINGS: Box = { left: 16, top: 12, width: 284, height: 180 };

type Point = [number, number];

const ground = (metres: number, more: Partial<Ground> = {}): Ground => ({
  geo,
  at: geo.x(metres),
  clear: 20,
  width: 200,
  height: 118,
  lines: [cut(0), cut(1)],
  standings: STANDINGS,
  dots: [],
  tracks: [],
  grey: [],
  ...more,
});

/** The marked landings that would sit under a line of the block. */
const covered = (o: Ground, spot: Spot) =>
  o.dots.filter(([x, y]) =>
    o.lines[spot.left ? 1 : 0].some((l) => holds(l, x - spot.box.left, y - spot.box.top)),
  );

/** Landings every 20 px over the whole field, but none inside `free`. */
const crowd = (free: Box): Point[] => {
  const out: Point[] = [];
  for (let x = 10; x < geo.width; x += 20)
    for (let y = 6; y < geo.height; y += 20) if (!holds(free, x, y)) out.push([x, y]);
  return out;
};

describe("where the number stands", () => {
  it("is at the top, right of its line, when nothing is in the way", () => {
    const o = ground(30);
    expect(placeNumber(o)).toEqual({
      box: { left: o.at + 14, top: 12, width: 200, height: 118 },
      left: false,
    });
  });
  it("slides along the top to keep off the marked flights", () => {
    const at = geo.x(25);
    const o = ground(25, {
      dots: [
        [at + 40, 40],
        [at + 90, 90],
      ],
    });
    const got = placeNumber(o);
    expect(got.box.top).toBe(12);
    expect(got.left).toBe(false);
    expect(covered(o, got)).toEqual([]);
  });
  it("goes to the bottom when its line runs under the standings", () => {
    const got = placeNumber(ground(5));
    expect(got.box.top).toBeGreaterThan(geo.height / 2);
    expect(got.left).toBe(false);
  });
  it("goes left of a line near the right edge", () => {
    const o = ground(48);
    const got = placeNumber(o);
    expect(got.left).toBe(true);
    expect(got.box.left + got.box.width).toBe(o.at - 14);
  });
  it("finds the one free place rather than cover a marked landing", () => {
    for (const free of [
      { left: 700, top: geo.height / 2 + 20, width: 250, height: 160 },
      { left: 380, top: 0, width: 260, height: 150 },
      { left: 900, top: 40, width: 260, height: 160 },
    ]) {
      const o = ground(25, { dots: crowd(free) });
      expect(covered(o, placeNumber(o))).toEqual([]);
    }
  });
  it("covers a landing before it goes onto the standings", () => {
    for (const metres of [2, 8, 12, 25])
      for (const dots of [[], crowd({ left: 0, top: 0, width: 300, height: geo.height })]) {
        const got = placeNumber(ground(metres, { dots }));
        expect(overlaps(got.box, STANDINGS, 10)).toBe(false);
      }
  });
  it("stays on the field", () => {
    for (const metres of [0, 1, 25, 50]) {
      const { box } = placeNumber(ground(metres, { dots: crowd({ ...STANDINGS, width: 0 }) }));
      expect(box.left).toBeGreaterThanOrEqual(8);
      expect(box.left + box.width).toBeLessThanOrEqual(geo.width - 8);
      expect(box.top + box.height).toBeLessThanOrEqual(geo.height);
    }
  });
  it("moves off a bundle of tracks", () => {
    const at = geo.x(25);
    const tracks = Array.from({ length: 10 }, (_, i): Point[] => [
      [at, 40 + i * 6],
      [at + 220, 40 + i * 6],
    ]);
    const got = placeNumber(ground(25, { tracks }));
    expect(got).not.toEqual(placeNumber(ground(25)));
  });
});

describe("a line under the standings", () => {
  const right = STANDINGS.left + STANDINGS.width;
  it("is one anywhere within the panel's width, edges and all", () => {
    for (const x of [STANDINGS.left, 150, right - 4, right])
      expect(lineUnder(x, STANDINGS)).toBe(true);
    for (const x of [STANDINGS.left - 1, right + 1]) expect(lineUnder(x, STANDINGS)).toBe(false);
    expect(lineUnder(150, null)).toBe(false);
  });
  it("has its number at the bottom, up to the panel's edge and not beyond", () => {
    for (const at of [right - 4, right - 1, right])
      expect(placeNumber(ground(0, { at })).box.top).toBeGreaterThan(geo.height / 2);
    expect(placeNumber(ground(0, { at: right + 1 })).box.top).toBe(12);
  });
});

describe("the place a number keeps", () => {
  const taken = (o: Ground) => heldAt(o.at, placeNumber(o));
  it("is the same beside its line, also when the line has moved a little", () => {
    const o = ground(30);
    const got = holdSpot(ground(31), taken(o));
    expect(got?.box.left).toBe(geo.x(31) + 14);
    expect(got?.box.top).toBe(12);
  });
  it("moves up when a new line would hang it over the foot of the field", () => {
    const o = ground(5);
    const got = holdSpot({ ...o, height: o.height + 18 }, taken(o));
    expect(got!.box.top + got!.box.height).toBeLessThanOrEqual(geo.height - 8);
  });
  it("is given up only when it can't be taken: a landing or a flight, the edge, the standings", () => {
    const o = ground(30);
    const held = taken(o);
    expect(holdSpot({ ...o, dots: [[o.at + 60, 40]] }, held)).toBeNull();
    const across = (y: number): Ground => ({
      ...o,
      tracks: [
        [
          [o.at, y],
          [o.at + 200, y],
        ],
      ],
    });
    expect(holdSpot(across(40), held)).toBeNull();
    expect(holdSpot(across(400), held)).not.toBeNull();
    expect(holdSpot(ground(48), held)).toBeNull();
    expect(holdSpot(ground(10), held)).toBeNull();
  });
});
