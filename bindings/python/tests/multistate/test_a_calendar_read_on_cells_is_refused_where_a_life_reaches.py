# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A calendar read in a state graph's rate is refused where a life reaches it.

On a frame, a calendar operation over a date held per period is refused where
the line is written (section 11.1.33). A state graph lowers a rate for every
transition it declares, and the rate of a state nothing enters is lowered and
never run: refusing there would refuse a model that answers. So the rule is
the frame's on the cells of a state a life does reach, by the rate's name and
at the line that assigned the graph's answer, and nothing is refused of a rate
that is never run.
"""

from __future__ import annotations

import datetime as dt
from fractions import Fraction
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.multistate import StateGraph

if TYPE_CHECKING:
    from collections.abc import Callable

VALUATION = dt.date(2025, 1, 1)
BOOK = pl.DataFrame(
    {
        "policy_id": [11, 12],
        "term_months": [4, 4],
        "val": [VALUATION, VALUATION],
        "onset": [dt.date(2024, 1, 15), dt.date(2024, 12, 31)],
    }
)

# Where the rate's date comes from, given the graph, the frame and the dated
# state: a value at entry fixed from a date per period, the per-period column
# itself, and a value at entry under a when.
_HELD_PER_PERIOD: dict[str, Callable[[StateGraph, Any, str], Any]] = {
    "a value at entry": lambda g, af, dated: g.at_entry(dated, af.dates, name="e"),
    "a column": lambda _g, af, _dated: af.dates,
    "a value at entry under a when": lambda g, af, dated: (
        when(af.policy_id > 11)  # the second policy
        .then(g.at_entry(dated, af.dates, name="e"))
        .otherwise(af.val)
    ),
}


def _model(
    date_of: Callable[[StateGraph, Any, str], Any],
    *,
    entered: bool,
    clocked: bool = True,
) -> ActuarialFrame:
    """Return a frame whose dated read sits on a state that is or is not entered."""
    af = ActuarialFrame(BOOK)
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.dates = af.projection.period_dates()
    g = StateGraph("dated", states=["healthy", "sick", "cut_off", "gone"])
    dated = "sick" if entered else "cut_off"
    if clocked:
        g.clock(dated)
    date = date_of(g, af, dated)
    g.probability("healthy", "sick", 0.2)
    g.probability(
        dated,
        "gone",
        when(date.date.months_between(af.val) > 1).then(0.4).otherwise(0.1),
    )
    if not entered:
        g.probability("sick", "gone", 0.1)
    af.z = g.occupancy(af, state="sick")
    return af


def _on_sick(leaving: Fraction) -> list[float]:
    """Return the lives on sick, entered at 0.2 a period and left at ``leaving``."""
    healthy, sick = Fraction(1), Fraction(0)
    lives = [sick]
    for _ in range(4):
        healthy, sick = (
            healthy * Fraction(4, 5),
            sick * (1 - leaving) + healthy * Fraction(1, 5),
        )
        lives.append(sick)
    return [float(one) for one in lives]


@pytest.mark.parametrize("held", list(_HELD_PER_PERIOD))
def test_a_dated_read_on_a_state_nothing_enters_keeps_answering(held: str) -> None:
    af = _model(_HELD_PER_PERIOD[held], entered=False)
    for line in af.collect().sort("policy_id")["z"].to_list():
        assert line == pytest.approx(_on_sick(Fraction(1, 10)), abs=1e-12)


def test_a_dated_read_on_an_unclocked_state_nothing_enters_keeps_answering() -> None:
    af = _model(_HELD_PER_PERIOD["a column"], entered=False, clocked=False)
    for line in af.collect().sort("policy_id")["z"].to_list():
        assert line == pytest.approx(_on_sick(Fraction(1, 10)), abs=1e-12)


@pytest.mark.parametrize(
    ("held", "named"),
    [
        ("a value at entry", "the value at entry 'e'"),
        ("a column", "the column 'dates'"),
        ("a value at entry under a when", "an expression"),
    ],
)
def test_a_date_per_period_read_as_one_date_is_refused_by_its_rate(
    held: str, named: str
) -> None:
    with pytest.raises(ValueError, match="the rate on 'sick' -> 'gone'") as refused:
        _model(_HELD_PER_PERIOD[held], entered=True)
    words = str(refused.value)
    assert "date.months_between() counts the months" in words
    assert f"{named} holds one value per period" in words
    assert "Count between per-policy dates" in words
    # The move for a value at entry is said only where one is the operand.
    fix = "is fixed from a value held per period: fix it from a column holding one"
    assert ("The value at entry 'e' " + fix in words) == ("at entry" in held)


def test_a_date_per_period_on_an_unclocked_state_is_refused_by_its_rate() -> None:
    with pytest.raises(ValueError, match="the rate on 'sick' -> 'gone'") as refused:
        _model(_HELD_PER_PERIOD["a column"], entered=True, clocked=False)
    assert "the column 'dates' holds one value per period" in str(refused.value)


def test_the_move_answers_a_date_at_entry_fixed_from_one_date_per_policy() -> None:
    af = _model(
        lambda g, af, dated: g.at_entry(dated, af.onset, name="e"), entered=True
    )
    first, second = af.collect().sort("policy_id")["z"].to_list()
    # The first onset is eleven months before the valuation, the second none.
    assert first == pytest.approx(_on_sick(Fraction(2, 5)), abs=1e-12)
    assert second == pytest.approx(_on_sick(Fraction(1, 10)), abs=1e-12)
