# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state graph's rates, patterns and values at entry, evaluated on its cells.

A rate out of a clocked state is a function of the period and of the periods a
life has spent in the state (section 17). It is written as an ordinary
operation tree over the frame's columns and two leaves only a state graph has,
``TimeIn`` and ``AtEntry``, and it acts on one value at a time, so it is lowered
once with the cells of a layout posing as the periods of an axis: every existing
lowering then reads ``[B, cells]`` exactly as it reads ``[B, bucket]``.

Three things are particular to the cells. A per-period column is **gathered**
at each cell's period. ``TimeIn`` is the cell's own periods in the state and
``AtEntry`` its value when the life entered. And **a cell a life does not reach
is not a cell of the axis**: the layout puts it at a cell the model defines
(``cell_layout``), so nothing can miss there, and the axis's active mask -- the
one every miss and every check reads -- is the reach mask, cut further by each
policy's own period count, because the arrays are padded to a bucket and a
shorter policy's padded periods are not cells of its grid.

The fold never reads a cell off this axis, and a check raised while a tree is
lowered is held to it, so a refusal is only ever about a cell a life is on.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

import jax.numpy as jnp
import numpy as np

from gaspatchio.engines.format import (
    BinOp,
    Call,
    Col,
    TimeIn,
    WhenThen,
    grid_cells,
    tail_cells,
)
from gaspatchio_jax.checks import current_book, flag, to_the_horizon
from gaspatchio_jax.horizon import Horizon, periods_of, widen
from gaspatchio_jax.typed import DomainRefused, Value, carried_to

if TYPE_CHECKING:
    from collections.abc import Mapping

    import jax

    from gaspatchio.engines.format import AtEntry, CellIndex, OpNode
    from gaspatchio_jax.checks import FlagBook
    from gaspatchio_jax.plan import LoweringContext
    from gaspatchio_jax.typed import Carrier

__all__ = [
    "CellLeaves",
    "CellPlan",
    "axis_of",
    "carrier_of_entry",
    "cell_plan",
    "clock_leaf",
    "gathered",
    "lane_leaves",
    "lane_plan",
    "leaves_on_the_grid",
    "lower_on_cells",
    "own_cells_of",
]

# The clause a state graph's cells are written under.
_SECTION: Final = "17"

# The type a value at entry's cells are held in, by its carrier.
_DTYPE_OF: Final[dict[Carrier, str]] = {
    "f64": "f64",
    "i64": "i64",
    "bool": "bool",
    "code": "str",
    "date": "date",
}


@dataclass(frozen=True, slots=True)
class CellPlan:
    """One state's cells at one bucket's width: static, read on the host.

    Attributes:
        period: ``[cells]``, the period of a per-period list each cell reads.
        months: ``[cells]``, the periods a life has spent in the state.
        entry: ``[cells]``, ``period - months``, the period it entered.
        reached: ``[cells]``, whether a life can stand on the cell at all. A
            cell that is not keeps ``cell_layout``'s fallback in the other
            three, so a rate evaluated there reads only what the model
            defines, and is never read by the fold.
        names_its_count: Whether ``months`` is a cell's own count, which a
            check can report; False where it is not known here (a seed
            lane's is the period plus each life's own seed) or there is none
            (a state with no clock).
        on_a_clock: Whether these cells are a clocked state's, where a tree
            may read only what acts on one value; False for a state with no
            clock, where a tree reads across periods.

    """

    period: np.ndarray
    months: np.ndarray
    entry: np.ndarray
    reached: np.ndarray
    names_its_count: bool = True
    on_a_clock: bool = True

    def __len__(self) -> int:
        """Return the number of cells."""
        return int(self.period.size)


def cell_plan(
    *,
    horizon: int,
    ultimate_after: int | None,
    first: int | None,
    past_the_rung: bool = False,
) -> CellPlan:
    """Return a clocked state's cells over ``horizon`` periods.

    Args:
        horizon: The periods the bucket holds.
        ultimate_after: ``K`` for a clock pooled at ``K``; None for the full
            grid.
        first: The state's first reachable period (``first_periods``).
        past_the_rung: The cells past a rung pooled at ``K``, which the pool
            check alone reads, instead of the grid. Needs ``ultimate_after``.

    Returns:
        The cells, in the fold's order.

    Raises:
        AssertionError: If ``past_the_rung`` is asked of a full grid.

    """
    if not past_the_rung:
        index = grid_cells(horizon, ultimate_after, first)
        place = _grid_place(index, ultimate_after)
        return _planned(index, place, first)
    if ultimate_after is None:  # pragma: no cover -- a defect, not a refusal
        message = "cells past a rung need a clock pooled at a rung"
        raise AssertionError(message)
    index = tail_cells(horizon, ultimate_after, first)
    return _planned(index, _tail_place(index, ultimate_after), first)


def lane_plan(horizon: int) -> CellPlan:
    """Return the seed lane's cells: one per period, each one a life is on."""
    period = np.arange(horizon, dtype=np.int64)
    return CellPlan(
        period=period,
        months=period,
        entry=np.zeros(horizon, dtype=np.int64),
        reached=np.ones(horizon, dtype=bool),
        names_its_count=False,
    )


def _planned(index: CellIndex, place: np.ndarray, first: int | None) -> CellPlan:
    """Return the plan, a cell reached exactly where the layout kept its own place.

    ``cell_layout`` answers each cell's values and not whether it was reached,
    and a fallback holds the values of a cell that is. What tells them apart
    is the position: a reached cell is the cell its period and months name.
    """
    reached = (
        np.zeros(index.period.size, dtype=bool)
        if first is None
        else (index.period >= first)
        & (index.months <= index.period - first)
        & (place == np.arange(index.period.size))
    )
    return CellPlan(index.period, index.months, index.entry, reached)


def _grid_place(index: CellIndex, ultimate_after: int | None) -> np.ndarray:
    """Return the position of each cell's ``(period, months)`` in the grid."""
    t, d = index.period, index.months
    if ultimate_after is None:
        return t * (t + 1) // 2 + d
    return t * (ultimate_after + 1) + d


def _tail_place(index: CellIndex, ultimate_after: int) -> np.ndarray:
    """Return the position of each cell's ``(period, months)`` past the rung.

    A fallback may be a grid cell, ``months`` at or below ``ultimate_after``,
    whose number here means nothing; those are kept off every position.
    """
    k = ultimate_after
    t, d = index.period, index.months
    place = (t - k - 1) * (t - k) // 2 + (d - k - 1)
    return np.where(d > k, place, -1)


@dataclass(frozen=True, slots=True)
class CellLeaves:
    """What a cell tree's two leaves hold, on one layout of cells, per policy.

    Attributes:
        months: ``[B, cells]``, the periods in the state each cell reads.
        entries: The value each ``AtEntry`` holds, ``[B, cells]``.
        plan: The layout these arrays are over.
        axis: The cell axis: which of ``plan``'s cells are a policy's own
            (see :func:`axis_of`). Read by every per-period value on it.
        own_cells: ``[B, cells]``, ``axis.active`` read on the host, so a
            refusal can name a column while a program is being built.
        boundaries: The policies' own boundaries, ``T + 1``: what a
            per-period column a cell reads must hold one value for.
        dates: The values at entry held as a count of days: a date's cells
            are integers to XLA and are not to the vocabulary, so the array's
            own width cannot say which they are.

    """

    months: jax.Array
    entries: Mapping[str, jax.Array]
    plan: CellPlan
    axis: Horizon
    own_cells: np.ndarray
    boundaries: Horizon
    dates: frozenset[str] = frozenset()


def axis_of(plan: CellPlan, periods: Horizon) -> Horizon:
    """Return the axis a layout's cells stand on, for the policies of ``periods``.

    The cell axis poses as a period axis so the existing lowerings can run on
    it. Its active mask is the reach mask cut to each policy's own periods: a
    policy shorter than its bucket does not stand on a cell of a later period,
    and a lookup that misses there -- its key read off padding -- is not a
    miss.

    Args:
        plan: The layout.
        periods: The policies' own period axis, which ``plan`` is padded to.

    Returns:
        An axis over ``len(plan)`` positions.

    """
    period = jnp.asarray(plan.period, dtype=periods.t.dtype)
    active = jnp.asarray(plan.reached)[None, :] & (period[None, :] < periods.t[:, None])
    return Horizon(
        t=active.sum(axis=1).astype(periods.t.dtype),
        bucket=len(plan),
        active=active,
        lengths=own_cells_of(plan, periods).sum(axis=1),
    )


def own_cells_of(plan: CellPlan, periods: Horizon) -> np.ndarray:
    """Return ``[B, cells]``, a layout's cells each policy is on, on the host."""
    return plan.reached[None, :] & (plan.period[None, :] < periods.lengths[:, None])


def leaves_on_the_grid(
    *,
    plan: CellPlan,
    periods: Horizon,
    boundaries: Horizon,
    entries: Mapping[str, Value],
) -> CellLeaves:
    """Return the leaves of a clocked state's grid cells.

    A value at entry is what the entry's tree holds at the cell's entry
    period (gathered there, a one-value-per-policy value spread to the
    cells), so a rate can read what was fixed when the life moved in.

    Args:
        plan: The cells.
        periods: The policies' own period axis.
        boundaries: The policies' own boundaries.
        entries: Each value at entry's value on the frame, by name.

    Returns:
        The leaves.

    """
    rows = periods.t.shape[0]
    axis = axis_of(plan, periods)
    own_cells = own_cells_of(plan, periods)
    # A flag can only be raised gathering a per-period value at entry, and
    # that is the only time a run need be open here.
    book = (
        current_book() if any(one.shape == "list" for one in entries.values()) else None
    )
    first = 0 if book is None else len(book.entries)
    leaves = CellLeaves(
        dates=frozenset(
            name for name, value in entries.items() if value.carrier == "date"
        ),
        months=_spread(jnp.asarray(plan.months, dtype=jnp.int64), rows),
        entries={
            name: gathered(
                value,
                plan.entry,
                axis,
                own_cells=own_cells,
                boundaries=boundaries,
                written=f"the value at entry {name!r}",
            ).array
            if value.shape == "list"
            else jnp.broadcast_to(value.array[:, None], (rows, len(plan)))
            for name, value in entries.items()
        },
        plan=plan,
        axis=axis,
        own_cells=own_cells,
        boundaries=boundaries,
    )
    if book is not None:
        _settled_on_the_cells(book, first, plan)
    return leaves


def _settled_on_the_cells(book: FlagBook, first: int, plan: CellPlan) -> None:
    """Mark every flag raised since ``first`` as over these cells, and settled.

    Held to the cells a life stands on, so a coincidence of shape with the
    reading line's own axes must not read its mask again; and a mask over
    these cells names the cell it caught, not its ordinal.
    """
    cells = (plan.period, plan.months if plan.names_its_count else None)
    for position in range(first, len(book.entries)):
        entry = book.entries[position]
        over_the_cells = entry.mask.shape[1:] == (len(plan),)
        book.entries[position] = replace(
            entry, held=True, cells=cells if over_the_cells else entry.cells
        )


def lane_leaves(  # noqa: PLR0913 -- one argument per thing the lane is
    *,
    plan: CellPlan,
    periods: Horizon,
    boundaries: Horizon,
    seed: jax.Array,
    entries: Mapping[str, jax.Array],
    clock: int | None = None,
    capped: bool = True,
    dates: frozenset[str] = frozenset(),
) -> CellLeaves:
    """Return the leaves of the seed lane: a life that started in the state.

    Its periods in the state are the period plus its seed, held at the rung
    for the fold and left unheld for the pool check, which reads the cells
    past the rung. An ``AtEntry`` on the lane is the seeded value.

    Args:
        plan: The lane (:func:`lane_plan`).
        periods: The policies' own period axis.
        boundaries: The policies' own boundaries.
        seed: ``[B]``, the periods each life has already been in the state.
        entries: ``[B]``, each value at entry's seeded value, by name.
        clock: ``K`` for a clock pooled at ``K``; None for the full grid.
        capped: Whether to hold the count at ``K``.
        dates: The seeded values held as a count of days.

    Returns:
        The leaves.

    """
    rows = periods.t.shape[0]
    months = _spread(jnp.asarray(plan.period, dtype=jnp.int64), rows) + seed[:, None]
    held = months if clock is None or not capped else jnp.minimum(months, clock)
    return CellLeaves(
        months=held.astype(jnp.int64),
        entries={
            name: jnp.broadcast_to(value[:, None], (rows, len(plan)))
            for name, value in entries.items()
        },
        plan=plan,
        axis=axis_of(plan, periods),
        own_cells=own_cells_of(plan, periods),
        boundaries=boundaries,
        dates=dates,
    )


def _spread(row: jax.Array, rows: int) -> jax.Array:
    """Return one row of a layout repeated for every policy."""
    return jnp.broadcast_to(row[None, :], (rows, row.shape[0]))


def gathered(  # noqa: PLR0913 -- one argument per thing a gather reads
    value: Value,
    periods: np.ndarray,
    axis: Horizon,
    *,
    own_cells: np.ndarray,
    boundaries: Horizon,
    written: str,
    on_a_clock: bool = False,
) -> Value:
    """Return one per-period value at the periods a layout's cells read.

    A one-value-per-policy value is its own answer at every cell, so only a
    per-period one gathers. It must hold one value for every boundary of the
    projection a policy is on cells of: read by position, a list of another
    length puts one projection's values in another's periods. A policy not on
    any of these cells does not read it, and is not held to it.

    Args:
        value: The column, on its own period axis.
        periods: ``[cells]``, the period each cell reads.
        axis: The cell axis the answer stands on.
        own_cells: ``[B, cells]``, the cells each policy is on.
        boundaries: The policies' own boundaries, ``T + 1``.
        written: What the model calls the value, for a refusal.
        on_a_clock: Whether the reading tree is on a clocked state's grid, where
            a list's mean is refused, so a refusal's advice is a column first.

    Returns:
        The value on ``axis``.

    """
    if value.shape != "list":
        return value
    held = periods_of(value)
    _refuse_another_length(held, boundaries, own_cells, written, on_a_clock=on_a_clock)
    # A later batch can reuse this program with other counts, so the arrays
    # say it too: a refusal above is decided once, per compilation.
    flag(
        "state_graph.length",
        axis.active.any(axis=1) & (held.t != boundaries.t),
        where=written,
    )
    index = jnp.asarray(periods, dtype=jnp.int32)[None, :]
    needed = int(periods.max()) + 1 if periods.size else 0
    index = jnp.broadcast_to(index, (value.array.shape[0], periods.size))
    return Value(
        _taken(value.array, index, needed),
        value.carrier,
        "list",
        value.dtype,
        axis,
        None if value.unknown is None else _taken(value.unknown, index, needed),
    )


def _refuse_another_length(
    held: Horizon,
    boundaries: Horizon,
    own_cells: np.ndarray,
    written: str,
    *,
    on_a_clock: bool,
) -> None:
    """Refuse a list a policy reads that does not hold one value per boundary.

    Raises:
        DomainRefused: Naming the column and the two counts.

    """
    other = own_cells.any(axis=1) & (held.lengths != boundaries.lengths)
    policies = np.flatnonzero(other)
    if not policies.size:
        return
    first = int(policies[0])
    reduce = (
        "build the value the basis takes from it as a column of the frame first, "
        "af.<name> = <the list>.list.mean() or .list.get(0), say, and read "
        "that column where the list is read"
        if on_a_clock
        else "write where it is read the value the basis takes from it, "
        ".list.mean() or .list.get(0), say, and the list is read whole, "
        "whatever its length"
    )
    raise DomainRefused(
        what=(
            f"{written} holds {int(held.lengths[first])} values for a policy whose "
            f"projection lays {int(boundaries.lengths[first])} boundaries, and a "
            "state graph reads a per-period column period by period, one value "
            "per boundary: a list of another length would put one projection's "
            "values in another's periods"
        ),
        move=(
            "if it was built for another projection, build it again after "
            "af.projection.set(...), or project a fresh frame and build it there; "
            f"if it holds something other than a value per period, {reduce}"
        ),
        clause=_SECTION,
        count=int(policies.size),
    )


def _taken(cells: jax.Array, index: jax.Array, needed: int) -> jax.Array:
    """Return ``cells`` at ``index``, widened first if it stands on a narrower axis."""
    return jnp.take_along_axis(widen(cells, needed), index, axis=1)


def clock_leaf(node: TimeIn | AtEntry, cells: CellLeaves | None) -> Value:
    """Return what a clock leaf holds on the cells being read.

    Raises:
        DomainRefused: Outside a cell tree, by name, or for a value at entry
            the state this cell tree reads does not declare.

    """
    if isinstance(node, TimeIn):
        if cells is None:
            written = f"g.time_in({node.state!r})"
            raise _outside(written)
        return Value(cells.months, "i64", "list", "list[i64]", cells.axis)
    if cells is None:
        written = f"g.at_entry(..., name={node.name!r})"
        raise _outside(written)
    held = cells.entries.get(node.name)
    if held is None:
        raise DomainRefused(
            what=(
                f"this state's rate reads the value at entry {node.name!r}, "
                "which the state does not declare"
            ),
            move=(
                f"declare it with g.at_entry(state, expr, name={node.name!r}) "
                "on the state this rate is written in"
            ),
            clause=_SECTION,
        )
    carrier = carrier_of_entry(held, is_date=node.name in cells.dates)
    return Value(held, carrier, "list", f"list[{_DTYPE_OF[carrier]}]", cells.axis)


def carrier_of_entry(held: jax.Array, *, is_date: bool = False) -> Carrier:
    """Return the carrier a value at entry's cells are held in."""
    if is_date:
        return "date"
    if held.dtype == jnp.bool_:
        return "bool"
    if jnp.issubdtype(held.dtype, jnp.floating):
        return "f64"
    if held.dtype == jnp.int32:
        return "code"
    return "i64"


def _outside(written: str) -> DomainRefused:
    """Return the refusal of a clock leaf read where no cell exists."""
    return DomainRefused(
        what=(
            f"{written} is read only inside a rate, pattern or value at entry "
            "of a state graph"
        ),
        move=(
            "move it into the rate, the payment's pattern or the g.at_entry(...) "
            "expression of the state it is the time in"
        ),
        clause=_SECTION,
    )


def reads_a_period_column(tree: OpNode, read_dtypes: Mapping[str, str]) -> bool:
    """Return whether a tree reads a column holding a value per period.

    Every value on a state graph's cells stands on the cell axis, but only a
    per-period column was gathered there from one value for every period. The
    operations whose clause states one value per policy read a value fixed at
    entry, or a one-value-per-policy column, as that one value at each cell,
    and refuse a tree that read a per-period column: the producer does the same.
    """
    stack = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, Col):
            if read_dtypes.get(node.name, "").startswith("list["):
                return True
        elif isinstance(node, Call):
            stack.extend(node.args)
        elif isinstance(node, BinOp):
            stack.extend((node.left, node.right))
        elif isinstance(node, WhenThen):
            stack.extend((node.cond, node.then, node.otherwise))
    return False


def lower_on_cells(tree: OpNode, cells: CellLeaves, ctx: LoweringContext) -> jax.Array:
    """Return a state graph's rate, pattern or value at entry at every cell.

    The binding is set on ``ctx`` for the duration of this one tree, so
    ``TimeIn`` and ``AtEntry`` answer from it and a per-period column is
    gathered at the cells' periods; everything else is lowered as it always
    is. Every check the tree raises is held to the cells a policy is on.

    Args:
        tree: The rate, pattern or value at entry, as declared.
        cells: What its leaves and columns hold on these cells.
        ctx: The state graph's node, whose columns the tree reads.

    Returns:
        ``[B, cells]`` of doubles, the type the fold reads: a comparison is
        its 1.0/0.0 indicator and a one-value-per-policy value is spread to
        the cells.

    """
    book = current_book()
    first = len(book.entries)
    ctx.cells = cells
    try:
        value = carried_to(ctx.lower(tree), "f64", clause=_SECTION)
    finally:
        ctx.cells = None
    to_the_horizon(book, first, (cells.axis.active,))
    _settled_on_the_cells(book, first, cells.plan)
    return (
        value.array
        if value.shape == "list"
        else jnp.broadcast_to(
            value.array[:, None], (value.array.shape[0], len(cells.plan))
        )
    )
