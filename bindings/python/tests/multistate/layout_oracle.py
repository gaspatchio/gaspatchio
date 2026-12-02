# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Where each cell of a months-in-state grid sits, and what it stands for.

The compiled fold in ``gaspatchio.multistate._kernel`` reads a clocked state's
rates and payments as one flat list per policy. The cell order is the
kernel's own (its ``grid_idx``), and the arrays here follow it exactly, over
periods ``t = 0 .. T-1``:

- full clock: period ``t`` holds ``d = 0 .. t``, and cell ``(t, d)`` sits at
  ``t(t+1)/2 + d``, ``T(T+1)/2`` cells in all;
- pooled under ``ultimate_after=K``: period ``t`` holds ``d = 0 .. K``, and
  cell ``(t, d)`` sits at ``t(K+1) + d``, ``T(K+1)`` cells in all. The cell
  ``d = K`` is the pool: every life ``K`` or more months in the state.

A shorter horizon's grid layout is the prefix of a longer one's: the cells
of period ``t`` start at the kernel's grid length for ``t`` periods,
``t(t+1)/2`` or ``t(K+1)``, whatever the horizon. One layout built for the
longest horizon serves every shorter one, sliced to its length.

A life that starts in a clocked state, already ``seed_d`` months in, runs on
a seed lane beside the grid: one cell per period, at ``seed_d + t`` months in
state, capped at ``K`` when pooled.

For every cell the layout gives its period, its months in state and the
period the life entered the state, so a rate read by attained age, by age at
entry or by months on claim can be evaluated cell by cell and handed to the
kernel in the order it reads.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from numpy.typing import NDArray


@dataclass(frozen=True, slots=True, eq=False)
class Layout:
    """The period, months in state and entry period of each cell, in kernel order.

    The three arrays are ``int64``, of one length, and read-only: layouts are
    cached and shared between callers, so none of them can be written through.
    Layouts compare by identity: arrays have no single truth value to
    compare or hash by.

    Attributes:
        period: The period ``t`` of each cell.
        months_in: The months in state ``d`` of each cell; ``K`` at the pooled
            cell.
        entry_period: The period the life entered the state, ``t - d`` clipped
            at 0. At the pooled cell that is ``t - K``, the latest entry that
            reaches the pool. A pooled cell with ``d > t`` cannot be reached
            by a life that entered at period 0 or later; clipping keeps its
            entry period a period the projection has. On the seed lane, -1:
            the life entered before the projection starts.

    """

    period: NDArray[np.int64]
    months_in: NDArray[np.int64]
    entry_period: NDArray[np.int64]


def _check_horizon(horizon: int) -> None:
    """Refuse a negative number of periods."""
    if horizon < 0:
        msg = f"horizon must be 0 or more periods; got {horizon}"
        raise ValueError(msg)


def _check_ultimate_after(ultimate_after: int | None) -> None:
    """Refuse a pooling point below one month; ``None`` is the full clock."""
    if ultimate_after is not None and ultimate_after < 1:
        msg = (
            f"ultimate_after must be 1 or more months; got {ultimate_after}. "
            "Use None for a clock that counts every month in the state."
        )
        raise ValueError(msg)


def _read_only(
    period: NDArray[np.int64],
    months_in: NDArray[np.int64],
    entry_period: NDArray[np.int64],
) -> Layout:
    """Lock the arrays against writes and bundle them."""
    for arr in (period, months_in, entry_period):
        arr.flags.writeable = False
    return Layout(period=period, months_in=months_in, entry_period=entry_period)


@functools.lru_cache(maxsize=32)
def grid_layout(horizon: int, ultimate_after: int | None) -> Layout:
    """Lay out the cells of a clocked state's grid over ``horizon`` periods.

    Args:
        horizon: Number of periods ``T``, 0 or more.
        ultimate_after: ``K``, the months in state from which lives pool into
            one cell, 1 or more; ``None`` for the full clock.

    Returns:
        The layout, ``T(T+1)/2`` cells for the full clock and ``T(K+1)``
        pooled.

    Raises:
        ValueError: If ``horizon`` is negative or ``ultimate_after`` is below 1.

    """
    _check_horizon(horizon)
    _check_ultimate_after(ultimate_after)
    t = np.arange(horizon, dtype=np.int64)
    if ultimate_after is None:
        period = np.repeat(t, t + 1)
        # Period t's cells start at t(t+1)/2, so a cell's offset from there is d.
        cell = np.arange(period.size, dtype=np.int64)
        months_in = cell - period * (period + 1) // 2
    else:
        width = ultimate_after + 1
        period = np.repeat(t, width)
        months_in = np.tile(np.arange(width, dtype=np.int64), horizon)
    entry_period = np.maximum(period - months_in, 0)
    return _read_only(period, months_in, entry_period)


@functools.lru_cache(maxsize=256)
def seed_layout(horizon: int, seed_d: int, ultimate_after: int | None) -> Layout:
    """Lay out the seed lane of a life that starts ``seed_d`` months into a state.

    Args:
        horizon: Number of periods ``T``, 0 or more.
        seed_d: Months in state at ``t = 0``, 0 or more.
        ultimate_after: ``K``, the months in state from which lives pool into
            one cell, 1 or more; ``None`` for the full clock.

    Returns:
        The layout, one cell per period at ``seed_d + t`` months in state
        (capped at ``K`` when pooled), every entry period -1.

    Raises:
        ValueError: If ``horizon`` or ``seed_d`` is negative, or
            ``ultimate_after`` is below 1.

    """
    _check_horizon(horizon)
    if seed_d < 0:
        msg = f"seed_d must be 0 or more months in state; got {seed_d}"
        raise ValueError(msg)
    _check_ultimate_after(ultimate_after)
    period = np.arange(horizon, dtype=np.int64)
    months_in = seed_d + period
    if ultimate_after is not None:
        months_in = np.minimum(months_in, ultimate_after)
    entry_period = np.full(horizon, -1, dtype=np.int64)
    return _read_only(period, months_in, entry_period)
