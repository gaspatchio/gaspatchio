# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Two reads of one product share a fold only where it holds the other's answer.

A frame folds a valuation once and every read of it after shares the fold.
A read starting each policy where its own status says folds each listed start
apart, each fold valuing only the policies starting there. Two ways that went
wrong, silently:

- A column-form reserve also filed its lives and cash under the name of the
  literal read with the same seeds, so a later literal read was answered from
  a fold that valued only some of the policies: the rest read empty lists.
- A start column written again after a read went unseen, so the same read
  after it was answered from folds laid on the old starts.

Each read now answers as it does alone, in either order, and a start column
written again between two reads is refused as a seed written again is.
"""

from __future__ import annotations

import datetime

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.multistate import StateGraph

_BOOK = pl.DataFrame(
    {
        "policy_id": [f"P{k}" for k in range(6)],
        "start": ["healthy", "sick", "dead", "healthy", "sick", "healthy"],
        "months": [2, 3, 1, 0, 14, 5],
        "benefit": [500.0, 800.0, 100.0, 300.0, 950.0, 200.0],
        "i": [0.010 + 0.001 * k for k in range(6)],
        "q": [0.002 + 0.0003 * k for k in range(6)],
        "r": [0.050 - 0.002 * k for k in range(6)],
        "m": [0.004 + 0.0005 * k for k in range(6)],
        "prem": [10.0 + k for k in range(6)],
    }
)
_STARTS = ["healthy", "sick", "dead"]


def _frame(book: pl.DataFrame = _BOOK) -> tuple[ActuarialFrame, StateGraph]:
    af = ActuarialFrame(book).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=24, frequency="monthly"
    )
    g = StateGraph("di", states=["healthy", "sick", "dead"])
    g.clock("sick")
    t = g.time_in("sick")
    b = g.at_entry("sick", af.prem * 50.0, name="benefit_at_claim")
    g.probability("healthy", "sick", af.i)
    g.probability("healthy", "dead", af.q)
    g.probability("sick", "healthy", af.r * (1.0 + 0.01 * t))
    g.probability("sick", "dead", af.m)
    g.pays(
        af.prem,
        while_in="sick",
        timing="end_of_period",
        name="claim",
        pattern=b * 0.002,
    )
    g.collects(
        af.prem, while_in="healthy", timing="beginning_of_period", name="premium"
    )
    return af, g


def _seeds(af: ActuarialFrame) -> dict[str, object]:
    return {"time_in": af.months, "entry": {"benefit_at_claim": af.benefit}}


def _column_reserve(af: ActuarialFrame, g: StateGraph) -> object:
    return g.reserve(
        af,
        given=af["start"],
        starts=_STARTS,
        discount=0.03,
        payments=["claim"],
        **_seeds(af),
    )


def _literal_reserve(af: ActuarialFrame, g: StateGraph) -> object:
    return g.reserve(af, given="sick", discount=0.03, payments=["claim"], **_seeds(af))


def _literal_lives(af: ActuarialFrame, g: StateGraph) -> object:
    return g.occupancy(af, state="sick", given="sick", **_seeds(af))


def _literal_cash(af: ActuarialFrame, g: StateGraph) -> object:
    return g.cashflow(af, "claim", given="sick", **_seeds(af))


def _column_lives(af: ActuarialFrame, g: StateGraph) -> object:
    return g.occupancy(
        af, state="sick", given=af["start"], starts=_STARTS, **_seeds(af)
    )


def _column_cash(af: ActuarialFrame, g: StateGraph) -> object:
    return g.cashflow(af, "claim", given=af["start"], starts=_STARTS, **_seeds(af))


def _alone(read: object) -> list[object]:
    af, g = _frame()
    af.read = read(af, g)  # type: ignore[operator]
    return af.collect()["read"].to_list()


@pytest.mark.parametrize("read", [_literal_lives, _literal_cash], ids=["lives", "cash"])
@pytest.mark.parametrize("order", ["reserve-first", "read-first"])
def test_a_literal_read_beside_a_column_form_reserve_answers_as_it_does_alone(
    read: object, order: str
) -> None:
    af, g = _frame()
    if order == "reserve-first":
        af.reserve = _column_reserve(af, g)
        af.read = read(af, g)  # type: ignore[operator]
    else:
        af.read = read(af, g)  # type: ignore[operator]
        af.reserve = _column_reserve(af, g)

    assert af.collect()["read"].to_list() == _alone(read)


@pytest.mark.parametrize("read", [_column_lives, _column_cash], ids=["lives", "cash"])
@pytest.mark.parametrize("order", ["reserve-first", "read-first"])
def test_a_column_form_read_beside_a_literal_reserve_answers_as_it_does_alone(
    read: object, order: str
) -> None:
    af, g = _frame()
    if order == "reserve-first":
        af.reserve = _literal_reserve(af, g)
        af.read = read(af, g)  # type: ignore[operator]
    else:
        af.read = read(af, g)  # type: ignore[operator]
        af.reserve = _literal_reserve(af, g)

    assert af.collect()["read"].to_list() == _alone(read)


def test_a_start_column_written_again_between_two_reads_is_refused() -> None:
    """A second read over new starts would be answered from folds laid on the old."""
    af, g = _frame()
    af.first = _column_lives(af, g)
    af.start = when(af.start == "healthy").then("sick").otherwise(af.start)

    with pytest.raises(ValueError, match=r"input 'start' was written again"):
        af.second = _column_lives(af, g)
