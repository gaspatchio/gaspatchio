# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A window of a policy's periods is declared, and the month condition stays beside it.

``.list.slice``, ``.list.head`` and ``.list.tail`` were refused until 1.1.0,
with the refusal naming a condition on the month (ruled 2026-11-30). From
1.1.0 they are one declared core operation, ``list.slice`` (section 11.1.42),
which keeps the window as a shorter list. The month condition is still the
spelling that keeps the timeline at full length and zeroes the periods
outside the window; the two total the same periods.
"""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.mark.parametrize(
    ("spelled", "expected"),
    [
        (lambda af: af.run.list.slice(1, 2), [2.0, 3.0]),
        (lambda af: af.run.list.head(2), [1.0, 2.0]),
        (lambda af: af.run.list.tail(2), [2.0, 3.0]),
    ],
    ids=["slice", "head", "tail"],
)
def test_a_window_is_a_declared_core_line(
    spelled: Callable[[ActuarialFrame], object], expected: list[float]
) -> None:
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1], "run": [[1.0, 2.0, 3.0]]}))
    af.window = spelled(af)
    assert af.collect()["window"].to_list() == [expected]
    assert af.graph.tiers().core == ("window@1",)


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
    af.slice_total = af.cf.list.slice(start, end - start).list.sum()
    out = af.collect()
    assert out["slice_total"].to_list() == out["window_total"].to_list()

    for cf, in_window, total in zip(
        out["cf"], out["in_window"], out["window_total"], strict=True
    ):
        assert len(in_window) == len(cf)
        assert total == pytest.approx(sum(cf.to_list()[start:end]))
