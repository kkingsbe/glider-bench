import { describe, expect, it } from "vitest";
import { partGeometry, type PartTriangles } from "./partGeometry";
import type { Outline, PartGeometry, Station } from "./types";

const grid = Array.from({ length: 41 }, (_, i) => 0.5 * (1 - Math.cos((Math.PI * i) / 40)));
/** A symmetrical section 12% thick, sharp at both ends. */
const foil: Outline = {
  x: grid,
  upper: grid.map((x) => 0.24 * Math.sqrt(x * (1 - x)) * 0.5),
  lower: grid.map((x) => -0.24 * Math.sqrt(x * (1 - x)) * 0.5),
};
const sheet: Outline = { x: grid, upper: grid.map(() => 0.02), lower: grid.map(() => -0.02) };
const outlines = { foil, sheet };

/** Body frame: x forward, y right, z down. */
const at = (y: number, chord = 0.1, extra: Partial<Station> = {}): Station => ({
  le: [0, y, 0],
  te: [-chord, y, 0],
  up: [0, 0, -1],
  outline: "foil",
  ...extra,
});
const loft = (a: Station, b: Station, extra = {}): PartGeometry => ({
  shape: "loft",
  a,
  b,
  ...extra,
});

const points = (t: PartTriangles, from: Float32Array = t.positions) =>
  Array.from({ length: from.length / 3 }, (_, i) => [...from.slice(3 * i, 3 * i + 3)]);
const range = (t: PartTriangles, axis: number) => {
  const v = points(t).map((p) => p[axis]!);
  return [Math.min(...v), Math.max(...v)] as const;
};
/** Signed volume by the divergence theorem: positive and right only when every face is closed and wound outward. */
function volume(t: PartTriangles): number {
  const p = points(t);
  let v = 0;
  for (let i = 0; i < t.index.length; i += 3) {
    const [a, b, c] = [0, 1, 2].map((k) => p[t.index[i + k]!]!) as [number[], number[], number[]];
    v +=
      a[0]! * (b[1]! * c[2]! - b[2]! * c[1]!) -
      a[1]! * (b[0]! * c[2]! - b[2]! * c[0]!) +
      a[2]! * (b[0]! * c[1]! - b[1]! * c[0]!);
  }
  return v / 6;
}
const area = (o: Outline) =>
  o.x.slice(1).reduce((s, x, i) => {
    const h = (k: number) => o.upper[k]! - o.lower[k]!;
    return s + ((x - o.x[i]!) * (h(i) + h(i + 1))) / 2;
  }, 0);

describe("lofts", () => {
  it("are as thick as the section at that chord", () => {
    const t = partGeometry(loft(at(0, 0.2), at(0.5, 0.1)), outlines);
    const [lo, hi] = range(t, 1);
    expect(hi - lo).toBeCloseTo(0.2 * 0.12, 5);
    expect(range(t, 2)).toEqual([0, 0.5]);
  });

  const vertical = (z: number): Station => ({
    le: [0, 0, -z],
    te: [-0.1, 0, -z],
    up: [0, 1, 0],
    outline: "foil",
  });
  it.each([
    ["right", loft(at(0), at(0.5))],
    ["left", loft(at(-0.5), at(0))],
    ["left, built from the root", loft(at(0), at(-0.5))],
    ["vertical", loft(vertical(0), vertical(0.5))],
  ])("are closed and face outward (%s)", (_, g) => {
    const t = partGeometry(g, outlines);
    expect(volume(t)).toBeCloseTo(area(foil) * 0.01 * 0.5, 7);
    for (const n of points(t, t.normals)) expect(Math.hypot(...n)).toBeCloseTo(1, 5);
  });
  it("close blunt ends", () => {
    const s = { outline: "sheet" };
    const t = partGeometry(loft(at(0, 0.1, s), at(0.5, 0.1, s)), outlines);
    expect(volume(t)).toBeCloseTo(0.1 * 0.004 * 0.5, 7);
  });
  it("leave out the end face where the surface runs on", () => {
    const closed = partGeometry(loft(at(0), at(0.5)), outlines);
    const open = partGeometry(loft(at(0, 0.1, { joined: true }), at(0.5)), outlines);
    expect(open.index.length).toBeLessThan(closed.index.length);
    expect(open.edges.length).toBe(closed.edges.length);
  });
  it("cover only their part of the chord", () => {
    const cut = { x0: 0.25, x1: 0.8 };
    const t = partGeometry(loft(at(0, 0.1, cut), at(0.5, 0.1, cut)), outlines);
    const [lo, hi] = range(t, 0);
    expect(lo).toBeCloseTo(-0.08, 6);
    expect(hi).toBeCloseTo(-0.025, 6);
    expect(volume(t)).toBeGreaterThan(0);
  });
  it("turn about the hinge, positive toward the lower face", () => {
    const tab = { x0: 0.8 };
    const make = (deflection_deg: number) =>
      partGeometry(loft(at(0, 0.1, tab), at(0.5, 0.1, tab), { hinge: { x: 0.8, deflection_deg } }), outlines); // prettier-ignore
    const tail = (t: PartTriangles) => points(t).reduce((m, p) => (p[0]! < m[0]! ? p : m));
    expect(tail(make(10))[1]!).toBeCloseTo(-0.02 * Math.sin((10 * Math.PI) / 180), 5);
    expect(tail(make(-10))[1]!).toBeCloseTo(0.02 * Math.sin((10 * Math.PI) / 180), 5);
    // the hinge line itself stays where it was: the middle of the front face
    for (const d of [0, 10]) {
      const front = points(make(d)).sort((a, b) => b[0]! - a[0]!);
      const h = foil.upper[grid.findIndex((x) => x > 0.79)]! * 0.1;
      expect(Math.abs(front[0]![0]! + 0.08)).toBeLessThan(h);
    }
  });
});

describe("texture coordinates", () => {
  const uv = (t: PartTriangles, k: 0 | 1) => {
    const v = [...t.uvs].filter((_, i) => i % 2 === k);
    return [Math.min(...v), Math.max(...v)] as const;
  };
  const outlineLength = (o: Outline, chord: number) =>
    [o.upper, o.lower].reduce(
      (s, y) =>
        s + o.x.slice(1).reduce((d, x, i) => d + Math.hypot(x - o.x[i]!, y[i + 1]! - y[i]!), 0),
      0,
    ) * chord;

  it("are metres along the span and around the section of a loft", () => {
    const open = { joined: true };
    const t = partGeometry(loft(at(0, 0.1, open), at(0.5, 0.1, open)), outlines);
    expect(uv(t, 0)[0]).toBeCloseTo(0, 6);
    expect(uv(t, 0)[1]).toBeCloseTo(0.5, 6);
    const [lo, hi] = uv(t, 1);
    expect(hi - lo).toBeCloseTo(outlineLength(foil, 0.1), 5);
    expect(lo + hi).toBeCloseTo(0, 5); // measured from the leading edge both ways
  });
  it("do not stretch on a tapered panel", () => {
    const open = { joined: true };
    const t = partGeometry(loft(at(0, 0.2, open), at(0.5, 0.1, open)), outlines);
    const [start, end] = uv(t, 0);
    const across = (u: number) =>
      Array.from({ length: t.uvs.length / 2 }, (_, i) => i)
        .filter((i) => Math.abs(t.uvs[2 * i]! - u) < 1e-6)
        .map((i) => t.uvs[2 * i + 1]!);
    for (const [u, chord] of [[start, 0.2], [end, 0.1]] as const) // prettier-ignore
      expect(Math.max(...across(u)) - Math.min(...across(u))).toBeCloseTo(outlineLength(foil, chord), 5); // prettier-ignore
  });
  it("run along the chord of a rib and the axis of a bar", () => {
    const rib = partGeometry(
      { shape: "rib", a: at(0), b: at(0.5), at: [0.5], thickness_m: 0.002 },
      outlines,
    );
    expect(uv(rib, 0)[1] - uv(rib, 0)[0]).toBeCloseTo(0.1, 5);
    const bar = partGeometry(
      { shape: "bar", start: [0, 0, 0], end: [-1, 0, 0], up: [0, 0, -1], section: "rect", width_m: 0.01, height_m: 0.02, wall_thickness_m: null }, // prettier-ignore
      outlines,
    );
    expect(uv(bar, 0)[1]).toBeCloseTo(1, 6);
    expect(uv(bar, 1)[1]).toBeCloseTo(0.06, 6);
  });
  it("are there and finite for every shape", () => {
    const round = { shape: "bar", start: [0, 0, 0], end: [-1, 0, 0], up: [0, 0, -1], section: "round", width_m: 0.01, height_m: 0.01, wall_thickness_m: 0.001 } as const; // prettier-ignore
    const shapes: PartGeometry[] = [
      loft({ ...at(0), outline: "sheet" }, { ...at(0.5), outline: "sheet" }),
      { ...round, start: [...round.start], end: [...round.end], up: [...round.up] },
      { shape: "sphere", center: [0, 0, 0], radius_m: 0.01 },
      { shape: "ellipsoid", center: [0, 0, 0], axis: [1, 0, 0], length_m: 0.2, diameter_m: 0.04 },
    ];
    for (const g of shapes) {
      const t = partGeometry(g, outlines);
      expect(t.uvs.length).toBe((t.positions.length / 3) * 2);
      expect(t.uvs.length).toBeGreaterThan(0);
      expect(t.uvs.every(Number.isFinite)).toBe(true);
    }
  });
});

describe("insets", () => {
  it("lie inside the original everywhere", () => {
    const [a, b] = [at(0, 0.2), at(0.5, 0.1)];
    const t = partGeometry(loft(a, b, { inset_m: 0.001 }), outlines);
    for (const [x, y, z] of points(t) as [number, number, number][]) {
      const chord = 0.2 - 0.2 * z;
      const half = 0.12 * Math.sqrt(Math.max(0, (-x / chord) * (1 + x / chord))) * chord;
      expect(Math.abs(y)).toBeLessThan(half + 1e-6);
      expect(z).toBeGreaterThan(0.0009);
      expect(z).toBeLessThan(0.4991);
    }
    expect(volume(t)).toBeGreaterThan(0);
    expect(volume(t)).toBeLessThan(volume(partGeometry(loft(a, b), outlines)));
  });
  it("reach the end where the surface runs on", () => {
    const t = partGeometry(
      loft(at(0, 0.1, { joined: true }), at(0.5), { inset_m: 0.001 }),
      outlines,
    );
    expect(range(t, 2)[0]).toBeCloseTo(0, 6);
  });
  it("close up where the section is too thin, and never turn inside out", () => {
    const t = partGeometry(loft(at(0), at(0.5), { inset_m: 0.004 }), outlines);
    const [lo, hi] = range(t, 1);
    expect(hi).toBeCloseTo(0.002, 5);
    expect(lo).toBeCloseTo(-0.002, 5);
    expect(volume(t)).toBeGreaterThan(0);
    const gone = partGeometry(loft(at(0), at(0.5), { inset_m: 0.03 }), outlines);
    expect(volume(gone)).toBeCloseTo(0, 9);
  });
});

describe("ribs", () => {
  const ribs = (atSpan: number[], a = at(0), b = at(0.5), extra = {}): PartGeometry => ({
    shape: "rib",
    a,
    b,
    at: atSpan,
    thickness_m: 0.002,
    ...extra,
  });
  it("are one closed slice per position, inside the panel", () => {
    const one = partGeometry(ribs([0.5]), outlines);
    const five = partGeometry(ribs([0, 0.25, 0.5, 0.75, 1]), outlines);
    expect(five.index.length).toBe(5 * one.index.length);
    expect(volume(one)).toBeCloseTo(area(foil) * 0.01 * 0.002, 9);
    expect(volume(five)).toBeCloseTo(5 * area(foil) * 0.01 * 0.002, 8);
    const [lo, hi] = range(five, 2);
    expect(lo).toBeCloseTo(0, 6);
    expect(hi).toBeCloseTo(0.5, 6);
    expect(five.edges.length).toBe(5 * one.edges.length);
  });
  it("sit at their position", () => {
    const [lo, hi] = range(partGeometry(ribs([0.25]), outlines), 2);
    expect(lo).toBeCloseTo(0.124, 6);
    expect(hi).toBeCloseTo(0.126, 6);
  });
  it("take the chord of the panel where they are", () => {
    const t = partGeometry(ribs([0.5], at(0, 0.2), at(0.5, 0.1)), outlines);
    const [lo, hi] = range(t, 0);
    expect(hi - lo).toBeCloseTo(0.15, 3);
  });
  it("stay clear of a cover's end face", () => {
    const t = partGeometry(ribs([0, 1], at(0), at(0.5), { inset_m: 0.001 }), outlines);
    expect(range(t, 2)[0]).toBeCloseTo(0.001, 6);
    expect(range(t, 2)[1]).toBeCloseTo(0.499, 6);
  });
});

describe("bars", () => {
  const spar = (extra = {}): PartGeometry => ({
    shape: "bar",
    start: [0, 0, 0],
    end: [0, 0.5, 0],
    up: [0, 0, -1],
    section: "rect",
    width_m: 0.004,
    height_m: 0.01,
    wall_thickness_m: null,
    ...extra,
  });
  const extent = (t: PartTriangles, axis: number) => {
    const [lo, hi] = range(t, axis);
    return hi - lo;
  };
  it("keep their width and height", () => {
    const t = partGeometry(spar(), outlines);
    expect(extent(t, 0)).toBeCloseTo(0.004, 6);
    expect(extent(t, 1)).toBeCloseTo(0.01, 6);
    expect(volume(t)).toBeCloseTo(0.004 * 0.01 * 0.5, 9);
    expect(t.edges.length / 6).toBe(12);
  });
  it("are as empty as their wall says", () => {
    const t = partGeometry(spar({ wall_thickness_m: 0.001 }), outlines);
    expect(volume(t)).toBeCloseTo((0.004 * 0.01 - 0.002 * 0.008) * 0.5, 9);
  });
  it("are round when the stock is", () => {
    const round = { section: "round", width_m: 0.006, height_m: 0.006 };
    const solid = partGeometry(spar(round), outlines);
    const circle = Math.PI * 0.003 ** 2 * 0.5;
    expect(volume(solid) / circle).toBeGreaterThan(0.98);
    expect(solid.edges).toHaveLength(0);
    const tube = partGeometry(spar({ ...round, wall_thickness_m: 0.0005 }), outlines);
    expect(volume(tube) / circle).toBeCloseTo(1 - (2.5 / 3) ** 2, 1);
  });
});

describe("spheres", () => {
  it("are round about their centre", () => {
    const t = partGeometry({ shape: "sphere", center: [1, 0, 0], radius_m: 0.01 }, outlines);
    for (const [x, y, z] of points(t) as [number, number, number][])
      expect(Math.hypot(x - 1, y, z)).toBeCloseTo(0.01, 6);
    expect(volume(t) / ((4 / 3) * Math.PI * 0.01 ** 3)).toBeGreaterThan(0.97);
  });
});

describe("pods", () => {
  it("are ellipsoids along their axis", () => {
    const t = partGeometry(
      { shape: "ellipsoid", center: [1, 0, 0], axis: [1, 0, 0], length_m: 0.2, diameter_m: 0.04 },
      outlines,
    );
    expect(range(t, 0)[0]).toBeCloseTo(0.9, 5);
    expect(range(t, 1)[1]).toBeCloseTo(0.02, 5);
    expect(volume(t) / ((4 / 3) * Math.PI * 0.1 * 0.02 * 0.02)).toBeGreaterThan(0.97);
  });
});

describe("what cannot be drawn", () => {
  it.each<[string, PartGeometry]>([
    ["zero chord", loft(at(0, 0), at(0.5, 0))],
    ["unknown outline", loft(at(0, 0.1, { outline: "nope" }), at(0.5))],
    ["not a number", loft(at(NaN), at(0.5))],
    [
      "zero length",
      {
        shape: "bar",
        start: [0, 0, 0],
        end: [0, 0, 0],
        up: [0, 0, -1],
        section: "round",
        width_m: 0.01,
        height_m: 0.01,
        wall_thickness_m: null,
      },
    ],
  ])("is empty (%s)", (_, g) => {
    const t = partGeometry(g, outlines);
    expect(t.positions).toHaveLength(0);
    expect(t.index).toHaveLength(0);
  });
});
