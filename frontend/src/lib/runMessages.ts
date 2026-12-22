import type { DeleteRunsResult, RestoreRunsResult, UnqueueRunsResult } from "./api";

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

/** What taking runs off the queue did. Runs that were no longer there are only worth a word when nothing else happened. */
export function unqueueMessage({ removed, skipped }: UnqueueRunsResult): string {
  const asked = removed.length + skipped.length;
  const started = skipped.filter((s) => s.reason === "already started");
  const other = skipped.filter((s) => s.reason !== "already started" && s.reason !== "not found");
  const parts: string[] = [];
  if (removed.length)
    parts.push(
      `Removed ${removed.length === 1 ? removed[0] : plural(removed.length, "run")} from the queue.`,
    );
  if (started.length) {
    if (removed.length) parts.push(`${started.length} had already started.`);
    else if (asked === 1)
      parts.push(`${started[0]!.run_id} has already started, so it was left running.`);
    else
      parts.push(
        `Nothing removed: ${started.length === asked ? "all " : ""}${plural(started.length, "run")} had already started.`,
      );
  }
  if (other.length)
    parts.push(
      `${plural(other.length, "run")} skipped (${other.map((s) => `${s.run_id}: ${s.reason}`).join("; ")}).`,
    );
  if (parts.length) return parts.join(" ");
  return asked === 1
    ? `${skipped[0]!.run_id} is no longer in the queue.`
    : "Nothing removed: those runs are no longer in the queue.";
}
