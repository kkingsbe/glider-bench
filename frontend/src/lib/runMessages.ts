import type { DeleteRunsResult, RestoreRunsResult } from "../legacy/api.js";

const plural = (n: number, one: string, many = `${one}s`): string => `${n} ${n === 1 ? one : many}`;

export interface DeleteToast {
  message: string;
  /** Present when something was deleted: the toast then offers Undo for these trash ids. */
  undoTrashIds: string[] | null;
}

export function deleteToast({ deleted, skipped }: DeleteRunsResult): DeleteToast {
  const first = skipped[0];
  const skip = first
    ? skipped.length === 1 && !deleted.length
      ? `Couldn't delete ${first.run_id}: ${first.reason}.`
      : ` ${plural(skipped.length, "run")} skipped (${skipped.map((s) => `${s.run_id}: ${s.reason}`).join("; ")}).`
    : "";
  const firstDeleted = deleted[0];
  if (!firstDeleted) return { message: skip.trim(), undoTrashIds: null };
  const head =
    deleted.length === 1
      ? `Deleted ${firstDeleted.run_id}.`
      : `Deleted ${plural(deleted.length, "run")}.`;
  return { message: `${head}${skip}`, undoTrashIds: deleted.map((d) => d.trash_id) };
}

export function restoreToastMessage({ restored, skipped }: RestoreRunsResult): string {
  const fail = skipped.length
    ? ` Couldn't restore ${skipped.map((s) => `${s.trash_id.replace(/__[^_]+$/, "")} (${s.reason})`).join(", ")}.`
    : "";
  const first = restored[0];
  const ok =
    first !== undefined
      ? `Restored ${restored.length === 1 ? first : plural(restored.length, "run")}.`
      : "";
  return `${ok}${fail}`.trim();
}
