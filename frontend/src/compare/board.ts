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
  /** The setup under the pointer or the focus. */
  lit: string | null;
  onSort: (classId: string) => void;
  /** The setups whose rows are open. */
  open: ReadonlySet<string>;
  onToggle: (setup: string) => void;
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
