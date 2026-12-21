import type { Flight, SeedResult } from "../run/types";

export function windMarkSVG(wind: string, size?: number): string;
export function breakMarkSVG(size?: number): string;

export interface ProgressionData {
  flights: Flight[];
  score: number | null;
  reference: number | null;
  referenceName: string;
  selected: number | null;
  budget: number | null;
}

export interface Progression {
  update(next: Partial<ProgressionData>): void;
  resize(): void;
  dispose(): void;
}

export function createProgression(
  host: HTMLElement,
  opts?: { onSelect?: (index: number) => void },
): Progression;

export interface Telemetry {
  setFrames(frames: unknown[] | null | undefined): void;
  setCursor(i: number): void;
  resize(): void;
  dispose(): void;
}

export function createTelemetry(
  host: HTMLElement,
  opts?: { onSeek?: (index: number) => void },
): Telemetry;

export function landingRuleSVG(
  seeds: SeedResult[],
  opts?: {
    score?: number | null;
    reference?: number | null;
    referenceName?: string;
    width?: number;
    height?: number;
    compact?: boolean;
  },
): string;
