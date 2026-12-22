import { describe, expect, it } from "vitest";
import {
  COL,
  COL_WIDTHS,
  COL_WIDTHS_C,
  MIN_SUM,
  MIN_SUM_C,
  SIG_MAX,
  SIG_MIN,
  deletableIds,
  filterRuns,
  fitColumns,
  nextSort,
  sortRuns,
} from "./columns";
import { MAX_INFLIGHT, PathLoader, RETRY_MS, isFresh, retryDelay, sigKey } from "./paths";
import {
  FP_PAD,
  REF_M,
  bestRun,
  col,
  fieldLead,
  fieldPaths,
  flightSegs,
  isWide,
  makeFrame,
  otherMeans,
  pathRuns,
  pickLabels,
  r1,
  rowFrame,
  rowLabel,
} from "./signature";
import type { FlightPath, PathsData, Run } from "./types";

const sum = (a: readonly number[]) => a.reduce((x, y) => x + y, 0);

let n = 0;
function run(over: Partial<Run> = {}): Run {
  n++;
  return {
    run_id: `run_${n}`,
    status: "completed",
    model: "org/Model-A",
    mode: "iterative",
    turn: 3,
    flights_used: 2,
    flight_budget: 20,
    primary_score_m: null,
    median_distance_m: null,
    structural_failure_rate: null,
    updated_at: 1000,
    elapsed_s: 60,
    cost: null,
    ...over,
  };
}
const label = (m: string) => (m === "one_shot" ? "One-shot" : "Iterative");

describe("column fitting", () => {
  it("the regular tier at exactly 1357 px is the regular minimums", () => {
    expect(MIN_SUM).toBe(1357);
    const fit = fitColumns(1357);
    expect(fit.compact).toBe(false);
    expect(fit.widths).toEqual([...COL_WIDTHS]);
    expect(fit.plot).toBe(SIG_MIN);
  });
  it("one pixel narrower is the compact tier, and it lands on the regular minimums at 1357 px", () => {
    const fit = fitColumns(1356);
    expect(fit.compact).toBe(true);
    expect(sum(fit.widths)).toBe(1356);
    // the surplus restores Run and Model before anything else, then the plot
    expect(fit.widths[COL.run]).toBe(COL_WIDTHS[COL.run]);
    expect(fit.widths[COL.model]).toBe(COL_WIDTHS[COL.model]);
    // 214 px of surplus: Run 14, Model 22, the plot 84 to its regular size, 85 to the other columns up to theirs,
    // and the 9 left between the two tiers to the plot
    expect(fit.widths[COL.sig]).toBe(308 + 12 + 9);
    expect(fit.plot).toBe(308 + 9);
  });
  it("the compact minimums are 1142 px, and below it the table keeps them (the wrapper scrolls)", () => {
    expect(MIN_SUM_C).toBe(1142);
    expect(fitColumns(1142).widths).toEqual([...COL_WIDTHS_C]);
    expect(fitColumns(1142).compact).toBe(true);
    expect(fitColumns(900).widths).toEqual([...COL_WIDTHS_C]);
    expect(fitColumns(1142).plot).toBe(224);
  });
  it("compact surplus order: Run, Model, then the plot up to its regular size, then the other columns", () => {
    const a = fitColumns(1142 + 14); // Run's 14
    expect(a.widths[COL.run]).toBe(174);
    expect(a.widths[COL.model]).toBe(128);
    const b = fitColumns(1142 + 14 + 22 + 10); // Run, Model, then 10 into the plot
    expect(b.widths[COL.model]).toBe(150);
    expect(b.widths[COL.sig]).toBe(COL_WIDTHS_C[COL.sig]! + 10);
    expect(b.widths[COL.status]).toBe(116);
    const c = fitColumns(1142 + 14 + 22 + 84 + 4); // the plot is whole; the next goes to Status
    expect(c.widths[COL.sig]).toBe(308 + 12);
    expect(c.widths[COL.status]).toBe(120);
  });
  it("regular surplus order: run/model 64 px, the plot to 600, numeric columns up to 14 each, the plot to 900, then Run/Model/Status", () => {
    const at = (w: number) => fitColumns(w);
    // first 64 px: 36 to Run, 28 to Model
    expect(at(1357 + 64).widths[COL.run]).toBe(174 + 36);
    expect(at(1357 + 64).widths[COL.model]).toBe(150 + 28);
    // then the plot grows to its first stop (600)
    expect(at(1357 + 64 + 292).plot).toBe(600);
    expect(at(1357 + 64 + 100).plot).toBe(SIG_MIN + 100);
    // then the eight numeric columns share, up to 14 px each, the same for all
    const w = at(1357 + 64 + 292 + 8 * 5).widths;
    expect(w[COL.flights]).toBe(58 + 5);
    expect(w[COL.updated]).toBe(74 + 5);
    expect(at(1357 + 64 + 292 + 8 * 20).widths[COL.score]).toBe(92 + 14);
    // then the plot again, to its cap
    expect(at(1357 + 64 + 292 + 8 * 14 + 300).plot).toBe(900);
    // only then Run, Model and Status; the rounding remainder goes to Run
    const big = at(3000);
    expect(big.plot).toBe(SIG_MAX);
    expect(sum(big.widths)).toBe(3000);
    expect(big.widths[COL.status]).toBeGreaterThan(120);
  });
  it("always uses the whole wrapper from the compact minimum up", () => {
    for (const w of [1142, 1200, 1299, 1356, 1357, 1358, 1440, 1500, 1920, 2560]) {
      expect(sum(fitColumns(w).widths)).toBe(w);
    }
  });
});

describe("sort", () => {
  const a = run({ run_id: "a", primary_score_m: 10, status: "completed" });
  const b = run({ run_id: "B", primary_score_m: 30, status: "failed" });
  const c = run({ run_id: "c", primary_score_m: null, status: "stopped" });
  const d = run({ run_id: "d", primary_score_m: 20, status: "completed" });
  const e = run({ run_id: "e", primary_score_m: null, status: "stopped" });
  const rows = [a, b, c, d, e];
  const ids = (rs: Run[]) => rs.map((r) => r.run_id);

  it("numbers start best-first and the third click restores the server order", () => {
    let s = nextSort(null, "score");
    expect(s).toEqual({ key: "score", dir: -1 });
    s = nextSort(s, "score");
    expect(s).toEqual({ key: "score", dir: 1 });
    s = nextSort(s, "score");
    expect(s).toBeNull();
  });
  it("text starts A-Z", () => {
    expect(nextSort(null, "run")).toEqual({ key: "run", dir: 1 });
    expect(nextSort({ key: "run", dir: 1 }, "run")).toEqual({ key: "run", dir: -1 });
    expect(nextSort({ key: "run", dir: -1 }, "run")).toBeNull();
  });
  it("another column starts over, and a column that cannot sort changes nothing", () => {
    expect(nextSort({ key: "score", dir: 1 }, "flights")).toEqual({ key: "flights", dir: -1 });
    expect(nextSort(null, "sig")).toBeNull();
  });
  it("missing values last in either direction, ties keep server order", () => {
    expect(ids(sortRuns(rows, { key: "score", dir: -1 }))).toEqual(["B", "d", "a", "c", "e"]);
    expect(ids(sortRuns(rows, { key: "score", dir: 1 }))).toEqual(["a", "d", "B", "c", "e"]);
    expect(ids(sortRuns(rows, { key: "status", dir: 1 }))).toEqual(["a", "d", "B", "c", "e"]);
  });
  it("text sorts without regard to case", () => {
    expect(ids(sortRuns(rows, { key: "run", dir: 1 }))).toEqual(["a", "B", "c", "d", "e"]);
  });
  it("no sort is the server order, as a copy", () => {
    const out = sortRuns(rows, null);
    expect(ids(out)).toEqual(ids(rows));
    expect(out).not.toBe(rows);
  });
  it("cost sorts only a known amount", () => {
    const k = run({ run_id: "k", cost: { usd: 0.5, status: "complete" } });
    const l = run({ run_id: "l", cost: { usd: 0.1, status: "lower_bound" } });
    const u = run({ run_id: "u", cost: { usd: 9, status: "unpriced" } });
    expect(ids(sortRuns([u, k, l], { key: "cost", dir: -1 }))).toEqual(["k", "l", "u"]);
  });
});

describe("filter", () => {
  const q = run({
    run_id: "Qwen_run",
    model: "unsloth/Qwen4-GGUF",
    mode: "iterative",
    status: "completed",
    endpoint: "local",
  });
  const g = run({
    run_id: "glider_1",
    model: null,
    mode: "one_shot",
    status: "failed",
    endpoint: null,
  });
  it("matches id, model, display name, mode, its label, status and endpoint, ignoring case", () => {
    expect(filterRuns([q, g], "qwen", label)).toEqual([q]);
    expect(filterRuns([q, g], "gguf", label)).toEqual([q]);
    expect(filterRuns([q, g], "one-shot", label)).toEqual([g]);
    expect(filterRuns([q, g], "one_shot", label)).toEqual([g]);
    expect(filterRuns([q, g], "failed", label)).toEqual([g]);
    expect(filterRuns([q, g], "local", label)).toEqual([q]);
    expect(filterRuns([q, g], "nothing", label)).toEqual([]);
  });
  it("an empty filter shows everything", () => {
    expect(filterRuns([q, g], "", label)).toEqual([q, g]);
  });
});

describe("delete eligibility", () => {
  const done = run({ run_id: "done", can_delete: true });
  const live = run({ run_id: "live", status: "running", can_delete: false });
  const hidden = run({ run_id: "hidden", can_delete: true });
  it("counts only runs that are shown, selected and can go", () => {
    const sel = new Set(["done", "live", "hidden", "gone"]);
    expect(deletableIds([done, live], sel)).toEqual(["done"]); // hidden is not shown; gone does not exist
    expect(deletableIds([done, live, hidden], new Set(["live"]))).toEqual([]);
    expect(deletableIds([done, live, hidden], new Set())).toEqual([]);
  });
});

describe("flight segments", () => {
  const pts: [number, number][] = [
    [0, 1],
    [1, 2],
    [2, 3],
    [3, 2],
    [4, 0],
  ];
  it("an intact flight is one segment", () => {
    expect(flightSegs({ points: pts })).toEqual([[pts, false, false]]);
  });
  it("a structural failure draws normally to the break and the rest in the break colour", () => {
    const segs = flightSegs({ points: pts, structural_failure: true, break_index: 2 });
    expect(segs).toHaveLength(2);
    expect(segs[0]).toEqual([pts.slice(0, 3), false, false]);
    expect(segs[1]).toEqual([pts.slice(2), true, true]);
  });
  it("a failure without a usable break index is broken whole", () => {
    expect(flightSegs({ points: pts, structural_failure: true })).toEqual([[pts, true, false]]);
    expect(flightSegs({ points: pts, structural_failure: true, break_index: 0 })).toEqual([
      [pts, true, false],
    ]);
    expect(flightSegs({ points: pts, structural_failure: true, break_index: null })).toEqual([
      [pts, true, false],
    ]);
  });
  it("fewer than two points draws nothing", () => {
    expect(flightSegs({ points: [[0, 0]] })).toEqual([]);
    expect(flightSegs({})).toEqual([]);
  });
});

describe("a row's paths", () => {
  const f = (over: Partial<FlightPath> = {}): FlightPath => ({
    index: 1,
    wind: "calm",
    x_land_m: 10,
    points: [
      [0, 1],
      [1, 1],
      [2, 0],
    ],
    ...over,
  });
  it("consecutive paths of one look share a mark, in drawing order", () => {
    const runs = pathRuns([f(), f(), f({ structural_failure: true }), f()], false);
    expect(runs.map((r) => [r.kind, r.paths.length])).toEqual([
      ["faint", 2],
      ["break", 1],
      ["faint", 1],
    ]);
  });
  it("the newest flight of a live row is emphasised, but never its broken tail", () => {
    const live = pathRuns([f(), f(), f()], true);
    expect(live.map((r) => [r.kind, r.paths.length])).toEqual([
      ["faint", 2],
      ["latest", 1],
    ]);
    const broken = pathRuns([f(), f({ structural_failure: true, break_index: 1 })], true);
    expect(broken.map((r) => r.kind)).toEqual(["faint", "latest", "break"]);
    expect(pathRuns([f(), f()], false).every((r) => r.kind === "faint")).toBe(true);
  });
  it("a whole-broken newest flight on a live row is a break", () => {
    expect(pathRuns([f(), f({ structural_failure: true })], true).map((r) => r.kind)).toEqual([
      "faint",
      "break",
    ]);
  });
});

describe("best run", () => {
  it("is the highest primary score", () => {
    const a = run({ primary_score_m: 12 });
    const b = run({ primary_score_m: 20 });
    expect(bestRun([a, b, run()])).toBe(b);
  });
  it("a tie goes to the most recently updated", () => {
    const old = run({ primary_score_m: 20, updated_at: 100 });
    const recent = run({ primary_score_m: 20, updated_at: 200 });
    expect(bestRun([old, recent])).toBe(recent);
    expect(bestRun([recent, old])).toBe(recent);
  });
  it("is null when nothing is scored", () => {
    expect(bestRun([run(), run()])).toBeNull();
    expect(bestRun([])).toBeNull();
  });
});

describe("label slots", () => {
  const W = 786;
  const frame = makeFrame(W, 230, FP_PAD, W - FP_PAD, 208.5, 1);
  const ref = col(frame.px(REF_M));
  it("each label takes the right of its line when there is room", () => {
    const pick = pickLabels({
      width: W,
      ref,
      refW: 100,
      best: { x: 200, w: 40 },
      obstacles: [ref, 200],
    });
    expect(pick.r).toMatchObject({ side: "r", row: 0, a: ref + 6 });
    expect(pick.b).toMatchObject({ side: "r", row: 0, a: 209 });
  });
  it("a score label that would run into the reference line goes to its left", () => {
    const best = col(frame.px(REF_M - 4.33));
    const pick = pickLabels({
      width: W,
      ref,
      refW: 100,
      best: { x: best, w: 60 },
      obstacles: [ref, best],
    });
    expect(pick.b).toMatchObject({ side: "l", row: 0 });
    expect(pick.r).toMatchObject({ side: "r", row: 0 });
    // and the two never meet
    expect(pick.b!.a + pick.b!.w).toBeLessThanOrEqual(best);
  });
  it("two labels on one row keep 8 px apart, else one goes to a second row", () => {
    // the best mean just right of the reference: its label to the right collides with the reference's label
    const best = ref + 30;
    const pick = pickLabels({
      width: W,
      ref,
      refW: 100,
      best: { x: best, w: 60 },
      obstacles: [ref, best],
    });
    const same = pick.b!.row === pick.r.row;
    if (same) {
      const [l, r] = pick.b!.a < pick.r.a ? [pick.b!, pick.r] : [pick.r, pick.b!];
      expect(l.a + l.w + 8).toBeLessThanOrEqual(r.a);
    } else expect(pick.b!.row + pick.r.row).toBe(1);
  });
  it("no label runs through a line or marker", () => {
    const others = [ref + 120, ref + 160, ref + 200];
    const best = ref + 20;
    const pick = pickLabels({
      width: W,
      ref,
      refW: 100,
      best: { x: best, w: 60 },
      obstacles: [ref, best, ...others],
    });
    for (const t of [pick.b!, pick.r]) {
      const own = t === pick.b ? best : ref;
      for (const o of [ref, best, ...others])
        if (o !== own) expect(o < t.a - 2 || o > t.a + t.w + 2).toBe(true);
    }
  });
  it("with no scored run there is only the reference's label", () => {
    const pick = pickLabels({ width: W, ref, refW: 100, best: null, obstacles: [ref] });
    expect(pick.b).toBeNull();
    expect(pick.r).toMatchObject({ side: "r", row: 0 });
  });
  it("when nothing fits it still returns slots, never nothing", () => {
    const pick = pickLabels({
      width: 60,
      ref: 30,
      refW: 100,
      best: { x: 20, w: 60 },
      obstacles: [30, 20],
    });
    expect(pick.r).toBeDefined();
    expect(pick.b).not.toBeNull();
  });
});

describe("the field plate", () => {
  const f = (pts: [number, number][], over: Partial<FlightPath> = {}): FlightPath => ({
    index: 1,
    wind: "calm",
    x_land_m: 5,
    points: pts,
    ...over,
  });
  const line: [number, number][] = [
    [0, 1],
    [5, 2],
    [10, 0],
  ];
  it("counts the flights that have a path to draw", () => {
    const a = run({ run_id: "a", primary_score_m: 10 });
    const b = run({ run_id: "b", primary_score_m: 5 });
    const c = run({ run_id: "c" });
    const data = new Map<string, PathsData>([
      ["a", { flights: [f(line), f(line), f([[0, 0]])] }],
      ["b", { flights: [f(line, { structural_failure: true, break_index: 1 })] }],
    ]);
    const out = fieldPaths({ runs: [a, b, c], data, failed: new Set() });
    expect(out.flights).toBe(3);
    // the best run's paths again, on top
    expect(out.best.flatMap((r) => r.paths)).toHaveLength(2);
    expect(out.paths.map((r) => r.kind)).toEqual(["faint", "break"]);
  });
  it("says plainly what could not be loaded", () => {
    expect(fieldLead(14, 0, 14)).toBe("All test flights from 14 runs.");
    expect(fieldLead(1, 0, 1)).toBe("All test flights from 1 run.");
    expect(fieldLead(14, 3, 11)).toBe("Test flights from 11 of 14 runs.");
    expect(fieldLead(14, 14, 0)).toBe("Flight paths could not be loaded.");
  });
  it("marks the other scored runs once per column, never on the best run's", () => {
    const best = run({ run_id: "best", primary_score_m: 20 });
    const x = run({ run_id: "x", primary_score_m: 10 });
    const same = run({ run_id: "same", primary_score_m: 10.001 });
    const onBest = run({ run_id: "onbest", primary_score_m: 20.001 });
    const none = run({ run_id: "none" });
    const column = (m: number) => Math.floor(m * 10) + 0.5;
    expect(otherMeans([best, x, same, onBest, none], best, column)).toEqual([100.5]);
  });
});

describe("frame", () => {
  it("maps metres to pixel columns across the plot and back", () => {
    const f = rowFrame(308);
    expect(f.px(0)).toBe(0);
    expect(f.px(50)).toBe(308);
    expect(f.px(10)).toBeCloseTo(61.6);
    expect(f.m(f.px(33.3))).toBeCloseTo(33.3);
    expect(f.xDomain).toEqual([0, 50]);
  });
  it("puts the ground line at its pixel row and altitude at a fixed scale", () => {
    const f = rowFrame(308);
    expect(f.py(0)).toBe(45.5);
    expect(f.py(9)).toBe(45.5 - 36);
    expect(f.z(f.py(3.3))).toBeCloseTo(3.3);
    expect(f.zDomain[1]).toBeCloseTo(45.5 / 4);
  });
  it("snaps to whole pixel columns and tenths", () => {
    expect(col(61.6)).toBe(61.5);
    expect(col(0)).toBe(0.5);
    expect(r1(12.349)).toBe(12.3);
    expect(r1(12.35)).toBeCloseTo(12.4);
  });
  it("uses the wide ticks and mean from 8 px/m", () => {
    expect(isWide(399)).toBe(false);
    expect(isWide(400)).toBe(true);
    expect(isWide(308)).toBe(false);
  });
  it("names a row's plot by what it holds", () => {
    expect(rowLabel(null, false)).toBe("Flight paths");
    expect(rowLabel(null, true)).toBe("Flight paths did not load");
    expect(rowLabel({ flights: [], seeds: [] }, false)).toBe("0 test flights");
    expect(
      rowLabel(
        { flights: [{ index: 1, wind: "calm", x_land_m: 1 }], seeds: [{ x_land_m: 1 }] },
        false,
      ),
    ).toBe("1 test flight, 1 held-out landing");
  });
});

describe("paths cache", () => {
  const r = { status: "completed", flights_used: 3, primary_score_m: 12.5 };
  it("keys a run by what changes its paths", () => {
    expect(sigKey(r)).toBe("completed|3|12.5");
    expect(sigKey({ ...r, flights_used: 4 })).not.toBe(sigKey(r));
    expect(sigKey({ ...r, primary_score_m: null })).toBe("completed|3|null");
  });
  it("retries after 10 s, then 30 s, then every 60 s", () => {
    expect(RETRY_MS).toEqual([10_000, 30_000, 60_000]);
    expect([1, 2, 3, 4, 9].map(retryDelay)).toEqual([10_000, 30_000, 60_000, 60_000, 60_000]);
    expect(retryDelay(0)).toBe(10_000);
  });
  it("an entry answers for its own key, and a failure only until its backoff has passed", () => {
    const key = sigKey(r);
    expect(isFresh(undefined, key, 0)).toBe(false);
    expect(isFresh({ key, data: {} }, key, 0)).toBe(true);
    expect(isFresh({ key: "other", data: {} }, key, 0)).toBe(false);
    const failed = { key, data: null, failed: true, tries: 1, at: 1000 };
    expect(isFresh(failed, key, 1000 + 9_999)).toBe(true);
    expect(isFresh(failed, key, 1000 + 10_000)).toBe(false);
    expect(isFresh({ ...failed, tries: 2 }, key, 1000 + 29_999)).toBe(true);
    expect(isFresh({ ...failed, tries: 2 }, key, 1000 + 30_000)).toBe(false);
  });
});

describe("the paths loader", () => {
  interface Pending {
    id: string;
    resolve: (d: PathsData) => void;
    reject: (e: Error) => void;
  }
  function setup() {
    const calls: Pending[] = [];
    let now = 0;
    const loader = new PathLoader(
      (id) =>
        new Promise<PathsData>((resolve, reject) => {
          calls.push({ id, resolve, reject });
        }),
      () => now,
    );
    const runs = new Map<string, Run>();
    const add = (over: Partial<Run>) => {
      const r = run(over);
      runs.set(r.run_id, r);
      loader.setRuns(runs);
      return r;
    };
    loader.activate();
    return { loader, calls, add, runs, tick: (ms: number) => (now += ms) };
  }
  const flush = () => new Promise((r) => setTimeout(r, 0));

  it("fetches at most three at a time and starts the next as one finishes", async () => {
    const { loader, calls, add } = setup();
    expect(MAX_INFLIGHT).toBe(3);
    const rs = [1, 2, 3, 4, 5].map((i) => add({ run_id: `r${i}` }));
    for (const r of rs) loader.ensure(r);
    expect(calls.map((c) => c.id)).toEqual(["r1", "r2", "r3"]);
    expect(loader.getState()).toMatchObject({ inflight: 3, pending: 2 });
    expect(loader.settled).toBe(false);
    calls[0]!.resolve({ flights: [] });
    await flush();
    expect(calls.map((c) => c.id)).toEqual(["r1", "r2", "r3", "r4"]);
    for (const c of calls.slice(1)) c.resolve({ flights: [] });
    await flush();
    calls[4]!.resolve({ flights: [] });
    await flush();
    expect(loader.settled).toBe(true);
    expect(loader.getState().cache.size).toBe(5);
  });
  it("fetches a run once per key, and again when its key changes", async () => {
    const { loader, calls, add, runs } = setup();
    const r = add({ run_id: "a", status: "running", flights_used: 1 });
    loader.ensure(r);
    loader.ensure(r); // on its way: one request
    expect(calls).toHaveLength(1);
    calls[0]!.resolve({ flights: [] });
    await flush();
    loader.ensure(r); // cached
    expect(calls).toHaveLength(1);
    const next = { ...r, flights_used: 2 };
    runs.set("a", next);
    loader.ensure(next);
    expect(calls).toHaveLength(2);
    // meanwhile the old data stays for the cell to draw
    expect(loader.getState().cache.get("a")?.data).toEqual({ flights: [] });
  });
  it("never fetches a queued run", () => {
    const { loader, calls, add } = setup();
    loader.ensure(add({ status: "queued" }));
    expect(calls).toHaveLength(0);
    expect(loader.settled).toBe(true);
  });
  it("a failure is retried after its backoff, which grows", async () => {
    const { loader, calls, add, tick } = setup();
    const r = add({ run_id: "f" });
    loader.ensure(r);
    calls[0]!.reject(new Error("boom"));
    await flush();
    expect(loader.getState().cache.get("f")).toMatchObject({ failed: true, tries: 1, data: null });
    tick(9_000);
    loader.ensure(r);
    expect(calls).toHaveLength(1);
    tick(1_000);
    loader.ensure(r);
    expect(calls).toHaveLength(2);
    calls[1]!.reject(new Error("again"));
    await flush();
    expect(loader.getState().cache.get("f")).toMatchObject({ tries: 2 });
    tick(29_000);
    loader.ensure(r);
    expect(calls).toHaveLength(2);
    tick(1_000);
    loader.ensure(r);
    expect(calls).toHaveLength(3);
    calls[2]!.resolve({ flights: [] });
    await flush();
    expect(loader.getState().cache.get("f")).toMatchObject({
      key: sigKey(r),
      data: { flights: [] },
    });
  });
  it("fetches a row when it comes into view, and tells subscribers about each change", async () => {
    const { loader, calls, add } = setup();
    add({ run_id: "v" });
    let seen = 0;
    const off = loader.subscribe(() => seen++);
    loader.setVisible("v", true);
    expect(loader.isVisible("v")).toBe(true);
    expect(calls).toHaveLength(1);
    calls[0]!.resolve({ flights: [] });
    await flush();
    expect(seen).toBeGreaterThan(0);
    loader.setVisible("v", false);
    expect(loader.isVisible("v")).toBe(false);
    off();
  });
  it("stops fetching when put away, and resumes", async () => {
    const calls: string[] = [];
    const loader = new PathLoader((id) => {
      calls.push(id);
      return new Promise<PathsData>(() => {});
    });
    const rs = new Map(["a", "b", "c", "d"].map((id) => [id, run({ run_id: id })]));
    loader.setRuns(rs);
    const stop = loader.activate();
    for (const r of rs.values()) loader.ensure(r);
    expect(calls).toEqual(["a", "b", "c"]);
    stop();
    loader.ensure(run({ run_id: "z" }));
    expect(calls).toEqual(["a", "b", "c"]);
    loader.activate();
    await flush();
    expect(calls).toEqual(["a", "b", "c"]); // three still in flight: the fourth waits
  });
});
