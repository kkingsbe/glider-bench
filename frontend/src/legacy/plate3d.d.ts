import type { Api } from "./api.js";
import type { LiveDesign, PathsData } from "../home/types";

export interface PlateUpdate {
  paths?: PathsData;
  design?: LiveDesign;
  flights?: PathsData["flights"];
}

export interface Plate {
  update?: (u: PlateUpdate) => void;
  dispose?: () => void;
}

export function createPlate(
  container: HTMLElement,
  opts?: { api: Api; runId: string; mode?: string },
): Promise<Plate | undefined>;
