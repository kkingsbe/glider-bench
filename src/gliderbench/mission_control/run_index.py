"""The runs list, kept in memory.

Reading every run folder takes over a thousand file operations for 76 runs. That is instant on a
local disk, but in the compose stack the runs live in a Windows or macOS folder mounted into the
container, where each operation costs milliseconds and one full listing took 2 to 10 seconds. So the
scheduler, the runs list and every open tab share this one copy, and a scan reads only what can have
changed.
"""

from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .runs import BLOCKING_STATUSES, TERMINAL_STATUSES, _is_run_dir, _list_item, _sig, is_run_dir_name, sort_runs

RunsAndQueue = tuple[list[dict[str, Any]], dict[str, Any]]

# What gives away that a queued or interrupted run moved on: it started, its worker came back, or
# someone marked it stopped.
WATCHED_FILES = ("live_state.json", "heartbeat", "run.json", "run_summary.json")
# Each scan also re-reads the 1/20 of the kept runs that were read longest ago, so what another
# program changed in a finished run shows up within about 20 scans.
RECHECK_SHARE = 20
# File operations on a mounted folder mostly wait, so a few at a time is faster.
READERS = 8


@dataclass(frozen=True)
class _Entry:
    item: dict[str, Any]
    signature: tuple[Any, ...]
    read_at: float


def _signature(run_dir: Path) -> tuple[Any, ...]:
    return tuple(_sig(run_dir / name) for name in WATCHED_FILES)


def _read(run_dir: Path, now: float) -> _Entry | None:
    """The run as it is on disk, or None when the folder is not a run (or went away meanwhile)."""
    try:
        if not _is_run_dir(run_dir):
            return None
        # Taken before reading: a write in between then shows as a change on the next scan.
        signature = _signature(run_dir)
        return _Entry(_list_item(run_dir, now), signature, time.perf_counter())
    except OSError:
        return None


class RunIndex:
    """The runs of one runs dir. Items are shared between callers: do not modify them."""

    def __init__(self, runs_dir: Path) -> None:
        self.runs_dir = Path(runs_dir)
        self._scan_lock = threading.Lock()  # one scan at a time; guards _entries
        self._entries: dict[str, _Entry] = {}
        self._lock = threading.Lock()  # guards what is below; never held while reading files
        self._changed: set[str] = set()
        self._version = 0
        self._latest: tuple[float, int, RunsAndQueue] | None = None

    def forget(self, *run_ids: str) -> None:
        """These runs were just changed, created or removed: the next `get` reads them again."""
        with self._lock:
            self._changed.update(run_ids)
            self._version += 1

    def get(self, max_age_s: float = 0.0) -> RunsAndQueue:
        """The runs and the queue, as of at most `max_age_s` ago and never older than the last `forget`."""
        oldest = time.perf_counter() - max_age_s
        latest = self._latest_since(oldest)
        if latest is None:
            with self._scan_lock:
                # Whoever held the lock may have scanned after this call came in; that will do.
                latest = self._latest_since(oldest) or self._scan()
        return latest

    def _latest_since(self, oldest: float) -> RunsAndQueue | None:
        with self._lock:
            if self._latest is None:
                return None
            started, version, result = self._latest
            return result if version == self._version and started >= oldest else None

    def _scan(self) -> RunsAndQueue:
        started, now = time.perf_counter(), time.time()
        with self._lock:
            version = self._version
            changed, self._changed = self._changed, set()
        try:
            entries = self._scan_entries(changed, now)
        except BaseException:
            with self._lock:
                self._changed |= changed
            raise
        self._entries = entries
        result = sort_runs([e.item for e in entries.values()])
        with self._lock:
            self._latest = (started, version, result)
        return result

    def _scan_entries(self, changed: set[str], now: float) -> dict[str, _Entry]:
        try:
            with os.scandir(self.runs_dir) as it:
                names = [e.name for e in it if is_run_dir_name(e.name) and e.is_dir()]
        except FileNotFoundError:
            return {}
        kept = {
            n: self._entries[n]
            for n in names
            if n in self._entries and n not in changed and self._entries[n].item["status"] not in BLOCKING_STATUSES
        }
        by_age = sorted(kept, key=lambda n: kept[n].read_at)
        for n in by_age[: -(-len(by_age) // RECHECK_SHARE)]:
            del kept[n]

        def load(name: str) -> _Entry | None:
            run_dir = self.runs_dir / name
            entry = kept.get(name)
            if entry is not None and entry.signature == _signature(run_dir):
                return entry
            return _read(run_dir, now)

        finished = {n: e for n, e in kept.items() if e.item["status"] in TERMINAL_STATUSES}
        to_load = [n for n in names if n not in finished]
        loaded: dict[str, _Entry | None] = {}
        if to_load:
            with ThreadPoolExecutor(min(READERS, len(to_load)), thread_name_prefix="mc-runs") as pool:
                loaded = dict(zip(to_load, pool.map(load, to_load)))
        found = {n: finished.get(n) or loaded.get(n) for n in names}
        return {n: e for n, e in found.items() if e is not None}
