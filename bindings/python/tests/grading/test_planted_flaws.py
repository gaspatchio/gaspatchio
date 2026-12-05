# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The planted flaws increments 1 and 2 must catch, each run through ``gspio grade``.

The planted-flaw cases (``fixtures/README.md``): a small model, its policy
data, the expected values and what the grade must say. Each is run as a
user runs it, and held to its answer, its exit, the words on its first
line, the findings it is there for and those it must not give -- and its
value counts to those of an independent reading of the rule, written
apart from this one.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio.cli import app
from gaspatchio.grading import ExpectedTableRefused, write_expected_table

runner = CliRunner()

_FIXTURES = Path(__file__).parent / "fixtures"
_INCREMENTS = ("increment-1", "increment-2", "idiom-1", "idiom-2")
_EXIT = {"yes": 0, "no": 1, "refused": 2, "not_shown": 4}


def _cases() -> list[str]:
    return sorted(
        f"{increment}/{path.name}"
        for increment in _INCREMENTS
        for path in (_FIXTURES / increment).iterdir()
        if path.is_dir() and not path.name.startswith("__")
    )


def _argv(case: Path, here: Path, answer: dict[str, object]) -> list[str]:
    # The model and any local module it imports, and its policy data.
    for source in [*case.glob("*.py"), case / "policy_data.parquet"]:
        shutil.copy(source, here / source.name)
    argv = ["grade", str(here / "model.py"), str(here / "policy_data.parquet")]
    given = answer.get("expected")
    if given == "timelines.parquet":
        writer: dict[str, object] = answer["writer"]  # type: ignore[assignment]
        table = write_expected_table(
            pl.read_parquet(case / "timelines.parquet"),
            here / "expected.parquet",
            id_column=str(writer["id_column"]),
            source_policies=writer.get("source_policies"),  # type: ignore[arg-type]
            totals_policies=writer.get("totals_policies"),  # type: ignore[arg-type]
            tool="planted-flaw fixtures",
            tool_version="f0e206b",
            source_digest=None,
        )
        argv += ["--expected", str(table)]
    elif given is not None:
        shutil.copy(case / str(given), here / str(given))
        argv += ["--expected", str(here / str(given))]
    return argv


@pytest.mark.parametrize("name", _cases())
def test_the_grade_says_what_the_case_states(tmp_path: Path, name: str) -> None:
    case = _FIXTURES / name
    answer = json.loads((case / "answer.json").read_text())
    refused: ExpectedTableRefused | None = None
    try:
        argv = _argv(case, tmp_path, answer)
    except ExpectedTableRefused as error:
        refused = error
    if refused is not None:
        # The writer refuses a table the grade would refuse, before any run.
        assert answer["answer"] == "refused", refused
        for named in answer["names"]:
            assert str(named) in str(refused), refused
        return

    text = runner.invoke(app, argv)
    document = runner.invoke(app, [*_argv(case, tmp_path, answer), "--json"])

    assert text.exit_code == _EXIT[answer["answer"]] == answer["exit"], text.output
    said = " ".join((text.stdout + text.stderr).split())
    if answer["answer"] == "refused":
        for named in answer["names"]:
            assert str(named) in said, said
        return
    first = text.stdout.splitlines()[0]
    for words in answer["first_line_has"]:
        assert words in first, first
    for words in answer["report_has"]:
        assert words in said, said
    report = json.loads(document.stdout)
    codes = {finding["code"] for finding in report["findings"]}
    assert set(answer["required"]) <= codes, (codes, answer["required"])
    assert not set(answer["absent"]) & codes, (codes, answer["absent"])
    for named in answer["names"]:
        assert str(named) in said, said


@pytest.mark.parametrize("name", _cases())
def test_the_counts_are_those_of_an_independent_reading(
    tmp_path: Path, name: str
) -> None:
    case = _FIXTURES / name
    answer = json.loads((case / "answer.json").read_text())
    reference = answer.get("reference", {}).get("numbers")
    if answer["answer"] in {"refused", "not_shown"} or not reference:
        pytest.skip("nothing was compared")

    result = runner.invoke(app, [*_argv(case, tmp_path, answer), "--json"])

    document = json.loads(result.stdout)
    numbers = document["themes"]["numbers"]
    # The report rounds the share to six decimals.
    assert document["match_share"] == pytest.approx(
        answer["reference"]["match_share"], abs=1e-6
    )
    totals = answer["reference"].get("totals")
    if totals is not None:
        assert numbers["totals_compared"] == reference["totals_compared"]
        assert (
            numbers["on_book_totals_only"] == answer["reference"]["on_book_totals_only"]
        )
        assert {
            "compared": numbers["totals"]["compared"],
            "match": numbers["totals"]["match"],
            "within_tolerance": numbers["totals"]["within_tolerance"],
            "over_tolerance": numbers["totals"]["over_tolerance"],
            "of_which_missing": numbers["totals"]["missing"],
            "sums_over": numbers["totals"]["sums_over"],
        } == {
            key: totals[key]
            for key in (
                "compared",
                "match",
                "within_tolerance",
                "over_tolerance",
                "of_which_missing",
                "sums_over",
            )
        }
    assert {
        "compared": numbers.get("compared"),
        "match": numbers.get("match"),
        "within_tolerance": numbers.get("within_tolerance"),
        "over_tolerance": numbers.get("over_tolerance"),
        "of_which_missing": numbers.get("missing"),
    } == {
        key: reference[key]
        for key in (
            "compared",
            "match",
            "within_tolerance",
            "over_tolerance",
            "of_which_missing",
        )
    }


@pytest.mark.parametrize("name", _cases())
def test_each_finding_s_count_and_the_first_line_s_numbers_are_the_case_s(
    tmp_path: Path, name: str
) -> None:
    # Ruled 2026-11-19 (D): a case states each finding's count and the
    # numbers its first line gives, and both are held to them.
    case = _FIXTURES / name
    answer = json.loads((case / "answer.json").read_text())
    if "counts" not in answer:
        pytest.skip("nothing was compared")

    result = runner.invoke(app, [*_argv(case, tmp_path, answer), "--json"])

    report = json.loads(result.stdout)
    counted: dict[str, object] = {}
    # A case's counts are the numbers'; its idiom findings are stated apart.
    for finding in (f for f in report["findings"] if f["theme"] == "numbers"):
        if finding["code"] == "N7":
            counted.setdefault("N7", []).append(  # type: ignore[union-attr]
                {"column": finding["where"], "count": finding["count"]}
            )
        else:
            counted[finding["code"]] = finding["count"]
    assert counted == answer["counts"]
    stated = answer.get("first_line")
    if stated is None:
        return
    first = runner.invoke(app, _argv(case, tmp_path, answer)).stdout.splitlines()[0]
    for phrase in ("policies_phrase", "tolerance_phrase"):
        assert stated[phrase] in first, (stated[phrase], first)
    assert f"{stated['match_share_printed']} of values match to rounding" in first
    deciding = [finding for finding in report["findings"] if finding["decides"]]
    if stated["deciding"] is None:
        assert not deciding, deciding
        return
    assert (deciding[0]["code"], deciding[0]["count"]) == (
        stated["deciding"],
        stated["deciding_count"],
    )
    not_stated = answer.get("reference", {}).get("not_stated")
    if not_stated:
        assert report["themes"]["numbers"]["not_stated"] == not_stated


@pytest.mark.parametrize("name", [one for one in _cases() if "idiom" in one])
def test_the_idiom_findings_are_the_case_s(tmp_path: Path, name: str) -> None:
    # Each case names every opaque step or loop over data it plants, by code,
    # file and line, with the words its sentence must hold. I-loop was
    # the fixtures' placeholder for I2.
    case = _FIXTURES / name
    answer = json.loads((case / "answer.json").read_text())

    result = runner.invoke(app, [*_argv(case, tmp_path, answer), "--json"])

    report = json.loads(result.stdout)
    found = [f for f in report["findings"] if f["theme"] == "idiom"]
    stated = answer["idiom"]
    assert sorted((f["code"], f["where"]) for f in found) == sorted(
        (
            "I2" if one["code"] == "I-loop" else one["code"],
            f"{one['file']}:{one['line']}",
        )
        for one in stated
    )
    assert report["themes"]["idiom"] == {"status": "reported", "findings": len(stated)}
    for one in stated:
        for words in one.get("message_has", []):
            assert any(words in f["message"] for f in found), (words, found)
    assert not any(f["decides"] for f in found)
