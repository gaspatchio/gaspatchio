# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A per-period discount in a state graph's rate is refused where a life reaches it.

``finance.discount`` and ``finance.present_value`` value one amount for each
policy (section 11.1.29). A rate or payment pattern on a state graph's cells
reads every operand at one cell, so an operand held per period is outside the
form every engine reads there: it is refused by the rate's name, at the line
assigning the graph's answer, with the move. Scalar operands answer. A rate
of a state nothing enters is lowered and never run, so it is not refused: the
model answers.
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
BOOK = pl.DataFrame({"policy_id": [11, 12], "term_months": [4, 4], "r": [0.25, 0.25]})

# The rate out of the discounted state, given the frame and the operand to
# discount: through the column accessor and through the frame accessor.
_DISCOUNTED: dict[str, Callable[[Any, Any], Any]] = {
    "finance.discount": lambda af, value: value.finance.discount(af.r, 1),
    "finance.present_value": lambda af, value: af.finance.present_value(
        value, af.r, af.one_period
    ),
}


def _book() -> ActuarialFrame:
    af = ActuarialFrame(BOOK)
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    # 0.1 in every period, held per period; and the same 0.1 per policy.
    af.per_period = af.month * 0.0 + 0.1
    af.per_policy = af.r * 0.4
    af.one_period = af.r * 0.0 + 1.0
    return af


def _model(
    op: str, *, entered: bool, per_period: bool = True, clocked: bool = True
) -> ActuarialFrame:
    """Return a frame whose discounted rate sits on a state entered or not."""
    af = _book()
    g = StateGraph("discounted", states=["healthy", "sick", "cut_off", "gone"])
    discounted = "sick" if entered else "cut_off"
    if clocked:
        g.clock(discounted)
    value = af.per_period if per_period else af.per_policy
    g.probability("healthy", "sick", 0.2)
    g.probability(discounted, "gone", _DISCOUNTED[op](af, value))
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


@pytest.mark.parametrize("clocked", [True, False], ids=["clocked", "unclocked"])
@pytest.mark.parametrize("op", list(_DISCOUNTED))
def test_a_per_period_discount_is_refused_by_its_rate(
    op: str, *, clocked: bool
) -> None:
    with pytest.raises(ValueError, match="the rate on 'sick' -> 'gone'") as refused:
        _model(op, entered=True, clocked=clocked)
    words = str(refused.value)
    assert f"{op}() values one amount for each policy" in words
    assert "the column 'per_period' holds one value per period" in words
    assert "projection.prospective_value" in words
    if clocked:
        assert "reads every operand at one cell" in words
        assert "Scalar operands are the portable form" in words


@pytest.mark.parametrize("op", list(_DISCOUNTED))
def test_a_per_policy_discount_on_cells_answers(op: str) -> None:
    af = _model(op, entered=True, per_period=False)
    # 0.1 discounted one period at 25%: 0.08 out of sick each period.
    for line in af.collect().sort("policy_id")["z"].to_list():
        assert line == pytest.approx(_on_sick(Fraction(2, 25)), abs=1e-12)


@pytest.mark.parametrize("clocked", [True, False], ids=["clocked", "unclocked"])
@pytest.mark.parametrize("op", list(_DISCOUNTED))
def test_a_per_period_discount_on_a_state_nothing_enters_keeps_answering(
    op: str, *, clocked: bool
) -> None:
    af = _model(op, entered=False, clocked=clocked)
    for line in af.collect().sort("policy_id")["z"].to_list():
        assert line == pytest.approx(_on_sick(Fraction(1, 10)), abs=1e-12)


def test_a_per_period_discount_in_a_payment_pattern_is_refused_by_its_name() -> None:
    af = _book()
    g = StateGraph("discounted", states=["healthy", "sick", "gone"])
    g.clock("sick")
    g.probability("healthy", "sick", 0.2)
    g.probability("sick", "gone", 0.1)
    g.pays(
        af.r,
        while_in="sick",
        timing="end_of_period",
        name="benefit",
        pattern=af.per_period.finance.discount(af.r, 1),
    )
    with pytest.raises(ValueError, match="benefit") as refused:
        af.cash = g.cashflow(af, "benefit")
    words = str(refused.value)
    assert "finance.discount() values one amount for each policy" in words
    assert "reads every operand at one cell" in words


def test_the_move_answers_a_value_per_period_divided_as_a_formula() -> None:
    af = _book()
    g = StateGraph("discounted", states=["healthy", "sick", "gone"])
    g.clock("sick")
    g.probability("healthy", "sick", 0.2)
    g.probability("sick", "gone", af.per_period / (1 + af.r) ** 1)
    af.z = g.occupancy(af, state="sick")
    for line in af.collect().sort("policy_id")["z"].to_list():
        assert line == pytest.approx(_on_sick(Fraction(2, 25)), abs=1e-12)


def test_the_reason_on_cells_is_not_said_of_an_ordinary_line() -> None:
    af = _book()
    with pytest.raises(ValueError, match="holds one value per period") as refused:
        af.pv = af.per_period.finance.discount(af.r, 1)
    assert "one cell" not in str(refused.value)


def test_a_when_over_a_per_period_discount_is_refused_on_cells() -> None:
    af = _book()
    g = StateGraph("discounted", states=["healthy", "sick", "gone"])
    g.clock("sick")
    g.probability("healthy", "sick", 0.2)
    g.probability(
        "sick",
        "gone",
        when(g.time_in("sick") > 0)
        .then(af.per_period.finance.discount(af.r, 1))
        .otherwise(0.0),
    )
    with pytest.raises(ValueError, match="the rate on 'sick' -> 'gone'") as refused:
        af.z = g.occupancy(af, state="sick")
    assert "reads every operand at one cell" in str(refused.value)


def test_a_per_period_discount_in_a_pattern_nothing_reaches_keeps_answering() -> None:
    af = _book()
    g = StateGraph("discounted", states=["healthy", "sick", "cut_off", "gone"])
    g.clock("cut_off")
    g.probability("healthy", "sick", 0.2)
    g.probability("sick", "gone", 0.1)
    g.probability("cut_off", "gone", 0.1)
    g.pays(
        af.r,
        while_in="cut_off",
        timing="end_of_period",
        name="benefit",
        pattern=af.per_period.finance.discount(af.r, 1),
    )
    af.cash = g.cashflow(af, "benefit")
    for line in af.collect()["cash"].to_list():
        assert line == pytest.approx([0.0] * 5, abs=1e-12)
