# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The fold's cell layout, held to the prototype's layout and to the reach rule.

Every cell a life can reach sits where the prototype's layout put it; every
other cell takes the place of one a life does reach, so evaluating a rate
there reads only defined values; and the cells past a pooled rung are every
``d = K+1 ..= t`` at every ``t > K``, in the kernel's order.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest

from gaspatchio.frame.lowering.cell_layout import (
    first_periods,
    grid_cells,
    grid_len,
    tail_cells,
    tail_len,
)
from tests.multistate.layout_oracle import grid_layout

if TYPE_CHECKING:
    from numpy.typing import NDArray

# (horizon, ultimate_after, first period the state is reachable)
GRIDS = [
    (0, None, 1),
    (1, None, 1),
    (2, None, 1),
    (7, None, 1),
    (60, None, 1),
    (7, 1, 1),
    (7, 6, 1),
    (60, 24, 1),
    (30, None, 2),
    (456, 24, 2),
    (5, None, None),
    (5, 2, 7),
]
TAILS = [
    (6, 2, 1),
    (60, 24, 1),
    (456, 24, 2),
    (3, 2, 1),
    (30, 24, 10),
    (30, 24, None),
    # first + K + 1 == horizon: no life gets past the rung inside the horizon.
    (6, 2, 3),
    # first + K + 1 == horizon - 1: one life does, in the last period.
    (7, 2, 3),
    # first == horizon: the state is reachable, but no life reaches it in time.
    (6, 2, 6),
]


def _reached(
    t: NDArray[np.int64], d: NDArray[np.int64], first: int | None
) -> NDArray[np.bool_]:
    if first is None:
        return np.zeros(t.size, dtype=bool)
    return (t >= first) & (d <= t - first)


def _tail_stand_in(horizon: int, k: int, first: int | None) -> tuple[int, int]:
    """Return the cell every unreached cell past the rung takes the place of.

    The first cell past the rung a life reaches, ``(first + K + 1, K + 1)``,
    when that period is inside the horizon; else the grid's first reached
    cell, ``(first, 0)``; else ``(0, 0)``, when no life reaches the state.
    """
    if first is not None and first + k + 1 < horizon:
        return (first + k + 1, k + 1)
    if first is not None and first < horizon:
        return (first, 0)
    return (0, 0)


@pytest.mark.parametrize(("horizon", "k", "first"), GRIDS)
def test_a_reached_cell_sits_where_the_prototype_laid_it(
    horizon: int, k: int | None, first: int | None
) -> None:
    cells = grid_cells(horizon, k, first)
    oracle = grid_layout(horizon, k)
    assert len(cells) == grid_len(horizon, k) == oracle.period.size
    reached = _reached(oracle.period, oracle.months_in, first)
    assert np.array_equal(cells.period[reached], oracle.period[reached])
    assert np.array_equal(cells.months[reached], oracle.months_in[reached])
    assert np.array_equal(cells.entry[reached], oracle.entry_period[reached])


@pytest.mark.parametrize(("horizon", "k", "first"), GRIDS)
def test_a_cell_no_life_reaches_takes_the_place_of_one_a_life_does(
    horizon: int, k: int | None, first: int | None
) -> None:
    cells = grid_cells(horizon, k, first)
    oracle = grid_layout(horizon, k)
    unreached = ~_reached(oracle.period, oracle.months_in, first)
    if first is not None and first < horizon:
        assert _reached(cells.period[unreached], cells.months[unreached], first).all()
        assert (cells.period[unreached] == first).all()
        assert (cells.months[unreached] == 0).all()
    else:
        assert (cells.period[unreached] == 0).all()
        assert (cells.months[unreached] == 0).all()
    assert (cells.period < horizon).all()
    assert np.array_equal(cells.entry, cells.period - cells.months)


@pytest.mark.parametrize(("horizon", "k", "first"), TAILS)
def test_the_cells_past_a_rung_are_every_d_past_k_at_every_t_past_k(
    horizon: int, k: int, first: int | None
) -> None:
    cells = tail_cells(horizon, k, first)
    want = [(t, d) for t in range(k + 1, horizon) for d in range(k + 1, t + 1)]
    assert len(cells) == tail_len(horizon, k) == len(want)
    stand_in = _tail_stand_in(horizon, k, first)
    if first is not None and first < horizon:
        assert stand_in[0] >= first
        assert stand_in[1] <= stand_in[0] - first
    got = list(zip(cells.period.tolist(), cells.months.tolist(), strict=True))
    for (t, d), cell in zip(want, got, strict=True):
        if first is not None and d <= t - first:
            assert cell == (t, d)
        else:
            assert cell == stand_in
    assert (cells.period < horizon).all()
    assert np.array_equal(cells.entry, cells.period - cells.months)


def test_the_tail_lengths_are_the_kernels() -> None:
    assert grid_len(6, None) == 21
    assert grid_len(6, 2) == 18
    assert tail_len(6, 2) == 6
    assert tail_len(3, 2) == 0
    assert tail_len(456, 24) == (456 - 24 - 1) * (456 - 24) // 2


def test_a_state_is_first_reached_at_its_edge_distance_from_the_start() -> None:
    edges = [("active", "disabled"), ("disabled", "dead"), ("active", "dead")]
    states = ["active", "disabled", "dead", "lapsed"]
    assert first_periods(states, edges, "active", seeded=False) == {
        "active": 0,
        "disabled": 1,
        "dead": 1,
        "lapsed": None,
    }


def test_a_clocked_start_is_first_on_its_grid_after_the_shortest_cycle_back() -> None:
    edges = [("active", "disabled"), ("disabled", "active"), ("disabled", "dead")]
    states = ["active", "disabled", "dead"]
    assert first_periods(states, edges, "disabled", seeded=True) == {
        "active": 1,
        "disabled": 2,
        "dead": 1,
    }
    only_out = first_periods(states, [("disabled", "dead")], "disabled", seeded=True)
    assert only_out["disabled"] is None


def test_the_arrays_are_read_only_whole_numbers_laid_out_afresh() -> None:
    """Nothing is kept between calls: a layout outlives no fold that asked for it."""
    cells = grid_cells(60, 24, 1)
    for array in (cells.period, cells.months, cells.entry):
        assert array.dtype == np.int64
        assert not array.flags.writeable
    assert grid_cells(60, 24, 1) is not cells
    assert tail_cells(60, 24, 1) is not tail_cells(60, 24, 1)
