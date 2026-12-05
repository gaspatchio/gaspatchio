# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Cell layouts of the months-in-state grid and the seed lane.

Each cell carries its period ``t``, its months in state ``d`` and the period
the life entered the state, in the order the compiled fold reads its grid
lists: ``t(t+1)/2 + d`` on the full grid, ``t(K+1) + d`` pooled at ``K``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest

from tests.multistate.layout_oracle import grid_layout, seed_layout

if TYPE_CHECKING:
    from collections.abc import Callable


def test_full_grid_layout() -> None:
    lay = grid_layout(3, None)
    assert lay.period.tolist() == [0, 1, 1, 2, 2, 2]
    assert lay.months_in.tolist() == [0, 0, 1, 0, 1, 2]
    assert lay.entry_period.tolist() == [0, 1, 0, 2, 1, 0]


def test_pooled_layout() -> None:
    lay = grid_layout(3, 2)
    assert lay.period.tolist() == [0, 0, 0, 1, 1, 1, 2, 2, 2]
    assert lay.months_in.tolist() == [0, 1, 2, 0, 1, 2, 0, 1, 2]
    assert lay.entry_period.tolist() == [0, 0, 0, 1, 0, 0, 2, 1, 0]


def test_seed_layout() -> None:
    lay = seed_layout(3, 5, None)
    assert lay.months_in.tolist() == [5, 6, 7]
    assert lay.entry_period.tolist() == [-1, -1, -1]


def test_pooled_seed_layout_caps_at_k() -> None:
    lay = seed_layout(3, 5, 6)
    assert lay.period.tolist() == [0, 1, 2]
    assert lay.months_in.tolist() == [5, 6, 6]
    assert lay.entry_period.tolist() == [-1, -1, -1]


def test_lengths_match_the_kernel() -> None:
    for t_max in (0, 1, 7, 480):
        assert len(grid_layout(t_max, None).period) == t_max * (t_max + 1) // 2
        assert len(grid_layout(t_max, 24).period) == t_max * 25


def test_each_cell_sits_at_the_kernels_index() -> None:
    """Cells run period by period, months in state ascending within each."""
    full = grid_layout(40, None)
    cells = list(zip(full.period.tolist(), full.months_in.tolist(), strict=True))
    assert cells == [(t, d) for t in range(40) for d in range(t + 1)]
    pooled = grid_layout(40, 6)
    cells = list(zip(pooled.period.tolist(), pooled.months_in.tolist(), strict=True))
    assert cells == [(t, d) for t in range(40) for d in range(7)]


@pytest.mark.parametrize("ultimate_after", [None, 6])
def test_a_shorter_horizons_layout_is_the_prefix_of_a_longer_ones(
    ultimate_after: int | None,
) -> None:
    longer = grid_layout(40, ultimate_after)
    for horizon in (0, 1, 13, 39):
        shorter = grid_layout(horizon, ultimate_after)
        width = len(shorter.period)
        for name in ("period", "months_in", "entry_period"):
            assert (
                getattr(shorter, name).tolist()
                == getattr(longer, name)[:width].tolist()
            ), (horizon, name)


def test_layouts_compare_by_identity() -> None:
    assert grid_layout(3, None) == grid_layout(3, None)  # cached: one object
    assert grid_layout(3, None) != grid_layout(4, None)
    assert len({grid_layout(3, None), grid_layout(4, None)}) == 2


def test_layouts_are_int64_and_read_only() -> None:
    for lay in (grid_layout(4, None), grid_layout(4, 2), seed_layout(4, 1, 2)):
        for arr in (lay.period, lay.months_in, lay.entry_period):
            assert arr.dtype == np.int64
            with pytest.raises(ValueError, match="read-only"):
                arr[0] = 99


@pytest.mark.parametrize(
    ("call", "argument"),
    [
        pytest.param(lambda: grid_layout(-1, None), "horizon", id="grid-horizon"),
        pytest.param(lambda: grid_layout(3, 0), "ultimate_after", id="grid-k-zero"),
        pytest.param(lambda: grid_layout(3, -2), "ultimate_after", id="grid-k-neg"),
        pytest.param(lambda: seed_layout(-1, 0, None), "horizon", id="seed-horizon"),
        pytest.param(lambda: seed_layout(3, -1, None), "seed_d", id="seed-d"),
        pytest.param(lambda: seed_layout(3, 0, 0), "ultimate_after", id="seed-k-zero"),
    ],
)
def test_refuses_out_of_range_arguments(
    call: Callable[[], object], argument: str
) -> None:
    with pytest.raises(ValueError, match=argument):
        call()
