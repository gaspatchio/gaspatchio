# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A policy whose horizon is null or negative is refused at projection.set().

In 1.0.0 a policy with a null or negative term projected zero periods on a
per-policy axis, and so dropped out of every total, or ran the whole shared
grid, a horizon nobody stated (GitHub #189). Both are now refused by name,
whichever grid follows, and so are a null issue age or target age and an issue
age past the target under ``maximum_age``. A term of zero is a horizon: it
lays one boundary and no period.
"""

from __future__ import annotations

import datetime as dt

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.schedule import Schedule

_START = dt.date(2025, 1, 1)
_NONE = "state no horizon it can run"


def _terms(values: list[int | None]) -> ActuarialFrame:
    return ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": list(range(1, len(values) + 1)),
                "term": pl.Series(values, dtype=pl.Int64),
            }
        )
    )


def _ages(issue: list[float | None], target: list[int | None]) -> ActuarialFrame:
    return ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": list(range(1, len(issue) + 1)),
                "issue_age": pl.Series(issue, dtype=pl.Float64),
                "age_to": pl.Series(target, dtype=pl.Int64),
            }
        )
    )


@pytest.mark.parametrize("per_policy", [True, False])
@pytest.mark.parametrize("until", ["term_years", "term_months"])
def test_a_null_and_a_negative_term_are_refused_on_either_grid(
    until: str, *, per_policy: bool
) -> None:
    with pytest.raises(ValueError, match=_NONE) as refused:
        _terms([2, None, -1]).projection.set(
            valuation_date=_START,
            until=until,
            until_value="term",
            frequency="annual",
            per_policy=per_policy,
        )
    said = str(refused.value)
    assert "reads each policy's term from 'term'" in said
    assert "2 of the frame's 3 policies" in said
    assert (
        "1 with no term, or one too large to count; "
        "1 with a negative term (the first at row 1)" in said
    )
    assert "Fill each policy's term" in said


def test_a_negative_term_for_every_policy_is_refused() -> None:
    with pytest.raises(ValueError, match="a term cannot be negative"):
        _terms([2]).projection.set(
            valuation_date=_START,
            until="term_years",
            until_value=-1,
            frequency="annual",
        )


@pytest.mark.parametrize("per_policy", [True, False])
@pytest.mark.parametrize("until_value", [60, "age_to"])
def test_an_age_missing_or_passed_is_refused_under_maximum_age(
    until_value: int | str, *, per_policy: bool
) -> None:
    book = _ages([40.0, None, 70.0], [60, 60, 60])
    with pytest.raises(ValueError, match=_NONE) as refused:
        book.projection.set(
            valuation_date=_START,
            until="maximum_age",
            until_value=until_value,
            frequency="annual",
            per_policy=per_policy,
        )
    said = str(refused.value)
    assert "1 with no issue age or no age to run to" in said
    assert "1 whose issue age is past the age it runs to" in said


def test_a_null_target_age_is_refused() -> None:
    with pytest.raises(ValueError, match="1 with no issue age or no age to run to"):
        _ages([40.0, 40.0], [60, None]).projection.set(
            valuation_date=_START,
            until="maximum_age",
            until_value="age_to",
            frequency="annual",
        )


def test_a_term_of_zero_and_a_life_at_its_age_lay_one_boundary() -> None:
    zero = _terms([2, 0]).projection.set(
        valuation_date=_START,
        until="term_years",
        until_value="term",
        frequency="annual",
    )
    assert zero.collect()["num_proj_months"].to_list() == [3, 1]

    # Whole years toward zero: 0.3 of a year past the age is at it.
    at_age = _ages([40.0, 60.0, 60.3], [60, 60, 60]).projection.set(
        valuation_date=_START,
        until="maximum_age",
        until_value=60,
        frequency="annual",
    )
    assert at_age.collect()["num_proj_months"].to_list() == [21, 1, 1]


def test_a_per_policy_schedule_handed_over_is_refused_the_same_way() -> None:
    schedule = Schedule.from_per_policy_grid(
        start_date=_START,
        frequency="1Y",
        until_kind="term_years",
        until_value_column="term",
    )
    with pytest.raises(ValueError, match=_NONE) as refused:
        _terms([2, None]).projection.set(schedule=schedule)
    assert "1 with no term, or one too large to count (the first at row 1)" in str(
        refused.value
    )


def test_a_frame_with_no_rows_still_lays_no_periods() -> None:
    empty = _terms([]).projection.set(
        valuation_date=_START,
        until="term_years",
        until_value="term",
        frequency="annual",
    )
    assert empty.collect().height == 0


def test_a_nan_term_is_refused_as_a_missing_one() -> None:
    # A pandas book marks a missing term as NaN in a column of doubles.
    book = ActuarialFrame(
        pl.DataFrame({"policy_id": [1, 2], "term": [2.0, float("nan")]})
    )
    with pytest.raises(ValueError, match="1 with no term"):
        book.projection.set(
            valuation_date=_START,
            until="term_years",
            until_value="term",
            frequency="annual",
        )


def test_a_nan_issue_age_is_refused_as_a_missing_one() -> None:
    with pytest.raises(ValueError, match="1 with no issue age or no age to run to"):
        _ages([40.0, float("nan")], [60, 60]).projection.set(
            valuation_date=_START,
            until="maximum_age",
            until_value=60,
            frequency="annual",
        )


def test_a_term_too_large_to_count_is_refused() -> None:
    book = ActuarialFrame(pl.DataFrame({"policy_id": [1, 2], "term": [2.0, 1e30]}))
    with pytest.raises(ValueError, match="1 with no term, or one too large to count"):
        book.projection.set(
            valuation_date=_START,
            until="term_years",
            until_value="term",
            frequency="annual",
        )


def test_a_nan_term_in_a_schedule_handed_over_is_refused() -> None:
    schedule = Schedule.from_per_policy_grid(
        start_date=_START,
        frequency="1Y",
        until_kind="term_years",
        until_value_column="term",
    )
    book = ActuarialFrame(
        pl.DataFrame({"policy_id": [1, 2], "term": [2.0, float("nan")]})
    )
    with pytest.raises(ValueError, match=_NONE):
        book.projection.set(schedule=schedule)


def test_a_book_with_a_column_named_like_a_row_index_still_projects() -> None:
    book = ActuarialFrame(
        pl.DataFrame({"policy_id": [1, 2], "term": [2, 3], "_row": [7, 8]})
    )
    laid = book.projection.set(
        valuation_date=_START,
        until="term_years",
        until_value="term",
        frequency="annual",
    )
    assert laid.collect()["num_proj_months"].to_list() == [3, 4]


def test_a_rollforward_outside_set_still_refuses_an_unreadable_term() -> None:
    # Only the refusal reads the horizon leniently; the lowering keeps failing
    # loudly on a term no whole number holds, rather than running it for zero.
    from gaspatchio.frame.lowering.rules.schedule import (
        _per_policy_period_count,
    )

    schedule = Schedule.from_per_policy_grid(
        start_date=_START,
        frequency="1Y",
        until_kind="term_years",
        until_value_column="term",
    )
    book = pl.DataFrame({"term": [2.0, 1e30]})
    with pytest.raises(pl.exceptions.InvalidOperationError):
        book.select(_per_policy_period_count(schedule))
