// The held-out landing rule: the 20 seeds on one 0..max metre rule. Geometry only; LandingRule.tsx draws it.
import type { SeedResult } from "../types";

export interface RuleOptions {
  score?: number | null;
  reference?: number | null;
  width?: number;
  height?: number;
  /** Shorter ticks and marker (use height 44), for a narrow summary band. */
  compact?: boolean;
}

export interface RuleGeometry {
  min: number;
  max: number;
  width: number;
  height: number;
  padL: number;
  padR: number;
  /** The ground line's pixel row. */
  base: number;
  tickH: number;
  capY: number;
  triTip: number;
  triH: number;
  labelY: number;
  /** Start of every 5 m block. */
  blocks: number[];
  /** Labels every 10 m. */
  labels: number[];
  label: string;
}

export function ruleGeometry(seeds: readonly SeedResult[], o: RuleOptions = {}): RuleGeometry {
  const { score = null, reference = null, width = 640, height = 58, compact = false } = o;
  const vals = seeds.map((s) => s.x_land_m);
  const max = Math.max(50, Math.ceil(Math.max(...vals, score || 0, reference || 0) / 5) * 5);
  const min = Math.min(0, Math.floor(Math.min(...vals) / 5) * 5);
  const blocks: number[] = [];
  for (let v = min; v < max; v += 5) blocks.push(v);
  const labels: number[] = [];
  for (let v = Math.ceil(min / 10) * 10 + 0; v <= max; v += 10) labels.push(v);
  const breaks = seeds.filter((s) => s.structural_failure).length;
  return {
    min,
    max,
    width,
    height,
    padL: 14,
    padR: 14,
    base: compact ? 24 : 34,
    tickH: compact ? 11 : 16,
    capY: compact ? 17 : 22,
    triTip: compact ? 14 : 18,
    triH: compact ? 8 : 9,
    labelY: compact ? 16 : 17,
    blocks,
    labels,
    label: `Held-out landings from ${min} to ${max} metres${
      breaks ? `. Break rate ${Math.round((breaks / seeds.length) * 100)}%` : ""
    }`,
  };
}
