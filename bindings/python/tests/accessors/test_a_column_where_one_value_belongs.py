# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A period override is one value, so a column is refused; a fill may be a column.

``with_period(0, af.initial)`` used to fail with "Nested object types". It is
now refused at the line that wrote it, naming the conditional that does what
was meant -- and that conditional is pinned here to give the answer the
author wanted. A shift's fill, by contrast, is each policy's own value where
the shift runs off the run, so ``previous_period(fill_value=af.initial)``
opens each policy's run with its own value.
"""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when

if TYPE_CHECKING:
    from collections.abc import Callable


def _frame() -> ActuarialFrame:
    frame = ActuarialFrame(
        pl.DataFrame(
            {
                "initial": [1000.0, 500.0],
                "lapse": [[5.0, 8.0, 10.0], [1.0, 2.0, 3.0]],
            }
        )
    )
    return frame.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=2, frequency="monthly"
    )


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        (
            lambda af: af.lapse.projection.previous_period(fill_value=af.initial),
            [[1000.0, 5.0, 8.0], [500.0, 1.0, 2.0]],
        ),
        (
            lambda af: af.lapse.projection.previous_period(
                fill_value=pl.col("initial")
            ),
            [[1000.0, 5.0, 8.0], [500.0, 1.0, 2.0]],
        ),
        (
            lambda af: af.lapse.projection.next_period(fill_value=af.initial),
            [[8.0, 10.0, 1000.0], [2.0, 3.0, 500.0]],
        ),
        (
            lambda af: af.lapse.projection.at_period(-2, fill_value=af.initial),
            [[1000.0, 1000.0, 5.0], [500.0, 500.0, 1.0]],
        ),
    ],
    ids=["previous column", "previous pl.col", "next column", "at_period column"],
)
def test_a_shift_fills_with_each_policys_own_value(
    written: Callable[[ActuarialFrame], object], expected: list[list[float]]
) -> None:
    """Each policy's run is filled with its own value where the shift runs off."""
    af = _frame()
    af.shifted = written(af)
    assert af.collect()["shifted"].to_list() == expected


def test_a_period_override_refuses_a_column_at_the_line() -> None:
    """``with_period(0, af.initial)`` is refused by name, not by Polars."""
    af = _frame()
    with pytest.raises(TypeError, match=r"with_period\(value=\.\.\.\)") as refused:
        af.lapse.projection.with_period(0, af.initial)
    assert "when(af.month == 0)" in str(refused.value)


def test_with_periods_refuses_a_column_entry() -> None:
    af = _frame()
    with pytest.raises(TypeError, match=r"updates\[0\]"):
        af.lapse.projection.with_periods({0: af.initial})


def test_one_value_fills_still_work() -> None:
    """A number and None are fills; nothing about them changes."""
    af = _frame()
    af.zero = af.lapse.projection.previous_period(fill_value=0.0)
    af.blank = af.lapse.projection.previous_period(fill_value=None)
    out = af.collect()
    assert out["zero"].to_list() == [[0.0, 5.0, 8.0], [0.0, 1.0, 2.0]]
    assert out["blank"].to_list() == [[None, 5.0, 8.0], [None, 1.0, 2.0]]


def test_the_named_conditional_opens_each_run_with_its_own_value() -> None:
    """What the message points to gives what the column fill meant."""
    af = _frame()
    af.prev = (
        when(af.month == 0)
        .then(af.initial)
        .otherwise(af.lapse.projection.previous_period())
    )
    assert af.collect()["prev"].to_list() == [
        [1000.0, 5.0, 8.0],
        [500.0, 1.0, 2.0],
    ]
    assert "prev@1" in af.graph.tiers().core
