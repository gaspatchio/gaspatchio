# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The state-graph fold as a lazy plan: cohorts, their rates on the cells, the kernel.

Section 17's fold runs per policy. The plan groups the policies on the fold's
own inputs -- every frame column its rates and values at entry read, each
policy's period count, and the seeds of a life that starts in a clocked state --
because two policies equal on all of them, down to the sign of a zero, fold
alike: the grouping is exact by construction, and a finer one than needed is
slower, never wrong. For each
cohort it evaluates every rate on its source state's cells (``cell_domain``),
runs the kernel (``core/src/polars_functions/multistate_clock.rs``), and gathers
each field of its answer onto every policy of the cohort, in the frame's own
row order, as a hidden column of its own: a plan gathers only the fields its
lines read.

A rate on the full periods-in-state grid holds ``T(T+1)/2`` numbers per policy,
so the cohorts are folded a slice at a time: the plan's one Python step receives
them when the plan runs and folds them in slices of at most ``_CELLS_PER_SLICE``
cells, which bounds peak memory across policies where the lazy engine alone does
not. What it counts are the rates and patterns the kernel reads: the lists a
slice lays each force and total in sit beside those cells, uncounted, so its
rows and the fold's count of rate values do not turn on how an exit reaches its
forces. A slice holds at least one cohort, whose cells are never split: a single
policy on the full grid of a long or fine horizon -- a weekly axis, or
thousands of periods -- holds all of its own at once, and ``ultimate_after`` is
what bounds those. Each slice is laid out for one horizon by index lists it
carries as columns, so every rate is lowered once, when the plan is built, and
a refusal arrives at the line that declared it. Nothing is collected while the
plan is built.

A clock pooled at ``K`` is checked before its rung stands for every life ``K``
or more periods in (section 17): a rate ``pools_exactly`` cannot prove is also
sent to the kernel past the rung, which holds it to the rung's. Each tree is
decided alone: one that is proved is not read there, so a table that stops on
the rung is not refused for the proof a neighbour lacks. A pool no life of a
horizon goes past never binds, so that horizon folds the state on its full grid,
which holds the same lives in fewer cells, and nothing is checked past the rung.

Nothing the fold never reads can refuse it (section 17: what a cell no life
can reach holds is never read). A state no life reaches -- from where the lives
start, or within a policy's periods -- has its rates typed when the plan is
built, so a rate that is not a number is still refused by its edge, but never
evaluated: the kernel is sent NaN in their place. A rate out of an unclocked
state is read from the period it is first reachable at, and only at the periods
the fold reads where it acts on one value: a table need cover only the ages a
life is exposed at. The plan sends the kernel each state's first period as it
laid the cells out (``kernel_kwargs``), and the kernel, walking the edges
itself, refuses a plan whose count is not its own: no cell is read from a
layout laid out for another, and no NaN is read at all.

An exit under competing forces reads every force out of its state, and writes
their total three times. Each force and each total is laid once in the slice,
where each is a double, and the exits convert from those columns: the same
operations on the same values. A slice that is refused is traced on the trees as
written, so what it says does not turn on which column was laid first.

Every payment the product declares is valued on every fold of it, at an
amount of one. A payment's pattern is read where its lives are, as a rate
is: while in a clocked state, on the state's cells and its seed lane, and
past a pooled rung where the tree cannot prove it the same on the rung, held
to it there as a rate is; while in a state with no clock, and on a move, one
value per period, from the first period a life can be paid it, a pattern that
acts on one value evaluated at those periods alone. A move out of the state
seeded lives start in is made from period 0, on their lane.

A valuation's discount is one factor per period, the same for every cell of
it, sent to the kernel in place of the ones an undiscounted fold reads: a rate
per policy converted on the period's length, or a curve's own factors between
the projection's boundaries. Each is held to a positive finite number before
the slice folds, so a discount the fold cannot read is refused as the discount.
Lives and cash do not read it. A rate's columns are cohort keys, as a rate's
are: two policies equal on all the keys are discounted alike.

What the fold refuses, and how each refusal is said in the model's words,
is ``state_graph_refusal.py``'s: the plan built here hands it one record of
what it laid out.
"""

from __future__ import annotations

import functools
import re
import time
from dataclasses import dataclass, field, replace
from functools import partial
from typing import TYPE_CHECKING, Any, Final, Literal, cast

import numpy as np
import polars as pl
from loguru import logger

from gaspatchio._canonical import SHA256_PREFIX, source_sha_of
from gaspatchio._semantic.ir import (
    AtEntry,
    BinOp,
    Call,
    Col,
    Lit,
    Stay,
    TimeIn,
    WhenThen,
    col_refs,
    walk,
)
from gaspatchio._semantic.vocabulary import VOCABULARY
from gaspatchio._warning import PerformanceWarning, warn
from gaspatchio.frame.lowering._polars.plugins import (
    multistate_clock_cells_kernel,
    multistate_clock_kernel,
)
from gaspatchio.frame.lowering.artefacts import (
    in_a_batch,
    schedule_for,
    state_graph_for,
)
from gaspatchio.frame.lowering.cell_domain import (
    CellFrame,
    cell_binding,
    lower_as_declared,
    lower_on_cells,
    pools_exactly,
    refuse_unless_a_rate,
)
from gaspatchio.frame.lowering.cell_layout import first_periods, grid_cells, tail_cells
from gaspatchio.frame.lowering.columns import column_reference
from gaspatchio.frame.lowering.context import Bound, CellBinding, LoweringContext
from gaspatchio.frame.lowering.kinds import written
from gaspatchio.frame.lowering.polars import lower_mask, lower_polars
from gaspatchio.frame.lowering.state_graph_refusal import (
    FoldRefusals,
    Seed,
    folds_in_their_own_words,
    line_of,
    pattern_line,
    refuse_a_factor_out_of_range,
    refuse_a_rate_out_of_range,
    said_by_the_fold,
    said_of,
)
from gaspatchio.frame.lowering.state_graph_refusal import (
    _and_joined as _joined,
)
from gaspatchio.frame.lowering.state_graph_refusal import (
    _spelled as _as_written,
)
from gaspatchio.frame.lowering.state_graph_spec import (
    ANSWER_COHORT,
    COHORT_COUNT,
    COHORT_POLICIES,
    MOVEMENTS_PAYMENT,
    RUN_HEX,
    STATE_GRAPH_PREFIX,
    VALUATION_HEX,
    FoldDiscount,
    FoldEdge,
    FoldPayment,
    FoldSpec,
    FoldStart,
    KernelPayment,
    StateGraphProduct,
    answer_pack,
    fold_column,
    fold_columns,
    kernel_payments,
    stream_fields,
    struct_dtype,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from numpy.typing import NDArray

    from gaspatchio._semantic.ir import OpNode
    from gaspatchio.frame.lowering.cell_layout import CellIndex
    from gaspatchio.frame.lowering.state_graph_refusal import Group
    from gaspatchio.frame.lowering.state_graph_spec import Quantity
    from gaspatchio.schedule._data import ScheduleData
    from gaspatchio.typing import PolarsDataType

    # A check run where a tree is read: handed what a tree read there is
    # checked in, the columns that tree reads bound where they are read.
    type _Check = Callable[[Callable[[OpNode], LoweringContext]], None]

# The boundary count every projection axis stamps: a policy's periods, plus one.
HORIZON_COLUMN: Final = "num_proj_months"
# The most cells one slice of cohorts folds at once: about 100 MB for a rate of
# two lookups, at the 45-50 bytes a cell measured for slice 3a. The lists a slice
# lays its forces and totals in sit beside these cells and are not counted.
_CELLS_PER_SLICE: Final = 2_000_000
# A group of fewer cohorts than this evaluates every input in its own slice:
# sharing an input is worth laying it out only where a second cohort reads it.
_SHARED_AT_LEAST: Final = 2
# The most cells one slice of cohorts holds where its group shares inputs:
# about 160 MB of the lists laid beside each row, at 8 bytes a cell.
_SHARED_CELLS_PER_SLICE: Final = 20_000_000
# Where a fold of more cohorts than a quarter of its rows is said to share
# little: the rate values it evaluated. The fold was measured at about 40 million
# a second on four cores, so this is about an eighth of a second of folding. A
# book of a few policies never reaches it.
_COHORT_WARNING_CELLS: Final = 5_000_000
_MILLION: Final = 1_000_000
# The operations section 11.1 marks as acting on one value. A rate built of
# nothing else gives a period's value from that period's own values, so it is
# read at the periods the fold reads and nowhere else.
_ONE_VALUE: Final = frozenset(
    operation.identifier for operation in VOCABULARY if operation.one_value
)
# What a force laid in a column is typed as where it is one value per cell.
_CELLS: Final = pl.List(pl.Float64)
_PERIODS: Final = f"{STATE_GRAPH_PREFIX}periods"
_ONES: Final = f"{STATE_GRAPH_PREFIX}ones"
# The call a Curve taken whole is read through, and what it reads it at: the
# curve's discount factor at each boundary of the projection.
_DISCOUNT_FACTOR: Final = "curve.discount_factor"
_BOUNDARIES: Final = "projection_frame.t_years"
# What a tree reads besides the frame: every attribute the formulas-only
# fingerprint masks as a value object's content -- a table's, a join's right
# side's, a mortality wrapper's, a schedule's, a curve's, a column handed over
# at a line. Spelled out here because lowering sits below the calculation
# graph and may not import it; these mirror _CONTENT_ATTRIBUTES,
# _CONTENT_FAMILIES, _SCHEDULE_FORM and _SCHEDULE_RESTATES in
# gaspatchio/frame/graph/fingerprint.py, and tests/multistate/test_fold.py
# fails the moment the two disagree.
_MASKED_BY_NAME: Final[dict[str, frozenset[str]]] = {
    "lookup": frozenset({"table_fingerprint"}),
    "lookup.interpolated": frozenset({"table_fingerprint"}),
    "join": frozenset({"right_fingerprint"}),
    "mortality.at": frozenset({"mortality", "table_fingerprint"}),
    "projection_set": frozenset({"schedule_source_sha"}),
    "injected": frozenset({"content", "origin"}),
}
_MASKED_BY_FAMILY: Final[tuple[tuple[str, str], ...]] = (
    ("curve.", "curve"),
    ("schedule.", "schedule"),
    ("projection_frame.", "schedule"),
    ("rollforward", "schedule"),
    ("state_graph", "schedule"),
    ("state_graph", "bases"),
)
_SCHEDULE_FORM: Final[str] = "schedule_source_sha"
_SCHEDULE_RESTATES: Final[frozenset[str]] = frozenset({"start", "frequency"})
# A month-aligned frequency as a Schedule writes it: '1M', '3M', '6M', '1Y'.
_FREQUENCY: Final = re.compile(r"(\d+)([MY])")
_MONTHS_PER_YEAR: Final = 12
# The word projection.set takes for each frequency a Schedule writes, and the
# word section 17's time axis states a period in (accessors/projection_frame.py
# maps the other way).
_FREQUENCY_WORDS: Final[dict[str, str]] = {
    "1M": "monthly",
    "3M": "quarterly",
    "6M": "semi-annual",
    "1Y": "annual",
    "1W": "weekly",
    "1D": "daily",
}


def occupancy_field(spec: FoldSpec, state: str) -> str:
    """Return the kernel's field holding the expected lives in ``state``, per period."""
    return f"occ_{spec.states.index(state)}"


def occupancy_column(spec: FoldSpec, state: str) -> str:
    """Return the hidden column holding the expected lives in ``state``, per period."""
    return fold_column(spec.column, occupancy_field(spec, state))


def stream_expr(
    spec: FoldSpec, quantity: Quantity, payment: str, *, state: str | None = None
) -> pl.Expr:
    """Return one payment stream's ``quantity`` at a unit amount, read off the fold.

    The sum of its kernel payments' fields (``stream_fields``), added left to
    right in the kernel's order, so one stream on two moves is one sum
    whatever order the moves were declared in. A stream that is one field is
    read as it stands, with no arithmetic, so a +0.0 stays +0.0.
    """
    first, *rest = (
        column_reference(fold_column(spec.column, name))
        for name in stream_fields(spec, quantity, payment, state=state)
    )
    for read in rest:
        first = first + read
    return first


def kernel_kwargs(spec: FoldSpec) -> dict[str, object]:
    """Return the product as the kernel reads it, its states and payments named.

    ``first_periods`` is each state's first period on its grid as the plan
    lays the cells out (``None``: no life reaches it). The kernel walks the
    edges itself and refuses a count that is not its own, so a cell laid out
    for another is never read as this one.

    Every payment the product declares is sent, whatever the fold is read
    for (``kernel_payments``): a payment while in a state as a sojourn there,
    a payment on a move as a transition on that move, by its index in the
    fold's moves. Each is named by its stream, which is how the kernel's
    refusals name it.
    """
    index = {state: i for i, state in enumerate(spec.states)}
    moves = {(edge.src, edge.dst): e for e, edge in enumerate(spec.edges)}
    first = _first_periods(spec)
    parts = kernel_payments(spec)
    return {
        "n_states": len(spec.states),
        "clock": [_clock_setting(spec.clocks, state) for state in spec.states],
        "edges": [[index[edge.src], index[edge.dst]] for edge in spec.edges],
        "payments": [
            {
                "kind": "sojourn",
                "state": index[part.state],
                "timing": part.payment.timing,
            }
            if part.move is None
            else {"kind": "transition", "edge": moves[part.move]}
            for part in parts
        ],
        "given": index[spec.given],
        "state_names": list(spec.states),
        "payment_names": [part.payment.name for part in parts],
        "first_periods": [first[state] for state in spec.states],
    }


def bases_of(trees: Iterable[OpNode]) -> str:
    """Return a digest of which basis each of ``trees`` reads, and where it reads it.

    A product's fingerprint masks every value a call holds as a value
    object's content -- a table's, a join's right side's, a mortality
    wrapper's, a schedule's, a curve's, a column's handed over at a line
    (section 12.6) -- so one product read over a re-sourced table keeps its
    fingerprint, and this digest is what moves. It is positional: for each
    tree in the order ``trees`` holds them, and within a tree for each call
    in the order a walk meets it, the masked values that call holds. So two
    products with one fingerprint that read the same bases in different
    places -- the 3% curve on the death rate and the 10% one on the lapse
    rate, or the other way round -- digest differently, and neither is
    valued as the other. The order of the lines leaves it as long as
    ``trees`` are in the fingerprint's order, which a product holds them in.
    """
    read = [
        [
            [
                node.name,
                [[key, repr(value)] for key, value in node.attrs if key in masked],
            ]
            for node in walk(tree)
            if isinstance(node, Call) and (masked := _masked(node))
        ]
        for tree in trees
    ]
    return source_sha_of({"bases": read})


def period_years_of(schedule: object) -> float | None:
    """Return a projection period's length in years, or None where it has none.

    The length an annual force converts on: a fixed step's own, or a
    month-aligned frequency's (``'1M'`` is a twelfth of a year). A year is no
    whole number of weekly or daily periods, so those state none.
    """
    step_years = getattr(schedule, "step_years", None)
    if step_years:
        return float(step_years)
    steps_per_year = getattr(schedule, "steps_per_year", None)
    if steps_per_year:
        return 1.0 / float(steps_per_year)
    match = _FREQUENCY.fullmatch(str(getattr(schedule, "frequency", None)))
    if match is None:
        return None
    count = int(match.group(1))
    return count / _MONTHS_PER_YEAR if match.group(2) == "M" else float(count)


def frequency_word(frequency: object) -> str:
    """Return a schedule's frequency as projection.set names it: '3M' is quarterly."""
    return _FREQUENCY_WORDS.get(str(frequency), str(frequency))


def state_graph_column(  # noqa: PLR0913 -- the product, its axis, each member of the valuation
    product: StateGraphProduct,
    schedule: str,
    *,
    given: str,
    time_in: OpNode | None,
    seed_entries: Mapping[str, OpNode],
    discount: OpNode | None = None,
    start: FoldStart | None = None,
    moves: tuple[tuple[str, str], ...] | None = None,
) -> str:
    """Name one valuation of ``product``: every column its fold writes is under it.

    ``__state_graph_<16 hex run>_<8 hex valuation>``. The run is the three
    attributes a call reading the product carries -- its fingerprint, the
    ``source_sha()`` of the projection's schedule and its bases digest -- and
    the valuation is the call's members: where the lives start, and their
    seeds. A discounted valuation's members include its discount, its tree's
    ``repr``, so two discounts are two valuations; an undiscounted one is
    named as it was before any reserve was valued, so the lives and the cash
    of a product name one valuation whatever else reads it. So the name is a
    function of the call alone, and the lowering of a call names the
    valuation the frame folded for it.

    Each seed is written in the operation tree's own form, the node's
    ``repr``: a pure function of a frozen node's fields, the same in every
    process. Lowering sits below the format's JSON writer
    (``frame/graph/op_json.py``) and may not import it. Two seeds equal as
    trees name one valuation; two that differ only in how a number was typed
    name two, and fold twice, which is slower and never wrong. The name is
    no column: each field the fold answers is one, under it (``fold_column``).
    """
    run = source_sha_of(
        {
            "fingerprint": product.fingerprint,
            "schedule": schedule,
            "bases": product.bases,
        }
    )
    members: dict[str, Any] = {
        "given": given,
        "time_in": None if time_in is None else repr(time_in),
        "entry": {name: repr(tree) for name, tree in seed_entries.items()},
    }
    if discount is not None:
        members["discount"] = repr(discount)
    if start is not None:
        # A start per policy: this fold values the policies starting in
        # ``given`` among the starts listed, so the column and the list are
        # members too. A valuation of one start for every policy is named as
        # it was before a start could be read off a column.
        members["start"] = repr(start.column)
        members["starts"] = list(start.starts)
    if moves is not None:
        # A count of moves is folded on its own, paying 1 on the moves it
        # counts and no stream of the product, so it is a valuation of its own.
        members["moves"] = [list(move) for move in moves]
    valuation = source_sha_of(members)
    return f"{STATE_GRAPH_PREFIX}{_hex(run, RUN_HEX)}_{_hex(valuation, VALUATION_HEX)}"


def fold_spec(  # noqa: PLR0913 -- the product, its axis, each member of the valuation
    product: StateGraphProduct,
    schedule: ScheduleData,
    *,
    given: str,
    time_in: OpNode | None,
    seed_entries: Mapping[str, OpNode],
    discount: OpNode | None = None,
    start: FoldStart | None = None,
    moves: tuple[tuple[str, str], ...] | None = None,
) -> FoldSpec:
    """Return one valuation of ``product`` on ``schedule``, laid out and named.

    The values at entry are laid out by name, the order ``product`` holds
    them in, its payload writes them in and a call carries them in, whatever
    order they were declared or handed over in.

    Raises:
        RuntimeError: If ``seed_entries`` are not the values fixed on entry
            to ``given``, or an edge is an intensity and ``schedule`` states
            no period length, or it is discounted on a projection with no
            period length. The valuation refuses these in the model's own
            words before it lays the fold out, so reaching here with one is
            an internal fault.
        ValueError: If ``discount`` reads a discount factor other than at the
            projection's boundaries (``discount_of``).

    """
    names = sorted(
        name for name, (state, _) in product.entries.items() if state == given
    )
    if names != sorted(seed_entries):
        msg = (
            f"internal invariant violation: StateGraph '{product.name}' fixes "
            f"{names} on entry to '{given}', and the fold was laid out with "
            f"{sorted(seed_entries)}. The valuation checks its seeds before the "
            f"fold is laid out."
        )
        raise RuntimeError(msg)
    found = None if discount is None else discount_of(discount)
    intensities = any(edge.kind == "intensity" for edge in product.edges)
    years = period_years_of(schedule) if intensities or found is not None else None
    if intensities and years is None:
        msg = (
            f"internal invariant violation: StateGraph '{product.name}' declares "
            f"an intensity, and the projection states no period length to "
            f"convert it on. The valuation refuses that before the fold is laid "
            f"out."
        )
        raise RuntimeError(msg)
    if found is not None and years is None:
        msg = (
            f"internal invariant violation: StateGraph '{product.name}' is "
            f"discounted, and the projection states no period length to discount "
            f"on. The valuation refuses that before the fold is laid out."
        )
        raise RuntimeError(msg)
    seeds = {name: seed_entries[name] for name in names}
    return FoldSpec(
        name=product.name,
        states=product.states,
        clocks=dict(product.clocks),
        edges=product.edges,
        entries=dict(product.entries),
        given=given,
        time_in=time_in,
        seed_entries=seeds,
        period_years=years,
        payments=(
            product.payments
            if moves is None
            else (
                FoldPayment(
                    name=MOVEMENTS_PAYMENT,
                    while_in=None,
                    on=moves,
                    timing="end_of_period",
                    pattern=None,
                ),
            )
        ),
        discount=found,
        start=start,
        column=state_graph_column(
            product,
            schedule.source_sha(),
            given=given,
            time_in=time_in,
            seed_entries=seeds,
            discount=discount,
            start=start,
            moves=moves,
        ),
    )


def discount_kind(tree: OpNode) -> Literal["rate", "curve", "factor"]:
    """Say what a discount's tree is: a rate, a Curve read whole, or neither.

    ``curve``: exactly ``curve.discount_factor(projection_frame.t_years(...))``,
    a curve's discount factor at each boundary of the projection, which is how
    a Curve passed as the discount is carried. ``factor``: any other tree that
    reads a discount factor -- at a column of times, inside arithmetic --
    which is neither a rate nor a curve read whole. ``rate``: anything else,
    one annual effective rate per policy.
    """
    if (
        isinstance(tree, Call)
        and tree.name == _DISCOUNT_FACTOR
        and len(tree.args) == 1
        and isinstance(tree.args[0], Call)
        and tree.args[0].name == _BOUNDARIES
    ):
        return "curve"
    if any(
        isinstance(node, Call) and node.name == _DISCOUNT_FACTOR for node in walk(tree)
    ):
        return "factor"
    return "rate"


def discount_of(tree: OpNode) -> FoldDiscount:
    """Return what a valuation discounts on, read off the tree its call carries.

    Raises:
        ValueError: If the tree reads a discount factor other than at the
            projection's boundaries. The valuation refuses that before a call
            carries it, so the record was written by hand.

    """
    kind = discount_kind(tree)
    if kind == "factor":
        msg = (
            "the discount this call carries reads a discount factor, "
            "curve.discount_factor(...), other than at the projection's boundaries, "
            "and a valuation's discount is an annual effective rate per policy or "
            "a Curve read whole: the record was not written by the product's "
            "valuation. Value the product again, passing discount= a rate or the "
            "Curve itself."
        )
        raise ValueError(msg)
    return FoldDiscount(kind="curve" if kind == "curve" else "rate", tree=tree)


def discount_factors(
    discount: FoldDiscount, *, years: float, on_frame: LoweringContext
) -> pl.Expr:
    """Return the one-period factors the kernel folds back on, ``T`` per policy.

    A rate ``i`` is annual effective, so a period of ``years`` is discounted by
    ``(1 + i) ** -years``, every period alike; it is laid as long as the
    policy's periods inside the fold. A Curve is read whole: its discount
    factor at each boundary of the projection, the first taken as 1, and
    period ``k`` discounted by ``DF(t_k+1) / DF(t_k)``. The factors over the
    first ``k`` periods multiply to ``DF(t_k)``, the curve's own -- never a rate
    read off it, which would discount a 30-year payment by another number.

    The two read time differently. A rate takes the period's nominal length,
    a Curve the axis's own year fractions. On a fixed step they agree, and on
    a calendar axis counting ``OneTwelfth`` a flat curve and the same flat
    rate differ in the last bits. On a day-counted calendar they differ by
    what the day count makes of each period: about 1.5e-4 of a reserve on
    ``Actual365Fixed``.
    """
    if discount.kind == "rate":
        rate = lower_polars(discount.tree, on_frame).cast(pl.Float64)
        return pl.col(_ONES) * (1.0 + rate).pow(-years)
    factors = lower_polars(discount.tree, on_frame).cast(pl.List(pl.Float64))
    from_one = pl.concat_list(pl.lit(1.0), factors.list.slice(1))
    return from_one.list.slice(1) / from_one.list.head(from_one.list.len() - 1)


def product_reads(product: StateGraphProduct) -> tuple[str, ...]:
    """Return the columns ``product`` reads, first mention first, then the horizon.

    Its rates, values at entry and payment patterns in the fingerprint's
    order, and the boundary count every projection axis stamps: what the
    product's node reads, bound where the frame first values it.
    """
    read = (name for tree in product.trees for name in col_refs(tree))
    return tuple(dict.fromkeys([*read, HORIZON_COLUMN]))


def time_axis_of(schedule: ScheduleData) -> dict[str, Any]:
    """Return section 17's ``time_axis`` for a product valued on ``schedule``.

    ``periods`` names the boundary count every projection axis stamps, one
    more than the periods: a projection of T periods lays T + 1 boundaries.
    A calendar axis states its frequency in the words ``projection.set``
    takes. A fixed step states its length as the model wrote it, in years
    or as steps a year, and no frequency. A product's intensities are annual
    forces, converted on the period here.
    """
    axis: dict[str, Any] = {
        "periods": HORIZON_COLUMN,
        "frequency": None,
        "intensity_basis": "annual",
    }
    if schedule.frequency is not None:
        axis["frequency"] = frequency_word(schedule.frequency)
    elif schedule.steps_per_year is not None:
        axis["steps_per_year"] = schedule.steps_per_year
    else:
        axis["step_years"] = schedule.step_years
    return axis


def seed_moves(spec: FoldSpec, column: str, *, it: str) -> str:
    """Return how to pass later values of ``column`` to the arguments that read it.

    The valuation's own arguments: its seeds, and its discount. Empty where
    none of them reads ``column``. A seed passed as
    the column itself is passed the later column -- ``it`` names that
    column in the sentence -- as ``time_in=`` or ``entry= '<name>'``. A seed
    passed as a formula over it is passed the same formula over the later
    column: the column alone would read, say, days where the formula made
    them months, which values another basis. A Curve reads the projection's
    own boundaries, so a column under them moved means projecting again.
    """
    passed = [
        *([("time_in=", spec.time_in)] if spec.time_in is not None else []),
        *(
            (f"entry= '{name}'", as_the_model_passed_it(tree))
            for name, tree in spec.seed_entries.items()
        ),
    ]
    discount = spec.discount
    if discount is not None and discount.kind == "rate":
        passed.append(("discount=", discount.tree))
    reading = [
        (argument, tree) for argument, tree in passed if column in col_refs(tree)
    ]
    bare = [argument for argument, tree in reading if isinstance(tree, Col)]
    moves = [f"pass {it} as {' and '.join(bare)}"] if bare else []
    moves += [
        f"pass {seed_as_passed(argument, tree)} again as the same expression with "
        f"the new column in place of {column!r}"
        for argument, tree in reading
        if not isinstance(tree, Col)
    ]
    if (
        discount is not None
        and discount.kind == "curve"
        and column in col_refs(discount.tree)
    ):
        moves.append(
            "project the frame again with af.projection.set(...) and pass "
            "discount= the same Curve, which reads the boundaries that projection "
            "lays"
        )
    return " and ".join(moves)


def _first_periods(spec: FoldSpec) -> dict[str, int | None]:
    """Return each state's first period on its grid as the plan lays it out."""
    moves = [(edge.src, edge.dst) for edge in spec.edges]
    return first_periods(
        spec.states, moves, spec.given, seeded=spec.given in spec.clocks
    )


def materialise(
    plan: pl.LazyFrame,
    *,
    frame: object,
    spec: FoldSpec,
    axes: tuple[str, ...] = (),
) -> pl.LazyFrame:
    """Return ``plan`` with every column the fold writes on it, one row per policy.

    The cohorts are folded in one expression over the plan, which reads the
    columns the cohorts are told apart on and nothing else, so the optimiser
    reads from the source only the columns the plan's lines need. Each field
    of the fold's answer is gathered onto the rows as a hidden column of its
    own (``fold_columns``), so only the fields some line reads are gathered:
    a reserve's dozen fields cost what the one a line reads costs, and a
    valuation no line reads is not folded. A filter written after the fold
    stays after it: the fold values the whole plan, and says so.

    The edges are folded in the order the product's fingerprint writes them,
    by their ``(from, to)`` states, not the order they were declared in: the
    exits out of a state, and the forces summed into its total, then add up
    in one order, so two declarations with one fingerprint, and so one
    column, fold to the same bits.

    Args:
        plan: The frame's lazy plan.
        frame: The frame, which types what its formulas read (the lowering
            context's frame).
        spec: The valuation to fold.
        axes: The columns the frame records as a scenario axis, which the
            warning on the cohorts does not advise rounding. The frame hands
            them over, because lowering sits below scenarios.

    Returns:
        ``plan`` with ``fold_columns(spec)`` on it, in the frame's row
        order. Nothing is collected: the cohorts are folded when the plan runs.

    """
    laid = _staged(plan, frame=frame, spec=spec)
    fold = replace(laid.fold, axes=axes)
    folding = _Folding.of(fold)
    # One expression over the plan, not a second branch of it joined back: a
    # plan read twice is a plan its every reader walks twice, and each fold
    # laid on it doubles what the next one walks. The fold reads the columns
    # it is told apart on, as one struct, and answers its cohorts and each
    # row's cohort (``_Folding``).
    held = pl.map_batches(
        [pl.struct(*fold.grouping)],
        folding,
        return_dtype=folding.dtype(),
        is_elementwise=False,
    ).alias(fold.column)
    # Each field is read out of its pack and gathered onto the rows by their
    # cohort in an expression of its own, so the optimiser drops every one no
    # line reads: a reserve's thousands of fields cost what the one a line
    # reads costs, and a valuation no line reads is not folded at all.
    cohort = pl.col(fold.column).struct.field(ANSWER_COHORT)
    laid_on = laid.plan.with_columns(held).with_columns(
        pl.col(fold.column)
        .struct.field(answer_pack(at))
        .list.get(within)
        .gather(cohort)
        .alias(name)
        for name, (at, within) in folding.places().items()
    )
    return laid_on.drop(fold.column, *laid.working)


@dataclass(frozen=True, slots=True)
class _Folding:
    """Fold each cohort among a plan's rows once, and say which is each row's.

    Called with the columns the fold is told apart on, as one struct, it
    answers a struct with one row per row it was handed. Each cohort's
    answer is packed into its first rows, one row a cohort and the rest
    null: the fields of one type as one list (``packs``), so the struct
    holds a field per type, not one per field of the answer. ``ANSWER_COHORT``
    holds each row's cohort, by its place among them. ``materialise`` reads
    each field out of its pack and gathers it onto the rows, so a field no
    line reads is never gathered.

    Packed, because a struct of the answer's every field -- thousands, for a
    product of many states -- costs Polars time in its width to read each
    field from, every time it types the plan.

    A module's class, not a closure, so Polars can write the plan out with
    the standard library's pickle: the batch guard reads a plan that way.
    """

    fold: _Fold
    # The fields of the answer, one tuple of names per type, in their order.
    packs: tuple[tuple[str, ...], ...]

    @classmethod
    def of(cls, fold: _Fold) -> _Folding:
        """Pack the fields ``fold`` answers by their type, in their order."""
        by_type: dict[PolarsDataType, list[str]] = {}
        for name, dtype in fold_columns(fold.spec).items():
            by_type.setdefault(dtype, []).append(name)
        return cls(fold, tuple(tuple(names) for names in by_type.values()))

    def dtype(self) -> pl.Struct:
        """Return the type of the struct the fold answers: its packs, then cohorts."""
        types = fold_columns(self.fold.spec)
        return pl.Struct(
            {
                **{
                    answer_pack(at): pl.List(types[names[0]])
                    for at, names in enumerate(self.packs)
                },
                ANSWER_COHORT: pl.get_index_type(),
            }
        )

    def places(self) -> dict[str, tuple[int, int]]:
        """Return each field's pack and its place in it, in the answer's order."""
        places = {
            name: (at, within)
            for at, names in enumerate(self.packs)
            for within, name in enumerate(names)
        }
        return {name: places[name] for name in fold_columns(self.fold.spec)}

    def __call__(self, struct: Sequence[pl.Series]) -> pl.Series:
        """Return the cohorts' answers, packed, beside each row's cohort."""
        (keys,) = struct
        rows = keys.struct.unnest()
        grouping = list(self.fold.grouping)
        # Each cohort once, beside the plan's height, so the fold can say what
        # it valued. Distinct rows, because each cohort is folded from the
        # values it hands over: the streaming group_by returns its keys decoded
        # from their row encoding, which writes -0.0 as 0.0, and a rate can
        # tell the two apart.
        counted = [pl.len().alias(COHORT_COUNT)]
        if self.fold.spec.start is not None:
            # A start per policy: each cohort beside how many policies it
            # holds, so a start the line does not list is refused with its count.
            counted.append(pl.len().over(grouping).alias(COHORT_POLICIES))
        cohorts = rows.select(*grouping, *counted).unique(
            subset=grouping, maintain_order=True
        )
        with said_by_the_fold():
            answered = self.fold.run(cohorts)
        at = rows.select(grouping).join(
            answered.select(grouping).with_row_index(ANSWER_COHORT),
            on=grouping,
            how="left",
            nulls_equal=True,
            maintain_order="left",
        )
        # Each field a list of one value, so a field that is itself a list
        # stays one value of the pack, and a null stays null.
        packed = answered.select(
            pl.concat_list(pl.col(names).repeat_by(1)).alias(answer_pack(at))
            for at, names in enumerate(self.packs)
        )
        return (
            pl.concat([packed, packed.clear(rows.height - packed.height)])
            .with_columns(at.get_column(ANSWER_COHORT))
            .to_struct(keys.name)
        )


@dataclass(frozen=True, slots=True, eq=False)
class _Staged:
    """A plan with one valuation's seeds and signs staged, and its fold laid out.

    ``working`` names the columns staged, which the plan drops once folded.
    """

    plan: pl.LazyFrame
    fold: _Fold
    schema: pl.Schema
    working: tuple[str, ...]


def _staged(plan: pl.LazyFrame, *, frame: object, spec: FoldSpec) -> _Staged:
    """Return ``plan`` with ``spec``'s seeds and signs staged, its fold laid out.

    The edges are laid in the fingerprint's order, the seeds staged as
    columns, every rate and pattern lowered (``_build``), and each float key's
    sign staged beside it.
    """
    spec = replace(spec, edges=_in_the_fingerprints_order(spec.edges))
    on_frame = LoweringContext(frame=frame)
    seeds = _seeds(spec, on_frame)
    if spec.start is not None:
        seeds[start_column(spec)] = lower_polars(spec.start.column, on_frame).cast(
            pl.String
        )
    staged = (
        plan.with_columns(*(expr.alias(name) for name, expr in seeds.items()))
        if seeds
        else plan
    )
    schema = staged.collect_schema()
    fold = _build(spec, on_frame=on_frame, schema=schema)
    signed = {name: _sign_of(pl.col(key), schema[key]) for name, key in fold.signs}
    if signed:
        staged = staged.with_columns(expr.alias(name) for name, expr in signed.items())
    return _Staged(staged, fold, schema, (*seeds, *signed))


@dataclass(frozen=True, slots=True, eq=False)
class FoldCells:
    """One policy's fold, cell by cell, and what the kernel was sent to fold it.

    ``horizon`` is the periods ``T`` the policy runs, ``None`` where it runs
    none. ``clocks`` is each state's clock as the kernel was sent it: ``-1``
    none, ``0`` the full grid -- also a pooled state no life of this policy
    goes past the rung of -- and ``K`` pooled at ``K``. ``first`` is each
    state's first period on its grid, ``None`` where no life reaches it.
    ``seed`` is the periods a life starting in a clocked state has already
    spent there (0 for any other).

    ``lists`` holds, by name, each list as the kernel read or wrote it: the
    cells plugin's fields (``lives__{s}``, ``lives__lane``,
    ``value__{p}__{s}``, ``value__{p}__lane``), and what it was sent:
    ``edge_{e}`` and ``edge_lane_{e}``, the probabilities on edge ``e`` of
    ``spec.edges`` on its source's cells or periods and on the seed lane, and
    ``pay_{p}`` and ``pay_lane_{p}``, payment ``p`` of ``parts``'s pattern
    alike. ``beside`` is the policy's row of the columns asked for beside it.
    """

    spec: FoldSpec
    parts: tuple[KernelPayment, ...]
    horizon: int | None
    clocks: tuple[int, ...]
    first: tuple[int | None, ...]
    seed: int
    lists: Mapping[str, NDArray[np.float64]]
    beside: pl.DataFrame


# What the cells of one row keep beside the kernel's answer.
_KEPT: Final = f"{STATE_GRAPH_PREFIX}kept_"


def fold_cells(
    plan: pl.LazyFrame,
    *,
    frame: object,
    spec: FoldSpec,
    beside: Mapping[str, pl.Expr],
) -> FoldCells:
    """Fold ``plan``'s one row as ``materialise`` lays its fold, answering cell by cell.

    The valuation is laid out as ``materialise`` lays it (``_staged``), and
    its one cohort is collected with ``beside``, then folded
    by ``_Fold.cells``: the same inputs as the answer's own fold, through the
    plugin that hands back the cells it sums. Nothing is put on the frame.

    Args:
        plan: The frame's lazy plan, holding exactly one row.
        frame: The frame, which types what its formulas read.
        spec: The valuation to fold.
        beside: Expressions over the frame's row to collect with it, by name.

    Returns:
        The row's cells, and what the kernel read to fold them.

    """
    laid = _staged(plan, frame=frame, spec=spec)
    names = {name: f"{_KEPT}beside_{i}" for i, name in enumerate(beside)}
    # The plan holds every fold laid on the frame before this one.
    with folds_in_their_own_words():
        row = laid.plan.select(
            *laid.fold.grouping,
            *(expr.alias(names[name]) for name, expr in beside.items()),
        ).collect()
    cells = laid.fold.cells(row, list(names.values()))
    return replace(
        cells, beside=cells.beside.rename(dict(zip(names.values(), names, strict=True)))
    )


def unnested(
    folded: pl.DataFrame,
    *,
    grouping: Sequence[str],
    column: str,
    fields: Sequence[str],
    names: Sequence[str],
) -> pl.DataFrame:
    """Return ``folded``'s answer struct as one hidden column per field.

    The struct's fields are renamed to their hidden columns and unnested in
    one step: a field read on its own costs Polars time in the struct's width,
    so reading each of thousands of fields that way grew with their square.
    The hidden names cannot meet a column of the model's. A rename goes by
    position, so the struct must hold exactly ``fields``, in order, before it
    is renamed.

    Raises:
        RuntimeError: If the struct's fields are not ``fields`` in order, or
            ``names`` does not name each of them once.

    """
    held = [field.name for field in cast("pl.Struct", folded.schema[column]).fields]
    if held != list(fields) or len(names) != len(fields):
        missing = [name for name in fields if name not in held]
        extra = [name for name in held if name not in fields]
        moved = next(
            (
                (at, want, got)
                for at, (want, got) in enumerate(zip(fields, held, strict=False))
                if want != got
            ),
            None,
        )
        msg = (
            f"internal invariant violation: the fold {column!r} answered "
            f"{len(held)} fields where its layout has {len(fields)} and names "
            f"{len(names)} hidden columns (missing {missing[:5]}, unexpected "
            f"{extra[:5]}, first out of place {moved}). The kernel writes its "
            f"fields in the order the layout states them."
        )
        raise RuntimeError(msg)
    return folded.select(
        *grouping, pl.col(column).struct.rename_fields(list(names))
    ).unnest(column)


def _floats(values: object) -> NDArray[np.float64]:
    """Return one list cell of a row as doubles; an empty array for none."""
    if values is None:
        return np.zeros(0, dtype=np.float64)
    return cast("pl.Series", values).to_numpy().astype(np.float64, copy=False)


# The fields a discount never reaches: the lives, folded forward, and each
# payment's cash, summed forward.
_UNDISCOUNTED_FIELDS: Final = ("occ_", "cf_")


def undiscounted(spec: FoldSpec, run: tuple[str, str, str]) -> FoldSpec:
    """Return ``spec``'s valuation with no discount: the lives' and the cash's own.

    The same product, the same lives starting where they start with the same
    seeds, folded back at a factor of one. It is laid out as a call reading it
    lays it out (``fold_spec``), so it is filed and named as that call's. A
    valuation of one listed start keeps its start: its fold values only the
    policies starting there, so it answers that start's call, never a call
    starting every policy in one state.
    """
    return fold_spec(
        state_graph_for(*run),
        schedule_for(run[1]),
        given=spec.given,
        time_in=spec.time_in,
        seed_entries=spec.seed_entries,
        start=spec.start,
    )


def undiscounted_fields(spec: FoldSpec) -> tuple[str, ...]:
    """Return the fields of ``spec``'s fold no discount reaches."""
    return tuple(
        field.name
        for field in struct_dtype(spec).fields
        if field.name.startswith(_UNDISCOUNTED_FIELDS)
    )


def answer_undiscounted(
    plan: pl.LazyFrame, *, laid: FoldSpec, bare: FoldSpec
) -> pl.LazyFrame:
    """Return ``plan`` with ``bare``'s lives and cash read off ``laid``'s fold.

    ``laid`` is a discounted valuation and ``bare`` the same one with none.
    Lives fold forward and cash is summed forward, neither reading the
    discount, so the two folds hold them alike, bit for bit: a model reading
    the lives, the cash and a discounted reserve folds once. The reserve and
    the value at start are the discount's own, and ``bare`` is given none of
    them here: a line reading them undiscounted lays ``bare``'s own fold.
    """
    return plan.with_columns(
        column_reference(fold_column(laid.column, field)).alias(
            fold_column(bare.column, field)
        )
        for field in undiscounted_fields(bare)
    )


@dataclass(frozen=True, slots=True)
class _Layout:
    """One clocked state's index lists: its grid, or its cells past a pooled rung."""

    state: int
    ultimate_after: int | None
    first: int | None
    lists: int
    past_the_rung: bool

    def column(self, role: str) -> str:
        """Name the index list ``role`` (period, months, entry or ones)."""
        where = "past" if self.past_the_rung else "grid"
        return f"{STATE_GRAPH_PREFIX}{where}_{self.state}_{role}"

    def alike(self) -> tuple[bool, int | None, int | None]:
        """Return what its cells depend on besides the horizon: equal, same cells."""
        return (self.past_the_rung, self.ultimate_after, self.first)

    def cells(self, horizon: int, *, full: bool = False) -> CellIndex:
        """Return the cells over ``horizon`` periods.

        ``full``: the grid unpooled, where no life goes past the rung.
        """
        if self.past_the_rung and self.ultimate_after is not None:
            return tail_cells(horizon, self.ultimate_after, self.first)
        return grid_cells(horizon, None if full else self.ultimate_after, self.first)

    def schema(self) -> dict[str, pl.DataType]:
        """Return the index lists' columns and types."""
        index = pl.List(pl.Int64)
        return {
            self.column("period"): index,
            self.column("months"): index,
            self.column("entry"): index,
            self.column("ones"): pl.List(pl.Float64),
        }

    def columns(self, cells: CellIndex) -> list[pl.Expr]:
        """Return the index lists of ``cells``, one list per slice.

        A state no life reaches is sent NaN on its cells, as long as its
        ``ones``, so its other lists are never read and are not laid.
        """
        ones = _listed(np.ones(len(cells)), self.column("ones"))
        if self.first is None:
            return [ones]
        return [
            _listed(cells.period, self.column("period")),
            _listed(cells.months, self.column("months")),
            _listed(cells.entry, self.column("entry")),
            ones,
        ]

    def unread(self) -> pl.Expr:
        """Return NaN on every cell: what stands for what no life reaches."""
        return _unread(self.column("ones"))


@dataclass(frozen=True, slots=True, eq=False)
class _Staying:
    """A payment's pattern paid on the lives that stay, in one group of inputs.

    ``rest`` is the pattern less its stay, lowered where the group reads it,
    and ``ones`` the 1.0 the stay starts from there. The stay is read off the
    moves out of the state, ``exits`` by their index, as the inputs at hand
    hold them: the forces laid once where the fold reads them, each exit as
    written where a refusal is traced (``_Args.staged``, ``_Args.written``).
    ``own`` holds the exits lowered here instead, where the fold lays none in
    the group -- past a pooled rung every rate out of the state is proved on.
    """

    rest: pl.Expr
    ones: pl.Expr
    exits: tuple[int, ...]
    own: tuple[pl.Expr, ...] | None = None

    def paid(self, exits: Sequence[pl.Expr]) -> pl.Expr:
        """Return the pattern: the stay over ``exits`` times the rest of it.

        One less each exit's probability, in the order of the product's
        moves, as the kernel moves the lives: the same values subtracted in
        the same order, so the same bits.
        """
        share = functools.reduce(
            lambda left, right: left - right, self.own or exits, self.ones
        )
        return (share * self.rest).cast(pl.List(pl.Float64))

    def standing(self, exits: Sequence[pl.Expr]) -> pl.Expr:
        """Return what stands in for the pattern: the columns it reads, never run."""
        return pl.struct(self.rest, *(self.own or exits))


@dataclass(frozen=True, slots=True, eq=False)
class _PaymentInputs:
    """Each payment's inputs to the kernel, in order, and NaN in their place.

    ``first`` is, per payment, the first period its pattern is read at; a
    policy whose last period comes before it reads none, and is sent the NaN
    in ``unread_grid`` and ``unread_past`` instead. ``sources`` is each
    payment's state's index.
    """

    parts: tuple[KernelPayment, ...]
    grid: tuple[pl.Expr, ...]
    lane: tuple[pl.Expr, ...]
    past: tuple[pl.Expr, ...]
    past_lane: tuple[pl.Expr, ...]
    unread_grid: tuple[pl.Expr, ...]
    unread_past: tuple[pl.Expr, ...]
    first: tuple[int | None, ...]
    sources: tuple[int, ...]
    # Each pattern paid on the lives that stay, by its group and payment: its
    # input above is composed from the exits the inputs hold (``composed``).
    stays: Mapping[tuple[Group, int], _Staying] = field(default_factory=dict)

    def over(
        self, horizon: int | None, full: frozenset[int] = frozenset()
    ) -> tuple[tuple[pl.Expr, ...], tuple[pl.Expr, ...], tuple[pl.Expr, ...]]:
        """Return the grid, past and past-lane groups over ``horizon``.

        An unread pattern is sent NaN; a payment in a state of ``full`` is
        checked nowhere past the rung, as that state's rates are not.
        """
        return _groups_over(self, horizon, full)

    def composed(
        self, exits: Mapping[Group, Sequence[pl.Expr]], *, standing: bool = False
    ) -> _PaymentInputs:
        """Return these inputs, each staying pattern composed from ``exits``.

        ``exits`` are the edges' inputs, group by group, in one form: the
        forces laid once, the exits as written, or what stands in for them;
        ``standing`` composes what stands in for the patterns too, and keeps
        them to be composed again.
        """
        if not self.stays:
            return self
        groups: dict[Group, list[pl.Expr]] = {
            "grid": list(self.grid),
            "lane": list(self.lane),
            "past": list(self.past),
            "past_lane": list(self.past_lane),
        }
        for (group, p), stay in self.stays.items():
            read = [exits[group][e] for e in stay.exits]
            groups[group][p] = stay.standing(read) if standing else stay.paid(read)
        return replace(
            self,
            grid=tuple(groups["grid"]),
            lane=tuple(groups["lane"]),
            past=tuple(groups["past"]),
            past_lane=tuple(groups["past_lane"]),
            stays=self.stays if standing else {},
        )


@dataclass(frozen=True, slots=True, eq=False)
class _Stage:
    """One state's forces where one group reads them, each laid once.

    ``forces`` are the columns each force is laid in, then ``total`` the state's
    total over them, and ``exits`` each intensity's exit as the kernel reads it
    from those columns, by the edge's index. ``source`` is the state's index,
    and ``first`` the period that group's exits are first read at (``None``:
    from the start).
    """

    group: Group
    source: int
    first: int | None
    forces: tuple[pl.Expr, ...]
    total: pl.Expr
    exits: Mapping[int, pl.Expr]

    def is_read(self, horizon: int | None, full: frozenset[int]) -> bool:
        """Say whether a slice over ``horizon`` reads these exits (``_groups_over``).

        Otherwise the exits are sent NaN or nothing, and a force laid anyway
        would evaluate a rate the fold never reads.
        """
        if self.group in ("past", "past_lane") and self.source in full:
            return False
        return self.first is None or horizon is None or self.first < horizon


@dataclass(frozen=True, slots=True, eq=False)
class _Args:
    """The kernel's inputs, and the NaN that stands for an edge no life reaches.

    ``grid`` and ``past`` already hold NaN for an edge out of a state no life
    reaches from where the lives start. ``unread_grid`` and ``unread_past``,
    one per edge, stand for the others in a policy whose last period comes
    before its source state's ``first``. ``paid`` are the payments' inputs,
    laid out alike. ``sources`` is each edge's source state's index.

    Each input holds its tree as written, which ``kernel`` and ``inputs``
    answer with: what the fold's refusals read. ``stages`` lay the forces
    once, and ``folding`` is the same call reading the exits from them. An
    exit a stage reads is lowered as written only when it is asked for: until
    then ``deferred`` holds how to lower it, by its group and edge, and its
    input stands in as the forces it reads, which is all the fold's keys and
    its check of a per-period column's length read (``as_written=False``).
    """

    head: tuple[pl.Expr, ...]
    grid: tuple[pl.Expr, ...]
    lane: tuple[pl.Expr, ...]
    past: tuple[pl.Expr, ...]
    past_lane: tuple[pl.Expr, ...]
    unread_grid: tuple[pl.Expr, ...]
    unread_past: tuple[pl.Expr, ...]
    first: tuple[int | None, ...]
    paid: _PaymentInputs
    kwargs: Mapping[str, object]
    edges: tuple[FoldEdge, ...]
    sources: tuple[int, ...]
    column: str
    stages: tuple[_Stage, ...] = ()
    deferred: Mapping[tuple[Group, int], Callable[[], pl.Expr]] = field(
        default_factory=dict
    )
    written_out: list[_Args] = field(default_factory=list, repr=False)

    def written(self) -> _Args:
        """Return these inputs with every deferred exit lowered as written, once.

        Lowered in the order ``_build`` read them, and kept, so a slice traced
        twice lowers nothing again.
        """
        if not self.deferred and not self.paid.stays:
            return self
        if not self.written_out:
            groups = self._groups()
            for (group, e), lower in self.deferred.items():
                groups[group][e] = lower()
            self.written_out.append(self._with(groups, deferred={}))
        return self.written_out[0]

    def folding(
        self,
        horizon: int | None,
        *,
        full: frozenset[int],
        cells: bool = False,
        shared: Mapping[int, str] | None = None,
    ) -> pl.Expr:
        """Return ``kernel(horizon)`` reading each staged exit from its columns.

        ``shared`` names, by its place in the kernel's arguments, each input
        evaluated once for the slice's group and laid as a column of its own.
        """
        return self.staged().kernel(horizon, full=full, cells=cells, shared=shared)

    def staged(self) -> _Args:
        """Return these inputs with each staged exit read from its columns."""
        groups = self._groups()
        for stage in self.stages:
            for e, converted in stage.exits.items():
                groups[stage.group][e] = converted
        return self._with(groups, deferred={})

    def _groups(self) -> dict[Group, list[pl.Expr]]:
        return {
            "grid": list(self.grid),
            "lane": list(self.lane),
            "past": list(self.past),
            "past_lane": list(self.past_lane),
        }

    def _with(
        self,
        groups: Mapping[Group, list[pl.Expr]],
        *,
        deferred: Mapping[tuple[Group, int], Callable[[], pl.Expr]],
    ) -> _Args:
        return replace(
            self,
            grid=tuple(groups["grid"]),
            lane=tuple(groups["lane"]),
            past=tuple(groups["past"]),
            past_lane=tuple(groups["past_lane"]),
            paid=self.paid.composed(groups),
            deferred=deferred,
            written_out=[],
        )

    def stages_read(
        self, horizon: int | None, *, full: frozenset[int]
    ) -> tuple[_Stage, ...]:
        """Return the stages whose exits ``folding(horizon)`` reads."""
        return tuple(stage for stage in self.stages if stage.is_read(horizon, full))

    def kernel(
        self,
        horizon: int | None = None,
        *,
        full: frozenset[int] = frozenset(),
        cells: bool = False,
        as_written: bool = True,
        shared: Mapping[int, str] | None = None,
    ) -> pl.Expr:
        """Return the kernel's call over ``horizon`` periods (``None``: any).

        An edge whose source state is first reachable at or after
        ``horizon`` reads nothing in those periods, so it is sent NaN, and so
        is a payment read first at or after it. A state in ``full`` is pooled
        where no life goes past the rung: it is sent the full grid, clock 0 and
        no check past the rung, for its rates and its payments' patterns
        alike. The groups go in the kernel's order: the edges' cells, their
        seed lane, the payments' cells, their seed lane, then the same four
        past a pooled rung. ``cells`` asks the same fold to answer with the
        lives and values in each cell it summed, rather than the sums.
        ``as_written=False`` leaves each deferred exit standing in as the
        forces it reads: a call to read the columns of, never to fold.
        """
        if as_written and (self.deferred or self.paid.stays):
            return self.written().kernel(horizon, full=full, cells=cells)
        args = list(self.arguments(horizon, full))
        for at, name in (shared or {}).items():
            args[at] = pl.col(name)
        kernel = multistate_clock_cells_kernel if cells else multistate_clock_kernel
        return kernel(tuple(args), self.kwargs_over(full)).alias(self.column)

    def arguments(
        self, horizon: int | None, full: frozenset[int] = frozenset()
    ) -> tuple[pl.Expr, ...]:
        """Return the kernel's arguments over ``horizon``, in its order."""
        grid, past, past_lane = self._over(horizon, full)
        paid_grid, paid_past, paid_past_lane = self.paid.over(horizon, full)
        return (
            *self.head,
            *grid,
            *self.lane,
            *paid_grid,
            *self.paid.lane,
            *past,
            *past_lane,
            *paid_past,
            *paid_past_lane,
        )

    def kwargs_over(self, full: frozenset[int]) -> dict[str, object]:
        """Return the kernel's kwargs, each state of ``full`` sent the full grid."""
        kwargs = dict(self.kwargs)
        if full:
            clocks = cast("list[int]", kwargs["clock"])
            kwargs["clock"] = [0 if i in full else c for i, c in enumerate(clocks)]
        return kwargs

    def inputs(
        self,
        horizon: int | None,
        *,
        full: frozenset[int] = frozenset(),
        as_written: bool = True,
    ) -> tuple[tuple[FoldEdge | KernelPayment, Group, pl.Expr], ...]:
        """Return each rate's and pattern's inputs as ``kernel(horizon)`` sends them.

        Each is the move whose rate it is or the payment whose pattern it is,
        the group it is read in, and its expression, in the kernel's order:
        the edges' cells or periods, their seed lane, the payments' cells or
        periods, their seed lane, then the same four past a pooled rung. An
        input sent empty -- no lane, no check -- refuses nothing.
        ``as_written=False`` reads as ``kernel`` does.
        """
        if as_written and (self.deferred or self.paid.stays):
            return self.written().inputs(horizon, full=full)
        grid, past, past_lane = self._over(horizon, full)
        paid_grid, paid_past, paid_past_lane = self.paid.over(horizon, full)
        edges, parts = self.edges, self.paid.parts
        groups: tuple[
            tuple[Group, Sequence[FoldEdge | KernelPayment], tuple[pl.Expr, ...]], ...
        ] = (
            ("grid", edges, grid),
            ("lane", edges, self.lane),
            ("grid", parts, paid_grid),
            ("lane", parts, self.paid.lane),
            ("past", edges, past),
            ("past_lane", edges, past_lane),
            ("past", parts, paid_past),
            ("past_lane", parts, paid_past_lane),
        )
        return tuple(
            (source, group, expr)
            for group, sources, exprs in groups
            for source, expr in zip(sources, exprs, strict=True)
        )

    def _over(
        self, horizon: int | None, full: frozenset[int] = frozenset()
    ) -> tuple[tuple[pl.Expr, ...], tuple[pl.Expr, ...], tuple[pl.Expr, ...]]:
        """Return the grid, past and past-lane groups over ``horizon``.

        An unread edge is sent NaN; an edge out of a state in ``full`` is
        checked nowhere past the rung.
        """
        return _groups_over(self, horizon, full)


@dataclass(frozen=True, slots=True, eq=False)
class _Discounting:
    """What the fold discounts on, as the kernel reads it and a refusal names it.

    ``factors`` are the one-period factors the kernel folds back on;
    ``checked`` is what is held to its range before the kernel reads it -- the
    rate per policy, or a curve's factors; ``written`` names the discount as
    the model passed it, and ``years`` is a period's length.
    """

    kind: Literal["rate", "curve"]
    factors: pl.Expr
    checked: pl.Expr
    written: str
    years: float


@dataclass(frozen=True, slots=True, eq=False)
class _Shared:
    """The inputs one group of cohorts evaluated once, and what each slice still lays.

    ``names`` names each shared input's column by its place among the
    kernel's arguments; ``values`` is the one row holding them; ``stages``
    are the forces a slice lays for the inputs it still evaluates itself;
    ``cells`` counts the values ``values`` holds.
    """

    names: Mapping[int, str]
    values: pl.DataFrame
    stages: tuple[_Stage, ...]
    # The values the shared inputs hold for one row: a list's length, a
    # scalar's one.
    cells: int


@dataclass(frozen=True, slots=True, eq=False)
class _Fold:
    """The kernel's expression over the cohorts, and how to lay each slice out.

    ``refusals`` says what the fold refuses, from what it laid out.
    """

    name: str
    column: str
    struct: pl.Struct
    args: _Args
    keys: tuple[str, ...]
    # A sign beside each float key, by the hidden column it is staged in: the
    # cohorts are told apart and gathered on the keys and these together, and
    # the fold reads the keys alone.
    signs: tuple[tuple[str, str], ...]
    layouts: tuple[_Layout, ...]
    per_period_lists: int
    spec: FoldSpec
    discounting: _Discounting | None
    refusals: FoldRefusals
    # The keys only payment patterns read -- no rate, value at entry, discount,
    # seed or term -- by the patterns that read each: terms of the contract.
    paid_terms: Mapping[str, tuple[str, ...]]
    axes: tuple[str, ...] = ()

    @property
    def grouping(self) -> tuple[str, ...]:
        """Return what the cohorts are told apart on: keys, then signs."""
        return (*self.keys, *(name for name, _ in self.signs))

    def run(self, cohorts: pl.DataFrame) -> pl.DataFrame:
        """Fold ``cohorts`` a slice at a time, each slice laid out for one horizon.

        Each horizon lays its cells out once (``_laid_out``) and reads them for
        both the slice size and the index lists. Nothing is kept once the
        horizon is folded: a layout holds ``T(T+1)/2`` cells on the full grid.

        A policy the projection lays no boundary -- a count of 0, which
        ``projection.set`` stamps for one whose ``until`` is missing -- runs no
        period: its lives in every state are empty, as long as its ``month``,
        and the kernel is not called for it.

        Every other policy's per-period columns hold one value per boundary
        of its projection, or the slice is refused
        (``FoldRefusals.refuse_another_length``).
        A state first reachable only after a policy's last period has no rate
        read in its periods, so none is evaluated there (``_Args.kernel``).

        The kernel answers one struct per policy; each of its fields leaves
        here as a hidden column of its own (``fold_columns``), once a pattern
        that is not a finite number where a life is paid it has been refused
        (``FoldRefusals.refuse_a_pattern_not_finite``).

        Each cohort arrives beside the plan's height (``COHORT_COUNT``), the
        same on every row and absent from a plan with no rows; the fold says
        what it valued (``_say``) and folds without it.
        """
        started = time.perf_counter()
        height = int(cohorts.item(0, COHORT_COUNT)) if cohorts.height else 0
        cohorts = cohorts.drop(COHORT_COUNT)
        values = 0
        parts: list[pl.DataFrame] = []
        valued = cohorts
        if self.spec.start is not None:
            valued, elsewhere = self.refusals.own_start(
                cohorts, start_column(self.spec)
            )
            if elsewhere.height:
                # A policy starting in another listed state runs no period in
                # this fold: its answer is read from the fold of its own start.
                parts.append(self._no_periods(elsewhere))
            cohorts = cohorts.drop(COHORT_POLICIES)
            valued = valued.drop(COHORT_POLICIES)
        for (count,), group in valued.group_by(HORIZON_COLUMN, maintain_order=True):
            if count == 0:
                parts.append(self._no_periods(group))
                continue
            self.refusals.refuse_a_seed_out_of_range(
                group, None if count is None else int(count)
            )
            horizon = 0 if count is None else max(int(count) - 1, 0)
            reading = None if count is None else horizon
            if count is not None:
                self._refuse_a_discount_out_of_range(group, horizon)
            full = self._never_pooled(group, horizon)
            if count is not None:
                self.refusals.refuse_another_length(
                    group,
                    int(count),
                    self.args.kernel(reading, full=full, as_written=False),
                )
            cells = self._laid_out(horizon, full)
            columns = self._index_columns(horizon, cells)
            per_row = self._cells_per_row(horizon, cells)
            values += per_row * group.height
            parts.extend(self._fold_group(group, columns, reading, full, per_row))
        if parts:
            folded = pl.concat(parts)
            self.refusals.refuse_a_pattern_not_finite(folded)
            answered = unnested(
                folded,
                grouping=self.grouping,
                column=self.column,
                fields=[field.name for field in self.struct.fields],
                names=list(fold_columns(self.spec)),
            )
        else:
            answered = cohorts.select(*self.grouping).with_columns(
                pl.lit(None, dtype=dtype).alias(name)
                for name, dtype in fold_columns(self.spec).items()
            )
        self._say(
            height=height,
            cohorts=cohorts,
            values=values,
            seconds=time.perf_counter() - started,
        )
        return answered

    def cells(self, row: pl.DataFrame, beside: Sequence[str]) -> FoldCells:
        """Fold one policy's row as ``run`` folds its cohort, answering cell by cell.

        The same refusals in the same order, the same layout for its horizon,
        the same staged forces and the same inputs; only the plugin differs,
        answering the lives and values in each cell where ``run``'s answers
        their sums. Beside the answer it keeps what the kernel was sent: each
        edge's probabilities and each payment's pattern, on the cells or
        periods and on the seed lane, and the ``beside`` columns of ``row``.
        A pattern that is not finite is left to the answer's own fold, which
        refuses it.
        """
        count = row.item(0, HORIZON_COLUMN)
        parts = kernel_payments(self.spec)
        if count == 0:
            return FoldCells(
                spec=self.spec,
                parts=parts,
                horizon=None,
                clocks=tuple(cast("list[int]", self.args.kwargs["clock"])),
                first=tuple(
                    cast("list[int | None]", self.args.kwargs["first_periods"])
                ),
                seed=0,
                lists={},
                beside=row.select(beside),
            )
        self.refusals.refuse_a_seed_out_of_range(
            row, None if count is None else int(count)
        )
        horizon = 0 if count is None else max(int(count) - 1, 0)
        reading = None if count is None else horizon
        if count is not None:
            self._refuse_a_discount_out_of_range(row, horizon)
        full = self._never_pooled(row, horizon)
        if count is not None:
            self.refusals.refuse_another_length(
                row, int(count), self.args.kernel(reading, full=full, as_written=False)
            )
        sent = self.args.staged()
        edges, _, _ = sent._over(reading, full)  # noqa: SLF001 -- the kernel's own groups
        paid, _, _ = sent.paid.over(reading, full)
        kept = {
            **{f"edge_{e}": expr for e, expr in enumerate(edges)},
            **{f"edge_lane_{e}": expr for e, expr in enumerate(sent.lane)},
            **{f"pay_{p}": expr for p, expr in enumerate(paid)},
            **{f"pay_lane_{p}": expr for p, expr in enumerate(sent.paid.lane)},
            "seed": _months_seeded(self.spec),
        }
        folded = self._fold(
            row,
            self._index_columns(horizon, self._laid_out(horizon, full)),
            reading,
            full,
            keep=[
                *(expr.alias(f"{_KEPT}{name}") for name, expr in kept.items()),
                *(pl.col(name) for name in beside),
            ],
            cells=True,
        )
        answer = folded.get_column(self.column)
        lists = {
            name: _floats(folded.get_column(f"{_KEPT}{name}").item())
            for name in kept
            if name != "seed"
        }
        # Read out together, as ``run`` reads its answer: one field at a time
        # finds each by name among the struct's thousands, all of them.
        fields = answer.struct.unnest()
        lists |= {
            name: _floats(fields.get_column(name).item()) for name in fields.columns
        }
        seed = folded.get_column(f"{_KEPT}seed").item()
        return FoldCells(
            spec=self.spec,
            parts=parts,
            horizon=reading,
            clocks=tuple(cast("list[int]", self.args.kwargs_over(full)["clock"])),
            first=tuple(cast("list[int | None]", self.args.kwargs["first_periods"])),
            seed=0 if seed is None else int(seed),
            lists=lists,
            beside=folded.select(beside),
        )

    def _say(
        self, *, height: int, cohorts: pl.DataFrame, values: int, seconds: float
    ) -> None:
        """Log what the fold valued, and warn where its cohorts share little.

        One line each time the plan runs -- under a batch runner, once a batch
        -- in the model's words: the product, how many rows as how many
        cohorts, and the columns the cohorts differ on. A row is a policy, or a
        policy in one scenario on a scenario axis. Where the cohorts are more
        than a quarter of the rows and the fold evaluated at least
        ``_COHORT_WARNING_CELLS`` rate values, a warning names the column with
        the most values and what bounds it. A plan with no rows says nothing.
        """
        if height == 0:
            return
        k = cohorts.height
        on = _joined(
            [_keyed_as(self.spec, key) for key in _in_the_models_order(self.keys)]
        )
        whose = f"this batch of {_rows(height)}" if in_a_batch() else _rows(height)
        logger.info(
            "StateGraph '{}': valued {} as {} on {}; "
            "{} rate values folded in {:.2f} s.",
            self.name,
            whose,
            _cohorts(k),
            on,
            _many(values),
            seconds,
        )
        if k == 1 or 4 * k <= height or values < _COHORT_WARNING_CELLS:
            return
        widest = max(self.keys, key=lambda key: cohorts.get_column(key).n_unique())
        by_value = cohorts.select(self.keys).n_unique()
        signed = [
            _keyed_as(self.spec, key)
            for name, key in self.signs
            if cohorts.select(key, name).n_unique() > cohorts.get_column(key).n_unique()
        ]
        warn(
            self._share_little(
                height=height,
                k=k,
                by_value=by_value,
                signed=signed,
                on=on,
                widest=widest,
                distinct=cohorts.get_column(widest).n_unique(),
                values=values,
            ),
            PerformanceWarning,
        )

    def _share_little(  # noqa: PLR0913 -- each figure the warning states
        self,
        *,
        height: int,
        k: int,
        by_value: int,
        signed: list[str],
        on: str,
        widest: str,
        distinct: int,
        values: int,
    ) -> str:
        """Say that the cohorts share little, and which column keeps them apart.

        Where the values alone would have shared, the sign of a zero is what
        keeps the cohorts apart, and no column's count of values says so: the
        warning names the sign, and how to write each such column with one zero. A
        plain column gets the banding advice. A seed does not: ``time_in=`` and
        ``entry=`` are a claim's own state, and rounding one values another
        claim. Nor does a scenario axis, where rounding values another
        scenario, nor the term, which the projection lays. Nor does a column
        only payment patterns read: no rate reads it, so it is a term of the
        contract -- a benefit period, a deferment -- and rounding it would pay
        another benefit.
        """
        column = _keyed_as(self.spec, widest)
        most = f"Of these, {column} takes the most values ({distinct:,})"
        agree = ""
        if by_value == 1 or 4 * by_value <= height:
            most = (
                f"On their values alone they are {_cohorts(by_value)}: the sign "
                f"of a zero in {_joined(signed)} keeps the rest apart, which a "
                f"rate can read, 1/x being +inf at 0.0 and -inf at -0.0."
            )
            agree = ", down to the sign of a zero,"
            advice = (
                " If this basis never reads the sign, write each such column with "
                "one zero: when(x == 0.0).then(0.0).otherwise(x)."
            )
        elif widest == HORIZON_COLUMN:
            most += (
                ": policies whose terms differ fold apart, as the projection lays "
                "each its own run."
            )
            advice = ""
        elif widest in {seed.column for seed in _seeds_as_written(self.spec)}:
            most += "."
            advice = (
                f" {column} is each claim's own state at valuation: claims that "
                f"differ on it fold apart, and rounding it would value a "
                f"different claim."
            )
        elif widest in self.paid_terms:
            most += "."
            advice = (
                f" {column} is read only by {_joined(list(self.paid_terms[widest]))}, "
                f"so it is a term of the contract, not a rating factor of the "
                f"basis: banding or rounding it would value a different benefit. "
                f"Policies whose terms of the contract differ fold apart, and that "
                f"is the cost of the terms the book holds."
            )
        elif widest in self.axes:
            most += "."
            advice = (
                f" {column} differs by scenario, not by policy: rounding it would "
                f"value another scenario, and folding once a scenario is the cost "
                f"of a basis that moves with it."
            )
        else:
            most += "."
            advice = (
                f" A rating factor read as a few levels folds a few times. If "
                f"{column} is a rating factor written to more places than the "
                f"basis has levels, give the rate its levels: band or round the "
                f"column it reads. If {column} truly differs by policy, folding "
                f"per policy is the cost of that basis."
            )
        unpooled = [state for state, k_ in self.spec.clocks.items() if k_ is None]
        bound = (
            f" Where the basis makes the rates of '{unpooled[0]}' the same from "
            f"some number of periods K on, g.clock('{unpooled[0]}', "
            f"ultimate_after=K) bounds the cells each policy folds there."
            if unpooled
            else ""
        )
        return (
            f"StateGraph '{self.name}': {_rows(height)} made {_cohorts(k)} on "
            f"{on}, so the cohorts share little: {_many(values)} rate values. "
            f"{most} Policies that agree on every one of these columns{agree} "
            f"fold once between them.{advice}{bound}"
        )

    def _refuse_a_discount_out_of_range(self, rows: pl.DataFrame, periods: int) -> None:
        """Refuse a discount the fold cannot read, named as the model passed it.

        A rate must be there for every policy that runs a period, a policy
        with none reading no rate, and give a positive finite factor,
        ``(1 + i) ** -h``; otherwise the kernel would fold NaN or an infinite
        reserve back, and the fold's own refusal of that would blame a
        pattern. A Curve must give a positive finite factor
        over each of the ``periods`` the projection runs: one not defined that
        far does not, and boundaries read after the projection's columns moved
        lay another number of them, a policy with no period left among them.
        Checked here, where the values are first in hand, before the slice is
        folded.
        """
        discounting = self.discounting
        if discounting is None or (discounting.kind == "rate" and not periods):
            return
        held = rows.select(discounting.checked.alias("held")).get_column("held")
        if discounting.kind == "rate":
            refuse_a_rate_out_of_range(
                self.name, held, discounting.written, period_years=discounting.years
            )
        else:
            refuse_a_factor_out_of_range(
                self.name,
                held,
                discounting.written,
                period_years=discounting.years,
                periods=periods,
            )

    def _fold(  # noqa: PLR0913 -- the slice, its layout and call, and what it keeps
        self,
        rows: pl.DataFrame,
        columns: list[pl.Expr],
        reading: int | None,
        full: frozenset[int],
        *,
        keep: Sequence[pl.Expr] = (),
        cells: bool = False,
        shared: _Shared | None = None,
    ) -> pl.DataFrame:
        """Fold one slice; a refusal raised on it is said of what raised it.

        Nothing changes when the slice folds. Polars wraps a refusal in the
        expression it failed in, which names the fold's index lists, columns
        the model never wrote, and a plugin inside a rate -- a lookup, a
        clip -- names neither the rate nor the policies: the fold's refusals
        (``FoldRefusals.of_a_slice``) trace it before it is said. The index
        lists a slice is laid out with are the fold's own, which no model can
        refuse; if they are, the refusal is said of the product alone.

        The slice folds on the forces laid once (``_Args.folding``), which give
        it the same bits as the call as written (``_Args.kernel``). Whatever it
        refuses is traced on the call as written over the slice as it stood
        before any force was laid, so a refusal reads no column of the fold's
        and is said alike whichever force was evaluated first.

        ``keep`` are read off the slice beside the answer, and ``cells`` asks
        the fold to answer with its cells (``_Args.kernel``). ``shared`` holds
        the inputs its group evaluated once (``_shared``), laid beside every
        row as the same values the row would have evaluated.
        """
        try:
            laid = rows.with_columns(columns)
        except pl.exceptions.PolarsError as error:
            raise self.refusals.of_the_index_lists(error) from None
        try:
            stages = (
                self.args.stages_read(reading, full=full)
                if shared is None
                else shared.stages
            )
            forces = [force for stage in stages for force in stage.forces]
            staged = (
                laid.with_columns(forces).with_columns(s.total for s in stages)
                if stages
                else laid
            )
            if shared is not None:
                staged = staged.join(shared.values, how="cross")
            return staged.select(
                *self.grouping,
                *keep,
                self.args.folding(
                    reading,
                    full=full,
                    cells=cells,
                    shared=None if shared is None else shared.names,
                ),
            )
        except pl.exceptions.PolarsError as error:
            refusals = replace(
                self.refusals, inputs=partial(self.args.inputs, full=full)
            )
            kernel = self.args.kernel(reading, full=full)
            raise refusals.of_a_slice(laid, kernel, reading, error) from None

    def _fold_group(
        self,
        group: pl.DataFrame,
        columns: list[pl.Expr],
        reading: int | None,
        full: frozenset[int],
        per_row: int,
    ) -> list[pl.DataFrame]:
        """Fold one term's cohorts a slice at a time, sharing what none tells apart.

        A slice holds ``_CELLS_PER_SLICE`` cells, as it always has. Where the
        inputs shared (``_shared``) are at least half of a row's cells, each
        input a slice still evaluates costs it about the same whatever the
        slice's height, so a slice holds up to ``_SHARED_CELLS_PER_SLICE``
        cells, and no more than ``_CELLS_PER_SLICE`` of the cells it still
        evaluates.

        **A refusal is said as it was without sharing.** Larger slices would
        move which input and which cohort a refusal met first, so a group
        whose shared fold refuses is folded again as it was -- unshared, a
        slice of ``_CELLS_PER_SLICE`` at a time -- and that fold's refusal is
        the one raised: the same words, of the same cohort.
        """
        shared = self._shared(group, columns, reading, full)
        if shared is not None:
            unshared = max(1, per_row - shared.cells)
            rows = max(1, _CELLS_PER_SLICE // max(1, per_row))
            if 2 * shared.cells >= per_row:
                rows = max(
                    rows,
                    min(
                        _SHARED_CELLS_PER_SLICE // max(1, per_row),
                        _CELLS_PER_SLICE // unshared,
                    ),
                )
            try:
                return [
                    self._fold(
                        group.slice(start, rows), columns, reading, full, shared=shared
                    )
                    for start in range(0, group.height, rows)
                ]
            except pl.exceptions.PolarsError:
                pass
        rows = max(1, _CELLS_PER_SLICE // max(1, per_row))
        return [
            self._fold(group.slice(start, rows), columns, reading, full)
            for start in range(0, group.height, rows)
        ]

    def _shared(
        self,
        group: pl.DataFrame,
        columns: list[pl.Expr],
        reading: int | None,
        full: frozenset[int],
    ) -> _Shared | None:
        """Evaluate once each input no cohort of ``group`` holds a value of its own for.

        Every column of the frame an input reads is one of the cohorts' keys,
        so an input reading none that varies within the group -- a claim
        state's rates where the cohorts differ only in a healthy state's
        incidence, say -- is the same list for each cohort of the group: the
        same expression over the same values and the same cells. It is
        evaluated on the group's first cohort and laid beside every row.
        ``None`` where nothing is shared, a group holds one cohort, or the
        evaluation refuses: the group then folds as each slice did, so a
        refusal is traced and said exactly as before.
        """
        if group.height < _SHARED_AT_LEAST:
            return None
        try:
            varying = {
                key for key in self.grouping if group.get_column(key).n_unique() > 1
            }
        except pl.exceptions.PolarsError:
            return None
        # Two zeros compare equal, so a key holding both is told apart by its
        # sign alone: the key varies where its sign does, though an input
        # reads the key and never the sign.
        varying.update(key for name, key in self.signs if name in varying)
        standing = self.args.arguments(reading, full)
        staged = self.args.staged().arguments(reading, full)
        # The head -- the horizon, the seeds, the ones -- is a few values a
        # row, cheap to evaluate in every slice: what is worth sharing is the
        # rates and patterns after it.
        head = len(self.args.head)
        names = {
            at: f"{STATE_GRAPH_PREFIX}shared_{at}"
            for at, read in enumerate(standing)
            if at >= head and not varying.intersection(read.meta.root_names())
        }
        if not names:
            return None
        stages = self.args.stages_read(reading, full=full)
        try:
            first = group.head(1).with_columns(columns)
            if stages:
                first = first.with_columns(
                    force for stage in stages for force in stage.forces
                ).with_columns(stage.total for stage in stages)
            values = first.select(staged[at].alias(name) for at, name in names.items())
        except pl.exceptions.PolarsError:
            return None
        cells = sum(
            len(value) if isinstance(value, (list, pl.Series)) else 1
            for value in values.row(0)
        )
        # A force is laid again for each slice only where an input left to it
        # reads the force or its total.
        read = {
            root
            for at, expr in enumerate(staged)
            if at not in names
            for root in expr.meta.root_names()
        }
        kept = tuple(
            stage
            for stage in stages
            if stage.total.meta.output_name() in read
            or any(force.meta.output_name() in read for force in stage.forces)
        )
        return _Shared(names=names, values=values, stages=kept, cells=cells)

    def _no_periods(self, rows: pl.DataFrame) -> pl.DataFrame:
        """Answer cohorts that run no period: lists empty, every value at start 0.0.

        No period runs, so no life is counted, no payment is made and none is
        held: the lives and each payment's cash and reserve are empty lists,
        as long as the policy's ``month``, and its value at the start is 0.0,
        the value of no payments.
        """
        empty = pl.struct(
            (
                pl.lit([], dtype=field.dtype)
                if isinstance(field.dtype, pl.List)
                else pl.lit(0.0, dtype=field.dtype)
            ).alias(field.name)
            for field in self.struct.fields
        )
        return rows.select(*self.grouping).with_columns(empty.alias(self.column))

    def _never_pooled(self, group: pl.DataFrame, horizon: int) -> frozenset[int]:
        """Return the pooled states no life of ``group`` goes past the rung of.

        A count reaches ``horizon - 1`` at most over the group's periods, and a
        seeded life's ``horizon - 1`` plus its seed: a pool at or past that
        never binds, and the full grid holds the same lives in fewer cells.
        """
        seed = 0
        column = _seed_months(self.spec)
        if self.spec.time_in is not None and column in group.columns:
            most = group.get_column(column).max()
            seed = int(most) if isinstance(most, int) else 0
        index = {state: i for i, state in enumerate(self.spec.states)}
        return frozenset(
            index[state]
            for state, k in self.spec.clocks.items()
            if k is not None
            and k >= horizon - 1 + (seed if state == self.spec.given else 0)
        )

    def _laid_out(
        self, horizon: int, full: frozenset[int] = frozenset()
    ) -> tuple[CellIndex, ...]:
        """Return each layout's cells over ``horizon``, in the layouts' order.

        Two clocked states pooled alike and first reached in the same period
        ask for the same cells, so they share one laying out, unless a life
        goes past the rung of one and not of the other (``full``).
        """
        keyed = [(layout.alike(), layout.state in full) for layout in self.layouts]
        distinct = dict(zip(keyed, self.layouts, strict=True))
        laid = {
            key: layout.cells(horizon, full=key[1]) for key, layout in distinct.items()
        }
        return tuple(laid[key] for key in keyed)

    def _index_columns(self, horizon: int, cells: Sequence[CellIndex]) -> list[pl.Expr]:
        columns = [
            _listed(np.arange(horizon, dtype=np.int64), _PERIODS),
            _listed(np.ones(horizon), _ONES),
        ]
        for layout, laid in zip(self.layouts, cells, strict=True):
            columns.extend(layout.columns(laid))
        return columns

    def _cells_per_row(self, horizon: int, cells: Sequence[CellIndex]) -> int:
        on_cells = sum(
            layout.lists * len(laid)
            for layout, laid in zip(self.layouts, cells, strict=True)
        )
        return on_cells + self.per_period_lists * horizon


@dataclass(frozen=True, slots=True)
class _Laying:
    """What lowering one product's rates and patterns reads: frame and cells' view."""

    spec: FoldSpec
    on_frame: LoweringContext
    view: CellFrame
    schema: Mapping[str, pl.DataType]
    # Lower a tree as declared, not spread or cast: the value a staged force holds.
    as_declared: bool = False
    # Lower for a state no life reaches: what is lowered is never evaluated.
    never_run: bool = False
    # Each move's per-period probability as written, a force converted, in the
    # order of ``spec.edges``: what a payment to the lives that stay reads.
    rates: tuple[OpNode, ...] = ()
    # Where every force out of a state has been checked a number: by the state,
    # where it was read and whether any life reaches it. Shared by the copies
    # ``replace`` makes, so each is checked once wherever it is lowered.
    checked: set[tuple[str, object, bool]] = field(
        default_factory=set, compare=False, repr=False
    )

    def on_cells(self, edge: FoldEdge, rate: OpNode, layout: _Layout) -> pl.Expr:
        """Lower ``rate``, ``edge``'s as a probability, on its source's cells."""
        return self._cells(
            edge.src,
            rate,
            layout,
            line=line_of(edge),
            check=self._forces_checked(edge, ("cells", layout.column("ones"))),
        )

    def on_lane(self, edge: FoldEdge, rate: OpNode, *, capped: bool) -> pl.Expr:
        """Lower ``rate`` on the seed lane, a life ``time_in`` periods in ``edge.src``.

        ``capped`` reads the periods in the state as the fold does, capped at a
        pooled rung; uncapped, it reads them as the pooled check does.
        """
        return self._lane(
            edge.src,
            rate,
            capped=capped,
            line=line_of(edge),
            check=self._forces_checked(edge, ("lane", capped)),
        )

    def per_period(self, edge: FoldEdge, rate: OpNode, first: int) -> pl.Expr:
        """Lower a rate out of an unclocked state over the T periods the fold reads.

        A state first reachable at period ``first`` is read from ``first`` on:
        an earlier period holds the rate at ``first``, as a clocked state's cell
        no life reaches holds one a life does, and the fold never reads it. A
        rate every node of which acts on one value is evaluated at those periods
        alone, as a clocked state's rate is on its cells: a period no life is in
        the state -- the last boundary, a period before ``first`` -- is never
        evaluated, so a table that stops at the last age a life is exposed is
        not refused for an age nobody reaches. A rate that reads across periods
        (``previous_period`` is legal out of an unclocked state) is evaluated on
        the frame's whole run as written, and only then cut to those periods.

        A rate is a number: one that is text, a date or a duration is refused
        by its edge -- an intensity's with every force beside it, which its
        conversion reads -- before the cast below would read it as one.
        """
        forces = self._forces_checked(edge, ("periods", first))

        def check(on: Callable[[OpNode], LoweringContext]) -> None:
            self._a_number(edge, on(edge.rate))
            forces(on)

        return self._periods(rate, first, line=line_of(edge), check=check)

    def pattern_on_cells(
        self, part: KernelPayment, layout: _Layout, tree: OpNode | None
    ) -> pl.Expr:
        """Lower a pattern on the cells of the state it is paid in; 1.0 for none.

        ``tree`` is the payment's pattern less any stay it is paid on, which
        the fold reads off the moves (``_Staying``).
        """
        if tree is None:
            return pl.col(layout.column("ones"))
        line = pattern_line(part)
        return self._cells(
            part.state, tree, layout, line=line, check=_a_pattern_read(line, tree)
        )

    def pattern_on_lane(
        self, part: KernelPayment, tree: OpNode | None, *, capped: bool
    ) -> pl.Expr:
        """Lower a pattern on the seed lane of lives that start where it is paid."""
        if tree is None:
            return pl.col(_ONES)
        line = pattern_line(part)
        return self._lane(
            part.state,
            tree,
            capped=capped,
            line=line,
            check=_a_pattern_read(line, tree),
        )

    def pattern_per_period(
        self, part: KernelPayment, tree: OpNode | None, first: int
    ) -> pl.Expr:
        """Lower a pattern one value per period, read from period ``first`` on.

        A payment while in a state with no clock, or on a move, as a rate out of
        an unclocked state is read (``per_period``): a pattern that acts on one
        value only at the periods its lives are paid in. A pattern is a number,
        refused by its stream before a cast would read one that is not.
        """
        if tree is None:
            return pl.col(_ONES)
        line = pattern_line(part)
        return self._periods(tree, first, line=line, check=_a_pattern_read(line, tree))

    def exits_written(
        self, state: str, lower: Callable[..., pl.Expr]
    ) -> tuple[pl.Expr, ...]:
        """Return each move out of ``state`` as written, lowered by ``lower``.

        In the order of the product's moves: what a stay past a pooled rung
        reads where the fold lays no exit there, every rate there proved.
        """
        return tuple(
            lower(edge, rate)
            for edge, rate in zip(self.spec.edges, self.rates, strict=True)
            if edge.src == state
        )

    def _cells(
        self,
        state: str,
        tree: OpNode,
        layout: _Layout,
        *,
        line: str,
        check: _Check,
    ) -> pl.Expr:
        """Lower ``tree``, read in ``state``, on the cells ``layout`` lays.

        ``check`` is handed what a tree read in ``state`` is checked in on
        these cells, the columns that tree reads bound to them.
        """
        leaves: dict[TimeIn | AtEntry, Bound] = {
            TimeIn(state): Bound(
                pl.col(layout.column("months")).alias(_count_name(state)), "list"
            ),
        }
        entry = pl.col(layout.column("entry"))
        # Every value at entry the state holds is lowered for each tree read in
        # it, read or not, so a refusal in one is said of it, not of the tree.
        for name, (owner, value) in self.spec.entries.items():
            if owner == state:
                leaves[AtEntry(name)] = self._at_entry(value, name, entry)
        period = pl.col(layout.column("period"))
        with said_of(line):
            binding = cell_binding(
                tree, schema=self.schema, period=period, leaves=leaves
            )
            check(
                lambda read: self._on(
                    binding
                    if read is tree
                    else cell_binding(
                        read, schema=self.schema, period=period, leaves=leaves
                    )
                )
            )
            return self._lowered(tree, binding, layout.column("ones"), line)

    def _lane(
        self,
        state: str,
        tree: OpNode,
        *,
        capped: bool,
        line: str,
        check: _Check,
    ) -> pl.Expr:
        """Lower ``tree`` on the lane of lives ``time_in`` periods in ``state``."""
        with said_of(line):
            months = pl.col(_PERIODS) + _months_seeded(self.spec)
            k = self.spec.clocks.get(state)
            if capped and k is not None:
                months = months.list.eval(pl.element().clip(upper_bound=k))
            leaves: dict[TimeIn | AtEntry, Bound] = {
                TimeIn(state): Bound(months.alias(_count_name(state)), "list"),
            }
            for i, name in enumerate(self.spec.seed_entries):
                leaves[AtEntry(name)] = Bound(
                    pl.col(_seed_entry(self.spec, i)).alias(_seed_name(name)), "scalar"
                )
            binding = cell_binding(
                tree, schema=self.schema, period=pl.col(_PERIODS), leaves=leaves
            )
            check(
                lambda read: self._on(
                    binding
                    if read is tree
                    else cell_binding(
                        read, schema=self.schema, period=pl.col(_PERIODS), leaves=leaves
                    )
                )
            )
            return self._lowered(tree, binding, _ONES, line)

    def _periods(
        self,
        tree: OpNode,
        first: int,
        *,
        line: str,
        check: _Check,
    ) -> pl.Expr:
        """Lower ``tree`` one value per period over T, read from ``first`` on."""
        periods = pl.col(_PERIODS)
        if first > 0:
            periods = periods.list.eval(pl.element().clip(lower_bound=first))
        on_frame = replace(self.on_frame, never_run=self.never_run)
        with said_of(line):
            check(lambda _read: on_frame)
            if _acts_on_one_value(tree):
                binding = cell_binding(
                    tree, schema=self.schema, period=periods, leaves={}
                )
                return self._lowered(tree, binding, _ONES, line)
            expr = lower_mask(tree, on_frame)
        if self.on_frame.shape_of_expr(expr) == "list":
            return expr.list.gather(periods).cast(pl.List(pl.Float64))
        return (pl.col(_ONES) * expr.cast(pl.Float64)).cast(pl.List(pl.Float64))

    def _lowered(
        self, tree: OpNode, binding: CellBinding, ones: str, line: str
    ) -> pl.Expr:
        """Lower ``tree`` over ``binding``: spread by ``ones``, or ``as_declared``."""
        if self.as_declared:
            return lower_as_declared(tree, on=self._on(binding), line=line)
        return lower_on_cells(tree, on=self._on(binding), ones=pl.col(ones), line=line)

    def _on(self, binding: CellBinding) -> LoweringContext:
        """Return the context a tree is checked in on ``binding``'s cells."""
        return LoweringContext(frame=self.view, cells=binding, never_run=self.never_run)

    def _forces_checked(self, edge: FoldEdge, where: object) -> _Check:
        """Return the check that every force out of ``edge``'s state is a number.

        Each force is typed where the state's exits are read, ``where``, with
        the columns their total reads bound -- those the conversion of any of
        them reads (``_as_probabilities``) -- whichever exit is lowered first.
        The answer is the same for each exit of the state read there, so it is
        run once: a state of k exits would otherwise type each force k times.
        A move that is not an intensity converts nothing, and checks nothing.
        """
        if edge.kind != "intensity":
            return _no_check
        key = (edge.src, where, self.never_run)

        def check(on: Callable[[OpNode], LoweringContext]) -> None:
            if key in self.checked:
                return
            self._converted_from_a_number(edge, on(_total_of(self.spec, edge.src)))
            self.checked.add(key)

        return check

    def _converted_from_a_number(self, edge: FoldEdge, ctx: LoweringContext) -> None:
        """Refuse an intensity unless every force out of its state is a number.

        ``lower_on_cells`` refuses a probability that is not a number, by the
        edge. An intensity reaches it converted, inside arithmetic and a
        comparison the model never wrote, and the conversion reads every force
        out of the state (``_as_probabilities``). Arithmetic over a value that
        is not a number is refused where it is written, which here is a sum of
        forces the model never wrote; so each force out of the state is checked
        first, as declared, and refused by its own edge, whichever exit the
        fold lowers first.
        """
        if edge.kind != "intensity":
            return
        for force in self.spec.edges:
            if force.src == edge.src and force.kind == "intensity":
                self._a_number(force, ctx)

    @staticmethod
    def _a_number(edge: FoldEdge, ctx: LoweringContext) -> None:
        """Refuse ``edge``'s rate, as declared, unless ``ctx`` types it a number.

        A refusal of a kind raised inside it names ``edge``, the force it is
        written in, even when a sibling's conversion asked. A rate that is a
        duration, a date or a time is given the move a rate has
        (``refuse_unless_a_rate``): the count keys the rate, never is it.
        """
        _a_number_read(ctx, line=line_of(edge), tree=edge.rate)

    def _at_entry(self, tree: OpNode, name: str, entry: pl.Expr) -> Bound:
        """Return a value at entry as the cells read it, at their entry periods.

        Its name is the model's for it, so a lookup that misses on it says so,
        and so does a refusal of a kind raised while it is lowered.
        """
        with said_of(_entry_name(name)):
            expr = lower_polars(tree, self.on_frame)
        if self.on_frame.shape_of_expr(expr) == "list":
            return Bound(expr.list.gather(entry).alias(_entry_name(name)), "list")
        return Bound(expr.alias(_entry_name(name)), "scalar")


def _build(  # noqa: PLR0915 -- each group of each exit, as written or standing in
    spec: FoldSpec, *, on_frame: LoweringContext, schema: pl.Schema
) -> _Fold:
    """Lower every rate and pattern and assemble the kernel's call on the cohorts."""
    index = {state: i for i, state in enumerate(spec.states)}
    seeded = spec.given in spec.clocks
    first = _first_periods(spec)
    parts = kernel_payments(spec)
    rates = _as_probabilities(spec)
    discounting = _discounting(spec, on_frame)
    out = {
        state: sum(edge.src == state for edge in spec.edges) for state in spec.states
    }
    checked = _states_to_check(spec, rates, parts)
    grids = {
        state: _Layout(
            index[state],
            spec.clocks[state],
            first[state],
            out[state] + _paid_in(parts, state),
            past_the_rung=False,
        )
        for state in spec.states
        if state in spec.clocks and out[state]
    }
    pasts = {
        state: _Layout(
            index[state],
            spec.clocks[state],
            first[state],
            out[state] + _paid_in(parts, state),
            past_the_rung=True,
        )
        for state in spec.states
        if state in checked
    }
    index_schema: dict[str, pl.DataType] = {
        _PERIODS: pl.List(pl.Int64),
        _ONES: pl.List(pl.Float64),
    }
    for layout in (*grids.values(), *pasts.values()):
        index_schema |= layout.schema()
    view_schema = {**dict(schema), **index_schema}
    laying = _Laying(
        spec=spec,
        on_frame=on_frame,
        view=CellFrame.of(view_schema),
        schema=view_schema,
        rates=rates,
    )
    unread = replace(laying, never_run=True)
    no_check = pl.lit([], dtype=pl.List(pl.Float64))
    stager = _Stager(
        spec=spec, rates=rates, laying=laying, grids=grids, pasts=pasts, first=first
    )
    deferred: dict[tuple[Group, int], Callable[[], pl.Expr]] = {}

    def as_written(
        group: Group, e: int, edge: FoldEdge, lower: Callable[[], pl.Expr]
    ) -> pl.Expr:
        # An exit its state's stage reads from the forces laid once is never
        # folded as written: its conversion, which reads every force out of
        # the state, is lowered only when a refusal is traced on it. Until
        # then it stands in as the forces it reads, in the order it reads
        # them, which is all the keys and the checks of a column's length read.
        # No life reaches the state: the exit is sent NaN and its tree as
        # written is lowered only for what it refuses, which its forces typed
        # as doubles already have.
        if (
            edge.kind == "intensity"
            and first[edge.src] is None
            and stager.unread(edge.src, group) is not None
        ):
            return no_check
        stage = stager.stage(edge.src, group) if edge.kind == "intensity" else None
        if stage is None or e not in stage.exits:
            return lower()
        deferred[group, e] = lower
        return pl.struct(*stage.forces)

    grid: list[pl.Expr] = []
    lane: list[pl.Expr] = []
    past: list[pl.Expr] = []
    past_lane: list[pl.Expr] = []
    unread_grid: list[pl.Expr] = []
    unread_past: list[pl.Expr] = []
    for e, (edge, rate) in enumerate(zip(spec.edges, rates, strict=True)):
        on_lane = seeded and edge.src == spec.given
        reached = first[edge.src]
        # Every rate is lowered, so one that is not a number is refused by its
        # edge whatever the valuation; one no life reaches is never evaluated.
        lay = laying if reached is not None else unread
        if edge.src in grids:
            lowered = as_written(
                "grid", e, edge, partial(lay.on_cells, edge, rate, grids[edge.src])
            )
            unread_grid.append(grids[edge.src].unread())
        else:
            lowered = as_written(
                "grid", e, edge, partial(lay.per_period, edge, rate, reached or 0)
            )
            unread_grid.append(_unread(_ONES))
        grid.append(unread_grid[-1] if reached is None else lowered)
        lane.append(
            as_written(
                "lane", e, edge, partial(laying.on_lane, edge, rate, capped=True)
            )
            if on_lane
            else no_check
        )
        unproved = _pool_unproved(spec, edge.src, rate)
        if unproved:
            lowered = as_written(
                "past", e, edge, partial(lay.on_cells, edge, rate, pasts[edge.src])
            )
            unread_past.append(pasts[edge.src].unread())
            past.append(unread_past[-1] if reached is None else lowered)
        else:
            unread_past.append(no_check)
            past.append(no_check)
        past_lane.append(
            as_written(
                "past_lane", e, edge, partial(laying.on_lane, edge, rate, capped=False)
            )
            if on_lane and unproved
            else no_check
        )
    paid = _payment_inputs(
        spec, parts, grids=grids, pasts=pasts, laying=laying, first=first, rates=rates
    )
    args = _Args(
        head=(
            pl.col(HORIZON_COLUMN) - 1,
            _months_seeded(spec),
            pl.col(_ONES) if discounting is None else discounting.factors,
        ),
        grid=tuple(grid),
        lane=tuple(lane),
        past=tuple(past),
        past_lane=tuple(past_lane),
        unread_grid=tuple(unread_grid),
        unread_past=tuple(unread_past),
        first=tuple(first[edge.src] for edge in spec.edges),
        paid=paid,
        kwargs=kernel_kwargs(spec),
        edges=spec.edges,
        sources=tuple(index[edge.src] for edge in spec.edges),
        column=spec.column,
        stages=stager.laid_out(),
        deferred=deferred,
    )
    # A pattern paid on the lives that stay stands in, as an exit does, as the
    # columns it reads, until a form of the exits is chosen to compose it from.
    args = replace(args, paid=args.paid.composed(args._groups(), standing=True))  # noqa: SLF001
    by_position, by_patterns, on_cells = _per_period_columns(
        spec, rates, parts, grids=grids, on_frame=on_frame, schema=dict(schema)
    )
    per_period = by_position | set(by_patterns)
    keys = tuple(
        dict.fromkeys(
            name
            for name in args.kernel(as_written=False).meta.root_names()
            if name not in index_schema
        )
    )
    if spec.start is not None:
        # Each policy's start tells the cohorts this fold values from the rest.
        keys = (*keys, start_column(spec))
    signs = tuple(
        (f"{STATE_GRAPH_PREFIX}sign_{i}", key)
        for i, key in enumerate(keys)
        if _holds_floats(schema[key])
    )
    return _Fold(
        name=spec.name,
        column=spec.column,
        struct=struct_dtype(spec),
        args=args,
        keys=keys,
        signs=signs,
        layouts=(*grids.values(), *pasts.values()),
        per_period_lists=2 * (len(spec.edges) + len(parts)) + 1,
        spec=spec,
        discounting=discounting,
        paid_terms=_paid_terms(args, keys),
        refusals=FoldRefusals(
            spec=spec,
            keys=keys,
            per_period_keys=frozenset(key for key in keys if key in per_period),
            read_by_patterns_alone=by_patterns,
            inputs=args.inputs,
            grid_months={
                state: layout.column("months") for state, layout in grids.items()
            },
            lane_months=pl.col(_PERIODS) + _months_seeded(spec),
            seeds=_seeds_as_written(spec),
            read_on_cells=frozenset(key for key in keys if key in on_cells),
            start_written=(
                None
                if spec.start is None
                else seed_as_passed("given=", spec.start.column)
            ),
        ),
    )


def _paid_terms(args: _Args, keys: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    """Return the keys only payment patterns read, by the patterns that read each.

    A key a rate, a value at entry, the discount, a seed or the term reads is
    the basis's; one that only patterns read is a term of the contract.
    """
    by_basis: set[str] = set()
    for expr in args.head:
        by_basis.update(expr.meta.root_names())
    by_pattern: dict[str, list[str]] = {}
    for source, _group, expr in args.inputs(None, as_written=False):
        roots = expr.meta.root_names()
        if not isinstance(source, KernelPayment):
            by_basis.update(roots)
            continue
        for root in roots:
            readers = by_pattern.setdefault(root, [])
            if pattern_line(source) not in readers:
                readers.append(pattern_line(source))
    return {
        key: tuple(by_pattern[key])
        for key in keys
        if key in by_pattern and key not in by_basis
    }


_GROUPS: Final[tuple[Group, ...]] = ("grid", "past", "lane", "past_lane")


@dataclass(slots=True, eq=False)
class _Stager:
    """Each state's forces, laid once wherever its exits read them.

    Group by group, as ``_build`` reads each exit, so a force is evaluated at
    the cells its exits evaluate it at and at no others. A stage is laid the
    first time ``_build`` reads an exit of its state in its group, where the
    exit as written would have been lowered, so whatever lowering a force
    refuses is refused at the same point. ``rates`` are the exits as written.
    A state keeps its exits as written, whatever they cost, where a column
    could not hold the same value (``_stage``), and over periods where one of
    them reads across periods: such a tree is evaluated on the frame's whole
    run, a force beside the one that reads across included, where a table
    that stops at the last age a life is exposed is refused.
    """

    spec: FoldSpec
    rates: Sequence[OpNode]
    laying: _Laying
    grids: Mapping[str, _Layout]
    pasts: Mapping[str, _Layout]
    first: Mapping[str, int | None]
    laid: dict[tuple[str, Group], _Stage | None] = field(default_factory=dict)
    typed: dict[tuple[str, Group], tuple[pl.Expr, ...] | None] = field(
        default_factory=dict
    )

    def stage(self, state: str, group: Group) -> _Stage | None:
        """Return ``state``'s stage in ``group``, laid the first time it is asked."""
        key = (state, group)
        if key not in self.laid:
            self.laid[key] = self._lay(state, group)
        return self.laid[key]

    def unread(self, state: str, group: Group) -> tuple[pl.Expr, ...] | None:
        """Return the forces out of ``state``, no life reaches, typed in ``group``.

        No life reaches the state, so its exits are never evaluated and no stage
        lays them; each is lowered only to refuse a force that is not a number,
        whatever the valuation. Each force is lowered as declared where its
        exits are read, and checked as they are. Where every force is a double,
        the conversion of any of them is arithmetic over doubles and refuses
        nothing more, so the exits are not lowered as written until a refusal
        is traced; ``None`` where one is not, and the exits are lowered as
        written now.
        """
        key = (state, group)
        if key not in self.typed:
            self.typed[key] = self._typed(state, group)
        return self.typed[key]

    def _typed(self, state: str, group: Group) -> tuple[pl.Expr, ...] | None:
        moves = [
            (e, edge, rate)
            for e, (edge, rate) in enumerate(
                zip(self.spec.edges, self.rates, strict=True)
            )
            if edge.src == state and edge.kind == "intensity"
        ]
        if not moves or self.first[state] is not None:
            return None
        declared = replace(self.laying, as_declared=True, never_run=True)
        lowered: Callable[[FoldEdge], pl.Expr]
        if group == "grid" and state in self.grids:
            lowered = partial(_on_cells, declared, self.grids[state])
        elif group == "grid" and all(_acts_on_one_value(rate) for _, _, rate in moves):
            lowered = partial(_per_period, declared, 0)
        elif group == "past" and all(
            _pool_unproved(self.spec, state, rate) for _, _, rate in moves
        ):
            lowered = partial(_on_cells, declared, self.pasts[state])
        else:
            return None
        forces = tuple(lowered(edge) for _, edge, _ in moves)
        typed = LoweringContext(frame=self.laying.view)
        if not all(
            (dtype := typed.dtype_of_expr(force)) is not None and _is_a_double(dtype)
            for force in forces
        ):
            return None
        return forces

    def laid_out(self) -> tuple[_Stage, ...]:
        """Return every stage, by state, each state's in the kernel's group order."""
        stages = (
            self.stage(state, group) for state in self.spec.states for group in _GROUPS
        )
        return tuple(stage for stage in stages if stage is not None)

    def _lay(self, state: str, group: Group) -> _Stage | None:
        spec = self.spec
        moves = [
            (e, edge, rate)
            for e, (edge, rate) in enumerate(zip(spec.edges, self.rates, strict=True))
            if edge.src == state and edge.kind == "intensity"
        ]
        if not moves:
            return None
        reached = self.first[state]
        unproved = all(_pool_unproved(spec, state, rate) for _, _, rate in moves)
        declared = replace(self.laying, as_declared=True)
        seeded = spec.given in spec.clocks and state == spec.given
        lowered: Callable[[FoldEdge], pl.Expr]
        if group == "grid" and reached is not None and state in self.grids:
            layout = self.grids[state]
            lowered, ones = partial(_on_cells, declared, layout), layout.column("ones")
        elif (
            group == "grid"
            and reached is not None
            and all(_acts_on_one_value(rate) for _, _, rate in moves)
        ):
            lowered, ones = partial(_per_period, declared, reached), _ONES
        elif group == "past" and reached is not None and unproved:
            layout = self.pasts[state]
            lowered, ones = partial(_on_cells, declared, layout), layout.column("ones")
        elif group == "lane" and seeded:
            lowered, ones = partial(_on_lane, declared, capped=True), _ONES
        elif group == "past_lane" and seeded and unproved:
            lowered, ones = partial(_on_lane, declared, capped=False), _ONES
        else:
            return None
        return _stage(
            group,
            spec.states.index(state),
            reached if group in {"grid", "past"} else None,
            [(e, edge, lowered(edge)) for e, edge, _ in moves],
            ones=ones,
            laying=self.laying,
        )


def _exit_on_cells(
    laying: _Laying, layout: _Layout, edge: FoldEdge, rate: OpNode
) -> pl.Expr:
    return laying.on_cells(edge, rate, layout)


def _exit_on_lane(
    laying: _Laying, edge: FoldEdge, rate: OpNode, *, capped: bool
) -> pl.Expr:
    return laying.on_lane(edge, rate, capped=capped)


def _on_cells(laying: _Laying, layout: _Layout, edge: FoldEdge) -> pl.Expr:
    return laying.on_cells(edge, edge.rate, layout)


def _per_period(laying: _Laying, first: int, edge: FoldEdge) -> pl.Expr:
    return laying.per_period(edge, edge.rate, first)


def _on_lane(laying: _Laying, edge: FoldEdge, *, capped: bool) -> pl.Expr:
    return laying.on_lane(edge, edge.rate, capped=capped)


def _stage(  # noqa: PLR0913 -- where the forces are read, them, and what lowers the rest
    group: Group,
    source: int,
    first: int | None,
    forces: Sequence[tuple[int, FoldEdge, pl.Expr]],
    *,
    ones: str,
    laying: _Laying,
) -> _Stage | None:
    """Return one state's forces laid in columns, and its exits read from them.

    Each column holds the force as declared, in its own shape, so a force of
    one value per policy stays one and reads as it did inside the tree. The
    conversion is the tree ``_as_probabilities`` writes, over the columns, and
    the total adds them in the same order: the same operations on the same
    values. ``None`` where a force is not a double: Polars keeps a narrower
    type through arithmetic, so such a tree is not the same over a double
    column, and it stays as written.
    """
    years = laying.spec.period_years
    typed = LoweringContext(frame=laying.view)
    columns = {f"{STATE_GRAPH_PREFIX}force_{group}_{e}": expr for e, _, expr in forces}
    held = {
        name: dtype
        for name, expr in columns.items()
        if (dtype := typed.dtype_of_expr(expr)) is not None and _is_a_double(dtype)
    }
    if years is None or len(held) < len(columns):
        return None
    total = f"{STATE_GRAPH_PREFIX}total_{group}_{source}"
    bound = {name: _bound_as(name, dtype) for name, dtype in held.items()}
    across: pl.DataType = _CELLS if _CELLS in held.values() else pl.Float64()
    # The total and the exits read the forces' columns and the total alone, so
    # they are typed against those: a view over the frame's whole schema costs
    # an empty column for each of its columns, every one of them unread here.
    frame = CellFrame.of({**held, total: across})
    operands: list[OpNode] = [Col(name) for name in columns]
    laid_total = lower_as_declared(
        functools.reduce(lambda left, right: BinOp("add", left, right), operands),
        on=LoweringContext(frame=frame, cells=CellBinding(columns=bound, leaves={})),
        line=line_of(forces[0][1]),
    )
    binding = CellBinding(columns={**bound, total: _bound_as(total, across)}, leaves={})
    return _Stage(
        group=group,
        source=source,
        first=first,
        forces=tuple(expr.alias(name) for name, expr in columns.items()),
        total=laid_total.alias(total),
        exits={
            e: lower_on_cells(
                _converted(years, Col(total), Col(name)),
                on=LoweringContext(frame=frame, cells=binding),
                ones=pl.col(ones),
                line=line_of(edge),
            )
            for (e, edge, _), name in zip(forces, columns, strict=True)
        },
    )


def _is_a_double(dtype: pl.DataType) -> bool:
    """Say whether a value is a double, one per policy or one per cell."""
    return dtype in {pl.Float64, _CELLS}


def _bound_as(name: str, dtype: pl.DataType) -> Bound:
    """Bind a column the slice lays, in the shape ``dtype`` says it holds."""
    return Bound(pl.col(name), "list" if dtype == _CELLS else "scalar")


def _in_the_fingerprints_order(edges: Sequence[FoldEdge]) -> tuple[FoldEdge, ...]:
    """Return ``edges`` by ``(from, to)``, the order the fingerprint writes moves in."""
    return tuple(sorted(edges, key=lambda edge: (edge.src, edge.dst)))


def _paid_in(parts: Sequence[KernelPayment], state: str) -> int:
    """Return how many of ``parts`` are paid while in ``state``: lists on its cells."""
    return sum(part.move is None and part.state == state for part in parts)


def _payment_inputs(  # noqa: PLR0913 -- the layouts and the laying the edges' inputs read too
    spec: FoldSpec,
    parts: Sequence[KernelPayment],
    *,
    grids: Mapping[str, _Layout],
    pasts: Mapping[str, _Layout],
    laying: _Laying,
    first: Mapping[str, int | None],
    rates: Sequence[OpNode],
) -> _PaymentInputs:
    """Return each payment's inputs to the kernel, its pattern lowered where it is read.

    A payment while in a clocked state is read on the state's cells, on the
    seed lane of lives that start there, and past a pooled rung where the
    tree cannot prove it the same there. One while in a state with no clock,
    and one on a move, is one value per period: a move from the first period a
    life can make it, which is period 0 out of the state seeded lives start
    in, whose lane is there from the start. Every pattern is lowered, so one
    that is not a number is refused by its stream whatever the valuation; one
    no life reads is sent NaN and never evaluated. A payment with no pattern
    is sent 1.0.
    """
    index = {state: i for i, state in enumerate(spec.states)}
    seeded = spec.given in spec.clocks
    no_check = pl.lit([], dtype=pl.List(pl.Float64))
    grid: list[pl.Expr] = []
    lane: list[pl.Expr] = []
    past: list[pl.Expr] = []
    past_lane: list[pl.Expr] = []
    unread_grid: list[pl.Expr] = []
    unread_past: list[pl.Expr] = []
    firsts: list[int | None] = []
    stays: dict[tuple[Group, int], _Staying] = {}
    for p, part in enumerate(parts):
        while_in = part.move is None
        from_the_lane = seeded and part.state == spec.given
        on_lane = while_in and from_the_lane
        reached = 0 if not while_in and from_the_lane else first[part.state]
        lay = laying if reached is not None else replace(laying, never_run=True)
        stay, rest = staying(part.payment.pattern)
        exits = tuple(e for e, edge in enumerate(spec.edges) if edge.src == part.state)
        if while_in and part.state in grids:
            lowered = lay.pattern_on_cells(part, grids[part.state], rest)
            ones = pl.col(grids[part.state].column("ones"))
            unread_grid.append(grids[part.state].unread())
        else:
            lowered = lay.pattern_per_period(part, rest, reached or 0)
            ones = pl.col(_ONES)
            unread_grid.append(_unread(_ONES))
        grid.append(unread_grid[-1] if reached is None else lowered)
        if stay is not None and reached is not None:
            stays["grid", p] = _Staying(lowered, ones, exits)
        lane.append(
            laying.pattern_on_lane(part, rest, capped=True) if on_lane else no_check
        )
        if stay is not None and on_lane:
            stays["lane", p] = _Staying(lane[-1], pl.col(_ONES), exits)
        pattern = part.payment.pattern
        unproved = (
            while_in
            and pattern is not None
            and _pool_unproved(spec, part.state, pattern)
        )
        # Past the rung the fold lays the exits out of the state only where
        # one of their rates is not proved there; a stay read there otherwise
        # lowers them itself.
        laid_past = stay is not None and all(
            _pool_unproved(spec, part.state, rates[e]) for e in exits
        )
        if unproved:
            checked = lay.pattern_on_cells(part, pasts[part.state], rest)
            unread_past.append(pasts[part.state].unread())
            past.append(unread_past[-1] if reached is None else checked)
            if stay is not None and reached is not None:
                stays["past", p] = _Staying(
                    checked,
                    pl.col(pasts[part.state].column("ones")),
                    exits,
                    None
                    if laid_past
                    else lay.exits_written(
                        part.state, partial(_exit_on_cells, lay, pasts[part.state])
                    ),
                )
        else:
            unread_past.append(no_check)
            past.append(no_check)
        past_lane.append(
            laying.pattern_on_lane(part, rest, capped=False)
            if on_lane and unproved
            else no_check
        )
        if stay is not None and on_lane and unproved:
            stays["past_lane", p] = _Staying(
                past_lane[-1],
                pl.col(_ONES),
                exits,
                None
                if laid_past
                else laying.exits_written(
                    part.state, partial(_exit_on_lane, laying, capped=False)
                ),
            )
        firsts.append(reached)
    return _PaymentInputs(
        parts=tuple(parts),
        grid=tuple(grid),
        lane=tuple(lane),
        past=tuple(past),
        past_lane=tuple(past_lane),
        unread_grid=tuple(unread_grid),
        unread_past=tuple(unread_past),
        first=tuple(firsts),
        sources=tuple(index[part.state] for part in parts),
        stays=stays,
    )


def _sent(
    inputs: Sequence[pl.Expr],
    unread: Sequence[pl.Expr],
    firsts: Sequence[int | None],
    horizon: int | None,
) -> tuple[pl.Expr, ...]:
    """Return ``inputs`` over ``horizon``: NaN for each first read at or after it."""
    return tuple(
        gone if horizon is not None and first is not None and first >= horizon else read
        for read, gone, first in zip(inputs, unread, firsts, strict=True)
    )


def _groups_over(
    inputs: _Args | _PaymentInputs, horizon: int | None, full: frozenset[int]
) -> tuple[tuple[pl.Expr, ...], tuple[pl.Expr, ...], tuple[pl.Expr, ...]]:
    """Return ``inputs``' grid, past and past-lane groups over ``horizon``.

    Each in the kernel's order: an input first read at or after ``horizon`` is
    sent NaN, and one read in a state of ``full`` is checked nowhere past the
    rung, sent the empty list a state that does not pool is sent.
    """
    none = pl.lit([], dtype=pl.List(pl.Float64))
    past = _sent(inputs.past, inputs.unread_past, inputs.first, horizon)
    return (
        _sent(inputs.grid, inputs.unread_grid, inputs.first, horizon),
        tuple(
            none if s in full else p for s, p in zip(inputs.sources, past, strict=True)
        ),
        tuple(
            none if s in full else p
            for s, p in zip(inputs.sources, inputs.past_lane, strict=True)
        ),
    )


def start_column(spec: FoldSpec) -> str:
    """Name the hidden column holding each policy's start, as text, in ``spec``."""
    return f"{spec.column}_start"


def _seeds(spec: FoldSpec, on_frame: LoweringContext) -> dict[str, pl.Expr]:
    """Return the seed columns: the periods in the state, then each value at entry.

    Each is staged when given: a life seeded with values at entry and no periods
    in the state starts 0 periods in, with those values.
    """
    seeds: dict[str, pl.Expr] = {}
    if spec.time_in is not None:
        seeds[_seed_months(spec)] = lower_polars(spec.time_in, on_frame)
    for i, tree in enumerate(spec.seed_entries.values()):
        seeds[_seed_entry(spec, i)] = lower_polars(tree, on_frame)
    return seeds


def _discounting(spec: FoldSpec, on_frame: LoweringContext) -> _Discounting | None:
    """Return what the fold discounts on, or ``None`` to fold every period back at 1.

    Raises:
        RuntimeError: If ``spec`` is discounted with no period length; the
            valuation refuses that before the fold is laid out.

    """
    discount = spec.discount
    if discount is None:
        return None
    years = spec.period_years
    if years is None:
        msg = (
            f"internal invariant violation: StateGraph '{spec.name}' is discounted, "
            f"but its fold was given no period length to discount on. The valuation "
            f"states one whenever it is discounted."
        )
        raise RuntimeError(msg)
    factors = discount_factors(discount, years=years, on_frame=on_frame)
    if discount.kind == "rate":
        rate = lower_polars(discount.tree, on_frame).cast(pl.Float64)
        written = seed_as_passed("discount=", discount.tree)
        return _Discounting("rate", factors, rate, written, years)
    return _Discounting(
        "curve",
        factors,
        factors,
        "discount= (a Curve, read at the projection's boundaries)",
        years,
    )


def _as_probabilities(spec: FoldSpec) -> tuple[OpNode, ...]:
    """Return each edge's per-period probability as a tree, an intensity converted.

    Exits from one state share its lives. With ``H`` the total annual force out
    of a state and ``h`` the period in years, a life leaves within a period with
    probability ``1 - exp(-h H)``, shared among the exits in proportion: an exit
    at force ``λ`` takes ``(1 - exp(-h H)) λ / H``, and none when ``H`` is 0
    (section 17).

    Where ``H`` is 0 the exit is sent its own force, which is then 0 for every
    force a model can hold. A force is never negative, and one that is -- even
    cancelled by a sibling to a total of exactly 0 -- reaches the kernel as it
    stands, which refuses it by its edge as it refuses any probability outside
    ``[0, 1]``, rather than being read as no one moving.

    Raises:
        RuntimeError: If an edge is an intensity and ``spec`` states no period
            length -- the valuation sets one whenever it declares an intensity.

    """
    totals: dict[str, OpNode] = {}
    for edge in spec.edges:
        if edge.kind == "intensity":
            total = totals.get(edge.src)
            totals[edge.src] = (
                edge.rate if total is None else BinOp("add", total, edge.rate)
            )
    years = spec.period_years
    if totals and years is None:
        msg = (
            f"internal invariant violation: StateGraph '{spec.name}' declares an "
            f"intensity, but its fold was given no period length to convert it on. "
            f"The valuation states one whenever an edge is an intensity."
        )
        raise RuntimeError(msg)
    rates: list[OpNode] = []
    for edge in spec.edges:
        if edge.kind != "intensity" or years is None:
            rates.append(edge.rate)
            continue
        rates.append(_converted(years, totals[edge.src], edge.rate))
    return tuple(rates)


def _converted(years: float, total: OpNode, force: OpNode) -> OpNode:
    """Return an exit's probability from its state's ``total`` force and its own."""
    leaving = BinOp("sub", Lit(1.0), Call("exp", (BinOp("mul", Lit(-years), total),)))
    share = BinOp("mul", BinOp("div", leaving, total), force)
    return WhenThen(BinOp("eq", total, Lit(0.0)), force, share)


def _a_number_read(
    ctx: LoweringContext, *, line: str, tree: OpNode, kind: str = "rate"
) -> None:
    """Refuse ``tree``, as declared, unless ``ctx`` types it a number, naming ``line``.

    A refusal of a kind raised while it is typed names ``line``. A value that
    is a duration, a date or a time is given the move a rate has
    (``refuse_unless_a_rate``), in the word ``kind`` the model reads it by:
    the count keys it, never is it.
    """
    with said_of(line):
        dtype = ctx.dtype_of_expr(lower_polars(tree, ctx))
    refuse_unless_a_rate(line=line, operand=tree, dtype=dtype, kind=kind)


def _a_pattern_read(line: str, tree: OpNode) -> _Check:
    """Return the check of a pattern: a number, refused in a pattern's own word.

    It is run where the pattern is read, before ``lower_on_cells``, whose own
    check would say a rate.
    """

    def check(on: Callable[[OpNode], LoweringContext]) -> None:
        _a_number_read(on(tree), line=line, tree=tree, kind="pattern")

    return check


def _no_check(_on: Callable[[OpNode], LoweringContext]) -> None:
    """Check nothing: what a move that is not an intensity converts."""


def _total_of(spec: FoldSpec, state: str) -> OpNode:
    """Return the total force out of ``state``, as ``_as_probabilities`` adds it."""
    forces = [e.rate for e in spec.edges if e.src == state and e.kind == "intensity"]
    return functools.reduce(lambda total, force: BinOp("add", total, force), forces)


def _states_to_check(
    spec: FoldSpec, rates: Sequence[OpNode], parts: Sequence[KernelPayment]
) -> frozenset[str]:
    """Return the pooled states holding a rate or pattern not proved on the rung.

    Section 17 calls a pool exact only where nothing the state's rates and
    payments read changes from count K on: the pattern of a payment made in
    the state is held to the rung as each rate out of it is. These are the
    states whose cells past the rung are laid out; which trees are read on
    them is decided tree by tree (``_pool_unproved``).
    """
    read = [(edge.src, rate) for edge, rate in zip(spec.edges, rates, strict=True)]
    read.extend(
        (part.state, part.payment.pattern)
        for part in parts
        if part.move is None and part.payment.pattern is not None
    )
    return frozenset(state for state, tree in read if _pool_unproved(spec, state, tree))


def _pool_unproved(spec: FoldSpec, state: str, tree: OpNode) -> bool:
    """Say whether ``state`` pools and ``tree`` is not proved the same on its rung.

    Only such a tree is read past the rung. One that is proved is the same
    there, and reading it could only refuse a table that stops on the rung.
    """
    k = spec.clocks.get(state)
    if k is None:
        return False
    stay, rest = staying(tree)
    if stay is not None:
        # The stay is read off the moves out of its state, so it is proved
        # where each of their rates is, and the pattern where the rest is too.
        return any(
            _pool_unproved(spec, state, edge.rate)
            for edge in spec.edges
            if edge.src == stay.state
        ) or (rest is not None and _pool_unproved(spec, state, rest))
    entries = [name for name, (owner, _) in spec.entries.items() if owner == state]
    return not pools_exactly(tree, state=state, ultimate_after=k, entries=entries)


def staying(pattern: OpNode | None) -> tuple[Stay | None, OpNode | None]:
    """Split a pattern into the stay it is paid on and the rest of it.

    Section 17 places the stay as the pattern itself or the left factor of
    its top multiplication: ``(None, pattern)`` for a pattern with none, and
    ``(stay, None)`` for a pattern that is the stay alone.
    """
    match pattern:
        case Stay() as stay:
            return stay, None
        case BinOp(op="mul", left=Stay() as stay, right=rest):
            return stay, rest
        case _:
            return None, pattern


def _acts_on_one_value(tree: OpNode) -> bool:
    """Say whether every node of ``tree`` acts on one value (section 11.1).

    The test a clocked state's grid applies at declaration, applied to a rate
    out of a state with no clock, where reading across periods is legal. It
    repeats ``_ONE_VALUE`` and ``_off_one_cell`` of
    ``gaspatchio/multistate/graph.py``, which lowering may not import: keep
    the two in step (``tests/multistate/test_fold.py`` holds them to the same
    answers). An escape hatch counts as reading across periods, since its
    text is opaque here, and so does any node this test does not know: such
    a rate keeps the frame's whole run, which reads every period as the
    model wrote it, rather than being bound on the periods alone.
    """
    for node in walk(tree):
        match node:
            case Call(name=name) if name in _ONE_VALUE:
                continue
            case BinOp(op=op) if op in _ONE_VALUE:
                continue
            case Col() | Lit() | WhenThen() | TimeIn() | AtEntry() | Stay():
                continue
            case _:
                return False
    return True


def _per_period_columns(  # noqa: PLR0913 -- what the plan laid, and what types it
    spec: FoldSpec,
    rates: Sequence[OpNode],
    parts: Sequence[KernelPayment],
    *,
    grids: Mapping[str, _Layout],
    on_frame: LoweringContext,
    schema: Mapping[str, pl.DataType],
) -> tuple[set[str], dict[str, str], set[str]]:
    """Return the per-period columns the plan reads one period at a time.

    Those every rate and value at entry reads, and, by column, the pattern
    that reads each of the others: its refusal is said of the pattern. The
    third answer is the columns a tree on a clocked state's grid reads, where
    a reduction is refused, so a refusal's advice is a column built first.
    Each is held to the projection's length, and a refusal's cohort is said
    without its values.
    """
    on_a_grid: set[str] = set()

    def period_by_period(tree: OpNode, *, on_cells: bool) -> frozenset[str]:
        if not on_cells and not _acts_on_one_value(tree):
            return _read_by_position(tree, on_frame, schema)
        found = frozenset(
            name for name in col_refs(tree) if isinstance(schema.get(name), pl.List)
        )
        on_a_grid.update(found if on_cells else ())
        return found

    columns: set[str] = set()
    for edge, rate in zip(spec.edges, rates, strict=True):
        columns |= period_by_period(rate, on_cells=edge.src in spec.clocks)
    for owner, tree in spec.entries.values():
        if owner in grids:
            columns |= _read_by_position(tree, on_frame, schema)
    patterns: dict[str, str] = {}
    for part in parts:
        pattern = part.payment.pattern
        if pattern is None:
            continue
        on_cells = part.move is None and part.state in spec.clocks
        for name in period_by_period(pattern, on_cells=on_cells) - columns:
            patterns.setdefault(name, pattern_line(part))
    return columns, patterns, on_a_grid


def _read_by_position(
    tree: OpNode, ctx: LoweringContext, schema: Mapping[str, pl.DataType]
) -> frozenset[str]:
    """Return the per-period columns ``tree`` reads one period at a time.

    A per-period column is read at each period the fold runs, so it must hold
    one value per boundary of the projection -- unless a call inside ``tree``
    reduces it to one value per policy first (a mean, a total, a first value),
    which reads it whole, whatever its length. A call whose own value is one
    per policy reduces everything beneath it; anything else passes its
    operands through. A node whose reading is opaque here -- an escape
    hatch, or a kind this walk does not know -- holds every list it reads.
    """
    found: set[str] = set()

    def visit(node: OpNode, *, whole: bool) -> None:
        match node:
            case Call(args=args):
                reduced = whole or (
                    ctx.shape_of_expr(lower_polars(node, ctx)) == "scalar"
                )
                for arg in args:
                    visit(arg, whole=reduced)
            case BinOp(left=left, right=right):
                visit(left, whole=whole)
                visit(right, whole=whole)
            case WhenThen(cond=cond, then=then, otherwise=otherwise):
                for part in (cond, then, otherwise):
                    visit(part, whole=whole)
            case _ if not whole:
                # A column, and an escape hatch or a node this walk does not
                # know, is read by position: every list it reads is held.
                found.update(
                    name
                    for name in col_refs(node)
                    if isinstance(schema.get(name), pl.List)
                )
            case _:
                return

    visit(tree, whole=False)
    return frozenset(found)


def _clock_setting(clocks: Mapping[str, int | None], state: str) -> int:
    """Return the kernel's clock: -1 unclocked, 0 the full grid, K pooled from K."""
    if state not in clocks:
        return -1
    pooled = clocks[state]
    return 0 if pooled is None else pooled


def _unread(ones: str) -> pl.Expr:
    """Return NaN wherever the list ``ones`` holds 1.0: what no life reads."""
    return pl.col(ones) * float("nan")


def _holds_floats(dtype: PolarsDataType) -> bool:
    """Return whether a key's values are floats, alone or in lists of any depth."""
    if isinstance(dtype, pl.List):
        return _holds_floats(dtype.inner)
    return dtype.is_float()


def _sign_of(values: pl.Expr, dtype: PolarsDataType) -> pl.Expr:
    """Return where a float key's zero is negative: what grouping on values loses.

    ``1/x < 0`` is true of -0.0 and of every negative number, false of +0.0,
    of a positive number, of NaN and of both infinities: beside the value it
    tells apart exactly the two zeros, which compare equal and so group as one,
    though a rate reading ``1/x`` reads one as +inf and the other as -inf.
    """
    if isinstance(dtype, pl.List):
        return values.list.eval(_sign_of(pl.element(), dtype.inner))
    return (pl.lit(1.0) / values) < 0.0


def _listed(values: NDArray[np.int64] | NDArray[np.float64], name: str) -> pl.Expr:
    """Return ``values`` as one list, the same for every row of a slice."""
    return pl.lit(pl.Series(values)).implode().alias(name)


def _count_name(state: str) -> str:
    """Name the periods in ``state`` as the model wrote them, for refusals."""
    return f"g.time_in('{state}')"


def _seed_months(spec: FoldSpec) -> str:
    return f"{spec.column}_seed_months"


def _months_seeded(spec: FoldSpec) -> pl.Expr:
    """Return the periods each life has spent in ``given`` at valuation, 0 unseeded."""
    if spec.time_in is None:
        return pl.lit(0, dtype=pl.Int64)
    return pl.col(_seed_months(spec))


def _seed_entry(spec: FoldSpec, i: int) -> str:
    return f"{spec.column}_seed_{i}"


def _seeds_as_written(spec: FoldSpec) -> tuple[Seed, ...]:
    """Return each seed the fold stages, named as the model passed it."""
    seeds: list[Seed] = []
    if spec.time_in is not None:
        seeds.append(
            Seed(
                _seed_months(spec),
                seed_as_passed("time_in=", spec.time_in),
                entry=None,
            )
        )
    for i, (name, tree) in enumerate(spec.seed_entries.items()):
        seeds.append(
            Seed(
                _seed_entry(spec, i),
                seed_as_passed(f"entry= '{name}'", as_the_model_passed_it(tree)),
                entry=name,
            )
        )
    return tuple(seeds)


def as_the_model_passed_it(seed: OpNode) -> OpNode:
    """Return a value at entry's seed less the ``* 1.0`` a call writes on a flag.

    A flag seeding a number is written ``seed * 1.0`` in the call
    (``multistate/_fold.py``), and a refusal names what the model passed. A seed
    the model wrote with ``* 1.0`` itself reads the same in the record, so it is
    named the same.
    """
    if (
        isinstance(seed, BinOp)
        and seed.op == "mul"
        and isinstance(seed.right, Lit)
        and isinstance(seed.right.value, float)
        and seed.right.value == 1.0
    ):
        return seed.left
    return seed


def seed_as_passed(argument: str, tree: OpNode) -> str:
    """Return a seed named as the model passed it, after its ``argument``.

    A column or a number is written as the model wrote it:
    ``time_in=af.months_on_claim``, ``entry= 'age_at_claim' (af.age_at_claim)``.
    A formula is named by the columns it reads, in brackets once:
    ``time_in= (an expression reading af.months_on_claim)``.
    """
    if isinstance(tree, Col | Lit):
        shown = written(tree)
        return (
            f"{argument}{shown}" if argument.endswith("=") else f"{argument} ({shown})"
        )
    read = ", ".join(written(Col(name)) for name in dict.fromkeys(col_refs(tree)))
    said = f"an expression reading {read}" if read else "an expression"
    return f"{argument} ({said})"


def _entry_name(name: str) -> str:
    """Name a value at entry on the cells as a refusal says it."""
    return f"the value at entry '{name}'"


def _seed_name(name: str) -> str:
    """Name a value at entry seeded with entry= as a refusal on the lane says it."""
    return f"entry= '{name}'"


def _masked(call: Call) -> frozenset[str]:
    """Return the attributes of ``call`` the formulas-only fingerprint masks.

    By its name, and by the family its name opens with; a projection built
    from a schedule object also restates that schedule's start and
    frequency, which are masked with its digest.
    """
    masked = _MASKED_BY_NAME.get(call.name, frozenset()) | frozenset(
        key for prefix, key in _MASKED_BY_FAMILY if call.name.startswith(prefix)
    )
    if _SCHEDULE_FORM in masked and any(key == _SCHEDULE_FORM for key, _ in call.attrs):
        masked |= _SCHEDULE_RESTATES
    return masked


def _hex(sha: str, width: int) -> str:
    return sha.removeprefix(SHA256_PREFIX)[:width]


def _keyed_as(spec: FoldSpec, key: str) -> str:
    """Name a column the cohorts differ on as the model wrote it."""
    if key == HORIZON_COLUMN:
        return f"each policy's term ({HORIZON_COLUMN})"
    for seed in _seeds_as_written(spec):
        if seed.column == key:
            return seed.written
    return _as_written(key)


def _in_the_models_order(keys: Sequence[str]) -> list[str]:
    """Return ``keys`` in the fold's order, each policy's term said last."""
    return [key for key in keys if key != HORIZON_COLUMN] + (
        [HORIZON_COLUMN] if HORIZON_COLUMN in keys else []
    )


def _rows(count: int) -> str:
    return "1 row" if count == 1 else f"{count:,} rows"


def _cohorts(count: int) -> str:
    return "1 cohort" if count == 1 else f"{count:,} cohorts"


def _many(count: int) -> str:
    """Say a count of rate values: ``1.6 million`` past a million, else in full."""
    return f"{count / _MILLION:.1f} million" if count >= _MILLION else f"{count:,}"
