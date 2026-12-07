# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""``gspio grade`` prints no calculation-graph progress, as ``gspio run -o`` does not.

The grade takes the model's identities by exporting its graph, and that export
logs "Building calculation graph" and "Graph built" at INFO. The command line
keeps an export's progress off the terminal when it is taken while a run's
results are read, by a log context the grade's export did not carry. So a
grade wrote two lines to stderr that the run it grades does not. Stderr only:
the answer, the findings and the exit status were never affected.

The command runs in a fresh interpreter, because the command line binds its
log sink to the process's stderr when it is imported.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import polars as pl

import gaspatchio
from gaspatchio.cli import _READING_A_MANIFEST
from gaspatchio.grading import write_expected_table
from gaspatchio.grading._identity import READING_A_RESULTS_MANIFEST

_MODEL = "def main(af):\n    af.doubled = af.sum_assured * 2.0\n    return af\n"


def _gspio(tmp_path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    environment = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    environment["PYTHONPATH"] = str(Path(gaspatchio.__file__).resolve().parent.parent)
    # INFO, whatever the caller's own level: at WARNING the graph's progress
    # would be dropped with or without the fix, and the test would prove nothing.
    environment["LOGURU_LEVEL"] = "INFO"
    return subprocess.run(  # noqa: S603 -- this interpreter, the package's own CLI
        [sys.executable, "-c", "from gaspatchio.cli import app; app()", *arguments],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def test_grade_prints_no_graph_progress(tmp_path: Path) -> None:
    (tmp_path / "model.py").write_text(_MODEL)
    pl.DataFrame(
        {"policy_id": [1, 2, 3], "sum_assured": [100.0, 200.0, 300.0]}
    ).write_parquet(tmp_path / "book.parquet")
    write_expected_table(
        pl.DataFrame(
            {
                "policy": [1, 2, 3],
                "variable": ["doubled"] * 3,
                "value": [200.0, 400.0, 600.0],
            }
        ),
        tmp_path / "expected.parquet",
        id_column="policy_id",
        source_policies=3,
        tool="tests",
        tool_version="1",
        source_digest=None,
    )

    graded = _gspio(
        tmp_path, "grade", "model.py", "book.parquet", "--expected", "expected.parquet"
    )

    assert graded.returncode == 0, graded.stderr
    assert graded.stdout.startswith("YES"), graded.stdout
    assert "calc_graph" not in graded.stderr, graded.stderr
    assert "Building calculation graph" not in graded.stderr
    assert "Graph built" not in graded.stderr


def test_the_grade_uses_the_command_line_s_own_key() -> None:
    assert READING_A_RESULTS_MANIFEST == _READING_A_MANIFEST
