# Keep finished runs in Mongo

**Status:** draft <!-- draft → design approved → ready. After that, progress is tracked in the Phases table. -->
**Written:** 2026-12-22

## Problem

A finished run never changes, but nothing saves its results in one place. Every page works them out again from the files in the run's folder, for every run. Counted on Kyle's 76 runs:

| Page | File operations | Data it needs |
| --- | --- | --- |
| Runs list | 1,051 | 80 KB |
| Compare | 837 | not measured |
| Flight paths on the home page, when nothing is running | 9,051 | 414 KB |

In Docker on Windows the runs folder is mounted from the host, and each operation takes milliseconds. The runs list took 2 to 10 seconds there, and Compare about 2. The flight paths took about 11 seconds even without Docker.

An in-memory copy of the runs list (`mission_control/run_index.py`) hides this for the list, but not for Compare, the flight paths or the first load after a restart. The Archive tab doesn't help either: it only filters what is shown, so all 45 archived runs are still read. The roadmap wants every class run for every model with three repeats, so the number of runs will keep growing.

## Goals

- In Docker on Windows, with a copy of Kyle's runs, the runs list, Compare and the page of a finished run each get their data in under 200 ms, also right after a restart.
- The home page gets every flight path in one request, in under 500 ms.
- Archived runs are loaded only when the Archive tab is opened.
- Any finished run can be moved to the archive and back by hand.
- The runs list can be searched, and filtered by model, class, mode, starting design and status.
- No run data is lost on the way in: what is stored can be written back out as the same folder, byte for byte.

## Non-goals

- Changing what the worker, the simulator or the agent do. They keep writing files in a run folder and never talk to Mongo.
- Moving the queue, endpoints, API keys or saved presets into Mongo.
- Making `gliderbench dashboard` and `gliderbench sweep --resume` read from Mongo. They keep working on folders.
- Logins, or sharing one database between several people.
- Automatic backups.

## Design

### Folder while it runs, Mongo once it has finished

The agent and the simulator need a real folder to work in, so a run is still queued and carried out in one. When it finishes, Mission Control imports it, and from then on every page reads it from Mongo. Only queued, running and recently interrupted runs are read from disk, which is a handful.

```mermaid
flowchart LR
  W["Worker<br/><i>unchanged</i>"] --> F[("Run folder<br/>queued, running,<br/>not yet imported")]
  F -->|"finished"| I["Importer<br/><b>new</b>, in Mission Control"]
  I -->|"write, then check"| M[("Mongo<br/>every finished run")]
  I -->|"then move the folder"| P[("runs/_imported<br/>kept until pruned")]
  F --> A["Mission Control API"]
  M --> A
  A --> U["Runs, Archive,<br/>Compare, run page"]
  M -->|"gliderbench runs export"| X["The same folder again"]
```

- **What is imported:** completed, stopped and failed runs, and interrupted runs that have shown no sign of life for a day. Until then an interrupted worker may still come back.
- **Order:** the run's own document is written last, so a run is either completely in Mongo or still read from its folder. An import that was cut short starts over.
- **Runs started in Mission Control:** once the import has been read back and checked, their folder moves to `runs/_imported/`. Nothing deletes it until someone runs `gliderbench runs prune`.
- **Runs started from the command line** are imported too, but their folder stays where the user put it. It is read again only if it is run again.
- **If a run can't be imported,** it stays in its folder, is listed from there, and the reason is logged.
- **Existing runs** go through the same importer in the background the first time the new version starts.
- **A run page that is open** when its run is imported keeps its address and carries on without a reload.

### What is stored

One database, `gliderbench`, with four collections:

| Collection | One document per | Holds |
| --- | --- | --- |
| `runs` | run, `_id` is the run id | The list row, the run page's details and scorecard, the Compare entry (with every scored landing and each run's own improvement curve), the flight paths (at most 48 points each), the ground tracks of the scored flights for Compare's field (`mission_control/tracks.py` works them out from the packed folder's saved flights), and the archive and delete marks |
| `transcripts` | run | The conversation |
| `flights` | test flight, and saved held-out flight | What the replay needs |
| `run_files` | run, through GridFS | The whole folder, packed |

Held-out flights are in `eval/flights/`. Runs from before they were saved have none, and Mission Control flies one again when it is opened. That needs the scored design from the packed folder.

The packed folder is the original. Everything else is worked out from it, and records which version of that code made it. When the code changes, those parts are made again from the packed folder, without needing the folder on disk.

Kyle's runs come to 90 MB on disk and 32 MB packed. The largest is 1.6 MB, and the longest conversation 1 MB. Mongo's limit is 16 MB per document, and GridFS has none.

### Running Mongo

`compose.yaml` gains a `mongo:8` service with its data in a Docker volume, as `llm-benchmarking-lab-v2` has. That keeps it off the slow Windows mount. It is reachable from the same machine only, and has no password.

Outside Docker, `gliderbench ui` needs `GLIDERBENCH_MONGO_URL`, by default `mongodb://127.0.0.1:27017/gliderbench`. If nothing answers there it stops with a message that names the setting and the command that starts Mongo (`docker compose up -d mongo`). `run-agent`, `eval`, `sweep` and `dashboard` don't need Mongo.

If Mongo goes away while Mission Control is running, the run in flight and the queue carry on. Pages say that finished runs can't be loaded, new runs are refused because their names can't be checked, and imports catch up afterwards.

A database belongs to one runs folder. Mission Control marks both with the same id and refuses to start when they don't match, so a preview server can't mix its runs into the real ones.

The run in flight must not be able to read other runs' scores. The agent's sandbox already blocks network access, in Docker and outside it. The worker is also started without the database address.

### Archive

A run is archived if it was archived by hand, or if it is from an older benchmark version and hasn't been moved back by hand. That keeps today's split until someone changes it.

*Archive* and *Move to current* join Delete in the bar that appears when runs are ticked, for finished runs. The Archive tab's note says today that it holds runs with an older scoring, which will no longer be the whole truth, so it changes.

Compare leaves out runs that were archived by hand, and nothing else. Older benchmark versions are not hidden there: its version picker shows one version at a time. The server has to leave the archived runs out before it works out the averages.

### Search and filters

A search box over run names and models, and a filter each for model, class, mode, starting design and status, above the runs table. They work on the tab that is open, and offer only values that occur in it. They are kept in the address, so a filtered list can be bookmarked and survives a reload.

Ticks survive a change of filter, so runs from two searches can be archived or deleted together. Ticked runs are not compared: Compare has no picking of runs. Archive and Delete act only on ticked runs that are in view, and their labels give that number.

## Decisions

| Decision | Chosen | Rejected, and why | Decided by |
| --- | --- | --- | --- |
| Where finished runs live | Everything in Mongo | One index file next to the folders: smaller and needs no service, but a run's own page would still open its folder, and there would be nothing to query. Mongo for lookups only: a service for under 1 MB of data that the folders still own | User |
| What else is covered | Archiving by hand, and search and filters | Speed only | User |
| Who writes to Mongo | Mission Control, after the run | The worker, as it goes: the command line and CI would need Mongo, and the agent's own process would be able to reach other runs' scores | Claude's call |
| Folders after import | Moved aside, and deleted only by `gliderbench runs prune` | Delete at once: can't be undone if an import turns out wrong. Leave in place: the runs folder keeps growing and it is unclear which copy counts | Claude's call |
| Folders of command-line runs | Stay where they are | Move them too: `sweep --resume` and the user expect them at the path they gave | Claude's call |
| The original | The packed folder is stored too | Only the parsed parts: whatever the importer skipped would be lost, and a later page could not be given data nobody kept | Claude's call |
| The queue | Stays in folders | Queue in Mongo: there are only a few queued runs, and starting, undoing and clearing them already works | Claude's call |
| Without Mongo | `gliderbench ui` refuses to start | Fall back to reading folders: two ways to do everything, and the slow one stays | Claude's call |
| Filtering | In the browser, on the tab's rows | In Mongo: the rows are already loaded, at about 1 KB each | Claude's call |
| Tests without Mongo | A small in-memory store for tests, and one set of store tests that runs against both it and a real Mongo on Linux CI | Mongo for every test: the Windows CI job and a plain checkout would need one | Claude's call |

## Risks

- **`docker compose down -v` deletes the Mongo volume, and the runs with it.** Today the runs are ordinary files in `./data`. Until `prune` is run, `runs/_imported/` is a full backup and is imported again if the database is empty. After that, backing up means `gliderbench runs export` or `mongodump`. The README has to say so.
- **People who install GliderBench without Docker** now need a Mongo for Mission Control. `PRODUCT.md` says run data lives on disk in `agent_runs/<run_id>/` and promises "no ceremony that only a hosted product would need", so it has to be updated too.

## Phases

Phase docs are written once this design is approved.

| # | Phase | Goal | Exit check | Status |
| --- | --- | --- | --- | --- |
| 1 | Import into Mongo | Finished runs, old and new, are stored in Mongo and can be exported again. The pages still read folders | Python tests, and the store tests against a real Mongo; every run of a copy of Kyle's data imported, and exported folders identical to the originals | not started |
| 2 | Pages read from Mongo | The runs list, Compare, flight paths, run page and replays read finished runs from Mongo. Delete and Undo work there. Imported folders move aside | Python and frontend checks; the Docker smoke test; the times under Goals, measured in Docker on a copy of Kyle's data | not started |
| 3 | Archive, search and filters | Runs can be archived by hand, searched and filtered, and Compare follows the archive | Python and frontend checks; each tried by hand in the preview | not started |

## Working this plan

This directory is the whole plan. This README is the design and the index; each `phase-N-<name>.md` holds the tasks for one phase.

- **Before phase 1,** the in-memory runs list (`run_index.py` and its changes in `launcher.py`, `runs.py`, `server.py` and `Dockerfile`) must be committed. This plan builds on it: from phase 2 on it covers only the runs that are still in folders.
- **One phase per fresh session.** Read this README and the phase doc, then do that phase and nothing beyond it. The session orchestrates subagents however suits the work; tasks are listed in order, and one subagent may take several.
- **Tasks say what to build, not how to type it.** The code is yours to write. An interface given in a task is a contract other tasks rely on, so keep to it or record a deviation.
- **Check cheaply as you go, fully at the end.** Each task has its own "done when". Run the phase's full exit check once, when all its tasks are done. The exit check names the Python test files to run; do not run the whole Python suite unless Kyle asks.
- **Do not disturb a live benchmark.** Kyle's real runs are in `data/runs`, served by Docker. Never point a preview server, an importer or a test at that folder. Work on a copy with the queued runs left out, because a Mission Control server starts any queued run it finds, and give it a Mongo database of its own. Restarting or rebuilding the container ends the run in flight, so leave that to Kyle, once the queue is empty.
- **Keep the plan true.** Tick each task when it is done. Set the phase's status in the table above when you start and when you finish. If what you built differs from what the plan said, add a line under Deviations in the phase doc. If that difference invalidates a later phase, amend that phase doc and note it.
- **Finish with one commit** once the exit check passes, covering the code and the updated plan files. Run `git status` before starting. If files you need already have changes that aren't yours, ask Kyle how to handle them.
