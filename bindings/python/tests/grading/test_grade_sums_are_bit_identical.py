# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A grade of the same results answers the same bits every time.

The grade adds the book up at each period and a line up over its periods. An
eager grouped ``sum`` of doubles on Polars 2 adds its rows in an order that
differs from run to run, so a difference sitting on a tolerance could match in
one run and fail in the next. Every such sum goes through
``gaspatchio._grouped.reduce_by_keys``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import polars as pl
import pytest

from gaspatchio.grading._delivery import _summed
from gaspatchio.grading._rule import Aggregate, BookSums, _classified_totals

if TYPE_CHECKING:
    from collections.abc import Callable

POLICIES = 20_000
PERIODS = 3
REPEATS = 20


def _joined() -> pl.DataFrame:
    """Return compared values: many policies over few periods."""
    rng = np.random.default_rng(5)
    rows = POLICIES * PERIODS
    expected = rng.random(rows) * 1e5 + 1.0
    return pl.DataFrame(
        {
            "policy": np.repeat(np.arange(POLICIES), PERIODS).astype(str),
            "variable": ["reserve"] * rows,
            "period": np.tile(np.arange(PERIODS), POLICIES),
            "expected": expected,
            "model": expected * (1 + rng.normal(0, 1e-3, rows)),
        }
    )


def _aggregate(joined: pl.DataFrame) -> pl.DataFrame:
    aggregate = Aggregate()
    aggregate.add(joined)
    sums = aggregate._sums  # noqa: SLF001 -- the totals the grade is read from
    assert sums is not None
    return sums


def _book(joined: pl.DataFrame) -> pl.DataFrame:
    book = BookSums()
    book.add(joined.select("variable", "period", "model"))
    sums = book._sums  # noqa: SLF001 -- the totals the grade is read from
    assert sums is not None
    return sums


def _delivered(joined: pl.DataFrame) -> pl.DataFrame:
    wide = joined.group_by("policy", maintain_order=True).agg("model", "expected")
    return _summed(wide, ["model", "expected"], timeline=True)


def _line_drift(joined: pl.DataFrame) -> pl.DataFrame:
    """Three long lines 5% out, so each line's total adds many values and fails."""
    lines = joined.with_columns(
        (pl.col("policy").cast(pl.Int64) % 3).cast(pl.String).alias("policy"),
        pl.col("model") * 1.05,
        pl.lit(1e5).alias("line_scale"),
        pl.lit("over").alias("class"),
        pl.lit(0.05).alias("share"),
        pl.lit(1e5).alias("scale"),
    )
    failures = _classified_totals(lines).policy_failures
    assert failures.height == 3
    return failures


@pytest.mark.parametrize("fold", [_aggregate, _book, _delivered, _line_drift])
def test_a_grading_sum_has_the_same_bits_every_run(
    fold: Callable[[pl.DataFrame], pl.DataFrame],
) -> None:
    joined = _joined()

    answers = {tuple(sorted(map(repr, fold(joined).rows()))) for _ in range(REPEATS)}

    assert len(answers) == 1
