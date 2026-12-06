# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A partitioned per-period fold of a batch with no period rows contributes nothing.

A batch has no period rows when every policy in it holds an empty list in the
folded column, or when the model filters every policy out. Unpartitioned, such
a batch already contributed nothing. Partitioned with ``.over(...)``, the fold
cut the batch's partial results into runs and opened one at row 0 even when
there were no rows, then raised ``OutOfBoundsError: gather indices are out of
bounds`` reading that row's partition keys, losing the whole scenario run
(GitHub #175). It now returns the same empty answer the unpartitioned fold does.
"""

from __future__ import annotations

from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.scenarios import PeriodSum, for_each_scenario


def _empty_lists(af: ActuarialFrame, *, tables: object, drivers: object) -> Any:  # noqa: ANN401, ARG001 -- the scenario runner's signature
    return af.with_columns(pl.lit([], dtype=pl.List(pl.Float64)).alias("cf"))


def _filters_all(af: ActuarialFrame, *, tables: object, drivers: object) -> Any:  # noqa: ANN401, ARG001 -- the scenario runner's signature
    return af.with_columns(pl.lit([1.0, 2.0]).alias("cf")).filter(pl.col("pid") < 0)


def _total(model: Any, aggregation: Any, batch_size: int) -> Any:  # noqa: ANN401 -- a model, an aggregator and its answer
    book = ActuarialFrame(pl.DataFrame({"pid": [1, 2], "g": ["a", "b"]}))
    return for_each_scenario(
        book, [1, 2], model, aggregations=[aggregation], batch_size=batch_size
    ).aggregations["total"]


@pytest.mark.parametrize("batch_size", [1, 2])
@pytest.mark.parametrize("model", [_empty_lists, _filters_all])
@pytest.mark.parametrize("by", ["scenario_id", "g"])
def test_an_empty_batch_folds_to_an_empty_partitioned_total(
    model: Any,  # noqa: ANN401 -- a scenario model
    by: str,
    batch_size: int,
) -> None:
    partitioned = _total(model, PeriodSum("cf").alias("total").over(by), batch_size)
    unpartitioned = _total(model, PeriodSum("cf").alias("total"), batch_size)

    assert len(unpartitioned) == 0
    assert isinstance(partitioned, pl.DataFrame)
    assert partitioned.height == 0


def _filters_scenario_one(
    af: ActuarialFrame,
    *,
    tables: object,  # noqa: ARG001 -- the scenario runner's signature
    drivers: object,  # noqa: ARG001 -- as above
) -> Any:  # noqa: ANN401 -- a frame
    return af.with_columns(pl.lit([1.0, 2.0]).alias("cf")).filter(
        pl.col("scenario_id") != 1
    )


@pytest.mark.parametrize("by", ["scenario_id", "g"])
def test_an_empty_batch_beside_a_full_one_leaves_the_full_ones_answer(by: str) -> None:
    # batch_size=1: scenario 1's batch is empty, scenario 2's is not. The run
    # answers scenario 2's figures alone, as if scenario 1 had no policies.
    alone = _total(_filters_scenario_one, PeriodSum("cf").alias("total").over(by), 1)
    together = _total(_filters_scenario_one, PeriodSum("cf").alias("total").over(by), 2)

    assert isinstance(alone, pl.DataFrame)
    assert alone.height > 0
    assert alone.equals(together)
