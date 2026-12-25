# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A value an operation refuses is refused in the case a policy did not choose.

Polars 2 calculates a branch only for the rows that choose it, so without the
lowering's own hold a refusal in an unchosen branch passes in silence.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when

if TYPE_CHECKING:
    from collections.abc import Callable

Engine = Literal["in-memory", "streaming"]
ENGINES: tuple[Engine, ...] = ("in-memory", "streaming")

BOOK = pl.DataFrame(
    {
        "policy_id": [1, 2, 3],
        "chosen": [1, 1, 1],
        "x": [1.0, 2.5, 3.0],
        "mark": [1.0, 0.5, 0.0],
        "whole": [1, 2, 3],
        "smoker": [True, False, False],
        "polno": [2**63, 5, 6],
        "term": [1, 7, 0],
        "cashflow": [[10.0, 11.0, 12.0], [20.0, 21.0], [30.0]],
    },
    schema_overrides={"polno": pl.UInt64},
)


def _in_then(af: ActuarialFrame) -> None:
    af.r = when(af.chosen == 0).then(af.x.to_integer()).otherwise(0)


def _in_otherwise(af: ActuarialFrame) -> None:
    af.r = when(af.chosen == 1).then(0).otherwise(af.x.to_integer())


def _under_a_literal_condition(af: ActuarialFrame) -> None:
    af.r = when(pl.lit(False)).then(af.x.to_integer()).otherwise(0)  # noqa: FBT003


def _in_the_condition(af: ActuarialFrame) -> None:
    af.r = when(af.x.to_integer() == 1).then(1.0).otherwise(2.0)


def _beside_a_list(af: ActuarialFrame) -> None:
    af.r = when(af.chosen == 1).then(af.cashflow).otherwise(af.x.to_integer())


def _inside_arithmetic(af: ActuarialFrame) -> None:
    af.r = when(af.chosen == 0).then(af.x.to_integer() * 2 + 1).otherwise(0)


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize(
    "write",
    [
        _in_then,
        _in_otherwise,
        _under_a_literal_condition,
        _in_the_condition,
        _beside_a_list,
        _inside_arithmetic,
    ],
)
def test_a_conversion_nobody_chose_is_refused(
    write: Callable[[ActuarialFrame], None], engine: Engine
) -> None:
    """A fraction read as a whole number is refused wherever the case puts it."""
    af = ActuarialFrame(BOOK)
    write(af)
    with pytest.raises(pl.exceptions.InvalidOperationError, match="whole number"):
        af.collect(engine=engine)


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("place", range(5))
def test_every_case_of_a_chain_is_calculated(place: int, engine: Engine) -> None:
    """The refusal is reached at any depth of a chain no policy goes down."""
    af = ActuarialFrame(BOOK)

    def case(at: int) -> object:
        return af.x.to_integer() if at == place else af.x * 2.0

    chain = when(af.chosen == 0).then(case(0))
    for at in range(1, 4):
        chain = chain.when(af.chosen == at + 5).then(case(at))
    af.r = chain.otherwise(case(4))
    with pytest.raises(pl.exceptions.InvalidOperationError, match="whole number"):
        af.collect(engine=engine)


@pytest.mark.parametrize("engine", ENGINES)
def test_a_wide_integer_nobody_chose_is_refused(engine: Engine) -> None:
    """The policy whose number is too wide chose the other branch."""
    af = ActuarialFrame(BOOK)
    af.r = when(af.smoker).then(af.whole).otherwise(af.polno)
    with pytest.raises(pl.exceptions.InvalidOperationError, match="signed 64-bit"):
        af.collect(engine=engine)


@pytest.mark.parametrize("engine", ENGINES)
def test_a_read_past_the_end_is_refused_under_its_guard(engine: Engine) -> None:
    """Guarding ``list.get`` by the length does not make the read valid."""
    af = ActuarialFrame(BOOK)
    af.horizon = af.cashflow.polars_native().list.len()
    af.r = (
        when(af.term < af.horizon).then(af.cashflow.list.get(af.term)).otherwise(None)
    )
    with pytest.raises(pl.exceptions.ComputeError, match=r"list\.get"):
        af.collect(engine=engine)


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("same", [True, False])
def test_a_number_that_is_no_flag_is_refused(engine: Engine, same: bool) -> None:  # noqa: FBT001
    """The condition is checked even where both branches are the same column."""
    af = ActuarialFrame(BOOK)
    af.r = when(af.mark).then(af.x).otherwise(af.x if same else af.whole)
    with pytest.raises(pl.exceptions.InvalidOperationError, match="as a condition"):
        af.collect(engine=engine)


@pytest.mark.parametrize("engine", ENGINES)
def test_a_held_chain_answers_as_the_cases_say(engine: Engine) -> None:
    """Values that convert go down the chain to the case each policy chose."""
    af = ActuarialFrame(BOOK.with_columns(x=pl.Series([1.0, 2.0, 3.0])))
    af.r = (
        when(af.policy_id == 1)
        .then(af.x.to_integer() * 10)
        .when(af.policy_id == 2)
        .then(af.x.to_integer() * 100)
        .otherwise(af.x.to_integer())
    )
    assert af.collect(engine=engine).sort("policy_id")["r"].to_list() == [10, 200, 3]


def test_a_chain_is_held_once() -> None:
    """One struct holds the whole chain: a struct per case made long chains slow."""
    af = ActuarialFrame(BOOK)
    chain = when(af.chosen == 0).then(af.x.to_integer())
    for at in range(1, 20):
        chain = chain.when(af.chosen == at).then(af.x.to_integer() + at)
    af.r = chain.otherwise(0)
    plan = af._df.explain(optimized=False)  # noqa: SLF001
    assert plan.count("with_fields") == 1


def test_a_case_with_nothing_to_refuse_is_written_as_it_stands() -> None:
    """Columns, literals and arithmetic pay nothing for the hold."""
    af = ActuarialFrame(BOOK)
    af.r = when(af.chosen == 0).then(af.x * 2.0).otherwise(af.x + 1.0)
    assert "with_fields" not in af._df.explain(optimized=False)  # noqa: SLF001
