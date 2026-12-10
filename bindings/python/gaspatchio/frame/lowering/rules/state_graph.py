# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A declared product's reads, as nodes the op-tree can read.

``g.occupancy(af, state=..., given=..., time_in=..., entry=...)`` emits

    Call("state_graph.occupancy",
         args=(<time_in>, *<each value at entry given fixes>),  # the seeds
         attrs=(("fingerprint", "sha256:..."),  # the product's logic
                ("schedule", "sha256:..."),     # the projection it is valued on
                ("bases", "sha256:..."),        # what its trees read
                ("given", "active"),            # where every life starts
                ("state", "disabled")))         # the lives counted

and ``g.cashflow``, ``g.held_reserve`` and ``g.reserve`` emit, for each payment
stream a line values, one call at an amount of 1, which the line multiplies by
the stream's amount in its own tree:

    Call("state_graph.cashflow", args=(<seeds>),
         attrs=(<fingerprint, schedule, bases>, ("given", ...), ("payment", "benefit")))
    Call("state_graph.held", args=(<seeds>, <discount>),
         attrs=(<...>, ("given", ...), ("state", "disabled"), ("payment", "benefit")))
    Call("state_graph.value0", args=(<seeds>, <discount>),
         attrs=(<...>, ("given", ...), ("payment", "benefit")))

These rules turn each into a read of the valuation's fold. The product is
found by the run the call carries -- its fingerprint, the schedule and the
bases -- in the registry the line valuing it filed it in
(``frame/lowering/artefacts.py``), never by importing the declaration: this
package sits below the one that declares products. The valuation is read off
the call's own members -- ``given``, the seeds, in the order the product lists
the values ``given`` fixes on entry, and for a held reserve or a value at the
start the discount after them -- and never written beside them, so two lines
reading one product with one valuation name one fold, and the frame folds it
once. A stream paid on several moves is one kernel payment per move; its read
is their sum, in the payload's order of its moves.

The fold itself is put on the frame's plan by the frame, where the column is
assigned: these rules file the valuation under its name and return
the read of what it holds.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import polars as pl

from gaspatchio._semantic.ir import Lit
from gaspatchio.frame.lowering.artefacts import (
    register_state_graph_fold,
    schedule_for,
    state_graph_for,
)
from gaspatchio.frame.lowering.columns import column_reference
from gaspatchio.frame.lowering.polars import lower_polars, register_lowering
from gaspatchio.frame.lowering.state_graph_fold import (
    fold_spec,
    occupancy_column,
    stream_expr,
)
from gaspatchio.frame.lowering.state_graph_spec import (
    DISCOUNTED_READS,
    DOOR_CALLS,
    MOVEMENTS_PAYMENT,
    STATE_GRAPH_DOORS,
    WILDCARD,
    FoldStart,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from polars.expr.whenthen import ChainedThen, Then

    from gaspatchio._semantic.ir import AttrValue, Call, OpNode
    from gaspatchio.frame.lowering.context import LoweringContext
    from gaspatchio.frame.lowering.state_graph_spec import FoldSpec, StateGraphProduct


def _written_by(node: Call) -> tuple[str, str]:
    """Return the door that writes ``node``'s call, and that call as a move writes it.

    A refusal of a record names the line the model would have written for it:
    ``g.held_reserve`` for a ``state_graph.held`` call, never the occupancy door
    for every read of a product.
    """
    door = STATE_GRAPH_DOORS[node.name]
    return f"g.{door}", DOOR_CALLS[door]


def _text(node: Call, key: str) -> str:
    """Read a required text attribute off the call, refusing one that is missing."""
    attrs: dict[str, AttrValue] = dict(node.attrs)
    value = attrs.get(key)
    if isinstance(value, str):
        return value
    door, call = _written_by(node)
    msg = (
        f"{node.name} carries {key}={value!r}; the call names the product, "
        f"its projection, its bases and its valuation as text, always. The "
        f"record was not written by {door}; value the product with {call} in "
        f"the process that runs the frame."
    )
    raise ValueError(msg)


def _declared(node: Call, key: str, product: StateGraphProduct) -> str:
    """Read ``given`` or ``state`` off the call, refusing a state the product lacks.

    The door that writes the call checks both before it writes it, so a call
    reaching here naming another state came from a record edited or written by
    hand.
    """
    value = _text(node, key)
    if value in product.states:
        return value
    known = ", ".join(f"'{state}'" for state in product.states)
    door, call = _written_by(node)
    msg = (
        f"{node.name} carries {key}='{value}', which names no state of "
        f"StateGraph '{product.name}'. Its states are {known}. The record was "
        f"not written by {door} for this product; value it with {call} naming "
        f"one of them."
    )
    raise ValueError(msg)


def _run(node: Call) -> tuple[str, str, str]:
    """Return the run the call names: ``(fingerprint, schedule, bases)``."""
    return (_text(node, "fingerprint"), _text(node, "schedule"), _text(node, "bases"))


def _valuation(
    node: Call,
    run: tuple[str, str, str],
    *,
    moves: tuple[tuple[str, str], ...] | None = None,
) -> FoldSpec:
    """Return the fold the call reads: its product, valued as its members say.

    A held reserve and a value at the start carry the discount as their last
    operand, after the seeds; the lives and the cash carry the seeds alone.

    Raises:
        KeyError: If no product was filed under the call's run in this process.
        ValueError: If the seeds are not the ones ``given`` takes.

    """
    product = state_graph_for(*run)
    given = _declared(node, "given", product)
    listed = [
        arg.value
        for arg in node.args
        if isinstance(arg, Lit) and isinstance(arg.value, tuple)
    ]
    if listed:
        door, call = _written_by(node)
        msg = (
            f"{node.name} names given='{given}' and carries the list of starts "
            f"{list(listed[0])}: a call reading one start carries no list, and "
            f"one reading each policy's start off a column carries no given "
            f"(section 17.1), so where its lives start cannot be read. This "
            f"record was not written by {door}; value the product with {call}."
        )
        raise ValueError(msg)
    seeds, discount = _seeds_and_discount(node)
    return _one_start(node, run, given, seeds, discount, start=None, moves=moves)


def _seeds_and_discount(node: Call) -> tuple[tuple[OpNode, ...], OpNode | None]:
    """Split the call's operands after any start into its seeds and its discount."""
    seeds: tuple[OpNode, ...] = node.args
    if _reads_a_start_column(node):
        seeds = seeds[2:]
    if node.name not in DISCOUNTED_READS:
        return seeds, None
    if not seeds:
        door, call = _written_by(node)
        msg = (
            f"{node.name} carries no operand; a held reserve and a value at "
            f"the start carry the discount last, after the seeds. This record "
            f"was not written by {door}; value the product with {call} in the "
            f"process that runs the frame."
        )
        raise ValueError(msg)
    return seeds[:-1], seeds[-1]


def _one_start(  # noqa: PLR0913 -- the call, its run, and the valuation's members
    node: Call,
    run: tuple[str, str, str],
    given: str,
    seeds: tuple[OpNode, ...],
    discount: OpNode | None,
    *,
    start: FoldStart | None,
    moves: tuple[tuple[str, str], ...] | None = None,
) -> FoldSpec:
    """Return the fold of lives starting in ``given``, seeded by ``seeds``."""
    product = state_graph_for(*run)
    schedule = schedule_for(run[1])
    if given not in product.clocks:
        if seeds:
            msg = (
                f"StateGraph '{product.name}': the lives start in '{given}', which "
                f"has no clock, and the call carries {len(seeds)} seed(s). A seed "
                f"places a life some periods into a clocked state; this record "
                f"was not written by {_written_by(node)[0]}."
            )
            raise ValueError(msg)
        return fold_spec(
            product,
            schedule,
            given=given,
            time_in=None,
            seed_entries={},
            discount=discount,
            start=start,
            moves=moves,
        )
    # By name: the order the payload writes the values at entry in, and the
    # order the valuation's call carries their seeds in.
    owned = sorted(
        name for name, (state, _) in product.entries.items() if state == given
    )
    if len(seeds) != 1 + len(owned):
        msg = (
            f"StateGraph '{product.name}': the lives start in '{given}', which "
            f"has a clock, so the call carries time_in= and one value at entry for "
            f"each of {owned}, {1 + len(owned)} seed(s); it carries {len(seeds)}. "
            f"This record was not written by {_written_by(node)[0]}."
        )
        raise ValueError(msg)
    return fold_spec(
        product,
        schedule,
        given=given,
        time_in=seeds[0],
        seed_entries=dict(zip(owned, seeds[1:], strict=True)),
        discount=discount,
        start=start,
        moves=moves,
    )


def _reads_a_start_column(node: Call) -> bool:
    """Return whether the call reads each policy's start off a column.

    Such a call carries no ``given`` attribute: its first operand is the
    column, its second the literal sequence of the starts the line lists.
    """
    return all(key != "given" for key, _ in node.attrs)


def _starts(node: Call, product: StateGraphProduct) -> FoldStart:
    """Read the start column and the listed starts off a call carrying no ``given``.

    The door writing the call checks both before it writes it, so a call
    reaching here with neither, or listing a state the product lacks, came
    from a record edited or written by hand.
    """
    door, call = _written_by(node)
    # Sliced, not indexed: a call need not carry a second operand.
    second = node.args[1:2]
    listed = second[0].value if second and isinstance(second[0], Lit) else None
    if not isinstance(listed, tuple) or not listed:
        msg = (
            f"{node.name} carries no given, and no list of starts after its first "
            f"operand: a call reading each policy's start off a column carries the "
            f"column first, then the starts it lists. The record was not written "
            f"by {door}; value the product with {call}."
        )
        raise ValueError(msg)
    unknown = [state for state in listed if state not in product.states]
    if unknown or len(set(listed)) != len(listed):
        known = ", ".join(f"'{state}'" for state in product.states)
        msg = (
            f"{node.name} lists the starts {list(listed)}, which are not each a "
            f"state of StateGraph '{product.name}' once. Its states are {known}. "
            f"The record was not written by {door} for this product; value it with "
            f"{call}."
        )
        raise ValueError(msg)
    return FoldStart(column=node.args[0], starts=tuple(str(state) for state in listed))


def _valuations(
    node: Call,
    run: tuple[str, str, str],
    *,
    moves: tuple[tuple[str, str], ...] | None = None,
) -> tuple[FoldSpec, ...]:
    """Return the folds the call reads: one, or one for each start it lists.

    A call naming ``given`` reads one fold. A call reading each policy's start
    off a column reads the fold of each start it lists, in its order; each
    values the policies starting there, seeded -- if the start keeps a clock --
    by the periods in the state and the values fixed on entry to it, which the
    call carries for every clocked start it lists, ``time_in`` first, then
    the values at entry by name.
    """
    if not _reads_a_start_column(node):
        return (_valuation(node, run, moves=moves),)
    product = state_graph_for(*run)
    start = _starts(node, product)
    seeds, discount = _seeds_and_discount(node)
    clocked = [state for state in start.starts if state in product.clocks]
    owned = sorted(
        name for name, (state, _) in product.entries.items() if state in clocked
    )
    expected = 1 + len(owned) if clocked else 0
    if len(seeds) != expected:
        msg = (
            f"StateGraph '{product.name}': the call lists the starts "
            f"{list(start.starts)}, so it carries {expected} seed(s) -- time_in= "
            f"and one value at entry for each of {owned} when a start keeps a "
            f"clock -- and it carries {len(seeds)}. This record was not written "
            f"by {_written_by(node)[0]}."
        )
        raise ValueError(msg)
    by_name = dict(zip(owned, seeds[1:], strict=True))
    folds: list[FoldSpec] = []
    for given in start.starts:
        own: tuple[OpNode, ...] = ()
        if given in product.clocks:
            mine = sorted(
                name for name, (state, _) in product.entries.items() if state == given
            )
            own = (seeds[0], *(by_name[name] for name in mine))
        folds.append(
            _one_start(node, run, given, own, discount, start=start, moves=moves)
        )
    return tuple(folds)


def _per_start(
    specs: tuple[FoldSpec, ...],
    run: tuple[str, str, str],
    read: Callable[[FoldSpec], pl.Expr],
    ctx: LoweringContext | None,
) -> pl.Expr:
    """File each fold and return the read of each policy's own start.

    One fold: its read. One per listed start: each policy's answer is read
    from the fold of the state its start column names. A policy starting
    anywhere else is refused when the plan runs, by every fold, so no policy
    reaches the ``otherwise``.
    """
    for spec in specs:
        register_state_graph_fold(spec, run)
    first = specs[0]
    if first.start is None:
        return read(first)
    column = lower_polars(first.start.column, ctx).cast(pl.String)
    chosen: Then | ChainedThen = pl.when(column == first.given).then(read(first))
    for spec in specs[1:]:
        chosen = chosen.when(column == spec.given).then(read(spec))
    return chosen.otherwise(None)


@register_lowering("state_graph.occupancy")
def _lower_occupancy(node: Call, ctx: LoweringContext | None) -> pl.Expr:
    """Read the expected lives in ``state`` out of the valuation's fold.

    Every line reading one product with one valuation reads one fold, which
    the frame materialises once, where the first such line is assigned. The
    read keeps the name of the column it reads, which is the frame's own
    working: the frame's doors refuse a line that gives it no other.
    """
    run = _run(node)
    state = _declared(node, "state", state_graph_for(*run))
    return _per_start(
        _valuations(node, run),
        run,
        lambda spec: column_reference(occupancy_column(spec, state)),
        ctx,
    )


def _payment(node: Call, product: StateGraphProduct) -> str:
    """Read ``payment`` off the call, refusing a stream the product lacks.

    The doors check the stream before they write the call, so a call reaching
    here naming another came from a record edited or written by hand.
    """
    value = _text(node, "payment")
    streams = [payment.name for payment in product.payments]
    if value in streams:
        return value
    known = ", ".join(f"'{name}'" for name in streams) or "none"
    door, call = _written_by(node)
    msg = (
        f"{node.name} carries payment='{value}', which names no payment stream "
        f"of StateGraph '{product.name}'. Its streams are {known}. The record "
        f"was not written by {door} for this product; value it with {call} "
        f"naming one of them."
    )
    raise ValueError(msg)


@register_lowering("state_graph.cashflow")
def _lower_cashflow(node: Call, ctx: LoweringContext | None) -> pl.Expr:
    """Read one stream's cash, period by period, out of the valuation's fold."""
    run = _run(node)
    payment = _payment(node, state_graph_for(*run))
    return _per_start(
        _valuations(node, run),
        run,
        lambda spec: stream_expr(spec, "cashflow", payment),
        ctx,
    )


@register_lowering("state_graph.held")
def _lower_held(node: Call, ctx: LoweringContext | None) -> pl.Expr:
    """Read the reserve held in ``state`` for one stream out of the valuation's fold."""
    run = _run(node)
    product = state_graph_for(*run)
    state = _declared(node, "state", product)
    payment = _payment(node, product)
    return _per_start(
        _valuations(node, run),
        run,
        lambda spec: stream_expr(spec, "held", payment, state=state),
        ctx,
    )


@register_lowering("state_graph.value0")
def _lower_value0(node: Call, ctx: LoweringContext | None) -> pl.Expr:
    """Read one stream's value at the start, per life, out of the valuation's fold."""
    run = _run(node)
    payment = _payment(node, state_graph_for(*run))
    return _per_start(
        _valuations(node, run),
        run,
        lambda spec: stream_expr(spec, "value0", payment),
        ctx,
    )


def _moves(node: Call, product: StateGraphProduct) -> tuple[tuple[str, str], ...]:
    """Return the declared moves a count reads, a wildcard expanded, by their states.

    ``('*', dst)`` is every move into ``dst`` and ``(src, '*')`` every move out
    of ``src``, in ``(from, to)`` order, the order a payment on the same pair
    expands to and sums in. The door refuses a move the product does not make
    before it writes the call, so a call reaching here naming none came from a
    record edited or written by hand.
    """
    src, dst = _text(node, "src"), _text(node, "dst")
    moves = tuple(
        (edge.src, edge.dst)
        for edge in sorted(product.edges, key=lambda edge: (edge.src, edge.dst))
        if src in (WILDCARD, edge.src) and dst in (WILDCARD, edge.dst)
    )
    if moves and not (src == WILDCARD and dst == WILDCARD):
        return moves
    door, call = _written_by(node)
    msg = (
        f"{node.name} counts the move ({src!r}, {dst!r}), which StateGraph "
        f"'{product.name}' does not make. The record was not written by {door} "
        f"for this product; count a declared move with {call}."
    )
    raise ValueError(msg)


@register_lowering("state_graph.movements")
def _lower_movements(node: Call, ctx: LoweringContext | None) -> pl.Expr:
    """Read the lives making one move, or every move a wildcard names, per period.

    Each fold of the valuation pays 1 on the moves counted and nothing else,
    so its cash in period ``t`` is the expected lives making those moves in
    ``t``, at position ``t``, and 0.0 at the last boundary: what a payment of
    1.0 on them read by ``g.cashflow`` answers, to the bit. It is never valued.
    """
    run = _run(node)
    moves = _moves(node, state_graph_for(*run))
    return _per_start(
        _valuations(node, run, moves=moves),
        run,
        lambda spec: stream_expr(spec, "cashflow", MOVEMENTS_PAYMENT),
        ctx,
    )
