# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A key the table does not hold is reported, whether or not its rate is used.

A power, a present value, a shift, a slice, a fill and a test for membership
each choose between two answers for a policy, and Polars does not calculate the
one no policy it holds needs.
A lookup inside that answer was then never run, so a key missing from the
table went unreported, and whether it did depended on how the book was split.
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import TYPE_CHECKING, Any, Literal

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table

if TYPE_CHECKING:
    from collections.abc import Callable

_ABSENT = 99
_POLICIES = 6
_RUN = pl.List(pl.Float64)

_RATES = Table(
    name="unused_rates",
    source=pl.DataFrame({"k": [1, 2, 3], "rate": [1.0, 2.0, 3.0]}),
    dimensions={"k": "k"},
    value="rate",
)


def _per_policy(af: ActuarialFrame) -> Any:  # noqa: ANN401 -- a lookup's own proxy
    return _RATES.lookup(k=af.key)


def _per_period(af: ActuarialFrame) -> Any:  # noqa: ANN401 -- a lookup's own proxy
    return _RATES.lookup(k=af.keys)


# Each line reads a rate that no policy's answer uses.
_LINES: dict[str, Callable[[ActuarialFrame], Any]] = {
    "a power of a negative base": lambda af: af.lost ** _per_period(af),
    "a present value at period 0, rate read": lambda af: af.finance.present_value(
        af.amount, _per_policy(af), af.nought
    ),
    "a present value at period 0, amount read": lambda af: af.finance.present_value(
        _per_policy(af), af.rate, af.nought
    ),
    "a discount at a rate of -100%": lambda af: _per_policy(af).finance.discount(
        af.lost, af.one
    ),
    "the period before, of one value": lambda af: af.amount.projection.previous_period(
        fill_value=_per_policy(af)
    ),
    "two periods back, of one value": lambda af: af.amount.projection.at_period(
        -2, fill_value=_per_policy(af)
    ),
    "a slice at a null offset": lambda af: _per_period(af).list.slice(af.no_place, 1),
    "a fill where nothing is NaN": lambda af: af.amount.fill_nan(_per_policy(af)),
    "a case beside a null run": lambda af: (
        when(af.run > 0.0).then(_per_policy(af)).otherwise(af.no_run)
    ),
    "a condition over a null run": lambda af: (
        when(_per_period(af) > 0.0).then(af.run).otherwise(af.no_run)
    ),
    "a NaN sought among the rates": lambda af: af.not_a_number.is_in(_per_period(af)),
    "a rate's test and one with no answer": lambda af: (
        _per_policy(af).is_in([1.0]) & (af.not_a_number > 0.0)
    ),
    "one with no answer or a rate's test": lambda af: (
        (af.not_a_number > 0.0) | _per_policy(af).is_nan()
    ),
}


def _book(*, absent_from: int) -> pl.DataFrame:
    """Return a book whose key is absent for every policy from ``absent_from`` on."""
    keys = [_ABSENT if row >= absent_from else 1 for row in range(_POLICIES)]
    return pl.DataFrame(
        {
            "key": keys,
            "keys": [[1, key] for key in keys],
            "amount": [100.0] * _POLICIES,
            "rate": [0.05] * _POLICIES,
            "lost": [-1.0] * _POLICIES,
            "nought": [0] * _POLICIES,
            "one": [1] * _POLICIES,
            "not_a_number": [float("nan")] * _POLICIES,
            "run": [[1.0, 2.0]] * _POLICIES,
            "no_run": [None] * _POLICIES,
            "no_place": [None] * _POLICIES,
        },
        schema_overrides={
            "no_run": _RUN,
            "no_place": pl.Int64,
        },
    )


def _cut(book: pl.DataFrame, rows: int) -> pl.DataFrame:
    """Return ``book`` held in chunks of ``rows`` policies."""
    return pl.concat(
        [book.slice(at, rows) for at in range(0, book.height, rows)], rechunk=False
    )


def _said(
    name: str, book: pl.DataFrame, engine: Literal["in-memory", "streaming"]
) -> str:
    """Return what the run refused with, or the empty string where it answered."""
    af = ActuarialFrame(book)
    try:
        af.answer = _LINES[name](af)
        af.collect(engine=engine)
    except Exception as refused:  # noqa: BLE001 -- the text is what is judged
        return str(refused)
    return ""


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
@pytest.mark.parametrize("rows", [1, 2, _POLICIES])
@pytest.mark.parametrize("absent_from", [0, _POLICIES - 1])
@pytest.mark.parametrize("name", _LINES)
def test_a_missing_key_is_reported(
    name: str,
    absent_from: int,
    rows: int,
    engine: Literal["in-memory", "streaming"],
) -> None:
    """Every split of the book reports the key, for every policy or the last."""
    book = _cut(_book(absent_from=absent_from), rows)

    assert "missing key" in _said(name, book, engine)


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
@pytest.mark.parametrize("name", _LINES)
def test_a_book_whose_keys_are_all_held_still_answers(
    name: str, engine: Literal["in-memory", "streaming"]
) -> None:
    """The rate is read and then not used: nothing is refused."""
    assert _said(name, _book(absent_from=_POLICIES), engine) == ""


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
@pytest.mark.parametrize("rows", [1, 2, _POLICIES])
def test_a_missing_key_written_in_the_line_is_reported(
    rows: int, engine: Literal["in-memory", "streaming"]
) -> None:
    """A rate at a written key reads no column, and no period here is NaN."""
    af = ActuarialFrame(_cut(_book(absent_from=_POLICIES), rows))
    af.answer = af.run.fill_nan(_RATES.lookup(k=_ABSENT))

    with pytest.raises(pl.exceptions.ComputeError, match="missing key"):
        af.collect(engine=engine)


# Three policies, each choosing differently, with rates 1.0, 2.0 and 3.0.
_MIXED: dict[str, tuple[Callable[[ActuarialFrame], Any], list[Any]]] = {
    "a fill": (lambda af: af.amount.fill_nan(_per_policy(af)), [100.0, 2.0, None]),
    "a fill of a run": (
        lambda af: af.holed.fill_nan(_RATES.lookup(k=3)),
        [[3.0, 20.0], [30.0, None], None],
    ),
    "a member": (
        lambda af: af.sought.is_in(_per_period(af)),
        [False, True, False],
    ),
    "a rate's test and another": (
        lambda af: _per_policy(af).is_in([1.0, 2.0]) & (af.sought > 0.0),
        [None, True, False],
    ),
    "a power": (
        lambda af: af.base ** _per_period(af),
        [None, [4.0, 8.0], [None, None]],
    ),
    "the period before": (
        lambda af: af.run.projection.previous_period(fill_value=_per_policy(af)),
        [[1.0, 10.0], [2.0, 30.0], None],
    ),
    "a slice": (
        lambda af: _per_period(af).list.slice(af.place, 1),
        [[1.0], None, [1.0]],
    ),
}


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
@pytest.mark.parametrize("rows", [1, 3])
@pytest.mark.parametrize("name", _MIXED)
def test_policies_that_choose_differently_each_get_their_own_answer(
    name: str, rows: int, engine: Literal["in-memory", "streaming"]
) -> None:
    """Calculating both answers first changes neither, nor which is given."""
    book = pl.DataFrame(
        {
            "key": [1, 2, 3],
            "keys": [[1, 2], [2, 3], [3, 1]],
            "amount": [100.0, float("nan"), None],
            "holed": [[float("nan"), 20.0], [30.0, None], None],
            "sought": [float("nan"), 2.0, 5.0],
            "base": [-1.0, 2.0, None],
            "run": [[10.0, 20.0], [30.0, 40.0], None],
            "place": [0, None, 1],
        }
    )
    line, expected = _MIXED[name]
    af = ActuarialFrame(_cut(book, rows))
    af.answer = line(af)

    assert af.collect(engine=engine)["answer"].to_list() == expected


def test_a_missing_key_is_reported_at_any_thread_count() -> None:
    """Polars fixes its thread count on import, so each count is its own process."""
    for threads in (1, 2, 16):
        run = subprocess.run(  # noqa: S603 -- this file, under this interpreter
            [sys.executable, "-W", "ignore", __file__],
            env={**os.environ, "POLARS_MAX_THREADS": str(threads)},
            capture_output=True,
            text=True,
            check=False,
        )
        assert run.returncode == 0, run.stderr
        assert run.stdout.split("\n") == [str(threads), ""]


def _lines_that_say_nothing() -> list[str]:
    """Return each line, split and engine under which the key went unreported."""
    engines: tuple[Literal["in-memory", "streaming"], ...] = ("in-memory", "streaming")
    return [
        f"{name}, {rows} a chunk, {engine}"
        for name in _LINES
        for rows in (1, 2, _POLICIES)
        for engine in engines
        if "missing key"
        not in _said(name, _cut(_book(absent_from=_POLICIES - 1), rows), engine)
    ]


if __name__ == "__main__":
    if silent := _lines_that_say_nothing():
        sys.exit("\n".join(silent))
    sys.stdout.write(f"{pl.thread_pool_size()}\n")
