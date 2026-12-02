# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The speed theme's facts: the grade's own run, its peak, the machine it ran on.

Speed in the grade is facts only (decided 2026-11-16): the time, the peak memory
and the policies run, none of which changes the first line. They are the
grade's own run, said as such (2026-11-19): the model's time with its trial
batches and its batches apart, the comparison's time on a line of its own,
and the peak beside how the book was cut. The book's projected time is
``gspio run -o``'s (ruled 2026-11-22), from the trial batches (ruled
2026-11-20), and is given to one figure: it tells minutes from hours and no
more.
"""

from __future__ import annotations

import math
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

import psutil

if TYPE_CHECKING:
    from gaspatchio.runner import BookProjection

__all__ = ["Machine", "SpeedFacts", "about", "peak_bytes", "this_machine"]

_STATUS: Final = Path("/proc/self/status")
_HIGH_WATER: Final = re.compile(r"^VmHWM:\s+(\d+)\s+kB", re.MULTILINE)
_MINUTE: Final = 60.0
_HOUR: Final = 3_600.0
_GB: Final = 2**30


@dataclass(frozen=True, slots=True)
class Machine:
    """The cores this process may use, and the machine's memory."""

    cores: int
    memory_bytes: int

    def said(self) -> str:
        """Return the machine as the speed line names it."""
        return f"this machine: {self.cores} cores, {self.memory_bytes / _GB:,.0f} GB"


@dataclass(frozen=True, slots=True)
class SpeedFacts:
    """What the grade's run took, and the book's time where it was projected.

    Attributes:
        model_seconds: The run's whole time less the comparison's.
        seeds_seconds: The trial batches the run sized itself on, inside it.
        comparison_seconds: The time comparing the batches to the table.
        peak_bytes: The process's peak memory, or None where unreadable.
        policies: The policies the grade ran.
        book_size: The policies in the whole book (``--book-size``).
        layout: How the run cut the book, in its own words.
        machine: The machine the grade ran on.
        projection: The book's projected time, or None where the whole
            book was run.
        memory_not_projected: Why the book's memory is not projected, where
            the book is larger than the policies run and the run did not cut
            them: a model that runs as one batch, or policies that fit one.
        startup_seconds: The process's time before the run's first trial
            batch -- the interpreter, the imports, loading the model and
            reading the book -- measured whether or not the time is
            projected (ruled 2026-11-22).

    """

    model_seconds: float
    seeds_seconds: float
    comparison_seconds: float
    peak_bytes: int | None
    policies: int
    book_size: int
    layout: str
    machine: Machine
    projection: BookProjection | None
    memory_not_projected: str | None = None
    startup_seconds: float = 0.0


def _high_water_bytes() -> int | None:
    """Return the kernel's record of this process's peak memory, or None."""
    try:
        found = _HIGH_WATER.search(_STATUS.read_text())
    except OSError:
        return None
    return None if found is None else int(found.group(1)) * 1024


def peak_bytes() -> int | None:
    """Return the most memory this process has held, or None where unreadable.

    Linux keeps the record as ``VmHWM``; elsewhere ``getrusage`` gives it, in
    KiB on Linux and bytes on macOS. It is the figure ``/usr/bin/time``
    reports for the grade's process.
    """
    recorded = _high_water_bytes()
    return recorded if recorded is not None else _rusage_peak_bytes()


def _rusage_peak_bytes() -> int | None:
    """Return ``getrusage``'s peak, or None where there is no such module (Windows)."""
    try:
        import resource  # noqa: PLC0415 -- not on Windows, and every command imports this
    except ImportError:
        return None
    try:
        most = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except (OSError, ValueError):
        return None
    return int(most) if sys.platform == "darwin" else int(most) * 1024


def this_machine() -> Machine:
    """Return the cores this process may use and the machine's memory."""
    affinity = getattr(os, "sched_getaffinity", None)
    cores = len(affinity(0)) if affinity is not None else (os.cpu_count() or 1)
    return Machine(cores=cores, memory_bytes=int(psutil.virtual_memory().total))


def about(seconds: float) -> str:
    """Return a time to one figure, in the unit that reads it: "about 3 minutes"."""
    if seconds < 1:
        return "under a second"
    for unit, size, limit in (
        ("second", 1.0, _MINUTE),
        ("minute", _MINUTE, _HOUR),
        ("hour", _HOUR, math.inf),
    ):
        value = _one_figure(seconds / size)
        if value * size < limit:
            shown = f"{value:,.0f}"
            return f"about {shown} {unit}" + ("" if shown == "1" else "s")
    msg = "unreachable: the last unit has no limit"
    raise AssertionError(msg)


def _one_figure(value: float) -> float:
    """Round a value at least 1 to one significant figure."""
    scale = 10.0 ** math.floor(math.log10(value))
    return float(round(value / scale) * scale)
