# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Runs of different lengths are refused beside a run that is null.

A case that chooses per period is null for a policy where a run it reads is
null. Polars does not calculate the choice where every policy it holds is
null there, so two other runs that disagreed on how many periods they held
were answered with a null, and whether they were depended on how the book
was split.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when

if TYPE_CHECKING:
    from collections.abc import Callable

_RUN = pl.List(pl.Float64)
_REFUSED = r"mismatched inner list lengths|list lengths differed"
_ENGINES: tuple[Literal["in-memory", "streaming"], ...] = ("in-memory", "streaming")

# Each case reads three runs, and answers null where ``absent`` is null.
_CASES: dict[str, Callable[[ActuarialFrame], Any]] = {
    "the then branch is null": lambda af: (
        when(af.one > 0).then(af.absent).otherwise(af.two)
    ),
    "the otherwise branch is null": lambda af: (
        when(af.one > 0).then(af.two).otherwise(af.absent)
    ),
    "the right of the comparison is null": lambda af: (
        when(af.one > af.absent).then(af.two).otherwise(0.0)
    ),
    "a branch is null beside two runs compared": lambda af: (
        when(af.one > af.two).then(af.absent).otherwise(0.0)
    ),
    "a branch is null beside two tests joined": lambda af: (
        when((af.one > 0) & (af.two > 0)).then(af.absent).otherwise(0.0)
    ),
    "a branch is null beside a sum of two runs": lambda af: (
        when(af.one + af.two > 0).then(af.absent).otherwise(0.0)
    ),
    "an operation makes the unequal run": lambda af: (
        when(af.one > 0).then(af.absent).otherwise(af.two.abs())
    ),
    "an operation makes the null run": lambda af: (
        when(af.one > 0).then(af.absent.abs()).otherwise(af.two)
    ),
    "a branch is null in a chain": lambda af: (
        when(af.one > 0).then(af.absent).when(af.two > 0).then(1.0).otherwise(2.0)
    ),
}

# What each case answers for a policy whose three runs are 1, 2 and 3. The rest
# choose the third.
_ANSWERS = {
    "the otherwise branch is null": 2.0,
    "the right of the comparison is null": 0.0,
    "a branch is null beside two runs compared": 0.0,
}


def _book(two: list[float], *, present: int = 0) -> ActuarialFrame:
    """Four policies whose ``absent`` run is null, then ``present`` with every run."""
    return ActuarialFrame(
        pl.DataFrame(
            {
                "one": [[1.0]] * (4 + present),
                "two": [two] * 4 + [[2.0]] * present,
                "absent": [None] * 4 + [[3.0]] * present,
            },
            schema={"one": _RUN, "two": _RUN, "absent": _RUN},
        )
    )


@pytest.mark.parametrize("engine", _ENGINES)
@pytest.mark.parametrize("present", [0, 1])
@pytest.mark.parametrize("case", _CASES.values(), ids=_CASES)
def test_unequal_runs_are_refused_beside_a_null_one(
    case: Callable[[ActuarialFrame], Any],
    present: int,
    engine: Literal["in-memory", "streaming"],
) -> None:
    """The mismatch is refused whether or not another policy has every run."""
    af = _book([1.0, 2.0], present=present)
    af.answer = case(af)

    with pytest.raises(Exception, match=_REFUSED):
        af.collect(engine=engine)


@pytest.mark.parametrize("engine", _ENGINES)
def test_a_part_of_a_run_is_refused_beside_a_null_one(
    engine: Literal["in-memory", "streaming"],
) -> None:
    """A run cut from a column is not the length of the column it was cut from."""
    af = _book([1.0, 2.0])
    af.answer = when(af.two > 0).then(af.absent).otherwise(af.two.list.slice(0, 1))

    with pytest.raises(Exception, match=_REFUSED):
        af.collect(engine=engine)


@pytest.mark.parametrize("engine", _ENGINES)
@pytest.mark.parametrize("name", _CASES)
def test_equal_runs_beside_a_null_one_answer_null(
    name: str, engine: Literal["in-memory", "streaming"]
) -> None:
    """A policy with a null run answers null, and the others are not disturbed."""
    af = _book([1.0], present=1)
    af.answer = _CASES[name](af)

    answers = af.collect(engine=engine)["answer"].to_list()

    assert answers == [None] * 4 + [[_ANSWERS.get(name, 3.0)]]


@pytest.mark.parametrize("engine", _ENGINES)
def test_two_runs_with_one_null_answer_null(
    engine: Literal["in-memory", "streaming"],
) -> None:
    """One run beside a null one has nothing to disagree with."""
    af = _book([1.0, 2.0])
    af.answer = when(af.two > 0).then(af.absent).otherwise(0.0)

    assert af.collect(engine=engine)["answer"].to_list() == [None] * 4
