# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A stream paid 1 on a move counts lives; a reserve of every stream refuses it.

A model counts the lives making a move -- new claims, deaths from claim -- with
``g.pays(1.0, on=(src, dst))`` read back by ``g.cashflow``. ``g.reserve`` and
``g.held_reserve`` value every declared stream when ``payments=`` is not given,
so in 1.0.0 that count entered the reserve as money, with no warning. Both
doors now refuse it and say how to name the money streams. Naming the streams
in ``payments=`` is the modeller saying which are money, and is never refused.
"""

from __future__ import annotations

import datetime

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.errors.validation import ValidationError
from gaspatchio.multistate import StateGraph


def _frame() -> ActuarialFrame:
    book = pl.DataFrame(
        {
            "policy_id": [1, 2],
            "inception": [0.125, 0.05],
            "benefit": [100.0, 50.0],
            "ones": [1.0, 1.0],
        }
    )
    return ActuarialFrame(book).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=4, frequency="monthly"
    )


def _product(af: ActuarialFrame) -> StateGraph:
    """Income protection paying a benefit while disabled; no stream on a move yet."""
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", 0.0625)
    g.probability("disabled", "dead", 0.25)
    g.pays(af.benefit, while_in="disabled", timing="end_of_period", name="benefit")
    return g


DOORS = {
    "reserve": lambda g, af, **kw: g.reserve(af, given="active", discount=0.04, **kw),
    "held_reserve": lambda g, af, **kw: g.held_reserve(
        af, state="disabled", discount=0.04, **kw
    ),
}


def _collected(af: ActuarialFrame, read: object) -> list[object]:
    af.value = read
    return af.collect()["value"].to_list()


@pytest.mark.parametrize("door", sorted(DOORS))
@pytest.mark.parametrize("amount", [1, 1.0], ids=["int", "float"])
def test_a_reserve_of_every_stream_refuses_a_count_of_moves(
    door: str, amount: float
) -> None:
    af = _frame()
    g = _product(af)
    g.pays(amount, on=("disabled", "dead"), name="claims_ended")
    with pytest.raises(ValidationError) as refused:
        DOORS[door](g, af)
    message = str(refused.value)
    assert (
        f"g.{door}() was given no payments=, so it would value every stream the "
        "product declares, and stream 'claims_ended' (g.pays(1.0, on=('disabled', "
        "'dead'))) is paid 1 on a move: it reads as a count of the lives making that "
        "move, not as money, and valued as money it makes the reserve wrong. List the "
        "money streams in payments=, such as payments=['benefit'], or give the stream "
        "its amount where g.pays() or g.collects() declares it."
    ) in message


def test_two_counts_are_named_together() -> None:
    af = _frame()
    g = _product(af)
    g.pays(1.0, on=("disabled", "dead"), name="claims_ended")
    g.collects(1.0, on=("active", "disabled"), name="new_claims")
    with pytest.raises(ValidationError) as refused:
        g.reserve(af, given="active", discount=0.04)
    message = str(refused.value)
    assert (
        "and streams 'claims_ended' (g.pays(1.0, on=('disabled', 'dead'))), "
        "'new_claims' (g.collects(1.0, on=('active', 'disabled'))) are paid 1 on a "
        "move: they read as a count of the lives making that move, not as money, and "
        "valued as money they make the reserve wrong."
    ) in message
    assert "or give each stream its amount" in message


@pytest.mark.parametrize("door", sorted(DOORS))
def test_naming_the_streams_values_them_even_the_count(door: str) -> None:
    """``payments=`` is the modeller saying which streams to value: never refused."""
    af = _frame()
    g = _product(af)
    g.pays(1.0, on=("disabled", "dead"), name="claims_ended")
    money_only = _collected(af, DOORS[door](g, af, payments=["benefit"]))
    with_count = _collected(
        af, DOORS[door](g, af, payments=["benefit", "claims_ended"])
    )
    assert money_only != with_count


@pytest.mark.parametrize("door", sorted(DOORS))
def test_a_unit_amount_paid_while_in_a_state_is_not_a_count(door: str) -> None:
    af = _frame()
    g = _product(af)
    g.pays(1.0, while_in="disabled", timing="end_of_period", name="unit_benefit")
    assert len(_collected(af, DOORS[door](g, af))) == 2


@pytest.mark.parametrize("door", sorted(DOORS))
def test_an_amount_other_than_one_on_a_move_is_money(door: str) -> None:
    af = _frame()
    g = _product(af)
    g.pays(2500.0, on=("active", "dead"), name="death_benefit")
    assert len(_collected(af, DOORS[door](g, af))) == 2


@pytest.mark.parametrize("door", sorted(DOORS))
def test_a_column_of_ones_on_a_move_is_not_seen(door: str) -> None:
    # The guard sees only a literal amount. A column holding 1.0 for every
    # policy is a count all the same, but nothing at declaration says so; it
    # is valued as money, as it was in 1.0.0. Naming the money streams in
    # payments= is the way to be sure.
    af = _frame()
    g = _product(af)
    g.pays(af.ones, on=("disabled", "dead"), name="claims_ended")
    assert len(_collected(af, DOORS[door](g, af))) == 2


def test_the_cash_of_a_count_is_still_read() -> None:
    """``g.cashflow`` names its one stream, so a count is read as it always was."""
    af = _frame()
    g = _product(af)
    g.pays(1.0, on=("disabled", "dead"), name="claims_ended")
    cash = _collected(af, g.cashflow(af, "claims_ended"))
    # The lives on claim at each start, [0, 0.125, 0.1953125, ...], times 0.25.
    assert cash[0][:3] == pytest.approx([0.0, 0.03125, 0.048828125])
    assert cash[0][-1] == 0.0
