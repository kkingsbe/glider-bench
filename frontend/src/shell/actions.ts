import api from "../legacy/api.js";
import { hashToPath } from "../lib/routes";
import { deleteToast, restoreToastMessage } from "../lib/runMessages";
import { theme } from "../lib/theme";
import { showToast } from "../lib/toast";
import type { LegacyCtx } from "../legacyTypes";

export interface ShellDeps {
  /** Router navigation to a path such as "/run/x". */
  navigate: (path: string) => void;
  isHome: () => boolean;
  /** Re-mounts the current legacy page. */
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

type NewRunModule = typeof import("../legacy/newrun.js");
let newrunMod: Promise<NewRunModule> | null = null;
const loadNewrun = () => (newrunMod ??= import("../legacy/newrun.js"));

/** Builds the legacy `ctx` and the dialog openers; created once per shell. */
export function createShell(deps: ShellDeps) {
  /** `from`: a run's meta, to queue it again with the same settings. */
  async function openNewRun({ from = null }: { from?: unknown } = {}) {
    const m = await loadNewrun();
    m.openNewRun({
      api,
      from,
      onCreated: (ids) => {
        showToast(ids.length === 1 ? `Queued ${ids[0]}` : `Queued ${ids.length} runs`);
        if (!deps.isHome()) ctx.navigate("#/");
        window.dispatchEvent(new CustomEvent("mc:runs-created", { detail: { ids } }));
        deps.refreshEndpointStatus();
      },
    });
  }

  async function openEndpoints() {
    const m = await loadNewrun();
    m.openEndpointManager({ api, onChange: deps.refreshEndpointStatus });
  }

  const ctx: LegacyCtx = {
    api,
    navigate(hash) {
      if (window.location.hash === hash) deps.remount();
      else deps.navigate(hashToPath(hash));
    },
    theme,
    toast: showToast,
    deleteRuns,
    runAgain: (meta) => void openNewRun({ from: meta }),
  };

  return { ctx, openNewRun, openEndpoints };
}
