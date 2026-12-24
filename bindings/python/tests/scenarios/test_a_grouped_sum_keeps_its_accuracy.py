# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A repeatable grouped sum is also the accurate one: compensated, in row order."""

from __future__ import annotations

import math

import numpy as np
import polars as pl
import pytest

from gaspatchio._grouped import reduce_by_keys

PERIODS = 121


def _cells(cube: np.ndarray) -> pl.LazyFrame:
    periods = np.tile(np.arange(cube.shape[1]), cube.shape[0])
    return pl.LazyFrame({"period": periods, "value": cube.ravel()})


def _totals(cube: np.ndarray) -> np.ndarray:
    total = pl.col("value").sum()
    return reduce_by_keys(_cells(cube), ["period"], "value", total)["value"].to_numpy()


@pytest.fixture(scope="module")
def cube() -> np.ndarray:
    """Return amounts of both signs, one row a policy and one column a period."""
    rng = np.random.default_rng(7)
    signs = rng.choice([1, -1], (20_000, PERIODS), p=[0.7, 0.3])
    return rng.lognormal(8, 1.5, (20_000, PERIODS)) * signs


def test_nearly_every_total_is_the_nearest_double(cube: np.ndarray) -> None:
    """A plain running sum misses the nearest double for about a third of these."""
    exact = np.array([math.fsum(cube[:, t]) for t in range(PERIODS)])
    assert int((_totals(cube) != exact).sum()) <= PERIODS // 20


def test_reordering_the_book_moves_almost_no_total(cube: np.ndarray) -> None:
    """The last bit may still move, but rarely: the sum carries its rounding error."""
    moved = int((_totals(cube) != _totals(cube[::-1])).sum())
    assert moved <= PERIODS // 20


def test_the_same_book_gives_the_same_bits(cube: np.ndarray) -> None:
    """Accuracy is not bought with an answer that changes from run to run."""
    first = _totals(cube)
    for _ in range(10):
        assert np.array_equal(_totals(cube), first)


def test_only_the_keys_and_the_answers_come_back() -> None:
    """The list that holds the reduction in place is not part of the result."""
    cells = pl.LazyFrame({"k": [2, 1, 2], "a": [1.0, 2.0, 3.0], "b": [4.0, 5.0, 6.0]})
    reduced = reduce_by_keys(
        cells, ["k"], ["a", "b"], pl.col("a").sum(), pl.col("b").last().alias("z")
    )
    assert reduced.to_dict(as_series=False) == {
        "k": [1, 2],
        "a": [2.0, 4.0],
        "z": [5.0, 6.0],
    }
