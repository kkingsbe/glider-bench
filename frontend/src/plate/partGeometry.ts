// The shapes of an airframe part as triangles and outline edges, in the three.js frame. Pure: no scene, no materials.
// Every shape is built from its own corners, so a hard edge stays hard and a curved skin is smooth.

import { b2t } from "./frames";
import type { Outline, PartGeometry, Station, Vec3 } from "./types";

export interface PartTriangles {
  positions: Float32Array;
  normals: Float32Array;
  index: Uint32Array;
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
  private readonly idx: number[] = [];
  private readonly lines: number[] = [];

  private vertex(p: Vec3, n: Vec3): number {
    this.pos.push(...p);
    this.nor.push(...n);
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
  /** A band between two rows of points that pair up, with a normal per point. */
  band(a: readonly Vec3[], b: readonly Vec3[], na: readonly Vec3[], nb: readonly Vec3[]): void {
    const ia = a.map((p, i) => this.vertex(p, na[i]!));
    const ib = b.map((p, i) => this.vertex(p, nb[i]!));
    for (let i = 0; i + 1 < a.length; i++) {
      this.tri(ia[i]!, ib[i]!, ib[i + 1]!);
      this.tri(ia[i]!, ib[i + 1]!, ia[i + 1]!);
    }
  }
  /** A flat band facing `n`. */
  flat(a: readonly Vec3[], b: readonly Vec3[], n: Vec3): void {
    const same = a.map(() => n);
    this.band(a, b, same, same);
  }
  line(pts: readonly Vec3[]): void {
    for (let i = 0; i + 1 < pts.length; i++)
      if (norm(sub(pts[i]!, pts[i + 1]!)) > EPS) this.lines.push(...pts[i]!, ...pts[i + 1]!);
  }
  done(): PartTriangles {
    const ok = this.pos.every(Number.isFinite) && this.nor.every(Number.isFinite);
    return ok && this.idx.length
      ? {
          positions: new Float32Array(this.pos),
          normals: new Float32Array(this.nor),
          index: new Uint32Array(this.idx),
          edges: new Float32Array(this.lines),
        }
      : EMPTY;
  }
}

const EMPTY: PartTriangles = {
  positions: new Float32Array(0),
  normals: new Float32Array(0),
  index: new Uint32Array(0),
  edges: new Float32Array(0),
};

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

function section(
  s: Station,
  outline: Outline,
  hinge: { x: number; deflection_deg: number } | undefined,
): Section | null {
  const le = vec(s.le);
  const aft = sub(vec(s.te), le);
  const chord = norm(aft);
  if (!(chord > 1e-6)) return null;
  const along = unit(aft);
  const up = vec(s.up);
  const x0 = s.x0 ?? 0;
  const x1 = s.x1 ?? 1;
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
  const face = (ys: readonly number[]): P2[] =>
    Array.from({ length: FACE_POINTS }, (_, i) => {
      const t = 0.5 * (1 - Math.cos((Math.PI * i) / (FACE_POINTS - 1)));
      const x = x0 + (x1 - x0) * t;
      return place([x, sample(outline.x, ys, x)]);
    });
  return {
    upper: face(outline.upper),
    lower: face(outline.lower),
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

const gap = (s: Section, i: number) =>
  Math.hypot(s.upper[i]![0] - s.lower[i]![0], s.upper[i]![1] - s.lower[i]![1]);

function loft(
  out: Builder,
  g: Extract<PartGeometry, { shape: "loft" }>,
  outlines: Readonly<Record<string, Outline>>,
): void {
  const [oa, ob] = [outlines[g.a.outline], outlines[g.b.outline]];
  if (!oa || !ob) return;
  const a = section(g.a, oa, g.hinge);
  const b = section(g.b, ob, g.hinge);
  if (!a || !b) return;
  const last = FACE_POINTS - 1;
  const rows = (s: Section, run: readonly P2[]) => run.map(s.to3);

  const skin = (ra: readonly P2[], rb: readonly P2[]) => {
    const [pa, pb] = [rows(a, ra), rows(b, rb)];
    const normals = (s: Section, run: readonly P2[]) =>
      runNormals(run).map((n, i) => {
        // square to the line across the panel here, so a tapered or twisted skin is lit right
        const across = unit(sub(pb[i]!, pa[i]!));
        const d = s.dir(n);
        return unit(add(d, across, -dot(d, across)));
      });
    out.band(pa, pb, normals(a, ra), normals(b, rb));
  };
  const back = (s: Section) => [...s.upper].reverse();
  const bluntNose = Math.max(gap(a, 0), gap(b, 0)) > BLUNT;
  if (bluntNose) {
    skin(back(a), back(b));
    skin(a.lower, b.lower);
  } else skin([...back(a), ...a.lower.slice(1)], [...back(b), ...b.lower.slice(1)]);

  // the flat faces where the section is blunt or cut short
  const middle = (s: Section) => s.to3([(s.upper[20]![0] + s.lower[20]![0]) / 2, (s.upper[20]![1] + s.lower[20]![1]) / 2]); // prettier-ignore
  for (const i of [0, last]) {
    if (Math.max(gap(a, i), gap(b, i)) <= BLUNT) continue;
    const [ua, la, ub, lb] = [a.to3(a.upper[i]!), a.to3(a.lower[i]!), b.to3(b.upper[i]!), b.to3(b.lower[i]!)]; // prettier-ignore
    let n = unit(cross(sub(la, ua), sub(ub, ua)));
    if (dot(n, sub(ua, middle(a))) < 0) n = [-n[0], -n[1], -n[2]];
    out.flat([ua, la], [ub, lb], n);
  }

  // the end faces, and the lines: both sections, and the edges that run along the panel
  const ends: [Section, Section, Station][] = [
    [a, b, g.a],
    [b, a, g.b],
  ];
  for (const [s, other, station] of ends) {
    const [u, l] = [rows(s, s.upper), rows(s, s.lower)];
    if (!station.joined) {
      const away = sub(middle(s), middle(other));
      let n = unit(cross(sub(s.to3([1, 0]), s.to3([0, 0])), vec(station.up)));
      if (dot(n, away) < 0) n = [-n[0], -n[1], -n[2]];
      out.flat(u, l, n);
    }
    out.line([...[...u].reverse(), ...l, u[last]!]);
  }
  for (const i of [0, last])
    for (const face of ["upper", "lower"] as const) {
      if (face === "lower" && Math.max(gap(a, i), gap(b, i)) <= BLUNT) continue;
      out.line([a.to3(a[face][i]!), b.to3(b[face][i]!)]);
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
  outer.forEach(({ pts, ns }, i) => {
    const [pa, pb] = [pts.map((p) => at(start, p)), pts.map((p) => at(end, p))];
    const n = ns.map(dir);
    out.band(pa, pb, n, n);
    const bore = inner[i]!.pts;
    if (hollow) {
      const into = n.map((v): Vec3 => [-v[0], -v[1], -v[2]]);
      out.band(bore.map((p) => at(start, p)), bore.map((p) => at(end, p)), into, into); // prettier-ignore
    }
    out.flat(pa, bore.map((p) => at(start, p)), [-axis[0], -axis[1], -axis[2]]); // prettier-ignore
    out.flat(pb, bore.map((p) => at(end, p)), axis); // prettier-ignore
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
  for (let i = 0; i < rings; i++) {
    const [p, q] = [ring(i), ring(i + 1)];
    out.band(p.pts, q.pts, p.ns, q.ns);
  }
}

/** A part's triangles (wound outward) and lines. Nothing at all for a shape that cannot be drawn. */
export function partGeometry(
  g: PartGeometry,
  outlines: Readonly<Record<string, Outline>>,
): PartTriangles {
  const out = new Builder();
  if (g.shape === "loft") loft(out, g, outlines);
  else if (g.shape === "bar") bar(out, g);
  else if (g.shape === "ellipsoid")
    ellipsoid(out, vec(g.center), vec(g.axis), g.length_m / 2, g.diameter_m / 2);
  return out.done();
}
