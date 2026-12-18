# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Compiling a declared state graph: its product record and its fingerprint.

The product is what section 17's ``state_graph`` payload holds that the
declaration itself fixes: its states, the clocks they keep, its moves and
their rates, the values fixed on entry, and its payments, every tree written
as the format's operation tree. The two members the frame decides,
``time_axis`` and ``basis``, are written where the product meets a frame,
and are not here.

The fingerprint is the product's logic: SHA-256 over the canonical form of
those members, every tree with the content of the tables, curves and
schedules it reads masked (the formulas-only reading of section 12.6), and
its moves, entries and payments in a fixed order, so that the order of the
declaring lines leaves it. It names no file, path or install, so two
machines declaring one product reach one fingerprint. Its trees hold no raw
engine expression -- declaring one is refused -- so every rate is identified
by its own operations, never by an engine's display text, which can leave
out an expression's arguments. A table re-sourced under the same name keeps
it -- each lookup's own ``table_fingerprint`` still names the version of the
table a rate reads -- and a payment's amount, which multiplies the stream
outside the product, never enters it. The one exception for a table is a flag
key: its tree is written against the table's keys, so a table re-sourced from
keys 0 and 1 to keys 1 and 2 moves the fingerprint, and that table cannot be
valued.

A flag key read off a clock is written as its number, ``key * 1.0``, in the
payload and so in the fingerprint: section 11.1.24 has the producer write the
reading into the operand. Most such keys are flags by how they are written. A
column's kind is not, and compiling takes no frame, so it is read where the key
reads the column: a value at entry takes its kind on its own line, and a
``when()`` keeps the kind of a column in its branches (``WhenThen.flag_columns``).
So the tree depends on no other line, and one product has one tree before it is
valued and after, whichever frame values it, and ``g.fingerprint()``, which has
no frame to ask, answers the fingerprint a run publishes. A column's kind is part
of what the model declares, as its name is, so two machines declaring one product
still reach one fingerprint. The fold reads these same trees (``as_recorded``),
so what ran is what the record says.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any
from weakref import WeakKeyDictionary

from gaspatchio.frame.graph.fingerprint import state_graph_fingerprint
from gaspatchio.frame.graph.op_json import op_node_to_json
from gaspatchio.frame.lowering.lookup import flags_written_as_numbers
from gaspatchio.multistate.graph import WILDCARD

if TYPE_CHECKING:
    from collections.abc import Callable

    from gaspatchio._semantic.ir import OpNode
    from gaspatchio.multistate.graph import PaymentSpec, StateGraph


@dataclass(frozen=True, slots=True)
class CompiledProduct:
    """A validated state graph's product record and the fingerprint of its logic.

    ``product`` holds section 17's payload members the declaration fixes --
    ``name``, ``states``, ``transitions``, ``clocks``, ``entries`` and
    ``payments`` -- each written even when empty, in the order the
    fingerprint writes them: the states as declared, the moves by the
    states they leave and enter, the clocks by state, and the values at
    entry and the payments by name, a payment's moves by their states too.
    So the payload, like the fingerprint, does not move when the declaring
    lines are reordered, and two declarations of one product write one
    payload whichever was valued first.
    """

    product: dict[str, Any]
    fingerprint: str


# Each declaration's last compile, beside the lines it compiled. Every read of
# a product compiles it, and a model reading one product hundreds of times
# would otherwise validate it and write its payload and fingerprint each time.
_COMPILED: WeakKeyDictionary[StateGraph, tuple[tuple[object, ...], CompiledProduct]] = (
    WeakKeyDictionary()
)


def compile_product(graph: StateGraph) -> CompiledProduct:
    """Validate ``graph`` and return its product record and fingerprint.

    A declaration compiled before, with no line declared on it since, answers
    with that compile: the record and the fingerprint are written from its
    lines alone (``_declared``), and a line declared since is compiled afresh.

    Raises:
        ValidationError: Whatever ``graph.validate()`` refuses.

    """
    declared = _declared(graph)
    held = _COMPILED.get(graph)
    if held is not None and held[0] == declared:
        return held[1]
    graph.validate()
    product = _members(graph)
    compiled = CompiledProduct(
        product=product, fingerprint=state_graph_fingerprint(product)
    )
    _COMPILED[graph] = (declared, compiled)
    return compiled


def _declared(graph: StateGraph) -> tuple[object, ...]:
    """Return every line ``graph`` holds, as what its compile is written from.

    Its name and states, each clock, move, value at entry and payment: each
    line is an immutable record, so two of these are equal exactly when no
    line has been declared, or redeclared, between them.
    """
    return (
        graph.name,
        graph.states,
        tuple(graph.clocks.items()),
        tuple(graph.edges),
        tuple(graph.entries.items()),
        tuple(graph.payments),
    )


def as_recorded(graph: StateGraph) -> Callable[[OpNode], OpNode]:
    """Return what writes a tree of ``graph`` as its record holds it.

    The payload, the fingerprint and the fold all read a tree through it, so
    all three are over one tree.
    """
    entries = frozenset(
        name for name, entry in graph.entries.items() if entry.holds_a_flag
    )
    return partial(flags_written_as_numbers, entries=entries)


def _members(graph: StateGraph) -> dict[str, Any]:
    """Return the payload members ``graph`` fixes, each tree as its record holds it.

    Every member a declaration builds line by line is written in one fixed
    order, the fingerprint's: a move is unique by the states it leaves and
    enters, and a clock by its state, a value at entry and a payment by
    name, so each order is total and the order of the lines leaves it.
    """
    recorded = as_recorded(graph)

    def written(node: OpNode) -> dict[str, Any]:
        return op_node_to_json(recorded(node))

    return {
        "name": graph.name,
        "states": list(graph.states),
        "transitions": [
            {"from": edge.src, "to": edge.dst, edge.kind: written(edge.rate)}
            for edge in sorted(graph.edges, key=lambda edge: (edge.src, edge.dst))
        ],
        "clocks": {
            state: {"ultimate_after": graph.clocks[state]}
            for state in sorted(graph.clocks)
        },
        "entries": [
            {"state": entry.state, "name": entry.name, "expr": written(entry.expr)}
            for _, entry in sorted(graph.entries.items())
        ],
        "payments": [
            _payment(
                graph,
                payment,
                None if payment.pattern is None else written(payment.pattern),
            )
            for payment in sorted(graph.payments, key=lambda payment: payment.name)
        ],
    }


def _payment(
    graph: StateGraph, payment: PaymentSpec, pattern: dict[str, Any] | None
) -> dict[str, Any]:
    """Return one payment as section 17 writes it, a wildcard move expanded."""
    written: dict[str, Any] = {"name": payment.name, "sign": payment.sign}
    if payment.while_in is not None:
        written["while_in"] = payment.while_in
    else:
        moves = _moves(graph, payment)
        written["on"] = [{"from": src, "to": dst} for src, dst in moves]
    written["timing"] = payment.timing
    written["pattern"] = pattern
    return written


def _moves(graph: StateGraph, payment: PaymentSpec) -> list[tuple[str, str]]:
    """Return the moves ``payment`` is made on, a wildcard expanded.

    Raises:
        RuntimeError: If ``payment`` is made on no move either -- a
            ``PaymentSpec`` holds exactly one of ``while_in`` and ``on``, so
            one with neither was built past ``pays()`` and ``collects()``.

    """
    if payment.on is None:
        msg = (
            f"internal invariant violation: the payment {payment.name!r} is made "
            f"neither while in a state nor on a move. A payment holds exactly one "
            f"of while_in and on; declare it with g.pays() or g.collects()."
        )
        raise RuntimeError(msg)
    src, dst = payment.on
    if src == WILDCARD:
        return sorted((edge.src, edge.dst) for edge in graph.edges if edge.dst == dst)
    if dst == WILDCARD:
        return sorted((edge.src, edge.dst) for edge in graph.edges if edge.src == src)
    return [(src, dst)]
