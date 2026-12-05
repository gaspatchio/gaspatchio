# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""One meaning per exit status, on every command (GSP-264).

0 answered, nothing to report; 1 answered with a finding; 2 no answer; 3 the
policies asked for name nothing; 4 undecided. Four statuses a caller could
see change to fit the table: docs and knowledge out of reach 1 -> 2, tutorial
init over an existing copy without --force 1 -> 2, tutorial check missing
the files it checks 1 -> 2, and run --policies whose model returned errors
0 -> 1. And ``run --policies`` names a policy the book lacks as a policy not
in the book, exit 3, rather than in the words audit export uses for an audit
file's policy axis.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio import tutorial_cli
from gaspatchio._cli_contract import Status
from gaspatchio.api.client import APIConnectionError
from gaspatchio.cli import app
from gaspatchio.runner import ModelRunResult
from tests.test_cli_artifact import MODEL_SRC

if TYPE_CHECKING:
    from pathlib import Path

runner = CliRunner()


def _said(output: str) -> str:
    return " ".join(output.replace("│", " ").split())


@pytest.mark.parametrize(
    ("command", "method"),
    [(["docs", "q"], "search_docs"), (["knowledge", "q"], "search_knowledge")],
    ids=["docs", "knowledge"],
)
def test_a_service_out_of_reach_is_no_answer(command: list[str], method: str) -> None:
    client = MagicMock()
    getattr(client, method).side_effect = APIConnectionError("API unavailable")

    with patch("gaspatchio.cli.KnowledgeAPIClient", return_value=client):
        result = runner.invoke(app, command)

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert "API unavailable" in result.stderr


def test_tutorial_init_over_an_existing_copy_is_no_answer(tmp_path: Path) -> None:
    dest = tmp_path / "copy"
    dest.mkdir()
    (dest / "model.py").write_text("mine")

    result = runner.invoke(app, ["tutorial", "init", "level-1", "-o", str(dest)])

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert "already exists" in _said(result.output)
    assert (dest / "model.py").read_text() == "mine"


@pytest.mark.parametrize("missing", ["expected_output.txt", "model.py"])
def test_tutorial_check_missing_its_files_is_no_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    base = tmp_path / "level-1-hello-world" / "base"
    base.mkdir(parents=True)
    for name in {"expected_output.txt", "model.py"} - {missing}:
        (base / name).write_text("print('x')\n")
    monkeypatch.setattr(tutorial_cli, "get_tutorials_dir", lambda: tmp_path)

    result = runner.invoke(app, ["tutorial", "check", "level-1"])

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert missing in _said(result.output)


@pytest.fixture
def model_and_book(tmp_path: Path) -> tuple[str, str]:
    model = tmp_path / "model.py"
    model.write_text(MODEL_SRC)
    book = tmp_path / "book.parquet"
    pl.DataFrame(
        {"policy_id": ["A", "B"], "sum_assured": [100_000.0, 50_000.0]}
    ).write_parquet(book)
    return str(model), str(book)


def test_run_policies_whose_model_returned_errors_is_a_finding(
    model_and_book: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def errors(*_args: object) -> ModelRunResult:
        return ModelRunResult(
            status="success",
            result=pl.DataFrame({"policy_id": ["A"]}),
            errors=["the model said something went wrong"],
        )

    monkeypatch.setattr("gaspatchio.cli.run_single_policy_func", errors)

    result = runner.invoke(app, ["run", *model_and_book, "--policies", "A"])

    assert result.exit_code == Status.FINDING, result.output
    assert "the model said something went wrong" in _said(result.stderr)


@pytest.mark.parametrize("asked", ["Z", "id:Z", "A,Z"])
def test_run_policies_naming_a_policy_the_book_lacks_says_so(
    model_and_book: tuple[str, str], asked: str
) -> None:
    result = runner.invoke(app, ["run", *model_and_book, "--policies", asked])

    assert result.exit_code == Status.NOTHING_SELECTED, result.output
    said = _said(result.stderr)
    assert "Policy 'Z' is not in the book" in said
    assert "'policy_id'" in said
    assert "artifact" not in said
    assert "audit file" not in said


def test_an_old_name_is_no_answer() -> None:
    result = runner.invoke(app, ["run-model", "m.py", "d.parquet"])

    assert result.exit_code == Status.NO_ANSWER


@pytest.fixture
def model_and_a_book_with_a_shared_id(tmp_path: Path) -> tuple[str, str]:
    model = tmp_path / "model.py"
    model.write_text(MODEL_SRC)
    book = tmp_path / "data.parquet"
    pl.DataFrame({"policy_id": ["A", "A", "C"], "x": [1.0, 2.0, 3.0]}).write_parquet(
        book
    )
    return str(model), str(book)


@pytest.mark.parametrize(
    ("command", "asked"),
    [
        (["run"], "A"),
        (["audit", "export"], "A"),
        (["audit", "export"], "::0"),
        (["audit", "export"], "spread:2@nowhere"),
    ],
    ids=["run-shared-id", "export-shared-id", "export-step-0", "export-no-column"],
)
def test_a_selection_that_names_something_but_no_one_answer_is_no_answer(
    model_and_a_book_with_a_shared_id: tuple[str, str],
    tmp_path: Path,
    command: list[str],
    asked: str,
) -> None:
    # 3 says the policies asked for name nothing in the book. An id two rows
    # answer to names something -- two policies, not one -- and a step of
    # nothing or a column the book lacks is no selection at all: no answer.
    out = ["-o", str(tmp_path / "out.json")] if command[0] == "audit" else []
    result = runner.invoke(
        app, [*command, *model_and_a_book_with_a_shared_id, "--policies", asked, *out]
    )

    assert result.exit_code == Status.NO_ANSWER, result.output


@pytest.mark.parametrize("asked", ["Z", "5:5"])
def test_a_selection_of_nothing_in_the_book_is_still_nothing_selected(
    model_and_a_book_with_a_shared_id: tuple[str, str], tmp_path: Path, asked: str
) -> None:
    result = runner.invoke(
        app,
        [
            "audit",
            "export",
            *model_and_a_book_with_a_shared_id,
            "--policies",
            asked,
            "-o",
            str(tmp_path / "out.json"),
        ],
    )

    assert result.exit_code == Status.NOTHING_SELECTED, result.output
