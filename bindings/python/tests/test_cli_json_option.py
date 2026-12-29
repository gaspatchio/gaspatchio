# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# The fixtures are test_cli_output_option's, imported by name, so each test
# naming one as a parameter is pytest's injection rather than a redefinition.
# ruff: noqa: F811

"""``--json/-j`` on every command: one document on stdout, notices on stderr (GSP-264).

An agent reads a command's stdout as JSON. Under ``--json`` stdout is that
one document and nothing else -- no spinner, no "saved to" line, no table, no
log record -- and the document carries what the text would have said: the
command's own fields, and ``said``, the lines a person would have read, where
the command's product is not itself a report.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from typer.testing import CliRunner

from gaspatchio.cli import app
from tests.test_cli_contract import _THE_NAMES
from tests.test_cli_output_option import (  # noqa: F401 -- the fixtures, by name
    folding,
    made,
    the_api,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from unittest.mock import MagicMock

runner = CliRunner()

_BINDINGS = Path(__file__).resolve().parents[1]


def _command_lines() -> dict[
    str, tuple[Callable[[dict[str, Path], Path], list[str]], set[str]]
]:
    """Return each command's line under --json, beside the keys its document holds."""

    def model(f: dict[str, Path]) -> list[str]:
        return [str(f["model"]), str(f["book"])]

    def audit(f: dict[str, Path]) -> str:
        return str(f["audit"])

    questions = {
        "precedents": ["death_claims"],
        "dependents": ["sum_assured"],
        "trace": ["death_claims"],
        "affected": ["sum_assured"],
        "unused": [],
        "holes": [],
        "tiers": [],
    }
    return {
        "run": (
            lambda f, _t: ["run", *model(f)],
            {"model", "data", "rows", "columns", "records", "said"},
        ),
        "audit export": (
            lambda f, t: ["audit", "export", *model(f), "-o", str(t / "a.json")],
            {"output", "nodes", "edges", "profile", "selection", "said"},
        ),
        "audit run": (
            lambda f, t: [
                "audit",
                "run",
                str(f["executable"]),
                str(f["inputs"]),
                "--engine",
                "folding",
                "--aggregate",
                str(f["spec"]),
                "-o",
                str(t / "totals.json"),
            ],
            {"output", "engine", "aggregations", "policies", "said"},
        ),
        "audit validate": (lambda f, _t: ["audit", "validate", audit(f)], {"ok"}),
        "audit diff": (lambda f, _t: ["audit", "diff", audit(f), audit(f)], {"drift"}),
        "audit compare": (
            lambda f, _t: [
                "audit",
                "compare",
                audit(f),
                str(f["reference"]),
                str(f["reference"]),
            ],
            {"verdict"},
        ),
        "audit verify": (lambda f, _t: ["audit", "verify", audit(f)], {"verdict"}),
        "audit sheet": (
            lambda f, t: ["audit", "sheet", audit(f), "-o", str(t / "w.xlsx")],
            {"output", "audit_file", "sheets", "said"},
        ),
        **{
            f"audit {question}": (
                lambda f, _t, q=question, c=column: ["audit", q, audit(f), *c],
                {"question"},
            )
            for question, column in questions.items()
        },
        "describe": (lambda f, _t: ["describe", str(f["book"])], {"columns"}),
        "grade": (
            lambda f, _t: [
                "grade",
                str(f["model"]),
                str(f["book"]),
                "--expected",
                str(f["expected"]),
            ],
            {"answer", "themes", "policies"},
        ),
        "docs": (lambda _f, _t: ["docs", "survival"], {"results", "query"}),
        "knowledge": (lambda _f, _t: ["knowledge", "csm"], {"results", "query"}),
        "tutorial list": (lambda _f, _t: ["tutorial", "list"], {"tutorials", "said"}),
        "tutorial init": (
            lambda _f, t: ["tutorial", "init", "level-1", "-o", str(t / "copy")],
            {"tutorial", "output", "said"},
        ),
        "tutorial check": (
            lambda _f, _t: ["tutorial", "check", "rollforward-patterns"],
            {"tutorial", "verdict", "scripts", "said"},
        ),
        "skills list": (
            lambda _f, _t: ["skills", "list"],
            {"gaspatchio", "skills", "said"},
        ),
        "skills install": (
            lambda _f, t: [
                *("skills", "install", "--target", "agents", "--dir", str(t)),
            ],
            {"gaspatchio", "directory", "targets", "said"},
        ),
        "skills status": (
            lambda _f, t: ["skills", "status", "--dir", str(t)],
            {"gaspatchio", "directory", "targets"},
        ),
    }


_COMMAND_LINES = _command_lines()

# The commands whose -o is the file they make rather than their report.
_MAKES_A_FILE = {"run", "audit export", "audit run", "audit sheet", "tutorial init"}


def _one_document(stdout: str) -> dict[str, Any]:
    """Return stdout read as exactly one JSON object, or fail."""
    document = json.loads(stdout)
    assert isinstance(document, dict), stdout
    return document


def test_every_command_is_given_a_case_here() -> None:
    assert set(_COMMAND_LINES) == _THE_NAMES


@pytest.mark.usefixtures("folding", "the_api")
@pytest.mark.parametrize("flag", ["--json", "-j"])
@pytest.mark.parametrize("name", sorted(_COMMAND_LINES))
def test_json_is_one_document_on_stdout(
    made: dict[str, Path], tmp_path: Path, name: str, flag: str
) -> None:
    command_line, keys = _COMMAND_LINES[name]

    result = runner.invoke(app, [*command_line(made, tmp_path), flag])

    assert result.exit_code == 0, result.output
    document = _one_document(result.stdout)
    assert keys <= set(document), sorted(document)


@pytest.mark.usefixtures("folding", "the_api")
@pytest.mark.parametrize("name", sorted(_COMMAND_LINES))
def test_json_and_output_store_the_same_report_where_the_product_is_one(
    made: dict[str, Path], tmp_path: Path, name: str
) -> None:
    """Where -o stores the report, it stores the document --json prints."""
    command_line, _ = _COMMAND_LINES[name]
    argv = command_line(made, tmp_path)
    if name in _MAKES_A_FILE:
        pytest.skip("-o names the file this command makes, not its report")
    stored = tmp_path / "stored.json"

    result = runner.invoke(app, [*argv, "--json", "-o", str(stored)])

    assert result.exit_code == 0, result.output
    printed = _one_document(result.stdout)
    printed.pop("said", None)
    kept = json.loads(stored.read_text())
    kept.pop("said", None)
    assert kept == printed


def test_run_json_carries_the_rows_it_would_have_shown(
    made: dict[str, Path],
) -> None:
    result = runner.invoke(
        app, ["run", str(made["model"]), str(made["book"]), "--json"]
    )

    document = _one_document(result.stdout)
    assert document["rows"] == 2
    assert "death_claims" in document["columns"]
    assert [row["policy_id"] for row in document["records"]] == ["A", "B"]
    assert document["records"][0]["death_claims"] == pytest.approx(123.0)


def test_run_policies_json_carries_the_policy_period_by_period(
    made: dict[str, Path],
) -> None:
    result = runner.invoke(
        app,
        ["run", str(made["model"]), str(made["book"]), "--policies", "B", "--json"],
    )

    assert result.exit_code == 0, result.output
    document = _one_document(result.stdout)
    assert document["policy"] == "B"
    assert document["records"]
    assert "death_claims" in document["columns"]


def test_run_json_with_output_names_the_file_and_says_it_was_saved(
    made: dict[str, Path], tmp_path: Path
) -> None:
    out = tmp_path / "r.parquet"

    result = runner.invoke(
        app, ["run", str(made["model"]), str(made["book"]), "-o", str(out), "--json"]
    )

    assert result.exit_code == 0, result.output
    document = _one_document(result.stdout)
    assert document["output"] == str(out)
    assert any("Results saved to" in line for line in document["said"])


@pytest.mark.usefixtures("the_api")
@pytest.mark.parametrize(
    ("command", "said"),
    [(["docs", "survival"], "projection.py"), (["knowledge", "csm"], "ifrs17")],
    ids=["docs", "knowledge"],
)
def test_docs_and_knowledge_print_readable_text_by_default(
    command: list[str], said: str
) -> None:
    result = runner.invoke(app, command)

    assert result.exit_code == 0, result.output
    assert said in result.stdout
    with pytest.raises(json.JSONDecodeError):
        json.loads(result.stdout)


def test_knowledge_s_j_is_json_and_jurisdiction_is_spelled_out(
    the_api: MagicMock,
) -> None:
    result = runner.invoke(app, ["knowledge", "csm", "--jurisdiction", "eu", "-j"])

    assert result.exit_code == 0, result.output
    assert _one_document(result.stdout)["query"] == "csm"
    assert the_api.search_knowledge.call_args.kwargs["jurisdiction"] == "eu"


# --- in a process of its own, logging at DEBUG ---------------------------------


def _in_a_process(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    environment = dict(os.environ)
    environment["LOGURU_LEVEL"] = "DEBUG"
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(_BINDINGS), environment.get("PYTHONPATH", "")]
    ).rstrip(os.pathsep)
    return subprocess.run(  # noqa: S603 -- this interpreter, a fixed argument list
        [sys.executable, "-m", "gaspatchio.cli", *argv, "--json"],
        capture_output=True,
        text=True,
        cwd=cwd,
        env=environment,
        check=False,
    )


_IN_A_PROCESS = (
    "run",
    "audit export",
    "audit sheet",
    "audit validate",
    "audit trace",
    "describe",
    "tutorial list",
    "tutorial init",
)


@pytest.mark.parametrize("name", _IN_A_PROCESS)
def test_json_parses_with_debug_logging_on(
    made: dict[str, Path], tmp_path: Path, name: str
) -> None:
    command_line, keys = _COMMAND_LINES[name]

    finished = _in_a_process(command_line(made, tmp_path), tmp_path)

    assert finished.returncode == 0, finished.stderr
    document = _one_document(finished.stdout)
    assert keys <= set(document)


def test_run_policies_json_parses_with_debug_logging_on(
    made: dict[str, Path], tmp_path: Path
) -> None:
    finished = _in_a_process(
        ["run", str(made["model"]), str(made["book"]), "--policies", "A"], tmp_path
    )

    assert finished.returncode == 0, finished.stderr
    assert _one_document(finished.stdout)["policy"] == "A"
