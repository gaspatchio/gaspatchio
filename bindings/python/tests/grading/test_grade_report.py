# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The report: one first line, a line for each theme, the findings.

The first line answers the command's one question -- can this model be
relied on in place of the one it came from -- with YES, NO or NOT SHOWN,
and the count of policies the answer rests on. Every theme prints a line
every time, so silence is never read as a pass.
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import TYPE_CHECKING

import polars as pl

from gaspatchio._cli_contract import Status
from gaspatchio.grading._delivery import GradeTotals
from gaspatchio.grading._report import breadth_of, grade_report
from gaspatchio.grading._rule import Compared, compare

if TYPE_CHECKING:
    from gaspatchio.grading._report import Finding, GradeReport


def _book() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy_id": [1, 2, 3],
            "smoker": ["N", "N", "S"],
            "age": [30, 40, 50],
        }
    )


def _totals(model: list[float | None], *, policies: int = 2) -> GradeTotals:
    ids = [str(i + 1) for i in range(policies)]
    joined = pl.DataFrame(
        {
            "policy": [p for p in ids for _ in range(3)],
            "variable": ["reserve"] * 3 * policies,
            "period": [0, 1, 2] * policies,
            "expected": [100.0, 200.0, 300.0] * policies,
            "model": model * policies,
        },
        schema_overrides={"model": pl.Float64, "period": pl.Int64},
    )
    compared = compare(joined, {"reserve": 300.0})
    return GradeTotals(
        match=compared.match,
        within=compared.within,
        over=compared.over,
        missing=compared.missing,
        non_matches=compared.non_matches,
        policy_failures=compared.policy_failures,
        by_variable=compared.by_variable,
        aggregate=Compared.nothing(),
        compared_ids=frozenset(ids),
        variables=frozenset({"reserve"}),
        output_columns=4,
    )


def _report(  # noqa: PLR0913 -- the report's inputs, each a fact
    totals: GradeTotals | None,
    *,
    in_source: int | None = 3,
    failure: str | None = None,
    table: bool = True,
    totals_policies: int | None = None,
    not_stated: int = 0,
) -> GradeReport:
    ids = totals.compared_ids if totals is not None else frozenset()
    return grade_report(
        totals,
        expected_given=table,
        source_policies=in_source,
        source_tool="tests 1" if in_source is not None else None,
        policies_in_data=3,
        model_failure=failure,
        breadth=breadth_of(_book(), "policy_id", ids),
        totals_policies=totals_policies,
        not_stated=not_stated,
    )


def test_a_book_that_reconciles_says_yes_on_its_first_line() -> None:
    report = _report(_totals([100.0, 200.0, 300.0]))

    first = report.text().splitlines()[0]
    assert report.answer == "yes"
    assert report.status == Status.ANSWERED
    assert first.startswith(
        "YES  reconciles to its source on 2 of 3 policies, within 1%"
    )
    assert "100.0% of values match to rounding" in first


def test_a_count_no_tool_stated_is_said_so() -> None:
    report = _report(_totals([100.0, 200.0, 300.0]), in_source=None)

    assert (
        "2 policies compared, source count not stated" in report.text().splitlines()[0]
    )
    assert report.document()["policies"] == {
        "compared": 2,
        "in_source": None,
        "in_policy_data": 3,
    }


def test_a_value_over_tolerance_says_no_and_where() -> None:
    report = _report(_totals([100.0, 250.0, 300.0]))

    first = report.text().splitlines()[0]
    assert report.answer == "no"
    assert report.status == Status.FINDING
    assert first.startswith("NO  ")
    assert "reserve, policy 1, period 1" in first
    codes = [finding["code"] for finding in report.document()["findings"]]
    assert "N1" in codes


def test_a_value_missing_from_the_output_says_no() -> None:
    report = _report(_totals([100.0, None, 300.0]))

    assert report.answer == "no"
    codes = [finding["code"] for finding in report.document()["findings"]]
    assert "N4" in codes


def test_no_table_is_not_shown() -> None:
    report = _report(None, table=False)

    first = report.text().splitlines()[0]
    assert report.answer == "not_shown"
    assert report.status == Status.UNDECIDED
    assert first == (
        "NOT SHOWN  the numbers were not compared: no expected values were given"
        " (--expected)"
    )


def test_a_model_that_raised_is_no_with_a_table_and_not_shown_without() -> None:
    with_table = _report(None, failure="ZeroDivisionError: division by zero")
    without = _report(None, failure="ZeroDivisionError: division by zero", table=False)

    assert (with_table.answer, with_table.status) == ("no", Status.FINDING)
    assert (without.answer, without.status) == ("not_shown", Status.UNDECIDED)
    for report in (with_table, without):
        assert "ZeroDivisionError" in report.text().splitlines()[0]


def test_every_theme_prints_a_line_in_order() -> None:
    lines = _report(_totals([100.0, 200.0, 300.0])).text().splitlines()

    themes = [
        line.split()[0]
        for line in lines
        if line.split()[:1]
        and line.split()[0] in {"numbers", "idiom", "speed", "audit"}
    ]
    assert themes == ["numbers", "idiom", "speed", "audit"]
    # The audit runs only when asked for, and its line says how to ask; idiom
    # and speed, made without their facts, say they were not asked for.
    assert sum("not checked     not asked for (--audit)" in line for line in lines) == 1
    assert any(line.startswith("idiom") and "not asked for" in line for line in lines)
    assert any(line.startswith("speed") and "not asked for" in line for line in lines)


def test_the_json_and_the_text_carry_the_same_counts() -> None:
    report = _report(_totals([100.0, 202.0, 300.0]))

    numbers = report.document()["themes"]["numbers"]
    text = report.text()
    assert numbers["compared"] == 6
    assert f"{numbers['compared']:,} values" in text
    assert f"within tolerance {numbers['within_tolerance']}" in text
    assert json.loads(json.dumps(report.document()))["format"] == "preview"


def test_one_policy_compared_is_a_warning_that_decides_nothing() -> None:
    report = _report(_totals([100.0, 200.0, 300.0], policies=1))

    assert report.answer == "yes"
    warned = [f for f in report.document()["findings"] if f["code"] == "N6"]
    assert len(warned) == 1
    assert warned[0]["decides"] is False


def test_a_column_one_value_across_the_compared_is_named() -> None:
    report = _report(_totals([100.0, 200.0, 300.0]))

    named = [f for f in report.document()["findings"] if f["code"] == "N7"]
    assert [finding["where"] for finding in named] == ["smoker"]


# --- book totals --------------------------------------------------------------


def _book_total(expected: list[float], model: list[float | None]) -> Compared:
    joined = pl.DataFrame(
        {
            "policy": [None] * len(expected),
            "variable": ["claims"] * len(expected),
            "period": list(range(len(expected))),
            "expected": expected,
            "model": model,
        },
        schema={
            "policy": pl.String,
            "variable": pl.String,
            "period": pl.Int64,
            "expected": pl.Float64,
            "model": pl.Float64,
        },
    )
    return compare(joined, {})


def _with_totals(
    totals: GradeTotals, expected: list[float], model: list[float | None]
) -> GradeTotals:
    return replace(
        totals,
        book_totals=_book_total(expected, model),
        has_book_totals=True,
    )


def _totals_only(expected: list[float], model: list[float | None]) -> GradeTotals:
    empty = Compared.nothing()
    return GradeTotals(
        match=0,
        within=0,
        over=0,
        missing=0,
        non_matches=empty.non_matches,
        policy_failures=empty.policy_failures,
        by_variable=empty.by_variable,
        aggregate=empty,
        compared_ids=frozenset(),
        variables=frozenset(),
        output_columns=4,
        book_totals=_book_total(expected, model),
        has_book_totals=True,
    )


def _codes(report: GradeReport) -> dict[str, Finding]:
    return {finding.code: finding for finding in report.findings}


def test_a_book_total_over_tolerance_says_no_on_n8() -> None:
    totals = _with_totals(
        _totals([100.0, 200.0, 300.0]), [100.0, 200.0, 300.0], [100.0, 204.0, 300.0]
    )

    report = _report(totals, totals_policies=3)

    found = _codes(report)
    assert report.answer == "no"
    assert {code for code, finding in found.items() if finding.decides} == {"N8"}
    assert found["N8"].where == "claims, book total, period 1"
    assert report.first_line().startswith("NO  ")
    assert "on 2 of 3 policies" in report.first_line()


def test_a_missing_book_total_is_n4_not_n8() -> None:
    report = _report(_totals_only([100.0, 200.0], [100.0, None]), totals_policies=3)

    found = _codes(report)
    assert report.answer == "no"
    assert "N4" in found
    assert "N8" not in found


def test_a_table_of_totals_only_says_so_on_its_first_line() -> None:
    report = _report(_totals_only([100.0, 200.0], [100.0, 200.0]), totals_policies=3)

    assert report.answer == "yes"
    assert report.first_line().startswith(
        "YES  reconciles to its source on book totals only, no policy compared, "
        "within 1%"
    )
    assert "N6" not in _codes(report)
    assert report.document()["themes"]["numbers"]["on_book_totals_only"] is True


def test_the_share_matching_counts_both_kinds_of_value() -> None:
    totals = _with_totals(
        _totals([100.0, 200.0, 300.0]), [100.0, 200.0], [100.0, 200.5]
    )

    report = _report(totals, totals_policies=3)

    assert report.document()["match_share"] == 0.875
    assert "87.5% of values match to rounding" in report.first_line()


def test_the_json_and_the_text_carry_the_totals() -> None:
    totals = _with_totals(
        _totals([100.0, 200.0, 300.0]), [100.0, 200.0], [100.0, 200.5]
    )

    report = _report(totals, totals_policies=3)

    document = json.loads(json.dumps(report.document()))
    numbers = document["themes"]["numbers"]
    assert numbers["totals_compared"] == 2
    assert numbers["totals"] == {
        "compared": 2,
        "match": 1,
        "within_tolerance": 1,
        "over_tolerance": 0,
        "missing": 0,
        "sums_over": [],
    }
    assert numbers["on_book_totals_only"] is False
    assert document["policies"]["totals_policies"] == 3
    assert numbers["compared"] == 6
    assert any(
        line.strip().startswith("book totals: 2 values")
        for line in report.text().splitlines()
    )
    assert any(
        value["policy"] is None and value["variable"] == "claims"
        for value in document["values"]
    )


def test_a_table_without_totals_adds_no_key() -> None:
    report = _report(_totals([100.0, 200.0, 300.0]))

    document = report.document()
    numbers = document["themes"]["numbers"]
    assert numbers["totals_compared"] == 0
    assert "totals" not in numbers
    assert "on_book_totals_only" not in numbers
    assert "totals_policies" not in document["policies"]
    assert not any("book totals" in line for line in report.text().splitlines())


def test_n8_counts_the_totals_over_and_n9_the_sums() -> None:
    # Ruled 2026-11-19 (C): each finding counts one kind of thing, so a
    # total's values and its sum along the timeline are two findings.
    report = _report(
        _totals_only([100.0, 200.0, 300.0], [102.0, 204.0, 306.0]), totals_policies=3
    )

    found = _codes(report)
    assert (found["N8"].count, found["N9"].count) == (3, 1)
    assert found["N8"].message.startswith("3 book totals over tolerance")
    assert found["N9"].message.startswith(
        "the sum along claims's timeline over tolerance"
    )
    assert found["N9"].decides


def test_a_book_total_over_only_on_its_sum_is_n9_alone() -> None:
    expected = [1_000.0] + [0.0] * 300
    report = _report(
        _totals_only(expected, [1_000.0] + [0.04] * 300), totals_policies=3
    )

    found = _codes(report)
    assert report.answer == "no"
    assert "N8" not in found
    assert (found["N9"].count, found["N9"].where) == (1, "claims, book total")


def test_an_aggregate_whose_sum_leans_over_is_n10() -> None:
    # The aggregate's sum along its timeline was checked and never
    # reported. Every value of it is within, its sum is 1.2% over.
    summed = pl.DataFrame(
        {
            "policy": ["all compared policies"] * 301,
            "variable": ["reserve"] * 301,
            "period": list(range(301)),
            "expected": [1_000.0] + [0.0] * 300,
            "model": [1_000.0] + [0.04] * 300,
        }
    )
    totals = replace(
        _totals([100.0, 200.0, 300.0]),
        aggregate=compare(summed, {}, zero_lines_to_rounding=False),
    )

    report = _report(totals)

    found = _codes(report)
    assert report.answer == "no"
    assert "N3" not in found
    assert (found["N10"].count, found["N10"].decides) == (1, True)
    assert report.first_line().startswith("NO  the sum along reserve's timeline")


def test_the_breadth_line_names_what_a_total_cannot_see() -> None:
    report = _report(_totals_only([100.0, 200.0], [100.0, 200.0]), totals_policies=3)

    assert "a book total shows an error only above 1% of the book's figure" in (
        report.text()
    )


def test_the_positions_the_source_left_empty_are_said() -> None:
    report = _report(_totals([100.0, 200.0, 300.0]), not_stated=40)

    assert "the source states no value at 40 positions" in report.text()
    assert report.document()["themes"]["numbers"]["not_stated"] == 40


def test_no_gap_and_no_total_add_no_phrase_or_key() -> None:
    report = _report(_totals([100.0, 200.0, 300.0]))

    assert "not_stated" not in report.document()["themes"]["numbers"]
    assert "states no value" not in report.text()
    assert "book total shows" not in report.text()


def test_a_book_total_missing_for_a_policy_the_output_lacks_names_it() -> None:
    totals = replace(
        _totals_only([100.0, 200.0], [None, None]),
        not_given=("102",),
        not_given_count=1,
    )

    report = _report(totals, totals_policies=3)

    assert "'102'" in _codes(report)["N4"].message


def test_a_sum_over_beside_its_values_over_does_not_say_none_are() -> None:
    report = _report(
        _totals_only([100.0, 200.0, 300.0], [102.0, 204.0, 306.0]), totals_policies=3
    )

    assert "no single value" not in _codes(report)["N9"].message


def test_a_sum_over_alone_says_no_value_of_it_is() -> None:
    expected = [1_000.0] + [0.0] * 300
    report = _report(
        _totals_only(expected, [1_000.0] + [0.04] * 300), totals_policies=3
    )

    assert "though no single value of it does" in _codes(report)["N9"].message


def test_n3_says_what_it_counts() -> None:
    summed = pl.DataFrame(
        {
            "policy": ["all compared policies"] * 6,
            "variable": ["claims"] * 3 + ["lapses"] * 3,
            "period": [0, 1, 2] * 2,
            "expected": [100.0] * 6,
            "model": [110.0] * 6,
        }
    )
    totals = replace(
        _totals([100.0, 200.0, 300.0]),
        aggregate=compare(summed, {}, zero_lines_to_rounding=False),
    )

    n3 = _codes(_report(totals))["N3"]

    assert n3.count == 6
    assert n3.message.startswith(
        "6 values of the compared policies' total over tolerance"
    )
    assert "book's total" not in n3.message


def test_a_value_failed_on_a_zero_line_leads_the_largest() -> None:
    joined = pl.DataFrame(
        {
            "policy": ["1"] * 3 + ["2"] * 3,
            "variable": ["reserve"] * 6,
            "period": [0, 1, 2] * 2,
            "expected": [100.0, 200.0, 300.0, 0.0, 0.0, 0.0],
            "model": [100.0, 200.0, 302.5, 3.0, 0.0, 0.0],
        }
    )
    compared = compare(joined, {"reserve": 300.0})
    totals = replace(
        _totals([100.0, 200.0, 300.0]),
        match=compared.match,
        within=compared.within,
        over=compared.over,
        non_matches=compared.non_matches.sort("share", descending=True),
    )

    report = _report(totals)

    assert "policy 2" in report.largest[0]
    assert "beyond rounding" in _codes(report)["N1"].message
