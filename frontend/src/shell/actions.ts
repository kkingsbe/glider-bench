import { dialogs } from "../dialogs/store";
import type { SourceMeta } from "../dialogs/types";
import api from "../lib/api";
import { hashToPath } from "../lib/routes";
import { deleteToast, restoreToastMessage, unqueueMessage } from "../lib/runMessages";
import { theme } from "../lib/theme";
import { showToast } from "../lib/toast";
import type { ShellCtx } from "./types";

export interface ShellDeps {
  /** Router navigation to a path such as "/run/x". */
  navigate: (path: string) => void;
  isHome: () => boolean;
  /** Re-mounts the current page. */
  remount: () => void;
  refreshEndpointStatus: () => void;
}

async function restoreRuns(trashIds: string[]) {
  try {
    const result = await api.restoreRuns(trashIds);
    showToast(restoreToastMessage(result));
    if (result.restored.length) {
      window.dispatchEvent(
        new CustomEvent("mc:runs-created", { detail: { ids: result.restored } }),
      );
    }
  } catch (e) {
    showToast(`Undo failed: ${e instanceof Error ? e.message : String(e)}`);
  }
}

/** Undo for queueing: takes the runs that are still waiting off the queue again. */
async function undoQueued(ids: string[]) {
  try {
    showToast(unqueueMessage(await api.unqueueRuns(ids)));
    window.dispatchEvent(new CustomEvent("mc:runs-changed"));
  } catch (e) {
    showToast(`Undo failed: ${e instanceof Error ? e.message : String(e)}`);
  }
}

/** Moves runs to the trash and offers Undo. Resolves to the ids actually deleted. */
async function deleteRuns(ids: string[]): Promise<string[]> {
  const result = await api.deleteRuns(ids);
  if (result.deleted.length) window.dispatchEvent(new CustomEvent("mc:runs-changed"));
  const { message, undoTrashIds } = deleteToast(result);
  if (!undoTrashIds) {
    showToast(message);
    return [];
  }
  showToast(message, { action: { label: "Undo", run: () => void restoreRuns(undoTrashIds) } });
  return result.deleted.map((d) => d.run_id);
}

/** Builds the shell `ctx` and the dialog openers; created once per shell. */
export function createShell(deps: ShellDeps) {
  /** `from`: a run's meta, to queue it again with the same settings. */
  function openNewRun({ from = null }: { from?: unknown } = {}) {
    dialogs.openNewRun({
      from: from as SourceMeta | null,
      onCreated: (ids) => {
        showToast(ids.length === 1 ? `Queued ${ids[0]}` : `Queued ${ids.length} runs`, {
          action: { label: "Undo", run: () => void undoQueued(ids) },
        });
        if (!deps.isHome()) ctx.navigate("#/");
        window.dispatchEvent(new CustomEvent("mc:runs-created", { detail: { ids } }));
        deps.refreshEndpointStatus();
      },
    });
  }

  function openEndpoints() {
    dialogs.openEndpoints({ onChange: deps.refreshEndpointStatus });
  }

  const ctx: ShellCtx = {
    api,
    navigate(hash) {
      if (window.location.hash === hash) deps.remount();
      else deps.navigate(hashToPath(hash));
    },
    theme,
    toast: showToast,
    deleteRuns,
    runAgain: (meta) => openNewRun({ from: meta }),
  };

  return { ctx, openNewRun, openEndpoints };
}
