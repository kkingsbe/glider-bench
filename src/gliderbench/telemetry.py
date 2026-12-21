"""Read selected, unmodified samples from a workspace flight log."""

from __future__ import annotations

import csv
import math
from pathlib import Path

from soarsim.cli import TELEMETRY_COLUMNS

MAX_PAGE_ROWS = 500
# Reserve 100 characters of the tool's 8,000 for page metadata.
_CSV_CHAR_LIMIT = 7900


def query_telemetry(
    path: Path,
    *,
    columns: list[str] | None = None,
    start_s: float = 0,
    end_s: float | None = None,
    stride: int = 1,
    offset: int = 0,
    limit: int = MAX_PAGE_ROWS,
) -> str:
    """Page a time window after sampling it, keeping the final (often off-grid) sample."""
    if path.name != "telemetry.csv" or not path.is_file():
        raise ValueError("Specify a flight output directory or its telemetry.csv file.")
    if end_s is None:
        end_s = math.inf
    elif type(end_s) not in (int, float) or not math.isfinite(end_s):
        raise ValueError("end_s must be a finite time in seconds.")
    if type(start_s) not in (int, float) or not math.isfinite(start_s) or start_s < 0:
        raise ValueError("start_s must be a finite, non-negative time in seconds.")
    if end_s < start_s:
        raise ValueError("end_s must be at least start_s.")
    for name, value, minimum in (("stride", stride, 1), ("offset", offset, 0), ("limit", limit, 1)):
        if type(value) is not int or value < minimum:
            raise ValueError(f"{name} must be an integer >= {minimum}.")
    if limit > MAX_PAGE_ROWS:
        raise ValueError(f"limit must be at most {MAX_PAGE_ROWS}.")
    if columns is None:
        columns = list(TELEMETRY_COLUMNS)
    if not isinstance(columns, list) or not columns or any(c not in TELEMETRY_COLUMNS for c in columns):
        raise ValueError(f"Choose one or more columns from {', '.join(TELEMETRY_COLUMNS)}.")
    selected = list(dict.fromkeys(["t", *columns]))
    indices = [TELEMETRY_COLUMNS.index(c) for c in selected]

    # The workspace is writable. Bound the input even for a replaced log.
    # At 50 Hz the longest flight has just over 6,000 rows.
    if path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("File exceeds the size of a flight log.")
    samples: list[str] = []
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f, strict=True)
        if tuple(next(reader, [])) != TELEMETRY_COLUMNS:
            raise ValueError("Expected the telemetry.csv header written by soarsim fly.")
        for row in reader:
            if len(row) != len(TELEMETRY_COLUMNS):
                raise ValueError(f"Invalid telemetry row on line {reader.line_num}.")
            t = float(row[0])
            if not start_s <= t <= end_s:
                continue
            values = [row[i] for i in indices]
            if any(any(ch in v for ch in ',\r\n"') for v in values):
                raise ValueError(f"Invalid telemetry value on line {reader.line_num}.")
            samples.append(",".join(values))

    rows = samples[::stride]
    if samples and (len(samples) - 1) % stride:
        rows.append(samples[-1])

    # Never split a row or omit a middle section.
    lines = [",".join(selected)]
    size = len(lines[0])
    for line in rows[offset : offset + limit]:
        if size + 1 + len(line) > _CSV_CHAR_LIMIT:
            if len(lines) == 1:
                raise ValueError("Telemetry row is too long. Select fewer columns.")
            break
        lines.append(line)
        size += 1 + len(line)
    count = len(lines) - 1
    info = f"# rows={count} total={len(rows)}"
    if offset + count < len(rows):
        info += f" next_offset={offset + count}"
    return "\n".join([info, *lines])
