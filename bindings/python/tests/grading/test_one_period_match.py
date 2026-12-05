# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""N5 says what values close and not equal show (ruled 2026-11-26).

A timeline one period out, on a series that moves less than 1% a period,
is within 1% at every value with none matching to rounding. Such values
now decide, NO (ruled 2026-11-29). Where N5 is the only finding that
decides, it compares each variable's non-matching values with the source
moved one period each way, and where every one compared then matches to
rounding, says so. Otherwise it says that close and not equal is how a
timing or convention error under 1% reads. It states the match, never
the cause.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import polars as pl
from typer.testing import CliRunner

from gaspatchio.cli import app
from gaspatchio.grading import write_expected_table
from gaspatchio.grading._delivery import GradeTotals
from gaspatchio.grading._report import (
    GradeReport,
    _compared_values,
    breadth_of,
    grade_report,
)
from gaspatchio.grading._rule import Compared, compare

_PERIODS = 12
_GROWTH = 1.005  # 0.5% a period: every value one period out is within 1%
_PLAIN = "close and not equal is how a timing or convention error under 1% reads"
_SHIFT_FIXTURE = Path(__file__).parent / "fixtures" / "increment-1" / "06-shift-slow"


def _source(start: float) -> list[float]:
    return [start * _GROWTH**t for t in range(_PERIODS)]


def _one_period_early(start: float) -> list[float]:
    """Give at each period the source's value one period later."""
    return [start * _GROWTH ** (t + 1) for t in range(_PERIODS)]


def _one_period_late(start: float) -> list[float]:
    """Give at each period the source's value one period earlier."""
    return [start * _GROWTH ** (t - 1) for t in range(_PERIODS)]


def _grade(lines: dict[str, tuple[list[float], list[float]]]) -> GradeReport:
    """Grade two policies whose ``variable: (expected, model)`` lines are given."""
    ids = ["1", "2"]
    joined = pl.DataFrame(
        [
            {
                "policy": policy,
                "variable": variable,
                "period": period,
                "expected": expected[period] * (1 + index),
                "model": model[period] * (1 + index),
            }
            for index, policy in enumerate(ids)
            for variable, (expected, model) in lines.items()
            for period in range(_PERIODS)
        ],
        schema={
            "policy": pl.String,
            "variable": pl.String,
            "period": pl.Int64,
            "expected": pl.Float64,
            "model": pl.Float64,
        },
    )
    compared = compare(
        joined, {name: max(map(abs, e)) * 2 for name, (e, _) in lines.items()}
    )
    totals = GradeTotals(
        match=compared.match,
        within=compared.within,
        over=compared.over,
        missing=compared.missing,
        non_matches=compared.non_matches,
        policy_failures=compared.policy_failures,
        by_variable=compared.by_variable,
        aggregate=Compared.nothing(),
        compared_ids=frozenset(ids),
        variables=frozenset(lines),
        output_columns=len(lines) + 1,
        shifts=compared.shifts,
    )
    book = pl.DataFrame({"policy_id": [1, 2], "age": [30, 40]})
    return grade_report(
        totals,
        expected_given=True,
        source_policies=2,
        source_tool="tests 1",
        policies_in_data=2,
        model_failure=None,
        breadth=breadth_of(book, "policy_id", frozenset(ids)),
    )


def _n5(report: GradeReport) -> str:
    (n5,) = [finding for finding in report.findings if finding.code == "N5"]
    return n5.message


def test_a_model_one_period_early_is_named_on_n5() -> None:
    report = _grade({"reserve": (_source(100.0), _one_period_early(100.0))})

    assert report.answer == "no"
    message = _n5(report)
    assert "reserve matches the source one period later at all 22 values compared" in (
        message
    )
    assert "do not fail" not in message
    assert _PLAIN not in message


def test_a_model_one_period_late_is_named_on_n5() -> None:
    report = _grade({"reserve": (_source(100.0), _one_period_late(100.0))})

    assert report.answer == "no"
    assert (
        "reserve matches the source one period earlier at all 22 values compared"
        in _n5(report)
    )


def test_a_match_resting_on_few_values_says_how_few() -> None:
    # A floor error moving one value of a flat line reads as a shift on that
    # one value; the count says how little the sentence rests on (ruled
    # 2026-11-27), where "every compared period" read as the whole line.
    flat = [100.0] * 5 + [100.5] * (_PERIODS - 5)
    model = list(flat)
    model[4] = 100.5

    report = _grade({"reserve": (flat, model)})

    assert report.answer == "no"
    # One value on each of the two policies.
    assert "reserve matches the source one period later at all 2 values compared" in (
        _n5(report)
    )
    assert _compared_values(1) == "the one value compared"


def test_a_shift_that_holds_on_all_but_one_value_is_not_claimed() -> None:
    model = _one_period_early(100.0)
    model[5] *= 1.001

    report = _grade({"reserve": (_source(100.0), model)})

    assert report.answer == "no"
    message = _n5(report)
    assert "matches the source" not in message
    assert _PLAIN in message


def test_a_convention_error_under_one_percent_gets_the_plain_warning() -> None:
    report = _grade({"reserve": (_source(100.0), [v * 1.004 for v in _source(100.0)])})

    assert report.answer == "no"
    message = _n5(report)
    assert "matches the source" not in message
    assert _PLAIN in message
    assert "do not fail" not in message


def test_only_the_variable_that_moved_is_named() -> None:
    report = _grade(
        {
            "reserve": (_source(100.0), _one_period_early(100.0)),
            "premium": (_source(10.0), [v * 1.004 for v in _source(10.0)]),
        }
    )

    message = _n5(report)
    assert "reserve matches the source one period later" in message
    assert "premium matches" not in message
    assert _PLAIN in message


def test_a_value_over_keeps_the_plain_warning_and_names_no_shift() -> None:
    report = _grade(
        {
            "reserve": (_source(100.0), _one_period_early(100.0)),
            "premium": (_source(10.0), [v * 1.05 for v in _source(10.0)]),
        }
    )

    assert report.answer == "no"
    message = _n5(report)
    assert "matches the source" not in message
    assert _PLAIN in message


def test_the_planted_shift_reads_its_match_through_gspio_grade(
    tmp_path: Path,
) -> None:
    """The planted flaw: every account value one period early, 0.5% a period."""
    for source in [
        *_SHIFT_FIXTURE.glob("*.py"),
        _SHIFT_FIXTURE / "policy_data.parquet",
    ]:
        shutil.copy(source, tmp_path / source.name)
    table = write_expected_table(
        pl.read_parquet(_SHIFT_FIXTURE / "timelines.parquet"),
        tmp_path / "expected.parquet",
        id_column="policy_id",
        source_policies=3,
        totals_policies=None,
        tool="planted-flaw fixtures",
        tool_version="f0e206b",
        source_digest=None,
    )
    argv = [
        "grade",
        str(tmp_path / "model.py"),
        str(tmp_path / "policy_data.parquet"),
        "--expected",
        str(table),
    ]

    text = CliRunner().invoke(app, argv)
    document = json.loads(CliRunner().invoke(app, [*argv, "--json"]).stdout)

    assert text.exit_code == 1, text.output
    first = text.stdout.splitlines()[0]
    assert first.startswith(
        "NO  36 values within tolerance but not equal to rounding: account_value"
    )
    assert "0.0% of values match to rounding" in first
    (n5,) = [f for f in document["findings"] if f["code"] == "N5"]
    assert n5["count"] == 36
    assert n5["message"] == (
        "36 values within tolerance but not equal to rounding: account_value "
        "matches the source one period later at all 33 values compared"
    )
    assert n5["message"] in " ".join(text.stdout.split())
