# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The 1.0.0 command names (GSP-264).

``run`` acts on a model; every command that reads an audit file is under
``audit``. The 0.9 names run nothing: each says its new spelling and exits 2.
"""

from __future__ import annotations

import textwrap
from typing import TYPE_CHECKING

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio.cli import app

if TYPE_CHECKING:
    from pathlib import Path

runner = CliRunner()

_MODEL = """
    import datetime


    def main(af):
        af = af.projection.set(
            valuation_date=datetime.date(2025, 1, 1),
            until="term_months",
            until_value=6,
            frequency="monthly",
        )
        af.claims = af.sum_assured * 0.001
        return af
"""


def _files(tmp_path: Path) -> tuple[str, str]:
    code = tmp_path / "model.py"
    code.write_text(textwrap.dedent(_MODEL))
    points = tmp_path / "points.parquet"
    pl.DataFrame(
        {"policy_id": [1, 2, 3], "sum_assured": [1_000.0, 2_000.0, 3_000.0]}
    ).write_parquet(points)
    return str(code), str(points)


def _said(output: str) -> str:
    return " ".join(output.replace("│", " ").split())


def test_the_top_level_names_a_model_s_commands_and_one_audit_group() -> None:
    said = runner.invoke(app, ["--help"]).output

    names = ("run", "audit", "describe", "docs", "knowledge", "tutorial", "skills")
    for name in names:
        assert f" {name} " in said
    for gone in ("run-model", "run-single-policy", "calc-graph", "run-artifact"):
        assert gone not in said


def test_the_audit_group_holds_every_command_that_reads_an_audit_file() -> None:
    said = runner.invoke(app, ["audit", "--help"]).output

    for name in (
        "export",
        "validate",
        "verify",
        "diff",
        "sheet",
        "run",
        "compare",
        "trace",
        "precedents",
        "dependents",
        "affected",
        "unused",
        "holes",
        "tiers",
    ):
        assert f" {name} " in said, name


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (["run-model", "m.py", "d.parquet"], "gspio run MODEL DATA"),
        (["run-single-policy", "m.py", "d.parquet", "1"], "--policies ID"),
        (["calc-graph", "m.py", "d.parquet", "-o", "x"], "gspio audit export"),
        (["run-artifact", "a.json", "d.parquet"], "gspio audit run"),
        (["validate", "a.json", "--json"], "gspio audit validate"),
        (["verify", "a.json"], "gspio audit verify"),
        (["diff", "a.json", "b.json"], "gspio audit diff"),
        (["sheet", "a.json"], "gspio audit sheet"),
        (["compare", "a.json", "b", "c"], "gspio audit compare"),
        (["graph", "trace", "a.json", "x"], "gspio audit QUESTION"),
        (["tutorial", "verify", "level-1"], "gspio tutorial check"),
    ],
)
def test_an_old_name_says_its_new_spelling_and_runs_nothing(
    old: list[str], new: str
) -> None:
    ran = runner.invoke(app, old)

    assert ran.exit_code == 2, ran.output
    assert new in _said(ran.output)


def test_run_policies_shows_one_policy_period_by_period(tmp_path: Path) -> None:
    code, points = _files(tmp_path)

    ran = runner.invoke(app, ["run", code, points, "--policies", "2"])

    assert ran.exit_code == 0, ran.output
    assert "Transposed Result" in ran.output
    assert "2.0" in ran.output  # policy 2's claims: 2,000 x 0.001


def test_run_policies_reads_the_export_s_forms(tmp_path: Path) -> None:
    code, points = _files(tmp_path)

    ran = runner.invoke(app, ["run", code, points, "--policies", "id:3"])

    assert ran.exit_code == 0, ran.output
    assert "3.0" in ran.output


def test_run_policies_naming_nothing_exits_3(tmp_path: Path) -> None:
    code, points = _files(tmp_path)

    ran = runner.invoke(app, ["run", code, points, "--policies", "99"])

    assert ran.exit_code == 3, ran.output


def test_run_policies_naming_several_is_refused(tmp_path: Path) -> None:
    code, points = _files(tmp_path)

    ran = runner.invoke(app, ["run", code, points, "--policies", ":2"])

    assert ran.exit_code == 2, ran.output
    assert "names 2 policies" in _said(ran.output)


def test_run_policies_beside_a_whole_book_option_is_refused(tmp_path: Path) -> None:
    code, points = _files(tmp_path)

    ran = runner.invoke(app, ["run", code, points, "--policies", "1", "--every-node"])

    assert ran.exit_code == 2
    assert "--every-node" in _said(ran.output)


def test_audit_run_sits_with_the_other_audit_file_commands() -> None:
    """``audit --help`` shows one panel: ``audit run`` reads an audit file too."""
    said = runner.invoke(app, ["audit", "--help"], terminal_width=200).output

    assert "Model Execution" not in said
    panel = said[said.index("─ Audit ") :]
    assert " run " in panel
    assert " export " in panel


def test_export_takes_one_spelling_for_one_policy(tmp_path: Path) -> None:
    """``--policy-id`` was an older ``--policies <id>``; 1.0.0 ships one spelling."""
    code, points = _files(tmp_path)

    ran = runner.invoke(
        app,
        [
            "audit",
            "export",
            code,
            points,
            "-o",
            str(tmp_path / "a.json"),
            "--policy-id",
            "1",
        ],
    )

    assert ran.exit_code == 2
    assert "No such option" in _said(ran.output)
