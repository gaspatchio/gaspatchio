# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# ABOUTME: A grouped reduction whose answer in doubles has the same bits every run.
# ABOUTME: Used by the per-period aggregators, the period sketch and the audit fold.

"""Reduce value columns by key, with the same bits on every run.

Adding doubles in a different order can change the last bit of the total.
Polars' streaming group-by adds each group in whatever order its threads
finish, so the same book summed twice can answer two different doubles.
Naming the in-memory engine is not enough on its own: that engine hands a
group-by whose aggregates it can split, such as a lone ``sum``, to the
streaming one when there are few distinct keys. An eager
``DataFrame.group_by`` takes the same route.

:func:`reduce_by_keys` leaves neither engine an order to choose. It asks for
each group's values as a list beside the reductions. That list cannot be
split, so the whole group-by stays in memory and reads each group in row
order. The sum it uses there carries its rounding error along, so the total is
nearly always the nearest double, and reordering the rows rarely moves it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import polars as pl

if TYPE_CHECKING:
    from collections.abc import Sequence

_ROWS = "__gaspatchio_rows"


def reduce_by_keys(
    cells: pl.LazyFrame,
    keys: Sequence[str],
    columns: str | Sequence[str],
    *aggs: pl.Expr,
) -> pl.DataFrame:
    """Apply ``aggs`` to ``columns`` within each group of ``keys``, sorted by ``keys``.

    ``cells`` holds one value per row. ``aggs`` may read ``columns`` and
    nothing else. Each group's values are reduced in the order ``cells`` holds
    them, so ``first`` and ``last`` mean the first and last row, and a sum of
    doubles has the same bits every time.
    """
    held = columns if isinstance(columns, str) else columns[0]
    reduced = (
        cells.group_by(keys)
        .agg(*aggs, pl.col(held).implode().alias(_ROWS))
        .sort(keys)
        .collect(engine="in-memory")
    )
    # Dropped after the collect: dropped inside the plan, the optimiser would
    # remove the list, and with it what keeps the group-by in one place.
    return reduced.drop(_ROWS)
