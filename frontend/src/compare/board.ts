import { useEffect, useState } from "react";
import type { Flight } from "./plate";
import type { Gliders } from "./outline";
import type { TableColumn, TableModel } from "./table";

/** What the wide table and the phone's list are both given. */
export interface BoardProps {
  model: TableModel;
  /** Index of the class the rows are sorted by. */
  sorted: number;
  flights: Record<string, Flight[]>;
  gliders: Gliders;
  /** What the table shows; when it changes the rows slide and the flights are drawn again. */
  scene: string;
  /** False once the scene has moved in, or the window was resized: nothing flies twice. */
  fresh: boolean;
  /** The model the whole page shares: pointed at, else kept, else the leader. */
  marked: string | null;
  /** The setup under the pointer or the focus. */
  pointed: string | null;
  onSort: (classId: string) => void;
  /** The setups whose rows are open. */
  open: ReadonlySet<string>;
  onToggle: (setup: string) => void;
}

/** How long a new scene's movement is given: its 760 ms, and a little to spare. */
const MOVED_IN_MS = 900;

/**
 * True for a new scene, until it has moved in or the window is resized. A row that a refresh puts
 * in another place is inserted again, and would otherwise run its animations again.
 */
export function useFresh(scene: string): boolean {
  const [state, set] = useState({ scene, over: false });
  if (state.scene !== scene) set({ scene, over: false });
  useEffect(() => {
    const over = () => set((s) => (s.over ? s : { ...s, over: true }));
    const timer = setTimeout(over, MOVED_IN_MS);
    window.addEventListener("resize", over);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("resize", over);
    };
  }, [scene]);
  return state.scene !== scene || !state.over;
}

/** The widths of the time and tokens columns, px: room for "12 h 59 min" and "15.8M". */
export const USE_WIDTHS = [84, 54] as const;
/** The least the plate may be beside them. Five classes fit at 1280 px, also beside a scrollbar. */
const PLATE_MIN = 400;

/**
 * Whether the plate stays wide enough beside time and tokens, in a table `width` px wide with
 * `classes` class columns. The other widths are those of CompareTable.module.css.
 */
export function timeFits(width: number, classes: number, small: boolean): boolean {
  const many = classes > 3;
  const name = small ? 176 : many ? 224 : 250;
  const each = small ? (many ? 66 : 80) : many ? 90 : 118;
  return width - name - classes * each - USE_WIDTHS[0] - USE_WIDTHS[1] >= PLATE_MIN;
}

export interface Pin {
  own: "reference" | "starter";
  label: string;
}

/** The rows that stay on top: only those the table has a number for. */
export function pinsOf(columns: readonly TableColumn[]): Pin[] {
  const pins: Pin[] = [
    { own: "reference", label: "Reference glider" },
    { own: "starter", label: "Starter design" },
  ];
  return pins.filter((p) => columns.some((c) => c[p.own] !== null));
}
