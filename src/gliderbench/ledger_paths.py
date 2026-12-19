"""Paths recorded in a flight ledger, read back on any operating system."""

from __future__ import annotations

import sys
from pathlib import Path


def recorded_path(value: object) -> Path:
    """A path as a ledger recorded it (`runs\\run_01` on Windows), as a Path on this machine.

    A run made on Windows and watched from Linux (Mission Control in a container, a copied
    runs folder) has backslash separators that Linux would read as part of a file name.
    """
    text = str(value or "")
    if sys.platform != "win32":
        text = text.replace("\\", "/")
    return Path(text)
