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
    Max,
    Mean,
    PeriodMax,
    PeriodMean,
    PeriodMedian,
    PeriodSum,
    Sum,
    for_each_scenario,
    run_aggregated,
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


# A 128-bit column holding a value past i64 is refused by every mean, as by
# every sum (GitHub #180): a mean totals the column first, and three Int128
# values of 2**126 wrapped that total negative.
_WIDE = [
    pytest.param(pl.Int128(), [2**126, 2**126, 2**126], id="Int128"),
    pytest.param(pl.UInt128(), [2**127, 1, 2], id="UInt128"),
]
_AVERAGING = [
    pytest.param(lambda: PeriodMean("cf", within="mean"), id="PeriodMean"),
    pytest.param(lambda: PeriodMax("cf", within="mean"), id="PeriodMax-within-mean"),
    pytest.param(
        lambda: PeriodMedian("cf", within="mean"), id="PeriodMedian-within-mean"
    ),
    pytest.param(lambda: PeriodMean("cf", within="max"), id="PeriodMean-within-max"),
    pytest.param(lambda: Mean("v", within="mean"), id="Mean"),
    pytest.param(lambda: Max("v", within="mean"), id="Max-within-mean"),
]
_REFUSED = (
    "holds a whole number outside the signed 64-bit range, and its mean is refused"
)


@pytest.mark.parametrize("aggregation", _AVERAGING)
@pytest.mark.parametrize(("dtype", "values"), _WIDE)
def test_a_mean_of_a_column_past_i64_is_refused(
    aggregation: Any,  # noqa: ANN401 -- a factory of any averaging aggregator
    dtype: pl.DataType,
    values: list[int],
) -> None:
    with pytest.raises(ValueError, match=_REFUSED):
        _answer(values, aggregation().alias("t"), 1, dtype)


@pytest.mark.parametrize(("dtype", "values"), _WIDE)
def test_a_policy_mean_of_a_column_past_i64_is_refused(
    dtype: pl.DataType, values: list[int]
) -> None:
    book = pl.DataFrame({"pid": [1, 2, 3], "v": pl.Series(values, dtype=dtype)})

    with pytest.raises(ValueError, match=_REFUSED):
        run_aggregated(
            lambda af: af, book, aggregations=[Mean("v").alias("t")], batch_size=1
        )


@pytest.mark.parametrize("dtype", [pl.Int128(), pl.UInt128()])
def test_a_128_bit_column_whose_values_fit_i64_answers_its_exact_mean(
    dtype: pl.DataType,
) -> None:
    answer = _answer(_SMALL, PeriodMean("cf", within="mean").alias("t"), 1, dtype)

    assert answer == [_EXACT, _EXACT]


@pytest.mark.parametrize(
    "aggregation",
    [
        pytest.param(lambda: PeriodMean("cf", within="count"), id="PeriodMean"),
        pytest.param(lambda: Mean("v", within="count"), id="Mean"),
    ],
)
@pytest.mark.parametrize(("dtype", "values"), _WIDE)
def test_a_mean_of_counts_of_a_column_past_i64_answers(
    aggregation: Any,  # noqa: ANN401 -- a factory of a counting aggregator
    dtype: pl.DataType,
    values: list[int],
) -> None:
    # within="count" counts each scenario's policies; the mean across
    # scenarios averages those counts and never reads a wide value.
    answer = _answer(values, aggregation().alias("t"), 1, dtype)

    assert answer == [3.0] * len(answer)


@pytest.mark.parametrize(
    "aggregation",
    [
        pytest.param(lambda: PeriodSum("cf", within="count"), id="PeriodSum"),
        pytest.param(lambda: Sum("v", within="count"), id="Sum"),
    ],
)
@pytest.mark.parametrize(("dtype", "values"), _WIDE)
def test_a_sum_of_counts_of_a_column_past_i64_answers(
    aggregation: Any,  # noqa: ANN401 -- a factory of a counting aggregator
    dtype: pl.DataType,
    values: list[int],
) -> None:
    # Three policies counted in each of two scenarios total 6; 1.0.0 refused
    # these as a sum of the wide column.
    answer = _answer(values, aggregation().alias("t"), 1, dtype)

    assert answer == [6.0] * len(answer)
