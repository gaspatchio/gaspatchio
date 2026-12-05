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

from gaspatchio.frame.lowering.artefacts import (
    register_state_graph_fold,
    schedule_for,
    state_graph_for,
)
from gaspatchio.frame.lowering.columns import column_reference
from gaspatchio.frame.lowering.polars import register_lowering
from gaspatchio.frame.lowering.state_graph_fold import (
    fold_spec,
    occupancy_column,
    stream_expr,
)
from gaspatchio.frame.lowering.state_graph_spec import (
    DISCOUNTED_READS,
    DOOR_CALLS,
    STATE_GRAPH_DOORS,
)

if TYPE_CHECKING:
    import polars as pl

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


def _valuation(node: Call, run: tuple[str, str, str]) -> FoldSpec:
    """Return the fold the call reads: its product, valued as its members say.

    A held reserve and a value at the start carry the discount as their last
    operand, after the seeds; the lives and the cash carry the seeds alone.

    Raises:
        KeyError: If no product was filed under the call's run in this process.
        ValueError: If the seeds are not the ones ``given`` takes.

    """
    product = state_graph_for(*run)
    schedule = schedule_for(run[1])
    given = _declared(node, "given", product)
    seeds: tuple[OpNode, ...] = node.args
    discount: OpNode | None = None
    if node.name in DISCOUNTED_READS:
        if not seeds:
            door, call = _written_by(node)
            msg = (
                f"{node.name} carries no operand; a held reserve and a value at "
                f"the start carry the discount last, after the seeds. This record "
                f"was not written by {door}; value the product with {call} in the "
                f"process that runs the frame."
            )
            raise ValueError(msg)
        seeds, discount = seeds[:-1], seeds[-1]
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
    )


@register_lowering("state_graph.occupancy")
def _lower_occupancy(node: Call, ctx: LoweringContext | None) -> pl.Expr:  # noqa: ARG001
    """Read the expected lives in ``state`` out of the valuation's fold.

    Every line reading one product with one valuation reads one fold, which
    the frame materialises once, where the first such line is assigned. The
    read keeps the name of the column it reads, which is the frame's own
    working: the frame's doors refuse a line that gives it no other.
    """
    run = _run(node)
    spec = _valuation(node, run)
    state = _declared(node, "state", state_graph_for(*run))
    register_state_graph_fold(spec, run)
    return column_reference(occupancy_column(spec, state))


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
def _lower_cashflow(node: Call, ctx: LoweringContext | None) -> pl.Expr:  # noqa: ARG001
    """Read one stream's cash, period by period, out of the valuation's fold."""
    run = _run(node)
    spec = _valuation(node, run)
    payment = _payment(node, state_graph_for(*run))
    register_state_graph_fold(spec, run)
    return stream_expr(spec, "cashflow", payment)


@register_lowering("state_graph.held")
def _lower_held(node: Call, ctx: LoweringContext | None) -> pl.Expr:  # noqa: ARG001
    """Read the reserve held in ``state`` for one stream out of the valuation's fold."""
    run = _run(node)
    spec = _valuation(node, run)
    product = state_graph_for(*run)
    state = _declared(node, "state", product)
    payment = _payment(node, product)
    register_state_graph_fold(spec, run)
    return stream_expr(spec, "held", payment, state=state)


@register_lowering("state_graph.value0")
def _lower_value0(node: Call, ctx: LoweringContext | None) -> pl.Expr:  # noqa: ARG001
    """Read one stream's value at the start, per life, out of the valuation's fold."""
    run = _run(node)
    spec = _valuation(node, run)
    payment = _payment(node, state_graph_for(*run))
    register_state_graph_fold(spec, run)
    return stream_expr(spec, "value0", payment)
