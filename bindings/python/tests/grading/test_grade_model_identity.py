# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The grade report names the model and the policy data it graded.

A reviewer holding a grade report and an audit file has to know they are of
one model over one book. So the report carries the audit file's own four
identities -- ``graph_fingerprint``, ``formulas_fingerprint``,
``model.source_sha`` and ``book.digest`` -- as the very strings the audit file
carries, compared by equality. One the grade could not take is null, and
the report says why.
"""

from __future__ import annotations

import json
from textwrap import dedent
from typing import TYPE_CHECKING, Any

import polars as pl
from typer.testing import CliRunner

from gaspatchio._canonical import short_fingerprint
from gaspatchio._cli_contract import Status
from gaspatchio.cli import app
from gaspatchio.grading import _command

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from gaspatchio.runner import ModelRunResult

runner = CliRunner()

_MODEL = """
    def main(af):
        af.doubled = af.sum_assured * 2.0
        af.loaded = af.doubled + af.age
        return af
"""

_EDITED = """
    def main(af):
        af.doubled = af.sum_assured * 3.0
        af.loaded = af.doubled + af.age
        return af
"""

_RAISES = """
    def main(af):
        raise ZeroDivisionError("division by zero")
"""

_IDENTITIES = ("graph_fingerprint", "formulas_fingerprint", "source_sha", "book_digest")


def _book(tmp_path: Path, sums: list[float] | None = None) -> Path:
    path = tmp_path / "book.parquet"
    pl.DataFrame(
        {
            "policy_id": list(range(1, 8)),
            "sum_assured": sums or [100.0 * one for one in range(1, 8)],
            "age": [30 + one for one in range(7)],
        }
    ).write_parquet(path)
    return path


def _model(tmp_path: Path, source: str = _MODEL) -> Path:
    path = tmp_path / "model.py"
    path.write_text(dedent(source))
    return path


def _graded(model: Path, book: Path, *more: str) -> dict[str, Any]:
    ran = runner.invoke(app, ["grade", str(model), str(book), "--json", *more])
    assert ran.exit_code == Status.UNDECIDED, ran.output
    document: dict[str, Any] = json.loads(ran.stdout)
    return document["model"]


def _audit_file(model: Path, book: Path, out: Path) -> dict[str, Any]:
    ran = runner.invoke(app, ["audit", "export", str(model), str(book), "-o", str(out)])
    assert ran.exit_code == 0, ran.output
    document: dict[str, Any] = json.loads(out.read_text())
    return document


def _of_the_audit_file(document: dict[str, Any]) -> dict[str, Any]:
    return {
        "graph_fingerprint": document["graph_fingerprint"],
        "formulas_fingerprint": document["formulas_fingerprint"],
        "source_sha": document["model"]["source_sha"],
        "book_digest": document["book"]["digest"],
    }


def test_the_grade_names_the_model_as_its_audit_file_does(tmp_path: Path) -> None:
    model, book = _model(tmp_path), _book(tmp_path)

    graded = _graded(model, book)
    audit = _of_the_audit_file(_audit_file(model, book, tmp_path / "a.json"))

    assert {name: graded[name] for name in _IDENTITIES} == audit
    assert all(isinstance(value, str) for value in audit.values())
    assert graded["not_recorded"] is None


def test_a_book_cut_into_batches_is_named_as_the_whole_book(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The frame kept is the first batch's; the book's digest is every policy's."""
    real = _command.run_model_in_batches
    sizes: list[int | None] = []

    def in_twos(*args: Any, **kwargs: Any) -> ModelRunResult:  # noqa: ANN401 -- passed through
        kwargs["batch_size"] = 2
        ran = real(*args, **kwargs)
        sizes.append(ran.batch_size)
        return ran

    monkeypatch.setattr(_command, "run_model_in_batches", in_twos)
    model, book = _model(tmp_path), _book(tmp_path)

    graded = _graded(model, book)
    audit = _of_the_audit_file(_audit_file(model, book, tmp_path / "a.json"))

    assert sizes == [2]
    assert {name: graded[name] for name in _IDENTITIES} == audit


def test_an_edited_formula_moves_the_model_and_not_the_book(tmp_path: Path) -> None:
    book = _book(tmp_path)
    before = _graded(_model(tmp_path), book)
    after = _graded(_model(tmp_path, _EDITED), book)

    assert after["graph_fingerprint"] != before["graph_fingerprint"]
    assert after["formulas_fingerprint"] != before["formulas_fingerprint"]
    assert after["source_sha"] != before["source_sha"]
    assert after["book_digest"] == before["book_digest"]


def test_one_policy_s_data_moves_the_book_and_not_the_model(tmp_path: Path) -> None:
    model = _model(tmp_path)
    before = _graded(model, _book(tmp_path))
    sums = [100.0 * one for one in range(1, 8)]
    sums[3] = 401.0
    after = _graded(model, _book(tmp_path, sums))

    assert after["book_digest"] != before["book_digest"]
    for name in ("graph_fingerprint", "formulas_fingerprint", "source_sha"):
        assert after[name] == before[name]


def test_a_model_that_did_not_run_records_no_run_identity(tmp_path: Path) -> None:
    """The file's digest is its bytes', run or not; the rest are null, said why."""
    model, book = _model(tmp_path, _RAISES), _book(tmp_path)

    ran = runner.invoke(app, ["grade", str(model), str(book), "--json"])
    as_text = runner.invoke(app, ["grade", str(model), str(book)])

    graded = json.loads(ran.stdout)["model"]
    assert graded["graph_fingerprint"] is None
    assert graded["formulas_fingerprint"] is None
    assert graded["book_digest"] is None
    assert graded["source_sha"] is not None
    assert graded["not_recorded"] == "the model did not run: division by zero"
    line = next(one for one in as_text.stdout.splitlines() if one.startswith("model"))
    assert "graph, formulas, book not recorded: the model did not run" in line
    assert f"source {short_fingerprint(graded['source_sha'])}" in line


def test_the_text_names_each_identity_short_after_the_version(tmp_path: Path) -> None:
    model, book = _model(tmp_path), _book(tmp_path)
    graded = _graded(model, book)

    lines = runner.invoke(app, ["grade", str(model), str(book)]).stdout.splitlines()

    version = next(i for i, one in enumerate(lines) if one.startswith("version"))
    assert lines[version + 1] == (
        f"{'model':<9}graph {short_fingerprint(graded['graph_fingerprint'])}"
        f" · formulas {short_fingerprint(graded['formulas_fingerprint'])}"
        f" · source {short_fingerprint(graded['source_sha'])}"
        f" · book {short_fingerprint(graded['book_digest'])}"
    )


def test_a_grade_that_runs_no_model_says_so(tmp_path: Path) -> None:
    model, book = _model(tmp_path), _book(tmp_path)

    ran = runner.invoke(
        app, ["grade", str(model), str(book), "--json", "--only", "idiom"]
    )

    graded = json.loads(ran.stdout)["model"]
    assert graded["graph_fingerprint"] is None
    assert graded["book_digest"] is None
    assert graded["source_sha"] is not None
    assert graded["not_recorded"] == "the grade did not run the model: --only idiom"


def test_an_audit_alone_names_the_model_by_its_export(tmp_path: Path) -> None:
    model, book = _model(tmp_path), _book(tmp_path)

    ran = runner.invoke(
        app, ["grade", str(model), str(book), "--json", "--only", "audit"]
    )
    audit = _of_the_audit_file(_audit_file(model, book, tmp_path / "a.json"))

    graded = json.loads(ran.stdout)["model"]
    assert {name: graded[name] for name in _IDENTITIES} == audit
    assert graded["not_recorded"] is None
