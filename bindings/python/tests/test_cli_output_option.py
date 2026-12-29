# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""``-o/--output`` names the file a command makes, on every command (GSP-264).

The results on ``run`` and ``audit run``, the audit file on ``audit export``,
the workbook on ``audit sheet``, the copy on ``tutorial init``, and the JSON
report on every command whose product is a report. One spelling: the 0.9
spellings (``--results`` and ``--output-file`` on ``run``, ``--artifact`` on
``audit export``, ``--results`` on ``audit run``, ``--output-file`` on the
reports, ``--dest`` on ``tutorial init``) are gone, with no alias.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio.api.models import (
    DocResult,
    DocsSearchResponse,
    KnowledgeResult,
    KnowledgeSearchResponse,
)
from gaspatchio.cli import app
from gaspatchio.engines import REGISTERED_ENGINES, register_engine
from gaspatchio.grading import write_expected_table
from tests.engines.test_aggregating import _artifact as _executable_artifact
from tests.engines.test_aggregating import _FoldingEngine, _spec
from tests.test_cli_artifact import MODEL_SRC
from tests.test_cli_contract import _THE_NAMES

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

runner = CliRunner()


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Write, once, what the commands read: a model, a book, an audit file."""
    here = tmp_path_factory.mktemp("made")
    model = here / "model.py"
    model.write_text(MODEL_SRC)
    book = here / "model_points.parquet"
    pl.DataFrame(
        {"policy_id": ["A", "B"], "sum_assured": [100_000.0, 50_000.0]}
    ).write_parquet(book)
    audit = here / "model.audit.json"
    reference = here / "reference.parquet"
    for argv in (
        ["audit", "export", str(model), str(book), "-o", str(audit)],
        ["run", str(model), str(book), "--every-node", "-o", str(reference)],
    ):
        result = runner.invoke(app, argv)
        assert result.exit_code == 0, result.output
    executable, inputs = _executable_artifact(here)
    spec = _spec(here, [{"alias": "bel", "kind": "Sum", "column": "pv"}])
    expected = write_expected_table(
        pl.DataFrame(
            {
                "policy": ["A", "B"],
                "variable": ["sum_assured", "sum_assured"],
                "value": [100_000.0, 50_000.0],
            }
        ),
        here / "expected.parquet",
        id_column="policy_id",
        source_policies=2,
        tool="tests",
        tool_version="1",
        source_digest=None,
    )
    return {
        "model": model,
        "book": book,
        "audit": audit,
        "reference": reference,
        "executable": executable,
        "inputs": inputs,
        "spec": spec,
        "expected": expected,
    }


@pytest.fixture
def folding() -> Iterator[None]:
    """Register an engine that folds, for one test, then forget it."""
    engines = dict(REGISTERED_ENGINES)
    register_engine("folding", _FoldingEngine)  # pyright: ignore[reportArgumentType]
    yield
    REGISTERED_ENGINES.clear()
    REGISTERED_ENGINES.update(engines)


@pytest.fixture
def the_api() -> Iterator[MagicMock]:
    """Answer docs and knowledge searches without a network."""
    client = MagicMock()
    client.search_docs.return_value = DocsSearchResponse(
        results=[
            DocResult(
                text="cumulative_survival() calculates...",
                source_file="projection.py",
                content_type="code_example",
                score=0.92,
                object_path=None,
                has_code=True,
            )
        ],
        query="survival",
        count=1,
        search_type="hybrid",
        took_ms=4.0,
    )
    client.search_knowledge.return_value = KnowledgeSearchResponse(
        results=[
            KnowledgeResult(
                text="The CSM is released...",
                score=0.9,
                doc_id="ifrs17",
                tags=["ifrs17"],
                jurisdiction="international",
                doc_type="standard",
            )
        ],
        query="csm",
        count=1,
        search_type="hybrid",
        retrieval_mode="chunks",
        took_ms=4.0,
    )
    with patch("gaspatchio.cli.KnowledgeAPIClient", return_value=client):
        yield client


def _json(path: Path) -> dict[str, Any]:
    document = json.loads(path.read_text())
    assert isinstance(document, dict)
    return document


def _a_report(question: str) -> Callable[[Path], None]:
    def check(path: Path) -> None:
        assert _json(path)["question"] == question

    return check


def _command_lines() -> dict[
    str, tuple[Callable[[dict[str, Path], str], list[str]], Callable[[Path], None]]
]:
    """Return each command's line given -o FILE, beside what FILE must then hold."""

    def model(f: dict[str, Path]) -> list[str]:
        return [str(f["model"]), str(f["book"])]

    def audit(f: dict[str, Path]) -> str:
        return str(f["audit"])

    def results(path: Path) -> None:
        assert pl.read_parquet(path).height == 2

    def keys(*wanted: str) -> Callable[[Path], None]:
        def check(path: Path) -> None:
            assert set(wanted) <= set(_json(path)), _json(path)

        return check

    def workbook(path: Path) -> None:
        assert path.read_bytes()[:2] == b"PK"

    def tutorial_copy(path: Path) -> None:
        assert (path / "model.py").is_file()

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
        "run": (lambda f, o: ["run", *model(f), "-o", o], results),
        "audit export": (
            lambda f, o: ["audit", "export", *model(f), "-o", o],
            keys("nodes", "edges"),
        ),
        "audit run": (
            lambda f, o: [
                "audit",
                "run",
                str(f["executable"]),
                str(f["inputs"]),
                "--engine",
                "folding",
                "--aggregate",
                str(f["spec"]),
                "-o",
                o,
            ],
            keys("aggregator_outputs"),
        ),
        "audit validate": (
            lambda f, o: ["audit", "validate", audit(f), "-o", o],
            keys("ok"),
        ),
        "audit diff": (
            lambda f, o: ["audit", "diff", audit(f), audit(f), "-o", o],
            keys("drift"),
        ),
        "audit compare": (
            lambda f, o: [
                "audit",
                "compare",
                audit(f),
                str(f["reference"]),
                str(f["reference"]),
                "-o",
                o,
            ],
            keys("verdict"),
        ),
        "audit verify": (
            lambda f, o: ["audit", "verify", audit(f), "-o", o],
            keys("verdict"),
        ),
        "audit sheet": (lambda f, o: ["audit", "sheet", audit(f), "-o", o], workbook),
        **{
            f"audit {question}": (
                lambda f, o, q=question, c=column: ["audit", q, audit(f), *c, "-o", o],
                _a_report(question),
            )
            for question, column in questions.items()
        },
        "describe": (
            lambda f, o: ["describe", str(f["book"]), "-o", o],
            keys("columns"),
        ),
        "grade": (
            lambda f, o: [
                "grade",
                str(f["model"]),
                str(f["book"]),
                "--expected",
                str(f["expected"]),
                "-o",
                o,
            ],
            keys("answer"),
        ),
        "docs": (lambda _f, o: ["docs", "survival", "-o", o], keys("results")),
        "knowledge": (lambda _f, o: ["knowledge", "csm", "-o", o], keys("results")),
        "tutorial list": (
            lambda _f, o: ["tutorial", "list", "-o", o],
            keys("tutorials"),
        ),
        "tutorial init": (
            lambda _f, o: ["tutorial", "init", "level-1", "-o", o],
            tutorial_copy,
        ),
        "tutorial check": (
            lambda _f, o: ["tutorial", "check", "rollforward-patterns", "-o", o],
            keys("tutorial", "verdict"),
        ),
        "skills list": (lambda _f, o: ["skills", "list", "-o", o], keys("skills")),
        "skills install": (
            lambda f, o: [
                *("skills", "install", "--target", "copilot"),
                *("--dir", str(f["book"].parent), "-o", o),
            ],
            keys("directory", "targets"),
        ),
        "skills status": (
            lambda _f, o: ["skills", "status", "-o", o],
            keys("directory", "targets"),
        ),
    }


_COMMAND_LINES = _command_lines()


def test_every_command_is_given_a_case_here() -> None:
    assert set(_COMMAND_LINES) == _THE_NAMES


@pytest.mark.usefixtures("folding", "the_api")
@pytest.mark.parametrize("name", sorted(_COMMAND_LINES))
def test_output_names_the_file_the_command_makes(
    made: dict[str, Path], tmp_path: Path, name: str
) -> None:
    command_line, holds = _COMMAND_LINES[name]
    target = tmp_path / "made-here"

    result = runner.invoke(app, command_line(made, str(target)))

    assert result.exit_code == 0, result.output
    assert target.exists(), result.output
    holds(target)
    # The one file named, and nothing beside it under a name of its own.
    assert [path.name for path in tmp_path.iterdir()] == ["made-here"]


@pytest.mark.usefixtures("folding", "the_api")
@pytest.mark.parametrize("name", sorted(_COMMAND_LINES))
def test_the_long_spelling_is_output(
    made: dict[str, Path], tmp_path: Path, name: str
) -> None:
    command_line, holds = _COMMAND_LINES[name]
    target = tmp_path / "made-here"
    argv = command_line(made, str(target))
    argv[argv.index("-o")] = "--output"

    result = runner.invoke(app, argv)

    assert result.exit_code == 0, result.output
    holds(target)


@pytest.mark.parametrize(
    ("command", "gone"),
    [
        (["run", "M", "D"], "--results"),
        (["run", "M", "D"], "--output-file"),
        (["audit", "export", "M", "D"], "--artifact"),
        (["audit", "export", "M", "D"], "--output-file"),
        (["audit", "run", "A", "D", "--engine", "x"], "--results"),
        (["audit", "validate", "A"], "--output-file"),
        (["audit", "diff", "A", "B"], "--output-file"),
        (["audit", "compare", "A", "B", "C"], "--output-file"),
        (["audit", "verify", "A"], "--output-file"),
        (["audit", "trace", "A", "x"], "--output-file"),
        (["tutorial", "init", "level-1"], "--dest"),
        (["tutorial", "init", "level-1"], "-d"),
    ],
)
def test_the_old_spellings_are_gone(command: list[str], gone: str) -> None:
    """No alias: Click refuses the old spelling as an option it does not know."""
    result = runner.invoke(app, [*command, gone, "x"])

    assert result.exit_code == 2, result.output
    assert "No such option" in result.output


def test_export_s_second_output_is_results_alone(
    made: dict[str, Path], tmp_path: Path
) -> None:
    audit, results = tmp_path / "a.json", tmp_path / "r.parquet"

    result = runner.invoke(
        app,
        [
            "audit",
            "export",
            str(made["model"]),
            str(made["book"]),
            "-o",
            str(audit),
            "--results",
            str(results),
        ],
    )

    assert result.exit_code == 0, result.output
    assert _json(audit)["model"]["results"]["path"].endswith("/r.parquet")
    assert pl.read_parquet(results).height == 2
