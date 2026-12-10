# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A StateGraph run-time refusal ends its sentence and says what to write instead.

The fold's own sentence -- a rate outside [0, 1], exits summing above 1 -- is
closed with a full stop before the next line, and each is followed by the
move: a probability is a share of the state's lives in the period, and exits
applied one after another are declared in that order.
"""

from __future__ import annotations

import datetime

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.multistate import StateGraph


def _refused(rate: float, *, forces: bool = False) -> str:
    book = pl.DataFrame(
        {"policy_id": [101, 102], "months": [3, 2], "rate": [0.2, rate]}
    )
    af = ActuarialFrame(book).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=6, frequency="monthly"
    )
    g = StateGraph("probe", states=["sick", "well", "dead"])
    g.clock("sick")
    declare = g.intensity if forces else g.probability
    declare("sick", "well", af.rate + 0.0 * af.month)
    declare("sick", "dead", 0.5 + 0.0 * af.month)
    g.pays(1.0, while_in="sick", timing="end_of_period", name="benefit")
    af.value = g.reserve(af, given="sick", time_in=af.months, discount=0.03)
    with pytest.raises(pl.exceptions.ComputeError) as refused:
        af.collect()
    return str(refused.value)


def test_a_probability_outside_the_unit_interval_says_what_it_is() -> None:
    first, move, held = _refused(1.5).splitlines()
    assert first.endswith("is 1.5, outside [0, 1]."), first
    assert move.startswith(
        "'sick' -> 'well' is a probability, declared with g.probability(): the "
        "share of the lives in 'sick'"
    ), move
    assert held.startswith("The policies it refuses"), held


def test_a_force_outside_the_unit_interval_ends_its_sentence() -> None:
    first, move, _ = _refused(-0.5, forces=True).splitlines()
    assert first.endswith("is -0.5, outside [0, 1]."), first
    assert move.startswith("'sick' -> 'well' is an annual force"), move


def test_exits_above_one_name_the_order_to_declare_them_in() -> None:
    first, move, held = _refused(0.7).splitlines()
    assert first.endswith("sum to at most 1."), first
    assert "g.probabilities_in_order('sick', [...])" in move, move
    assert held.startswith("The policies it refuses"), held


def test_a_term_of_zero_is_said_to_run_for_its_start_alone() -> None:
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1]}))
    with pytest.raises(ValueError, match="cannot be negative") as refused:
        af.projection.set(
            valuation_date=datetime.date(2025, 1, 1),
            until="term_years",
            until_value=-1,
            frequency="annual",
        )
    assert str(refused.value).endswith(
        "a term of zero is accepted, and runs each policy for its start alone: "
        "month 0, and no period after it."
    )
