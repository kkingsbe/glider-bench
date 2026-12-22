// The numbers on the 3D view's HUD, per view, as data. Pure; the component draws them.

import type { Design, Flight, FlightSet, PlateView, Reference, Replay, ReplayFrame } from "./types";

export type HudClass = "" | "brk" | "ok" | "note";

export interface HudRow {
  k: string;
  v: string;
  /** "pass" / "fail": a mark drawn before `v`. */
  icon?: "pass" | "fail";
  cls?: HudClass;
  /** Stays when the stage is too small to spare the room (the HUD is compact). */
  core: boolean;
}

export interface Hud {
  rows: HudRow[];
  /** Static views only: text under the rows. */
  tail: string;
}

type Raw = [string, string, HudClass?, ("pass" | "fail")?];

const rows = (raw: Raw[], core?: string[]): HudRow[] =>
  raw.map(([k, v, cls, icon]) => ({
    k,
    v,
    ...(cls ? { cls } : {}),
    ...(icon ? { icon } : {}),
    core: !core || core.includes(k),
  }));

const words = (s: unknown) => String(s).replace(/_/g, " ");

/** "—" for a missing angle, else degrees with one decimal. */
export const angle = (v: number | null | undefined): string =>
  v == null ? "—" : `${v.toFixed(1)}°`;

export function replayRows(rep: Replay, f: ReplayFrame): HudRow[] {
  const stress = f.peak_stress_ratio >= 1 ? "brk" : "";
  const heldOut = rep.kind === "held_out";
  const raw: Raw[] = [
    [heldOut ? "Held-out" : "Flight", `#${rep.index} ${words(rep.wind)}`],
    ["t", `${f.t.toFixed(2)} s`],
    ["x / y / z", `${f.x.toFixed(2)} / ${f.y.toFixed(2)} / ${f.z.toFixed(2)} m`],
    ["Airspeed", `${f.airspeed.toFixed(2)} m/s`],
    ["alpha / beta", [f.alpha_deg, f.beta_deg].map(angle).join(" / ")],
    [
      "Roll / pitch / yaw",
      `${f.roll_deg.toFixed(0)}° / ${f.pitch_deg.toFixed(0)}° / ${f.yaw_deg.toFixed(0)}°`,
    ],
    [
      "Load / stress",
      `${f.load_factor_g.toFixed(2)} g / ${(f.peak_stress_ratio * 100).toFixed(0)}%`,
      stress,
    ],
  ];
  if (heldOut) {
    raw.push(["Airframe", "as scored"]);
    if (rep.source === "reflown")
      raw.push(["Replay", "flown again,\nsame landing as scored", "note"]);
  } else {
    // Flights logged before airframes were recorded can only be shown with the current design.
    const recorded = rep.airframe_source === "flight_record";
    raw.push([
      "Airframe",
      recorded ? "as flown" : "current design\n(not recorded for this flight)",
      recorded ? "" : "note",
    ]);
  }
  if (rep.termination && rep.termination !== "ground_contact")
    raw.push(["Ended", words(rep.termination), "brk"]);
  return rows(raw, ["Flight", "Held-out", "t", "Airspeed", "Ended"]);
}

export const SET_LABEL: Record<FlightSet, string> = {
  test: "Test flights",
  held_out: "Held-out flights",
};

export function exposureRows(
  flights: readonly Flight[],
  selected: Flight | null,
  reference: Reference | null,
  set: FlightSet = "test",
  drawn = flights.length,
): HudRow[] {
  const n = flights.length;
  const raw: Raw[] = [[SET_LABEL[set], drawn < n ? `${n}, ${drawn} drawn` : `${n}`]];
  const first = flights[0];
  if (first) {
    const best = flights.reduce((m, f) => (f.x_land_m > m.x_land_m ? f : m), first);
    raw.push(["Best", `${best.x_land_m.toFixed(1)} m · #${best.index}`]);
  }
  if (reference && reference.primary_score_m != null)
    raw.push([`${reference.name ?? ""}`, `${reference.primary_score_m.toFixed(2)} m`]);
  if (selected) {
    raw.push(["Playing", `#${selected.index} ${words(selected.wind)}`]);
    // Only a ground contact is a landing; a flight cut off by the time limit or a solver failure is not.
    const notLanded = !!selected.termination && selected.termination !== "ground_contact";
    raw.push([notLanded ? "Reached" : "Landed", `${selected.x_land_m.toFixed(2)} m`]);
    if (notLanded) raw.push(["Ended", words(selected.termination), "brk"]);
    raw.push(["Peak stress", `${((selected.peak_stress_ratio ?? 0) * 100).toFixed(0)}%`]);
    raw.push([
      "Break",
      selected.structural_failure
        ? String(selected.break_component || "yes")
            .replace(/^surface:/, "")
            .replace(/:/g, " ")
        : "none",
      selected.structural_failure ? "brk" : "",
    ]);
  }
  return rows(raw, flights.length ? ["Best", "Playing", "Landed", "Reached", "Ended"] : undefined);
}

export function designHud(d: Design | null | undefined): Hud {
  if (!d || !d.exists) return { rows: rows([["Design", "No design.yaml yet"]]), tail: "" };
  // the error text is a sibling of the list, not a child of it
  const tail = !d.valid && d.errors && d.errors.length ? d.errors.slice(0, 2).join("; ") : "";
  const cg = d.cg_frame_m || d.cg_m;
  return {
    rows: rows(
      [
        ["Design", d.name || "unnamed"],
        [
          "Static check",
          d.valid ? "passed" : "failed",
          d.valid ? "ok" : "brk",
          d.valid ? "pass" : "fail",
        ],
        ["Mass", d.mass_kg != null ? `${(d.mass_kg * 1000).toFixed(1)} g` : "—"],
        ["v_max", d.v_max_mps != null ? `${d.v_max_mps.toFixed(1)} m/s` : "—"],
        ["Span", d.span_m != null ? `${d.span_m.toFixed(2)} m` : "—"],
        ["Length", d.length_m != null ? `${d.length_m.toFixed(2)} m` : "—"],
        ["CG x", cg && cg[0] != null ? `${(cg[0] * 1000).toFixed(1)} mm` : "—"],
        [
          "Launch",
          d.launch
            ? `${d.launch.speed_mps.toFixed(1)} m/s @ ${d.launch.elevation_deg.toFixed(1)}°`
            : "—",
        ],
      ],
      ["Design", "Static check", "Mass"],
    ),
    tail,
  };
}

export interface HudInput {
  view: PlateView;
  /** Which flights `flights` and `flightIndex` are. */
  set?: FlightSet;
  flights: readonly Flight[];
  /** How many of them have a path on the plate. */
  drawn?: number;
  design: Design | null | undefined;
  reference: Reference | null;
  /** The plate's replay and the frame it is on, once a flight is loaded. */
  replay: Replay | null;
  frameIdx: number;
  /** The flight the plate has selected. */
  flightIndex: number | null;
}

export function hudFor(i: HudInput): Hud {
  if (i.view !== "model" && !i.flights.length)
    return { rows: rows([[SET_LABEL[i.set ?? "test"], "None yet"]]), tail: "" };
  if (i.view === "replay" && i.replay && i.replay.frames.length) {
    const f = i.replay.frames[Math.min(i.frameIdx, i.replay.frames.length - 1)];
    if (f) return { rows: replayRows(i.replay, f), tail: "" };
  }
  if (i.view === "exposure") {
    const sel =
      i.flightIndex != null ? (i.flights.find((f) => f.index === i.flightIndex) ?? null) : null;
    return { rows: exposureRows(i.flights, sel, i.reference, i.set, i.drawn), tail: "" };
  }
  return designHud(i.design);
}

/** The HUD drops to its core rows on a small stage; decided by the stage's own size, not the window's. */
export const hudCompact = (w: number, h: number): boolean => h < 420 || w < 520;
