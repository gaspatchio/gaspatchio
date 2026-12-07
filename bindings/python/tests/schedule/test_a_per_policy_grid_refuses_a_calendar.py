# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A per-policy grid refuses a calendar or business-day convention it will not apply.

``Schedule.from_per_policy_grid`` lays each policy's boundaries unadjusted. In
1.0.0 it accepted a calendar and a convention all the same and dropped them:
monthly from Saturday 31 May 2025 on ``UnitedKingdom()`` under ``FOLLOWING``,
the boundaries stayed 05-31, 06-30, 07-31, 08-31, where a calendar grid rolls
them to 06-02 and 09-01. Year fractions and dated cash flows then fell on
dates the schedule said it would not use. It now refuses either by name.

What it does apply stays accepted: no calendar, ``NullCalendar()`` (every day
a business day, so no convention moves a date) and ``UNADJUSTED``.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.schedule import (
    BusinessDayConvention,
    NullCalendar,
    Schedule,
    UnitedKingdom,
)

_START = date(2025, 5, 31)  # a Saturday


def _grid(**kwargs: Any) -> Schedule:  # noqa: ANN401 -- the calendar keywords under test
    return Schedule.from_per_policy_grid(
        start_date=_START,
        frequency="1M",
        until_kind="term_months",
        until_value_column="term",
        **kwargs,
    )


@pytest.mark.parametrize(
    "convention",
    [
        None,
        *(
            c
            for c in BusinessDayConvention
            if c is not BusinessDayConvention.UNADJUSTED
        ),
    ],
)
def test_a_real_calendar_is_refused_by_name(
    convention: BusinessDayConvention | None,
) -> None:
    with pytest.raises(ValueError, match=r"calendar=UnitedKingdom") as caught:
        _grid(calendar=UnitedKingdom(), convention=convention)
    message = str(caught.value)
    assert "Schedule.from_per_policy_grid" in message
    assert "unadjusted" in message
    assert "Schedule.from_calendar_grid" in message


@pytest.mark.parametrize(
    "convention",
    [c for c in BusinessDayConvention if c is not BusinessDayConvention.UNADJUSTED],
)
def test_a_rolling_convention_is_refused_by_name(
    convention: BusinessDayConvention,
) -> None:
    with pytest.raises(ValueError, match=rf"convention={convention.name}\b"):
        _grid(convention=convention)


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"calendar": NullCalendar()},
        {"convention": BusinessDayConvention.UNADJUSTED},
        {"calendar": NullCalendar(), "convention": BusinessDayConvention.UNADJUSTED},
    ],
    ids=["nothing", "null-calendar", "unadjusted", "both"],
)
def test_what_the_grid_applies_is_accepted(kwargs: dict[str, Any]) -> None:
    schedule = _grid(**kwargs)
    af = ActuarialFrame(
        pl.DataFrame({"pid": [1], "term": pl.Series([3], dtype=pl.Int64)})
    ).projection.set(schedule=schedule)
    af.d = af.projection.period_dates()
    assert af.collect()["d"].to_list()[0] == [
        date(2025, 5, 31),
        date(2025, 6, 30),
        date(2025, 7, 31),
        date(2025, 8, 31),
    ]
