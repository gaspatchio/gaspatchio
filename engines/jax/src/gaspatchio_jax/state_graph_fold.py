# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state graph's fold, as scans: the lives forward, a payment's value back.

The arithmetic is the core kernel's, and on the CPU it is held to it bit for
bit. A clocked state's cells are dense ``[T_b, W]`` arrays, padded to a bucket;
the static reach of each state and each policy's own period count mask every
operand before it is used, so a value at a cell no life stands on -- a NaN, a
padded period -- is never read.

Three things make the bits the kernel's, and removing any one moves them:

- every sum across cells is a left fold from +0.0 in the kernel's order, and
  never the reduction XLA would pick;
- every product feeding an add passes through an optimization barrier, or
  XLA's CPU backend fuses ``c + a * b`` into one multiply-add, rounded once;
- every +0.0 added is a zero XLA cannot see, or it simplifies ``0.0 + y`` to
  ``y`` and keeps a -0.0 that an IEEE add would turn to +0.0.

On every other platform the body is free to fuse and to sum pairwise: agreement
there is the published band, not the bits. The opaque zero stays either way, so
that a signed zero is published on neither.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Any, Final, Literal, NamedTuple, cast

import jax
import jax.numpy as jnp
import numpy as np
from jax import lax

from gaspatchio.engines.format import first_periods

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from gaspatchio_jax.cells import CellPlan

__all__ = [
    "CHECKS",
    "STAY_TOLERANCE",
    "FoldInputs",
    "FoldOutputs",
    "KernelPayment",
    "Product",
    "as_probabilities",
    "discount_factors",
    "fold",
    "is_a_chance",
    "past_cells_failed",
    "past_lane_failed",
    "product_of",
    "reach_of",
    "unguarded",
    "width_of",
]

# What the flags of a row say, by their position.
CHECKS: Final[tuple[str, ...]] = ("probability", "exits", "pool")
# How far below zero a stay may lie before the exits are said to sum past 1:
# exits that sum to 1 can leave -1e-17 by rounding alone.
STAY_TOLERANCE: Final = 1e-12
# How far a value past a pooled rung may lie from the rung's.
_POOL_TOLERANCE: Final = 1e-15
_MONTHS_PER_YEAR: Final = 12.0
_MONTHS_OF: Final[Mapping[str, int]] = {
    "monthly": 1,
    "quarterly": 3,
    "semi-annual": 6,
    "annual": 12,
}

# Typed for strict checking: jax leaves ``optimization_barrier`` unannotated.
_BARRIER: Final[Callable[[jax.Array], jax.Array]] = lax.optimization_barrier

type Timing = Literal["beginning_of_period", "end_of_period", "mid_period"]
type EdgeKind = Literal["probability", "intensity"]
type Edge = tuple[str, str]


@dataclass(frozen=True, slots=True)
class KernelPayment:
    """One payment as the fold values it: a stream in one state, or on one move.

    Attributes:
        name: The stream's name.
        state: The state the lives pay in: the payment's state, or the move's
            source.
        move: ``(from, to)``, or None for a payment while in a state.
        timing: When a payment in a state is made in the period.

    """

    name: str
    state: str
    move: Edge | None
    timing: Timing


@dataclass(frozen=True, slots=True)
class Product:
    """A product's structure, as the fold reads it.

    Attributes:
        name: The product's name.
        states: In declaration order.
        clocks: ``ultimate_after`` by clocked state, None for the full grid; a
            state absent from it keeps no clock.
        edges: Sorted by ``(from, to)`` state names, the kernel's order.
        kinds: By source state, whether its exits are probabilities or
            intensities.
        payments: The streams by name, a stream on several moves as one kernel
            payment per move in ``(from, to)`` order.
        entries: The names of the values fixed on entry, as the payload writes
            them.
        period_years: A period's length in years; NaN where the frequency
            states none (weekly and daily).

    """

    name: str
    states: tuple[str, ...]
    clocks: Mapping[str, int | None]
    edges: tuple[Edge, ...]
    kinds: Mapping[str, EdgeKind]
    payments: tuple[KernelPayment, ...]
    entries: tuple[str, ...]
    period_years: float


@dataclass(frozen=True, slots=True)
class FoldInputs:
    """One valuation of one product's rates and patterns, laid on the grids.

    Attributes:
        probabilities: Per edge, ``[B, T_b, W_s]``.
        lane: Per edge out of a seeded ``given``, ``[B, T_b]``.
        patterns: Per kernel payment: ``[B, T_b, W_s]`` for a payment in a
            state, ``[B, T_b]`` on a move.
        discount: ``[B, T_b]``, one factor per period.
        seed: ``[B]``, the periods each life has already been in ``given``.
        periods: ``[B]``, each policy's own period count.
        plans: Each clocked state's cells at ``T_b``.
        given: The state every life starts in.
        lane_patterns: Per kernel payment in a seeded ``given``, ``[B, T_b]``.
        past_probabilities: Per edge out of a pooled state, its value at the
            cells past the rung, ``[B, tail]``, for the pool check.
        past_lane: Per edge out of a seeded pooled ``given``, the lane's value
            at its uncapped count, ``[B, T_b]``.
        past_patterns: As ``past_probabilities``, per payment in a pooled state.
        past_lane_patterns: As ``past_lane``, per payment in a seeded pooled
            ``given``.
        past_plans: Each pooled state's cells past the rung, read by the pool
            check alone.

    """

    probabilities: Mapping[Edge, jax.Array]
    lane: Mapping[Edge, jax.Array]
    patterns: Mapping[int, jax.Array]
    discount: jax.Array
    seed: jax.Array
    periods: jax.Array
    plans: Mapping[str, CellPlan]
    given: str
    lane_patterns: Mapping[int, jax.Array] = field(default_factory=dict)
    past_probabilities: Mapping[Edge, jax.Array] = field(default_factory=dict)
    past_lane: Mapping[Edge, jax.Array] = field(default_factory=dict)
    past_patterns: Mapping[int, jax.Array] = field(default_factory=dict)
    past_lane_patterns: Mapping[int, jax.Array] = field(default_factory=dict)
    past_plans: Mapping[str, CellPlan] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class FoldOutputs:
    """What a fold answers, every per-period output ``[B, T_b + 1]``.

    Attributes:
        occupancy: By state name, the expected lives at each boundary.
        cash: By kernel payment, each period's cash; 0.0 at a row's last
            boundary and past it.
        held: By ``(payment, state)``, the reserve held at each boundary.
        value0: By kernel payment, ``[B]``, the value at the start.
        flags: ``[B, len(CHECKS)]``, which check each row failed.

    """

    occupancy: Mapping[str, jax.Array]
    cash: Mapping[int, jax.Array]
    held: Mapping[tuple[int, str], jax.Array]
    value0: Mapping[int, jax.Array]
    flags: jax.Array


def product_of(payload: Mapping[str, object]) -> Product:
    """Return a product's structure from its section 17 payload.

    Args:
        payload: The ``state_graph`` node's payload.

    Returns:
        The product, its edges and payments in the kernel's order.

    """
    held = cast("Mapping[str, Any]", payload)
    transitions = held["transitions"]
    return Product(
        name=held["name"],
        states=tuple(held["states"]),
        clocks={
            state: clock["ultimate_after"] for state, clock in held["clocks"].items()
        },
        edges=tuple(sorted((move["from"], move["to"]) for move in transitions)),
        kinds={
            move["from"]: "intensity" if "intensity" in move else "probability"
            for move in transitions
        },
        payments=_payments_of(held["payments"]),
        entries=tuple(entry["name"] for entry in held["entries"]),
        period_years=_period_years(held["time_axis"]),
    )


def _payments_of(streams: list[dict[str, Any]]) -> tuple[KernelPayment, ...]:
    """Return each stream as the kernel values it: by name, moves in order."""
    parts: list[KernelPayment] = []
    for stream in sorted(streams, key=lambda paid: paid["name"]):
        if "while_in" in stream:
            parts.append(
                KernelPayment(
                    stream["name"], stream["while_in"], None, stream["timing"]
                )
            )
            continue
        for src, dst in sorted((move["from"], move["to"]) for move in stream["on"]):
            parts.append(
                KernelPayment(stream["name"], src, (src, dst), stream["timing"])
            )
    return tuple(parts)


def _period_years(axis: Mapping[str, Any]) -> float:
    """Return one period's length in years; NaN where the axis states none."""
    frequency: str | None = axis.get("frequency")
    if frequency is not None:
        months = _MONTHS_OF.get(frequency)
        return math.nan if months is None else months / _MONTHS_PER_YEAR
    if (step := axis.get("step_years")) is not None:
        return float(step)
    return 1.0 / float(axis["steps_per_year"])


def as_probabilities(
    forces: Mapping[Edge, jax.Array], product: Product
) -> Mapping[Edge, jax.Array]:
    """Return each exit's per-period probability, a force converted.

    Exits from one state share its lives. With ``H`` the state's total annual
    force and ``h`` a period in years, an exit at force ``f`` takes
    ``(1 - exp(-h H)) / H * f``, and its own force where ``H`` is 0: the core's
    conversion, operation for operation. A probability is left as it stands.

    Args:
        forces: Per edge, the rate at each cell; a state's exits are given
            together, its forces read in the product's edge order.
        product: Which states' exits are forces, and a period's length.

    Returns:
        Per edge in ``forces``, its probability at each cell.

    """
    totals = _total_forces(forces, product)
    return {
        edge: (
            _converted(rate, totals[edge[0]], product.period_years)
            if product.kinds[edge[0]] == "intensity"
            else rate
        )
        for edge, rate in forces.items()
    }


def _total_forces(
    forces: Mapping[Edge, jax.Array], product: Product
) -> dict[str, jax.Array]:
    """Return each state's total force, its exits added left to right."""
    read = {source for source, _ in forces}
    totals: dict[str, jax.Array] = {}
    for edge in product.edges:
        source = edge[0]
        if source not in read or product.kinds[source] != "intensity":
            continue
        force = forces[edge]
        totals[source] = totals[source] + force if source in totals else force
    return totals


def _converted(force: jax.Array, total: jax.Array, years: float) -> jax.Array:
    """Return an exit's probability from its own force and its state's total."""
    share = ((1.0 - jnp.exp((-years) * total)) / total) * force
    return jnp.where(total == 0.0, force, share)


def discount_factors(
    kind: Literal["none", "rate", "curve"],
    value: jax.Array,
    *,
    period_years: float,
    bucket: int,
) -> jax.Array:
    """Return the one-period factors a fold discounts back on, ``[B, T_b]``.

    Args:
        kind: ``none``, ``value`` read only for how many policies there are; a
            ``rate``, one annual effective rate per policy; or a ``curve``, its
            discount factor at each boundary of the projection.
        value: ``[B]`` for ``none`` or a ``rate``, ``[B, T_b + 1]`` for a
            ``curve``. Range checks on it are the core's, at inspection.
        period_years: A period's length in years, which a rate is read on.
        bucket: How many periods to lay.

    Returns:
        A factor per policy and period. A rate discounts every period alike; a
        Curve discounts period ``k`` by ``DF(t_k+1) / DF(t_k)``, the first
        boundary read as 1.

    """
    if kind == "none":
        return jnp.ones((value.shape[0], bucket))
    if kind == "rate":
        # An exponent XLA can see is rewritten: x ** -1.0, an annual period's,
        # becomes 1.0 / x, which rounds other than the power the core calls.
        exponent = _BARRIER(jnp.asarray(-period_years))
        factor = (1.0 + value) ** exponent
        return jnp.broadcast_to(factor[:, None], (factor.shape[0], bucket))
    from_one = value.at[:, 0].set(1.0)
    return from_one[:, 1 : bucket + 1] / from_one[:, :bucket]


def width_of(clock: int | None, *, bucket: int, clocked: bool) -> int:
    """Return the cells one state holds across its count, at ``bucket`` periods.

    A rung below the bucket pools at it; a rung at or past the bucket can
    never be reached there, so the state keeps its full count.

    Args:
        clock: ``ultimate_after``; None for the full grid.
        bucket: The periods the arrays hold.
        clocked: Whether the state keeps a clock at all.

    Returns:
        One cell for a state with no clock; otherwise ``K + 1`` or ``T_b + 1``.

    """
    if not clocked:
        return 1
    return bucket + 1 if clock is None or clock >= bucket else clock + 1


class _Paid(NamedTuple):
    """Where a kernel payment is paid, by state and edge position."""

    state: int
    edge: int | None
    timing: Timing


@dataclass(frozen=True, slots=True, eq=False)
class _Layout:
    """A product, its starting state and its bucket: everything static.

    ``rungs`` holds, per state, the rung its stay is merged into, or None
    where it is not pooled at this width. ``reach`` is ``[T_b, W_s]``, the
    cells a life stands on at each period.
    """

    states: tuple[str, ...]
    horizon: int
    widths: tuple[int, ...]
    clocked: tuple[bool, ...]
    rungs: tuple[int | None, ...]
    edges: tuple[tuple[int, int], ...]
    out: tuple[tuple[int, ...], ...]
    given: int
    seeded: bool
    paid: tuple[_Paid, ...]
    reach: tuple[np.ndarray, ...]


def _layout_of(inputs: FoldInputs, product: Product) -> _Layout:
    """Return what is static about this fold, read on the host."""
    index = {state: i for i, state in enumerate(product.states)}
    horizon = int(inputs.discount.shape[1])
    seeded = inputs.given in product.clocks
    first = first_periods(product.states, product.edges, inputs.given, seeded=seeded)
    widths = tuple(
        width_of(
            product.clocks.get(state), bucket=horizon, clocked=state in product.clocks
        )
        for state in product.states
    )
    edges = tuple((index[src], index[dst]) for src, dst in product.edges)
    moves = {edge: e for e, edge in enumerate(product.edges)}
    return _Layout(
        states=product.states,
        horizon=horizon,
        widths=widths,
        clocked=tuple(state in product.clocks for state in product.states),
        rungs=tuple(
            None
            if width == horizon + 1 or state not in product.clocks
            else product.clocks[state]
            for state, width in zip(product.states, widths, strict=True)
        ),
        edges=edges,
        out=tuple(
            tuple(e for e, (src, _) in enumerate(edges) if src == s)
            for s in range(len(product.states))
        ),
        given=index[inputs.given],
        seeded=seeded,
        paid=tuple(
            _Paid(
                index[part.state],
                None if part.move is None else moves[part.move],
                part.timing,
            )
            for part in product.payments
        ),
        reach=tuple(
            reach_of(
                inputs.plans[state] if state in product.clocks else None,
                first[state],
                horizon,
                width,
            )
            for state, width in zip(product.states, widths, strict=True)
        ),
    )


def reach_of(
    plan: CellPlan | None, first: int | None, horizon: int, width: int
) -> np.ndarray:
    """Return ``[T_b, W]``: the cells a life stands on at each period."""
    reach = np.zeros((horizon, width), dtype=bool)
    if plan is None:
        if first is not None:
            reach[first:, 0] = True
        return reach
    reach[plan.period[plan.reached], plan.months[plan.reached]] = True
    return reach


class _Arrays(NamedTuple):
    """One batch's operands, by edge position, as a pytree."""

    rates: dict[int, jax.Array]
    lane: dict[int, jax.Array]
    patterns: dict[int, jax.Array]
    lane_patterns: dict[int, jax.Array]
    discount: jax.Array
    periods: jax.Array


def _arrays_of(inputs: FoldInputs, layout: _Layout, product: Product) -> _Arrays:
    """Return the fold's array operands, with edges keyed by their position."""
    return _Arrays(
        rates={e: inputs.probabilities[edge] for e, edge in enumerate(product.edges)},
        lane={
            e: inputs.lane[edge]
            for e, edge in enumerate(product.edges)
            if layout.seeded and layout.edges[e][0] == layout.given
        },
        patterns=dict(inputs.patterns),
        lane_patterns=dict(inputs.lane_patterns),
        discount=inputs.discount,
        periods=inputs.periods,
    )


class _Arithmetic(NamedTuple):
    """The two operations whose order is the fold's bits, and its zero."""

    times: Callable[[jax.Array, jax.Array], jax.Array]
    across: Callable[[jax.Array, jax.Array], jax.Array]
    zero: jax.Array


def _held_apart(left: jax.Array, right: jax.Array) -> jax.Array:
    """Return a product no add may be fused with."""
    return _BARRIER(left * right)


def _left_fold(cells: jax.Array, start: jax.Array) -> jax.Array:
    """Return ``start`` plus each element of ``cells`` along axis 0, in order."""

    def add(total: jax.Array, cell: jax.Array) -> tuple[jax.Array, None]:
        return total + _BARRIER(cell), None

    return lax.scan(add, start, cells)[0]


def _fused(left: jax.Array, right: jax.Array) -> jax.Array:
    """Return a product the compiler may fuse into the add reading it."""
    return left * right


def _pairwise(cells: jax.Array, start: jax.Array) -> jax.Array:
    """Return ``start`` plus the compiler's own reduction of ``cells`` along axis 0."""
    return start + jnp.sum(cells, axis=0)


def _guarded_arithmetic(zero: jax.Array) -> _Arithmetic:
    """Return the arithmetic that reproduces the kernel's bits."""
    return _Arithmetic(_held_apart, _left_fold, zero)


def _unguarded_arithmetic(zero: jax.Array) -> _Arithmetic:
    """Return the arithmetic free to fuse and to sum pairwise."""
    return _Arithmetic(_fused, _pairwise, zero)


class _Laid(NamedTuple):
    """One row's operands, read only where a life stands, per period.

    ``open`` is ``[T_b, W_s]``: reached and inside the row's own periods; a
    closed cell's operand is +0.0, so nothing past it can leak a NaN.
    ``active`` is ``[T_b]``, whether the period is the row's own.
    """

    rates: dict[int, jax.Array]
    lane_rates: dict[int, jax.Array]
    stays: tuple[jax.Array, ...]
    lane_stay: jax.Array
    open: tuple[jax.Array, ...]
    active: jax.Array
    discount: jax.Array
    patterns: dict[int, jax.Array]
    lane_patterns: dict[int, jax.Array]


def _laid(row: _Arrays, layout: _Layout) -> _Laid:
    """Return ``row``'s operands masked to the cells each row can read."""
    active = jnp.arange(layout.horizon) < row.periods
    opened = tuple(jnp.asarray(reach) & active[:, None] for reach in layout.reach)
    rates = {
        e: jnp.where(opened[layout.edges[e][0]], rate, 0.0)
        for e, rate in row.rates.items()
    }
    lane_rates = {e: jnp.where(active, rate, 0.0) for e, rate in row.lane.items()}
    return _Laid(
        rates=rates,
        lane_rates=lane_rates,
        stays=_stays(rates, layout),
        lane_stay=_lane_stay(lane_rates, layout, active),
        open=opened,
        active=active,
        discount=jnp.where(active, row.discount, 0.0),
        patterns={
            p: _opened_pattern(pattern, layout.paid[p], opened, active, layout)
            for p, pattern in row.patterns.items()
        },
        lane_patterns={
            p: jnp.where(active, pattern, 0.0)
            for p, pattern in row.lane_patterns.items()
        },
    )


def _stays(rates: Mapping[int, jax.Array], layout: _Layout) -> tuple[jax.Array, ...]:
    """Return, per state, ``((1 - p1) - p2) ...`` over its exits in edge order."""
    stays = []
    for s, width in enumerate(layout.widths):
        stay = jnp.ones((layout.horizon, width))
        for e in layout.out[s]:
            stay = stay - rates[e]
        stays.append(stay)
    return tuple(stays)


def _lane_stay(
    rates: Mapping[int, jax.Array], layout: _Layout, active: jax.Array
) -> jax.Array:
    """Return the seed lane's ``[T_b]`` stay; ones where no life starts there."""
    stay = jnp.ones_like(active, dtype=jnp.float64)
    if layout.seeded:
        for e in layout.out[layout.given]:
            stay = stay - rates[e]
    return stay


def _opened_pattern(
    pattern: jax.Array,
    paid: _Paid,
    opened: tuple[jax.Array, ...],
    active: jax.Array,
    layout: _Layout,
) -> jax.Array:
    """Return a payment's pattern, read only at the cells or periods it pays on."""
    if paid.edge is None:
        return jnp.where(opened[paid.state], pattern, 0.0)
    src = layout.edges[paid.edge][0]
    moving = opened[src].any(axis=1)
    if layout.seeded and src == layout.given:
        moving = moving | active
    return jnp.where(moving, pattern, 0.0)


def _flags_of(laid: _Laid, layout: _Layout) -> jax.Array:
    """Return ``[2]``: whether this row failed the probability and the exits checks."""
    bad_probability = jnp.zeros((), dtype=bool)
    for e, rate in laid.rates.items():
        cell_open = laid.open[layout.edges[e][0]]
        bad_probability = bad_probability | jnp.any(cell_open & ~is_a_chance(rate))
    bad_exits = jnp.zeros((), dtype=bool)
    for stay, cell_open in zip(laid.stays, laid.open, strict=True):
        bad_exits = bad_exits | jnp.any(cell_open & ~(stay >= -STAY_TOLERANCE))
    for rate in laid.lane_rates.values():
        bad_probability = bad_probability | jnp.any(laid.active & ~is_a_chance(rate))
    if layout.seeded:
        bad_exits = bad_exits | jnp.any(
            laid.active & ~(laid.lane_stay >= -STAY_TOLERANCE)
        )
    return jnp.stack([bad_probability, bad_exits])


def is_a_chance(rate: jax.Array) -> jax.Array:
    """Return where ``rate`` lies in [0, 1]; a NaN does not."""
    return (rate >= 0.0) & (rate <= 1.0)


class _Lives(NamedTuple):
    """The lives on each state's cells and on the seed lane, at one boundary."""

    cells: tuple[jax.Array, ...]
    lane: jax.Array


def _forward(laid: _Laid, layout: _Layout, ops: _Arithmetic) -> _Lives:
    """Return the lives at every boundary, ``[T_b + 1, W_s]`` and ``[T_b + 1]``."""
    start = _Lives(
        cells=tuple(
            jnp.zeros(width).at[0].set(1.0)
            if s == layout.given and not layout.seeded
            else jnp.zeros(width)
            for s, width in enumerate(layout.widths)
        ),
        lane=jnp.ones(()) if layout.seeded else jnp.zeros(()),
    )

    def step(carry: _Lives, at: _Laid) -> tuple[_Lives, _Lives]:
        return _step_forward(carry, at, layout, ops), carry

    last, seen = lax.scan(step, start, laid)
    return _Lives(
        cells=tuple(
            jnp.concatenate([history, end[None, :]])
            for history, end in zip(seen.cells, last.cells, strict=True)
        ),
        lane=jnp.concatenate([seen.lane, last.lane[None]]),
    )


def _step_forward(
    lives: _Lives, at: _Laid, layout: _Layout, ops: _Arithmetic
) -> _Lives:
    """Move one period's lives: by state, each state's exits, then the lane."""
    into = [ops.zero] * len(layout.states)
    stayed: dict[int, jax.Array] = {}
    for s in range(len(layout.states)):
        x = lives.cells[s]
        here = at.open[s]
        for e in layout.out[s]:
            to = layout.edges[e][1]
            into[to] = ops.across(
                jnp.where(here, ops.times(x, at.rates[e]), 0.0), into[to]
            )
        moved = jnp.where(here, ops.times(x, at.stays[s]), 0.0)
        if layout.clocked[s]:
            stayed[s] = moved
        else:
            into[s] = ops.across(moved, into[s])
    lane = lives.lane
    if layout.seeded:
        lane = _lane_step(lives.lane, at, layout, ops, into)
    return _Lives(
        cells=tuple(
            _next_cells(s, into[s], stayed.get(s), layout, ops)
            for s in range(len(layout.states))
        ),
        lane=lane,
    )


def _lane_step(
    lane: jax.Array,
    at: _Laid,
    layout: _Layout,
    ops: _Arithmetic,
    into: list[jax.Array],
) -> jax.Array:
    """Add the lane's exits to ``into``, and return what stays on the lane."""
    for e in layout.out[layout.given]:
        to = layout.edges[e][1]
        into[to] = into[to] + jnp.where(
            at.active, ops.times(lane, at.lane_rates[e]), 0.0
        )
    return ops.zero + jnp.where(at.active, ops.times(lane, at.lane_stay), 0.0)


def _next_cells(
    s: int,
    arrived: jax.Array,
    stayed: jax.Array | None,
    layout: _Layout,
    ops: _Arithmetic,
) -> jax.Array:
    """Return state ``s``'s cells one period on, entrants at count 0."""
    if stayed is None:
        return arrived[None]
    rung = layout.rungs[s]
    if rung is None:
        return jnp.concatenate([arrived[None], ops.zero + stayed[:-1]])
    below = ops.zero + stayed[: rung - 1]
    merged = (ops.zero + stayed[rung - 1]) + stayed[rung]
    return jnp.concatenate([arrived[None], below, merged[None]])


class _Values(NamedTuple):
    """A payment's value on each state's cells and the lane, per period."""

    cells: tuple[jax.Array, ...]
    lane: jax.Array


def _backward(laid: _Laid, layout: _Layout, ops: _Arithmetic, p: int) -> _Values:
    """Return payment ``p``'s value at each period, ``[T_b, W_s]`` and ``[T_b]``."""
    paid = layout.paid[p]
    end = _Values(
        cells=tuple(jnp.zeros(width) for width in layout.widths),
        lane=jnp.zeros(()),
    )

    def step(carry: _Values, at: _Laid) -> tuple[_Values, _Values]:
        now = _step_back(carry, at, layout, ops, (paid, p))
        return now, now

    return lax.scan(step, end, laid, reverse=True)[1]


def _step_back(
    later: _Values,
    at: _Laid,
    layout: _Layout,
    ops: _Arithmetic,
    payment: tuple[_Paid, int],
) -> _Values:
    """Return one period's value, every period after it already complete."""
    paid, p = payment
    moves = at.patterns[p] if paid.edge is not None else ops.zero
    entry = tuple(cells[0] for cells in later.cells)

    def worth(
        s: int,
        rates: Mapping[int, jax.Array],
        stay: jax.Array,
        stayed: jax.Array,
        in_state: jax.Array | None,
    ) -> jax.Array:
        bop, eop = ops.zero, ops.zero
        if in_state is not None and paid.timing == "end_of_period":
            eop = in_state
        if in_state is not None and paid.timing == "beginning_of_period":
            bop = in_state
        tail = ops.zero
        for e in layout.out[s]:
            cash = moves if e == paid.edge else ops.zero
            tail = tail + ops.times(rates[e], cash + entry[layout.edges[e][1]])
        tail = tail + ops.times(stay, stayed)
        value = bop + ops.times(at.discount, eop + tail)
        if in_state is None or paid.timing != "mid_period":
            return value
        # Half a period's discount on the mean of the lives at the start and
        # those staying, added only here, as the Rust kernel adds it.
        return value + ops.times(
            jnp.sqrt(at.discount), ops.times(_mid_share(stay), in_state)
        )

    cells = tuple(
        jnp.where(
            at.open[s],
            worth(
                s,
                at.rates,
                at.stays[s],
                _staying_value(s, later.cells[s], layout),
                at.patterns[p] if paid.edge is None and paid.state == s else None,
            ),
            0.0,
        )
        for s in range(len(layout.states))
    )
    if not layout.seeded:
        return _Values(cells=cells, lane=later.lane)
    in_lane_state = paid.edge is None and paid.state == layout.given
    on_lane = worth(
        layout.given,
        at.lane_rates,
        at.lane_stay,
        later.lane,
        at.lane_patterns[p] if in_lane_state else None,
    )
    return _Values(cells=cells, lane=jnp.where(at.active, on_lane, 0.0))


def _mid_share(stay: jax.Array) -> jax.Array:
    """Return the mean of the lives at the period's start (1) and those staying."""
    return 0.5 * (1.0 + stay)


def _staying_value(s: int, values: jax.Array, layout: _Layout) -> jax.Array:
    """Return, at each count, the value one period on after staying in ``s``."""
    if not layout.clocked[s]:
        return values
    rung = layout.rungs[s]
    if rung is None:
        return jnp.concatenate([values[1:], values[-1:]])
    return values[np.minimum(np.arange(rung + 1) + 1, rung)]


class _Answer(NamedTuple):
    """One row's answer, as arrays only."""

    occupancy: tuple[jax.Array, ...]
    cash: tuple[jax.Array, ...]
    held: tuple[jax.Array, ...]
    value0: tuple[jax.Array, ...]
    flags: jax.Array


def _across_periods(cells: jax.Array, ops: _Arithmetic) -> jax.Array:
    """Return, per period of ``[T, W]``, the sum across cells from an opaque zero."""
    return ops.across(cells.T, jnp.broadcast_to(ops.zero, (cells.shape[0],)))


def _accumulated(
    lives: _Lives,
    values: _Values,
    laid: _Laid,
    ctx: tuple[_Layout, _Arithmetic, int],
) -> tuple[jax.Array, tuple[jax.Array, ...]]:
    """Return one payment's cash and, per state, the reserve held."""
    layout, ops, p = ctx
    paid = layout.paid[p]
    pending = jnp.broadcast_to(ops.zero, (layout.horizon,))
    held = []
    lane_lives = lives.lane[: layout.horizon]
    for s in range(len(layout.states)):
        x = lives.cells[s][: layout.horizon]
        here = laid.open[s]
        reserve = _across_periods(
            jnp.where(here, ops.times(x, values.cells[s]), 0.0), ops
        )
        on_lane = layout.seeded and s == layout.given
        if on_lane:
            reserve = reserve + ops.times(lane_lives, values.lane)
        held.append(jnp.concatenate([reserve, jnp.zeros(1)]))
        if paid.edge is None and paid.state == s:
            mid = paid.timing == "mid_period"
            pattern = laid.patterns[p]
            if mid:
                pattern = ops.times(_mid_share(laid.stays[s]), pattern)
            pending = _across_rows(
                jnp.where(here, ops.times(x, pattern), 0.0), pending, ops
            )
            if on_lane:
                lane_pattern = laid.lane_patterns[p]
                if mid:
                    lane_pattern = ops.times(_mid_share(laid.lane_stay), lane_pattern)
                pending = pending + ops.times(lane_lives, lane_pattern)
        if paid.edge is not None and layout.edges[paid.edge][0] == s:
            pattern = laid.patterns[p]
            pending = _across_rows(
                jnp.where(
                    here,
                    ops.times(ops.times(x, laid.rates[paid.edge]), pattern[:, None]),
                    0.0,
                ),
                pending,
                ops,
            )
            if on_lane:
                pending = pending + ops.times(
                    ops.times(lane_lives, laid.lane_rates[paid.edge]), pattern
                )
    return jnp.concatenate([pending, jnp.zeros(1)]), tuple(held)


def _across_rows(cells: jax.Array, start: jax.Array, ops: _Arithmetic) -> jax.Array:
    """Return, per period, ``start`` plus the sum across ``[T, W]``'s cells."""
    return ops.across(cells.T, start)


def _one_row(
    layout: _Layout,
    arithmetic: Callable[[jax.Array], _Arithmetic],
    row: _Arrays,
) -> _Answer:
    """Fold one row: the lives forward, then each payment back and accumulated."""
    zero = _BARRIER(jnp.zeros(()))
    ops = arithmetic(zero)
    laid = _laid(row, layout)
    lives = _forward(laid, layout, ops)
    occupancy = tuple(
        _occupied(s, lives, layout, ops) for s in range(len(layout.states))
    )
    cash: list[jax.Array] = []
    held: list[jax.Array] = []
    value0: list[jax.Array] = []
    for p in range(len(layout.paid)):
        values = _backward(laid, layout, ops, p)
        paid_cash, per_state = _accumulated(lives, values, laid, (layout, ops, p))
        cash.append(paid_cash)
        held.extend(per_state)
        value0.append(_value_at_start(values, layout, ops))
    return _Answer(
        occupancy=occupancy,
        cash=tuple(cash),
        held=tuple(held),
        value0=tuple(value0),
        flags=_flags_of(laid, layout),
    )


def _occupied(s: int, lives: _Lives, layout: _Layout, ops: _Arithmetic) -> jax.Array:
    """Return the lives in one state at every boundary, ``[T_b + 1]``.

    Every cell no life stands on holds exactly +0.0 by the forward fold's
    masks, so summing the whole row reads what summing the reached cells reads.
    """
    total = _across_periods(lives.cells[s], ops)
    if layout.seeded and s == layout.given:
        return total + lives.lane
    return total


def _value_at_start(values: _Values, layout: _Layout, ops: _Arithmetic) -> jax.Array:
    """Return a payment's value at the start: on the lane, or in ``given``."""
    if layout.horizon == 0:
        return ops.zero
    return values.lane[0] if layout.seeded else values.cells[layout.given][0, 0]


def _batched(
    layout: _Layout,
    arithmetic: Callable[[jax.Array], _Arithmetic],
    arrays: _Arrays,
) -> _Answer:
    """Fold every row: one independent fold each, under ``vmap``."""
    return jax.vmap(partial(_one_row, layout, arithmetic))(arrays)


def fold(inputs: FoldInputs, product: Product) -> FoldOutputs:
    """Return a product's lives, cash, reserves and checks, per row.

    On the CPU the body held apart, the kernel's bits; everywhere else the
    unguarded one. Which is chosen when the program is compiled.

    Args:
        inputs: The laid operands.
        product: The product's structure.

    Returns:
        The fold's outputs.

    """
    layout = _layout_of(inputs, product)
    answer: _Answer = lax.platform_dependent(
        _arrays_of(inputs, layout, product),
        cpu=partial(_batched, layout, _guarded_arithmetic),
        default=partial(_batched, layout, _unguarded_arithmetic),
    )
    return _outputs(answer, inputs, layout, product)


def unguarded(inputs: FoldInputs, product: Product) -> FoldOutputs:
    """Return the fold free to fuse and to sum pairwise, on whatever platform."""
    layout = _layout_of(inputs, product)
    answer = _batched(
        layout, _unguarded_arithmetic, _arrays_of(inputs, layout, product)
    )
    return _outputs(answer, inputs, layout, product)


def _outputs(
    answer: _Answer, inputs: FoldInputs, layout: _Layout, product: Product
) -> FoldOutputs:
    """Name the arrays of an answer and join the pool check to its flags."""
    pool = _failed_the_pool(inputs, product)
    payments = range(len(layout.paid))
    return FoldOutputs(
        occupancy=dict(zip(layout.states, answer.occupancy, strict=True)),
        cash=dict(zip(payments, answer.cash, strict=True)),
        held={
            (p, state): answer.held[p * len(layout.states) + s]
            for p in payments
            for s, state in enumerate(layout.states)
        },
        value0=dict(zip(payments, answer.value0, strict=True)),
        flags=jnp.concatenate([answer.flags, pool[:, None]], axis=1),
    )


def _failed_the_pool(inputs: FoldInputs, product: Product) -> jax.Array:
    """Return ``[B]``: whether any value past a rung left the rung, for a row.

    Checked wherever a value is sent past the rung, at the cells a life
    stands on and inside the row's own periods.
    """
    failed = jnp.zeros(inputs.periods.shape[0], dtype=bool)
    for (src, dst), past in inputs.past_probabilities.items():
        failed = failed | past_cells_failed(
            past,
            inputs.probabilities[src, dst],
            inputs.past_plans[src],
            inputs.periods,
            product.clocks[src],
        )
    for (src, dst), past in inputs.past_lane.items():
        failed = failed | past_lane_failed(
            past, inputs.lane[src, dst], inputs, product.clocks[src]
        )
    for p, past in inputs.past_patterns.items():
        state = product.payments[p].state
        failed = failed | past_cells_failed(
            past,
            inputs.patterns[p],
            inputs.past_plans[state],
            inputs.periods,
            product.clocks[state],
        )
    for p, past in inputs.past_lane_patterns.items():
        state = product.payments[p].state
        failed = failed | past_lane_failed(
            past, inputs.lane_patterns[p], inputs, product.clocks[state]
        )
    return failed


def past_cells_failed(
    past: jax.Array,
    grid: jax.Array,
    plan: CellPlan,
    periods: jax.Array,
    rung: int | None,
) -> jax.Array:
    """Return ``[B]``: a cell past the rung, reached and owned, off the rung."""
    at_the_rung = grid[:, plan.period, rung]
    period = jnp.asarray(plan.period)
    own = jnp.asarray(plan.reached)[None, :] & (period[None, :] < periods[:, None])
    return jnp.any(own & ~(jnp.abs(past - at_the_rung) <= _POOL_TOLERANCE), axis=1)


def past_lane_failed(
    past: jax.Array,
    lane: jax.Array,
    inputs: FoldInputs,
    rung: int | None,
) -> jax.Array:
    """Return ``[B]``: a lane cell past the rung, inside the row, off the rung."""
    period = jnp.arange(past.shape[1])
    owned = period[None, :] < inputs.periods[:, None]
    past_rung = inputs.seed[:, None] + period > jnp.asarray(rung)
    return jnp.any(
        owned & past_rung & ~(jnp.abs(past - lane) <= _POOL_TOLERANCE), axis=1
    )
