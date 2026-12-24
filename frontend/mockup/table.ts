/** The table as the app has it now: strips, opened rows, and below 760 px one class at a time. */
import { fmtUsd } from "../src/lib/format";
import { bestRun, craft, figure, isDrawn, plateScale, rowScale } from "../src/compare/outline";
import {
  landing,
  metreScale,
  PAD,
  rulerTicks,
  trailOpacity,
  type Flight,
} from "../src/compare/plate";
import { cellText, metres, noDesign, type TableColumn, type TableRow } from "../src/compare/table";
import type { Cell, CellRun, Glider } from "../src/compare/types";
import { fmtMillions, fmtTime } from "../src/compare/units";
import { h, keepFocus, svg } from "./dom";
import { runsOf, type Scene, type Store } from "./state";
import "./table.css";

type Own = "reference" | "starter";

/** The ground line's distance from the bottom of a model's strip, px. Ticks stand on it, the interval lies under it. */
const GROUND = 14;
const ROW = 71;
/** Trails: px per metre of height up to the knee, then ever closer to the top of the strip. */
const ALT = 5.4;
const KNEE_M = 7;
/** The band a glider has to stay inside: clear of the top edge and of the ticks, px. */
const CRAFT_TOP = 3;
const CRAFT_ABOVE_GROUND = 8;
const CRAFT_MAX = 44;
/** The narrow columns, and the least the plate may be with them. */
const USE = [68, 60] as const;
const PLATE_MIN = 420;

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

const pinsOf = (columns: readonly TableColumn[]) =>
  (
    [
      { own: "reference", label: "Reference glider" },
      { own: "starter", label: "Starter design" },
    ] as const
  ).filter((p) => columns.some((c) => c[p.own] !== null));

const chevron = (d: string, box: string) =>
  svg("svg", { viewBox: box, "aria-hidden": true }, svg("path", { d }));

function value(cell: Cell | null, sorted: boolean): Node[] {
  if (!cell) return [h("div", { class: "value none" }, "–")];
  const { value, note } = cellText(cell);
  return [
    h("div", { class: sorted ? "value sorted" : "value" }, value),
    h("div", { class: noDesign(cell) ? "note bad" : "note" }, note),
  ];
}

function pinValue(v: number | null, sorted: boolean): Node {
  const cls = `value pinned${sorted ? " pinsorted" : ""}${v === null ? " none" : ""}`;
  return h("div", { class: cls }, v === null ? "–" : metres(v));
}

/* ---------- the drawings on the plate ---------- */

/** `foot` is the scale again under the last row: the same numbers, no title. */
function ruler(maxM: number, width: number, height: number, foot = false): SVGElement[] {
  const x = metreScale(maxM, width);
  const ticks = rulerTicks(maxM, width);
  return [
    ...Array.from({ length: maxM / 5 }, (_, i) =>
      svg("rect", {
        class: i % 2 ? "gap" : "block",
        x: x(i * 5),
        y: foot ? 3 : height - 5,
        width: Math.max(0, x(5) - x(0)),
        height: 4,
      }),
    ),
    ...ticks.map((m) =>
      svg(
        "text",
        {
          class: "tick",
          x: x(m),
          y: foot ? 20 : height - 10,
          "text-anchor": m === 0 ? "start" : x(m) > width - 24 ? "end" : "middle",
        },
        m,
      ),
    ),
    ...(foot
      ? []
      : [
          svg(
            "text",
            { class: "axis", x: width / 2, y: 12, "text-anchor": "middle" },
            "Distance flown (m)",
          ),
        ]),
  ];
}

/** The reference and starter distances, as lines that begin on their own rows and run down. */
function refs(
  column: TableColumn,
  maxM: number,
  width: number,
  height: number,
  own?: Own,
): SVGElement[] {
  const x = metreScale(maxM, width);
  const line = (v: number | null, kind: Own) => {
    if (v === null) return [];
    const at = x(v);
    return [
      svg("line", { class: kind, x1: at, x2: at, y1: own === kind ? 19 : 0, y2: height }),
      ...(own === kind ? [svg("path", { class: "flag", d: `M${at - 6} 9h12l-6 10z` })] : []),
    ];
  };
  return [
    ...line(column.reference, "reference"),
    ...(own !== "reference" ? line(column.starter, "starter") : []),
  ];
}

/**
 * A test flight from the side. Heights are true up to the knee; what flew higher is bent in under
 * the top edge instead of being cut off by it.
 */
function trail(f: Flight, x: (m: number) => number, ground: number): string {
  const knee = KNEE_M * ALT;
  const room = ground - 2 - knee;
  const up = (z: number) =>
    z <= KNEE_M ? z * ALT : knee + room * (1 - Math.exp(-((z - KNEE_M) * ALT) / room));
  return `M${f.points.map(([d, z]) => `${x(d).toFixed(1)} ${(ground - up(z)).toFixed(1)}`).join("L")}`;
}

/** How far a glider's drawing reaches along its length (across the strip) and its span (up it), m. */
function extent(g: Glider): { long: number; wide: number } {
  if (!isDrawn(g)) return { long: 0, wide: 0 };
  const points = g.shapes.flatMap((s) => s.points);
  const range = (v: number[]) => Math.max(...v) - Math.min(...v);
  return { long: range(points.map((p) => p[1])), wide: range(points.map((p) => p[0])) };
}

/** One scale for the class's strips, px per metre, so that its largest glider fits its band. */
function craftScale(scene: Scene): number {
  const { rows, sorted, data } = scene;
  const sizes = rows.flatMap((r) => {
    const g = data.gliders[bestRun(r.cells[sorted]) ?? ""];
    const { long, wide } = g ? extent(g) : { long: 0, wide: 0 };
    return long ? [long, wide] : [];
  });
  if (!sizes.length) return 0;
  return Math.min(plateScale(rows, sorted, data.gliders), CRAFT_MAX / Math.max(...sizes));
}

function rowStrip(
  scene: Scene,
  cell: Cell,
  setup: string,
  px: number,
  width: number,
  height: number,
): SVGElement[] {
  const { scaleEnd: maxM, flights, data } = scene;
  const x = metreScale(maxM, width);
  const ground = height - GROUND;
  const flown = cell.runs
    .flatMap((r) => flights[r.run_id] ?? [])
    .sort((a, b) => Number(b.broke) - Number(a.broke));
  const end = landing(cell, x, width);
  // Every scored landing of every run, the broken ones last so their red isn't buried.
  const landings = runsOf(cell)
    .flatMap((r) => r.landings)
    .sort((a, b) => Number(a.broke) - Number(b.broke));
  const out: SVGElement[] = [
    svg(
      "g",
      { style: `--a:${trailOpacity(flown.length).toFixed(2)}` },
      ...flown.map((f) =>
        svg("path", {
          class: f.broke ? "broke" : "trail",
          pathLength: 1,
          d: trail(f, x, ground),
        }),
      ),
    ),
    svg("line", { class: "ground", x1: PAD, x2: width - PAD, y1: ground + 0.5, y2: ground + 0.5 }),
    svg(
      "g",
      { class: "ticks", style: `--t:${clamp(20 / landings.length, 0.34, 0.8).toFixed(2)}` },
      ...landings.map((l) => {
        const at = Math.floor(clamp(x(l.x_m), PAD, width - PAD)) + 0.5;
        return svg("line", {
          class: l.broke ? "tickbroke" : null,
          x1: at,
          x2: at,
          y1: ground - 7,
          y2: ground,
        });
      }),
    ),
  ];
  if (end.kind === "cross") {
    out.push(svg("path", { class: "cross", d: `M${PAD - 5} ${ground - 5}l10 10m0-10l-10 10` }));
    return out;
  }
  if (end.spread) {
    const [lo, hi] = end.spread;
    const y = ground + 6;
    // A cap says the interval ends here; where the plate cuts it off there is none.
    const cap = (at: number, cut: boolean) => (cut ? "" : `M${at.toFixed(1)} ${y - 3}v6`);
    out.push(
      svg("path", {
        class: "spread",
        d:
          `M${lo.toFixed(1)} ${y}H${hi.toFixed(1)}` +
          cap(lo, lo <= x(0) + 0.5) +
          cap(hi, hi >= width - 2.5),
      }),
    );
  }
  const stem = { x1: end.at, x2: end.at, y1: ground - 13, y2: ground + 10 };
  out.push(svg("line", { class: "landhalo", ...stem }), svg("line", { class: "land", ...stem }));
  const glider =
    data.gliders[bestRun(scene.rows.find((r) => r.setup === setup)!.cells[scene.sorted]) ?? ""];
  if (isDrawn(glider)) {
    // Whole inside the plate: a short score mustn't push it off the left edge, nor a long one off the right.
    const half = (extent(glider).long * px) / 2 + 2;
    const cx = clamp(end.at, half, width - half);
    const cy = (CRAFT_TOP + ground - CRAFT_ABOVE_GROUND) / 2;
    out.push(
      svg(
        "g",
        { transform: `translate(${cx.toFixed(1)} ${cy})` },
        svg(
          "g",
          { class: "craft", style: `--from:${(half - cx).toFixed(1)}px` },
          ...craft(glider, px).map((p) => svg("path", { d: p.d })),
        ),
      ),
    );
  }
  return out;
}

/** An empty drawing on the plate; `draw` fills it once its width is known. */
function strip(kind: string, height: number, setup = ""): SVGSVGElement {
  return svg("svg", {
    class: "strip",
    height,
    "aria-hidden": true,
    "data-strip": kind,
    "data-of": setup,
  });
}

function draw(root: HTMLElement, scene: Scene, width: number): void {
  const column = scene.column!;
  const px = craftScale(scene);
  for (const el of root.querySelectorAll<SVGSVGElement>("[data-strip]")) {
    const kind = el.dataset.strip!;
    const height = Number(el.getAttribute("height"));
    el.setAttribute("width", String(width));
    if (width <= 0) continue;
    if (kind === "ruler" || kind === "foot")
      el.replaceChildren(...ruler(scene.scaleEnd, width, height, kind === "foot"));
    else if (kind === "row") {
      const row = scene.rows.find((r) => r.setup === el.dataset.of)!;
      const cell = row.cells[scene.sorted];
      el.replaceChildren(
        ...refs(column, scene.scaleEnd, width, height),
        ...(cell ? rowStrip(scene, cell, row.setup, px, width, height) : []),
      );
    } else el.replaceChildren(...refs(column, scene.scaleEnd, width, height, kind as Own));
  }
}

/* ---------- an opened row ---------- */

function facts(r: CellRun): string[] {
  const used = [
    r.wall_s !== null && fmtTime(r.wall_s),
    r.tokens !== null && `${fmtMillions(r.tokens)} tokens`,
  ];
  return [
    used.filter(Boolean).join(", "),
    r.flight_budget ? `${r.flights_used ?? "?"} of ${r.flight_budget} flights` : "",
    r.usd !== null ? fmtUsd(r.usd) : "",
    r.submission_kind === "recovered" || r.submission_kind === "none"
      ? "Not submitted, scored the design it left"
      : "",
  ].filter(Boolean);
}

function outlineOf(glider: Glider | undefined, px: number): HTMLElement {
  if (!isDrawn(glider))
    return h("div", { class: "fig" }, glider && h("p", { class: "missing" }, glider.missing));
  const { width, height, paths } = figure(glider, px);
  const span = `${glider.span_m.toFixed(2)} m span`;
  return h(
    "figure",
    { class: "fig" },
    svg(
      "svg",
      {
        width,
        height,
        role: "img",
        "aria-label": `Glider from above, ${span}, ${glider.length_m.toFixed(2)} m long`,
      },
      ...paths.map((p) => svg("path", { class: p.kind === "member" ? null : "skin", d: p.d })),
    ),
    h("figcaption", {}, span),
  );
}

function opened(scene: Scene, row: TableRow, show: readonly number[]): HTMLElement {
  const { columns, data } = scene;
  const groups = show.flatMap((i) => {
    const cell = row.cells[i];
    return cell ? [{ column: columns[i]!, runs: cell.runs }] : [];
  });
  const ids = groups.flatMap((g) => g.runs.map((r) => r.run_id));
  const px = rowScale(ids, data.gliders);
  const tall = Math.max(
    0,
    ...ids
      .map((id) => data.gliders[id])
      .filter(isDrawn)
      .map((g) => figure(g, px).height),
  );
  const run = (r: CellRun) =>
    h(
      "li",
      { class: "run" },
      outlineOf(data.gliders[r.run_id], px),
      h(
        "b",
        { class: r.valid ? null : "bad" },
        r.valid ? `${metres(r.score_m)} m` : "No valid design",
      ),
      ...facts(r).map((f) => h("span", {}, f)),
      h("a", { href: "#", title: r.run_id, "aria-label": `Open run ${r.run_id}` }, "Open run"),
    );
  return h(
    "div",
    { class: "openedrow", style: `--tall:${tall}px` },
    h(
      "div",
      { class: "about" },
      h("b", {}, row.model),
      ...(row.settings.length ? row.settings : ["Default settings"]).map((l) => h("div", {}, l)),
    ),
    h(
      "div",
      { class: "groups" },
      !groups.length && "No runs here.",
      ...groups.map(({ column, runs }) =>
        h(
          "section",
          { class: "group" },
          h("h2", {}, column.label),
          h("ul", { class: "runs" }, ...runs.map(run)),
        ),
      ),
    ),
  );
}

/* ---------- the two layouts ---------- */

interface Board {
  scene: Scene;
  /** Whether time and tokens have room. */
  use: boolean;
  open: Set<string>;
  onSort: (classId: string) => void;
}

function openButton(board: Board, row: TableRow, onToggle: (open: boolean) => void): HTMLElement {
  const button = h(
    "button",
    {
      type: "button",
      class: "name",
      "data-key": `open:${row.setup}`,
      "aria-expanded": String(board.open.has(row.setup)),
      click: () => {
        const open = !board.open.delete(row.setup);
        if (open) board.open.add(row.setup);
        button.setAttribute("aria-expanded", String(open));
        onToggle(open);
      },
    },
    chevron("M3 1l4 4-4 4", "0 0 10 10"),
    h("span", {}, row.name),
  );
  return button;
}

/** The sorted class's average time and tokens per run. */
function used(cell: Cell | null): HTMLElement[] {
  const one = (v: string | null) =>
    h("td", { class: "use" }, h("div", { class: v === null ? "none" : null }, v ?? "–"));
  return [
    one(cell && cell.wall_s !== null ? fmtTime(cell.wall_s) : null),
    one(cell && cell.tokens !== null ? fmtMillions(cell.tokens) : null),
  ];
}

function wideTable(board: Board): HTMLElement {
  const { scene, open, onSort, use } = board;
  const { columns, rows, sorted } = scene;
  const pins = pinsOf(columns);
  const head = h(
    "tr",
    {},
    h("th", { scope: "col" }, "Model"),
    ...columns.map((c, i) =>
      h(
        "th",
        { scope: "col", "aria-sort": i === sorted ? "descending" : null },
        h(
          "button",
          {
            type: "button",
            class: "sort",
            "data-key": `sort:${c.classId}`,
            click: () => onSort(c.classId),
          },
          c.label,
          chevron("M1 3l3.5 3.5L8 3", "0 0 9 9"),
        ),
      ),
    ),
    ...(use
      ? ["Time", "Tokens"].map((label) =>
          h(
            "th",
            {
              scope: "col",
              class: "use",
              title: `${columns[sorted]?.label}: average ${label.toLowerCase()} per run`,
            },
            label,
          ),
        )
      : []),
    h(
      "td",
      { class: "plate", "aria-hidden": "true" },
      h("div", { "data-measure": true }, strip("ruler", 40)),
    ),
  );
  const openRow = (row: TableRow) =>
    h(
      "tr",
      { class: "open", "data-mg": row.setup, "data-part": "open" },
      h(
        "td",
        { colspan: columns.length + (use ? 4 : 2) },
        opened(
          scene,
          row,
          columns.map((_, i) => i),
        ),
      ),
    );
  const body = h(
    "tbody",
    {},
    ...pins.map((p, k) =>
      h(
        "tr",
        { class: k === pins.length - 1 ? "pin lastpin" : "pin" },
        h("th", { scope: "row" }, p.label),
        ...columns.map((c, i) => h("td", {}, pinValue(c[p.own], i === sorted))),
        ...(use ? [h("td", { class: "use" }), h("td", { class: "use" })] : []),
        h(
          "td",
          { class: "plate", "aria-hidden": "true" },
          strip(p.own, k === pins.length - 1 ? 37 : 38),
        ),
      ),
    ),
    ...rows.flatMap((r) => {
      let extra: HTMLElement | null = open.has(r.setup) ? openRow(r) : null;
      const tr: HTMLElement = h(
        "tr",
        { class: "row", "data-mg": r.setup },
        h(
          "th",
          { scope: "row" },
          openButton(board, r, (isOpen) => {
            extra?.remove();
            extra = isOpen ? openRow(r) : null;
            if (extra) tr.after(extra);
          }),
        ),
        ...r.cells.map((cell, i) => h("td", {}, ...value(cell, i === sorted))),
        ...(use ? used(r.cells[sorted] ?? null) : []),
        h("td", { class: "plate", "aria-hidden": "true" }, strip("row", ROW, r.setup)),
      );
      return extra ? [tr, extra] : [tr];
    }),
    h(
      "tr",
      { class: "foot", "aria-hidden": "true" },
      h("td", { colspan: columns.length + (use ? 3 : 1) }),
      h("td", { class: "plate" }, strip("foot", 28)),
    ),
  );
  return h(
    "table",
    {
      class: columns.length > 3 ? "board many" : "board",
      "aria-label": "Mean distance in metres, by model and class",
    },
    h(
      "colgroup",
      {},
      h("col", { class: "namecol" }),
      ...columns.map(() => h("col", { class: "classcol" })),
      ...(use ? USE.map((w) => h("col", { style: `width:${w}px` })) : []),
      h("col"),
    ),
    h("thead", {}, head),
    body,
  );
}

function classList(board: Board): HTMLElement {
  const { scene, open } = board;
  const { columns, rows, sorted } = scene;
  const column = columns[sorted]!;
  return h(
    "div",
    { class: "list" },
    h("div", { class: "plate", "aria-hidden": "true", "data-measure": true }, strip("ruler", 40)),
    ...pinsOf(columns).map((p) =>
      h(
        "div",
        {},
        h("div", { class: "pinline" }, h("span", {}, p.label), pinValue(column[p.own], false)),
        h("div", { class: "plate", "aria-hidden": "true" }, strip(p.own, 22)),
      ),
    ),
    h(
      "ol",
      { class: "models" },
      ...rows.map((r) => {
        const cell = r.cells[sorted] ?? null;
        let extra: HTMLElement | null = null;
        const li: HTMLElement = h("li", { "data-mg": r.setup });
        const show = (isOpen: boolean) => {
          extra?.remove();
          extra = isOpen ? h("div", { class: "open" }, opened(scene, r, [sorted])) : null;
          if (extra) li.append(extra);
        };
        li.append(
          h(
            "div",
            { class: "line" },
            openButton(board, r, show),
            h("div", { class: "numbers" }, ...value(cell, true)),
          ),
          ...(cell
            ? [h("div", { class: "plate", "aria-hidden": "true" }, strip("row", ROW, r.setup))]
            : []),
        );
        if (open.has(r.setup)) show(true);
        return li;
      }),
    ),
    h("div", { class: "plate", "aria-hidden": "true" }, strip("foot", 28)),
  );
}

/* ---------- mounting ---------- */

/** Slides the rows from their old places, so a new order can be followed. */
const idOf = (el: HTMLElement) => `${el.dataset.mg} ${el.dataset.part ?? ""}`;
const rowsIn = (root: HTMLElement) => [...root.querySelectorAll<HTMLElement>("[data-mg]")];

export function mountTable(host: HTMLElement, store: Store): void {
  const root = h("div", { class: "cmp-table" });
  host.append(root);
  const narrow = matchMedia("(max-width: 760px)");
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const open = new Set<string>();
  let width = -1;

  /** Would the plate stay wide enough beside time and tokens? Widths as table.css sets them. */
  const fits = () => {
    const { columns } = store.get();
    const many = columns.length > 3;
    const small = matchMedia("(max-width: 1000px)").matches;
    const name = small ? 176 : many ? 224 : 250;
    const each = small ? (many ? 66 : 80) : many ? 90 : 118;
    return root.clientWidth - name - columns.length * each - USE[0] - USE[1] >= PLATE_MIN;
  };
  let use = false;
  // The window's width decides whether the columns are there.
  new ResizeObserver(() => {
    if (!narrow.matches && store.get().column && fits() !== use) build(false);
  }).observe(root);
  const measure = () => root.querySelector<HTMLElement>("[data-measure]")?.clientWidth ?? 0;
  const resize = new ResizeObserver(() => {
    const now = measure();
    if (now === width) return;
    width = now;
    // A resize redraws in place: nothing flies again.
    root.classList.remove("fresh");
    draw(root, store.get(), width);
  });

  const mark = ({ pointed, marked }: Scene) => {
    for (const el of rowsIn(root)) {
      el.toggleAttribute("data-on", el.dataset.mg === pointed);
      el.toggleAttribute("data-marked", el.dataset.mg === marked);
    }
  };

  /** Where each row is seen now, mid-slide or not, from the top of the table. */
  const seen = () => {
    const top = root.getBoundingClientRect().top;
    return new Map(rowsIn(root).map((el) => [idOf(el), el.getBoundingClientRect().top - top]));
  };

  /** `moved`: the view changed, so rows slide and the flights are drawn again. */
  const build = (moved: boolean) => {
    const scene = store.get();
    // Changed again halfway, a row goes on from where it is.
    const was = seen();
    resize.disconnect();
    keepFocus(root, () => {
      if (!scene.column) return root.replaceChildren();
      use = fits();
      const board = { scene, use, open, onSort: (classId: string) => store.setView({ classId }) };
      root.replaceChildren((narrow.matches ? classList : wideTable)(board));
    });
    if (!scene.column) return;
    root.classList.toggle("fresh", moved);
    width = measure();
    draw(root, scene, width);
    resize.observe(root.querySelector("[data-measure]")!);
    mark(scene);
    if (!moved || still.matches) return;
    const now = seen();
    for (const el of rowsIn(root)) {
      const from = was.get(idOf(el));
      const dy = from === undefined ? 0 : from - now.get(idOf(el))!;
      if (dy)
        el.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], {
          duration: 380,
          easing: "cubic-bezier(0.16, 1, 0.3, 1)",
        });
    }
  };

  build(true);
  store.subscribe((scene, change) => (change === "scene" ? build(true) : mark(scene)));
  narrow.addEventListener("change", () => build(false));
}
