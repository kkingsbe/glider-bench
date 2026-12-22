import { describe, expect, it } from "vitest";
import { deleteToast, restoreToastMessage, unqueueMessage } from "./runMessages";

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

describe("unqueueMessage", () => {
  const started = (...ids: string[]) =>
    ids.map((run_id) => ({ run_id, reason: "already started" }));
  const missing = (...ids: string[]) => ids.map((run_id) => ({ run_id, reason: "not found" }));
  const many = (n: number) => Array.from({ length: n }, (_, i) => `r${i}`);

  it("names one removed run and counts several", () => {
    expect(unqueueMessage({ removed: ["m_iter_01"], skipped: [] })).toBe(
      "Removed m_iter_01 from the queue.",
    );
    expect(unqueueMessage({ removed: many(20), skipped: [] })).toBe(
      "Removed 20 runs from the queue.",
    );
  });
  it("says how many had started", () => {
    expect(unqueueMessage({ removed: many(19), skipped: started("a") })).toBe(
      "Removed 19 runs from the queue. 1 had already started.",
    );
    expect(unqueueMessage({ removed: [], skipped: started("m_iter_01") })).toBe(
      "m_iter_01 has already started, so it was left running.",
    );
    expect(unqueueMessage({ removed: [], skipped: started("a", "b", "c") })).toBe(
      "Nothing removed: all 3 runs had already started.",
    );
    expect(unqueueMessage({ removed: [], skipped: [...started("a"), ...missing("b")] })).toBe(
      "Nothing removed: 1 run had already started.",
    );
  });
  it("gives any other reason", () => {
    const odd = { run_id: "x", reason: "has unexpected files" };
    expect(unqueueMessage({ removed: many(2), skipped: [...started("a"), odd] })).toBe(
      "Removed 2 runs from the queue. 1 had already started. 1 run skipped (x: has unexpected files).",
    );
    expect(unqueueMessage({ removed: [], skipped: [odd] })).toBe(
      "1 run skipped (x: has unexpected files).",
    );
  });
  it("mentions runs that were already gone only when nothing else happened", () => {
    expect(unqueueMessage({ removed: ["a"], skipped: missing("b") })).toBe(
      "Removed a from the queue.",
    );
    expect(unqueueMessage({ removed: [], skipped: missing("b") })).toBe(
      "b is no longer in the queue.",
    );
    expect(unqueueMessage({ removed: [], skipped: missing("b", "c") })).toBe(
      "Nothing removed: those runs are no longer in the queue.",
    );
  });
});
