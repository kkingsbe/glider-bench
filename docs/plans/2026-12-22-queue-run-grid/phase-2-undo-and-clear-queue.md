# Phase 2: Undo and Clear queue

Part of [Queue a grid of runs from one dialog](README.md). Read that first.

**Goal:** A submission can be taken back from its own message, and the queue can be emptied from "Up next". Neither of them, nor Remove on a single run, ever stops a run that has started.

**Starts from:** Phase 1. Its preview (`stub-model`, `mission-control-grid`, `frontend-grid`) is used here too. Today the only way off the queue is Remove, which calls `POST /api/run/<id>/stop`. That deletes a queued run, but stops one that has just started.

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. The server takes waiting runs off the queue

- [x] Done

`POST /api/runs/unqueue` removes the runs it is given that are still waiting, and skips the rest with a reason. It holds the launcher's lock for the whole request, so the scheduler can't start one of them halfway through. Repeated ids count once.

| Situation | Outcome |
| --- | --- |
| Queued, with nothing in its folder but `run.json` | Removed |
| Any other status, finished ones included | Skipped: `already started` |
| No such run, or an id that isn't a valid run name | Skipped: `not found` |
| Queued, but its folder has other files | Skipped: `has unexpected files`. The folder is left alone, as Stop does today |
| Its folder can't be deleted because a file is open | Skipped: `in use by another program`. The run stays queued |

A request that isn't a non-empty list of text ids is a 400, by the same check that deleting uses. `POST /api/run/<id>/stop` doesn't change.

- **Files:** modify `src/gliderbench/mission_control/launcher.py`, `src/gliderbench/mission_control/server.py`, `tests/test_mission_control.py`.
- **Interfaces:** `RunLauncher.unqueue_runs(body) -> dict`, with the request and response given under "Taking runs off the queue" in the README. `removed` keeps the order of the request.
- **Tests:** each row of the table; a list mixing all of them removes only the waiting ones; a running run in the list gets no `stop_requested` file; after a whole grid is removed, the scheduler starts nothing; bad requests are refused.
- **Done when:** `tests/test_mission_control.py` passes.

### 2. The page can ask for it, and say what happened

- [x] Done

The API module has the new request, and a plain function turns its answer into the message to show:

| Answer | Message |
| --- | --- |
| One removed | *Removed m_iter_01 from the queue.* |
| Several removed | *Removed 20 runs from the queue.* |
| Some had started | *Removed 19 runs from the queue. 1 had already started.* |
| One asked for, and it had started | *m_iter_01 has already started, so it was left running.* |
| Several asked for, and all had started | *Nothing removed: all 3 runs had already started.* |
| Skipped for another reason | The run and the reason are added the way `deleteToast` does it: *1 run skipped (x: has unexpected files).* |

A run that is `not found` is already off the queue, so it isn't mentioned unless nothing else happened.

- **Files:** modify `frontend/src/lib/api.ts`, `frontend/src/lib/api.test.ts`, `frontend/src/lib/runMessages.ts`, `frontend/src/lib/runMessages.test.ts`.
- **Interfaces:** `unqueueRuns(runIds: string[]): Promise<UnqueueRunsResult>` on `Api`, and `unqueueMessage(result: UnqueueRunsResult): string`, where `UnqueueRunsResult` is the response in the README.
- **Tests:** every row of the table; the request's method, address and body. Test the request in `api.test.ts` itself: `apiRequestsGolden.json` is a recording of the original JavaScript module and stays as it is.
- **Done when:** the tests in `frontend/src/lib/` pass.

### 3. Undo on the "Queued" message

- [x] Done

The message after queueing, from New run or Run again, for one run or many, has an Undo button. It takes back exactly the runs of that submission that are still waiting, shows the message from task 2, and refreshes the list. If the request fails, the message says *Undo failed:* and why, as it does for deleting. The remembered form isn't rolled back, so the dialog reopens with the grid that was undone, ready to correct.

- **Files:** modify `frontend/src/shell/actions.ts`.
- **Done when:** in the preview with nothing running, queue ten runs and press Undo. The run that started keeps running, the other nine are gone, and the message says so. Then, with that run still in flight, queue ten more and press Undo: all ten go.

### 4. Remove never stops a run

- [x] Done

Remove in "Up next" uses the new request. If the run started just before the click, it is left running and the message says so. A successful Remove stays silent, as today, and keyboard focus still moves to the next row's button.

- **Files:** modify `frontend/src/home/HomePage.tsx`.
- **Done when:** Remove takes a waiting run off the queue in the preview, and nothing in the queue list calls the stop request any more.

### 5. Clear queue

- [x] Done

The "Up next" heading has a small Clear queue button when two or more runs are waiting, both in the idle panel and beside a run in flight.

- It works the way Delete does on the runs table (`RunsSection.tsx`): the first click asks *Remove 24 runs?* with a *Remove 24 runs* button and Cancel. Focus moves to the confirm button, Cancel gives it back, and the question goes away by itself after 6 seconds.
- The list refreshes every few seconds, so the number follows the queue while the question is open. If fewer than two runs are left, the question closes. Confirming removes the runs listed at that moment.
- While the request is under way, the buttons are disabled and the question stays.
- Afterwards the message from task 2 is shown and the list is refreshed. Keyboard focus lands on a control in the same panel, not at the top of the page.
- The heading still fits on one line in the narrower slot beside a run in flight. The words after the count give way first.
- The list is still as tall as its heading plus three whole rows in the idle panel.

- **Files:** modify `frontend/src/home/Queue.tsx`, `frontend/src/home/HomePage.tsx`, `frontend/src/home/FieldPanel.tsx`, `frontend/src/home/LivePanel.tsx`, `frontend/src/home/Panels.module.css`.
- **Done when:** in the preview, with a run in flight and ten waiting, Clear queue empties the list and the run in flight carries on.

## Exit check

Run once, when every task above is done:

```bash
.venv/Scripts/python -m pytest -p no:cacheprovider --basetemp=.pytest_tmp_claude/unqueue tests/test_mission_control.py
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run format:check
npm --prefix frontend test
npm --prefix frontend run build
```

See "Do not disturb a live benchmark" in the README before building.

By hand, in the preview, in both themes:

- Queue two submissions, then press Undo on the second one's message. Only the second one's runs go.
- Open the Clear queue question and wait. It closes by itself after about 6 seconds and nothing is removed.
- Open the question while the run in flight is about to finish. When the next run starts, the number drops by one, and confirming leaves that run going.
- Do Undo, Remove and Clear queue with the keyboard only.
- With one run waiting there is no Clear queue button, and with none the panel looks as it does today.
- Check the README's goals one by one and note any that aren't met under Deviations.

When it passes: set this phase to `done` in the README's table and make one commit with the code and the updated plan files. Then tell Kyle the change reaches the Docker instance only after `docker compose up --build`, which ends any run in flight, so it is best done with an empty queue.

## Deviations

- Beside the files listed: the state of the Clear queue question is in a new `frontend/src/home/useClearQueue.ts`, used by `HomePage.tsx`. The live panel is replaced when the next run starts, and an open question has to survive that.
- A run is taken off the queue by renaming its folder to `_unqueued_<id>` and then deleting it, so a run whose file is open stays queued whole.
- When every run asked for was already gone, the message says so: *x is no longer in the queue.* or *Nothing removed: those runs are no longer in the queue.* The plan gave no words for this.
- In the idle panel's narrow queue box, about 255 px wide at a 1400 px window, names were still cut after phase 1. The box is wider now, and in any narrow queue box the name has a line of its own with the description and Remove under it. In that box the Clear queue question takes two lines.
