// Which parts of the scene show in a view. Pure.

import type { PlateView } from "../run/types";
import type { PlateMode } from "./types";

export interface Visibility {
  world: boolean;
  stage: boolean;
  flight: boolean;
  wind: boolean;
  trails: boolean;
  strobes: boolean;
  glider: boolean;
  ref: boolean;
  refPlane: boolean;
  rule: boolean;
  alt: boolean;
  gridNear: boolean;
  gridFar: boolean;
}

export function visibility(view: PlateView, mode: PlateMode, hasReplay: boolean): Visibility {
  const detail = mode === "detail";
  const worldOn = view !== "model";
  return {
    world: worldOn,
    stage: view === "model",
    flight: worldOn,
    wind: view === "replay",
    trails: view === "exposure",
    strobes: !detail || view === "exposure",
    glider: detail ? view === "model" || hasReplay : false,
    ref: worldOn,
    refPlane: view !== "replay", // Replay keeps only the dashed edge
    rule: view !== "replay", // and the grid + tick labels, not the metre blocks
    alt: view === "exposure" || !detail,
    gridNear: view !== "replay",
    gridFar: view === "replay",
  };
}
