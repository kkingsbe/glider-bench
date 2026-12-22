// The shapes of an airframe part as triangles and outline edges, in the three.js frame. Pure: no scene, no materials.
// Every shape is built from its own corners, so a hard edge stays hard and a curved skin is smooth.

import { b2t } from "./frames";
import type { Outline, PartGeometry, Station, Vec3 } from "./types";

export interface PartTriangles {
  positions: Float32Array;
  normals: Float32Array;
  index: Uint32Array;
  /** Texture coordinates in metres: along the part (the span of a panel, the axis of a bar or pod, the chord of a rib), then around or across it. */
  uvs: Float32Array;
  /** Pairs of points: the lines drawn over the part. */
  edges: Float32Array;
}

type P2 = readonly [number, number];

const add = (a: Vec3, b: Vec3, k = 1): Vec3 => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
const sub = (a: Vec3, b: Vec3): Vec3 => add(a, b, -1);
const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a: Vec3, b: Vec3): Vec3 => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];
const norm = (a: Vec3) => Math.hypot(a[0], a[1], a[2]);
const unit = (a: Vec3): Vec3 => {
  const n = norm(a);
  return n > 1e-12 ? [a[0] / n, a[1] / n, a[2] / n] : [0, 0, 0];
};
/** A body-frame point (or direction) in the three.js frame. */
const vec = (p: readonly number[]): Vec3 => b2t(p[0]!, p[1]!, p[2]!);

const EPS = 1e-9;
/** An end of an outline thinner than this (in chords) is a sharp edge. */
const BLUNT = 1e-5;

class Builder {
  private readonly pos: number[] = [];
  private readonly nor: number[] = [];
  private readonly tex: number[] = [];
  private readonly idx: number[] = [];
  private readonly lines: number[] = [];

  private vertex(p: Vec3, n: Vec3, uv: P2): number {
    this.pos.push(...p);
    this.nor.push(...n);
    this.tex.push(...uv);
    return this.pos.length / 3 - 1;
  }
  /** One triangle, wound to face the way its normals point; degenerate ones are left out. */
  private tri(a: number, b: number, c: number): void {
    const at = (i: number): Vec3 => [this.pos[3 * i]!, this.pos[3 * i + 1]!, this.pos[3 * i + 2]!];
    const face = cross(sub(at(b), at(a)), sub(at(c), at(a)));
    if (norm(face) < 1e-14) return;
    let toward = 0;
    for (const i of [a, b, c])
      toward +=
        face[0] * this.nor[3 * i]! +
        face[1] * this.nor[3 * i + 1]! +
        face[2] * this.nor[3 * i + 2]!;
    if (toward >= 0) this.idx.push(a, b, c);
    else this.idx.push(a, c, b);
  }
  /** A band between two rows of points that pair up, with a normal and a texture coordinate per point. */
  band(
    a: readonly Vec3[],
    b: readonly Vec3[],
    na: readonly Vec3[],
    nb: readonly Vec3[],
    ta: readonly P2[],
    tb: readonly P2[],
  ): void {
    // prettier-ignore
    const ia = a.map((p, i) => this.vertex(p, na[i]!, ta[i]!));
    const ib = b.map((p, i) => this.vertex(p, nb[i]!, tb[i]!));
    for (let i = 0; i + 1 < a.length; i++) {
      this.tri(ia[i]!, ib[i]!, ib[i + 1]!);
      this.tri(ia[i]!, ib[i + 1]!, ia[i + 1]!);
    }
  }
  /** A flat band facing `n`. */
  flat(
    a: readonly Vec3[],
    b: readonly Vec3[],
    n: Vec3,
    ta: readonly P2[],
    tb: readonly P2[],
  ): void {
    // prettier-ignore
    const same = a.map(() => n);
    this.band(a, b, same, same, ta, tb);
  }
  line(pts: readonly Vec3[]): void {
    for (let i = 0; i + 1 < pts.length; i++)
      if (norm(sub(pts[i]!, pts[i + 1]!)) > EPS) this.lines.push(...pts[i]!, ...pts[i + 1]!);
  }
  done(): PartTriangles {
    const ok = [this.pos, this.nor, this.tex].every((v) => v.every(Number.isFinite));
    return ok && this.idx.length
      ? {
          positions: new Float32Array(this.pos),
          normals: new Float32Array(this.nor),
          uvs: new Float32Array(this.tex),
          index: new Uint32Array(this.idx),
          edges: new Float32Array(this.lines),
        }
      : EMPTY;
  }
}

const EMPTY: PartTriangles = {
  positions: new Float32Array(0),
  normals: new Float32Array(0),
  uvs: new Float32Array(0),
  index: new Uint32Array(0),
  edges: new Float32Array(0),
};

/** How far each point of a run is from its first, along the run. */
function lengths(pts: readonly (readonly number[])[]): number[] {
  let d = 0;
  return pts.map((p, i) => (d += i ? Math.hypot(...p.map((v, k) => v - pts[i - 1]![k]!)) : 0));
}

// ---------------------------------------------------------------- lofts

/** Points along each face. The grid is the one the server samples outlines on, so a full section is drawn from its own points. */
const FACE_POINTS = 41;

function sample(xs: readonly number[], ys: readonly number[], x: number): number {
  if (x <= xs[0]!) return ys[0]!;
  for (let i = 1; i < xs.length; i++)
    if (x <= xs[i]!) {
      const span = xs[i]! - xs[i - 1]!;
      const k = span > EPS ? (x - xs[i - 1]!) / span : 1;
      return ys[i - 1]! + (ys[i]! - ys[i - 1]!) * k;
    }
  return ys[ys.length - 1]!;
}

interface Section {
  upper: P2[];
  lower: P2[];
  to3: (p: P2) => Vec3;
  /** A section-plane direction in space. */
  dir: (p: P2) => Vec3;
}

type Panel = Extract<PartGeometry, { shape: "loft" | "rib" }>;

function section(
  s: Station,
  outline: Outline,
  inset: number,
  hinge?: { x: number; deflection_deg: number },
): Section | null {
  const le = vec(s.le);
  const aft = sub(vec(s.te), le);
  const chord = norm(aft);
  if (!(chord > 1e-6)) return null;
  const along = unit(aft);
  const up = vec(s.up);
  // `up` is longer than 1 at a mitred joint, and stretches the inset with the section, so skins stay parallel
  const d = inset / chord;
  let x0 = (s.x0 ?? 0) + d;
  let x1 = (s.x1 ?? 1) - d;
  if (x0 > x1) x0 = x1 = (x0 + x1) / 2;
  let place = (p: P2): P2 => p;
  if (hinge && hinge.deflection_deg) {
    const y =
      (sample(outline.x, outline.upper, hinge.x) + sample(outline.x, outline.lower, hinge.x)) / 2;
    const c = Math.cos((hinge.deflection_deg * Math.PI) / 180);
    const n = Math.sin((hinge.deflection_deg * Math.PI) / 180);
    place = ([px, py]) => {
      const [dx, dy] = [px - hinge.x, py - y];
      return [hinge.x + dx * c + dy * n, y - dx * n + dy * c];
    };
  }
  const upper: P2[] = [];
  const lower: P2[] = [];
  for (let i = 0; i < FACE_POINTS; i++) {
    const t = 0.5 * (1 - Math.cos((Math.PI * i) / (FACE_POINTS - 1)));
    const x = x0 + (x1 - x0) * t;
    const [u, l] = [sample(outline.x, outline.upper, x), sample(outline.x, outline.lower, x)];
    // where the section is thinner than the two insets, both faces meet in its middle
    const cut = Math.min(d, Math.max(0, (u - l) / 2));
    upper.push(place([x, u - cut]));
    lower.push(place([x, l + cut]));
  }
  return {
    upper,
    lower,
    to3: ([x, y]) => add(add(le, along, x * chord), up, y * chord),
    dir: ([x, y]) => add([along[0] * x, along[1] * x, along[2] * x], unit(up), y),
  };
}

/** Outward normals along a run of section points that goes from the trailing edge over the upper face to the leading edge and back below. */
function runNormals(run: readonly P2[]): P2[] {
  return run.map((_, i) => {
    let j = i;
    let k = i;
    // coincident neighbours (the nose is on both faces) carry no direction: look past them
    while (j > 0 && Math.hypot(run[i]![0] - run[j]![0], run[i]![1] - run[j]![1]) < BLUNT) j--;
    while (
      k < run.length - 1 &&
      Math.hypot(run[k]![0] - run[i]![0], run[k]![1] - run[i]![1]) < BLUNT
    )
      k++;
    const [tx, ty] = [run[k]![0] - run[j]![0], run[k]![1] - run[j]![1]];
    const n = Math.hypot(tx, ty) || 1;
    return [ty / n, -tx / n];
  });
}

const LAST = FACE_POINTS - 1;
const MIDDLE = LAST / 2;

/** A section in space: its two faces from the leading edge back, and the smooth runs of skin around it with their normals. */
interface Ring {
  upper: Vec3[];
  lower: Vec3[];
  runs: { pts: Vec3[]; ns: Vec3[] }[];
}

/** The rings at both stations of a panel, with matching runs, or null when a station cannot be drawn. */
function panelRings(
  g: Panel,
  outlines: Readonly<Record<string, Outline>>,
): { a: Ring; b: Ring; blunt: [boolean, boolean] } | null {
  const [oa, ob] = [outlines[g.a.outline], outlines[g.b.outline]];
  if (!oa || !ob) return null;
  const hinge = g.shape === "loft" ? g.hinge : undefined;
  const a = section(g.a, oa, g.inset_m ?? 0, hinge);
  const b = section(g.b, ob, g.inset_m ?? 0, hinge);
  if (!a || !b) return null;
  const isBlunt = (i: number) =>
    [a, b].some(
      ({ upper: u, lower: l }) => Math.hypot(u[i]![0] - l[i]![0], u[i]![1] - l[i]![1]) > BLUNT,
    );
  const blunt: [boolean, boolean] = [isBlunt(0), isBlunt(LAST)];
  const ring = (s: Section): Ring => {
    const back = [...s.upper].reverse();
    const runs = blunt[0] ? [back, s.lower] : [[...back, ...s.lower.slice(1)]];
    return {
      upper: s.upper.map(s.to3),
      lower: s.lower.map(s.to3),
      runs: runs.map((run) => ({ pts: run.map(s.to3), ns: runNormals(run).map(s.dir) })),
    };
  };
  return { a: ring(a), b: ring(b), blunt };
}

/** The ring a part of the way from `a` (0) to `b` (1): it lies on the skin between them. */
function ringAt(a: Ring, b: Ring, t: number): Ring {
  if (t <= 0) return a;
  if (t >= 1) return b;
  const mix = (p: readonly Vec3[], q: readonly Vec3[]) => p.map((v, i) => add(v, sub(q[i]!, v), t));
  return {
    upper: mix(a.upper, b.upper),
    lower: mix(a.lower, b.lower),
    runs: a.runs.map((r, i) => ({ pts: mix(r.pts, b.runs[i]!.pts), ns: mix(r.ns, b.runs[i]!.ns) })),
  };
}

const middle = (r: Ring): Vec3 => add(r.upper[MIDDLE]!, sub(r.lower[MIDDLE]!, r.upper[MIDDLE]!), 0.5); // prettier-ignore
const outline = (r: Ring): Vec3[] => [...[...r.upper].reverse(), ...r.lower, r.upper[LAST]!];

/** The place of a point in the plane of a ring: along its chord, and up from it. */
function inPlane(r: Ring): (p: Vec3) => P2 {
  const o = r.upper[0]!;
  const along = unit(sub(r.upper[LAST]!, o));
  const up = unit(sub(r.upper[MIDDLE]!, r.lower[MIDDLE]!));
  return (p) => [dot(sub(p, o), along), dot(sub(p, o), up)];
}

/**
 * The skin between two rings, the flat faces where its section is blunt, and the end faces asked for. `span` is where the rings are along
 * the panel, in metres. A `rib`'s texture runs along its chord; any other's runs along the span, and across it from the leading edge.
 */
function solid(
  out: Builder,
  a: Ring,
  b: Ring,
  blunt: readonly [boolean, boolean],
  close: readonly [boolean, boolean],
  span: readonly [number, number],
  rib = false,
): void {
  const [planeA, planeB] = [inPlane(a), inPlane(b)];
  const skin = (pts: readonly Vec3[], nose: number, s: number, plane: (p: Vec3) => P2): P2[] => {
    if (rib) return pts.map((p) => [plane(p)[0], s]);
    const d = lengths(pts);
    return d.map((v) => [s, v - d[nose]!]);
  };
  a.runs.forEach((ra, k) => {
    const rb = b.runs[k]!;
    // square to the line across the panel at each point, so a tapered or twisted skin is lit right
    const square = (ns: readonly Vec3[]) =>
      ns.map((n, i) => {
        const across = unit(sub(rb.pts[i]!, ra.pts[i]!));
        return unit(add(n, across, -dot(n, across)));
      });
    const nose = k ? 0 : LAST; // the first run ends at the leading edge or passes it there, the second starts there
    out.band(ra.pts, rb.pts, square(ra.ns), square(rb.ns), skin(ra.pts, nose, span[0], planeA), skin(rb.pts, nose, span[1], planeB)); // prettier-ignore
  });
  [0, LAST].forEach((i, k) => {
    if (!blunt[k]) return;
    const [ua, la, ub, lb] = [a.upper[i]!, a.lower[i]!, b.upper[i]!, b.lower[i]!];
    let n = unit(cross(sub(la, ua), sub(ub, ua)));
    if (!norm(n)) n = unit(cross(sub(lb, ub), sub(ub, ua)));
    if (dot(n, sub(ua, middle(a))) < 0) n = [-n[0], -n[1], -n[2]];
    out.flat([ua, la], [ub, lb], n, skin([ua, la], 0, span[0], planeA), skin([ub, lb], 0, span[1], planeB)); // prettier-ignore
  });
  const ends: [Ring, Ring][] = [
    [a, b],
    [b, a],
  ];
  ends.forEach(([r, other], k) => {
    if (!close[k]) return;
    let n = unit(cross(sub(r.upper[LAST]!, r.upper[0]!), sub(r.upper[MIDDLE]!, r.lower[MIDDLE]!)));
    if (dot(n, sub(middle(r), middle(other))) < 0) n = [-n[0], -n[1], -n[2]];
    const plane = k ? planeB : planeA;
    if (norm(n)) out.flat(r.upper, r.lower, n, r.upper.map(plane), r.lower.map(plane));
  });
}

/** How far from each end of a panel (as fractions of its span) an inset part stops, so its end face is not in the plane of its cover's. */
function endGaps(g: Panel, a: Ring, b: Ring): [number, number] {
  const gap = Math.min(0.25, (g.inset_m ?? 0) / Math.max(1e-6, norm(sub(middle(b), middle(a)))));
  return [g.a.joined ? 0 : gap, g.b.joined ? 0 : gap];
}

function loft(
  out: Builder,
  g: Extract<PartGeometry, { shape: "loft" }>,
  outlines: Readonly<Record<string, Outline>>,
): void {
  const p = panelRings(g, outlines);
  if (!p) return;
  const [ga, gb] = endGaps(g, p.a, p.b);
  const [a, b] = [ringAt(p.a, p.b, ga), ringAt(p.a, p.b, 1 - gb)];
  const span = norm(sub(middle(p.b), middle(p.a)));
  solid(out, a, b, p.blunt, [!g.a.joined, !g.b.joined], [ga * span, (1 - gb) * span]);
  // the lines: both sections, and the edges that run along the panel
  out.line(outline(a));
  out.line(outline(b));
  [0, LAST].forEach((i, k) => {
    out.line([a.upper[i]!, b.upper[i]!]);
    if (p.blunt[k]) out.line([a.lower[i]!, b.lower[i]!]);
  });
}

/** Every rib of a panel: slices of the loft between its stations, each with one line around the middle of its rim. */
function ribs(
  out: Builder,
  g: Extract<PartGeometry, { shape: "rib" }>,
  outlines: Readonly<Record<string, Outline>>,
): void {
  const p = panelRings(g, outlines);
  if (!p) return;
  const span = norm(sub(middle(p.b), middle(p.a)));
  if (!(span > 1e-6) || !(g.thickness_m > 0)) return;
  const [ga, gb] = endGaps(g, p.a, p.b);
  const half = Math.min((1 - ga - gb) / 2, g.thickness_m / 2 / span);
  for (const at of g.at) {
    const t = Math.max(ga + half, Math.min(1 - gb - half, at));
    solid(out, ringAt(p.a, p.b, t - half), ringAt(p.a, p.b, t + half), p.blunt, [true, true], [0, g.thickness_m], true); // prettier-ignore
    out.line(outline(ringAt(p.a, p.b, t)));
  }
}

// ---------------------------------------------------------------- bars and pods

const ROUND_SIDES = 24;

function bar(out: Builder, g: Extract<PartGeometry, { shape: "bar" }>): void {
  const [start, end] = [vec(g.start), vec(g.end)];
  const axis = unit(sub(end, start));
  if (!norm(axis) || !(g.width_m > 0) || !(g.height_m > 0)) return;
  let up = vec(g.up);
  up = unit(add(up, axis, -dot(up, axis)));
  if (!norm(up)) return;
  const side = cross(axis, up);
  const at = (o: Vec3, [x, y]: P2): Vec3 => add(add(o, side, x), up, y);
  const dir = ([x, y]: P2): Vec3 => unit(at([0, 0, 0], [x, y]));

  /** The section shrunk by `wall`, as runs of points that share a smooth face, with outward normals. */
  const runs = (wall: number): { pts: P2[]; ns: P2[] }[] => {
    const [w, h] = [g.width_m / 2 - wall, g.height_m / 2 - wall];
    if (g.section === "round") {
      const turn = Array.from({ length: ROUND_SIDES + 1 }, (_, i): P2 => {
        const t = (2 * Math.PI * (i % ROUND_SIDES)) / ROUND_SIDES;
        return [Math.cos(t), Math.sin(t)];
      });
      return [{ pts: turn.map(([x, y]) => [x * w, y * h]), ns: turn }];
    }
    const c: P2[] = [
      [w, -h],
      [w, h],
      [-w, h],
      [-w, -h],
    ];
    const n: P2[] = [
      [1, 0],
      [0, 1],
      [-1, 0],
      [0, -1],
    ];
    return c.map((p, i) => ({ pts: [p, c[(i + 1) % 4]!], ns: [n[i]!, n[i]!] }));
  };
  const wall = g.wall_thickness_m ?? 0;
  const hollow = wall > 0 && wall < Math.min(g.width_m, g.height_m) / 2;
  const outer = runs(0);
  const inner = runs(hollow ? wall : Math.min(g.width_m, g.height_m) / 2);
  const length = norm(sub(end, start));
  let around = 0; // the faces of a square section follow each other round it
  outer.forEach(({ pts, ns }, i) => {
    const d = lengths(pts);
    const [ta, tb] = [0, length].map((u) => d.map((v): P2 => [u, around + v])) as [P2[], P2[]];
    around += d.at(-1)!;
    const [pa, pb] = [pts.map((p) => at(start, p)), pts.map((p) => at(end, p))];
    const n = ns.map(dir);
    out.band(pa, pb, n, n, ta, tb);
    const bore = inner[i]!.pts;
    if (hollow) {
      const into = n.map((v): Vec3 => [-v[0], -v[1], -v[2]]);
      out.band(bore.map((p) => at(start, p)), bore.map((p) => at(end, p)), into, into, ta, tb); // prettier-ignore
    }
    out.flat(pa, bore.map((p) => at(start, p)), [-axis[0], -axis[1], -axis[2]], pts, bore); // prettier-ignore
    out.flat(pb, bore.map((p) => at(end, p)), axis, pts, bore); // prettier-ignore
    if (g.section === "rect") {
      out.line(pa);
      out.line(pb);
      out.line([pa[0]!, pb[0]!]);
    }
  });
}

function ellipsoid(out: Builder, centre: Vec3, axis: Vec3, a: number, r: number): void {
  if (!(a > 0) || !(r > 0) || !norm(axis)) return;
  const u = unit(axis);
  const v = unit(cross(u, Math.abs(u[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0]));
  const w = cross(u, v);
  const [rings, sides] = [24, 32];
  const ring = (i: number) => {
    const t = (Math.PI * i) / rings;
    const [x, y] = [Math.cos(t), i % rings ? Math.sin(t) : 0];
    const pts: Vec3[] = [];
    const ns: Vec3[] = [];
    for (let j = 0; j <= sides; j++) {
      const s = (2 * Math.PI * (j % sides)) / sides;
      const round = add([v[0] * Math.cos(s), v[1] * Math.cos(s), v[2] * Math.cos(s)], w, Math.sin(s)); // prettier-ignore
      pts.push(add(add(centre, u, a * x), round, r * y));
      ns.push(unit(add([(u[0] * x) / a, (u[1] * x) / a, (u[2] * x) / a], round, y / r)));
    }
    return { pts, ns };
  };
  const all = Array.from({ length: rings + 1 }, (_, i) => ring(i));
  const along = lengths(all.map((q) => q.pts[0]!));
  const tex = (i: number) =>
    all[i]!.pts.map((_, j): P2 => [along[i]!, (2 * Math.PI * r * j) / sides]);
  for (let i = 0; i < rings; i++) {
    const [p, q] = [all[i]!, all[i + 1]!];
    out.band(p.pts, q.pts, p.ns, q.ns, tex(i), tex(i + 1));
  }
}

/** A part's triangles (wound outward) and lines. Nothing at all for a shape that cannot be drawn. */
export function partGeometry(
  g: PartGeometry,
  outlines: Readonly<Record<string, Outline>>,
): PartTriangles {
  const out = new Builder();
  if (g.shape === "loft") loft(out, g, outlines);
  else if (g.shape === "rib") ribs(out, g, outlines);
  else if (g.shape === "bar") bar(out, g);
  else if (g.shape === "sphere") ellipsoid(out, vec(g.center), [1, 0, 0], g.radius_m, g.radius_m);
  else if (g.shape === "ellipsoid")
    ellipsoid(out, vec(g.center), vec(g.axis), g.length_m / 2, g.diameter_m / 2);
  return out.done();
}
