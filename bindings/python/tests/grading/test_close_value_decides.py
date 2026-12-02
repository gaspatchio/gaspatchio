# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A value within 1% that does not match to rounding decides (ruled 2026-11-29).

No correct model graded has had one, and real errors read as one: a
timeline one period out, a convention 0.4% off. So N5 turns the answer to
NO, exit 1, and gives the first line its reason. The 1% line still
separates N1 (over) from N5 (close) in the findings; close book totals
decide the same way; and where N5 is the only finding that decides, it
still names a variable that matches the source one period out.
"""

from __future__ import annotations

from gaspatchio._cli_contract import Status

from .test_grade_report import _codes, _report, _totals, _totals_only
from .test_one_period_match import _PLAIN, _grade, _one_period_early, _source


def test_a_value_close_and_not_equal_makes_the_answer_no() -> None:
    report = _grade({"reserve": (_source(100.0), [v * 1.004 for v in _source(100.0)])})

    assert report.answer == "no"
    assert report.status == Status.FINDING
    assert report.numbers_status == "failed"
    n5 = _codes(report)["N5"]
    assert n5.decides
    assert report.first_line().startswith(
        "NO  24 values within tolerance but not equal to rounding: reserve, policy "
    )
    assert _PLAIN in n5.message


def test_n5_alone_deciding_still_names_a_one_period_match() -> None:
    report = _grade({"reserve": (_source(100.0), _one_period_early(100.0))})

    assert report.answer == "no"
    assert {f.code for f in report.findings if f.decides} == {"N5"}
    assert (
        "reserve matches the source one period later at all 22 values compared"
        in _codes(report)["N5"].message
    )


def test_an_over_value_still_gives_the_first_line_its_reason() -> None:
    report = _grade(
        {
            "reserve": (_source(100.0), _one_period_early(100.0)),
            "premium": (_source(10.0), [v * 1.05 for v in _source(10.0)]),
        }
    )

    found = _codes(report)
    assert report.answer == "no"
    assert found["N1"].decides
    assert found["N5"].decides
    assert report.first_line().startswith("NO  24 values over tolerance")
    assert "matches the source" not in found["N5"].message


def test_a_close_book_total_decides_the_same_way() -> None:
    report = _report(_totals_only([100.0, 200.0], [100.0, 200.5]), totals_policies=3)

    assert report.answer == "no"
    assert _codes(report)["N5"].decides
    assert report.first_line().startswith(
        "NO  1 value within tolerance but not equal to rounding: claims, book total"
    )


def test_every_value_matching_to_rounding_is_still_yes() -> None:
    report = _report(_totals([100.0, 200.0, 300.0]))

    assert report.answer == "yes"
    assert "N5" not in _codes(report)
    assert "100.0% of values match to rounding" in report.first_line()
