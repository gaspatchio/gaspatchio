# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The speed theme: the comparison's clock, the peak, the machine, the round figure.

Speed is facts only (decided 2026-11-16) and reports the grade's own run, said
as such (2026-11-19). The projected time is given to one figure (ruled 2026-11-20).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio.grading import _speed, write_expected_table
from gaspatchio.grading._delivery import Grading
from gaspatchio.grading._expected import read_expected_table
from gaspatchio.runner import ModelRunResult

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("seconds", "said"),
    [
        (0.3, "under a second"),
        (7.0, "about 7 seconds"),
        (34.0, "about 30 seconds"),
        (59.7, "about 1 minute"),
        (190.0, "about 3 minutes"),
        (2_000.0, "about 30 minutes"),
        (3_500.0, "about 1 hour"),
        (30_000.0, "about 8 hours"),
    ],
)
def test_a_projected_time_is_given_to_one_figure(seconds: float, said: str) -> None:
    assert _speed.about(seconds) == said


def test_the_peak_is_the_kernel_s_record_or_the_rusage_or_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert (_speed.peak_bytes() or 0) > 0

    monkeypatch.setattr(_speed, "_high_water_bytes", lambda: None)
    assert (_speed.peak_bytes() or 0) > 0


def test_the_machine_has_cores_and_memory() -> None:
    machine = _speed.this_machine()

    assert machine.cores >= 1
    assert machine.memory_bytes > 0
    assert machine.said().startswith("this machine: ")
    assert machine.said().endswith(" GB")


def test_the_comparison_keeps_its_own_clock(tmp_path: Path) -> None:
    expected = write_expected_table(
        pl.DataFrame(
            {"policy": [1, 2], "variable": ["doubled"] * 2, "value": [2.0, 4.0]}
        ),
        tmp_path / "expected.parquet",
        id_column="policy_id",
        source_policies=2,
        tool="tests",
        tool_version="1",
        source_digest=None,
    )
    grading = Grading(read_expected_table(expected), "policy_id")
    batch = ModelRunResult(
        result=pl.DataFrame({"policy_id": [1, 2], "doubled": [2.0, 4.0]})
    )

    assert grading.comparison_seconds == 0.0
    grading(batch)
    after_one = grading.comparison_seconds
    grading.result()

    assert after_one > 0.0
    assert grading.comparison_seconds > after_one


def test_the_speed_facts_import_where_there_is_no_resource_module() -> None:
    # Windows has no resource module, and every gspio command imports this.
    import subprocess
    import sys

    code = (
        # psutil takes resource on Linux and not on Windows; once it is in,
        # block resource as Windows lacks it.
        "import sys, psutil; sys.modules['resource'] = None\n"
        "from gaspatchio.grading import _speed\n"
        "print(_speed.peak_bytes() is None or _speed.peak_bytes() > 0)\n"
    )
    done = subprocess.run(  # noqa: S603 -- this interpreter, a fixed program
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )

    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "True"


def test_without_the_kernel_s_record_or_resource_the_peak_is_not_measured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_speed, "_high_water_bytes", lambda: None)
    monkeypatch.setattr(_speed, "_rusage_peak_bytes", lambda: None)

    assert _speed.peak_bytes() is None
