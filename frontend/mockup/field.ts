/**
 * The landing field: the ground from straight above, thrower at the left, one metre the same
 * length both ways. The marked model's flights in bright ink, every other model's landings as
 * grey dots.
 *
 * "scene" changes redraw the ground and the standings. "marked" changes only touch the marked
 * model's layers, which are groups keyed by setup. field-motion.ts moves them.
 */
import { bestRun, craft, isDrawn } from "../src/compare/outline";
import { metres, noDesign } from "../src/compare/table";
import type { Cell } from "../src/compare/types";
import { h, keepFocus, svg } from "./dom";
import { geometry, overlaps, RULER, type Box, type Geometry } from "./field-geometry";
import { landingMark } from "./field-marks";
import { between, clock, DURATION, ease, REST, type Pose } from "./field-motion";
import { place, type Ground } from "./field-place";
import { runsOf, type Change, type Landing, type Scene, type Store } from "./state";
import "./field.css";

const SHOWN = 8;
/** Beyond this from its line, px, the number is joined to it by a rule. */
const TIE = 40;

interface Model {
  setup: string;
  name: string;
  cell: Cell;
}

/** What is drawn for the marked model, at the end of its movement. */
interface Drawn {
  pose: Pose;
  /** Puts the line, glider, band and number where the pose says. */
  place(pose: Pose): void;
  /** Shows the flights as far out as `share` of the way across the field. */
  grow(share: number): void;
}

/** The marked model's own groups, one in each depth of the drawing. */
interface Layer {
  band: SVGGElement;
  tracks: SVGGElement;
  dots: SVGGElement;
  score: SVGGElement;
}

const modelsOf = ({ rows, sorted }: Scene): Model[] =>
  rows.flatMap((r) => {
    const cell = r.cells[sorted];
    return cell ? [{ setup: r.setup, name: r.name, cell }] : [];
  });

const landingsOf = (cell: Cell): Landing[] => runsOf(cell).flatMap((r) => r.landings);

const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** What the field says about the marked model under its score. */
function facts(scene: Scene, { cell }: Model): { flights: string; notes: string[] } {
  const runs = runsOf(cell);
  const n = landingsOf(cell).length;
  if (noDesign(cell)) return { flights: "", notes: [] };
  const flights = count(n, "flight") + (runs.length > 1 ? `, ${count(runs.length, "run")}` : "");
  const notes: string[] = [];
  if (cell.n_invalid)
    notes.push(`${cell.n_invalid} of ${runs.length} run${runs.length === 1 ? "" : "s"} invalid`);
  const tracked = runs.filter((r) => r.valid).map((r) => scene.data.tracks[r.run_id]);
  const have = tracked.filter((t) => t && "flights" in t).length;
  const why = tracked.find((t) => t && "missing" in t);
  // A whole run without tracks is said, or the tracks would pass for all the flights counted.
  if (have && have < tracked.length) notes.push(`Tracks for ${have} of ${tracked.length} runs`);
  else if (!have && why && "missing" in why) notes.push(why.missing);
  return { flights, notes };
}

function emptyText(scene: Scene, models: readonly Model[]): string {
  const where = scene.column?.label ?? "this version";
  if (!models.length) return `No scored runs in ${where} yet`;
  return models.every((m) => noDesign(m.cell)) ? `No valid design in ${where} yet` : "";
}

/** The sentence a screen reader gets for the drawing. */
function sentence(scene: Scene, models: readonly Model[], m: Model | undefined): string {
  const where = scene.column?.label ?? "Compare";
  const empty = emptyText(scene, models);
  if (!m) return `Landing field, ${where}. ${empty}.`;
  if (noDesign(m.cell)) return `Landing field, ${where}. ${m.name}, no valid design.`;
  const xs = landingsOf(m.cell).map((l) => l.x_m);
  const { flights, notes } = facts(scene, m);
  return [
    `Landing field, ${where}. ${m.name}, ${metres(m.cell.mean_m)} m, ${flights}.`,
    xs.length
      ? `Shortest landing ${metres(Math.min(...xs))} m, longest ${metres(Math.max(...xs))} m.`
      : "",
    ...notes.map((t) => `${t}.`),
  ]
    .filter(Boolean)
    .join(" ");
}

export function mountField(host: HTMLElement, store: Store): void {
  const standings = h("div", { class: "cmp-standings" });
  const heading = h("div", { class: "cmp-heading" });
  const sheet = svg("svg", { role: "img", class: "cmp-ground" });
  const root = h(
    "section",
    { class: "cmp-field", "aria-label": "Landing field" },
    heading,
    standings,
    sheet,
  );
  host.append(root);

  const phone = window.matchMedia("(max-width: 760px)");
  const clip = svg("rect", { x: 0, y: 0 });
  const whole = svg("rect", { class: "keep", x: 0, y: 0 });
  const cuts = svg("g", { class: "cut" });
  const nameCuts = svg("g", { class: "cut" });
  const front = svg("rect", { x: 0, y: 0 });
  const masked = () => svg("g", { mask: "url(#cmp-cut)" });
  const g = {
    grid: masked(),
    band: svg("g"),
    lines: masked(),
    tracks: svg("g", { "clip-path": "url(#cmp-plot)", mask: "url(#cmp-cut)" }),
    others: masked(),
    dots: masked(),
    score: svg("g"),
    names: svg("g"),
    ruler: svg("g"),
  };
  sheet.append(
    svg("clipPath", { id: "cmp-plot" }, clip),
    svg("clipPath", { id: "cmp-front" }, front),
    svg("mask", { id: "cmp-cut", maskUnits: "userSpaceOnUse", x: 0, y: 0 }, whole, cuts, nameCuts),
    ...Object.values(g),
  );

  const layers = new Map<string, Layer>();
  let geo: Geometry;
  let models: Model[] = [];
  const still = window.matchMedia("(prefers-reduced-motion: reduce)");
  const time = clock();
  /** What is on show now, and what it is showing: the same again moves nothing. */
  let now: Pose | null = null;
  let start: Pose | null = null;
  let shown = "";
  let rest = 0;

  function layerFor(setup: string): Layer {
    let layer = layers.get(setup);
    if (!layer) {
      // Only one model is marked: the last one's groups go.
      for (const [id, old] of layers) {
        for (const el of Object.values(old) as SVGGElement[]) el.remove();
        layers.delete(id);
      }
      const make = () => svg("g", { "data-setup": setup });
      layer = { band: make(), tracks: make(), dots: make(), score: make() };
      g.band.append(layer.band);
      g.tracks.append(layer.tracks);
      g.dots.append(layer.dots);
      g.score.append(layer.score);
      layers.set(setup, layer);
    }
    return layer;
  }

  function drawStandings(scene: Scene) {
    const more = models.length - SHOWN;
    keepFocus(standings, () =>
      standings.replaceChildren(
        h("h2", {}, scene.column?.label ?? "Compare"),
        h(
          "ol",
          {},
          ...models.slice(0, SHOWN).map((m) =>
            h(
              "li",
              {},
              h(
                "button",
                {
                  type: "button",
                  "data-mg": m.setup,
                  "data-key": m.setup,
                  title: m.name,
                  click: () => store.toggleKept(m.setup),
                },
                h("span", {}, m.name),
                noDesign(m.cell)
                  ? h("em", {}, "no valid design")
                  : h("b", {}, `${metres(m.cell.mean_m)} m`),
              ),
            ),
          ),
        ),
        ...(more > 0 ? [h("a", { href: "#table", "data-key": "more" }, `and ${more} more`)] : []),
      ),
    );
    standings.hidden = !models.length;
  }

  function drawGround(scene: Scene) {
    const { width, height, end, x } = geo;
    sheet.setAttribute("width", String(width));
    sheet.setAttribute("height", String(height + RULER));
    clip.setAttribute("width", String(width));
    clip.setAttribute("height", String(height));
    front.setAttribute("height", String(height));
    for (const el of [whole, whole.parentElement!]) {
      el.setAttribute("width", String(width));
      el.setAttribute("height", String(height));
    }
    const tens = Array.from({ length: Math.floor(end / 10) + 1 }, (_, i) => i * 10);

    g.grid.replaceChildren(
      ...tens.map((m) => svg("line", { class: "grid", x1: x(m), x2: x(m), y1: 0, y2: height })),
    );

    g.ruler.replaceChildren(
      ...Array.from({ length: Math.ceil(end / 5) }, (_, i) =>
        svg("rect", {
          class: i % 2 ? "gap" : "block",
          x: x(i * 5),
          y: height + 3,
          width: x(Math.min(end, i * 5 + 5)) - x(i * 5),
          height: 4,
        }),
      ),
      ...tens.map((m) =>
        svg("text", { class: "tick", x: x(m), y: height + 21, "text-anchor": "middle" }, m),
      ),
      svg(
        "text",
        { class: "axis", x: x(end / 2), y: height + 38, "text-anchor": "middle" },
        "Distance flown (m)",
      ),
    );

    g.others.replaceChildren(
      ...models.map((m) =>
        svg(
          "g",
          { "data-setup": m.setup, class: "other" },
          ...landingsOf(m.cell).map((l) => landingMark(geo, l, false)),
        ),
      ),
    );

    const lines = [
      { cls: "reference", m: scene.column?.reference, words: "Reference glider" },
      {
        cls: "starter",
        m: scene.view.start === "starter" ? scene.column?.starter : null,
        words: "Starter",
      },
    ];
    g.lines.replaceChildren(
      ...lines.flatMap(({ cls, m }) =>
        m ? [svg("line", { class: cls, x1: x(m), x2: x(m), y1: 0, y2: height })] : [],
      ),
    );
    g.names.replaceChildren(
      ...lines.flatMap(({ m, words }) =>
        m
          ? [
              svg(
                "text",
                { class: "linename", "data-x": x(m) },
                `${geo.phone ? words.split(" ")[0] : words} ${metres(m)} m`,
              ),
            ]
          : [],
      ),
    );
  }

  /** The standings' room over the drawing, px. */
  function standingsBox(): Box | null {
    if (geo.phone || standings.hidden) return null;
    return {
      left: standings.offsetLeft,
      top: standings.offsetTop,
      width: standings.offsetWidth,
      height: standings.offsetHeight,
    };
  }

  /**
   * The room each line of the number block takes, from the big number's left edge. `lengths` are
   * the lines' own, the first the number's; `align` slides the others from flush left to right.
   */
  function lineBoxes(texts: readonly SVGTextElement[], lengths: number[], align: number): Box[] {
    return texts.map((t, i) => {
      const big = t.classList.contains("big");
      return {
        left: align * (lengths[0]! - lengths[i]!) - 5,
        top: Number(t.getAttribute("y")) - (big ? 56 : 15),
        width: lengths[i]! + 10,
        height: big ? 62 : 20,
      };
    });
  }

  /** Stands the number at the end of its way and makes the cuts behind its lines. */
  function placeNumber(
    block: SVGGElement,
    at: number,
    clear: number,
    marks: Pick<Ground, "dots" | "tracks" | "grey">,
  ) {
    const texts = [...block.querySelectorAll("text")];
    const lengths = texts.map((t) => t.getComputedTextLength());
    const width = Math.ceil(Math.max(...lengths));
    const height = Math.ceil(Number(texts.at(-1)!.getAttribute("y")) + 5);
    // The big number's left edge: at the block's, or at its far end.
    const edge = (left: boolean) => (left ? width - lengths[0]! : 0);
    const cut = (left: boolean) =>
      lineBoxes(texts, lengths, left ? 1 : 0).map((l) => ({ ...l, left: l.left + edge(left) }));
    const pick = place({
      geo,
      at,
      clear,
      width,
      height,
      lines: [cut(false), cut(true)],
      standings: standingsBox(),
      ...marks,
    });
    const rects = lineBoxes(texts, lengths, 0).map((l) =>
      svg("rect", { x: l.left, y: l.top, width: l.width, height: l.height }),
    );
    cuts.replaceChildren(...rects);
    return {
      box: pick.box,
      left: pick.box.left + edge(pick.left),
      align: pick.left ? 1 : 0,
      /** How far the big number stands from the line, px, and its width. */
      away: pick.left ? at - pick.box.left - width : pick.box.left - at,
      big: lengths[0]!,
      /** Slides the lines and their cuts between flush left and flush right. */
      slide(align: number) {
        texts.forEach((t, i) => {
          const x = align * (lengths[0]! - lengths[i]!);
          t.setAttribute("x", String(x));
          rects[i]!.setAttribute("x", String(x - 5));
        });
      },
    };
  }

  function numberBlock(scene: Scene, m: Model): SVGGElement {
    const none = noDesign(m.cell);
    const { flights, notes } = facts(scene, m);
    const lines: [string, string, number][] = none
      ? [
          ["name", m.name, 18],
          ["bad", "no valid design", 38],
        ]
      : [
          ["name", m.name, 88],
          ["sub", flights, 107],
          ...notes.map((t, i): [string, string, number] => ["sub", t, 125 + 18 * i]),
        ];
    return svg(
      "g",
      {},
      !none &&
        svg(
          "text",
          { class: "big", y: 62 },
          metres(m.cell.mean_m),
          svg("tspan", { class: "unit", dx: 6 }, "m"),
        ),
      ...lines.map(([cls, words, y]) => svg("text", { class: cls, y }, words)),
    );
  }

  function dropLayers() {
    for (const [id, old] of layers) {
      for (const el of Object.values(old) as SVGGElement[]) el.remove();
      layers.delete(id);
    }
  }

  /** The marked model's layers, and what its number and line will cover. */
  function drawMarked(scene: Scene, m: Model | undefined): { cover: Box[]; drawn: Drawn | null } {
    cuts.replaceChildren();
    if (!m) {
      dropLayers();
      return { cover: [], drawn: null };
    }
    const layer = layerFor(m.setup);
    const { x, y, height } = geo;
    const { cell } = m;
    const none = noDesign(cell);
    const pm = none ? null : cell.plus_minus_m;
    const at = none ? x(0) : x(cell.mean_m);
    const cy = height / 2;

    const band = svg("rect", { class: "band", y: 0, height });
    layer.band.replaceChildren(band);

    const flown = runsOf(cell).flatMap((run) => {
      const got = scene.data.tracks[run.run_id];
      if (!got || !("flights" in got)) return [];
      const broke = new Set(run.landings.filter((l) => l.broke).map((l) => l.seed));
      return got.flights.map((f) => ({ points: f.points, broke: broke.has(f.seed) }));
    });
    // Fainter as there are more: 0.62 for 20 flights, 0.36 for 60, 0.28 for 100.
    const faint = Math.min(0.62, Math.max(0.24, 0.62 * Math.sqrt(20 / Math.max(1, flown.length))));
    layer.tracks.style.setProperty("--a", faint.toFixed(3));
    layer.tracks.style.setProperty("--w", flown.length > 30 ? "1" : "1.3");
    layer.tracks.replaceChildren(
      // Broken flights first: on top they would turn the whole bundle at the throw red.
      ...[...flown]
        .sort((a, b) => Number(b.broke) - Number(a.broke))
        .map((f) =>
          svg("path", {
            class: f.broke ? "track broke" : "track",
            d: `M${f.points.map(([d, side]) => `${x(d).toFixed(1)} ${y(side).toFixed(1)}`).join("L")}`,
          }),
        ),
    );

    const landings = landingsOf(cell);
    const dots = landings.map((l) => ({ el: landingMark(geo, l, true), at: x(l.x_m) }));
    layer.dots.replaceChildren(...dots.map((d) => d.el));

    const run = bestRun(cell);
    const found = run ? scene.data.gliders[run] : undefined;
    const glider = !none && isDrawn(found) ? found : null;
    // Half the room the glider takes across the line.
    const span = glider ? (glider.span_m * geo.px) / 2 : 0;
    const upper = none ? null : svg("line", { class: "score" });
    const lower = glider ? svg("line", { class: "score", y2: height }) : null;
    const paths = glider ? craft(glider, geo.px) : [];
    const body = glider
      ? svg(
          "g",
          { class: "craft", "data-run": run },
          // A rim of plate under it, so the tracks don't run into its outline.
          ...paths.map((p) => svg("path", { class: "rim", d: p.d })),
          ...paths.map((p) => svg("path", { class: p.kind, d: p.d })),
        )
      : null;
    const block = numberBlock(scene, m);
    const line = svg("g", {}, upper, lower, body);
    const tie = svg("line", { class: "tie" });
    layer.score.replaceChildren(line, tie, block);

    const cover: Box[] = [];
    let number: ReturnType<typeof placeNumber> | null = null;
    if (geo.phone) block.remove();
    else {
      // The landings as drawn: an arrowhead stands at the edge.
      const within = (v: number, size: number) => Math.min(size - 6, Math.max(6, v));
      const spot = (l: Landing): [number, number] => [
        within(x(l.x_m), geo.width),
        within(y(l.y_m), height),
      ];
      number = placeNumber(block, at, Math.max(16, span + 16), {
        dots: landings.map(spot),
        tracks: flown.map((f) => f.points.map(([d, side]): [number, number] => [x(d), y(side)])),
        grey: models
          .filter((o) => o.setup !== m.setup)
          .flatMap((o) => landingsOf(o.cell).map(spot)),
      });
      cover.push(number.box);
      // A number far from its line is joined to it, at the middle of the big digits.
      if (number.away > TIE && !none) {
        const y = number.box.top + 38;
        const from = number.align ? number.box.left + number.box.width : at;
        cover.push({ left: from, top: y - 2, width: number.away, height: 5 });
      }
    }
    if (!none) cover.push({ left: at - 2, top: 0, width: 4, height });

    const board = standingsBox();
    const big = block.querySelector(".big")?.firstChild ?? null;
    const pose: Pose = {
      x: at,
      value: none ? 0 : cell.mean_m,
      cy,
      left: number?.left ?? 0,
      top: number?.box.top ?? 0,
      align: number?.align ?? 0,
      from: pm ? x(Math.max(0, cell.mean_m - pm)) : at,
      to: pm ? x(Math.min(geo.end, cell.mean_m + pm)) : at,
    };

    const place = (p: Pose) => {
      line.setAttribute("transform", `translate(${p.x} 0)`);
      // The line starts under the standings rather than run behind them.
      const under = board && p.x >= board.left && p.x <= board.left + board.width;
      const top = under ? Math.min(board.top + board.height + 4, p.cy - span - 9) : 0;
      upper?.setAttribute("y1", String(top));
      upper?.setAttribute("y2", String(glider ? p.cy - span - 9 : height));
      lower?.setAttribute("y1", String(p.cy + span + 9));
      body?.setAttribute("transform", `translate(0 ${p.cy})`);
      band.setAttribute("x", String(p.from));
      band.setAttribute("width", String(Math.max(0, p.to - p.from)));
      const moved = `translate(${p.left} ${p.top})`;
      block.setAttribute("transform", moved);
      cuts.setAttribute("transform", moved);
      number?.slide(p.align);
      if (number) {
        const right = p.left + number.big / 2 > p.x;
        // Up to the digits, or to past the "m".
        const near = right ? p.left - 8 : p.left + number.big + 8;
        tie.setAttribute("x1", String(p.x));
        tie.setAttribute("x2", String(near));
        tie.setAttribute("y1", String(p.top + 38));
        tie.setAttribute("y2", String(p.top + 38));
        tie.style.display = !none && number.away > TIE && Math.abs(near - p.x) > 8 ? "" : "none";
      }
      // At rest the words are the store's own rounding, not the pose's.
      const words = metres(p.value === pose.value ? cell.mean_m : Number(p.value.toFixed(1)));
      if (none) return;
      if (big) big.textContent = words;
      const head = heading.querySelector(".big")?.firstChild;
      if (head) head.textContent = words;
    };

    const grow = (share: number) => {
      const reached = share >= 1 ? Infinity : x(0) + share * (geo.width - x(0));
      if (share >= 1) layer.tracks.removeAttribute("clip-path");
      else {
        layer.tracks.setAttribute("clip-path", "url(#cmp-front)");
        front.setAttribute("width", String(share > 0 ? reached : 0));
      }
      // Each landing shows as its flight gets there.
      for (const d of dots)
        d.el.style.display = share >= 1 || (share > 0 && d.at <= reached) ? "" : "none";
    };

    return { cover, drawn: { pose, place, grow } };
  }

  /**
   * Shows what was drawn. A new subject travels there from where things are now; the same one
   * carries on as it was. `wait` holds its flights back while the pointer may still be passing.
   */
  function move(drawn: Drawn | null, subject: string, wait: number, snap: boolean) {
    const fresh = subject !== shown;
    shown = subject;
    if (!drawn) {
      time.stop();
      now = null;
      return;
    }
    const end = drawn.pose;
    const passed = time.passed();
    if (snap || still.matches || document.hidden || (!fresh && passed >= DURATION)) {
      time.stop();
      now = end;
      drawn.place(end);
      drawn.grow(1);
      return;
    }
    if (fresh) {
      const x0 = geo.x(0);
      start = now ?? {
        ...end,
        x: x0,
        value: 0,
        left: Math.max(8, end.left - (end.x - x0)),
        from: x0,
        to: x0,
      };
      rest = wait;
    }
    const from = start!;
    const frame = (ms: number) => {
      now = ms >= DURATION ? end : between(from, end, ease(ms / DURATION));
      drawn.place(now);
      drawn.grow(ms >= DURATION ? 1 : ease((ms - rest) / (DURATION - rest)));
    };
    // Drawn again under way (the type arrived): the same movement, from its own moment.
    time.play(frame, fresh ? 0 : passed);
  }

  /** The reference's and the starter's names, low down, clear of the text and lines there. */
  function placeLineNames(cover: readonly Box[]) {
    const names = [...g.names.querySelectorAll<SVGTextElement>(".linename")];
    const arrows = [...sheet.querySelectorAll<SVGPathElement>("path.landing")]
      .filter((a) => a.parentElement!.style.display !== "none")
      .map((a) => a.getBBox());
    const board = standingsBox();
    // Text is never covered. A line or an arrowhead may be, when a narrow strip leaves no room.
    const lines = cover.filter((box) => box.width <= 4);
    const text: Box[] = [...cover.filter((box) => box.width > 4), ...(board ? [board] : [])];
    const marks: Box[] = [
      ...lines,
      ...arrows.map((b) => ({ left: b.x, top: b.y, width: b.width, height: b.height })),
      ...names.map((t) => ({
        left: Number(t.dataset.x) - 1,
        top: 0,
        width: 2,
        height: geo.height,
      })),
    ];
    nameCuts.replaceChildren();
    for (const t of names) {
      const at = Number(t.dataset.x);
      const width = t.getComputedTextLength();
      // Low down first; at the top when the number stands down there.
      const low = [0, 1, 2, 3, 4, 5, 6, 7].map((row) => geo.height - 20 - row * 18);
      const tries = [...low, 6, 24, 42, 60].flatMap((top) =>
        [at + 6, at - 6 - width].map((left) => ({ box: { left, top, width, height: 15 } })),
      );
      const clear = (box: Box, from: readonly Box[]) =>
        box.left >= 4 &&
        box.left + width <= geo.width - 4 &&
        !from.some((o) => overlaps(box, o, 5));
      const ok =
        tries.find(({ box }) => clear(box, [...text, ...marks])) ??
        tries.find(({ box }) => clear(box, text));
      t.style.display = ok ? "" : "none";
      if (!ok) continue;
      t.setAttribute("x", String(ok.box.left));
      t.setAttribute("y", String(ok.box.top + 11));
      text.push(ok.box);
      // Nothing runs behind a name.
      const { left, top, height } = ok.box;
      nameCuts.append(
        svg("rect", { x: left - 4, y: top - 2, width: width + 8, height: height + 3 }),
      );
    }
  }

  /** The number above the strip, where a phone has no room beside the line. */
  function drawHeading(scene: Scene, m: Model | undefined) {
    heading.replaceChildren();
    if (!geo.phone || !m) return;
    const { flights, notes } = facts(scene, m);
    heading.append(
      noDesign(m.cell)
        ? h("p", { class: "bad" }, "no valid design")
        : h("p", { class: "big" }, metres(m.cell.mean_m), h("span", {}, " m")),
      h("p", { class: "name" }, m.name),
      ...(flights ? [flights, ...notes] : notes).map((t) => h("p", { class: "sub" }, t)),
    );
  }

  function mark(scene: Scene, change: Change, snap = false) {
    const m = models.find((x) => x.setup === scene.marked);
    for (const b of standings.querySelectorAll<HTMLElement>("button")) {
      b.toggleAttribute("data-on", b.dataset.mg === scene.marked);
      b.setAttribute("aria-pressed", String(b.dataset.mg === scene.kept));
    }
    drawHeading(scene, m);
    const { cover, drawn } = drawMarked(scene, m);

    const empty = emptyText(scene, models);
    sheet.querySelector(".message")?.remove();
    if (empty && !m) {
      const note = svg(
        "text",
        { class: "message", x: geo.width / 2, y: geo.height / 2 + 6, "text-anchor": "middle" },
        empty,
      );
      sheet.append(note);
      const width = note.getComputedTextLength();
      cover.push({ left: (geo.width - width) / 2, top: geo.height / 2 - 10, width, height: 22 });
    }
    // Names are placed against the drawing as it will stand.
    drawn?.place(drawn.pose);
    drawn?.grow(1);
    placeLineNames(cover);
    sheet.setAttribute("aria-label", sentence(scene, models, m));
    const { set, view, edition } = scene;
    const subject = [set, edition.id, view.mode, view.start, view.classId, view.settings, m?.setup];
    move(drawn, subject.join("|"), change === "marked" ? REST : 0, snap);
  }

  function draw(scene: Scene, snap = false) {
    models = modelsOf(scene);
    root.toggleAttribute("data-phone", phone.matches);
    drawStandings(scene);
    geo = geometry({
      width: root.clientWidth,
      windowHeight: window.innerHeight,
      top: root.getBoundingClientRect().top + window.scrollY,
      scaleEnd: scene.scaleEnd,
      reach: scene.reach,
      standings: standings.hidden || phone.matches ? 0 : standings.offsetHeight + 12,
      phone: phone.matches,
    });
    drawGround(scene);
    mark(scene, "scene", snap);
  }

  draw(store.get());
  store.subscribe((scene, change) => (change === "scene" ? draw(scene) : mark(scene, change)));

  // Again when the window or the type changes size.
  let size = `${root.clientWidth} ${window.innerHeight}`;
  const resized = () => {
    const next = `${root.clientWidth} ${window.innerHeight}`;
    if (next === size) return;
    size = next;
    // A new size is not a change of subject: everything is simply there.
    draw(store.get(), true);
  };
  new ResizeObserver(resized).observe(root);
  window.addEventListener("resize", resized);
  void document.fonts.ready.then(() => draw(store.get()));
  document.fonts.addEventListener("loadingdone", () => draw(store.get()));
}
