# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# The fixtures are test_cli_output_option's, imported by name, so each test
# naming one as a parameter is pytest's injection rather than a redefinition.
# ruff: noqa: F811

"""``audit export --results`` never writes over a results file it did not write.

``audit verify --results`` and ``audit diff --results`` read the file they are
given; ``audit export --results`` writes it. A room agent named its base
results there, to be compared with later, and the export replaced them with
its own run's: the comparison that followed found a disagreement that was
never there. An existing file is now written over only where the audit file
at ``-o`` records it -- the same export run again -- or with
``--replace-results``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from typer.testing import CliRunner

from gaspatchio._cli_contract import Status
from gaspatchio.cli import app
from tests.test_cli_output_option import made  # noqa: F401 -- the fixture, by name

if TYPE_CHECKING:
    from pathlib import Path

runner = CliRunner()


def _said(output: str) -> str:
    return " ".join(output.replace("│", " ").split())


def _base(made: dict[str, Path], tmp_path: Path) -> Path:
    """Return a results file ``gspio run -o`` wrote, as the agent's base was."""
    base = tmp_path / "base.parquet"
    ran = runner.invoke(
        app, ["run", str(made["model"]), str(made["book"]), "-o", str(base)]
    )
    assert ran.exit_code == 0, ran.output
    return base


def _export(made: dict[str, Path], out: Path, results: Path, *extra: str) -> object:
    return runner.invoke(
        app,
        [
            "audit",
            "export",
            str(made["model"]),
            str(made["book"]),
            "-o",
            str(out),
            "--results",
            str(results),
            *extra,
        ],
    )


def test_a_results_file_the_export_did_not_write_is_refused_and_kept(
    made: dict[str, Path], tmp_path: Path
) -> None:
    base = _base(made, tmp_path)
    before = base.read_bytes()

    result = _export(made, tmp_path / "a.json", base)

    assert result.exit_code == Status.NO_ANSWER, result.output
    said = _said(result.stderr)
    assert "--results base.parquet names a file that is already there" in said
    assert "audit verify --results and audit diff --results" in said
    assert "--replace-results" in said
    assert base.read_bytes() == before
    assert not (tmp_path / "a.json").exists()


def test_the_same_export_run_again_writes_over_its_own_results(
    made: dict[str, Path], tmp_path: Path
) -> None:
    out, results = tmp_path / "a.json", tmp_path / "r.parquet"

    first = _export(made, out, results)
    again = _export(made, out, results)

    assert first.exit_code == 0, first.output
    assert again.exit_code == 0, again.output


def test_replace_results_writes_over_a_file_the_export_did_not_write(
    made: dict[str, Path], tmp_path: Path
) -> None:
    base = _base(made, tmp_path)
    out = tmp_path / "a.json"

    result = _export(made, out, base, "--replace-results")

    assert result.exit_code == 0, result.output
    assert out.exists()
