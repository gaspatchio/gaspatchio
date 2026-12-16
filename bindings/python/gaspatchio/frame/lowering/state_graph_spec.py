# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""What a state graph's fold is laid out from: a product, a valuation, its columns.

Plain records, below both the fold and the registries that file them
(``frame/lowering/artefacts.py``), so either can name them without importing
the other: the fold reads a table back out of those registries while it
explains a refusal, and the registries file these records. The names a
valuation's fold writes are spelled here too, so every site that meets one
-- the frame, the batch guard, the calculation graph -- reads it back alike.

A product's payments ride with it: each stream as its payload writes it
(``FoldPayment``), and as the kernel values it (``KernelPayment``), one per
state paid in or per move paid on. The struct the kernel returns names its
fields by the kernel's payments, so a stream's cash, reserve and value at start
are the sum of its payments' fields (``stream_fields``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, Literal

import polars as pl

from gaspatchio._semantic.ir import AtEntry, col_refs, walk

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from gaspatchio._semantic.ir import OpNode
    from gaspatchio.typing import PolarsDataType

# The StateGraph method that writes each call valuing a product, by the call's
# identifier. A refusal names the read by the method, which the model wrote,
# never by the identifier, which it did not.
STATE_GRAPH_DOORS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "state_graph.occupancy": "occupancy",
        "state_graph.cashflow": "cashflow",
        "state_graph.held": "held_reserve",
        "state_graph.value0": "reserve",
        "state_graph.movements": "movements",
    }
)
# The calls reading one payment stream: the lives and the moves read none.
PAYMENT_READS: Final[frozenset[str]] = frozenset(STATE_GRAPH_DOORS) - {
    "state_graph.occupancy",
    "state_graph.movements",
}
# The stream a count of moves is read as inside its own fold: one life paid 1
# on each move counted, never a stream of the product and never valued. Its
# cash is the lives making those moves in each period, exactly as a payment of
# 1.0 on them read by ``g.cashflow`` answers.
MOVEMENTS_PAYMENT: Final = "__state_graph_movements"
# Any state, on one side of a move a count or a payment names.
WILDCARD: Final = "*"
# The two of them that carry the discount as their last operand, after the
# seeds. The lives and the cash read none.
DISCOUNTED_READS: Final[frozenset[str]] = frozenset(
    {"state_graph.held", "state_graph.value0"}
)
# Each of those methods' calls, as a refusal's move writes it.
DOOR_CALLS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "occupancy": "g.occupancy(af, state=..., given=...)",
        "cashflow": "g.cashflow(af, payment, given=...)",
        "held_reserve": "g.held_reserve(af, state=..., discount=..., given=...)",
        "reserve": "g.reserve(af, given=..., discount=...)",
        "movements": "g.movements(af, src, dst, given=...)",
    }
)

type PaymentTiming = Literal["beginning_of_period", "end_of_period", "mid_period"]
# What one payment stream is read as: its cash for each period, the reserve
# held in a state at each boundary, or its value at the start.
type Quantity = Literal["cashflow", "held", "value0"]

# Every working column a state graph's fold puts on a plan starts here: the
# columns it writes, its seeds and its index lists.
STATE_GRAPH_PREFIX: Final = "__state_graph_"
# The column that carries the plan's height to the fold, beside the columns the
# cohorts are told apart on. It starts with the prefix every working column of
# the fold starts with, and never reaches the frame: the fold reads it and
# answers without it.
COHORT_COUNT: Final = "__state_graph_count"
# The fields of a fold's answer as it leaves the fold, before each is gathered
# onto the rows: the cohort each row is of, by its place among the cohorts
# answered, and the fields of one type packed as one list (``answer_pack``).
ANSWER_COHORT: Final = "__state_graph_cohort"


_ANSWER_PACK: Final = f"{STATE_GRAPH_PREFIX}pack_"


def answer_pack(at: int) -> str:
    """Name the field of a fold's answer that packs the fields of its ``at``-th type."""
    return f"{_ANSWER_PACK}{at}"


def is_answer_pack(name: str) -> bool:
    """Return whether ``name`` is a field of a fold's answer that packs one type."""
    at = name.removeprefix(_ANSWER_PACK)
    return at != name and at.isdecimal()


# How many policies a cohort holds, beside it, when each policy's start is read
# off a column: a start the line does not list is refused with its count.
COHORT_POLICIES: Final = "__state_graph_policies"
# How many hex characters of the run's and the valuation's digests a
# valuation's name keeps.
RUN_HEX: Final = 16
VALUATION_HEX: Final = 8
# A column one valuation's fold writes: the valuation's name, then one field of
# the kernel's answer -- the lives in a state, the cash of a payment, the
# reserve held in a state for a payment, a payment's value at the start.
_FOLD_COLUMN: Final = re.compile(
    rf"({re.escape(STATE_GRAPH_PREFIX)}[0-9a-f]{{{RUN_HEX}}}_[0-9a-f]{{{VALUATION_HEX}}})"
    r"_(?:occ_\d+|cf_\d+|held_\d+_\d+|v0_\d+)"
)
# One field of the kernel's answer, its quantity and its indices.
_FIELD: Final = re.compile(r"(occ|cf|held|v0)_(\d+)(?:_(\d+))?")


@dataclass(frozen=True, slots=True)
class FoldEdge:
    """One move, ``src`` to ``dst``: a per-period probability or an annual force."""

    src: str
    dst: str
    rate: OpNode
    kind: Literal["probability", "intensity"]


@dataclass(frozen=True, slots=True)
class FoldPayment:
    """One payment stream at a unit amount, as the product's payload writes it.

    Paid each period while in ``while_in``, at ``timing``; or at the end of the
    period of each move in ``on``, a wildcard already expanded to the declared
    moves into its state, in ``(from, to)`` order. ``pattern`` multiplies it
    -- read on the state's cells where the state keeps a clock -- or is
    ``None`` for one. Its amount and its sign are not the fold's: a stream is
    valued at an amount of one, and the line reading it multiplies.
    """

    name: str
    while_in: str | None
    on: tuple[tuple[str, str], ...]
    timing: PaymentTiming
    pattern: OpNode | None


@dataclass(frozen=True, slots=True)
class KernelPayment:
    """One payment as the kernel values it: a stream in one state, or on one move.

    ``state`` is the state the lives pay in -- ``payment.while_in``, or the
    move's source -- and ``move`` is ``None`` for a payment while in a state.
    """

    payment: FoldPayment
    state: str
    move: tuple[str, str] | None


@dataclass(frozen=True, slots=True)
class FoldDiscount:
    """What a valuation discounts on, read off the tree its call carries.

    ``rate``: one annual effective rate per policy -- a number or a column --
    converted on the period's length. ``curve``: a yield curve's discount
    factor at each boundary of the projection,
    ``curve.discount_factor(projection_frame.t_years(...))``.
    """

    kind: Literal["rate", "curve"]
    tree: OpNode


@dataclass(frozen=True, slots=True)
class FoldStart:
    """Where each policy starts, read off a column: the valuation of one listed start.

    ``column`` is the tree naming each policy's start, and ``starts`` the
    states the line lists, in the order it wrote them. A fold laid out from it
    values the policies starting in its ``given`` alone: every other policy
    runs no period in it, and the line reads each policy's answer from the
    fold of its own start.
    """

    column: OpNode
    starts: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FoldSpec:
    """One valuation of one product, as the fold reads it.

    ``clocks`` maps each clocked state to its ``ultimate_after`` (``None``: the
    full grid). ``entries`` maps each value fixed on entry to its state and its
    tree. ``time_in`` and ``seed_entries`` seed a life that starts in a clocked
    ``given`` state (``None`` and empty otherwise; with no ``time_in`` such a
    life starts 0 periods in). ``period_years`` is a period's length in years,
    set whenever an edge is an intensity or the valuation is discounted.
    ``column`` names the valuation: each field the fold answers is a hidden
    column of its own under that name (:func:`fold_column`). ``payments`` are
    the product's, in its payload's order, and every fold of a product sends
    all of them, whatever it is read for. ``discount`` is the valuation's:
    ``None`` folds every period back at a factor of one. ``start`` is set when
    each policy's start is read off a column: this fold then values the
    policies starting in ``given`` alone (:class:`FoldStart`).
    """

    name: str
    states: tuple[str, ...]
    clocks: Mapping[str, int | None]
    edges: tuple[FoldEdge, ...]
    entries: Mapping[str, tuple[str, OpNode]]
    given: str
    time_in: OpNode | None
    seed_entries: Mapping[str, OpNode]
    period_years: float | None
    column: str
    payments: tuple[FoldPayment, ...] = ()
    discount: FoldDiscount | None = None
    start: FoldStart | None = None


@dataclass(frozen=True, slots=True)
class StateGraphProduct:
    """A declared product, as the fold, the frame and the calculation graph read it.

    The declaration laid out where lowering can reach it. The multistate
    package that declares a product sits above lowering, so a rule lowering a
    call that reads the product finds it here, by the run the call names
    (``frame/lowering/artefacts.py``).

    ``fingerprint`` is the product's logic, which masks the content of every
    table its trees read (section 12.6); ``bases`` is a digest of which
    basis each tree reads, and where (:func:`bases_of`), which tells the
    product over a re-sourced table apart from the product before it, and a
    product reading two curves in swapped places apart from the other.
    ``edges``, ``clocks`` and ``entries`` are in the fingerprint's order,
    which is the order ``payload`` -- section 17's members the declaration
    fixes -- writes them: moves by ``(from, to)``, clocks by state, values at
    entry by name. ``trees`` holds every rate, value at entry and payment
    pattern in that order, payments by name. ``payments`` are the payload's,
    by name, a wildcard move expanded, each with its pattern's tree. So two
    declarations with one fingerprint, their lines in two orders, are laid
    out alike.
    """

    name: str
    fingerprint: str
    bases: str
    states: tuple[str, ...]
    clocks: Mapping[str, int | None]
    edges: tuple[FoldEdge, ...]
    entries: Mapping[str, tuple[str, OpNode]]
    trees: tuple[OpNode, ...]
    payload: Mapping[str, Any]
    payments: tuple[FoldPayment, ...]


def kernel_payments(spec: FoldSpec) -> tuple[KernelPayment, ...]:
    """Return each payment as the kernel values it, in the kernel's order.

    The streams by name, as the payload writes them; a stream on several
    moves is one payment per move, in the payload's ``(from, to)`` order, so
    the order of the declaring lines moves neither the kernel's payments nor
    the struct's fields.
    """
    parts: list[KernelPayment] = []
    for payment in spec.payments:
        if payment.while_in is not None:
            parts.append(KernelPayment(payment, payment.while_in, None))
            continue
        parts.extend(KernelPayment(payment, src, (src, dst)) for src, dst in payment.on)
    return tuple(parts)


def struct_dtype(spec: FoldSpec) -> pl.Struct:
    """Return the fold's struct, its fields in the order the kernel writes them.

    Per state ``i``, its expected lives at ``t = 0 .. T`` (``occ_i``); per
    kernel payment ``k``, its cash for each period (``cf_k``), the reserve
    held in each state at each boundary (``held_i_k``), and its value at the
    start, one number per policy (``v0_k``).
    """
    return _struct_of(len(spec.states), len(kernel_payments(spec)))


# Each fold's struct by its counts, and each valuation's hidden columns, built
# once: a product of a few dozen states and streams has thousands of fields,
# and every read of it asks for them.
_STRUCTS: dict[tuple[int, int], pl.Struct] = {}
_COLUMNS: dict[tuple[str, int, int], tuple[tuple[str, PolarsDataType], ...]] = {}


def _struct_of(states: int, paid: int) -> pl.Struct:
    """Return the struct of a fold of ``states`` states and ``paid`` kernel payments.

    It is the counts' alone, so it is built once for each.
    """
    held = _STRUCTS.get((states, paid))
    if held is not None:
        return held
    lists = pl.List(pl.Float64)
    _STRUCTS[states, paid] = pl.Struct(
        [
            *(pl.Field(f"occ_{i}", lists) for i in range(states)),
            *(pl.Field(f"cf_{k}", lists) for k in range(paid)),
            *(
                pl.Field(f"held_{i}_{k}", lists)
                for i in range(states)
                for k in range(paid)
            ),
            *(pl.Field(f"v0_{k}", pl.Float64) for k in range(paid)),
        ]
    )
    return _STRUCTS[states, paid]


def stream_fields(
    spec: FoldSpec, quantity: Quantity, payment: str, *, state: str | None = None
) -> tuple[str, ...]:
    """Return the struct's fields one payment stream's ``quantity`` is the sum of.

    A stream paid while in a state is one kernel payment; one paid on moves is
    one per move, and is the sum of their fields in the kernel's order.
    ``held`` is the reserve held in ``state``.

    Raises:
        ValueError: If the product declares no stream named ``payment``, or
            ``held`` is asked for in no state of the product.

    """
    ks = [
        k
        for k, part in enumerate(kernel_payments(spec))
        if part.payment.name == payment
    ]
    if not ks:
        raise ValueError(_no_payment_named(spec, payment))
    if quantity == "cashflow":
        return tuple(f"cf_{k}" for k in ks)
    if quantity == "value0":
        return tuple(f"v0_{k}" for k in ks)
    if state is None or state not in spec.states:
        msg = (
            f"internal invariant violation: a reserve held is read in one of "
            f"StateGraph '{spec.name}''s states, {list(spec.states)}, and the read "
            f"named {state!r}. The line reading it names the state before it "
            f"reaches the fold."
        )
        raise ValueError(msg)
    i = spec.states.index(state)
    return tuple(f"held_{i}_{k}" for k in ks)


def _no_payment_named(spec: FoldSpec, payment: str) -> str:
    """Say a read named a stream the product does not declare, and the move."""
    if not spec.payments:
        return (
            f"StateGraph '{spec.name}' declares no payments, so it has no payment "
            f"named '{payment}' to read. Declare it on the product with g.pays(..., "
            f"name='{payment}') or g.collects(..., name='{payment}'), or read a "
            f"product that declares it."
        )
    declared = ", ".join(f"'{paid.name}'" for paid in spec.payments)
    return (
        f"StateGraph '{spec.name}' declares no payment named '{payment}'; its "
        f"payments are {declared}, each named with name= where g.pays() or "
        f"g.collects() declared it."
    )


def seed_reads(spec: FoldSpec) -> tuple[str, ...]:
    """Return the columns one valuation's seeds read, ``time_in`` first.

    A valuation of one listed start also reads the column naming each
    policy's start: it values only the policies that column starts there, so
    a start column written again moves the valuation as a seed would.
    """
    seeds = [
        *([] if spec.time_in is None else [spec.time_in]),
        *spec.seed_entries.values(),
        *([] if spec.start is None else [spec.start.column]),
    ]
    return tuple(dict.fromkeys(name for tree in seeds for name in col_refs(tree)))


def discount_reads(spec: FoldSpec) -> tuple[str, ...]:
    """Return the columns one valuation's discount reads.

    A rate's columns, or the projection's own a curve read at its boundaries
    reads.
    """
    return (
        ()
        if spec.discount is None
        else tuple(dict.fromkeys(col_refs(spec.discount.tree)))
    )


def valuation_reads(spec: FoldSpec) -> tuple[str, ...]:
    """Return the columns one valuation's own arguments read.

    Its seeds, ``time_in`` first, then its discount's. None of them is the
    product's, so a later move of one is a valuation of its own.
    """
    return tuple(dict.fromkeys((*seed_reads(spec), *discount_reads(spec))))


def valuation_trees(spec: FoldSpec) -> tuple[OpNode, ...]:
    """Return the trees one valuation's own arguments are: its seeds, its discount.

    Where :func:`valuation_reads` names the columns they read, these are what
    an assumption base they read is named on, which no column says.
    """
    return (
        *(() if spec.time_in is None else (spec.time_in,)),
        *spec.seed_entries.values(),
        *(() if spec.discount is None else (spec.discount.tree,)),
    )


def fold_column(valuation: str, field: str) -> str:
    """Name the hidden column holding one ``field`` of a valuation's fold."""
    return f"{valuation}_{field}"


def fold_columns(spec: FoldSpec) -> dict[str, PolarsDataType]:
    """Return every hidden column one valuation's fold writes, and its type.

    One per field of the kernel's answer, in the order the struct holds them.
    Each is a column of its own, so a plan reading one of them joins that
    one onto every policy, and never the fields no line reads.
    """
    return dict(_columns_of(spec.column, len(spec.states), len(kernel_payments(spec))))


def _columns_of(
    valuation: str, states: int, paid: int
) -> tuple[tuple[str, PolarsDataType], ...]:
    """Return a valuation's hidden columns and their types, built once for each."""
    key = (valuation, states, paid)
    if key not in _COLUMNS:
        _COLUMNS[key] = tuple(
            (fold_column(valuation, field.name), field.dtype)
            for field in _struct_of(states, paid).fields
        )
    return _COLUMNS[key]


def field_said(spec: FoldSpec, name: str) -> str:
    """Say what the column ``name`` of ``spec``'s fold holds, in the model's words.

    The lives in a state, or a stream's cash, reserve held in a state or value
    at the start, the state and the stream as the model wrote them. One stream
    on several moves is several fields, each said as the stream.
    """
    field = _FIELD.fullmatch(name.removeprefix(f"{spec.column}_"))
    if field is None:
        return "the valuation"
    quantity, first, second = field.groups()
    if quantity == "occ":
        return f"the lives in {spec.states[int(first)]!r}"
    paid = kernel_payments(spec)[int(second or first)].payment.name
    if quantity == "cf":
        return f"the cash of {paid!r}"
    if quantity == "v0":
        return f"the value at the start of {paid!r}"
    return f"the reserve held in {spec.states[int(first)]!r} for {paid!r}"


def field_reads(spec: FoldSpec, name: str) -> tuple[str, ...]:
    """Return the columns the column ``name`` of ``spec``'s fold can move on.

    A fold folds every tree of its product, and a field of its answer turns on
    only some of them. The lives in a state turn on what the lives pass
    through on the way there: the rates out of each state reachable from
    where they start that can still lead to it. A stream's cash and value at
    the start turn on the lives paying it and its own pattern, and pay nothing
    from a state no life reaches. The reserve held in a state turns on the
    lives held there, and on what happens to them from there on until they
    are paid. A value at entry is read where such a tree reads it and a move
    enters its state: a life starting in that state carries its seed.

    The seeds, the discount and an amount are not here: each is written on the
    line reading the valuation.

    Raises:
        ValueError: If ``name`` is no field of ``spec``'s fold.

    """
    field = _FIELD.fullmatch(name.removeprefix(f"{spec.column}_"))
    if field is None:
        msg = (
            f"internal invariant violation: {name!r} is no field of the fold of "
            f"StateGraph '{spec.name}', so what it reads cannot be said."
        )
        raise ValueError(msg)
    quantity, first, second = field.groups()
    if quantity == "occ":
        trees = _rates_behind(spec, (spec.given,), spec.states[int(first)])
    elif quantity == "held":
        trees = _read_from_a_state(
            spec, kernel_payments(spec)[int(second)], spec.states[int(first)]
        )
    else:
        trees = _read_from_a_state(spec, kernel_payments(spec)[int(first)], spec.given)
    values = {
        leaf.name for tree in trees for leaf in walk(tree) if isinstance(leaf, AtEntry)
    }
    reached = _reached(spec, (spec.given,))
    entered = {edge.dst for edge in spec.edges if edge.src in reached}
    fixed = [
        tree
        for value, (state, tree) in spec.entries.items()
        if value in values and state in entered
    ]
    return tuple(
        dict.fromkeys(column for tree in (*trees, *fixed) for column in col_refs(tree))
    )


def _read_from_a_state(
    spec: FoldSpec, part: KernelPayment, state: str
) -> tuple[OpNode, ...]:
    """Return the trees one payment reads, for lives valued from ``state``.

    ``state`` is where the valuation starts for cash and a value at the start,
    and the state held for a reserve, which also turns on how lives got there.
    """
    if state not in _reached(spec, (spec.given,)):
        return ()
    if part.state not in _reached(spec, (state,)):
        return ()
    held = () if state == spec.given else _rates_behind(spec, (spec.given,), state)
    pattern = part.payment.pattern
    return (
        *held,
        *_rates_behind(spec, (state,), part.state),
        *(() if pattern is None else (pattern,)),
    )


def _rates_behind(
    spec: FoldSpec, starts: Iterable[str], state: str
) -> tuple[OpNode, ...]:
    """Return the rates lives leaving ``starts`` meet, that can bear on ``state``."""
    reached = _reached(spec, starts)
    leading = _reached(spec, (state,), backwards=True)
    return tuple(
        edge.rate for edge in spec.edges if edge.src in reached and edge.src in leading
    )


def _reached(
    spec: FoldSpec, starts: Iterable[str], *, backwards: bool = False
) -> frozenset[str]:
    """Return ``starts`` and every state a move leads to from them, or back to them."""
    reached = set(starts)
    waiting = list(reached)
    while waiting:
        state = waiting.pop()
        for edge in spec.edges:
            here, there = (edge.dst, edge.src) if backwards else (edge.src, edge.dst)
            if here == state and there not in reached:
                reached.add(there)
                waiting.append(there)
    return frozenset(reached)


def valuation_of(name: str) -> str | None:
    """Return the valuation whose fold writes the column ``name``, or ``None``.

    Exactly the shape :func:`fold_column` writes: the prefix, sixteen
    lower-case hex characters, an underscore and eight more, then one of
    the kernel's fields. The seeds and index lists the fold stages while
    the plan runs start with the prefix too, and none of them is a column a
    fold writes.
    """
    match = _FOLD_COLUMN.fullmatch(name)
    return None if match is None else match.group(1)


def is_state_graph_column(name: str) -> bool:
    """Return whether ``name`` is a column some valuation's fold writes."""
    return valuation_of(name) is not None


def is_payment_column(name: str) -> bool:
    """Return whether ``name`` holds a stream's value, a fold's lives excepted."""
    return is_state_graph_column(name) and "_occ_" not in name
