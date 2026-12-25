# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A column's place in memory, read through Arrow's C stream."""

from __future__ import annotations

import datetime as dt
import subprocess
import sys

import polars as pl
import pytest

from gaspatchio.frame._arrow_memory import fixed_width_memory

_DAY = dt.date(2025, 1, 1)
_COLUMNS = {
    "whole": pl.Series([1, 2, 3, 4]),
    "decimal": pl.Series([1.0, None, 3.0, 4.0]),
    "money": pl.Series([1, 2, 3, 4], dtype=pl.Decimal(12, 2)),
    "flag": pl.Series([True, None, False, True]),
    "date": pl.Series([_DAY] * 4),
    "category": pl.Series(["a", "b", "a", "b"], dtype=pl.Categorical).to_physical(),
}


@pytest.mark.parametrize("name", sorted(_COLUMNS))
def test_a_column_and_its_clone_sit_in_the_same_memory(name: str) -> None:
    series = _COLUMNS[name]
    memory = fixed_width_memory(series)

    assert memory is not None
    assert memory.length == len(series)
    assert fixed_width_memory(series.clone()) == memory


def test_equal_values_calculated_apart_sit_in_different_memory() -> None:
    held = pl.Series([1.0, 2.0, 3.0])
    again = pl.Series([1.0, 2.0, 3.0])

    assert fixed_width_memory(held) != fixed_width_memory(again)


def test_a_slice_is_told_from_the_whole_and_from_another_slice() -> None:
    series = pl.Series(range(20))
    parts = [fixed_width_memory(series.slice(start, 5)) for start in (0, 5, 10)]

    assert len({fixed_width_memory(series), *parts}) == len(parts) + 1


def test_new_nulls_over_the_same_values_are_a_different_identity() -> None:
    frame = pl.DataFrame({"age": [35, 45], "reserve": [1.0, 2.0]})
    masked = frame.with_columns(
        pl.when(pl.col("age") > 40).then(pl.col("reserve")).alias("masked")
    )
    reserve = fixed_width_memory(masked["reserve"])
    nulled = fixed_width_memory(masked["masked"])

    assert reserve is not None
    assert nulled is not None
    assert nulled.values == reserve.values
    assert nulled != reserve


def test_a_column_of_another_layout_has_no_answer() -> None:
    assert fixed_width_memory(pl.Series(["text"])) is None
    assert fixed_width_memory(pl.Series([[1.0, 2.0]])) is None


def test_a_column_whose_export_is_a_copy_has_no_answer() -> None:
    """The categories' keys are written out afresh each time Polars exports them."""
    copied = pl.Series(["a", "b"], dtype=pl.Categorical)

    assert fixed_width_memory(copied) is None


def test_reading_an_address_does_not_load_pyarrow() -> None:
    script = (
        "import sys, polars as pl\n"
        "from gaspatchio.frame._arrow_memory import fixed_width_memory\n"
        "assert fixed_width_memory(pl.Series([1.0])) is not None\n"
        "assert 'pyarrow' not in sys.modules\n"
    )
    subprocess.run([sys.executable, "-c", script], check=True)  # noqa: S603
