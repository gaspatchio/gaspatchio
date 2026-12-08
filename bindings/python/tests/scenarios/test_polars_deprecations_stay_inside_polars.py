# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""gaspatchio's own Polars calls raise no deprecation, and give 1.1.0's values.

Polars 1.42 warns wherever ``explode()`` is left to its ``empty_as_null``
default, which Polars 2.0 changes, and wherever ``concat(how="horizontal")``
is left to its default. A model run under ``warnings.simplefilter("error")``
stopped on those warnings from inside gaspatchio (GitHub #250). Every call now
passes the value Polars uses today, so each answer here is the one 1.1.0 gave,
taken from the published wheel's output on the same book. The book carries a
policy whose list is empty, the case ``empty_as_null`` decides.
"""

from __future__ import annotations

import warnings
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.errors.formatter import FriendlyErrorFormatter
from gaspatchio.frame.graph.filter_handler import DataFrameFilter
from gaspatchio.scenarios import (
    PeriodMean,
    PeriodMedian,
    PeriodSum,
    for_each_scenario,
    run_aggregated,
)
from gaspatchio.util.utils import read_model_points

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

_BOOK = pl.DataFrame(
    {
        "pid": [1, 2, 3, 4],
        "grp": ["a", "a", "b", "b"],
        "cf": [[1.0, 2.0, 3.0], [], [4.0, 5.0], [0.5]],
    }
)


@pytest.fixture(autouse=True)
def _every_warning_an_error() -> Iterator[None]:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        yield


def _as_is(af: ActuarialFrame) -> ActuarialFrame:
    return af


def _scenario(af: ActuarialFrame, *, tables: object, drivers: object) -> Any:  # noqa: ANN401, ARG001 -- the scenario runner's signature
    return af


def _over_scenarios(aggregation: Any) -> Any:  # noqa: ANN401 -- any named aggregator
    result = for_each_scenario(
        ActuarialFrame(_BOOK),
        ["A", "B"],
        _scenario,
        aggregations=[aggregation],
        batch_size=2,
    )
    return result.aggregations["t"]


def test_a_period_sum_with_an_empty_policy_runs_quietly() -> None:
    result = run_aggregated(_as_is, _BOOK, [PeriodSum("cf").alias("t")])
    assert result.t.tolist() == [5.5, 7.0, 3.0]


def test_a_partitioned_period_sum_runs_quietly() -> None:
    result = run_aggregated(_as_is, _BOOK, [PeriodSum("cf").alias("t").over("grp")])
    assert result.t.sort("grp", "period").rows() == [
        ("a", 0, 1.0),
        ("a", 1, 2.0),
        ("a", 2, 3.0),
        ("b", 0, 4.5),
        ("b", 1, 5.0),
    ]


def test_a_period_mean_and_a_period_sketch_run_quietly() -> None:
    mean = run_aggregated(_as_is, _BOOK, [PeriodMean("cf").alias("t")])
    assert mean.t.tolist() == pytest.approx([11 / 6, 3.5, 3.0], rel=1e-15)
    median = run_aggregated(_as_is, _BOOK, [PeriodMedian("cf").alias("t")])
    assert median.t.tolist() == pytest.approx([1.0, 3.5, 3.0], rel=1e-3)


def test_the_scenario_axis_runs_quietly() -> None:
    assert _over_scenarios(PeriodSum("cf").alias("t")).tolist() == [11.0, 14.0, 6.0]
    assert _over_scenarios(
        PeriodMean("cf", within="mean").alias("t")
    ).tolist() == pytest.approx([11 / 6, 3.5, 3.0], rel=1e-15)
    assert _over_scenarios(PeriodMedian("cf").alias("t")).tolist() == pytest.approx(
        [5.5, 7.0, 3.0], rel=1e-3
    )
    partitioned = _over_scenarios(PeriodSum("cf").alias("t").over("grp"))
    assert partitioned.sort("grp", "period").rows() == [
        ("a", 0, 2.0),
        ("a", 1, 4.0),
        ("a", 2, 6.0),
        ("b", 0, 9.0),
        ("b", 1, 10.0),
    ]


def test_a_filter_on_a_timeline_explodes_quietly() -> None:
    timed = pl.DataFrame(
        {
            "pid": [1, 2, 3],
            "month": [[0, 1, 2], [], [0, 1]],
            "cf": [[1.0, 2.0, 3.0], [], [4.0, 5.0]],
        }
    )
    kept = DataFrameFilter(timed).apply_filter("pl.col('month') == 1")
    assert kept.select("pid", "cf").rows() == [
        (1, 1.0),
        (1, 2.0),
        (1, 3.0),
        (3, 4.0),
        (3, 5.0),
    ]


def test_a_wide_table_in_an_error_panel_is_truncated_quietly() -> None:
    wide = pl.DataFrame({f"c{i}": [i, i + 1] for i in range(12)})
    shown = FriendlyErrorFormatter._truncate_wide_tables(None, wide)  # type: ignore[arg-type]  # noqa: SLF001 -- the one helper, without an error to format
    assert shown.columns == ["c0", "c1", "c2", "c3", "...", "c8", "c9", "c10", "c11"]
    assert shown["c11"].to_list() == [11, 12]


@pytest.mark.parametrize("suffix", [".csv", ".parquet"])
def test_a_model_point_file_is_read_quietly(tmp_path: Path, suffix: str) -> None:
    path = tmp_path / f"mp{suffix}"
    book = _BOOK.select("pid", "grp")
    if suffix == ".csv":
        book.write_csv(path)
    else:
        book.write_parquet(path)
    assert read_model_points(path).collect().equals(book)
