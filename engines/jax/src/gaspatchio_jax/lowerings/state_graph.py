# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A product of states, folded on this engine: its five rows of section 17.

The product is the payload the ``state_graph`` node carries, and a line reads
it through a door: the expected lives in a state, a stream's cash, the reserve
held in a state, or the value at the start. The doors share a fold: a product is
folded once per batch for one ``given`` and one set of operands, and occupancy
and a cashflow, which read no discount, are answered from any fold of the same
product and ``given`` (:func:`_folded`).

**Everything the fold reads is laid here from the document.** The payload's
trees, bound through the product node's own versioned reads; the seeds and the
discount, which are a line's operands, read through that line's. Each rate and
pattern is evaluated on the cells its state's clock lays (:mod:`gaspatchio_jax.
cells`), a force is converted, and the fold (:mod:`gaspatchio_jax.
state_graph_fold`) runs once.

**A valuation this engine cannot fold is refused by name, before the book is
read** (:func:`inspect_product`). What a run can only learn from the values is
a check carried to completion, under the sentence the core gives the same
finding.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import reduce
from typing import TYPE_CHECKING, Any, Final, cast

import jax
import jax.numpy as jnp
import numpy as np
from jax import lax

from gaspatchio.engines.format import (
    VOCABULARY,
    AtEntry,
    BinOp,
    Call,
    Col,
    Lit,
    OpNode,
    Stay,
    TimeIn,
    WhenThen,
    canonical_bytes,
    first_periods,
    payload_tree_from_json,
    pools_exactly,
    tail_len,
)
from gaspatchio_jax.capability import Capability
from gaspatchio_jax.cells import (
    CellLeaves,
    CellPlan,
    cell_plan,
    gathered,
    lane_leaves,
    lane_plan,
    leaves_on_the_grid,
    lower_on_cells,
    reads_a_period_column,
)
from gaspatchio_jax.checks import FlagBook, current_book, flag, to_the_horizon
from gaspatchio_jax.horizon import Horizon, widen
from gaspatchio_jax.interning import ABSENT, ABSENT_DAY
from gaspatchio_jax.lowerings import LOWERINGS, SIZINGS, register
from gaspatchio_jax.state_graph_fold import (
    CHECKS as FOLD_CHECKS,
)
from gaspatchio_jax.state_graph_fold import (
    STAY_TOLERANCE,
    Edge,
    FoldInputs,
    FoldOutputs,
    Product,
    as_probabilities,
    discount_factors,
    fold,
    is_a_chance,
    past_cells_failed,
    past_lane_failed,
    product_of,
    reach_of,
    width_of,
)
from gaspatchio_jax.typed import JNP_OF, DomainRefused, Value, carried_to

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from gaspatchio_jax.capability import NodeRecord
    from gaspatchio_jax.plan import LoweringContext

__all__ = [
    "AMOUNT_READS",
    "DOORS",
    "KIND",
    "Door",
    "Finding",
    "InspectionContext",
    "from_nought",
    "horizon_read",
    "inspect_product",
    "is_stream_term",
    "product_id",
    "stream_term",
    "trees_read_by_a_fold",
]

KIND: Final = "state_graph"
_PREFIX: Final = "state_graph:"
_ID_HEX: Final = 12
_OCCUPANCY: Final = "state_graph.occupancy"
_CASHFLOW: Final = "state_graph.cashflow"
_HELD: Final = "state_graph.held"
_VALUE0: Final = "state_graph.value0"
_MOVEMENTS: Final = "state_graph.movements"
DOORS: Final[frozenset[str]] = frozenset(
    {_OCCUPANCY, _CASHFLOW, _HELD, _VALUE0, _MOVEMENTS}
)
# The three reads a stream's amount multiplies (section 17.2).
AMOUNT_READS: Final[frozenset[str]] = frozenset({_CASHFLOW, _HELD, _VALUE0})
_DISCOUNTED: Final[frozenset[str]] = frozenset({_HELD, _VALUE0})

_LIVES: Final = "17.1"
_STREAMS: Final = "17.2"
_COUNTS: Final = "17.3"
# The stream a count of moves is folded as: one life paid 1 on each move
# counted, never a stream of the product's and never valued (section 17.3).
_MOVEMENTS_PAYMENT: Final = "__state_graph_movements"
# Any state, on one side of a move a count names.
_WILDCARD: Final = "*"
# A read of each policy's start carries the column and the listed starts first.
_START_OPERANDS: Final = 2
_SECTION: Final = "17"

_DISCOUNT_FACTOR: Final = "curve.discount_factor"
_BOUNDARIES: Final = "projection_frame.t_years"
# The check a stream's own amount answers to; the fold never reads the amount.
_AMOUNT_CHECK: Final = "state_graph.amount"
# The operations a clocked state's tree may read: each acts on one value.
_ONE_VALUE: Final[frozenset[str]] = frozenset(
    operation.identifier for operation in VOCABULARY if operation.one_value
) | {"when_then"}
_POLARS: Final = "run this model on Polars"
_MONTHS_OFF_AXIS: Final = frozenset({"weekly", "daily"})
_I64_MAX: Final = int(np.iinfo(np.int64).max)
_A_RATE: Final = "a rate that reads across the frame's periods"
# The date operations that read one date at each cell, not a list of them.
_READS_ONE_DATE: Final[frozenset[str]] = frozenset(
    {"date.months_between", "date.to_period", "date.offset_by", "excel.days"}
)


def product_id(fingerprint: str) -> str:
    """Return the id of the node one product's fingerprint names (section 8.1)."""
    return _PREFIX + fingerprint.removeprefix("sha256:")[:_ID_HEX]


@dataclass(frozen=True, slots=True)
class Finding:
    """One refusal an inspection reports, naming the node it is about."""

    where: str
    what: str
    move: str
    clause: str


@dataclass(frozen=True, slots=True)
class Door:
    """One line's read of a product: its node, its call and the types it reads."""

    node_id: str
    call: Call
    read_dtypes: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class InspectionContext:
    """What an inspection of one product can ask of the document around it."""

    record: NodeRecord
    doors: Sequence[Door]


def inspect_product(
    node: Mapping[str, object], ctx: InspectionContext
) -> list[Finding]:
    """Return what about one product and its valuations this engine refuses.

    Asked before the book is read. A ``given`` the product does not declare,
    a stream it does not make, a tree outside what a state's cells can hold,
    and a period length the valuation has no way to read are each refused by
    name, on the node that wrote them.

    Args:
        node: The ``state_graph`` node, its payload under ``state_graph``.
        ctx: The record of the node and the lines reading it.

    Returns:
        Every finding, empty for a product this engine folds.

    """
    payload = cast("Mapping[str, Any]", node[KIND])
    product = product_of(payload)
    found = _tree_findings(payload, product, ctx.record, ctx.doors)
    for entry in payload["entries"]:
        found.extend(_entry_findings(entry, ctx.record))
    found.extend(_clock_findings(payload, ctx.record))
    for door in ctx.doors:
        found.extend(_door_findings(door, payload, product))
    return found


def _tree_findings(
    payload: Mapping[str, Any],
    product: Product,
    record: NodeRecord,
    doors: Sequence[Door],
) -> list[Finding]:
    """Return what about a payload's trees this engine cannot evaluate."""
    found: list[Finding] = []
    seeded = _entries_seeded_with_a_date(payload, product, doors)
    read_by_a_fold = {id(tree) for tree in trees_read_by_a_fold(payload, doors)}
    for tree, state, said in _trees_of(payload):
        clocked = state in product.clocks
        found.extend(_a_tree_s_findings(tree, record, said, clocked=clocked))
        if id(tree) in read_by_a_fold:
            found.extend(_a_period_date_read_as_one(tree, payload, record, said))
        if _is_a_date(tree, payload, record.read_dtypes, seeded):
            found.append(
                Finding(
                    record.node_id,
                    f"{said} reads a date, which is no rate and no number a "
                    "state graph can move lives by",
                    "read the number the date stands for in the model, as its "
                    "own column, and use that column here",
                    _SECTION,
                )
            )
    return found


def _trees_of(
    payload: Mapping[str, Any],
) -> Iterator[tuple[dict[str, Any], str | None, str]]:
    """Yield each rate and pattern, the state whose cells read it, and its words.

    A pattern on a move stands on no state's cells: section 17 reads only a
    payment while in a state there, so such a pattern may read across periods
    whichever state the move leaves, and its state is None.
    """
    for move in payload["transitions"]:
        src, dst = move["from"], move["to"]
        rate = "intensity" if "intensity" in move else "probability"
        yield move[rate], src, f"the rate of the move {src!r} -> {dst!r}"
    for stream in payload["payments"]:
        if stream["pattern"] is None:
            continue
        said = f"the pattern of the payment {stream['name']!r}"
        yield stream["pattern"], stream.get("while_in"), said


def _states_a_fold_reads(product: Product, doors: Sequence[Door]) -> set[str]:
    """Return the states some read of this product stands lives in.

    A clocked ``given`` is one of them whether or not a life can come back to
    it: ``first_periods`` answers the first period on its *grid*, None where no
    life returns, but every seeded life stands on its seed lane from the start
    and the fold reads the state's rates and patterns there.
    """
    reached: set[str] = set()
    for door in doors:
        for given in _starts_named(door.call):
            if given not in product.states:
                continue
            reached.add(given)
            first = first_periods(
                product.states, product.edges, given, seeded=given in product.clocks
            )
            reached |= {state for state, at in first.items() if at is not None}
    return reached


def trees_read_by_a_fold(
    payload: Mapping[str, Any], doors: Sequence[Door]
) -> Iterator[Mapping[str, Any]]:
    """Yield each rate and pattern some read of this product actually evaluates.

    A fold reads a rate out of a state, or a payment's pattern, only if the
    lives it starts can stand in that state: others are held at zero without
    being read, by the same ``first_periods`` a fold takes its cells from
    (:func:`_states_a_fold_reads`).
    """
    product = product_of(payload)
    reached = _states_a_fold_reads(product, doors)
    for move in payload["transitions"]:
        if move["from"] in reached:
            yield move["intensity" if "intensity" in move else "probability"]
    streams_reached = {part.name for part in product.payments if part.state in reached}
    for stream in payload["payments"]:
        if stream["pattern"] is not None and stream["name"] in streams_reached:
            yield stream["pattern"]


def _a_tree_s_findings(
    tree: dict[str, Any],
    record: NodeRecord,
    said: str,
    *,
    clocked: bool,
) -> list[Finding]:
    """Return what about one tree this engine cannot evaluate on its state's cells."""
    found: list[Finding] = []
    for node in _walked(tree):
        name = _operation_of(node)
        kind = node.get("op")
        if kind in ("state", "engine_native"):
            found.append(_off_the_grid(record, said, "a running balance"))
            continue
        if name is None:
            continue
        if clocked and name not in _ONE_VALUE:
            found.append(_off_the_grid(record, said, f"{name!r}"))
            continue
        if name in SIZINGS:
            found.append(_reads_the_axis(record, said, name))
            continue
        if name == "is_in" and _members_of(node).get("op") != "lit":
            found.append(
                Finding(
                    record.node_id,
                    f"{said} tests a value against a set per policy, which this "
                    "engine does not evaluate on a state graph's cells",
                    f"write the members into the formula, or {_POLARS}",
                    _SECTION,
                )
            )
            continue
        registered = LOWERINGS.get(name)
        if registered is None:
            found.append(_not_lowered(record, said, name))
            continue
        status = registered[1].status_of(node, record)
        if status.status != "lowered":
            found.append(
                Finding(
                    record.node_id,
                    f"{said} reads {name!r}, and {status.condition}",
                    _POLARS,
                    status.clause or _SECTION,
                )
            )
    return found


def _clock_findings(payload: Mapping[str, Any], record: NodeRecord) -> list[Finding]:
    """Return what about a product's clocks this engine does not fold."""
    return [
        Finding(
            record.node_id,
            f"the clock of {state!r} pools at {clock['ultimate_after']!r}, and a "
            "rung is a count a life reaches by staying in the state",
            "declare the clock with a whole number of one or more for "
            "ultimate_after, or leave it out for the full grid",
            _SECTION,
        )
        for state, clock in payload["clocks"].items()
        if clock["ultimate_after"] is not None and clock["ultimate_after"] < 1
    ]


def _entry_findings(entry: Mapping[str, Any], record: NodeRecord) -> list[Finding]:
    """Return what about one value at entry this engine cannot evaluate."""
    name = entry["name"]
    said = f"the value at entry {name!r}"
    found: list[Finding] = []
    for node in _walked(entry["expr"]):
        operation = _operation_of(node)
        if operation is None:
            continue
        if operation in SIZINGS:
            found.append(_reads_the_axis(record, said, operation))
            continue
        registered = LOWERINGS.get(operation)
        if registered is None:
            found.append(_not_lowered(record, said, operation))
    return found


def _reads_the_axis(record: NodeRecord, said: str, name: str) -> Finding:
    """Return the refusal of a tree laying the projection's axis on a state's cells."""
    return Finding(
        record.node_id,
        f"{said} reads the projection's own axis through {name!r}, "
        "which this engine does not evaluate on a state graph's cells",
        "build the value as a column on the frame and read the column there",
        _SECTION,
    )


def _off_the_grid(record: NodeRecord, said: str, written: str) -> Finding:
    """Return the refusal of a tree that does not act on one value at a time."""
    return Finding(
        record.node_id,
        f"{said} reads {written}, and a clocked state's rate acts on one value "
        "at a time: 'the previous period' has no single meaning on its grid",
        "build the per-period part as its own column and read the column in the rate",
        _SECTION,
    )


def _not_lowered(record: NodeRecord, said: str, name: str) -> Finding:
    """Return the refusal of a call this engine has no lowering for."""
    return Finding(
        record.node_id,
        f"{said} reads {name!r}, which acts on one value and which this engine "
        "does not lower on a state graph's cells",
        _POLARS,
        _SECTION,
    )


def _operation_of(node: Mapping[str, Any]) -> str | None:
    """Return the identifier one node of a payload tree names, or None for a leaf."""
    kind = node.get("op")
    if kind == "call":
        return str(node["name"])
    if kind == "binop":
        return str(node["kind"])
    if kind == "when_then":
        return "when_then"
    return None


def _members_of(node: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return what an ``is_in`` tests against."""
    return cast("Mapping[str, Any]", node["args"][1])


def _walked(tree: Mapping[str, Any]) -> Iterator[Mapping[str, Any]]:
    """Yield every node of one payload tree, a literal's members left out."""
    yield tree
    for key in ("left", "right", "cond", "then", "otherwise"):
        child = tree.get(key)
        if isinstance(child, dict):
            yield from _walked(child)
    for argument in tree.get("args") or ():
        if isinstance(argument, dict) and "values" not in argument:
            yield from _walked(argument)


def _a_period_date_read_as_one(
    tree: Mapping[str, Any],
    payload: Mapping[str, Any],
    record: NodeRecord,
    said: str,
) -> list[Finding]:
    """Return the refusal of a date operation over a value at entry per period.

    A comparison reads such an entry period by period, on every side. These
    four read one date at each cell, and a list of dates at entry is not one.
    """
    per_period = {
        str(entry["name"])
        for entry in payload["entries"]
        if _is_a_date(entry["expr"], payload, record.read_dtypes)
        and reads_a_period_column(
            payload_tree_from_json(entry["expr"]), record.read_dtypes
        )
    }
    if not per_period:
        return []
    for node in _walked(tree):
        name = _operation_of(node)
        if name not in _READS_ONE_DATE:
            continue
        for operand in node.get("args") or ():
            for inner in _walked(operand):
                if inner.get("op") == "at_entry" and inner["name"] in per_period:
                    return [
                        Finding(
                            record.node_id,
                            f"{said} reads {name!r} over the value at entry "
                            f"{inner['name']!r}, which holds a date per period, "
                            "and this operation reads one date at each cell",
                            "compare the date as it stands, which reads it per "
                            "period, or fix the value at entry from a column "
                            "holding one date per policy",
                            _SECTION,
                        )
                    ]
    return []


def _is_a_date(
    tree: Mapping[str, Any],
    payload: Mapping[str, Any],
    read_dtypes: Mapping[str, str],
    seeded: frozenset[str] = frozenset(),
) -> bool:
    """Return whether a tree's own value is a date, as far as the document states."""
    kind = tree.get("op")
    if kind == "col":
        return "date" in read_dtypes.get(str(tree["name"]), "")
    if kind == "lit":
        return "date" in tree
    if kind == "at_entry":
        name = str(tree["name"])
        return name in seeded or any(
            entry["name"] == name
            and _is_a_date(entry["expr"], payload, read_dtypes, seeded)
            for entry in payload["entries"]
        )
    if kind == "when_then":
        return _is_a_date(tree["then"], payload, read_dtypes, seeded) or _is_a_date(
            tree["otherwise"], payload, read_dtypes, seeded
        )
    if kind == "call":
        registered = LOWERINGS.get(str(tree.get("name") or ""))
        return registered is not None and registered[1].answers_carrier == "date"
    return False


def _entries_seeded_with_a_date(
    payload: Mapping[str, Any], product: Product, doors: Sequence[Door]
) -> frozenset[str]:
    """Return the values at entry some read of this product seeds with a date."""
    names = {str(entry["name"]): str(entry["state"]) for entry in payload["entries"]}
    seeded: set[str] = set()
    for door in doors:
        start = _start_of(door.call, payload, product)
        for given in start.listed:
            if given not in product.clocks:
                continue
            declared = [name for name, state in names.items() if state == given]
            own = _own_seeds(start, payload, product, given)
            for name, seed in zip(declared, own[1:], strict=False):
                if isinstance(seed, Col) and "date" in door.read_dtypes.get(
                    seed.name, ""
                ):
                    seeded.add(name)
    return frozenset(seeded)


def _door_findings(
    door: Door, payload: Mapping[str, Any], product: Product
) -> list[Finding]:
    """Return what about one line's reading of a product this engine refuses."""
    attrs = dict(door.call.attrs)
    starts = _start_findings(door, product)
    if starts:
        return starts
    state = attrs.get("state")
    if isinstance(state, str) and state not in product.states:
        return [
            Finding(
                door.node_id,
                f"this line reads the state {state!r}, and {product.name!r} "
                "declares no such state",
                "name one of the product's states",
                _LIVES,
            )
        ]
    name = door.call.name
    if name in AMOUNT_READS and not _stream_named(payload, str(attrs.get("payment"))):
        return [
            Finding(
                door.node_id,
                f"this line values the stream {attrs['payment']!r}, and "
                f"{product.name!r} declares no such payment",
                "name a stream the product pays or collects, as g.pays(...) or "
                "g.collects(...) names it",
                _STREAMS,
            )
        ]
    if name == _MOVEMENTS and _moves_of(door.call, product) is None:
        return [
            Finding(
                door.node_id,
                f"this line counts the move ({attrs.get('src')!r}, "
                f"{attrs.get('dst')!r}), which {product.name!r} does not make",
                "count a move the product declares, naming its two states, or "
                "'*' on one side for every move into or out of the other",
                _COUNTS,
            )
        ]
    return _operand_findings(door, payload, product)


def _start_findings(door: Door, product: Product) -> list[Finding]:
    """Return what about where a read's lives start this engine refuses.

    A read naming ``given`` starts every life there. A read carrying none
    reads each policy's start off its first operand and lists the starts
    after it, each a state of the product, once (section 17.1).
    """
    call = door.call
    if not _reads_a_start_column(call):
        given = str(dict(call.attrs).get("given"))
        written = [
            arg.value
            for arg in call.args
            if isinstance(arg, Lit) and isinstance(arg.value, tuple)
        ]
        if written:
            return [
                Finding(
                    door.node_id,
                    f"this line names given={given!r} and carries the list of "
                    f"starts {list(written[0])}: a read naming one start carries "
                    "no list, and one reading each policy's start off a column "
                    "carries no given, so where its lives start cannot be read",
                    "export the artifact again from the run that wrote the line",
                    _LIVES,
                )
            ]
        if given in product.states:
            return []
        return [
            Finding(
                door.node_id,
                f"this line starts its lives in {given!r}, and "
                f"{product.name!r} declares no such state",
                f"name one of the product's states: given={product.states[0]!r} "
                "starts them in its first",
                _LIVES,
            )
        ]
    listed = _listed(call)
    if listed is None:
        return [
            Finding(
                door.node_id,
                "this line carries no given, and no list of starts after its "
                "first operand: a read of each policy's start off a column "
                "carries the column first, then the starts it lists",
                "export the artifact again from the run that wrote the line",
                _LIVES,
            )
        ]
    if all(one in product.states for one in listed) and len(set(listed)) == len(listed):
        return []
    known = ", ".join(repr(state) for state in product.states)
    return [
        Finding(
            door.node_id,
            f"this line lists the starts {list(listed)}, which are not each a "
            f"state of {product.name!r} once",
            f"list each start once, naming the product's states: {known}",
            _LIVES,
        )
    ]


def _stream_named(payload: Mapping[str, Any], payment: str) -> bool:
    """Return whether a product makes a stream under this name."""
    return any(stream["name"] == payment for stream in payload["payments"])


def _seeds_wanted(payload: Mapping[str, Any], product: Product, given: str) -> int:
    """Return how many operands of a read seed its lives."""
    if given not in product.clocks:
        return 0
    return 1 + sum(1 for entry in payload["entries"] if entry["state"] == given)


def _reads_a_start_column(call: Call) -> bool:
    """Return whether a read takes each policy's start off a column.

    Such a call carries no ``given`` attribute: its first operand is the
    column, its second the sequence of the starts the line lists (17.1).
    """
    return all(key != "given" for key, _ in call.attrs)


def _listed(call: Call) -> tuple[str, ...] | None:
    """Return the starts a read of a start column lists, or None if it lists none."""
    if len(call.args) < _START_OPERANDS:
        return None
    written = call.args[1]
    if not isinstance(written, Lit) or not isinstance(written.value, tuple):
        return None
    if not written.value or not all(isinstance(one, str) for one in written.value):
        return None
    return tuple(str(one) for one in written.value)


def _starts_named(call: Call) -> tuple[str, ...]:
    """Return every state a read starts lives in: its ``given``, or its list."""
    if _reads_a_start_column(call):
        return _listed(call) or ()
    return (str(dict(call.attrs).get("given")),)


def _owned(payload: Mapping[str, Any], states: Sequence[str]) -> list[str]:
    """Return the values at entry fixed on entry to any of ``states``, by name."""
    return sorted(
        str(entry["name"]) for entry in payload["entries"] if entry["state"] in states
    )


def _seeds_listed(
    payload: Mapping[str, Any], product: Product, listed: Sequence[str]
) -> int:
    """Return how many seeds a read of a start column carries.

    ``time_in`` and every value at entry any clocked listed start owns, by
    name, where a listed start keeps a clock; none where none does.
    """
    clocked = [state for state in listed if state in product.clocks]
    return 1 + len(_owned(payload, clocked)) if clocked else 0


@dataclass(frozen=True, slots=True)
class _Start:
    """Where a read's lives start, and the operands that value them.

    Attributes:
        given: The state every life starts in, or None where each policy's
            start is read off a column.
        column: The tree naming each policy's start, or None.
        listed: The starts the line lists, in its order: ``(given,)`` for a
            read naming one.
        seeds: The seeds as the line wrote them.
        discount: The discount, for a held reserve or a value at the start.

    """

    given: str | None
    column: OpNode | None
    listed: tuple[str, ...]
    seeds: tuple[OpNode, ...]
    discount: OpNode | None


def _start_of(call: Call, payload: Mapping[str, Any], product: Product) -> _Start:
    """Return where one read's lives start, its seeds and its discount."""
    discounted = call.name in _DISCOUNTED
    if not _reads_a_start_column(call):
        given = str(dict(call.attrs).get("given"))
        wanted = _seeds_wanted(payload, product, given)
        return _Start(
            given,
            None,
            (given,),
            call.args[:wanted],
            call.args[wanted] if discounted and len(call.args) > wanted else None,
        )
    listed = _listed(call) or ()
    end = _START_OPERANDS + _seeds_listed(payload, product, listed)
    return _Start(
        None,
        call.args[0],
        listed,
        call.args[_START_OPERANDS:end],
        call.args[end] if discounted and len(call.args) > end else None,
    )


def _own_positions(
    start: _Start, payload: Mapping[str, Any], product: Product, given: str
) -> tuple[int, ...]:
    """Return where, among a read's seeds, those of the lives starting in ``given``.

    In the order a read naming ``given=`` carries them: ``time_in``, then the
    values at entry ``given`` owns, as the payload writes them. None for a
    start with no clock, which takes no seed.
    """
    if given not in product.clocks or not start.seeds:
        return ()
    if start.column is None:
        return tuple(range(len(start.seeds)))
    owned = _owned(payload, [one for one in start.listed if one in product.clocks])
    at = {name: 1 + position for position, name in enumerate(owned)}
    mine = [
        at[str(entry["name"])]
        for entry in payload["entries"]
        if entry["state"] == given and str(entry["name"]) in at
    ]
    return (0, *(position for position in mine if position < len(start.seeds)))


def _own_seeds(
    start: _Start, payload: Mapping[str, Any], product: Product, given: str
) -> tuple[OpNode, ...]:
    """Return the seeds a read naming ``given=`` would carry, in its order."""
    return tuple(
        start.seeds[at] for at in _own_positions(start, payload, product, given)
    )


def _moves_of(call: Call, product: Product) -> tuple[Edge, ...] | None:
    """Return the declared moves a count reads, a wildcard expanded, or None.

    ``('*', dst)`` is every move into ``dst`` and ``(src, '*')`` every move
    out of ``src``, in ``(from, to)`` order: the order a payment on the same
    pair expands to and sums in (section 17.3). None where both sides are a
    wildcard, or no declared move matches.
    """
    attrs = dict(call.attrs)
    src, dst = str(attrs.get("src")), str(attrs.get("dst"))
    if src == _WILDCARD and dst == _WILDCARD:
        return None
    moves = tuple(
        edge
        for edge in product.edges
        if src in (_WILDCARD, edge[0]) and dst in (_WILDCARD, edge[1])
    )
    return moves or None


def _counting(payload: Mapping[str, Any], moves: Sequence[Edge]) -> dict[str, Any]:
    """Return the payload a count of ``moves`` is folded from.

    The product's own, its streams replaced by one paying 1 on each move
    counted with no pattern: a count's cash is what that stream's cash is,
    to the bit, and the product's payload and fingerprint are untouched.
    """
    return {
        **payload,
        "payments": [
            {
                "name": _MOVEMENTS_PAYMENT,
                "on": [{"from": src, "to": dst} for src, dst in moves],
                "timing": "end_of_period",
                "pattern": None,
            }
        ],
    }


def _operand_findings(
    door: Door, payload: Mapping[str, Any], product: Product
) -> list[Finding]:
    """Return what about a read's seeds and its discount this engine refuses."""
    name = door.call.name
    discounted = name in _DISCOUNTED
    if _reads_a_start_column(door.call):
        listed = _listed(door.call) or ()
        wanted = 2 + _seeds_listed(payload, product, listed) + int(discounted)
        said = f"the starts {list(listed)}"
    else:
        given = str(dict(door.call.attrs)["given"])
        wanted = _seeds_wanted(payload, product, given) + int(discounted)
        said = repr(given)
    args = door.call.args
    if len(args) != wanted:
        return [
            Finding(
                door.node_id,
                f"this line's call to {name} carries {len(args)} operands where "
                f"{said} and a valuation need {wanted}",
                "export the artifact again from the run that wrote the line",
                _STREAMS if name in AMOUNT_READS else _LIVES,
            )
        ]
    needs_years = any(kind == "intensity" for kind in product.kinds.values())
    annual = str(payload["time_axis"].get("intensity_basis")) == "annual"
    no_years = np.isnan(product.period_years)
    if discounted and no_years:
        return [
            Finding(
                door.node_id,
                f"this line discounts {product.name!r} on an axis that states "
                "no length in years, so no factor can be read",
                "lay the projection monthly, quarterly, semi-annually or "
                "annually, or discount it off this engine",
                _STREAMS,
            )
        ]
    if needs_years and annual and no_years:
        return [
            Finding(
                door.node_id,
                f"{product.name!r} converts an annual force on an axis that "
                "states no length in years",
                "lay the projection on a whole number of months, or quote the "
                "force per period",
                _LIVES,
            )
        ]
    if discounted:
        return _discount_findings(door, args[-1])
    return []


def _discount_findings(door: Door, tree: OpNode) -> list[Finding]:
    """Return what about a read's discount this engine refuses from the document."""
    kind = _discount_kind(tree)
    if kind == "curve":
        return []
    if kind == "factor":
        return [
            Finding(
                door.node_id,
                "this line's discount reads a discount factor other than at the "
                "projection's boundaries, and a valuation's discount is an annual "
                "effective rate per policy or a Curve read whole",
                "value the product again, passing discount= a rate or the Curve itself",
                _STREAMS,
            )
        ]
    if reads_a_period_column(tree, door.read_dtypes):
        return [_per_period_rate(door.node_id)]
    return []


def _per_period_rate(where: str) -> Finding:
    """Return the refusal of a discount rate that differs by period."""
    return Finding(
        where,
        "this line discounts on a rate that differs by period, and whether "
        "such a rate is a spot or a forward decides the factor",
        "pass the Curve the rates came from as discount=, read whole; or one "
        "annual effective rate per policy",
        _STREAMS,
    )


def _discount_kind(tree: OpNode) -> str:
    """Return ``rate``, ``curve`` or ``factor``, as the core reads a discount."""
    if (
        isinstance(tree, Call)
        and tree.name == _DISCOUNT_FACTOR
        and len(tree.args) == 1
        and isinstance(tree.args[0], Call)
        and tree.args[0].name == _BOUNDARIES
    ):
        return "curve"
    written = canonical_bytes(tree)
    return "factor" if _DISCOUNT_FACTOR.encode() in written else "rate"


def horizon_read(
    record: NodeRecord,
    records: Mapping[str, NodeRecord],
    payload: Mapping[str, Any],
) -> str | None:
    """Return the read of a product's node that lays its boundaries, or None."""
    name = payload["time_axis"].get("periods")
    if not isinstance(name, str):
        return None
    return next(
        (
            read
            for read in record.reads
            if read in records and records[read].column == name
        ),
        None,
    )


# A fold's arrays, each named by the field a door reads it under.
type _Fields = dict[str, Value]


def _zero_axis_guard(zero_like: jax.Array) -> jax.Array:
    """Return an opaque zero, so a +0.0 added is one the compiler cannot see."""
    barrier: Any = lax.optimization_barrier
    return cast("jax.Array", barrier(jnp.zeros_like(zero_like)))


def _opaque_zero() -> jax.Array:
    """Return an opaque scalar zero."""
    return _zero_axis_guard(jnp.zeros(()))


def _folded(call: Call, ctx: LoweringContext) -> _Fields:
    """Return the fold this read is answered from, folding it at most once.

    **Once per batch for one valuation.** Keyed by the product, the state the
    lives start in and the operand bytes, so every read of one valuation is
    one fold; and the memo also answers occupancy and a cashflow, which read
    no discount, from any fold of the same product and ``given``, under the
    seeds that started it. A discounted read keys in its discount. A read of
    each policy's start off a column is keyed by the column and the starts it
    lists in place of ``given``, and a count of moves by the moves as well:
    it is folded on its own, paying 1 on them and no stream of the product.

    Raises:
        DomainRefused: From anything that can only be told while the operands
            are read: a seed or an entry that is not one value per policy, a
            per-period rate or a curve of another length than the run's.

    """
    attrs = dict(call.attrs)
    fingerprint = str(attrs["fingerprint"])
    product_node = product_id(fingerprint)
    payload = ctx.state_graph_payload(product_node)
    moves: tuple[Edge, ...] | None = None
    if call.name == _MOVEMENTS:
        moves = _moves_of(call, product_of(payload))
        if moves is None:  # pragma: no cover -- the inspection refuses it first
            message = "a count of moves reached the fold naming no declared move"
            raise AssertionError(message)
        payload = _counting(payload, moves)
    product = product_of(payload)
    start = _start_of(call, payload, product)
    seeds, discount = start.seeds, start.discount
    # The written operands are what the core names a valuation by: a seed moved
    # by a write read from the valuation's own lives holds it, so a later read
    # of the same text is the same fold, whatever version it stands on.
    base = f"{fingerprint}|{_form(start)}|{_written(seeds)}"
    if moves is not None:
        base += "|moves=" + ",".join(f"{src}>{dst}" for src, dst in moves)
    tail = "|none" if discount is None else f"|{_written((discount,))}"
    held = ctx.machines.get(base + tail)
    if held is not None:
        return held
    if discount is None:
        shared = ctx.machines.get(base)
        if shared is not None:
            return shared
    discount_ctx = ctx
    if discount is None and moves is None:
        # Whatever a discounted read of this valuation will fold, this one
        # shares: its own answer reads no discount, and asking for it first
        # must not cost a second fold.
        other = _a_discounted_door(ctx, product_node, start, payload, product)
        if other is not None:
            discount = _start_of(other.call, payload, product).discount
            discount_ctx = ctx.on_node(other.node_id)
            if discount is not None:
                tail = f"|{_written((discount,))}"
    book = current_book()
    first = len(book.entries)
    valuation = _Valuation(
        call,
        ctx,
        product_node,
        payload,
        product,
        start.given or "",
        seeds,
        discount,
        discount_ctx,
    )
    answered = (
        _fold_product(valuation)
        if start.column is None
        else _fold_each_start(valuation, start)
    )
    to_the_horizon(book, first, _frame_axes(ctx, product_node))
    ctx.machines[base + tail] = answered
    ctx.machines.setdefault(base, answered)
    return answered


def _form(start: _Start) -> str:
    """Return where a valuation's lives start, as its memo key names it."""
    if start.column is None:
        return str(start.given)
    return f"start:{_written((start.column,))}:{','.join(start.listed)}"


def _named_operands(start: _Start) -> tuple[OpNode, ...]:
    """Return every operand a valuation's lives start from: a start column, seeds."""
    column = () if start.column is None else (start.column,)
    return (*column, *start.seeds)


def _a_discounted_door(
    ctx: LoweringContext,
    product_node: str,
    start: _Start,
    payload: Mapping[str, Any],
    product: Product,
) -> Door | None:
    """Return a read of this valuation that carries a discount, if the run has one.

    One valuation means the same seeds as they stand at this read, so a door
    that wrote them identically against another version of a column is not one.
    """
    written = _written(start.seeds)
    resolved = _resolved(_named_operands(start), ctx)
    for door in ctx.doors_reading(product_node):
        if door.call.name not in _DISCOUNTED:
            continue
        other = _start_of(door.call, payload, product)
        if (
            other.discount is not None
            and _form(other) == _form(start)
            and _written(other.seeds) == written
            and _resolved(_named_operands(other), ctx.on_node(door.node_id)) == resolved
            and _discount_is_held(ctx, door, other.discount)
        ):
            return door
    return None


def _written(trees: Sequence[OpNode]) -> str:
    """Return operands as the line wrote them: the name of a valuation."""
    return b"".join(canonical_bytes(one) for one in trees).hex()


def _resolved(trees: Sequence[OpNode], ctx: LoweringContext) -> str:
    """Return the versioned read of every column ``trees`` name, as ``ctx`` reads it.

    Two lines can write one seed against two versions of its column. They name
    one valuation only where those versions are one: a later read after a
    move is the same fold, but a read borrowing a discount from another line
    must not fold that other line's seeds.
    """
    named = sorted({name for one in trees for name in _columns_named(one)})
    return ",".join(str(ctx.version_read(name)) for name in named)


def _discount_is_held(ctx: LoweringContext, door: Door, discount: OpNode) -> bool:
    """Return whether a door's discount can be read at this point of the run.

    A later line's discount may stand on a column this run has not reached
    -- one computed after, or from, the read asking -- and borrowing it there
    would refuse a valid model to save a fold.
    """
    wanted = _columns_named(discount)
    record = ctx.record(door.node_id)
    return all(
        ctx.is_held(read) for read in record.reads if ctx.record(read).column in wanted
    )


def _columns_named(tree: OpNode) -> frozenset[str]:
    """Return every column a tree names."""
    found: set[str] = set()
    stack = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, Col):
            found.add(node.name)
        elif isinstance(node, Call):
            stack.extend(node.args)
        elif isinstance(node, BinOp):
            stack.extend((node.left, node.right))
        elif isinstance(node, WhenThen):
            stack.extend((node.cond, node.then, node.otherwise))
    return frozenset(found)


def _frame_axes(ctx: LoweringContext, product_node: str) -> tuple[jax.Array, ...]:
    """Return every per-period axis the product's reads stand on, as active masks."""
    values = [
        ctx.held(read) for read in ctx.record(product_node).reads if ctx.is_held(read)
    ]
    found: dict[int, jax.Array] = {}
    for value in values:
        if value.shape == "list" and value.horizon is not None:
            found[id(value.horizon.active)] = value.horizon.active
    return tuple(found.values())


@dataclass(frozen=True, slots=True)
class _Valuation:
    """One read's valuation: the product, where its lives start and how it is valued."""

    call: Call
    ctx: LoweringContext
    product_node: str
    payload: Mapping[str, Any]
    product: Product
    given: str
    seeds: tuple[OpNode, ...]
    discount: OpNode | None
    discount_ctx: LoweringContext
    # ``[B]``: the policies this fold values, where each policy's start is read
    # off a column; None where every policy starts in ``given``.
    rows: jax.Array | None = None
    # The seeds as read, one per ``seeds``, where the caller read them first.
    held_seeds: tuple[Value, ...] | None = None


def _fold_product(valuation: _Valuation) -> _Fields:
    """Return one valuation's fold, every field a read of it can be answered from.

    Where the valuation values only the policies starting in ``given``
    (``rows``), every other policy is folded too, on noughts for its seeds,
    so the fold is laid out as the literal fold of ``given`` is; nothing it
    raises about them refuses the run, and their answer is read from the fold
    of their own start.
    """
    ctx = valuation.ctx
    book = current_book()
    first = len(book.entries)
    boundaries = _boundaries_of(ctx, valuation.product_node)
    bucket = boundaries.bucket - 1
    # Every policy runs its own periods, its start's or not: a fold of one
    # listed start is then laid out as the fold of that start for every
    # policy is, so each policy's answer is rounded as the literal form
    # rounds it. A policy starting elsewhere runs on noughts for seeds, and
    # its answer and its flags are left out (``_picked``, ``_held_to_rows``).
    periods = Horizon.over(
        jnp.maximum(boundaries.t - 1, 0),
        bucket=bucket,
        host=np.maximum(boundaries.lengths - 1, 0),
    )
    laying = _Laying(
        valuation, ctx.on_node(valuation.product_node), periods, boundaries, bucket
    )
    inputs = laying.inputs()
    named = laying.named_flags(inputs)
    outputs = fold(inputs, valuation.product)
    _raise_the_fold_s_flags(
        outputs, valuation.product, named, laying.discount_failed, ctx.node.node_id
    )
    if valuation.rows is not None:
        _held_to_rows(book, first, valuation.rows)
    return _fields_of(outputs, boundaries)


def _held_to_rows(book: FlagBook, first: int, rows: jax.Array) -> None:
    """Hold every flag raised since ``first`` to the policies ``rows`` names."""
    for position in range(first, len(book.entries)):
        entry = book.entries[position]
        mask = entry.mask
        if mask.ndim == 0 or mask.shape[0] != rows.shape[0]:
            continue
        held = rows.reshape(rows.shape + (1,) * (mask.ndim - 1))
        book.entries[position] = replace(entry, mask=mask & held)


def _fold_each_start(valuation: _Valuation, start: _Start) -> _Fields:
    """Return the fold of each policy's own start, each policy's answer picked.

    One fold per listed start, in the order the line lists them: each values
    the policies starting there, seeded as a read naming that start would
    seed them, and runs no period for the rest. A policy starting nowhere the
    line lists, nowhere the product declares, or nowhere at all, and one
    starting in a clocked state with a seed missing, is refused by name with
    the count of such policies (section 17.1).
    """
    ctx = valuation.ctx
    door = ctx.node.node_id
    product = valuation.product
    codes = _start_codes(cast("OpNode", start.column), ctx)
    listed = ", ".join(repr(state) for state in start.listed)
    written = _spelled("given=", cast("OpNode", start.column))
    absent = codes == ABSENT
    flag(
        "state_graph.start_missing",
        absent,
        where=f"{door}, {written}, starts=[{listed}]",
    )
    codes_of = {state: ctx.literal_code(state) for state in product.states}
    declared = reduce(
        jnp.logical_or,
        (codes == code for code in codes_of.values()),
        jnp.zeros(codes.shape, dtype=bool),
    )
    known = ", ".join(repr(state) for state in product.states)
    flag(
        "state_graph.start_unknown",
        ~absent & ~declared,
        where=f"{door}, {written}; the states of {product.name!r} are {known}",
    )
    for state in product.states:
        if state not in start.listed:
            flag(
                "state_graph.start_unlisted",
                codes == codes_of[state],
                where=f"{door}, starts=[{listed}] does not list {state!r}",
            )
    read = [_seed_read(tree, ctx) for tree in start.seeds]
    picked: list[tuple[jax.Array, _Fields]] = []
    for given in start.listed:
        rows = codes == codes_of[given]
        positions = _own_positions(start, valuation.payload, product, given)
        own: list[Value] = []
        for at in positions:
            value, missing = read[at]
            said = (
                _spelled("time_in=", start.seeds[at])
                if at == 0
                else f"entry= {_owned_name(start, valuation.payload, product, at)!r}"
            )
            flag(
                "state_graph.start_seed",
                rows & missing,
                where=f"{door}, {said} of the policies starting in {given!r}",
            )
            own.append(_seed_on(value, missing, rows))
        fields = _fold_product(
            replace(
                valuation,
                given=given,
                seeds=tuple(start.seeds[at] for at in positions),
                rows=rows,
                held_seeds=tuple(own),
            )
        )
        picked.append((rows, fields))
    return _picked(picked)


def _start_codes(tree: OpNode, ctx: LoweringContext) -> jax.Array:
    """Return each policy's start as the code of its text, ``[B]``.

    Raises:
        DomainRefused: If the start is not one text value per policy.

    """
    value = ctx.lower(tree)
    if value.shape == "list":
        raise DomainRefused(
            what=(
                "this line reads each policy's start off a value per period, "
                "and a policy starts in one state"
            ),
            move="pass given= a column holding one state's name per policy",
            clause=_LIVES,
        )
    if value.carrier != "code":
        raise DomainRefused(
            what=(
                f"this line reads each policy's start off a {value.dtype} value, "
                "and a start is the name of a state, as text"
            ),
            move="pass given= a column holding one state's name per policy",
            clause=_LIVES,
        )
    return value.array


def _seed_read(tree: OpNode, ctx: LoweringContext) -> tuple[Value, jax.Array]:
    """Return one seed of a read of each policy's start, and where it is missing.

    A seed column only such reads read may arrive with gaps (a policy starting
    in a state with no clock takes no seed): a gap arrives as a NaN, a whole
    number's gap in a double, and is read back as a whole number here.
    """
    value = ctx.lower(tree)
    if value.shape == "list":
        return value, jnp.zeros(value.array.shape[:1], dtype=bool)
    if value.carrier == "code":
        # A text seed's gap arrives as the absent code, never a value, and is
        # refused as a missing seed on a policy whose own start reads it.
        return value, value.array == ABSENT
    if value.carrier == "date":
        # So does a date's, as the absent day.
        return value, value.array == ABSENT_DAY
    if value.carrier != "f64":
        return value, jnp.zeros(value.array.shape[:1], dtype=bool)
    missing = jnp.isnan(value.array)
    stated = ctx.node.read_dtypes.get(tree.name, "") if isinstance(tree, Col) else ""
    if stated == "i64":
        whole = jnp.where(missing, 0.0, value.array).astype(JNP_OF["i64"])
        return Value(whole, "i64", "scalar", "i64"), missing
    return value, missing


def _seed_on(value: Value, missing: jax.Array, rows: jax.Array) -> Value:
    """Return a seed as the fold of one start reads it: nought off its policies.

    A policy starting elsewhere runs no period in this fold, and a policy
    missing the seed is refused, so neither is read: a nought stands in, so
    nothing that is not a seed reaches the fold's arithmetic.
    """
    if value.shape == "list":
        return value
    keep = rows & ~missing
    return replace(value, array=jnp.where(keep, value.array, 0))


def _owned_name(
    start: _Start, payload: Mapping[str, Any], product: Product, at: int
) -> str:
    """Return the name of the value at entry a read's seed at ``at`` carries."""
    owned = _owned(payload, [one for one in start.listed if one in product.clocks])
    return owned[at - 1]


def _spelled(argument: str, tree: OpNode) -> str:
    """Return an operand as the model passed it: ``given=af.status``."""
    if isinstance(tree, Col):
        name = tree.name
        shown = f"af.{name}" if name.isidentifier() else f"af[{name!r}]"
        return f"{argument}{shown}"
    return f"{argument} (an expression)"


def _picked(folds: Sequence[tuple[jax.Array, _Fields]]) -> _Fields:
    """Return each field read, policy by policy, from the fold of its own start.

    A policy starting in none of them is refused, and reads 0.0 meanwhile.
    """
    answers: _Fields = {}
    for name, field in folds[0][1].items():
        array = jnp.zeros_like(field.array)
        for rows, fields in reversed(folds):
            chosen = fields[name].array
            held = rows.reshape(rows.shape + (1,) * (chosen.ndim - 1))
            array = jnp.where(held, chosen, array)
        answers[name] = replace(field, array=array)
    return answers


def _boundaries_of(ctx: LoweringContext, product_node: str) -> Horizon:
    """Return the axis a product's lists stand on: each policy's own boundaries.

    Raises:
        DomainRefused: If the run laid no axis for this product.

    """
    if not ctx.is_held(product_node):
        raise DomainRefused(
            what=(
                "this run holds no count of each policy's boundaries for the "
                "product this line reads"
            ),
            move=(
                "run the engine on the document this frame exports, so the "
                "product's horizon is a column the run computed"
            ),
            clause=_LIVES,
        )
    horizon = ctx.held(product_node).horizon
    if horizon is None:  # pragma: no cover -- a defect, not a refusal
        message = "a state graph's axis carries no horizon"
        raise AssertionError(message)
    return horizon


class _Laying:
    """Lays one valuation's rates, patterns and seeds on the fold's cells."""

    def __init__(
        self,
        valuation: _Valuation,
        frame: LoweringContext,
        periods: Horizon,
        boundaries: Horizon,
        bucket: int,
    ) -> None:
        self._v = valuation
        self._frame = frame
        self._periods = periods
        self._boundaries = boundaries
        self._bucket = bucket
        product = valuation.product
        self._seeded = valuation.given in product.clocks
        self._seeded_entries: dict[str, Value] | None = None
        # ``[B]``: the rows whose discount failed, once the discount is laid.
        self.discount_failed: jax.Array = jnp.zeros(periods.t.shape[0], dtype=bool)
        self._first = first_periods(
            product.states, product.edges, valuation.given, seeded=self._seeded
        )
        self._plans = {
            state: cell_plan(
                horizon=bucket,
                ultimate_after=_rung_at(clock, bucket),
                first=self._first[state],
            )
            for state, clock in product.clocks.items()
        }
        self._past_plans = {
            state: cell_plan(
                horizon=bucket,
                ultimate_after=clock,
                first=self._first[state],
                past_the_rung=True,
            )
            for state, clock in product.clocks.items()
            if clock is not None and tail_len(bucket, clock) > 0
        }
        self._entries = {
            state: {
                str(entry["name"]): frame.lower(payload_tree_from_json(entry["expr"]))
                for entry in valuation.payload["entries"]
                if entry["state"] == state
            }
            for state in product.clocks
        }

    @property
    def _product(self) -> Product:
        return self._v.product

    def inputs(self) -> FoldInputs:
        """Return every array the fold reads."""
        seed = self._seed()
        rates, lane, past, past_lane = self._rates(seed)
        patterns, lane_patterns, past_patterns, past_lane_patterns = self._patterns(
            seed, grid_rates=rates, lane_rates=lane
        )
        return FoldInputs(
            probabilities=rates,
            lane=lane,
            patterns=patterns,
            discount=self._discount(),
            seed=seed,
            periods=self._periods.t.astype(jnp.int64),
            plans=self._plans,
            given=self._v.given,
            lane_patterns=lane_patterns,
            past_probabilities=past,
            past_lane=past_lane,
            past_patterns=past_patterns,
            past_lane_patterns=past_lane_patterns,
            past_plans=self._past_plans,
        )

    def named_flags(self, inputs: FoldInputs) -> dict[str, jax.Array]:
        """Flag each check by the move, the state or the stream that failed it.

        The fold's own three flags say only that a row failed: which move
        does not reach them. So the same checks are made here, over the
        rates and patterns the fold reads and the same cells it reads them
        on, while the names are in hand.

        Returns:
            Per check, ``[B]``: the rows caught here.

        """
        product = self._product
        door = self._v.ctx.node.node_id
        active = (
            jnp.arange(self._bucket, dtype=self._periods.t.dtype)[None, :]
            < self._periods.t[:, None]
        )
        caught = {
            check: jnp.zeros(active.shape[0], dtype=bool) for check in FOLD_CHECKS
        }
        opened = {state: self._opened(state, active) for state in product.states}
        for edge in product.edges:
            caught["probability"] = caught["probability"] | self._a_rate_s_flag(
                edge, inputs, opened[edge[0]], active, door
            )
        for state in product.states:
            caught["exits"] = caught["exits"] | self._a_state_s_flag(
                state, inputs, opened[state], active, door
            )
        caught["pool"] = self._pool_flags(inputs, door)
        return caught

    def _opened(self, state: str, active: jax.Array) -> jax.Array:
        """Return ``[B, T_b, W_s]``: the cells of ``state`` a life stands on."""
        clock = self._product.clocks.get(state)
        clocked = state in self._product.clocks
        reach = reach_of(
            self._plans[state] if clocked else None,
            self._first[state],
            self._bucket,
            width_of(clock, bucket=self._bucket, clocked=clocked),
        )
        return jnp.asarray(reach)[None, :, :] & active[:, :, None]

    def _a_rate_s_flag(
        self,
        edge: Edge,
        inputs: FoldInputs,
        opened: jax.Array,
        active: jax.Array,
        door: str,
    ) -> jax.Array:
        """Flag one move whose rate is not a chance on a cell a life stands on."""
        bad = jnp.any(opened & ~is_a_chance(inputs.probabilities[edge]), axis=(1, 2))
        if edge in inputs.lane:
            bad = bad | jnp.any(active & ~is_a_chance(inputs.lane[edge]), axis=1)
        src, dst = edge
        flag(
            "state_graph.probability",
            bad,
            where=f"{door}, the move {src!r} -> {dst!r}",
        )
        return bad

    def _a_state_s_flag(
        self,
        state: str,
        inputs: FoldInputs,
        opened: jax.Array,
        active: jax.Array,
        door: str,
    ) -> jax.Array:
        """Flag one state whose exits take more than its lives."""
        exits = [edge for edge in self._product.edges if edge[0] == state]
        stay = reduce(
            lambda held, edge: held - inputs.probabilities[edge],
            exits,
            jnp.ones(opened.shape[1:]),
        )
        bad = jnp.any(opened & ~(stay >= -STAY_TOLERANCE), axis=(1, 2))
        if self._seeded and state == self._v.given:
            lane = reduce(
                lambda held, edge: held - inputs.lane[edge],
                exits,
                jnp.ones(active.shape[1:]),
            )
            bad = bad | jnp.any(active & ~(lane >= -STAY_TOLERANCE), axis=1)
        flag("state_graph.exits", bad, where=f"{door}, the exits from {state!r}")
        return bad

    def _pool_flags(self, inputs: FoldInputs, door: str) -> jax.Array:
        """Flag each rate and pattern read off the rung its state pools at."""
        product = self._product
        rows = self._periods.t.shape[0]
        caught = jnp.zeros(rows, dtype=bool)
        for (src, dst), past in inputs.past_probabilities.items():
            bad = past_cells_failed(
                past,
                inputs.probabilities[src, dst],
                inputs.past_plans[src],
                inputs.periods,
                product.clocks[src],
            )
            flag("state_graph.pool", bad, where=f"{door}, the move {src!r} -> {dst!r}")
            caught = caught | bad
        for (src, dst), past in inputs.past_lane.items():
            bad = past_lane_failed(
                past, inputs.lane[src, dst], inputs, product.clocks[src]
            )
            flag("state_graph.pool", bad, where=f"{door}, the move {src!r} -> {dst!r}")
            caught = caught | bad
        for p, past in inputs.past_patterns.items():
            part = product.payments[p]
            bad = past_cells_failed(
                past,
                inputs.patterns[p],
                inputs.past_plans[part.state],
                inputs.periods,
                product.clocks[part.state],
            )
            flag("state_graph.pool", bad, where=f"{door}, the stream {part.name!r}")
            caught = caught | bad
        for p, past in inputs.past_lane_patterns.items():
            part = product.payments[p]
            bad = past_lane_failed(
                past, inputs.lane_patterns[p], inputs, product.clocks[part.state]
            )
            flag("state_graph.pool", bad, where=f"{door}, the stream {part.name!r}")
            caught = caught | bad
        return caught

    # -- The seeds: where each life starts.

    def _seed(self) -> jax.Array:
        """Return each life's periods already in ``given``, ``[B]``."""
        if not self._seeded:
            return jnp.zeros((self._periods.t.shape[0],), dtype=jnp.int64)
        months = self._seed_value(0, "its periods in the state")
        count = carried_to(months, "i64", clause=_LIVES).array
        # A count of the periods in the state is read on through the policy's
        # boundaries; one too large wraps the clock. A policy laying no boundary
        # counts nothing on, and a seed there says nothing.
        boundaries = self._boundaries.t.astype(jnp.int64)
        flag(
            "state_graph.seed",
            (boundaries > 0) & ((count < 0) | (count > _I64_MAX - boundaries)),
            where=self._v.ctx.node.node_id,
        )
        return count

    def _seed_value(self, position: int, said: str) -> Value:
        """Return one operand of a valuation's seeds, one value per policy.

        Raises:
            DomainRefused: If the operand holds a value per period.

        """
        held = self._v.held_seeds
        value = (
            held[position]
            if held is not None
            else self._v.ctx.lower(self._v.seeds[position])
        )
        if value.shape == "list":
            raise DomainRefused(
                what=(
                    f"this line seeds {self._v.given!r} with {said} holding a "
                    "value per period, and a seed is one value per policy"
                ),
                move=(
                    f"pass {said} as one value per policy, taken at the valuation date"
                ),
                clause=_LIVES,
            )
        return value

    def _seed_entries(self) -> dict[str, Value]:
        """Return each value at entry the seeded life carries, ``[B]``, once."""
        if self._seeded_entries is not None:
            return self._seeded_entries
        names = [
            str(entry["name"])
            for entry in self._v.payload["entries"]
            if entry["state"] == self._v.given
        ]
        self._seeded_entries = {
            name: self._seed_value(position, f"the value at entry {name!r}")
            for name, position in zip(names, range(1, len(self._v.seeds)), strict=True)
        }
        return self._seeded_entries

    # -- The rates: per edge, on its cells, on the lane, and past the rung.

    def _rates(
        self, seed: jax.Array
    ) -> tuple[
        dict[Edge, jax.Array],
        dict[Edge, jax.Array],
        dict[Edge, jax.Array],
        dict[Edge, jax.Array],
    ]:
        """Return the fold's rates, forces converted, per edge and layout."""
        trees = {
            (move["from"], move["to"]): payload_tree_from_json(
                move["intensity" if "intensity" in move else "probability"]
            )
            for move in self._v.payload["transitions"]
        }
        product = self._product
        grid_forces: dict[Edge, jax.Array] = {}
        lane_forces: dict[Edge, jax.Array] = {}
        past_forces: dict[Edge, jax.Array] = {}
        past_lane_forces: dict[Edge, jax.Array] = {}
        for edge in product.edges:
            src = edge[0]
            tree = trees[edge]
            grid_forces[edge] = self._on_state(tree, src)
            on_lane = self._seeded and src == self._v.given
            if on_lane:
                lane_forces[edge] = self._on_lane(tree, src, seed, capped=True)
            if self._read_past_the_rung(edge, trees):
                past = self._past_grid(tree, src)
                if past is not None:
                    past_forces[edge] = past
                if on_lane:
                    past_lane_forces[edge] = self._on_lane(
                        tree, src, seed, capped=False
                    )
        converted = _converted_of(grid_forces, product, self._frame)
        return (
            {
                edge: self._densified(cells, edge[0])
                for edge, cells in converted.items()
            },
            dict(_converted_of(lane_forces, product, self._frame)),
            dict(_converted_of(past_forces, product, self._frame)),
            dict(_converted_of(past_lane_forces, product, self._frame)),
        )

    def _read_past_the_rung(self, edge: Edge, trees: Mapping[Edge, OpNode]) -> bool:
        """Return whether a rate is read past its state's rung, for the pool check.

        A probability answers for itself, but converting a force reads every
        force out of its state: one exit that cannot be proved the same past
        the rung is the state's whole conversion that cannot be.
        """
        src = edge[0]
        if self._product.kinds[src] != "intensity":
            return self._pool_unproved(src, trees[edge])
        return any(
            self._pool_unproved(src, trees[one])
            for one in self._product.edges
            if one[0] == src
        )

    def _pool_unproved(self, state: str, tree: OpNode) -> bool:
        """Return whether ``state`` pools and ``tree`` is not shown the same past it."""
        clock = self._product.clocks.get(state)
        if clock is None:
            return False
        stay, rest = staying(tree)
        if stay is not None:
            # The stay is read off the moves out of its state: proved where each
            # of their rates is, and the pattern where the rest is too.
            trees = self._rate_trees()
            return any(
                self._pool_unproved(state, trees[edge])
                for edge in self._product.edges
                if edge[0] == stay.state
            ) or (rest is not None and self._pool_unproved(state, rest))
        entries = [
            str(entry["name"])
            for entry in self._v.payload["entries"]
            if entry["state"] == state
        ]
        return not pools_exactly(
            tree, state=state, ultimate_after=clock, entries=entries
        )

    def _on_state(self, tree: OpNode, state: str, said: str = _A_RATE) -> jax.Array:
        """Return one tree read in ``state``, on its cells or its periods."""
        if state in self._product.clocks:
            plan = self._plans[state]
            if self._first[state] is None:
                return jnp.zeros((self._periods.t.shape[0], len(plan)))
            leaves = leaves_on_the_grid(
                plan=plan,
                periods=self._periods,
                boundaries=self._boundaries,
                entries=self._entries[state],
            )
            return lower_on_cells(tree, leaves, self._frame)
        first = self._first[state]
        if first is None:
            return jnp.zeros((self._periods.t.shape[0], self._bucket))
        return self._on_periods(tree, first, said)

    def _on_periods(self, tree: OpNode, first: int, said: str) -> jax.Array:
        """Return a tree on a state with no clock: its value at each period.

        A period before the state is first reached holds the value at the
        first, so the tree reads only what the model defines there.
        """
        plan = _period_plan(self._bucket, first)
        leaves = leaves_on_the_grid(
            plan=plan, periods=self._periods, boundaries=self._boundaries, entries={}
        )
        if _acts_on_one_value(tree):
            return lower_on_cells(tree, leaves, self._frame)
        return self._gathered(self._frame.lower(tree), plan, leaves, said)

    def _gathered(
        self, value: Value, plan: CellPlan, leaves: CellLeaves, said: str
    ) -> jax.Array:
        """Return a value read across the frame's periods, at the cells' periods."""
        held = carried_to(value, "f64", clause=_SECTION)
        if held.shape != "list":
            return jnp.broadcast_to(
                held.array[:, None], (held.array.shape[0], len(plan))
            )
        return gathered(
            held,
            plan.period,
            leaves.axis,
            own_cells=leaves.own_cells,
            boundaries=leaves.boundaries,
            written=said,
            on_a_clock=plan.on_a_clock,
        ).array

    def _on_lane(
        self, tree: OpNode, state: str, seed: jax.Array, *, capped: bool
    ) -> jax.Array:
        """Return a tree read on the seed lane, ``[B, T_b]``."""
        clock = self._product.clocks.get(state)
        entries = self._seed_entries()
        leaves = lane_leaves(
            plan=lane_plan(self._bucket),
            periods=self._periods,
            boundaries=self._boundaries,
            seed=seed,
            entries={name: value.array for name, value in entries.items()},
            clock=clock,
            capped=capped,
            dates=frozenset(
                name for name, value in entries.items() if value.carrier == "date"
            ),
        )
        return lower_on_cells(tree, leaves, self._frame)

    def _past_grid(self, tree: OpNode, state: str) -> jax.Array | None:
        """Return a tree read past a state's rung, for the pool check, or None."""
        plan = self._past_plans.get(state)
        first = self._first[state]
        if plan is None or first is None:
            return None
        leaves = leaves_on_the_grid(
            plan=plan,
            periods=self._periods,
            boundaries=self._boundaries,
            entries=self._entries[state],
        )
        return lower_on_cells(tree, leaves, self._frame)

    def _densified(self, cells: jax.Array, state: str) -> jax.Array:
        """Return one rate or pattern as the fold's ``[B, T_b, W_s]``."""
        clock = self._product.clocks.get(state)
        if state not in self._product.clocks:
            return cells[:, :, None]
        plan = self._plans[state]
        width = width_of(clock, bucket=self._bucket, clocked=True)
        return _on_the_grid(cells, plan, self._bucket, width)

    # -- A stream's patterns.

    def _rate_trees(self) -> dict[Edge, OpNode]:
        """Return each move's rate as the payload writes it."""
        return {
            (move["from"], move["to"]): payload_tree_from_json(
                move["intensity" if "intensity" in move else "probability"]
            )
            for move in self._v.payload["transitions"]
        }

    def _share_staying(
        self,
        state: str,
        like: jax.Array,
        rates: Mapping[Edge, jax.Array],
    ) -> jax.Array:
        """Return the share of ``state``'s lives that stay, from its exits' ``rates``.

        One less each exit's probability, subtracted in the product's edge
        order, as the fold moves the lives (``state_graph_fold._stays``).
        """
        share = jnp.ones_like(like)
        for edge in self._product.edges:
            if edge[0] == state:
                share = share - rates[edge]
        return share

    def _exits_past(
        self, state: str, seed: jax.Array | None
    ) -> dict[Edge, jax.Array] | None:
        """Return the exits out of ``state`` read past its rung, converted, or None.

        On the seed lane when ``seed`` is given, uncapped as the pool check
        reads it; on the cells past the rung otherwise.
        """
        trees = self._rate_trees()
        forces: dict[Edge, jax.Array] = {}
        for edge in self._product.edges:
            if edge[0] != state:
                continue
            if seed is None:
                past = self._past_grid(trees[edge], state)
                if past is None:
                    return None
                forces[edge] = past
            else:
                forces[edge] = self._on_lane(trees[edge], state, seed, capped=False)
        return dict(_converted_of(forces, self._product, self._frame))

    def _patterns(
        self,
        seed: jax.Array,
        *,
        grid_rates: Mapping[Edge, jax.Array],
        lane_rates: Mapping[Edge, jax.Array],
    ) -> tuple[
        dict[int, jax.Array],
        dict[int, jax.Array],
        dict[int, jax.Array],
        dict[int, jax.Array],
    ]:
        """Return each kernel payment's pattern, read where the stream is paid."""
        grids: dict[int, jax.Array] = {}
        lane: dict[int, jax.Array] = {}
        past: dict[int, jax.Array] = {}
        past_lane: dict[int, jax.Array] = {}
        streams = {
            str(stream["name"]): stream for stream in self._v.payload["payments"]
        }
        for p, part in enumerate(self._product.payments):
            stream = streams[part.name]
            said = f"the pattern of the payment {part.name!r}"
            written = (
                None
                if stream["pattern"] is None
                else payload_tree_from_json(stream["pattern"])
            )
            # A payment to the lives that stay is paid the stay times the rest of
            # its pattern; the rest is read as any pattern is.
            stay, tree = staying(written)
            if part.move is None:
                grids[p] = self._densified(
                    self._pattern_on_state(tree, part.state, said), part.state
                )
            else:
                grids[p] = self._pattern_on_move(tree, part.state, said)
            if stay is not None:
                grids[p] = (
                    self._share_staying(part.state, grids[p], grid_rates) * grids[p]
                )
            if part.move is None and self._seeded and part.state == self._v.given:
                lane[p] = (
                    jnp.ones((self._periods.t.shape[0], self._bucket))
                    if tree is None
                    else self._on_lane(tree, part.state, seed, capped=True)
                )
                if stay is not None:
                    lane[p] = (
                        self._share_staying(part.state, lane[p], lane_rates) * lane[p]
                    )
            if (
                written is not None
                and part.move is None
                and self._pool_unproved(part.state, written)
            ):
                pasted = self._stayed_past(stay, tree, part.state, None)
                if pasted is not None:
                    past[p] = pasted
                if self._seeded and part.state == self._v.given:
                    lane_past = self._stayed_past(stay, tree, part.state, seed)
                    if lane_past is not None:
                        past_lane[p] = lane_past
        return grids, lane, past, past_lane

    def _stayed_past(
        self,
        stay: Stay | None,
        tree: OpNode | None,
        state: str,
        seed: jax.Array | None,
    ) -> jax.Array | None:
        """Return a pattern read past its state's rung, the stay times the rest."""
        rest: jax.Array | None
        if tree is None:
            rest = None
        elif seed is None:
            rest = self._past_grid(tree, state)
            if rest is None:
                return None
        else:
            rest = self._on_lane(tree, state, seed, capped=False)
        if stay is None:
            return rest
        exits = self._exits_past(state, seed)
        if exits is None:
            return None
        like = rest if rest is not None else next(iter(exits.values()))
        share = self._share_staying(state, like, exits)
        return share if rest is None else share * rest

    def _pattern_on_state(
        self, tree: OpNode | None, state: str, said: str
    ) -> jax.Array:
        """Return a payment-in-a-state's pattern on its cells, 1.0 where none."""
        if tree is not None:
            return self._on_state(tree, state, said)
        rows = self._periods.t.shape[0]
        if state in self._product.clocks:
            return jnp.ones((rows, len(self._plans[state])))
        return jnp.ones((rows, self._bucket))

    def _pattern_on_move(self, tree: OpNode | None, state: str, said: str) -> jax.Array:
        """Return a payment-on-a-move's pattern, read at its period, ``[B, T_b]``."""
        rows = self._periods.t.shape[0]
        if tree is None:
            return jnp.ones((rows, self._bucket))
        reached = 0 if self._seeded and state == self._v.given else self._first[state]
        if reached is None:
            return jnp.zeros((rows, self._bucket))
        return self._on_periods(tree, reached, said)

    # -- The discount.

    def _discount(self) -> jax.Array:
        """Return the one-period factors the fold discounts on, ``[B, T_b]``."""
        discount = self._v.discount
        rows = self._periods.t.shape[0]
        if discount is None:
            return discount_factors(
                "none",
                jnp.zeros((rows,)),
                period_years=self._product.period_years,
                bucket=self._bucket,
            )
        ctx = self._v.discount_ctx
        kind = _discount_kind(discount)
        value = carried_to(ctx.lower(discount), "f64", clause=_STREAMS)
        ran = self._periods.t > 0
        if kind == "rate":
            return self._rate_factors(value, ran)
        return self._curve_factors(value)

    def _rate_factors(self, value: Value, ran: jax.Array) -> jax.Array:
        """Return an annual effective rate's factors, its domain checked.

        Raises:
            DomainRefused: If the rate differs by period.

        """
        if value.shape == "list":
            finding = _per_period_rate(self._v.discount_ctx.node.node_id)
            raise DomainRefused(finding.what, finding.move, finding.clause)
        rate = value.array
        factor = (1.0 + rate) ** (-self._product.period_years)
        self.discount_failed = ran & (
            ~jnp.isfinite(rate) | (rate <= -1.0) | ~_positive_finite(factor)
        )
        flag(
            "state_graph.discount",
            self.discount_failed,
            where=self._v.discount_ctx.node.node_id,
        )
        held = jnp.where(ran, rate, 0.0)
        return discount_factors(
            "rate",
            held,
            period_years=self._product.period_years,
            bucket=self._bucket,
        )

    def _curve_factors(self, value: Value) -> jax.Array:
        """Return a curve's one-period factors, its domain checked on the policies' own.

        Raises:
            DomainRefused: If the curve is not read at the run's own boundaries.

        """
        wanted = self._bucket + 1
        if value.shape != "list" or value.horizon is None:
            finding = _per_period_rate(self._v.ctx.node.node_id)
            raise DomainRefused(finding.what, finding.move, finding.clause)
        horizon = value.horizon
        boundaries = self._periods.lengths + 1
        if not np.array_equal(horizon.lengths, boundaries):
            raise DomainRefused(
                what=(
                    "this line's curve is read over another number of boundaries "
                    "than the product's own projection"
                ),
                move=(
                    "read the curve on the projection the product is valued on, "
                    "passing the Curve itself as discount="
                ),
                clause=_STREAMS,
            )
        factors = widen(value.array, wanted)[:, :wanted]
        failed = _boundary_mask(self._periods, wanted) & ~_positive_finite(factors)
        self.discount_failed = failed.any(axis=1)
        flag(
            "state_graph.discount",
            failed,
            where=self._v.discount_ctx.node.node_id,
        )
        return discount_factors(
            "curve",
            factors,
            period_years=self._product.period_years,
            bucket=self._bucket,
        )


def _boundary_mask(periods: Horizon, wanted: int) -> jax.Array:
    """Return ``[B, T_b + 1]``: true at each policy's boundaries past the first."""
    index = jnp.arange(wanted, dtype=periods.t.dtype)[None, :]
    return (index >= 1) & (index <= periods.t[:, None])


def _positive_finite(values: jax.Array) -> jax.Array:
    """Return where ``values`` are finite and above zero."""
    return jnp.isfinite(values) & (values > 0.0)


def _rung_at(clock: int | None, bucket: int) -> int | None:
    """Return the rung a clock pools at inside a bucket, or None for the full grid."""
    return None if clock is None or clock >= bucket else clock


def _period_plan(bucket: int, first: int) -> CellPlan:
    """Return a state with no clock's cells: one per period, read from ``first`` on."""
    period = np.maximum(np.arange(bucket, dtype=np.int64), first)
    return CellPlan(
        period=period,
        months=np.zeros(bucket, dtype=np.int64),
        entry=period,
        reached=np.ones(bucket, dtype=bool),
        names_its_count=False,
        on_a_clock=False,
    )


def _acts_on_one_value(tree: OpNode) -> bool:
    """Return whether every call of ``tree`` acts on one value, on the grid or off."""
    stack = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, Call):
            if node.name not in _ONE_VALUE:
                return False
            stack.extend(node.args)
        elif isinstance(node, BinOp):
            if node.op not in _ONE_VALUE:
                return False
            stack.extend((node.left, node.right))
        elif isinstance(node, WhenThen):
            stack.extend((node.cond, node.then, node.otherwise))
        elif not isinstance(node, (Col, Lit, TimeIn, AtEntry, Stay)):
            return False
    return True


def staying(pattern: OpNode | None) -> tuple[Stay | None, OpNode | None]:
    """Split a pattern into the stay it is paid on and the rest (section 17).

    The stay is the pattern itself or the left factor of its top
    multiplication: ``(None, pattern)`` for a pattern with none.
    """
    if isinstance(pattern, Stay):
        return pattern, None
    if (
        isinstance(pattern, BinOp)
        and pattern.op == "mul"
        and isinstance(pattern.left, Stay)
    ):
        return pattern.left, pattern.right
    return None, pattern


def _on_the_grid(
    cells: jax.Array, plan: CellPlan, bucket: int, width: int
) -> jax.Array:
    """Return ``[B, cells]`` laid out ``[B, T_b, W]``: a reached cell at its place."""
    reached = np.flatnonzero(plan.reached)
    grid = jnp.zeros((cells.shape[0], bucket, width))
    return grid.at[:, plan.period[reached], plan.months[reached]].set(cells[:, reached])


def _converted_of(
    forces: Mapping[Edge, jax.Array], product: Product, frame: LoweringContext
) -> Mapping[Edge, jax.Array]:
    """Return forces converted to probabilities; a probability is left as it stands."""
    if not forces:
        return {}
    basis = str(_axis_of(frame).get("intensity_basis"))
    converting = (
        replace(product, period_years=1.0) if basis == "per_period" else product
    )
    return as_probabilities(forces, converting)


def _axis_of(frame: LoweringContext) -> Mapping[str, Any]:
    """Return the time axis of the product this frame's context stands for."""
    return cast(
        "Mapping[str, Any]", frame.state_graph_payload(frame.node.node_id)["time_axis"]
    )


def _raise_the_fold_s_flags(
    outputs: FoldOutputs,
    product: Product,
    named: Mapping[str, jax.Array],
    discount_failed: jax.Array,
    door: str,
) -> None:
    """Report a fold's checks: each one named above, and any it alone caught.

    The move or the stream is named by :meth:`_Laying.named_flags`, where it is
    still in hand. The fold's own flags are read after them for the rest, so
    a difference between the two can never leave a row unreported. A value at
    the start that is not finite is laid at a pattern's door only where a rate
    or a discount has not already explained it.
    """
    explained = discount_failed | outputs.flags.any(axis=1)
    for at, check in enumerate(FOLD_CHECKS):
        flag(f"state_graph.{check}", outputs.flags[:, at] & ~named[check], where=door)
        explained = explained | named[check]
    for p, part in enumerate(product.payments):
        flag(
            "state_graph.pattern",
            ~jnp.isfinite(outputs.value0[p]) & ~explained,
            where=f"{door}, the stream {part.name!r}",
        )


def _fields_of(outputs: FoldOutputs, boundaries: Horizon) -> _Fields:
    """Name every per-period and per-policy answer of one fold."""
    answers: _Fields = {}
    for state, values in outputs.occupancy.items():
        answers[f"occupancy/{state}"] = _on_boundaries(values, boundaries)
    for p, values in outputs.cash.items():
        answers[f"cash/{p}"] = _on_boundaries(values, boundaries)
    for (p, state), values in outputs.held.items():
        answers[f"held/{p}/{state}"] = _on_boundaries(values, boundaries)
    for p, values in outputs.value0.items():
        answers[f"value0/{p}"] = Value(values, "f64", "scalar", "f64")
    return answers


def _on_boundaries(values: jax.Array, boundaries: Horizon) -> Value:
    """Return one per-period field of a fold, standing on the policies' own axis."""
    return Value(values, "f64", "list", "list[f64]", boundaries)


def _kernel_payments(product: Product, payment: str) -> list[int]:
    """Return the positions of one stream's kernel payments, in the kernel's order."""
    return [p for p, part in enumerate(product.payments) if part.name == payment]


def _a_stream_s_field(fields: _Fields, parts: Sequence[int], field: str) -> Value:
    """Return a stream's field: a single payment as it stands, moves left to right."""
    values = [fields[field.format(p=p)] for p in parts]
    return reduce(_added, values)


def _added(left: Value, right: Value) -> Value:
    """Return the element-wise sum of two fields of one fold."""
    return replace(left, array=left.array + right.array)


def _read_of(call: Call, ctx: LoweringContext) -> Value:
    """Return what one door answers."""
    attrs = dict(call.attrs)
    payload = ctx.state_graph_payload(product_id(str(attrs["fingerprint"])))
    product = product_of(payload)
    fields = _folded(call, ctx)
    if call.name == _OCCUPANCY:
        return fields[f"occupancy/{attrs['state']}"]
    if call.name == _MOVEMENTS:
        # The count's own fold pays one kernel payment per move counted.
        moves = _moves_of(call, product) or ()
        return _a_stream_s_field(fields, range(len(moves)), "cash/{p}")
    payment = str(attrs["payment"])
    parts = _kernel_payments(product, payment)
    if call.name == _CASHFLOW:
        return _a_stream_s_field(fields, parts, "cash/{p}")
    if call.name == _HELD:
        return _a_stream_s_field(fields, parts, "held/{p}/" + str(attrs["state"]))
    return _a_stream_s_field(fields, parts, "value0/{p}")


def is_stream_term(node: OpNode) -> bool:
    """Return whether a tree is a ``mul`` with a stream's read as a direct operand."""
    return (
        isinstance(node, BinOp)
        and node.op == "mul"
        and any(
            isinstance(side, Call) and side.name in AMOUNT_READS
            for side in (node.left, node.right)
        )
    )


def _read_and_amount(node: BinOp) -> tuple[Call, OpNode]:
    """Return a stream term's read and its amount, whichever side each is."""
    if isinstance(node.right, Call) and node.right.name in AMOUNT_READS:
        return node.right, node.left
    return cast("Call", node.left), node.right


def _stream_paid(read: Value) -> jax.Array:
    """Return ``[B]``: whether a stream pays anything on a policy's own positions."""
    if read.shape != "list" or read.horizon is None:
        return read.array != 0.0
    return ((read.array != 0.0) & read.horizon.active).any(axis=1)


def stream_term(node: BinOp, ctx: LoweringContext) -> Value:
    """Return a stream's amount times its read, as section 17.2 reads the ``mul``.

    Only where the stream pays does a policy's amount mean anything, so the
    amount is not read where it pays nothing: the term is exactly 0.0 there
    whatever the amount holds. The product is taken only on the policies the
    stream pays, never on the others, where an IEEE product of a missing or
    negative amount and a zero would write a NaN or a -0.0.

    Raises:
        DomainRefused: If the amount is not one value per policy, which the
            valuation refuses before a line is written.

    """
    read_node, amount_node = _read_and_amount(node)
    read = ctx.lower(read_node)
    stream = str(dict(read_node.attrs)["payment"])
    amount = carried_to(ctx.lower(amount_node), "f64", clause=_STREAMS)
    if amount.shape != "scalar":
        raise DomainRefused(
            what=(
                f"the amount of the stream {stream!r} holds a value per period, and "
                "a stream's amount is one value per policy"
            ),
            move="read the amount off the frame as one value per policy",
            clause=_STREAMS,
        )
    paid = _stream_paid(read)
    finite = jnp.isfinite(amount.array)
    flag(
        _AMOUNT_CHECK,
        paid & ~finite,
        where=f"{ctx.node.node_id}, the stream {stream!r}",
    )
    held = jnp.where(paid & finite, amount.array, 0.0)
    if read.shape == "list":
        product = jnp.where(paid[:, None], held[:, None] * read.array, 0.0)
        return replace(read, array=product + _zero_axis_guard(product))
    product = jnp.where(paid, held * read.array, 0.0)
    return replace(read, array=product + _opaque_zero())


def from_nought(node: BinOp, value: Value) -> Value:
    """Return a value line ``0.0 - amount * read`` with its zero unsigned.

    Scalar, because a list is subtracted element by element and a stream term
    has no signed zero to keep. A line valuing only what a product collects
    subtracts its first stream from 0.0, and the compiler is free to rewrite
    ``0.0 - x`` as ``-x``, which would turn a term of 0.0 into a -0.0.
    """
    if value.shape != "scalar" or not isinstance(node.right, BinOp):
        return value
    return replace(value, array=jnp.where(value.array == 0.0, 0.0, value.array))


def _door_capability(
    identifier: str, *, attrs: tuple[str, ...], answers: str, clause: str
) -> Capability:
    """Return the capability of one read of a product's fold.

    ``given`` is not among the attributes a read requires: a read without it
    takes each policy's start off its first operand (section 17.1), and the
    inspection refuses by name a read that has neither.
    """
    return Capability(
        identifier=identifier,
        attrs_required=("fingerprint", "schedule", "bases", *attrs),
        checks=(
            "state_graph.probability",
            "state_graph.exits",
            "state_graph.pool",
            "state_graph.pattern",
            "state_graph.amount",
            "state_graph.discount",
            "state_graph.seed",
            "state_graph.length",
            "state_graph.start_missing",
            "state_graph.start_unknown",
            "state_graph.start_unlisted",
            "state_graph.start_seed",
        ),
        horizon="recurrence",
        answers=answers,
        answers_carrier="f64",
        clause=clause,
        note=(
            "one read of a product's fold, run from the document's section 17 "
            "payload: a start the product does not declare, a tree that "
            "does not act on one value in a clocked state, a set per policy "
            "in such a tree, and a weekly or daily axis with a discount or "
            "an annual force are refused by name before the book is read"
        ),
    )


@register(
    Capability(
        identifier="state_graph",
        arity=(0,),
        attrs_required=("fingerprint", "schedule", "bases"),
        horizon="recurrence",
        clause=_LIVES,
        note=(
            "the product itself: its fold is the answer of a read of it, so "
            "this node is the axis those reads stand on and no calculation of "
            "its own"
        ),
    )
)
def _product(call: Call, ctx: LoweringContext) -> Value:
    """Return the axis a product's reads stand on; a read never asks for it."""
    del call
    return ctx.held(ctx.node.node_id)


@register(_door_capability(_OCCUPANCY, attrs=("state",), answers="list", clause=_LIVES))
def _occupancy(call: Call, ctx: LoweringContext) -> Value:
    """Return the expected lives in one state at each boundary."""
    return _read_of(call, ctx)


@register(
    _door_capability(_CASHFLOW, attrs=("payment",), answers="list", clause=_STREAMS)
)
def _cashflow(call: Call, ctx: LoweringContext) -> Value:
    """Return one stream's cash for each period."""
    return _read_of(call, ctx)


@register(
    _door_capability(_HELD, attrs=("payment", "state"), answers="list", clause=_STREAMS)
)
def _held(call: Call, ctx: LoweringContext) -> Value:
    """Return the reserve held in one state at each boundary."""
    return _read_of(call, ctx)


@register(
    _door_capability(_VALUE0, attrs=("payment",), answers="scalar", clause=_STREAMS)
)
def _value0(call: Call, ctx: LoweringContext) -> Value:
    """Return a stream's value at the start of the projection."""
    return _read_of(call, ctx)


@register(
    _door_capability(_MOVEMENTS, attrs=("src", "dst"), answers="list", clause=_COUNTS)
)
def _movements(call: Call, ctx: LoweringContext) -> Value:
    """Return the expected lives making one move, or every move a wildcard names."""
    return _read_of(call, ctx)
