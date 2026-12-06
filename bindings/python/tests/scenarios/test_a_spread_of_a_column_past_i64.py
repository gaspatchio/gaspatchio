# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A variance, a standard deviation or a per-period fold past i64 is refused.

Three ``Int128`` values of 2**126 have an exact variance of 0. ``Variance``
and ``PeriodVariance`` read -1.0855508365998393e+76, silently, because the
total of squares wrapped; ``Std`` and ``PeriodStd`` failed in ``isqrt``; and
on the scenario axis a per-period fold reduced ``within="max"`` failed in
Polars' words converting the value to ``i64`` (GitHub #183). Each is now
refused by name, as ``Sum`` and ``Mean`` over the same column are. A column
whose values all fit an ``Int64`` keeps answering, whatever its width.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.scenarios import (
    Max,
    PeriodMax,
    PeriodMedian,
    PeriodMin,
    PeriodStd,
    PeriodVariance,
    Std,
    Variance,
    for_each_scenario,
    run_aggregated,
)

_WIDE = [
    pytest.param(pl.Int128(), [2**126, 2**126, 2**126], id="Int128"),
    pytest.param(pl.UInt128(), [2**127, 1, 2], id="UInt128"),
    pytest.param(pl.UInt64(), [2**63, 2**63, 2**63], id="UInt64"),
]
_PAST_I64 = "holds a whole number outside the signed 64-bit range, and "


def _model(af: Any, **_: object) -> Any:  # noqa: ANN401 -- either scenario signature
    return af.with_columns(pl.concat_list(pl.col("v"), pl.col("v")).alias("cf"))


def _book(values: list[int], dtype: pl.DataType) -> pl.DataFrame:
    return pl.DataFrame(
        {"pid": list(range(len(values))), "v": pl.Series(values, dtype=dtype)}
    )


def _over_policies(values: list[int], dtype: pl.DataType, aggregation: Any) -> Any:  # noqa: ANN401 -- any aggregator
    return run_aggregated(
        _model, _book(values, dtype), aggregations=[aggregation], batch_size=1
    ).aggregations["t"]


def _over_scenarios(values: list[int], dtype: pl.DataType, aggregation: Any) -> Any:  # noqa: ANN401 -- as above
    return for_each_scenario(
        ActuarialFrame(_book(values, dtype)),
        ["A", "B"],
        _model,
        aggregations=[aggregation],
        batch_size=1,
    ).aggregations["t"]


@pytest.mark.parametrize(
    ("aggregation", "read"),
    [
        pytest.param(lambda: Variance("v"), "its variance", id="Variance"),
        pytest.param(lambda: Std("v"), "its standard deviation", id="Std"),
        pytest.param(lambda: PeriodVariance("cf"), "its variance", id="PeriodVariance"),
        pytest.param(lambda: PeriodStd("cf"), "its standard deviation", id="PeriodStd"),
    ],
)
@pytest.mark.parametrize(("dtype", "values"), _WIDE)
def test_a_spread_over_policies_of_a_column_past_i64_is_refused(
    aggregation: Any,  # noqa: ANN401 -- a factory of a spreading aggregator
    read: str,
    dtype: pl.DataType,
    values: list[int],
) -> None:
    with pytest.raises(ValueError, match=f"{_PAST_I64}{read} is refused"):
        _over_policies(values, dtype, aggregation().alias("t"))


@pytest.mark.parametrize(
    ("aggregation", "read"),
    [
        pytest.param(
            lambda: PeriodMax("cf", within="max"),
            "a per-period statistic of it across scenarios",
            id="PeriodMax-within-max",
        ),
        pytest.param(
            lambda: PeriodMin("cf", within="first"),
            "a per-period statistic of it across scenarios",
            id="PeriodMin-within-first",
        ),
        pytest.param(
            lambda: PeriodMedian("cf", within="last"),
            "a per-period statistic of it across scenarios",
            id="PeriodMedian-within-last",
        ),
        pytest.param(
            lambda: PeriodVariance("cf", within="max"),
            "its variance",
            id="PeriodVariance-within-max",
        ),
        pytest.param(
            lambda: Variance("v", within="max"),
            "its variance",
            id="Variance-within-max",
        ),
        pytest.param(
            lambda: Std("v", within="min"),
            "its standard deviation",
            id="Std-within-min",
        ),
    ],
)
@pytest.mark.parametrize(("dtype", "values"), _WIDE)
def test_a_fold_over_scenarios_of_a_column_past_i64_is_refused(
    aggregation: Any,  # noqa: ANN401 -- a factory of any aggregator
    read: str,
    dtype: pl.DataType,
    values: list[int],
) -> None:
    with pytest.raises(ValueError, match=f"{_PAST_I64}{read} is refused"):
        _over_scenarios(values, dtype, aggregation().alias("t"))


@pytest.mark.parametrize("dtype", [pl.Int128(), pl.UInt128(), pl.UInt64()])
def test_a_wide_column_whose_values_fit_i64_answers_its_spread(
    dtype: pl.DataType,
) -> None:
    # 1, 1 and 4 have a sample variance of 3.
    values = [1, 1, 4]

    assert _over_policies(values, dtype, Variance("v").alias("t")) == 3.0
    assert np.asarray(
        _over_policies(values, dtype, PeriodStd("cf").alias("t"))
    ).tolist() == [3**0.5, 3**0.5]
    assert np.asarray(
        _over_scenarios(values, dtype, PeriodMax("cf", within="max").alias("t"))
    ).tolist() == [4.0, 4.0]


@pytest.mark.parametrize(("dtype", "values"), _WIDE)
def test_a_greatest_value_over_scenarios_of_one_value_per_policy_answers(
    dtype: pl.DataType, values: list[int]
) -> None:
    # A scalar Max reads the value each scenario holds and totals nothing.
    answer = _over_scenarios(values, dtype, Max("v", within="max").alias("t"))

    assert answer == float(max(values))
