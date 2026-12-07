# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A calendar grid rolls each boundary on its own (GitHub #196).

The unadjusted grid is built first, from the start date and the cadence with
the anchor applied, and the business-day convention then rolls each date
independently. Stepping from the previously *rolled* date drifted: under
FOLLOWING a month end rolled into the next month (30 Nov -> 1 Dec) was
re-anchored to that month's end, and a month end was skipped.
"""

from __future__ import annotations

from datetime import date

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.schedule import BusinessDayConvention, Schedule, UnitedKingdom


def _grid_dates(
    start: date,
    n_periods: int,
    convention: BusinessDayConvention,
    anchor: str = "month_end",
) -> list[date]:
    """Boundary dates the frame accessor gives for a monthly UK grid."""
    schedule = Schedule.from_calendar_grid(
        start_date=start,
        n_periods=n_periods,
        frequency="1M",
        anchor=anchor,  # type: ignore[arg-type]
        calendar=UnitedKingdom(),
        convention=convention,
    )
    af = ActuarialFrame(pl.DataFrame({"policy_id": ["X"]}))
    af = af.projection.set(schedule=schedule)
    af.d = af.projection.period_dates()
    return af.collect()["d"].to_list()[0]


def test_issue_196_following_keeps_every_month_end() -> None:
    """The issue's repro: 1.0.0 skipped 30 Jun, 30 Sep and 31 Dec."""
    assert _grid_dates(date(2025, 4, 30), 8, BusinessDayConvention.FOLLOWING) == [
        date(2025, 4, 30),
        date(2025, 6, 2),  # 31 May is a Saturday
        date(2025, 6, 30),
        date(2025, 7, 31),
        date(2025, 9, 1),  # 31 Aug is a Sunday
        date(2025, 9, 30),
        date(2025, 10, 31),
        date(2025, 12, 1),  # 30 Nov is a Sunday
        date(2025, 12, 31),
    ]


def test_following_rolls_a_sunday_31_august_and_30_november_alone() -> None:
    """Rolling 31 Aug to 1 Sep and 30 Nov to 1 Dec leaves the next month end."""
    assert date(2025, 8, 31).weekday() == 6  # Sunday
    assert date(2025, 11, 30).weekday() == 6  # Sunday
    assert _grid_dates(date(2025, 7, 31), 5, BusinessDayConvention.FOLLOWING) == [
        date(2025, 7, 31),
        date(2025, 9, 1),
        date(2025, 9, 30),
        date(2025, 10, 31),
        date(2025, 12, 1),
        date(2025, 12, 31),
    ]


@pytest.mark.parametrize(
    "convention",
    [BusinessDayConvention.MODIFIED_FOLLOWING, BusinessDayConvention.PRECEDING],
)
def test_month_end_grid_under_the_backward_conventions_is_unchanged(
    convention: BusinessDayConvention,
) -> None:
    """MODIFIED_FOLLOWING and PRECEDING give what they gave before the fix."""
    assert _grid_dates(date(2025, 4, 30), 8, convention) == [
        date(2025, 4, 30),
        date(2025, 5, 30),
        date(2025, 6, 30),
        date(2025, 7, 31),
        date(2025, 8, 29),
        date(2025, 9, 30),
        date(2025, 10, 31),
        date(2025, 11, 28),
        date(2025, 12, 31),
    ]


def test_unadjusted_month_end_grid_is_unchanged() -> None:
    """With no adjustment the grid is the unadjusted grid itself."""
    assert _grid_dates(date(2025, 4, 30), 8, BusinessDayConvention.UNADJUSTED) == [
        date(2025, 4, 30),
        date(2025, 5, 31),
        date(2025, 6, 30),
        date(2025, 7, 31),
        date(2025, 8, 31),
        date(2025, 9, 30),
        date(2025, 10, 31),
        date(2025, 11, 30),
        date(2025, 12, 31),
    ]


@pytest.mark.parametrize(
    "convention",
    [
        BusinessDayConvention.FOLLOWING,
        BusinessDayConvention.MODIFIED_FOLLOWING,
    ],
)
def test_month_start_grid_returns_to_the_first(
    convention: BusinessDayConvention,
) -> None:
    """A rolled 1 Jun (Saturday) does not carry the 3rd into July.

    Before the fix the month-start grid stepped from 3 Jun to 3 Jul, then
    5 Aug: the same drift, under every convention that moves a date.
    """
    assert _grid_dates(date(2024, 5, 1), 3, convention, anchor="month_start") == [
        date(2024, 5, 1),
        date(2024, 6, 3),
        date(2024, 7, 1),
        date(2024, 8, 1),
    ]


def test_each_boundary_is_its_unadjusted_date_rolled() -> None:
    """Every boundary equals the convention applied to the UNADJUSTED boundary."""
    calendar = UnitedKingdom()
    for anchor in ("month_end", "exact_date", "month_start"):
        for start in (date(2024, 1, 31), date(2024, 3, 16), date(2025, 5, 31)):
            plain = Schedule.from_calendar_grid(
                start_date=start,
                n_periods=24,
                frequency="1M",
                anchor=anchor,  # type: ignore[arg-type]
                calendar=calendar,
                convention=BusinessDayConvention.UNADJUSTED,
            ).period_dates()
            for convention in BusinessDayConvention:
                rolled = Schedule.from_calendar_grid(
                    start_date=start,
                    n_periods=24,
                    frequency="1M",
                    anchor=anchor,  # type: ignore[arg-type]
                    calendar=calendar,
                    convention=convention,
                ).period_dates()
                assert rolled == [convention.adjust(d, calendar) for d in plain]
