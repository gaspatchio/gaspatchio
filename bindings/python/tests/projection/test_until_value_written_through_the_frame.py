# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A horizon written through the frame is read as its other spellings are (GitHub #200).

``projection.set(until="term_months", until_value=af.term_months)`` failed in
Polars' words (``cannot cast 'Object' type``), while ``"term_months"`` and
``pl.col("term_months")`` ran. A column is written ``af.<name>`` in every other
formula, so it is accepted here too: a bare column as its name, each policy
running to its own horizon, and an expression such as ``af.term_years * 12``
as the ``pl.Expr`` it builds. Anything ``until_value`` cannot read is refused
by name, saying the forms it takes.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame

if TYPE_CHECKING:
    from collections.abc import Callable

_VALUATION = dt.date(2025, 1, 1)


def _frame() -> ActuarialFrame:
    return ActuarialFrame(
        pl.DataFrame(
            {
                "pid": [1, 2],
                "term_months": pl.Series([3, 4], dtype=pl.Int64),
                "term_years": pl.Series([1, 2], dtype=pl.Int64),
                "unstated": pl.Series([3, None], dtype=pl.Int64),
                "negative": pl.Series([3, -1], dtype=pl.Int64),
            }
        )
    )


def _periods(until: str, until_value: Callable[[ActuarialFrame], Any]) -> list[int]:
    af = _frame()
    out = af.projection.set(
        valuation_date=_VALUATION,
        until=until,  # type: ignore[arg-type]
        until_value=until_value(af),
        frequency="monthly",
    )
    return [len(months) for months in out.collect()["month"].to_list()]


def test_a_frame_column_is_read_as_its_name() -> None:
    by_name = _periods("term_months", lambda _: "term_months")
    assert _periods("term_months", lambda af: af.term_months) == by_name
    assert _periods("term_months", lambda af: af["term_months"]) == by_name
    assert by_name == [4, 5]


def test_a_frame_expression_is_read_as_its_polars_expression() -> None:
    assert _periods("term_months", lambda af: af.term_years * 12) == _periods(
        "term_months", lambda _: pl.col("term_years") * 12
    )


def test_a_frame_column_of_years_runs_each_policy_to_its_own_term() -> None:
    assert _periods("term_years", lambda af: af.term_years) == [13, 25]


@pytest.mark.parametrize("column", ["unstated", "negative"])
def test_a_frame_column_meets_the_same_refusals_as_its_name(column: str) -> None:
    with pytest.raises(ValueError, match=f"reads each policy's term from '{column}'"):
        _periods("term_months", lambda af: af[column])


def test_a_kind_set_does_not_read_is_refused_by_name() -> None:
    with pytest.raises(TypeError, match=r"until_value=\[3, 4\], a list") as refused:
        _periods("term_months", lambda _: [3, 4])
    assert "af.term_months" in str(refused.value)


def test_assigning_the_months_to_a_column_keeps_each_policy_s_horizon() -> None:
    # The route the docstring gives: an expression lays one shared grid run to
    # the longest policy, so name the months as a column to keep each policy's.
    af = _frame()
    af.months_from_years = af.term_years * 12
    out = af.projection.set(
        valuation_date=_VALUATION,
        until="term_months",
        until_value=af.months_from_years,
        frequency="monthly",
    )
    assert [len(m) for m in out.collect()["month"].to_list()] == [13, 25]
    assert _periods("term_months", lambda af: af.term_years * 12) == [25, 25]
