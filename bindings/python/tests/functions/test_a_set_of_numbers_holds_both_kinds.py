# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
"""A whole number and a decimal are one kind to a set of numbers.

Polars 2 refuses to look for a whole number among decimals, or a decimal
among whole numbers, where Polars 1 compared the two as decimals. ``is_in``
on a column, per policy or per period, and the ``in`` and ``not_in`` of a
shock's condition both keep the answer they gave.
"""

from __future__ import annotations

from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table
from gaspatchio.frame.lowering.membership import is_member
from gaspatchio.scenarios.shocks import FilteredShock, MultiplicativeShock


def _frame() -> ActuarialFrame:
    return ActuarialFrame(
        pl.DataFrame(
            {
                "x": [1.0, 2.5, None],
                "i": [1, 2, None],
                "whole": [[1, 4], [3], [1]],
                "decimal": [[1.0, 4.0], [2.0], [1.0]],
                "per_x": [[1.0, 2.5], [4.0], [None]],
                "per_i": [[1, 2], [4], [None]],
            }
        )
    )


@pytest.mark.parametrize(
    ("value", "members", "expected"),
    [
        ("x", [1, 4], [True, False, None]),
        ("i", [1.0, 4.0], [True, False, None]),
        ("i", [2.5, 1], [True, False, None]),
        ("per_x", [1, 4], [[True, False], [True], [None]]),
        ("per_i", [1.0, 4.0], [[True, False], [True], [None]]),
    ],
)
def test_written_members_of_the_other_kind_are_compared(
    value: str, members: list[float], expected: list[Any]
) -> None:
    af = _frame()
    af.hit = af[value].is_in(members)
    assert af.collect()["hit"].to_list() == expected


@pytest.mark.parametrize(("value", "members"), [("x", "whole"), ("i", "decimal")])
def test_members_read_from_a_column_of_the_other_kind_are_compared(
    value: str, members: str
) -> None:
    af = _frame()
    af.hit = af[value].is_in(af[members])
    expected = [True, False] if value == "x" else [True, True]
    assert af.collect()["hit"].to_list()[:2] == expected


@pytest.mark.parametrize("operator", ["in", "not_in"])
@pytest.mark.parametrize(
    ("ages", "members"), [([40.0, 45.0, 50.0], [40, 50]), ([40, 45, 50], [40.0, 50.0])]
)
def test_a_table_shock_reads_its_condition_across_the_two_kinds(
    operator: str, ages: list[float], members: list[float]
) -> None:
    table = Table(
        name="numbers_shock",
        source=pl.DataFrame({"age": ages, "q": [0.1, 0.2, 0.3]}),
        dimensions={"age": "age"},
        value="q",
    )
    shock = FilteredShock(
        shock=MultiplicativeShock(factor=2.0),
        where={"age": {operator: members}},
        table="numbers_shock",
    )
    af = ActuarialFrame(pl.DataFrame({"age": ages}))
    af.q = table.with_shock(shock).lookup(age=af.age)
    moved = [0.2, 0.2, 0.6] if operator == "in" else [0.1, 0.4, 0.3]
    assert af.collect()["q"].to_list() == moved


@pytest.mark.parametrize("engine", ["streaming", "in-memory"])
@pytest.mark.parametrize("column", ["flag", "day", "word"])
def test_a_column_that_holds_no_numbers_is_still_refused(
    engine: Any, column: str
) -> None:
    rows = pl.LazyFrame({"flag": [True], "day": [1], "word": ["a"]}).with_columns(
        pl.col("day").cast(pl.Date)
    )
    with pytest.raises(pl.exceptions.InvalidOperationError):
        rows.select(is_member(pl.col(column), [1.0, 2.0])).collect(engine=engine)
