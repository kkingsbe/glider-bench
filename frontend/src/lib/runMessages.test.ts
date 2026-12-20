import { describe, expect, it } from "vitest";
import { deleteToast, restoreToastMessage } from "./runMessages";

const d = (n: number) => ({ run_id: `run${n}`, trash_id: `run${n}__t` });

describe("deleteToast", () => {
  it("names a single deleted run and offers undo", () => {
    expect(deleteToast({ deleted: [d(1)], skipped: [] })).toEqual({
      message: "Deleted run1.",
      undoTrashIds: ["run1__t"],
    });
  });

  it("counts several and appends skipped runs", () => {
    const r = deleteToast({
      deleted: [d(1), d(2)],
      skipped: [{ run_id: "live", reason: "still running" }],
    });
    expect(r.message).toBe("Deleted 2 runs. 1 run skipped (live: still running).");
    expect(r.undoTrashIds).toEqual(["run1__t", "run2__t"]);
  });

  it("explains a lone skipped run without undo", () => {
    expect(deleteToast({ deleted: [], skipped: [{ run_id: "x", reason: "running" }] })).toEqual({
      message: "Couldn't delete x: running.",
      undoTrashIds: null,
    });
  });

  it("lists several skipped runs when none were deleted", () => {
    const r = deleteToast({
      deleted: [],
      skipped: [
        { run_id: "a", reason: "r1" },
        { run_id: "b", reason: "r2" },
      ],
    });
    expect(r.message).toBe("2 runs skipped (a: r1; b: r2).");
  });
});

describe("restoreToastMessage", () => {
  it("names one run or counts several", () => {
    expect(restoreToastMessage({ restored: ["a"], skipped: [] })).toBe("Restored a.");
    expect(restoreToastMessage({ restored: ["a", "b"], skipped: [] })).toBe("Restored 2 runs.");
  });

  it("reports failures, stripping the trash suffix", () => {
    expect(
      restoreToastMessage({
        restored: [],
        skipped: [{ trash_id: "run1__20260101", reason: "name taken" }],
      }),
    ).toBe("Couldn't restore run1 (name taken).");
    expect(
      restoreToastMessage({ restored: ["a"], skipped: [{ trash_id: "b__1", reason: "gone" }] }),
    ).toBe("Restored a. Couldn't restore b (gone).");
  });
});
