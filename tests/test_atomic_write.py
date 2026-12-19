"""The JSON writers outlast another process holding the destination open (Windows)."""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

import pytest

from gliderbench import agent_runner
from gliderbench.mission_control import launcher

HOLD_S = 1.2  # longer than the half second the writers used to wait before giving up


def _hold_open(path: Path, seconds: float) -> threading.Thread:
    """Keep `path` open for reading the way a Mission Control server or a scanner would."""
    opened = threading.Event()

    def hold() -> None:
        with path.open("rb"):
            opened.set()
            time.sleep(seconds)

    t = threading.Thread(target=hold, daemon=True)
    t.start()
    assert opened.wait(5)
    return t


@pytest.mark.parametrize("write", [agent_runner._atomic_write_json, launcher._atomic_write_json])
def test_write_waits_for_a_reader_to_let_go(tmp_path, write):
    path = tmp_path / "transcript.json"
    path.write_text("[]", encoding="utf-8")
    holder = _hold_open(path, HOLD_S)
    t0 = time.monotonic()
    write(path, [{"role": "assistant", "content": "hi"}])
    waited = time.monotonic() - t0
    holder.join()
    assert json.loads(path.read_text(encoding="utf-8")) == [{"role": "assistant", "content": "hi"}]
    assert list(tmp_path.iterdir()) == [path]  # no temp file left behind
    if sys.platform == "win32":
        assert waited >= HOLD_S - 0.3  # the replace really was refused while the file was open


@pytest.mark.skipif(sys.platform != "win32", reason="an open file only blocks a replace on Windows")
def test_best_effort_write_gives_up_quietly(tmp_path):
    path = tmp_path / "live_state.json"
    path.write_text("{}", encoding="utf-8")
    holder = _hold_open(path, HOLD_S)
    t0 = time.monotonic()
    agent_runner._atomic_write_json(path, {"turn": 2}, best_effort=True)
    assert time.monotonic() - t0 < HOLD_S
    holder.join()
    assert json.loads(path.read_text(encoding="utf-8")) == {}
