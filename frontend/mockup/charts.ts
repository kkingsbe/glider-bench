/** The two charts as the app has them now. */
import {
  costDots,
  improvementLines,
  logAxis,
  tickText,
  type Dot,
  type Point,
} from "../src/compare/chartData";
import {
  frameOf,
  HEIGHT,
  models,
  refLines,
  textWidth,
  type Frame,
  type RefLine,
} from "../src/compare/frame";
import { dotSpots, spread, wrapText, type Box } from "../src/compare/labels";
import { columnsOf, measuresOf, type Measure } from "../src/compare/view";
import type { Cell } from "../src/compare/types";
import { paretoFront } from "./charts-pareto";
import { h, keepFocus, svg } from "./dom";
import { runsOf, type Scene, type Store } from "./state";
import "./charts.css";

const MEASURES: Record<Measure, { label: string; axis: string; what: string }> = {
  time: { label: "Time", axis: "Time per run", what: "time" },
  tokens: { label: "Tokens", axis: "Tokens per run", what: "tokens" },
  usd: { label: "Cost", axis: "Cost per run", what: "cost" },
};

/** Where the distance axis has its title, over the ruler. */
const TITLE = { x0: 26, y0: 4, x1: 136, y1: 19 };

/** The distance axis, the plate's striped ruler stood on end, and the lines both charts share. */
function axis(f: Frame, maxM: number, refs: readonly RefLine[]): SVGElement[] {
  return [
    ...Array.from({ length: maxM / 5 }, (_, i) =>
      svg("rect", {
        class: i % 2 ? "gap" : "block",
        x: f.x0 - 10,
        y: f.y(i * 5 + 5),
        width: 4,
        height: f.y(0) - f.y(5),
      }),
    ),
    ...Array.from({ length: Math.floor(maxM / 10) + 1 }, (_, i) =>
      svg(
        "g",
        {},
        svg("line", {
          class: i ? "grid" : "base",
          x1: f.x0,
          x2: f.x1,
          y1: f.y(i * 10),
          y2: f.y(i * 10),
        }),
        svg(
          "text",
          { class: "tick", x: f.x0 - 16, y: f.y(i * 10) + 4, "text-anchor": "end" },
          i * 10,
        ),
      ),
    ),
    svg("text", { class: "title", x: TITLE.x0, y: TITLE.y0 + 11 }, "Distance flown (m)"),
    ...refs.map((r) => svg("line", { class: "refline", x1: f.x0, x2: f.x1, y1: r.y, y2: r.y })),
  ];
}

/** Drawn after everything else, so lines pass behind the words. */
const refNames = (refs: readonly RefLine[]) =>
  refs.map((r) => svg("text", { class: "halo", x: r.spot.x0, y: r.spot.y0 + 11 }, r.label));

/** A setup's marks, which carry the highlight both ways. */
const markOf = (setup: string, bright: boolean, ...children: (SVGElement | false)[]) =>
  svg("g", { "data-mg": setup, class: bright ? "mark bright" : "mark" }, ...children);

const path = (ps: readonly Point[]) =>
  `M${ps.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join("L")}`;

const figureOf = {
  time: (r: { wall_s: number | null }) => r.wall_s,
  tokens: (r: { tokens: number | null }) => r.tokens,
  usd: (r: { usd: number | null }) => r.usd,
};

const cellOf = (scene: Scene, setup: string): Cell =>
  scene.rows.find((r) => r.setup === setup)!.cells[scene.sorted]!;

const meet = (a: Box, b: Box) =>
  Math.max(0, Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0)) *
  Math.max(0, Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0));
const covered = (a: Box, taken: readonly Box[]) => taken.reduce((sum, t) => sum + meet(a, t), 0);
const square = (x: number, y: number, r: number): Box => ({
  x0: x - r,
  y0: y - r,
  x1: x + r,
  y1: y + r,
});

/** How far a point is from a box, px. */
const gap = (p: { cx: number; cy: number }, b: Box) =>
  Math.hypot(Math.max(b.x0 - p.cx, 0, p.cx - b.x1), Math.max(b.y0 - p.cy, 0, p.cy - b.y1));

/** Beside, over and under a point, then further off; those further off get a tie. */
const spotsFor = (x: number, y: number, w: number, h: number): Box[] => [
  ...dotSpots(x, y, w, h),
  ...[24, 44, 66, 90].flatMap((d) =>
    [
      [x + d, y - d / 2 - h],
      [x - d - w, y - d / 2 - h],
      [x + d, y + d / 2],
      [x - d - w, y + d / 2],
      [x - w / 2, y - d - 40 - h],
      [x - w / 2, y + d],
    ].map(([x0, y0]) => ({ x0: x0!, y0: y0!, x1: x0! + w, y1: y0! + h })),
  ),
];

function costChart(scene: Scene, measure: Measure, width: number) {
  const { rows, sorted, scaleEnd: maxM, marked } = scene;
  const column = scene.column!;
  const { dots } = costDots(rows, sorted, measure);
  const f = frameOf(width, 20, maxM);
  // Each repeat run with the figure recorded; a setup with one run is its own point.
  const singles = (d: Dot) => {
    const runs = runsOf(cellOf(scene, d.setup));
    if (runs.length < 2) return [];
    return runs.flatMap((r) => {
      const v = figureOf[measure](r);
      return v !== null && v > 0 ? [{ v, y: r.score_m, valid: r.valid }] : [];
    });
  };
  const scale = logAxis(
    dots.flatMap((d) => [d.x, ...singles(d).map((r) => r.v)]),
    measure,
  );
  const x = (v: number) =>
    f.x0 + (Math.log(v / scale.lo) / Math.log(scale.hi / scale.lo)) * (f.x1 - f.x0);
  const ticks: number[] = [];
  for (const t of scale.ticks) {
    const far = ticks.length === 0 || x(t) - x(ticks.at(-1)!) >= 56;
    if (far && x(t) <= f.x1 - 14) ticks.push(t);
  }

  const front = paretoFront(dots);
  const onFront = new Set(front.map((d) => d.setup));
  const steps = front.flatMap((d, i): Point[] => {
    const here: Point = [x(d.x), f.y(d.y)];
    return i ? [[here[0], f.y(front[i - 1]!.y)], here] : [here];
  });
  if (steps.length) steps.push([f.x1, steps.at(-1)![1]]);

  const at = dots.map((d) => ({
    ...d,
    cx: x(d.x),
    cy: f.y(d.y),
    runs: singles(d).map((r) => ({ cx: x(r.v), cy: f.y(r.y), valid: r.valid })),
  }));

  // What no name may cover: every average, the other names, and the axis title.
  const hard: Box[] = [TITLE, ...at.map((d) => square(d.cx, d.cy, 6))];
  // What a name had better not cover.
  const soft: Box[] = [
    ...along(steps),
    ...at.flatMap((d) => d.runs.map((r) => square(r.cx, r.cy, 3))),
  ];
  const refs = refLines(column, f, [...hard, ...soft]);
  hard.push(...refs.map((r) => r.spot));
  const inside = (b: Box) => b.x0 >= f.x0 - 4 && b.x1 <= width - 3 && b.y0 >= 1 && b.y1 <= f.y1 - 2;

  // Names on the line first, the best of them first; then the rest, where there is room.
  const order = [
    ...at.filter((d) => onFront.has(d.setup)).sort((a, b) => b.y - a.y),
    ...at.filter((d) => !onFront.has(d.setup)),
  ];
  const names = new Map<string, { words: string[]; spot: Box; shown: boolean }>();
  for (const d of order) {
    const words = wrapText(d.name, width < 520 ? 120 : 210, textWidth);
    const w = Math.max(...words.map(textWidth));
    const spots = spotsFor(d.cx, d.cy, w, 14 * words.length).filter(inside);
    // A grey model is named beside its own point or not at all; one on the line may stand further off.
    const near = onFront.has(d.setup)
      ? spots
      : spots.filter((b) => meet(b, square(d.cx, d.cy, 18)) > 0);
    let best: Box | null = null;
    let cost = Infinity;
    near.forEach((b, i) => {
      if (covered(b, hard) > 0) return;
      // A name has to be nearer its own point than another's, or it reads as the other model's.
      const own = gap(d, b);
      const rival = Math.min(Infinity, ...at.filter((o) => o !== d).map((o) => gap(o, b)));
      if (own <= 12 && rival < own + 2) return;
      const c = covered(b, soft) + i * 6 + (rival < 8 ? 200 : 0);
      if (c < cost) [best, cost] = [b, c];
    });
    const shown = best !== null;
    // With no room, the place it takes when its model is marked: as little over others as can be.
    const spot: Box =
      best ??
      spots.reduce((a, b) => (covered(b, hard) < covered(a, hard) ? b : a), spots[0]!) ??
      square(d.cx, d.cy, 1);
    if (shown) hard.push(spot);
    names.set(d.setup, { words, spot, shown });
  }
  // The marked model is always named; a name it would cover gives way meanwhile.
  const mine = marked !== null ? names.get(marked) : undefined;
  if (mine && !mine.shown) {
    mine.shown = true;
    for (const [setup, n] of names)
      if (setup !== marked && meet(n.spot, mine.spot) > 0) n.shown = false;
  }

  const group = (d: (typeof at)[number]) => {
    const isMarked = d.setup === marked;
    const name = names.get(d.setup)!;
    const b = name.spot;
    const nx = Math.min(b.x1, Math.max(b.x0, d.cx));
    const ny = Math.min(b.y1, Math.max(b.y0, d.cy));
    const away = Math.hypot(nx - d.cx, ny - d.cy);
    const pm = isMarked ? cellOf(scene, d.setup).plus_minus_m : null;
    // A flat band, as on the field: the chart's lines are steps and joins, so it can't be taken for one.
    const band =
      pm !== null && pm > 0
        ? { top: f.y(Math.min(maxM, d.y + pm)), foot: f.y(Math.max(0, d.y - pm)) }
        : null;
    return markOf(
      d.setup,
      isMarked || onFront.has(d.setup),
      band !== null &&
        svg("rect", {
          class: "interval",
          x: d.cx - 5,
          y: band.top,
          width: 10,
          height: band.foot - band.top,
        }),
      ...d.runs.map((r) =>
        svg("line", {
          class: r.valid ? "join" : "join invalid",
          x1: d.cx,
          y1: d.cy,
          x2: r.cx,
          y2: r.valid ? r.cy : f.y1 + 4.5,
        }),
      ),
      ...d.runs.map((r) =>
        r.valid
          ? svg("circle", { class: "one", cx: r.cx, cy: r.cy, r: 2.5 })
          : svg("path", {
              class: "oneinvalid",
              // Under the axis: a run with no design stays apart from an average that is 0 too.
              d: `M${r.cx - 2.5} ${f.y1 + 2}l5 5m0-5l-5 5`,
            }),
      ),
      svg("circle", { class: "avg", cx: d.cx, cy: d.cy, r: 5 }),
      isMarked && svg("circle", { class: "ring", cx: d.cx, cy: d.cy, r: 8.5 }),
      name.shown &&
        away > 12 &&
        svg("line", {
          class: "tie",
          x1: d.cx + ((nx - d.cx) / away) * 7,
          y1: d.cy + ((ny - d.cy) / away) * 7,
          x2: nx,
          y2: ny,
        }),
      ...(name.shown
        ? name.words.map((w, k) =>
            svg("text", { class: "who halo", x: b.x0, y: b.y0 + 11 + 14 * k }, w),
          )
        : []),
      svg("circle", { class: "hit", cx: d.cx, cy: d.cy, r: 5 }),
    );
  };
  // The marked model over the line's models over the rest.
  const layer = (d: { setup: string }) => (d.setup === marked ? 2 : onFront.has(d.setup) ? 1 : 0);

  return [
    ...axis(f, maxM, refs),
    ...ticks.map((t) =>
      svg(
        "g",
        {},
        svg("line", { class: "base", x1: x(t), x2: x(t), y1: f.y1, y2: f.y1 + 4 }),
        svg(
          "text",
          { class: "tick", x: x(t), y: f.y1 + 17, "text-anchor": "middle" },
          tickText(t, measure),
        ),
      ),
    ),
    svg(
      "text",
      { x: (f.x0 + f.x1) / 2, y: HEIGHT - 12, "text-anchor": "middle" },
      MEASURES[measure].axis,
    ),
    ...(steps.length ? [svg("path", { class: "front", pathLength: 1, d: path(steps) })] : []),
    ...[...at].sort((a, b) => layer(a) - layer(b)).map(group),
    ...refNames(refs),
  ];
}

/** Boxes along a line, for names to keep clear of. */
function along(points: readonly Point[]): Box[] {
  return points.slice(1).flatMap(([x1, y1], i) => {
    const [x0, y0] = points[i]!;
    const n = Math.ceil(Math.abs(x1 - x0) / 10) + 1;
    return Array.from({ length: n }, (_, k) => {
      const x = x0 + ((x1 - x0) * k) / n;
      const y = y0 + ((y1 - y0) * k) / n;
      return { x0: x - 6, x1: x + 6, y0: y - 4, y1: y + 4 };
    });
  });
}

/** Each repeat run's own curve of the marked model, built as the average's is. */
function runCurves(cell: Cell): { flown: Point[]; held: Point[] }[] {
  const runs = runsOf(cell);
  if (runs.length < 2) return [];
  return runs.flatMap((r) => {
    if (!r.curve?.length) return [];
    const at = (flying: boolean) =>
      r.curve!.filter((p) => p.flying === flying).map((p): Point => [p.flights, p.score_m]);
    const flown = at(true);
    const after = at(false);
    const last = r.flights_used ?? 0;
    if (after.length && last > (flown.at(-1)?.[0] ?? 0)) flown.push([last, r.score_m]);
    const from = flown.at(-1);
    return [{ flown, held: after.length && from ? [from, ...after] : after }];
  });
}

/** The held-out score of the design each model held after so many test flights. */
function improvementChart(scene: Scene, width: number) {
  const { rows, sorted, scaleEnd: maxM, marked } = scene;
  const column = scene.column!;
  const { lines } = improvementLines(rows, sorted);
  const names = Math.max(...lines.map((l) => textWidth(l.name)));
  const right = Math.min(names + 26, width * 0.36);
  const f = frameOf(width, right, maxM);
  const singles =
    marked && lines.some((l) => l.setup === marked) ? runCurves(cellOf(scene, marked)) : [];
  const budget = Math.max(
    ...[...lines, ...singles].flatMap((l) => [...l.flown, ...l.held].map((p) => p[0])),
  );
  const x = (flights: number) => f.x0 + 4 + (flights / budget) * (f.x1 - f.x0 - 8);
  const place = (ps: Point[]) => ps.map(([a, b]): Point => [x(a), f.y(b)]);
  const drawn = lines.map((l) => {
    const flown = place(l.flown);
    const held = place(l.held);
    return { ...l, flown, held, end: [...flown, ...held].at(-1)! };
  });
  const words = lines.map((l) => wrapText(l.name, right - 24, textWidth));
  const ys = spread(
    drawn.map((l, i) => ({ y: l.end[1], h: 4 + 13 * words[i]!.length })),
    0,
    f.y1 + 12,
  );
  const marks = drawn.map((l, i) => ({ ...l, words: words[i]!, labelY: ys[i]! }));
  const refs = refLines(column, f, [
    TITLE,
    ...drawn.flatMap((l) => [...along(l.flown), ...along(l.held)]),
  ]);
  const end = f.x1 - 4;
  return [
    ...axis(f, maxM, refs),
    ...Array.from({ length: Math.floor(budget / 5) + 1 }, (_, i) =>
      svg("text", { class: "tick", x: x(i * 5), y: f.y1 + 17, "text-anchor": "middle" }, i * 5),
    ),
    svg("text", { x: (f.x0 + f.x1) / 2, y: HEIGHT - 12, "text-anchor": "middle" }, "Test flights"),
    // The leader comes first in the table and is drawn last, over the others; the marked one over all.
    ...[...marks]
      .reverse()
      .sort((a, b) => Number(a.setup === marked) - Number(b.setup === marked))
      .map((l) =>
        markOf(
          l.setup,
          l.setup === marked,
          ...(l.setup === marked ? singles : []).flatMap((one) => {
            const flown = place(one.flown);
            const held = place(one.held);
            return [
              ...(flown.length > 1
                ? [svg("path", { class: "onerun", pathLength: 1, d: path(flown) })]
                : []),
              ...(held.length > 1 ? [svg("path", { class: "onerun after", d: path(held) })] : []),
            ];
          }),
          l.flown.length > 1 && svg("path", { class: "flown", pathLength: 1, d: path(l.flown) }),
          l.held.length > 1 && svg("path", { class: "held", d: path(l.held) }),
          ...l.flown.map(([cx, cy]) => svg("circle", { class: "avg", cx, cy, r: 2.5 })),
          svg("path", {
            class: "tie",
            d: `M${l.end[0] + 2} ${l.end[1]}H${end + 2}L${end + 14} ${l.labelY}`,
          }),
          ...l.words.map((w, k) =>
            svg(
              "text",
              { class: "who", x: end + 18, y: l.labelY + 4 + 13 * (k - (l.words.length - 1) / 2) },
              w,
            ),
          ),
          svg("path", { class: "hit", d: path([...l.flown, ...l.held]) }),
        ),
      ),
    ...refNames(refs),
  ];
}

interface Chart {
  kind: "cost" | "improvement";
  title: string;
  label: string;
  controls?: HTMLElement;
  note: string;
  draw: ((width: number) => SVGElement[]) | null;
}

export function mountCharts(host: HTMLElement, store: Store): void {
  const root = h("div", { class: "cmp-charts" });
  host.append(root);
  let measure: Measure = (new URLSearchParams(location.search).get("x") as Measure) ?? "time";
  let pictures: { holder: HTMLElement; chart: Chart; width: number }[] = [];

  /** Pointing puts the others back; which is marked is drawn in. */
  const mark = ({ pointed }: Scene) => {
    for (const svgEl of root.querySelectorAll("svg")) {
      const marks = [...svgEl.querySelectorAll<SVGElement>("[data-mg]")];
      // It counts only if the chart shows it.
      const lit = marks.some((m) => m.dataset.mg === pointed) ? pointed : null;
      for (const m of marks) m.classList.toggle("faded", lit !== null && lit !== m.dataset.mg);
    }
  };
  let drawnMark: string | null = null;

  /** Where each model's average is seen on the distance chart, mid-move or not, from its corner. */
  const places = () => {
    const chart = root.querySelector("[data-kind=cost] svg");
    const corner = chart?.getBoundingClientRect();
    return new Map(
      [...(chart?.querySelectorAll<SVGGElement>("g[data-mg]") ?? [])].map((g) => {
        const dot = g.querySelector(".avg")!.getBoundingClientRect();
        return [g.dataset.mg!, [dot.x - corner!.x, dot.y - corner!.y] as Point];
      }),
    );
  };

  /** A model goes from where it was to where it is; one that wasn't there comes in. */
  const travel = (was: ReadonlyMap<string, Point>) => {
    const now = places();
    for (const g of root.querySelectorAll<SVGGElement>("[data-kind=cost] g[data-mg]")) {
      const from = was.get(g.dataset.mg!);
      const to = now.get(g.dataset.mg!)!;
      g.animate(
        from
          ? [
              { transform: `translate(${from[0] - to[0]}px, ${from[1] - to[1]}px)` },
              { transform: "translate(0px, 0px)" },
            ]
          : [{ opacity: 0 }, { opacity: 1 }],
        { duration: 600, easing: "cubic-bezier(0.16, 1, 0.3, 1)" },
      );
    }
  };

  const paint = (p: (typeof pictures)[number]) => {
    const width = p.holder.clientWidth;
    if (width === p.width) return;
    p.width = width;
    // A redraw for a resize or the marked model draws nothing again.
    p.holder.classList.remove("fresh");
    drawnMark = store.get().marked;
    if (!p.chart.draw || width <= 0) return p.holder.replaceChildren();
    p.holder.replaceChildren(
      svg(
        "svg",
        { width, height: HEIGHT, role: "img", "aria-label": p.chart.label },
        ...p.chart.draw(width),
      ),
    );
    mark(store.get());
  };
  const resize = new ResizeObserver(() => pictures.forEach(paint));

  /** `moved`: the view or the measure changed, so the chart follows. */
  const build = (moved: boolean) => {
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const was = moved && !still ? places() : null;
    const scene = store.get();
    const { rows, sorted, column, edition, view } = scene;
    resize.disconnect();
    pictures = [];
    if (!column || !rows.some((r) => r.cells[sorted])) return root.replaceChildren();

    const charts: Chart[] = [];
    const improvement: Chart[] = [];
    if (view.mode !== "one_shot") {
      const { lines, missing } = improvementLines(rows, sorted);
      improvement.push({
        kind: "improvement",
        title: `${column.label}: improvement by test flights`,
        label: `Distance by number of test flights, ${column.label}, ${models(lines.length)}`,
        note: missing ? `${models(missing)} not drawn: test flights weren't recorded.` : "",
        draw: lines.length ? (w) => improvementChart(store.get(), w) : null,
      });
    }
    const measures = measuresOf(columnsOf(edition, view));
    const x = measures.includes(measure) ? measure : "time";
    const { dots, missing } = costDots(rows, sorted, x);
    const { what } = MEASURES[x];
    charts.push({
      kind: "cost",
      title: `${column.label}: distance against`,
      label: `Distance against ${what}, ${column.label}, ${models(dots.length)}`,
      controls: h(
        "div",
        { class: "switch", role: "group", "aria-label": "Measure" },
        ...measures.map((m) =>
          h(
            "button",
            {
              type: "button",
              class: "btn small",
              "data-key": `x:${m}`,
              "aria-pressed": String(m === x),
              click: () => {
                measure = m;
                build(true);
              },
            },
            MEASURES[m].label,
          ),
        ),
      ),
      note: missing ? `${models(missing)} not drawn: no ${what} recorded.` : "",
      draw: dots.length ? (w) => costChart(store.get(), x, w) : null,
    });

    charts.push(...improvement);

    keepFocus(root, () =>
      root.replaceChildren(
        ...charts.map((chart) => {
          // Its height before the drawing is in it, or the page gets shorter for a moment and jumps.
          const holder = h("div", {
            "data-kind": chart.kind,
            style: chart.draw ? `min-height:${HEIGHT}px` : null,
          });
          pictures.push({ holder, chart, width: -1 });
          return h(
            "section",
            { class: "chart" },
            h("header", {}, h("h2", {}, chart.title), chart.controls),
            holder,
            chart.note && h("p", { class: "missing" }, chart.note),
          );
        }),
      ),
    );
    pictures.forEach((p) => {
      paint(p);
      p.holder.classList.toggle("fresh", was !== null);
      resize.observe(p.holder);
    });
    if (was) travel(was);
  };

  build(true);
  store.subscribe((scene, change) => {
    if (change === "scene") return build(true);
    if (scene.marked !== drawnMark)
      for (const p of pictures) {
        p.width = -1;
        paint(p);
      }
    mark(scene);
  });
  // Names measured before the fonts arrive have another width.
  void document.fonts.ready.then(() => build(false));
}
