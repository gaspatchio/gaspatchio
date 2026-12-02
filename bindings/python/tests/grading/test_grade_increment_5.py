# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The planted flaws increment 5 must catch: the ``--audit`` cases.

Each case
is a small model with its table, its policy data, the expected values and
what the grade must say. Each is copied whole and graded as a user grades
it, held to its answer, its exit, its first line, the audit theme's status
and each audit finding the case names. ``audit_also`` -- the checks the
installed commands showed failing beside the one the case is there for --
is held loosely, as the case says, and not asserted.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from gaspatchio.cli import app
from gaspatchio.grading import _audit

runner = CliRunner()

_CASES = Path(__file__).parent / "fixtures" / "increment-5"
_WORD = {"failed": "failed", "could not be checked": "not-checked"}


def _cases() -> list[str]:
    return sorted(path.name for path in _CASES.iterdir() if path.is_dir())


def _the_table_moves_after_both_runs(
    monkeypatch: pytest.MonkeyPatch, table: Path, to: Path
) -> None:
    """Plant 03: the table leaves every folder given, after both exports."""
    exported = _audit.export_the_run
    runs: list[int] = []

    def then_moved(*args: object, **kwargs: object) -> dict[str, object]:
        document = exported(*args, **kwargs)  # type: ignore[arg-type]
        runs.append(1)
        if len(runs) == 2:  # the second export
            to.mkdir()
            table.rename(to / table.name)
        return document

    monkeypatch.setattr(_audit, "export_the_run", then_moved)


def _graded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, *, json_form: bool
) -> tuple[dict[str, object], object]:
    """Grade a fresh copy of the case; return its answer and the run."""
    here = tmp_path / ("json" if json_form else "text")
    case = here / "case"
    shutil.copytree(_CASES / name, case)
    answer = json.loads((case / "answer.json").read_text())
    if name == "03-table-not-found":
        _the_table_moves_after_both_runs(
            monkeypatch, case / "fee_rates.parquet", here / "moved"
        )
    argv = [
        "grade",
        str(case / "model.py"),
        str(case / "policy_data.parquet"),
        "--expected",
        str(case / str(answer["expected"])),
        *(["--audit"] if answer["audit"] else []),
        *(["--json"] if json_form else []),
    ]
    return answer, runner.invoke(app, argv)


@pytest.mark.parametrize("name", _cases())
def test_the_grade_says_what_the_case_states(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    answer, text = _graded(tmp_path, monkeypatch, name, json_form=False)
    _, ran = _graded(tmp_path, monkeypatch, name, json_form=True)
    assert text.exit_code == ran.exit_code == answer["exit"], text.output  # type: ignore[attr-defined]
    first = text.stdout.splitlines()[0]  # type: ignore[attr-defined]
    for words in answer["first_line_has"]:  # type: ignore[union-attr]
        assert words in first, first
    said = " ".join(text.stdout.split())  # type: ignore[attr-defined]
    for words in answer["report_has"]:  # type: ignore[union-attr]
        assert words in said, (words, said)
    report = json.loads(ran.stdout)  # type: ignore[attr-defined]
    assert report["answer"] == answer["answer"]
    codes = {finding["code"] for finding in report["findings"]}
    assert not set(answer["absent"]) & codes, codes  # type: ignore[arg-type]
    assert report["themes"]["audit"]["status"] == answer["audit_status"]
    audit = [f for f in report["findings"] if f["theme"] == "audit"]
    for wanted in answer["audit_findings"]:  # type: ignore[union-attr]
        found = [f for f in audit if f["code"] == f"A{wanted['check']}"]
        assert found, (wanted, audit)
        assert found[0]["name"].endswith(_WORD[wanted["outcome"]]), found[0]
        assert found[0]["decides"]
        # The case names what the finding must name: its place or its sentence.
        for named in wanted["names"]:
            assert named in f"{found[0]['where']} {found[0]['message']}", found[0]
    for idiom in answer["idiom"]:  # type: ignore[union-attr]
        assert any(
            f["code"] == idiom["code"]
            and f["where"] == f"{idiom['file']}:{idiom['line']}"
            for f in report["findings"]
        ), report["findings"]
