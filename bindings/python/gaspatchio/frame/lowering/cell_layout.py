# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Where a clocked state's cells sit in the fold's layout, and which a life can reach.

The state-graph fold (``core/src/polars_functions/multistate_clock.rs``) reads
each per-cell input of a clocked state as one list per policy in grid layout:
period by period, and within a period by the periods the life has spent in the
state (months on a monthly projection). The full grid holds ``t + 1`` cells at
period ``t``, ``T(T+1)/2`` over ``T`` periods; a clock pooled at ``K`` holds
``K + 1``, ``T(K+1)``, its last cell the rung every life ``K`` or more periods
in shares. An unclocked state, and the seed lane of a life that starts in a
clocked state, hold one value per period.

The arrays here say, per cell, which period of a per-period list holds its
values (``period``), how many periods the life has been in the state
(``months``, which are months only on a monthly projection), and which period
it entered (``entry``, ``t - d``; on a pooled rung ``t - K``, the latest entry
that reaches it). The pooled check reads a second set: the cells
past a rung pooled at ``K`` -- ``d = K+1 ..= t`` at each period ``t > K`` --
where every rate must equal the rung's.

A cell no life can reach -- before the state is first reachable from where the
lives start, or longer in the state than it has been reachable -- takes the
place of one a life does reach, so a rate evaluated there reads only values the
model defines. The fold never reads it (section 17: what a cell no life can
reach holds is never read). Where no cell is reached at all -- a state no life
reaches, or reaches only after a policy's last period -- the fold evaluates no
rate on the state's cells (``state_graph_fold``), so their places count cells
and nothing more.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from collections.abc import Iterable

    from numpy.typing import NDArray


@dataclass(frozen=True, slots=True, eq=False)
class CellIndex:
    """Each cell's period, periods in the state and entry period, in the fold's order.

    Every array is read-only ``int64``, one value per cell.
    """

    period: NDArray[np.int64]
    months: NDArray[np.int64]
    entry: NDArray[np.int64]

    def __len__(self) -> int:
        """Return the number of cells."""
        return int(self.period.size)


def first_periods(
    states: Iterable[str],
    edges: Iterable[tuple[str, str]],
    given: str,
    *,
    seeded: bool,
) -> dict[str, int | None]:
    """Return the first period a life can be on each state's grid; ``None`` for never.

    A state is first reached at its edge distance from ``given``. A clocked
    ``given`` holds its life on the seed lane, so its grid is first reached by
    a life that leaves and comes back, over the shortest cycle through it. The
    fold reaches cells the same way.

    Args:
        states: The product's states.
        edges: Its moves, ``(from, to)``, in the order they were declared.
        given: The state every life starts in.
        seeded: Whether ``given`` carries a clock.

    Returns:
        Each state's first period on its grid, or ``None`` when no life
        reaches it.

    """
    moves = tuple(edges)
    reached = {given: 0}
    queue = deque([given])
    while queue:
        src = queue.popleft()
        for move_src, move_dst in moves:
            if move_src == src and move_dst not in reached:
                reached[move_dst] = reached[src] + 1
                queue.append(move_dst)
    first: dict[str, int | None] = {state: reached.get(state) for state in states}
    if seeded:
        back = [
            at + 1
            for src, dst in moves
            if dst == given and (at := first[src]) is not None
        ]
        first[given] = min(back, default=None)
    return first


def grid_len(horizon: int, ultimate_after: int | None) -> int:
    """Return the cells a clocked state's grid holds over ``horizon`` periods."""
    if ultimate_after is None:
        return horizon * (horizon + 1) // 2
    return horizon * (ultimate_after + 1)


def tail_len(horizon: int, ultimate_after: int) -> int:
    """Return the cells past a rung pooled at ``ultimate_after``.

    Over ``horizon`` periods: ``(T-K-1)(T-K)/2``, none when ``T <= K + 1``.
    """
    past = horizon - ultimate_after - 1
    return past * (past + 1) // 2 if past > 0 else 0


def grid_cells(
    horizon: int, ultimate_after: int | None, first: int | None
) -> CellIndex:
    """Return a clocked state's grid cells over ``horizon`` periods.

    A cell ``(t, d)`` a life can reach -- ``t >= first`` and ``d <= t - first``
    -- keeps its place. Every other cell takes the place of ``(first, 0)``, the
    first cell a life reaches, or of ``(0, 0)`` when no cell is reached within
    the horizon.

    Args:
        horizon: The periods ``T`` the policy runs.
        ultimate_after: ``K`` for a clock pooled at ``K``; ``None`` for the
            full grid.
        first: The state's first reachable period (see ``first_periods``).

    Returns:
        The cells, in the fold's order.

    """
    periods = np.arange(horizon, dtype=np.int64)
    if ultimate_after is None:
        widths = periods + 1
        t = np.repeat(periods, widths)
        d = np.arange(t.size, dtype=np.int64) - np.repeat(
            np.cumsum(widths) - widths, widths
        )
    else:
        t = np.repeat(periods, ultimate_after + 1)
        d = np.tile(np.arange(ultimate_after + 1, dtype=np.int64), horizon)
    fallback = (first, 0) if first is not None and first < horizon else (0, 0)
    return _cells(t, d, first, fallback)


def tail_cells(horizon: int, ultimate_after: int, first: int | None) -> CellIndex:
    """Return the cells past a rung pooled at ``ultimate_after``, for the pooled check.

    Cell ``(t, d)``, ``d = K+1 ..= t`` at each period ``t > K``, in the
    kernel's order. A cell a life can reach keeps its place; every other takes
    the place of the first cell past the rung a life reaches,
    ``(first + K + 1, K + 1)``, or of the grid's first reached cell when no
    life reaches past the rung within the horizon.

    Args:
        horizon: The periods ``T`` the policy runs.
        ultimate_after: ``K``, where the clock pools.
        first: The state's first reachable period (see ``first_periods``).

    Returns:
        The cells past the rung, in the fold's order.

    """
    k = ultimate_after
    periods = np.arange(k + 1, max(horizon, k + 1), dtype=np.int64)
    widths = periods - k
    t = np.repeat(periods, widths)
    d = (
        np.arange(t.size, dtype=np.int64)
        - np.repeat(np.cumsum(widths) - widths, widths)
        + (k + 1)
    )
    if first is not None and first + k + 1 < horizon:
        fallback = (first + k + 1, k + 1)
    elif first is not None and first < horizon:
        fallback = (first, 0)
    else:
        fallback = (0, 0)
    return _cells(t, d, first, fallback)


def _cells(
    t: NDArray[np.int64],
    d: NDArray[np.int64],
    first: int | None,
    fallback: tuple[int, int],
) -> CellIndex:
    """Return ``(t, d)`` as cells, each one no life reaches put at ``fallback``."""
    if first is None:
        reached = np.zeros(t.size, dtype=bool)
    else:
        reached = (t >= first) & (d <= t - first)
    period = np.where(reached, t, fallback[0]).astype(np.int64)
    months = np.where(reached, d, fallback[1]).astype(np.int64)
    entry = (period - months).astype(np.int64)
    for array in (period, months, entry):
        array.setflags(write=False)
    return CellIndex(period=period, months=months, entry=entry)
