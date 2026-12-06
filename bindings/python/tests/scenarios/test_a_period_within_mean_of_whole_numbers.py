# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A per-period ``within="mean"`` of whole numbers is the double nearest its exact mean.

On the scenario axis, a per-period aggregator first reduces each scenario's
policies at each period by its ``within``. ``within="mean"`` over an integer
column was Polars' ``mean``, which turns each value into a double before
adding: 2**63 - 1, -2**63 and 5 averaged to 5/3, where the exact mean is 4/3,
in every period (GitHub #176). The scalar ``Mean`` had been fixed for exactly
this input; the per-period paths had not -- the exact folds (``PeriodMean``,
``PeriodMax``, ...) and the sketch folds (``PeriodMedian``, ...) each had
their own copy. Both now read each scenario's mean from its exact total and
count, as the scalar path does.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.scenarios import (
    Mean,
    PeriodMax,
    PeriodMean,
    PeriodMedian,
    for_each_scenario,
)

_EXTREMES = [2**63 - 1, -(2**63), 5]
_SMALL = [1, 1, 2]
_EXACT = 4 / 3
_I64 = pl.Int64()


def _two_periods(af: ActuarialFrame, *, tables: object, drivers: object) -> Any:  # noqa: ANN401, ARG001 -- the scenario runner's signature
    return af.with_columns(pl.concat_list(pl.col("v"), pl.col("v")).alias("cf"))


def _answer(
    values: list[int],
    aggregation: Any,  # noqa: ANN401 -- any aggregator, named "t"
    batch_size: int,
    dtype: pl.DataType = _I64,
) -> list[float]:
    book = ActuarialFrame(
        pl.DataFrame(
            {"pid": list(range(len(values))), "v": pl.Series(values, dtype=dtype)}
        )
    )
    result = for_each_scenario(
        book,
        ["A", "B"],
        _two_periods,
        aggregations=[aggregation],
        batch_size=batch_size,
    )
    return [float(x) for x in np.atleast_1d(np.asarray(result.aggregations["t"]))]


@pytest.mark.parametrize("batch_size", [1, 2])
@pytest.mark.parametrize("values", [_EXTREMES, _SMALL])
@pytest.mark.parametrize("kind", [PeriodMean, PeriodMax])
def test_an_exact_period_fold_reads_the_exact_within_mean(
    kind: Any,  # noqa: ANN401 -- a per-period aggregator class
    values: list[int],
    batch_size: int,
) -> None:
    # Every scenario holds the same policies, so the statistic across
    # scenarios is each scenario's within-mean.
    answer = _answer(values, kind("cf", within="mean").alias("t"), batch_size)

    assert answer == [_EXACT, _EXACT]


@pytest.mark.parametrize("batch_size", [1, 2])
@pytest.mark.parametrize("values", [_EXTREMES, _SMALL])
def test_a_sketch_period_fold_reads_the_exact_within_mean(
    values: list[int], batch_size: int
) -> None:
    # A sketch answers within its relative accuracy; 5/3 lies 25% from 4/3.
    answer = _answer(values, PeriodMedian("cf", within="mean").alias("t"), batch_size)

    assert answer == pytest.approx([_EXACT, _EXACT], rel=0.02)


# A 128-bit column cannot be totalled in Int128: three 2**126 wrap it
# negative, and a UInt128 2**127 does not fit it. Its means are totalled as
# Python ints instead, on the per-period paths and on the scalar Mean.
_WIDE = [
    (pl.Int128(), [2**126, 2**126, 2**126], 2**126),
    (pl.UInt128(), [2**127, 1, 2], (2**127 + 3) / 3),
]


@pytest.mark.parametrize(("dtype", "values", "exact"), _WIDE)
@pytest.mark.parametrize("kind", [PeriodMean, PeriodMax])
def test_a_128_bit_column_reads_its_exact_within_mean(
    kind: Any,  # noqa: ANN401 -- a per-period aggregator class
    dtype: pl.DataType,
    values: list[int],
    exact: float,
) -> None:
    answer = _answer(values, kind("cf", within="mean").alias("t"), 1, dtype)

    assert answer == [exact, exact]


@pytest.mark.parametrize(("dtype", "values", "exact"), _WIDE)
def test_a_128_bit_column_reads_its_exact_sketch_and_scalar_mean(
    dtype: pl.DataType, values: list[int], exact: float
) -> None:
    sketch = _answer(values, PeriodMedian("cf", within="mean").alias("t"), 1, dtype)
    scalar = _answer(values, Mean("v", within="mean").alias("t"), 1, dtype)

    assert sketch == pytest.approx([exact, exact], rel=0.02)
    assert scalar == [exact]
