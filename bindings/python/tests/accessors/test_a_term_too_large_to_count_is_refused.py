# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A horizon too large to count is refused at projection.set() (GitHub #212).

Since #189 the refusal of a policy with no horizon said it covered a term "too
large to count", but a very large term never reached it. A term in months
past what a calendar can date panicked inside Polars ("Expected valid
datetime"); a term in years multiplied by twelve in a 64-bit integer wrapped,
and the policy projected silently for the wrapped term: 2**62 years laid one
boundary, as a term of zero would, and 2**62 + 1 years projected twelve
months.

A horizon is now too large to count when it runs past the year 262,141, the
last a projection can lay a boundary in at every cadence up to annual. It is
compared in the horizon's own unit, before any multiplication, and counted
with the null terms in the #189 words. Large terms short of it still run:
from 2024-02-29 the bound is 3,121,414 months, or 260,117 years.
"""

from __future__ import annotations

import datetime as dt

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.schedule import Schedule

_START = dt.date(2024, 2, 29)
_MONTHS = 3_121_414  # (262_141 - 2024) * 12 + (12 - 2)
_YEARS = _MONTHS // 12
_TOO_LARGE = "with no term, or one too large to count"
_WHERE = "runs past the year 262,141, the last a projection can date"


def _terms(values: list[int | None], *, other: str = "n") -> ActuarialFrame:
    return ActuarialFrame(
        pl.DataFrame(
            {
                "pid": list(range(1, len(values) + 1)),
                other: pl.Series(values, dtype=pl.Int64),
            }
        )
    )


def _set(af: ActuarialFrame, until: str, frequency: str = "annual") -> ActuarialFrame:
    return af.projection.set(
        valuation_date=_START, until=until, until_value="n", frequency=frequency
    )


@pytest.mark.parametrize(
    ("until", "term"),
    [
        ("term_years", 2**62),  # wrapped to 0 months: one boundary, no period
        ("term_years", 2**62 + 1),  # wrapped to 12 months
        ("term_years", 10**7),  # panicked
        ("term_years", _YEARS + 1),
        ("term_months", 10**9),  # panicked
        ("term_months", 2**62),
        ("term_months", _MONTHS + 1),
    ],
)
def test_a_term_past_the_last_datable_year_is_refused(until: str, term: int) -> None:
    with pytest.raises(ValueError, match=_TOO_LARGE) as refused:
        _set(_terms([term]), until)
    message = str(refused.value)
    assert "1 of the frame's 1 policies" in message
    assert _WHERE in message
    unit = "months" if until == "term_months" else "years"
    limit = _MONTHS if unit == "months" else _YEARS
    assert f"from 2024-02-29 that is {limit:,} {unit}" in message


def test_one_such_policy_in_a_book_is_counted_with_the_null_ones() -> None:
    with pytest.raises(ValueError, match=_TOO_LARGE) as refused:
        _set(_terms([5, 2**62 + 1, None, 10]), "term_years")
    message = str(refused.value)
    assert "2 of the frame's 4 policies" in message
    assert "2 with no term, or one too large to count" in message
    assert "(the first at row 1)" in message


@pytest.mark.parametrize(
    ("until", "term", "frequency"),
    [
        ("term_months", 1_000_000, "annual"),
        ("term_years", 100_000, "annual"),
        ("term_years", _YEARS, "annual"),
        ("term_months", _MONTHS, "annual"),
        ("term_months", _MONTHS, "quarterly"),
        ("term_months", _MONTHS, "monthly"),
    ],
)
def test_a_term_up_to_the_bound_still_projects(
    until: str, term: int, frequency: str
) -> None:
    af = _set(_terms([term]), until, frequency)
    af.d = af.projection.period_dates()
    out = af.collect().select(pl.col("d").list.len())
    months = term if until == "term_months" else term * 12
    per = {"annual": 12, "quarterly": 3, "monthly": 1}[frequency]
    assert out["d"][0] == months // per + 1


def test_a_whole_number_term_for_every_policy_is_refused_before_the_grid() -> None:
    with pytest.raises(ValueError, match="too large to count") as refused:
        _terms([1, 2]).projection.set(
            valuation_date=_START,
            until="term_years",
            until_value=2**62,
            frequency="annual",
        )
    assert "gives every policy a term of 4611686018427387904 years" in str(
        refused.value
    )


def test_an_age_too_far_to_count_is_refused_under_maximum_age() -> None:
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "pid": [1, 2],
                "issue_age": [40, 50],
                "age_to": pl.Series([100, 2**62], dtype=pl.Int64),
            }
        )
    )
    with pytest.raises(
        ValueError, match="with no issue age or no age to run to, or one too large"
    ) as refused:
        af.projection.set(
            valuation_date=_START,
            until="maximum_age",
            until_value="age_to",
            frequency="annual",
        )
    assert _WHERE in str(refused.value)


def test_a_per_policy_schedule_handed_over_is_refused_the_same_way() -> None:
    schedule = Schedule.from_per_policy_grid(
        start_date=_START,
        frequency="1Y",
        until_kind="term_years",
        until_value_column="n",
    )
    with pytest.raises(ValueError, match="one too large to count") as refused:
        _terms([3, 2**62]).projection.set(schedule=schedule)
    assert f"that is {_YEARS:,} years" in str(refused.value)
