# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A refused period window names the month condition that spells it (ruled 2026-11-30).

``.list.slice``, ``.list.head`` and ``.list.tail`` are not declared: a
window that shortens a policy's run would leave its periods unaligned with
the timeline. The refusal names the declared spelling, a condition on the
month that zeroes the periods outside the window, before the escape. The
spelling it names must run and total the same periods the slice would.
"""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when

if TYPE_CHECKING:
    from collections.abc import Callable

_CONDITION = "when((af.month >= start) & (af.month < end))"


@pytest.mark.parametrize(
    "spelled",
    [
        lambda af: af.run.list.slice(1, 2),
        lambda af: af.run.list.head(2),
        lambda af: af.run.list.tail(2),
    ],
    ids=["slice", "head", "tail"],
)
def test_the_refusal_names_the_month_condition_before_the_escape(
    spelled: Callable[[ActuarialFrame], object],
) -> None:
    frame = pl.DataFrame({"policy_id": [1], "run": [[1.0, 2.0, 3.0]]})

    with pytest.raises(AttributeError) as refused:
        spelled(ActuarialFrame(frame))

    message = str(refused.value)
    assert _CONDITION in message
    assert ".list.sum()" in message
    assert message.index(_CONDITION) < message.index(".polars_native()")


def test_the_named_spelling_totals_the_periods_a_slice_would() -> None:
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1, 2]}))
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value=12,
        frequency="monthly",
    )
    af.cf = (af.month + 1) * 10.0
    start, end = 3, 7

    af.in_window = (
        when((af.month >= start) & (af.month < end)).then(af.cf).otherwise(0.0)
    )
    af.window_total = af.in_window.list.sum()
    out = af.collect()

    for cf, in_window, total in zip(
        out["cf"], out["in_window"], out["window_total"], strict=True
    ):
        assert len(in_window) == len(cf)
        assert total == pytest.approx(sum(cf.to_list()[start:end]))
