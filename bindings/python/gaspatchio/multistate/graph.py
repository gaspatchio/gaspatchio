# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Declaring a multi-state product whose states may count the periods spent in them.

A ``StateGraph`` is the product written down as states and the moves between
them: the rate on each move, which states count the periods a life has spent
in them, and what is paid while in a state or on a move. Declaring checks
each call as it is made -- an unknown state, a second rate on one edge, a
count of the periods in a state read where it has no value -- and
``validate()`` checks what only the whole graph can show: that the graph
declares a move, that a payment on a move names a move it declares, and that
no clock or payment sits in a state no declared move leaves. A declared exit
at any rate, zero included, makes a state one lives can leave, and a payment
while in it then pays as declared. A graph need not have an absorbing state:
a finite projection of any chain is well defined, and a life stays where the
rates leave it.

A clock counts the projection's periods: months on a monthly projection,
quarters on a quarterly one. Two values exist only on a clocked state's
periods-in-state grid.
``g.time_in(state)`` is the periods a life has been in ``state``, and
``g.at_entry(state, expr, name=...)`` is ``expr`` in the first period the
life spends in ``state`` (the period after the move). Each is a leaf of the
operation tree, ``time_in`` or ``at_entry`` (section 17), which
``Table.lookup()``, ``when()`` and arithmetic take like any other value, and
which the state graph evaluates cell by cell. A column of the frame never
holds one: assigning it is refused by name.

A state graph's rates, payment patterns and values at entry hold no raw
engine expression. The product's fingerprint identifies it by those trees,
and the format records a raw Polars expression only by Polars' display of
it, which can leave out its arguments, so declaring one is refused. A
payment's amount, which multiplies the stream outside the product, may be
declared as one; the line valuing the product writes each amount into its own
formula, and refuses one there.
"""

from __future__ import annotations

import keyword
import math
import numbers
import textwrap
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from difflib import get_close_matches
from typing import TYPE_CHECKING, Final, Literal

import numpy as np
import polars as pl
from loguru import logger

from gaspatchio._authoring import emit
from gaspatchio._authoring.emit import deferred
from gaspatchio._dtypes import I64_MAX
from gaspatchio._semantic.ir import (
    AtEntry,
    BinOp,
    Call,
    Col,
    EngineNative,
    Lit,
    State,
    Stay,
    TimeIn,
    WhenThen,
    cell_leaves,
    col_refs,
    walk,
)
from gaspatchio._semantic.vocabulary import VOCABULARY
from gaspatchio._warning import warn
from gaspatchio.column.column_proxy import ColumnProxy
from gaspatchio.column.condition_expression import ConditionExpression
from gaspatchio.column.expression_proxy import ExpressionProxy
from gaspatchio.errors.validation import ValidationError
from gaspatchio.frame.lowering.artefacts import state_graph_for, state_graph_named_by
from gaspatchio.frame.lowering.context import LoweringContext
from gaspatchio.frame.lowering.ingress import NATIVE_REFS, to_node
from gaspatchio.frame.lowering.lookup import a_value_holds_a_flag
from gaspatchio.frame.lowering.polars import lower_polars
from gaspatchio.frame.lowering.state_graph_spec import (
    DISCOUNTED_READS,
    DOOR_CALLS,
    STATE_GRAPH_DOORS,
    is_state_graph_column,
)
from gaspatchio.frame.lowering.value_reads import hidden_reads

if TYPE_CHECKING:
    from collections.abc import Sequence

    from gaspatchio._semantic.ir import AttrValue, OpNode
    from gaspatchio.frame.base import ActuarialFrame
    from gaspatchio.multistate._fold import Prepared

# What a rate, an amount or a pattern may be written as: an expression, a
# frame column (or arithmetic or a condition on one), or a number.
type IntoValue = pl.Expr | ColumnProxy | ExpressionProxy | ConditionExpression | float
type Timing = Literal["beginning_of_period", "end_of_period", "mid_period"]
type EdgeKind = Literal["probability", "intensity"]
type Sign = Literal[1, -1]

# The source state in ``on=("*", dst)``: a move into ``dst`` from any state.
WILDCARD: Final = "*"

_TIMINGS: Final[tuple[Timing, ...]] = (
    "beginning_of_period",
    "end_of_period",
    "mid_period",
)
# A move is named by its pair of states, (src, dst).
_PAIR: Final = 2
# A product held in one state has no move to value.
_MIN_STATES: Final = 2
# What a tree on a clocked state's grid may compute with: the operations
# section 11.1 marks as acting on one value. An operator is a binop's kind,
# anything else a call's name. The validator reads the same marks.
_ONE_VALUE: Final[frozenset[str]] = frozenset(
    operation.identifier for operation in VOCABULARY if operation.one_value
)
# The three ways of sorting values into named groups -- a band's intervals, a
# set's members, a substitution's two sides -- hold the values written into them
# as lists, and the vocabulary marks them so (section 11.1.11). Their first
# operand is the value sorted; any other list written into a rate is read as a
# value per period.
_SORTS_BY_A_LIST: Final[frozenset[str]] = frozenset(
    operation.identifier for operation in VOCABULARY if operation.sequence_operands
)


@dataclass(frozen=True, slots=True)
class EdgeSpec:
    """One move: each period a life in ``src`` moves to ``dst`` at this rate.

    ``kind`` says how ``rate`` is read: ``"probability"`` is the per-period
    probability as published, ``"intensity"`` an annual force.
    """

    src: str
    dst: str
    rate: OpNode
    kind: EdgeKind


@dataclass(frozen=True, slots=True)
class EntrySpec:
    """A value fixed when a life enters ``state``: ``expr`` in its entry period.

    ``holds_a_flag`` is the value's kind, read off the frame on the line that
    declares it, since compiling the product takes no frame.
    """

    state: str
    name: str
    expr: OpNode
    holds_a_flag: bool = False


@dataclass(frozen=True, slots=True)
class PaymentSpec:
    """One payment stream: ``sign * amount * pattern`` in a state or on a move.

    ``sign`` is ``1`` for what the product pays and ``-1`` for what it
    collects. Exactly one of ``while_in`` (a state) and ``on`` (a
    ``(src, dst)`` move, ``src`` possibly ``"*"``) is set. ``amount`` is one
    value per policy, multiplying the stream where the product is valued;
    ``pattern``, when given, may read the clock of the state a payment made
    while in a state is made in. A payment on a move takes one value per
    period, so its pattern reads no clock.
    """

    name: str
    amount: OpNode
    sign: Sign
    while_in: str | None
    on: tuple[str, str] | None
    timing: Timing
    pattern: OpNode | None


class StateGraph:
    """A multi-state product: states, the moves between them, and its payments.

    When to use: the product's cashflows depend on which state a life is in
    -- active, disabled, lapsed, dead -- and lives can move between states in
    either direction. Give a state a clock with ``g.clock(state)`` when its
    exit rates or payments depend on how long the life has been in it, such
    as claim termination keyed on months on claim.

    Income protection on a monthly projection, as the actuary writes it::

        g = StateGraph("ip", states=["active", "disabled", "lapsed", "dead"])
        g.clock("disabled")
        age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
        on_claim = g.time_in("disabled")

        g.probability("active", "disabled", ix.lookup(age=af.attained_age))
        g.probability("active", "lapsed", wx.lookup(age=af.attained_age))
        g.probability("active", "dead", qx.lookup(age=af.attained_age))
        g.probability(
            "disabled",
            "active",
            ctr_recovery.lookup(age_at_claim=age_at_claim, claim_month=on_claim),
        )
        g.probability(
            "disabled",
            "dead",
            ctr_death.lookup(age_at_claim=age_at_claim, claim_month=on_claim),
        )

        g.pays(
            af.monthly_benefit,
            while_in="disabled",
            timing="end_of_period",
            name="benefit",
            pattern=when(on_claim < af.benefit_period_months).then(1.0).otherwise(0.0),
        )
        g.collects(
            af.monthly_premium,
            while_in="active",
            timing="beginning_of_period",
            name="premium",
        )
        g.validate()

    ``on_claim`` counts the projection's periods, so on this monthly
    projection it is months on claim, the unit the termination tables and
    the benefit period are keyed in. On another axis convert it where it is
    read (see :meth:`clock`).

    The exits from a state are dependent rates: a life stays with
    probability ``1 - Σ exits``, so staying is never declared.

    A rate out of a clocked state, and the pattern of a payment made while
    in one, is evaluated cell by cell on that state's periods-in-state grid,
    so it may use only operations that act on one value -- arithmetic,
    comparisons, ``when()``, ``clip``, ``Table.lookup()`` -- and not one that
    reads another period or policy, such as ``previous_period()``, a running
    total or a mean. Build that part as a column of the frame, and read the
    column in the rate.

    Every rate, payment pattern and value at entry is written with
    gaspatchio's operations on the frame's columns -- ``af.load``, never
    ``pl.col("load")``. A raw Polars expression is refused anywhere in one,
    out of any state: the product's fingerprint identifies each of these
    trees, and Polars' display of a raw expression can leave out its
    arguments, so two different products could share one fingerprint. A
    payment's amount may be declared as raw Polars, and the line valuing the
    product refuses it, since it writes the amount into its own formula: write
    it with gaspatchio's operations, or as a column of the frame. No value may
    hide a table, mortality, curve or schedule read inside a raw Polars
    expression, where nothing would record which version of it the product
    reads.
    """

    def __init__(self, name: str, *, states: Sequence[str]) -> None:
        """Name the product and list its states; the first is the default start.

        Args:
            name: The product's name, used in every message about the graph.
            states: The state names, each once, at least two. A life starts
                in the first unless the line valuing the product says
                otherwise.

        """
        if not isinstance(name, str) or not name:
            msg = (
                f"StateGraph needs a non-empty name, such as StateGraph('ip', "
                f"states=[...]); got {name!r}."
            )
            raise ValidationError(msg, parameter_name="name", provided_value=name)
        self.name = name
        self.states: tuple[str, ...] = _checked_states(name, states)
        self.clocks: dict[str, int | None] = {}
        self.edges: list[EdgeSpec] = []
        self.entries: dict[str, EntrySpec] = {}
        self.payments: list[PaymentSpec] = []
        # Every run a valuation of this declaration filed, so a tree that reads
        # the product's own lives is told apart from one reading another's.
        self._valued: set[tuple[str, str, str]] = set()
        # The states whose exits g.probabilities_in_order declared, each whole.
        self._in_order: set[str] = set()

    # --- clocks and their values --------------------------------------------------

    def clock(self, state: str, *, ultimate_after: int | None = None) -> None:
        """Give ``state`` a clock: a count of the periods a life has spent in it.

        When to use: rates out of ``state``, or payments in it, depend on how
        long the life has been there -- claim termination by months on
        claim, a benefit that stops after the benefit period.

        The clock counts the projection's periods (months on a monthly
        projection), whatever unit the basis is written in. On a monthly
        projection a basis keyed in months reads it as it stands; on any
        other axis, convert where the rate or pattern reads it. On a
        quarterly axis a 6-month waiting period is ``on_claim >= 2``, and a
        table keyed on months on claim reads ``on_claim * 3`` -- the months
        at the start of each period on claim.

        When the clock starts: a life that moves into ``state`` during
        period ``t`` is in it from the start of period ``t + 1``. The
        counter is 0 in that first period in the state -- the period after
        the move -- and goes up by 1 each period the life stays; a life that
        leaves and comes back starts again at 0.

        Waiting periods are a convention of the basis, and both are written
        with this clock:

        - a basis whose claims become payable after a waiting period enters
          ``state`` at payment start, so months on claim count from the
          first payment;
        - a basis that counts from onset enters ``state`` at onset and gates
          the benefit, so claims that end inside the waiting period pay
          nothing, here on a monthly projection::

            waiting = af.waiting_period_months
            pattern = when(on_claim >= waiting).then(1.0).otherwise(0.0)

        Args:
            state: The state that carries the counter.
            ultimate_after: ``None`` keeps every period in the state on its
                own rung (the full grid). A positive ``K`` pools every life
                ``K`` or more periods into the state into one rung -- exact
                only when the state's rates and payment patterns stop
                depending on the periods in the state, and on its values at
                entry, from ``K`` on. Choose ``K`` at or past the last period
                any of them reads the clock; an earlier ``K`` is refused when
                the product is valued, naming the move and the first cell
                where the rate differs. ``ultimate_after=24`` is two years on
                a monthly projection and six on a quarterly one.

        """
        state = self._require_state(state, parameter="state")
        if state in self.clocks:
            msg = (
                f"state '{state}' already has a clock (ultimate_after="
                f"{self.clocks[state]!r}). A state carries one count of the "
                f"periods spent in it; remove the second g.clock('{state}')."
            )
            raise ValidationError(msg, parameter_name="state", provided_value=state)
        if ultimate_after is not None:
            ultimate_after = _check_ultimate_after(state, ultimate_after)
        self._check_trees_on_a_new_grid(state)
        self.clocks[state] = ultimate_after

    def time_in(self, state: str) -> ExpressionProxy:
        """Return the periods a life has spent in ``state``, for its rates.

        When to use: key a rate out of ``state``, or a payment pattern in it, on
        duration in the state -- months on claim, on a monthly projection where
        a period is a month: ``ctr.lookup(claim_month=g.time_in("disabled"))``,
        or a three-month waiting period, ``g.time_in("disabled") >= 3``. It counts
        periods, not months: on another axis convert it to the basis's unit
        where it is read, such as ``claim_month=g.time_in("disabled") * 3`` on a
        quarterly one (see :meth:`clock`). It is 0 in the life's first period in
        the state, the period after the move into it. It is usable only in the
        edges out of ``state`` and in the payments made while in it; ``state``
        needs a clock.
        """
        state = self._require_clocked(state, use=f"g.time_in('{state}')")
        return deferred(TimeIn(state), None)

    def at_entry(self, state: str, expr: IntoValue, *, name: str) -> ExpressionProxy:
        """Return ``expr`` as it was in the life's first period in ``state``.

        When to use: a rate out of ``state`` depends on a value fixed at
        entry -- age at claim, the benefit level when the claim began. Same
        placement rule as ``time_in``, and ``state`` needs a clock.

        The value is ``expr`` in the first period the life spends in
        ``state``, the period after the move into it, when ``time_in`` is 0.
        For a life on claim ``d`` periods at period ``t`` that is period
        ``t - d``. A basis that fixes the value in the period of the move
        itself -- age at onset, one period earlier -- passes the previous
        period's value as its own column::

            af.age_last_period = af.attained_age.projection.previous_period()
            age_at_onset = g.at_entry(
                "disabled", af.age_last_period, name="age_at_onset"
            )

        Args:
            state: The state whose entry fixes the value.
            expr: The value to fix, built from frame columns
                (``af.attained_age``).
            name: Names the value in audit output and when seeding claims
                already open at valuation, such as ``"age_at_claim"``.

        """
        state = self._require_clocked(state, use=f"g.at_entry('{state}', ...)")
        if not isinstance(name, str) or not name:
            msg = (
                f"g.at_entry('{state}', ...) needs name=, a non-empty name for "
                f"the value, such as name='age_at_claim'; got {name!r}."
            )
            raise ValidationError(msg, parameter_name="name", provided_value=name)
        existing = self.entries.get(name)
        if existing is not None:
            msg = (
                f"the at_entry name '{name}' is already used, for a value at entry "
                f"to '{existing.state}'. Each value at entry needs its own name, "
                f"because the name is how audit output and seeding refer to it."
            )
            raise ValidationError(msg, parameter_name="name", provided_value=name)
        value = _as_node(
            expr, role=f"the value at entry '{name}'", own=frozenset(self._valued)
        )
        leaves = self._leaves(value)
        if leaves:
            msg = (
                f"g.at_entry('{state}', ..., name='{name}') reads "
                f"{self._describe_leaf(leaves[0])}, but a value at entry is "
                f"fixed from the frame in the first period the life spends in "
                f"'{state}'. Build it from frame columns, such as af.attained_age."
            )
            raise ValidationError(msg, parameter_name="expr")
        self.entries[name] = EntrySpec(
            state=state,
            name=name,
            expr=value,
            holds_a_flag=a_value_holds_a_flag(expr, value),
        )
        return deferred(AtEntry(name), None)

    # --- edges ------------------------------------------------------------------

    def probability(self, src: str, dst: str, expr: IntoValue) -> None:
        """Declare the per-period probability that a life in ``src`` moves to ``dst``.

        When to use: the basis publishes the rate as a probability for the
        projection period (monthly ``q``, a monthly inception rate). The
        exits from one state are dependent rates: staying is ``1 - Σ exits``.
        The rate at period ``t`` moves the lives in ``src`` at boundary ``t``
        to ``dst`` at boundary ``t + 1``; at the last boundary nothing moves.
        """
        self._add_edge(src, dst, expr, kind="probability")

    def intensity(self, src: str, dst: str, expr: IntoValue) -> None:
        """Declare the annual force of moving from ``src`` to ``dst``.

        When to use: the basis gives transition intensities (forces), as in
        CMI-style multi-state bases. All exits from one state are converted
        together, so one state's exits are either all intensities or all
        probabilities.

        How a force becomes a move: each force is read as constant through a
        period of length ``h`` years. A state whose forces out total ``H`` keeps
        ``exp(-h H)`` of its lives, and an exit at force ``λ`` takes
        ``(1 - exp(-h H)) λ / H`` of them. A life makes at most one move in a
        period. This is not the matrix exponential of the generator (the
        Kolmogorov solution, where a life can fall ill and die within one
        period), so the two differ wherever lives can pass through a state
        within a period, by an amount that shrinks in proportion to ``h``. On
        an income protection basis with recovery at 0.2 to 1.2 a year, projected
        monthly over 25 years, the disabled lives differ by up to about 1% to 5%
        of their number; projected annually, by 12% to 75%. When
        every move leads to a state no move leaves, they agree. To come closer
        to a Kolmogorov solution, project on a finer fixed step, or declare with
        ``g.probability`` the per-period probabilities taken from the matrix
        exponential of your generator, with an exit for every pair of states a
        path joins (healthy to dead through sickness, say); an exit's own
        ``1 - exp(-λh)`` is a third answer, not that one.
        """
        self._add_edge(src, dst, expr, kind="intensity")

    def probabilities_in_order(
        self, src: str, stages: Sequence[Mapping[str, IntoValue]]
    ) -> None:
        """Declare every exit from ``src`` as decrements applied one after another.

        When to use: the basis gives each decrement as a probability among the
        lives the decrements before it leave -- death first, then lapse among
        the survivors, then inception among the survivors of both. Each stage
        is a dict of moves to their per-period rates; the stages apply in the
        order listed, and the moves within one stage are dependent rates, as
        :meth:`probability` declares them.

        Each move becomes a :meth:`probability` whose rate is the composition
        written out: its own rate times, for each stage before it, one less
        that stage's rates summed. So the product records ordinary moves, and
        a reviewer reads the composition in its rates::

            g.probabilities_in_order(
                "active", [{"dead": af.q}, {"lapsed": af.w}, {"sick": af.i}]
            )
            # declares, in one place:
            #   active -> dead    q
            #   active -> lapsed  (1 - q) * w
            #   active -> sick    (1 - q) * (1 - w) * i

        A stage of several moves shares the survivors of the stages before
        it: death first, then recovery and worsening competing among the
        survivors, is ``[{"dead": qx}, {"well": r, "worse": s}]``, which gives
        ``well`` the rate ``(1 - qx) * r``.

        The exits from ``src`` are declared here whole: a state with an exit
        declared by :meth:`probability` or :meth:`intensity` is refused, and
        so is either of those on ``src`` once this has declared it. The order
        is one of probabilities: annual forces out of one state compete
        rather than apply in turn (:meth:`intensity`), so a state of forces
        has no order to declare. Each rate may read ``src``'s clock as a rate
        declared with :meth:`probability` may.

        Args:
            src: The state the lives leave.
            stages: The decrements in the order they apply, each a dict of
                the states entered to the per-period probability of moving
                there, among the lives the earlier stages leave.

        """
        src = self._require_state(src, parameter="src")
        moves = [
            {dst: self._rate_in_order(src, dst, rate) for dst, rate in stage.items()}
            for stage in self._stages_of(src, stages)
        ]
        before = len(self.edges)
        try:
            survivors: IntoValue | None = None
            for stage in moves:
                for dst, rate in stage.items():
                    composed = rate if survivors is None else survivors * rate
                    self._add_edge(
                        src, dst, composed, kind="probability", in_order=True
                    )
                leaving = _summed(list(stage.values()))
                remaining = 1.0 - leaving
                survivors = remaining if survivors is None else survivors * remaining
        except BaseException:
            # All or nothing: a move refused part-way takes back the ones
            # before it, so the corrected call declares the state afresh.
            del self.edges[before:]
            raise
        self._in_order.add(src)

    def _rate_in_order(self, src: str, dst: str, rate: object) -> IntoValue:
        """Return a stage's rate as the composition can do arithmetic on.

        A number stays a number, so a rate of numbers composes to the number a
        modeller would write. Anything else -- a column by name, an expression
        -- is read as :meth:`probability` reads a rate, and refused here as it
        would be there, before any move is declared.
        """
        if isinstance(rate, numbers.Real) and not isinstance(rate, bool | np.bool_):
            return float(rate)
        node = _as_node(
            rate,
            role=f"the rate on the edge '{src}' -> '{dst}'",
            a_list_is_per_period=True,
            own=frozenset(self._valued),
        )
        return deferred(node, None)

    def _stages_of(self, src: str, stages: object) -> list[dict[str, IntoValue]]:
        """Return ``stages`` as checked dicts, or refuse them naming the fix."""
        call = f"g.probabilities_in_order('{src}', ...)"
        shape = _order_shape(call)
        declared = [edge for edge in self.edges if edge.src == src]
        if src in self._in_order or declared:
            how = (
                f"by an earlier g.probabilities_in_order('{src}', ...)"
                if src in self._in_order
                else f"with g.{declared[0].kind}('{src}', '{declared[0].dst}', ...)"
            )
            msg = (
                f"{call}: the exits from '{src}' are already declared, {how}. "
                f"Declare every exit from '{src}' in the one call -- the order "
                f"is a fact about all of them -- and drop the other declaration."
            )
            if declared and declared[0].kind == "intensity":
                msg += (
                    f" '{src}' is declared with annual forces, which compete "
                    f"rather than apply in turn, so it has no order to declare; "
                    f"keep g.intensity() for it."
                )
            raise ValidationError(msg, parameter_name="src", provided_value=src)
        if isinstance(stages, str | Mapping) or not isinstance(stages, list | tuple):
            msg = f"{shape}; got {type(stages).__name__}."
            raise ValidationError(msg, parameter_name="stages", provided_value=stages)
        if not stages:
            msg = f"{shape}; got an empty list, which declares no exit."
            raise ValidationError(msg, parameter_name="stages", provided_value=stages)
        seen: dict[str, int] = {}
        return [
            self._stage_checked(stage, k, seen, src=src, call=call)
            for k, stage in enumerate(stages, start=1)
        ]

    def _stage_checked(
        self,
        stage: object,
        k: int,
        seen: dict[str, int],
        *,
        src: str,
        call: str,
    ) -> dict[str, IntoValue]:
        """Return stage ``k`` as a dict of moves, or refuse it naming the fix."""
        shape = _order_shape(call)
        if not isinstance(stage, Mapping):
            msg = f"{shape}; stage {k} is {type(stage).__name__}, not a dict."
            raise ValidationError(msg, parameter_name="stages", provided_value=stage)
        if not stage:
            msg = (
                f"{shape}; stage {k} is empty. Drop it, or name the moves "
                f"that apply at that point."
            )
            raise ValidationError(msg, parameter_name="stages", provided_value=stage)
        for dst in stage:
            if not isinstance(dst, str):
                msg = (
                    f"{shape}; stage {k} keys a rate by {dst!r}, where each "
                    f"key names the state entered."
                )
                raise ValidationError(msg, parameter_name="stages", provided_value=dst)
            self._require_state(dst, parameter="stages")
            if dst == src:
                msg = (
                    f"{call}: stage {k} names '{src}' itself. Staying in "
                    f"'{src}' is what its exits leave, so it is never "
                    f"declared: name only the states the lives move to."
                )
                raise ValidationError(msg, parameter_name="stages", provided_value=dst)
            if dst in seen:
                msg = (
                    f"{call}: '{dst}' is named in stage {seen[dst]} and again "
                    f"in stage {k}. One move carries one rate: combine the "
                    f"causes into one rate in one stage."
                )
                raise ValidationError(msg, parameter_name="stages", provided_value=dst)
            seen[dst] = k
        return dict(stage)

    def _add_edge(
        self,
        src: str,
        dst: str,
        expr: IntoValue,
        *,
        kind: EdgeKind,
        in_order: bool = False,
    ) -> None:
        src = self._require_state(src, parameter="src")
        dst = self._require_state(dst, parameter="dst")
        if src in self._in_order and not in_order:
            msg = (
                f"g.{kind}('{src}', '{dst}', ...): the exits from '{src}' are "
                f"declared by g.probabilities_in_order('{src}', ...), whole. Add "
                f"the move to that call, in the stage where it applies."
            )
            raise ValidationError(msg, parameter_name="src", provided_value=src)
        if src == dst:
            msg = (
                f"g.{kind}('{src}', '{src}', ...): staying in '{src}' is what its "
                f"exits leave (1 - the sum of the exits, for probabilities), so it "
                f"is never declared. Declare only the moves out of '{src}'."
            )
            raise ValidationError(msg, parameter_name="dst", provided_value=dst)
        for edge in self.edges:
            if (edge.src, edge.dst) == (src, dst):
                msg = (
                    f"the edge '{src}' -> '{dst}' is already declared (as a "
                    f"{edge.kind}). One edge carries one rate: combine the causes "
                    f"into one expression, or remove the second declaration."
                )
                raise ValidationError(msg, parameter_name="dst", provided_value=dst)
        other = next((e for e in self.edges if e.src == src and e.kind != kind), None)
        if other is not None:
            msg = (
                f"state '{src}' mixes probability and intensity: '{src}' -> "
                f"'{other.dst}' is declared with g.{other.kind}(...) and '{src}' -> "
                f"'{dst}' with g.{kind}(...). The exits from one state are either "
                f"per-period probabilities (dependent rates) or annual forces "
                f"converted together, so declare them all one way, and convert each "
                f"value as you move it: the same number is a different rate in each. "
                f"With h a period in years, forces λ out of '{src}' totalling H are "
                f"the per-period probabilities (1 - exp(-h H)) λ / H, or λ itself "
                f"where H is 0, and per-period probabilities q totalling Q are the "
                f"forces -ln(1 - Q) q / (Q h), or q itself where Q is 0; for a lone "
                f"exit, q = 1 - exp(-λ h) and λ = -ln(1 - q) / h."
            )
            raise ValidationError(msg, parameter_name="src", provided_value=src)
        where = f"the edge '{src}' -> '{dst}'"
        rate = _as_node(
            expr,
            role=f"the rate on {where}",
            a_list_is_per_period=True,
            own=frozenset(self._valued),
        )
        self._check_placement(rate, state=src, where=where)
        if src in self.clocks:
            self._check_on_the_grid(rate, state=src, where=f"the rate on {where}")
        self.edges.append(EdgeSpec(src=src, dst=dst, rate=rate, kind=kind))

    # --- payments ---------------------------------------------------------------

    def pays(  # noqa: PLR0913 -- the keywords are the declared payment surface
        self,
        amount: IntoValue,
        *,
        while_in: str | None = None,
        on: tuple[str, str] | None = None,
        timing: str | None = None,
        name: str | None = None,
        pattern: IntoValue | None = None,
        lives: str = "starting",
    ) -> None:
        """Declare a payment the product makes, in a state or on a move.

        When to use: ``while_in=`` for a payment each period a life is in a
        state (a disability benefit), with ``timing=`` saying whether it is
        made at the start (``"beginning_of_period"``), end
        (``"end_of_period"``) or middle (``"mid_period"``) of the period --
        there is no default.
        ``on=(src, dst)`` for a payment when a life moves (a death benefit
        on ``("active", "dead")``, ``("*", "dead")`` from any state, or
        ``("claim", "*")`` on every move out of ``claim``); it is made at the
        end of the period.

        A ``while_in=`` payment is made on the lives in the state at the
        start of the period, whatever its timing: those who leave the state
        during the period are paid for it too. ``timing=`` sets only when
        within the period the cash falls, which is how it is discounted.

        To pay only the lives still in the state at the period's end -- a
        claim paid monthly in arrears to those still on claim -- pass
        ``lives="staying"`` with ``timing="end_of_period"``. Each period's
        payment is then made on the share of the lives that stay: one less
        each move out of the state's probability in that period, a force
        converted as the moves convert it, the stay the lives are moved on.
        The product records it as the factor ``stay`` of the pattern, so a
        changed rate moves the payment with the moves. A month paid in full
        to those who stay and half to those who leave is two streams::

            g.pays(
                af.benefit,
                while_in="claim",
                timing="end_of_period",
                lives="staying",
                name="benefit_stay",
            )
            g.pays(0.5 * af.benefit, on=("claim", "*"), name="benefit_leave")

        A benefit valued by the trapezium rule -- a disabled life reserve or
        an annuity paid continuously, each period's amount on the mean of the
        lives in the state at its start and at its end, discounted from the
        middle of the period -- is ``timing="mid_period"``::

            g.pays(af.benefit, while_in="claim", timing="mid_period", name="benefit")

        Each period pays the pattern on half the lives in the state at the
        start plus half those still in it at the end, the stay the lives are
        moved on, and is discounted by ``sqrt(v)``: the period's discount
        factor taken half way, the force constant within the period. It sets
        both which lives and when, so it takes no ``lives=``.

        Args:
            amount: One value per policy, such as ``af.monthly_benefit``: the
                line valuing the product multiplies the stream by it.
            while_in: The state the payment is made in.
            on: The ``(src, dst)`` move the payment is made on.
            timing: Required with ``while_in=``: ``"beginning_of_period"``,
                ``"end_of_period"`` or ``"mid_period"``. With ``on=`` only
                ``"end_of_period"`` applies.
            name: Names the stream, which the line valuing the product reads
                it back by -- ``g.cashflow(af, 'benefit')``,
                ``payments=['benefit']``. Required.
            pattern: A multiplier. With ``while_in=`` it may read that state's
                clock, such as a benefit period in months on a monthly
                projection:
                ``when(on_claim < af.benefit_period_months).then(1.0).otherwise(0.0)``.
                With ``on=`` it is one value per period and reads no clock.
            lives: ``"starting"`` (the default) pays the lives in the state at
                the period's start; ``"staying"`` pays only those still in it
                at its end, with ``while_in=`` and ``timing="end_of_period"``.

        """
        self._add_payment(
            amount,
            sign=1,
            verb="pays",
            while_in=while_in,
            on=on,
            timing=timing,
            name=name,
            pattern=pattern,
            lives=lives,
        )

    def collects(  # noqa: PLR0913 -- the keywords of pays(), mirrored
        self,
        amount: IntoValue,
        *,
        while_in: str | None = None,
        on: tuple[str, str] | None = None,
        timing: str | None = None,
        name: str | None = None,
        pattern: IntoValue | None = None,
        lives: str = "starting",
    ) -> None:
        """Declare an amount the product collects, such as a premium while active.

        When to use: premiums and other income. The arguments are those of
        ``pays``; the stream enters the value with the opposite sign. A
        ``while_in=`` amount is collected on the lives in the state at the
        start of the period, whatever its timing, as ``pays`` describes.
        """
        self._add_payment(
            amount,
            sign=-1,
            verb="collects",
            while_in=while_in,
            on=on,
            timing=timing,
            name=name,
            pattern=pattern,
            lives=lives,
        )

    def _add_payment(  # noqa: PLR0913 -- the pays()/collects() keywords, passed on whole
        self,
        amount: IntoValue,
        *,
        sign: Sign,
        verb: str,
        while_in: str | None,
        on: tuple[str, str] | None,
        timing: str | None,
        name: str | None,
        pattern: IntoValue | None,
        lives: str = "starting",
    ) -> None:
        _check_lives(lives, verb=verb, on=on, timing=timing)
        if while_in is None and on is None:
            msg = (
                f"g.{verb}() needs while_in='state' for a payment each period a "
                f"life is in that state (a benefit while disabled, a premium while "
                f"active), or on=('from', 'to') for a payment when a life moves "
                f"(a death benefit on ('active', 'dead'))."
            )
            raise ValidationError(msg, parameter_name="while_in")
        if while_in is not None and on is not None:
            msg = (
                f"g.{verb}() takes while_in= or on=, not both: a payment is made "
                f"either each period in a state or once on a move. Declare two "
                f"payments if the product has both."
            )
            raise ValidationError(msg, parameter_name="on", provided_value=on)
        stream = self._check_payment_name(name, verb=verb)

        # The state the payment's pattern may read the clock of: the state
        # paid in. A payment on a move reads no clock.
        state: str | None = None
        move: tuple[str, str] | None = None
        resolved: Timing
        if while_in is not None:
            state = self._require_state(while_in, parameter="while_in")
            call = f"g.{verb}(while_in='{state}')"
            resolved = _check_timing(timing, call=call, state=state)
        else:
            move = self._require_move(on, verb=verb)
            call = f"g.{verb}(on=('{move[0]}', '{move[1]}'))"
            if timing is not None and timing != "end_of_period":
                msg = (
                    f"{call} is a transition payment, made at the end of the "
                    f"period in which the life moves, so timing={timing!r} cannot "
                    f"apply. Drop timing= or pass timing='end_of_period'."
                )
                raise ValidationError(
                    msg,
                    parameter_name="timing",
                    provided_value=timing,
                    valid_options=["end_of_period"],
                )
            resolved = "end_of_period"

        value = _as_node(amount, role=f"the amount of {call}", in_the_product=False)
        leaves = self._leaves(value)
        if leaves:
            msg = (
                f"the amount of {call} reads {self._describe_leaf(leaves[0])}, "
                f"but an amount is one value per policy (a sum assured, a monthly "
                f"benefit). Put the part that depends on the periods in a state or "
                f"a value at entry into pattern=, such as pattern=when(on_claim < "
                f"af.benefit_period_months).then(1.0).otherwise(0.0) on a monthly "
                f"projection."
            )
            raise ValidationError(msg, parameter_name="amount")

        shape = None
        if pattern is not None:
            shape = _as_node(
                pattern, role=f"the pattern of {call}", own=frozenset(self._valued)
            )
            if move is not None:
                self._refuse_leaves_on_a_move(shape, call=call)
            else:
                self._check_placement(
                    shape, state=state, where=f"the pattern of {call}"
                )
                if state is not None and state in self.clocks:
                    self._check_on_the_grid(
                        shape, state=state, where=f"the pattern of {call}"
                    )
        if lives == _STAYING and state is not None:
            # The lives that stay, as the factor of the pattern: the product
            # records it, and the fold reads it off the state's own moves.
            shape = Stay(state) if shape is None else BinOp("mul", Stay(state), shape)

        self.payments.append(
            PaymentSpec(
                name=stream,
                amount=value,
                sign=sign,
                while_in=state,
                on=move,
                timing=resolved,
                pattern=shape,
            )
        )

    def _check_payment_name(self, name: object, *, verb: str) -> str:
        if name is None:
            msg = (
                f"g.{verb}() needs name=, which names the payment stream: the "
                f"line valuing the product reads each stream back by its name, "
                f"such as name='benefit' or name='premium'."
            )
            raise ValidationError(msg, parameter_name="name")
        if not isinstance(name, str) or not name:
            msg = f"name= is a non-empty name for the payment stream; got {name!r}."
            raise ValidationError(msg, parameter_name="name", provided_value=name)
        if any(payment.name == name for payment in self.payments):
            msg = (
                f"the payment name '{name}' is already used. A name reads back one "
                f"payment stream, so each payment needs its own."
            )
            raise ValidationError(msg, parameter_name="name", provided_value=name)
        return name

    def _a_move(self) -> tuple[str, str]:
        """Return a move to write a refusal's example in, in this graph's own states.

        The first move declared, or the first state and the last before any is.
        """
        if self.edges:
            return self.edges[0].src, self.edges[0].dst
        return self.states[0], self.states[-1]

    def _require_move(self, on: object, *, verb: str) -> tuple[str, str]:
        left, entered = self._a_move()
        if isinstance(on, str) or not isinstance(on, tuple | list) or len(on) != _PAIR:
            msg = (
                f"g.{verb}(on=...) names one move as a pair of states, such as "
                f"on=('{left}', '{entered}'), or on=('{WILDCARD}', '{entered}') "
                f"for a move into '{entered}' from any state; got {on!r}."
            )
            raise ValidationError(msg, parameter_name="on", provided_value=on)
        src, dst = on
        if src == WILDCARD and dst == WILDCARD:
            msg = (
                f"g.{verb}(on=('{WILDCARD}', '{WILDCARD}')) names no move: "
                f"'{WILDCARD}' stands for any state on one side of a move. Name "
                f"the state entered, on=('{WILDCARD}', '{entered}'), or the state "
                f"left, on=('{left}', '{WILDCARD}')."
            )
            raise ValidationError(msg, parameter_name="on", provided_value=on)
        if src != WILDCARD:
            src = self._require_state(src, parameter="on")
        if dst != WILDCARD:
            dst = self._require_state(dst, parameter="on")
        return (src, dst)

    def _refuse_leaves_on_a_move(self, pattern: OpNode, *, call: str) -> None:
        leaves = self._leaves(pattern)
        if not leaves:
            return
        msg = (
            f"the pattern of {call} reads {self._describe_leaf(leaves[0])}, but "
            f"{call} is a payment on a move, which takes one value per period -- "
            f"the same for every life making the move in that period -- so its "
            f"pattern cannot read the periods in a state or a value at entry. Key "
            f"it on per-period columns, such as attained age."
        )
        raise ValidationError(msg, parameter_name="pattern")

    # --- whole-graph checks -------------------------------------------------------

    def is_absorbing(self, state: str) -> bool:
        """Report whether no declared edge leaves ``state`` (death, lapse).

        When to use: checking the graph's shape. The answer reflects the
        edges declared so far.
        """
        state = self._require_state(state, parameter="state")
        return not any(edge.src == state for edge in self.edges)

    def validate(self) -> None:
        """Check what only the whole graph can show; compiling calls this first.

        When to use: after the last declaration, to surface shape errors
        before any numbers are run. Refuses a graph with no moves, a clock on
        an absorbing state, a payment made while in an absorbing state, and a
        transition payment on a move no edge makes. Absorbing means no
        declared move leaves the state: a declared exit at any rate, zero
        included, lifts the clock and payment refusals, and a payment while
        in that state then pays as declared. A graph with no absorbing state
        is accepted -- a recurrent well-sick pair, or a sheet declaring the
        moves out of ``dead`` at zero -- since a finite projection of any
        chain is well defined: a life stays where the rates leave it.
        """
        if not self.edges:
            msg = (
                f"StateGraph '{self.name}' declares no moves between its states, "
                f"so there is nothing to value. Declare each move with "
                f"g.probability(src, dst, rate) or g.intensity(src, dst, rate)."
            )
            raise ValidationError(msg)
        absorbing = [state for state in self.states if self.is_absorbing(state)]
        for state in self.clocks:
            if state in absorbing:
                msg = (
                    f"g.clock('{state}'): '{state}' is absorbing (no edge leaves "
                    f"it), so no rate or payment can read the periods spent in it. "
                    f"Drop g.clock('{state}'), or declare the edges out of "
                    f"'{state}' if lives do leave it."
                )
                raise ValidationError(msg, parameter_name="state", provided_value=state)
        for payment in self.payments:
            if payment.while_in is not None and payment.while_in in absorbing:
                self._refuse_payment_in_absorbing(payment)
        self._check_transition_payments()
        logger.debug(
            "StateGraph '{}' validated: {} states, {} edges, clocks {}, {} payments",
            self.name,
            len(self.states),
            len(self.edges),
            self.clocks,
            len(self.payments),
        )

    def _refuse_payment_in_absorbing(self, payment: PaymentSpec) -> None:
        state = payment.while_in
        verb = _verb(payment)
        # The moves offered are ones the graph declares, so following either
        # validates: a fixed 'active' is refused as an unknown state on a
        # sheet whose living state has another name.
        sources = list(
            dict.fromkeys(edge.src for edge in self.edges if edge.dst == state)
        )
        if sources:
            move = (
                f"g.{verb}(amount, on=('*', '{state}')) or "
                f"on=('{sources[0]}', '{state}')."
            )
        else:
            move = (
                f"g.{verb}(amount, on=('*', '{state}')) -- but no edge enters "
                f"'{state}' yet, so declare the moves into it first with "
                f"g.probability(src, '{state}', ...)."
            )
        msg = (
            f"g.{verb}(while_in='{state}') is made every period a life is in "
            f"'{state}', but '{state}' is absorbing (no edge leaves it), so it "
            f"would be made to the end of the projection. A payment on entering "
            f"'{state}', such as a death benefit, is a transition payment: {move}"
        )
        raise ValidationError(msg, parameter_name="while_in", provided_value=state)

    def _check_transition_payments(self) -> None:
        entered = {edge.dst for edge in self.edges}
        declared = {(edge.src, edge.dst) for edge in self.edges}
        for payment in self.payments:
            if payment.on is None:
                continue
            src, dst = payment.on
            call = f"g.{_verb(payment)}(on=('{src}', '{dst}'))"
            if src == WILDCARD and dst not in entered:
                msg = (
                    f"{call} is made when a life enters '{dst}', but no edge "
                    f"enters '{dst}'. Declare the edges into '{dst}' with "
                    f"g.probability(src, '{dst}', ...), or remove the payment."
                )
                raise ValidationError(msg, parameter_name="on", provided_value=src)
            if dst == WILDCARD:
                if not any(edge.src == src for edge in self.edges):
                    msg = (
                        f"{call} is made when a life leaves '{src}', but no edge "
                        f"leaves '{src}'. Declare the edges out of '{src}' with "
                        f"g.probability('{src}', dst, ...), or remove the payment."
                    )
                    raise ValidationError(msg, parameter_name="on", provided_value=dst)
                continue
            if src != WILDCARD and (src, dst) not in declared:
                msg = (
                    f"{call} is made on the move from '{src}' to '{dst}', but no "
                    f"edge '{src}' -> '{dst}' is declared. Declare it with "
                    f"g.probability('{src}', '{dst}', ...), or remove the payment."
                )
                raise ValidationError(msg, parameter_name="on", provided_value=src)

    # --- valuing the product ------------------------------------------------------

    def occupancy(  # noqa: PLR0913 -- the valuation's members, each named
        self,
        af: ActuarialFrame,
        *,
        state: str,
        given: object = None,
        starts: Sequence[str] | None = None,
        time_in: object = None,
        entry: Mapping[str, object] | None = None,
    ) -> ExpressionProxy:
        """Return the occupancy of ``state``: its expected lives at each boundary.

        When to use: a ``StateGraph`` policy's cashflows run on the lives in one
        state, its occupancy -- a benefit paid while disabled, a premium
        collected while active -- and you need that number period by period.
        Each policy is one life, starting in ``given`` (the product's first
        state unless named) at the projection's start. The answer, per policy,
        is one number per boundary of its projection: 1.0 at the start where
        ``state`` is ``given`` and 0.0 elsewhere, then the expected lives in
        ``state`` as the product's rates move them. Multiply it by an amount to
        value a stream paid in the state.

        On a monthly projection of three months, a product of three states
        and a policy whose inception rate is 0.125 and death rate 0.0625::

            af = af.projection.set(
                start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
            )
            g = StateGraph("ip", states=["active", "disabled", "dead"])
            g.probability("active", "disabled", af.inception)
            g.probability("active", "dead", af.death)
            g.probability("disabled", "dead", 0.25)
            af.on_claim = g.occupancy(af, state="disabled")
            # on_claim: [0.0, 0.125, 0.1953125, 0.22900390625]

        A claim already open at valuation starts some periods into a clocked
        state: pass ``given=`` that state, ``time_in=`` the periods each life
        has spent there, and ``entry=`` each value it fixed on entry, by its
        ``g.at_entry`` name::

            af.open_claims = g.occupancy(
                af,
                state="disabled",
                given="disabled",
                time_in=af.months_on_claim,
                entry={"age_at_claim": af.age_at_claim},
            )

        Every line reading the product with one valuation -- one ``given``
        and one set of seeds -- reads one fold, so the lives in ``"active"``
        and in ``"disabled"`` cost one. The product is read as it stands
        when this line runs: a move declared on it afterwards does not reach
        this read.

        Args:
            af: The projected frame the product is valued on, holding every
                column its rates and values at entry read.
            state: The state whose lives the column counts.
            given: The state every life starts in -- the product's first
                state when not given -- or a column naming each policy's
                start, read with ``starts``.
            starts: With a column for ``given``, the states a policy may
                start in, each valued on its own; a policy starting in any
                other state is refused.
            time_in: For a clocked ``given``, the periods each life has
                already spent there -- months on a monthly projection: a
                whole-number column, one value per policy, or one whole
                number for every life.
            entry: For a clocked ``given``, each value it fixes on entry,
                by its ``g.at_entry`` name, one value per policy.

        Returns:
            The expected lives in ``state``, one list per policy, one value
            per boundary of its projection.

        Raises:
            ValidationError: If ``state`` or ``given`` is not a state of the
                product; ``af`` has no projection or lacks a column the
                product reads; or the seeds are missing, misplaced or of the
                wrong shape.

        """
        self._require_frame(af)
        state = self._require_state(state, parameter="state", argument=True)
        # The valuation module imports this one for its declaration types.
        from gaspatchio.multistate._fold import prepare  # noqa: PLC0415 -- import cycle

        prepared = prepare(
            af, self, given=given, starts=starts, time_in=time_in, entry=entry
        )
        fingerprint, schedule, bases = prepared.run
        # A start per policy carries no given attribute, ever (section 17.1).
        given_attr: tuple[tuple[str, AttrValue], ...] = (
            () if prepared.per_policy else (("given", prepared.spec.given),)
        )
        return emit.call(
            "state_graph.occupancy",
            prepared.operands,
            af,
            (
                ("fingerprint", fingerprint),
                ("schedule", schedule),
                ("bases", bases),
                *given_attr,
                ("state", state),
            ),
        )

    def movements(  # noqa: PLR0913 -- the move, then the valuation's members
        self,
        af: ActuarialFrame,
        src: str,
        dst: str,
        *,
        given: object = None,
        starts: Sequence[str] | None = None,
        time_in: object = None,
        entry: Mapping[str, object] | None = None,
        discount: object = None,
    ) -> ExpressionProxy:
        """Return the expected lives making a move in each period: new claims, deaths.

        When to use: an experience report, or a reconciliation to a source
        model, needs the lives moving between two states -- new claims,
        recoveries, deaths from each state, lapses -- period by period. Each
        policy is one life starting in ``given`` (the product's first state
        unless named), valued as ``g.occupancy`` values it. The answer is one
        list per policy over its boundaries: the lives moving from ``src`` to
        ``dst`` during period ``t`` at position ``t``, and 0.0 at the last
        boundary. For a clocked ``src`` it is summed over the periods in the
        state. ``('*', dst)`` counts every move into ``dst`` and ``(src, '*')``
        every move out of ``src``, summed in the order of their states.

        It is a count, not money: never discounted, and never valued by
        ``g.reserve`` or ``g.held_reserve``. It equals a payment of 1.0 on the
        move read by ``g.cashflow``, to the bit, without declaring one::

            af.new_claims = g.movements(af, "active", "disabled")
            af.deaths = g.movements(af, "*", "dead")

        Args:
            af: The projected frame the product is valued on.
            src: The state the lives leave, or ``"*"`` for any.
            dst: The state the lives enter, or ``"*"`` for any.
            given: The state every life starts in, or a column naming each
                policy's start with ``starts=``, as ``g.occupancy`` takes it.
            starts: With a start column, the states a policy may start in.
            time_in: For a clocked start, the periods each life has already
                spent there, as ``g.occupancy`` takes it.
            entry: For a clocked start, each value it fixes on entry.
            discount: Refused: a count is not discounted.

        Returns:
            The lives making the move in each period, one list per policy.

        Raises:
            ValidationError: If the product does not declare the move, both
                sides are ``"*"``, ``discount=`` is passed, or ``af``,
                ``given`` or the seeds are refused as ``g.occupancy`` refuses
                them.

        """
        self._require_frame(af, door="movements")
        if discount is not None:
            msg = (
                f"g.movements counts lives moving, which are not money, so it takes "
                f"no discount=. Value a payment on the move with g.pays(amount, "
                f"on=({src!r}, {dst!r})) and g.reserve(..., discount=...), or "
                f"discount the count yourself."
            )
            raise ValidationError(msg, parameter_name="discount")
        src, dst = self._counted_move(src, dst)
        # The valuation module imports this one for its declaration types.
        from gaspatchio.multistate._fold import prepare  # noqa: PLC0415 -- import cycle

        prepared = prepare(
            af,
            self,
            given=given,
            starts=starts,
            time_in=time_in,
            entry=entry,
            door="movements",
        )
        fingerprint, schedule, bases = prepared.run
        given_attr: tuple[tuple[str, AttrValue], ...] = (
            () if prepared.per_policy else (("given", prepared.spec.given),)
        )
        return emit.call(
            "state_graph.movements",
            prepared.operands,
            af,
            (
                ("fingerprint", fingerprint),
                ("schedule", schedule),
                ("bases", bases),
                *given_attr,
                ("src", src),
                ("dst", dst),
            ),
        )

    def _counted_move(self, src: object, dst: object) -> tuple[str, str]:
        """Return the move ``g.movements`` counts, refusing a move never made."""
        if src == WILDCARD and dst == WILDCARD:
            left, entered = self._a_move()
            msg = (
                f"g.movements(af, '{WILDCARD}', '{WILDCARD}') names no move: "
                f"'{WILDCARD}' stands for any state on one side of a move. Name "
                f"the state entered, ('{WILDCARD}', '{entered}'), or the state "
                f"left, ('{left}', '{WILDCARD}')."
            )
            raise ValidationError(msg, parameter_name="src", provided_value=src)
        if src != WILDCARD:
            src = self._require_state(src, parameter="src", argument=True)
        if dst != WILDCARD:
            dst = self._require_state(dst, parameter="dst", argument=True)
        made = [
            (edge.src, edge.dst)
            for edge in self.edges
            if src in (WILDCARD, edge.src) and dst in (WILDCARD, edge.dst)
        ]
        if made:
            return str(src), str(dst)
        call = f"g.movements(af, {src!r}, {dst!r})"
        declare = (
            f"Declare the move with g.probability({src!r}, {dst!r}, ...), or count "
            f"one the product makes."
        )
        if src == WILDCARD:
            msg = (
                f"('{WILDCARD}', {dst!r}) counts the moves into {dst!r}, but no edge "
                f"enters {dst!r}. Declare the edges into {dst!r} with "
                f"g.probability(src, {dst!r}, ...), or count one the product makes."
            )
        elif dst == WILDCARD:
            msg = (
                f"({src!r}, '{WILDCARD}') counts the moves out of {src!r}, but no "
                f"edge leaves {src!r}. Declare the edges out of {src!r} with "
                f"g.probability({src!r}, dst, ...), or count one the product makes."
            )
        else:
            out = sorted(edge.dst for edge in self.edges if edge.src == src)
            into = sorted(edge.src for edge in self.edges if edge.dst == dst)
            leaving = (
                f"Its moves out of {src!r} are to {_listed(out)}"
                if out
                else f"It declares no move out of {src!r}"
            )
            entering = (
                f"into {dst!r} from {_listed(into)}"
                if into
                else f"into {dst!r} there are none"
            )
            msg = (
                f"{call} counts a move StateGraph '{self.name}' does not declare. "
                f"{leaving}; {entering}. {declare}"
            )
        raise ValidationError(msg, parameter_name="src", provided_value=(src, dst))

    # --- valuing the product's payments -------------------------------------------

    def cashflow(  # noqa: PLR0913 -- the valuation's members, each named
        self,
        af: ActuarialFrame,
        payment: str,
        *,
        given: object = None,
        starts: Sequence[str] | None = None,
        time_in: object = None,
        entry: Mapping[str, object] | None = None,
    ) -> ExpressionProxy:
        """Return one payment stream's cashflow for each period of the projection.

        When to use: you need a ``StateGraph`` cashflow -- a benefit paid, a
        premium collected or a lump sum on death period by period -- for a
        cashflow report, a profit signature, or a check against a spreadsheet's
        cash columns. Each policy is one life starting in ``given`` (the
        product's first state unless named), and the answer is the stream's cash
        on that life's expected movements, its amount applied. Position ``t``
        holds the cash for period ``t`` whatever its timing -- a premium at the
        start of the period, a benefit at its end, a lump sum on a move -- and
        the last position, the projection's end, holds 0.0. A stream the product
        collects is negative. The cash is not discounted.

        A benefit of 100 at the end of each month on claim, on a monthly
        projection of three months, for a policy whose inception rate is 0.125
        and death rate 0.0625::

            af = af.projection.set(
                start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
            )
            g = StateGraph("ip", states=["active", "disabled", "dead"])
            g.probability("disabled", "dead", 0.25)
            g.probability("active", "disabled", af.inception)
            g.probability("active", "dead", af.death)
            g.pays(
                af.benefit, while_in="disabled", timing="end_of_period", name="benefit"
            )
            af.benefit_paid = g.cashflow(af, "benefit")
            # benefit_paid: [0.0, 12.5, 19.53125, 0.0]

        The benefit for month 1 is paid at its end, on the 0.125 lives that
        fell ill in month 0, and sits at position 1, the period it is for. A
        column discounting this cash itself discounts each stream on its own
        timing; ``g.held_reserve`` and ``g.reserve`` do so already.

        Args:
            af: The projected frame the product is valued on, holding every
                column its rates, patterns and amounts read.
            payment: The stream, by the ``name=`` its ``g.pays()`` or
                ``g.collects()`` gave it.
            given: The state every life starts in -- the product's first
                state when not given -- or a column naming each policy's
                start, read with ``starts``.
            starts: With a column for ``given``, the states a policy may
                start in, each valued on its own; a policy starting in any
                other state is refused.
            time_in: For a clocked ``given``, the periods each life has
                already spent there, as ``g.occupancy`` takes it.
            entry: For a clocked ``given``, each value it fixes on entry, by
                its ``g.at_entry`` name.

        Returns:
            The stream's cash, one list per policy, one value per boundary of
            its projection, 0.0 at the last.

        Raises:
            ValidationError: If the product declares no payment or ``payment``
                names none of its streams; the stream's amount holds a value
                per period, a length of time or bytes, is a raw Polars
                expression or reads a column ``af`` lacks; or ``af``, ``given``
                or the seeds are refused as ``g.occupancy`` refuses them.

        """
        self._require_frame(af, door="cashflow")
        self._require_payments(door="cashflow")
        name = self._stream_named(payment, argument="payment=")
        streams = [declared for declared in self.payments if declared.name == name]
        return self._valued_streams(
            af,
            "state_graph.cashflow",
            streams,
            state=None,
            given=given,
            starts=starts,
            time_in=time_in,
            entry=entry,
            discount=None,
        )

    def held_reserve(  # noqa: PLR0913 -- the reserve's members, each named
        self,
        af: ActuarialFrame,
        *,
        state: str,
        discount: object,
        given: object = None,
        starts: Sequence[str] | None = None,
        payments: Sequence[str] | None = None,
        time_in: object = None,
        entry: Mapping[str, object] | None = None,
    ) -> ExpressionProxy:
        """Return the reserve held in ``state`` at each boundary of ``af``'s projection.

        When to use: a disabled life reserve (DLR), an active life reserve
        (ALR), or any reserve held for the lives in one ``StateGraph`` state --
        the held reserve at each boundary, the value of every payment still to
        come for the lives in ``state`` there: the benefits and lump sums the
        product pays, less the premiums it collects. Each policy is one life
        starting in ``given`` (the product's first state unless named). Each
        stream is discounted on its own timing -- a premium at the start of a
        period, a benefit at its end or half way through it, a lump sum at the
        end of the period the life moves in -- and multiplied by its amount:
        the column is the paid streams, summed, less the collected ones.
        ``payments=`` values only the streams it names.

        A disability reserve on a monthly projection of three months: a
        benefit of 100 at the end of each month on claim and a premium of 10
        at the start of each month active, at 4% a year::

            af = af.projection.set(
                start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
            )
            g = StateGraph("ip", states=["active", "disabled", "dead"])
            g.probability("active", "disabled", af.inception)
            g.probability("disabled", "dead", 0.25)
            g.probability("active", "dead", af.death)
            g.pays(
                af.benefit, while_in="disabled", timing="end_of_period", name="benefit"
            )
            g.collects(
                af.premium,
                while_in="active",
                timing="beginning_of_period",
                name="premium",
            )
            af.dlr = g.held_reserve(af, state="disabled", discount=0.04)
            # dlr: [0.0, 21.773129, 19.467518, 0.0]

        The premium is collected only while active, and no life moves back
        from claim, so it holds nothing in ``"disabled"`` here; a move back to
        ``"active"`` would give it a value there, and at ``state="active"`` it
        is subtracted. The discount
        is an annual effective rate, converted on the length of a period; a
        column holding one such rate per policy, such as a statutory rate by
        issue year; or a ``Curve``, taken whole, each period discounted at
        DF(t + 1) / DF(t) so the factors multiply to the curve's own. A rate
        that differs by period is refused: pass the ``Curve`` it came from.

        An amount is read only where its stream pays. A stream that pays a
        policy nothing adds exactly 0.0 to the line, whatever the amount holds
        there: with no move back from claim, a paid-up policy holding no premium
        keeps the reserve on its claim. A missing, NaN or infinite amount on a
        policy the stream does pay stops the run, naming the stream.

        Every line valuing the product with one valuation -- one ``given``,
        one set of seeds and one discount -- reads one fold, and the lives and
        the cash read after it under the same ``given`` and seeds read that
        fold too.

        Args:
            af: The projected frame the product is valued on, holding every
                column its rates, patterns and amounts read.
            state: The state the reserve is held in.
            discount: An annual effective rate, such as ``0.04``; a column of
                one rate per policy; or a ``Curve``. ``0.0`` values the
                payments undiscounted.
            given: The state every life starts in -- the product's first
                state when not given -- or a column naming each policy's
                start, read with ``starts``.
            starts: With a column for ``given``, the states a policy may
                start in, each valued on its own; a policy starting in any
                other state is refused.
            payments: The streams to value, by name; every stream the product
                declares when not given. A stream paid a literal 1 on a move,
                with no pattern, valued with others is warned of: it may be a
                count of moves or a unit benefit, and naming the streams here
                says which.
            time_in: For a clocked ``given``, the periods each life has
                already spent there, as ``g.occupancy`` takes it.
            entry: For a clocked ``given``, each value it fixes on entry, by
                its ``g.at_entry`` name.

        Returns:
            The reserve held in ``state``, one list per policy, one value per
            boundary of its projection, 0.0 at the last.

        Raises:
            ValidationError: If ``state`` is not a state of the product; the
                product declares no payment or ``payments=`` names one it does
                not declare, names one twice, or is not a list of names;
                ``discount`` is None, at or below -1, not a finite number, a
                rate per period, or given on a weekly or daily axis; a
                stream's amount holds a value per period, a length of time or
                bytes, is a raw Polars expression or reads a column ``af``
                lacks; or ``af``, ``given`` or the seeds are refused as
                ``g.occupancy`` refuses them.

        """
        self._require_frame(af, door="held_reserve")
        state = self._require_state(state, parameter="state", argument=True)
        return self._valued_streams(
            af,
            "state_graph.held",
            self._streams(payments, door="held_reserve"),
            state=state,
            given=given,
            starts=starts,
            time_in=time_in,
            entry=entry,
            discount=_require_discount(
                discount, call=f"g.held_reserve(af, state='{state}', discount=...)"
            ),
        )

    def reserve(  # noqa: PLR0913 -- the reserve's members, each named
        self,
        af: ActuarialFrame,
        *,
        given: object,
        discount: object,
        starts: Sequence[str] | None = None,
        payments: Sequence[str] | None = None,
        time_in: object = None,
        entry: Mapping[str, object] | None = None,
    ) -> ExpressionProxy:
        """Return the value at the projection's start of the product's payments.

        When to use: a ``StateGraph`` reserve or a price struck at the valuation
        date for a life in one state -- the expected present value of the
        benefits and lump sums the product pays, less the premiums it collects,
        for one life starting in ``given``. A claim already open at valuation
        starts some periods into a clocked state: pass ``time_in=`` and
        ``entry=`` as ``g.occupancy`` takes them. The answer is one number per
        policy, and 0.0 for a policy whose projection runs no period.

        The product of ``g.held_reserve``'s example, valued for a life
        starting active::

            af = af.projection.set(
                start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
            )
            g = StateGraph("ip", states=["active", "disabled", "dead"])
            g.probability("active", "dead", af.death)
            g.probability("active", "disabled", af.inception)
            g.probability("disabled", "dead", 0.25)
            g.pays(
                af.benefit, while_in="disabled", timing="end_of_period", name="benefit"
            )
            g.collects(
                af.premium,
                while_in="active",
                timing="beginning_of_period",
                name="premium",
            )
            af.value_at_start = g.reserve(af, given="active", discount=0.04)
            # value_at_start: 7.102197

        ``given`` is named rather than left to the product's first state: a
        value at the start is a statement about the state a life starts in.
        The discount is ``g.held_reserve``'s, in the same three forms.

        Args:
            af: The projected frame the product is valued on, holding every
                column its rates, patterns and amounts read.
            given: The state the life starts in, or a column naming each
                policy's start, read with ``starts``.
            starts: With a column for ``given``, the states a policy may
                start in, each valued on its own.
            discount: An annual effective rate, such as ``0.04``; a column of
                one rate per policy; or a ``Curve``. ``0.0`` values the
                payments undiscounted.
            payments: The streams to value, by name; every stream the product
                declares when not given, with the warning
                ``g.held_reserve`` gives for a stream paid 1 on a move.
            time_in: For a clocked ``given``, the periods each life has
                already spent there, as ``g.occupancy`` takes it.
            entry: For a clocked ``given``, each value it fixes on entry, by
                its ``g.at_entry`` name.

        Returns:
            The value at the start, one number per policy.

        Raises:
            ValidationError: As ``g.held_reserve`` refuses its arguments, and
                if ``given`` is not a state of the product.

        """
        self._require_frame(af, door="reserve")
        if isinstance(given, str) or given is None:
            given = self._require_state(given, parameter="given", argument=True)
            call = f"g.reserve(af, given={given!r}, discount=...)"
        else:
            call = "g.reserve(af, given=..., starts=..., discount=...)"
        return self._valued_streams(
            af,
            "state_graph.value0",
            self._streams(payments, door="reserve"),
            state=None,
            given=given,
            starts=starts,
            time_in=time_in,
            entry=entry,
            discount=_require_discount(discount, call=call),
        )

    def grid(self, af: ActuarialFrame, *, of: str) -> pl.DataFrame:
        """Return the grid of cells behind one answer for one policy, one row each.

        When to use: reconciling a ``StateGraph`` reserve, such as a disabled
        life reserve, to a reference model that shows its working as a grid
        or triangle -- lives and values by months on claim -- or checking a
        total that looks right when a select table is suspect.
        The answer a column holds is a sum over cells: the lives in each
        state, period and periods in the state, each valued at the rates the
        fold read there. ``g.grid`` lays that sum out so each cell can be
        checked.

        ``of=`` names a column a line of this product assigned from
        ``g.occupancy``, ``g.cashflow``, ``g.held_reserve`` or ``g.reserve``;
        where the lives start, their seeds, the discount and the streams are
        read off that line, never given twice. ``af`` holds one row -- one
        policy, under one scenario on a frame with a scenario axis. Run the
        model on that policy's model point alone, with a ``model`` that
        returns ``g`` beside the frame: ``af, g = model(ActuarialFrame(
        mp.filter(pl.col("policy_id") == 42)))``. ``af.filter(af.policy_id ==
        42)`` works too, but narrows ``af`` itself, and a filter written after
        the model has run still folds the whole book first. Ask before a
        ``select`` or ``drop`` trims the answer's inputs.

        The grid has one row per cell a life can reach, sorted by period,
        then state as declared, then periods in the state, then ``from_start``:

        - ``period``, ``state``, ``periods_in_state`` -- null for a state
          with no clock -- and ``pooled``, true where ``periods_in_state`` is
          ``ultimate_after`` or more: the pooled rung, which holds every life
          that long or longer in.
        - ``from_start``: true for the life's starting cohort, a life already
          in a clocked ``given`` state at the start (``time_in=``).
        - ``lives``: the expected lives in the cell at the start of the
          period.
        - ``rate__{src}__{dst}``, one per move: the probability the fold
          used in the cell, an intensity converted; null on another state's
          rows and at the last boundary, where nothing moves.
        - ``stay``, for a ``lives="staying"`` stream: the share of the
          cell's lives still in its state at the period's end.
        - ``entry__{name}``, one per ``g.at_entry`` value: the value fixed
          when the cell's lives entered (on a pooled rung, the latest
          entry's); null on other states' rows.
        - ``cashflow``, for a ``g.cashflow`` answer: the cell's share of the
          period's cash.
        - ``value__{stream}``, one per stream the answer values, then
          ``value_net`` (paid less collected) and ``reserve`` (``lives *
          value_net``), for a ``g.held_reserve`` or ``g.reserve`` answer: the
          value per life at the start of the period, its amount applied.

        A life already on claim at valuation is its own cohort, as it is in
        the fold, shown at its own periods on claim with its own rates, values
        at entry and values. On a pooled rung, which the claims opened since
        can reach too, each keeps its own row, so ``reserve`` is ``lives *
        value_net`` on every row; only a held reserve's own state's rows sum
        to it. Before the table is handed back it is summed to the column --
        the lives, cash or reserve in each period, or the value at the
        starting cell -- and a table that does not tie out is never shown.

        The disability reserve of ``g.held_reserve``'s example, for its one
        policy::

            af.dlr = g.held_reserve(af, state="disabled", discount=0.04)
            cells = g.grid(af, of="dlr")
            cells.filter(pl.col("state") == "disabled").select(
                "period", "lives", "value__benefit", "reserve"
            )
            # period  lives      value__benefit  reserve
            # 1       0.125      174.185034      21.773129
            # 2       0.1953125  99.673694       19.467518
            # 3       0.229004   0.0             0.0

        Summed by period, ``reserve`` is ``dlr``: ``[0.0, 21.773129,
        19.467518, 0.0]``; no life is on claim at the start.

        The grid's cells come from the Polars fold, the same one that answers the
        column, on a frame bound for any engine. They are computed on the
        spot and recorded nowhere: asking changes neither ``fingerprint()``
        nor the frame. One row's grid is not bounded by the batch budget: a
        clocked state on the full grid over ``T`` periods has ``(T+1)(T+2)/2``
        cells -- 115,921 for 40 years monthly -- and one pooled at ``K``
        ``(T+1)(K+1)``.

        Args:
            af: The frame holding the answer, filtered to one row.
            of: The name of the column the answer was assigned to.

        Returns:
            One row per reached cell, in the columns above.

        Raises:
            ValidationError: If ``af`` is not a frame or holds other than one
                row, naming how many; ``of`` names no column this product's
                doors assigned -- data, a column built from an answer, or
                another product's answer; a column the answer reads was
                dropped, or written again after it was valued.
            RuntimeError: If the cells do not sum to the column, which they
                are folded to do.

        """
        # The cells module imports this one for its declaration types.
        from gaspatchio.multistate._grid import _cells_behind  # noqa: PLC0415 -- cycle

        return _cells_behind(self, af, of)

    def _unit_read(  # noqa: PLR0913 -- the call's members, each named
        self,
        af: ActuarialFrame,
        identifier: str,
        *,
        payment: str,
        state: str | None = None,
        given: object = None,
        starts: Sequence[str] | None = None,
        time_in: object = None,
        entry: Mapping[str, object] | None = None,
        discount: object = None,
    ) -> ExpressionProxy:
        """Return one stream's read at an amount of 1, the call a line multiplies.

        For the conformance kit, which publishes each call on its own: a model
        writes ``g.cashflow``, ``g.held_reserve`` or ``g.reserve``, whose line
        multiplies this call by the stream's amount.
        """
        door = STATE_GRAPH_DOORS[identifier]
        self._require_frame(af, door=door)
        self._require_payments(door=door)
        name = self._stream_named(payment, argument="payment=")
        if state is not None:
            state = self._require_state(state, parameter="state", argument=True)
        if identifier in DISCOUNTED_READS:
            discount = _require_discount(discount, call=f"g.{door}(af, discount=...)")
        prepared = self._valuing(
            af,
            given=given,
            starts=starts,
            time_in=time_in,
            entry=entry,
            discount=discount if identifier in DISCOUNTED_READS else None,
            door=door,
        )
        call = _unit_call(prepared, identifier, payment=name, state=state)
        return emit.call(call.name, call.args, af, call.attrs)

    def _valued_streams(  # noqa: PLR0913 -- one valuation's members, each named
        self,
        af: ActuarialFrame,
        identifier: str,
        streams: Sequence[PaymentSpec],
        *,
        state: str | None,
        given: object,
        time_in: object,
        entry: Mapping[str, object] | None,
        discount: object,
        starts: Sequence[str] | None = None,
    ) -> ExpressionProxy:
        """Return each stream's amount times its read, paid less collected."""
        self._check_amounts(af, streams)
        prepared = self._valuing(
            af,
            given=given,
            starts=starts,
            time_in=time_in,
            entry=entry,
            discount=discount,
            door=STATE_GRAPH_DOORS[identifier],
        )
        return _recombined(
            af,
            [
                (
                    stream,
                    _unit_call(prepared, identifier, payment=stream.name, state=state),
                )
                for stream in streams
            ],
        )

    def _valuing(  # noqa: PLR0913 -- every member of a valuation, as each door passes it
        self,
        af: ActuarialFrame,
        *,
        given: object,
        time_in: object,
        entry: Mapping[str, object] | None,
        discount: object,
        starts: Sequence[str] | None = None,
        door: str = "occupancy",
    ) -> Prepared:
        """Check one valuation of the product on ``af`` and lay it out for the fold."""
        # The valuation module imports this one for its declaration types.
        from gaspatchio.multistate._fold import prepare  # noqa: PLC0415 -- import cycle

        return prepare(
            af,
            self,
            given=given,
            starts=starts,
            time_in=time_in,
            entry=entry,
            discount=discount,
            door=door,
        )

    def _require_payments(self, *, door: str) -> None:
        """Refuse a line valuing payments of a product that declares none."""
        if self.payments:
            return
        msg = (
            f"StateGraph '{self.name}' declares no payment, so g.{door}(...) has "
            f"nothing to value. Declare what the product pays with g.pays(amount, "
            f"while_in=..., timing=..., name=...) or on=(src, dst), and what it "
            f"collects with g.collects(...); g.occupancy(af, state=...) values "
            f"the lives alone."
        )
        raise ValidationError(msg, parameter_name="payments")

    def _stream_named(self, name: object, *, argument: str) -> str:
        """Return ``name``, or refuse it naming the streams the product declares.

        ``argument`` is the keyword the name was passed by, as written:
        ``payment=`` or ``payments=``.
        """
        streams = sorted(payment.name for payment in self.payments)
        if isinstance(name, str) and name in streams:
            return name
        known = ", ".join(f"'{stream}'" for stream in streams)
        parameter = argument.removesuffix("=")
        if not isinstance(name, str):
            msg = (
                f"{argument} names a payment stream by the name= its g.pays() or "
                f"g.collects() gave it, as text; got {_a_value_of_type(name)}. "
                f"StateGraph '{self.name}' declares {known}."
            )
            raise ValidationError(
                msg,
                parameter_name=parameter,
                provided_value=name,
                valid_options=streams,
            )
        near = get_close_matches(name, streams, n=1, cutoff=0.6)
        hint = f" — did you mean '{near[0]}'?" if near else "."
        msg = (
            f"{argument} names {name!r}, which is no payment stream of StateGraph "
            f"'{self.name}'{hint} Its streams are {known}, each named by name= "
            f"where g.pays() or g.collects() declared it. Fix the spelling, or "
            f"declare the stream first."
        )
        raise ValidationError(
            msg, parameter_name=parameter, provided_value=name, valid_options=streams
        )

    def _streams(self, chosen: object, *, door: str) -> list[PaymentSpec]:
        """Return the streams a line values, by name: those ``payments=`` names, or all.

        By name is the order the product's payload writes its payments in, so
        two declarations in two line orders write one line.
        """
        self._require_payments(door=door)
        declared = {payment.name: payment for payment in self.payments}
        if chosen is None:
            self._warn_of_a_unit_stream_valued_with_others(door=door)
        names = list(declared) if chosen is None else self._names_chosen(chosen)
        return [declared[name] for name in sorted(names)]

    def _warn_of_a_unit_stream_valued_with_others(self, *, door: str) -> None:
        """Warn when a reserve of every stream adds a stream paid 1 on a move to others.

        A stream paid exactly 1 on a move, with no pattern, is either a count
        of the lives making it -- new claims, deaths from claim, read back
        with ``g.cashflow`` -- or a unit benefit, the textbook assurance
        factor. Valued alone it is valued as asked. Valued with the product's
        other streams, a count would enter the reserve as money, and nothing
        at declaration says which it is, so the line is told and asked to say
        so in ``payments=``. Nothing is refused and the value is unchanged.
        Only a literal amount is seen: a column holding 1.0 for every policy
        is not.
        """
        if len(self.payments) < 2:  # noqa: PLR2004 -- the unit stream and one other
            return
        units = [payment for payment in self.payments if _pays_one_on_a_move(payment)]
        if not units:
            return
        named = ", ".join(
            f"'{payment.name}' (g.{_verb(payment)}(1.0, on=('{payment.on[0]}', "
            f"'{payment.on[1]}')))"
            for payment in units
            if payment.on is not None
        )
        unit_names = {payment.name for payment in units}
        others = sorted(
            payment.name for payment in self.payments if payment.name not in unit_names
        )
        every = sorted(payment.name for payment in self.payments)
        one = len(units) == 1
        stream, verb = ("stream", "is") if one else ("streams", "are")
        if others:
            counts = "it is a count" if one else "they are counts"
            choices = f"payments={others!r} if {counts}, "
        else:
            choices = ""
        benefits = "it is a benefit" if one else "they are benefits"
        message = (
            f"g.{door}() was given no payments=, so {stream} {named} {verb} "
            f"valued with the product's other streams. A stream paid 1 on a move "
            f"may be a count of the lives making it or a unit benefit. Say which "
            f"by naming the streams to value in payments=: {choices}"
            f"payments={every!r} if {benefits}."
        )
        first = next((payment.on for payment in units if payment.on is not None), None)
        if first is not None:
            message += (
                f" To count the lives making a move, read g.movements(af, "
                f"'{first[0]}', '{first[1]}') instead; it is never valued."
            )
        warn(message)

    def _names_chosen(self, chosen: object) -> list[str]:
        """Return the names ``payments=`` passes, each the product's and each once."""
        example = f"payments=['{min(payment.name for payment in self.payments)}']"
        if isinstance(chosen, str):
            msg = (
                f"payments= is a list of the streams to value, and got the name "
                f"{chosen!r} on its own. Pass payments=[{chosen!r}]."
            )
            raise ValidationError(msg, parameter_name="payments", provided_value=chosen)
        if not isinstance(chosen, Iterable):
            msg = (
                f"payments= is a list of the streams to value, such as {example}; "
                f"got {_a_value_of_type(chosen)}."
            )
            raise ValidationError(msg, parameter_name="payments", provided_value=chosen)
        names = [self._stream_named(name, argument="payments=") for name in chosen]
        if not names:
            msg = (
                f"payments=[] names no stream, so the line would value nothing. "
                f"Leave payments= out to value every stream StateGraph "
                f"'{self.name}' declares, or name the ones to value, such as "
                f"{example}."
            )
            raise ValidationError(msg, parameter_name="payments")
        twice = next((name for name in names if names.count(name) > 1), None)
        if twice is not None:
            msg = (
                f"payments= names '{twice}' twice, and each stream is valued once. "
                f"Name it once."
            )
            raise ValidationError(msg, parameter_name="payments", provided_value=twice)
        return names

    def _check_amounts(
        self, af: ActuarialFrame, streams: Sequence[PaymentSpec]
    ) -> None:
        """Refuse an amount the line cannot multiply its stream by, naming the stream.

        An amount is one value per policy, written with gaspatchio's
        operations on columns ``af`` holds: the line writes it into its own
        formula, beside the stream's read.
        """
        context = LoweringContext(frame=af)
        for payment in streams:
            declared = f"the amount of g.{_verb(payment)}(..., name='{payment.name}')"
            fragment = next(
                (
                    part
                    for part in walk(payment.amount)
                    if isinstance(part, EngineNative)
                ),
                None,
            )
            if fragment is not None:
                shown = textwrap.shorten(fragment.text, width=80, placeholder=" ...")
                msg = (
                    f"{declared} is a raw {fragment.engine} expression, {shown}. "
                    f"The line valuing the product writes each amount into its own "
                    f"formula, and the format records a raw expression only by the "
                    f"engine's display of it. Write the amount with gaspatchio's "
                    f"operations on the frame's columns -- af.monthly_benefit "
                    f"rather than pl.col('monthly_benefit') -- or store it as a "
                    f"column of the frame first{_from_a_column(fragment)} -- "
                    f"af.<name> = <the expression> -- and declare the payment with "
                    f"af.<name>."
                )
                raise ValidationError(msg, parameter_name="amount")
            missing = [
                name for name in col_refs(payment.amount) if name not in af.schema
            ]
            if missing:
                column = _spelled_column(missing[0])
                msg = (
                    f"{declared} reads {column}, which this frame does not have. "
                    f"Add {column} to the frame first, or value the product on the "
                    f"frame its payments were declared on."
                )
                raise ValidationError(
                    msg, parameter_name="amount", provided_value=missing[0]
                )
            dtype = context.dtype_of_expr(lower_polars(payment.amount, context))
            if dtype is not None and dtype.is_nested():
                held = (
                    "a value per period"
                    if isinstance(dtype, pl.List)
                    else "several values for each policy"
                )
                msg = (
                    f"{declared} holds {held}, and an amount is one "
                    f"value per policy: the line multiplies the stream's value by "
                    f"it, and a held reserve or a value at the start already "
                    f"gathers every later period, so an amount that changes with "
                    f"the period would be applied to periods it does not belong "
                    f"to. Put the part that changes with the period into the "
                    f"stream's pattern=, read period by period, and keep the "
                    f"amount one value per policy, such as af.monthly_benefit."
                )
                raise ValidationError(msg, parameter_name="amount")
            self._refuse_an_amount_of_no_number(dtype, declared)

    @staticmethod
    def _refuse_an_amount_of_no_number(
        dtype: pl.DataType | None, declared: str
    ) -> None:
        """Refuse an amount a line would read as a number it does not hold.

        A duration times a value at the start is a count of its time unit,
        which reads as a plausible reserve. Bytes and objects reach the engine's
        own refusal, which prints the valuation's hidden names, and so does
        arithmetic on them, which the probe types as ``Unknown``: no number
        types that way, because the frame's arithmetic answers one. A date and
        text are refused here too, by the stream, rather than where the line
        multiplies them, which names neither the stream nor its declaration.
        """
        if dtype == pl.Duration:
            msg = (
                f"{declared} holds a length of time, and an amount is a number: "
                f"read as one, the stream would be valued in the column's own "
                f"time unit. Store the count in the unit you mean as a column of "
                f"the frame first -- af.<name> = "
                f"<the amount>.polars_native().dt.total_days(), or "
                f".dt.total_hours() or .dt.total_seconds() -- and declare the "
                f"payment with af.<name>."
            )
            raise ValidationError(msg, parameter_name="amount")
        if dtype == pl.Time:
            held = "a time of day"
        elif dtype is not None and dtype.is_temporal():
            held = "a date"
        elif dtype == pl.String or isinstance(dtype, pl.Categorical | pl.Enum):
            held = "text"
        elif dtype == pl.Binary:
            held = "bytes"
        elif dtype in {pl.Object, pl.Unknown}:
            held = "no number"
        else:
            return
        msg = (
            f"{declared} holds {held}, and an amount is a number. Store the "
            f"number you mean as a column of the frame first -- "
            f"af.<name> = <the number> -- and declare the payment with "
            f"af.<name>."
        )
        raise ValidationError(msg, parameter_name="amount")

    # --- identity -----------------------------------------------------------------

    def fingerprint(self) -> str:
        """Return ``sha256:<hex>`` identifying the product's logic on any machine.

        When to use: telling two declarations apart, such as naming the
        product in a run record. The stamp moves when the name, a state, a
        clock, a move or its rate, a value at entry, or a payment's name,
        sign, timing, move or pattern changes, and stays put when only the
        order of the ``g.*`` declaring lines changes. A frame line between
        them that changes the kind of a column a key reads can move it: each
        ``g.*`` line reads the column as it stands where that line is
        written. It hashes the canonical form of the product's trees, never a
        file path or an install, so two machines declaring one product reach
        one fingerprint. Those trees hold no raw
        engine expression -- declaring one is refused -- which is what lets
        the fingerprint identify every rate by its own operations rather than
        by an engine's display text. A flag key read off a clock is identified
        as the record writes it, ``key * 1.0``.

        It is the product's logic, not its data. A table re-sourced under the
        same name leaves it, while each lookup in the product still names the
        version of the table it reads, by that table's own fingerprint, unless
        a flag key's table no longer holds 0 and 1 and cannot be valued; a
        payment's amount, which multiplies the stream outside the product,
        never enters it. The graph is validated first.
        """
        from gaspatchio.multistate._compile import (  # noqa: PLC0415 -- import cycle
            compile_product,
        )

        return compile_product(self).fingerprint

    # --- shared checks -------------------------------------------------------------

    def _require_state(
        self, state: object, *, parameter: str, argument: bool = False
    ) -> str:
        """Return ``state``, or refuse it naming the states the graph declares.

        ``argument`` names the state as the keyword it was passed as --
        ``given='retired'`` -- for a call whose own argument the model wrote.
        """
        if isinstance(state, str) and state in self.states:
            return state
        known = ", ".join(f"'{s}'" for s in self.states)
        near = (
            get_close_matches(state, self.states, n=1, cutoff=0.6)
            if isinstance(state, str)
            else []
        )
        if argument:
            hint = f" — did you mean {parameter}='{near[0]}'?" if near else "."
            msg = (
                f"{parameter}={state!r} names no state of StateGraph "
                f"'{self.name}'{hint} Its states are {known}. Fix the spelling, "
                f"or add the state to states=[...] where the graph is created."
            )
        else:
            hint = f" — did you mean '{near[0]}'?" if near else "."
            msg = (
                f"unknown state {state!r}{hint} StateGraph '{self.name}' declares "
                f"the states {known}. Fix the spelling, or add the state to "
                f"states=[...] where the graph is created."
            )
        raise ValidationError(
            msg,
            parameter_name=parameter,
            provided_value=state,
            valid_options=list(self.states),
        )

    def _require_frame(self, af: object, *, door: str = "occupancy") -> None:
        """Refuse an ``af`` that is not a frame, naming what was passed in its place.

        ``door`` is the method the line called, whose call the move writes.
        """
        # The frame imports the expression layer this module builds on.
        from gaspatchio.frame.base import ActuarialFrame  # noqa: PLC0415 -- cycle

        if isinstance(af, ActuarialFrame):
            return
        if isinstance(af, (pl.DataFrame, pl.LazyFrame)):
            given = "a Polars frame"
            move = (
                "Wrap it as ActuarialFrame(...), set its projection with "
                "af.projection.set(...), and pass that"
            )
        elif isinstance(
            af, (ColumnProxy, ExpressionProxy, ConditionExpression, pl.Expr)
        ):
            given = "a column or an expression"
            move = (
                "Pass the frame itself, the one whose columns the product's rates "
                f"read: {DOOR_CALLS[door]}"
            )
        else:
            given = _a_value_of_type(af)
            move = "Pass the projected frame the product's rates are columns of"
        msg = (
            f"StateGraph '{self.name}' is valued on a projected frame, passed as "
            f"af=, and af= was given {given}. {move}."
        )
        raise ValidationError(
            msg, parameter_name="af", provided_value=type(af).__name__
        )

    def _require_clocked(self, state: str, *, use: str) -> str:
        state = self._require_state(state, parameter="state")
        if state not in self.clocks:
            raise ValidationError(
                _no_clock_message(state, use=use),
                parameter_name="state",
                provided_value=state,
                valid_options=list(self.clocks),
            )
        return state

    def _leaves(self, node: OpNode) -> tuple[TimeIn | AtEntry, ...]:
        """Return the clock values ``node`` reads; refuse one not issued here."""
        leaves = cell_leaves(node)
        for leaf in leaves:
            if isinstance(leaf, TimeIn) and leaf.state not in self.clocks:
                self._require_state(leaf.state, parameter="expr")
                raise ValidationError(
                    _no_clock_message(
                        leaf.state, use=f"reading g.time_in('{leaf.state}')"
                    ),
                    parameter_name="expr",
                    provided_value=leaf.state,
                )
            if isinstance(leaf, AtEntry) and leaf.name not in self.entries:
                msg = (
                    f"at_entry('{leaf.name}') is a value fixed on entry to a "
                    f"state, but StateGraph '{self.name}' declares none named "
                    f"'{leaf.name}'. Declare it on this graph with "
                    f"g.at_entry(state, expr, name='{leaf.name}') and use what "
                    f"that returns."
                )
                raise ValidationError(
                    msg, parameter_name="expr", provided_value=leaf.name
                )
        return leaves

    def _leaf_state(self, leaf: TimeIn | AtEntry) -> str:
        if isinstance(leaf, TimeIn):
            return leaf.state
        return self.entries[leaf.name].state

    def _describe_leaf(self, leaf: TimeIn | AtEntry) -> str:
        if isinstance(leaf, TimeIn):
            return (
                f"g.time_in('{leaf.state}'), the periods a life has spent in "
                f"'{leaf.state}'"
            )
        entry = self.entries[leaf.name]
        return (
            f"g.at_entry('{entry.state}', ..., name='{entry.name}'), a value fixed "
            f"when a life enters '{entry.state}'"
        )

    def _check_placement(self, node: OpNode, *, state: str | None, where: str) -> None:
        """Refuse a clock value in ``node`` of a state other than ``state``."""
        for leaf in self._leaves(node):
            owner = self._leaf_state(leaf)
            if owner == state:
                continue
            msg = (
                f"{where} reads {self._describe_leaf(leaf)}. That value exists "
                f"only for lives in '{owner}', so it can be used only in the edges "
                f"out of '{owner}' and in the payments made while in it; "
                f"{where} belongs to '{state}'. Key it on a value every life in "
                f"'{state}' has, such as attained age."
            )
            raise ValidationError(msg, parameter_name="expr")

    def _check_on_the_grid(self, node: OpNode, *, state: str, where: str) -> None:
        """Refuse an operation in ``node`` that has no meaning on one cell.

        A rate out of a clocked state, or the pattern of a payment made while
        in one, is evaluated cell by cell on that state's periods-in-state
        grid, whether or not it reads the clock, so only the operations
        section 11.1 marks as acting on one value mean anything there
        (section 17).
        """
        for current in walk(node):
            what = _off_one_cell(current)
            if what is None:
                continue
            msg = (
                f"{where} {what}. It is evaluated on the periods-in-state grid "
                f"of '{state}', one cell per projection period and periods in "
                f"'{state}', where an operation that reads another value -- the "
                f"previous period, a running total, a policy's mean -- has no "
                f"single meaning. Build that part as a column of the frame "
                f"first{_from_a_column(current)}, and read the column in "
                f"{where}."
            )
            raise ValidationError(msg, parameter_name="expr")

    def _check_trees_on_a_new_grid(self, state: str) -> None:
        """Hold the trees already declared out of and in ``state`` to its grid."""
        for edge in self.edges:
            if edge.src == state:
                self._check_on_the_grid(
                    edge.rate,
                    state=state,
                    where=f"the rate on the edge '{edge.src}' -> '{edge.dst}'",
                )
        for payment in self.payments:
            if payment.while_in == state and payment.pattern is not None:
                self._check_on_the_grid(
                    payment.pattern,
                    state=state,
                    where=f"the pattern of g.{_verb(payment)}(while_in='{state}')",
                )


def _verb(payment: PaymentSpec) -> str:
    """Return the declaring call's name for ``payment``: ``pays`` or ``collects``."""
    return "pays" if payment.sign > 0 else "collects"


def _pays_one_on_a_move(payment: PaymentSpec) -> bool:
    """Return whether ``payment`` is paid a literal 1 on a move, with no pattern.

    A number passed as an amount is held as a float literal, so ``1`` and
    ``1.0`` are the one case. A column of ones, or any expression, is not a
    literal and is not seen; a pattern says the stream carries its own amount.
    """
    if payment.on is None or payment.pattern is not None:
        return False
    if not isinstance(payment.amount, Lit):
        return False
    value = payment.amount.value
    return isinstance(value, float) and value == 1.0


def _require_discount(discount: object, *, call: str) -> object:
    """Return ``discount``, refusing None: a reserve is valued at a discount."""
    if discount is not None:
        return discount
    msg = (
        f"{call} values the payments at a discount, and discount= is None. Pass "
        f"an annual effective rate, such as discount=0.04; a column holding one "
        f"rate per policy, such as discount=af.valuation_rate; or a Curve, taken "
        f"whole. discount=0.0 values the payments undiscounted."
    )
    raise ValidationError(msg, parameter_name="discount")


def _unit_call(
    prepared: Prepared, identifier: str, *, payment: str, state: str | None
) -> Call:
    """Return the call reading one stream of the valuation ``prepared`` lays out.

    The attributes in the design's order -- the run, where the lives start,
    the state a reserve is held in, the stream -- and the seeds as operands,
    with the discount after them for a held reserve or a value at the start.

    Raises:
        RuntimeError: If a held reserve arrives with no state, or a discounted
            read with no discount: the doors refuse both before they lay the
            valuation out.

    """
    fingerprint, schedule, bases = prepared.run
    attrs: list[tuple[str, AttrValue]] = [
        ("fingerprint", fingerprint),
        ("schedule", schedule),
        ("bases", bases),
    ]
    if not prepared.per_policy:
        # A start per policy carries no given attribute, ever (section 17.1).
        attrs.append(("given", prepared.spec.given))
    if identifier == "state_graph.held":
        if state is None:
            msg = (
                "internal invariant violation: a held reserve was read with no "
                "state. g.held_reserve refuses that before it lays the valuation "
                "out."
            )
            raise RuntimeError(msg)
        attrs.append(("state", state))
    attrs.append(("payment", payment))
    operands: tuple[OpNode, ...] = prepared.operands
    if identifier in DISCOUNTED_READS:
        if prepared.discount is None:
            msg = (
                f"internal invariant violation: {identifier} was laid out with no "
                f"discount. g.held_reserve and g.reserve refuse discount=None "
                f"before they lay the valuation out."
            )
            raise RuntimeError(msg)
        operands = (*operands, prepared.discount)
    return emit.call_node(identifier, operands, tuple(attrs))


def _recombined(
    af: ActuarialFrame, reads: Sequence[tuple[PaymentSpec, Call]]
) -> ExpressionProxy:
    """Return each stream's amount times its read: paid summed, collected subtracted.

    In the order ``reads`` holds them, which is the payload's, by name. A
    collected stream is subtracted from what the paid streams sum to, never
    multiplied by minus one, so a stream valued at 0.0 stays 0.0 in the
    column; a line valuing only what the product collects subtracts it from
    0.0. Each ``mul`` reads its amount only where its read is not 0.0
    (section 17.2): a stream that pays a policy nothing adds exactly 0.0 to
    the line, whatever the amount holds there, which the lowering sees to.
    """
    paid = [emit.binary("mul", s.amount, call, af) for s, call in reads if s.sign > 0]
    collected = [
        emit.binary("mul", s.amount, call, af) for s, call in reads if s.sign < 0
    ]
    total = paid[0] if paid else emit.binary("sub", 0.0, collected.pop(0), af)
    for term in paid[1:]:
        total = emit.binary("add", total, term, af)
    for term in collected:
        total = emit.binary("sub", total, term, af)
    return total


def _off_one_cell(node: OpNode) -> str | None:
    """Say what ``node`` does that one cell of a grid cannot, or ``None``.

    Only what is known to act on one value passes: an operation section 11.1
    marks so, a column, a constant, a when, the clock's own values, and the
    stay a payment to the lives staying is paid on (a value of the cell). An
    escape hatch's text is opaque, and a node of a kind this test does not
    know is not trusted either; each is refused as reading across periods.
    The fold repeats this test for a rate out of a state with no clock
    (``state_graph_fold._acts_on_one_value``): keep the two in step.
    """
    what: str | None = None
    match node:
        case Call(name=name) if name in _ONE_VALUE:
            pass
        case BinOp(op=op) if op in _ONE_VALUE:
            pass
        case Col() | Lit() | WhenThen() | TimeIn() | AtEntry() | Stay():
            pass
        case Call(name=name):
            what = (
                f"uses {name!r}, which section 11.1 does not mark as acting on "
                f"one value"
            )
        case BinOp(op=op):
            what = (
                f"uses the operator {op!r}, which section 11.1 does not mark as "
                f"acting on one value"
            )
        case State(name=name):
            what = f"reads the rollforward state {name!r}, which is no cell's value"
        case EngineNative(engine=engine):
            what = (
                f"holds a raw {engine} expression, whose text section 11.1 cannot "
                f"mark as acting on one value"
            )
        case _:
            what = "holds a part section 11.1 does not mark as acting on one value"
    return what


def _from_a_column(node: OpNode) -> str:
    """Return ``, from af.<column>`` for the first column ``node`` reads directly."""
    match node:
        case Call(args=args):
            operands: tuple[OpNode, ...] = args
        case BinOp(left=left, right=right):
            operands = (left, right)
        case EngineNative(deps=deps):
            return f", from {_spelled_column(deps[0])}" if deps else ""
        case _:
            return ""
    for operand in operands:
        if isinstance(operand, Col):
            return f", from {_spelled_column(operand.name)}"
    return ""


def _spelled_column(name: str) -> str:
    """Return how a model names the column ``name``: ``af.name`` or ``af['name']``."""
    if name.isidentifier() and not keyword.iskeyword(name):
        return f"af.{name}"
    return f"af[{name!r}]"


def _checked_states(graph: str, states: object) -> tuple[str, ...]:
    """Return the state names as a tuple, refusing a short, repeated or odd list."""
    if isinstance(states, str | bytes) or not isinstance(states, Iterable):
        msg = (
            f"StateGraph '{graph}': states= takes a list of state names, such as "
            f"states=['active', 'disabled', 'dead']; got {states!r}."
        )
        raise ValidationError(msg, parameter_name="states", provided_value=states)
    names = tuple(states)
    if len(names) < _MIN_STATES:
        msg = (
            f"StateGraph '{graph}' needs at least two states, such as "
            f"states=['active', 'dead']: a product held in one state has no move "
            f"to value, and is written with ordinary columns."
        )
        raise ValidationError(msg, parameter_name="states", provided_value=states)
    for state in names:
        if not isinstance(state, str) or not state:
            msg = (
                f"StateGraph '{graph}': each state is named by a non-empty "
                f"string; got {state!r}."
            )
            raise ValidationError(msg, parameter_name="states", provided_value=state)
        if state == WILDCARD:
            msg = (
                f"StateGraph '{graph}': '{WILDCARD}' is reserved — in "
                f"on=('{WILDCARD}', dst) it means a move into dst from any state, "
                f"and in on=(src, '{WILDCARD}') a move out of src to any state — "
                f"so it cannot name a state."
            )
            raise ValidationError(msg, parameter_name="states", provided_value=state)
    repeated = sorted({state for state in names if names.count(state) > 1})
    if repeated:
        named = ", ".join(f"'{state}'" for state in repeated)
        msg = (
            f"StateGraph '{graph}' lists {named} more than once; declare each "
            f"state once."
        )
        raise ValidationError(msg, parameter_name="states", provided_value=states)
    return names


def _check_ultimate_after(state: str, ultimate_after: object) -> int:
    """Return a select period as an ``int``: a positive whole number of periods.

    Any whole number is taken, a numpy one included -- a basis read with
    ``to_numpy()`` or pandas gives one -- and kept as the ``int`` it equals,
    so the product's fingerprint is the one ``ultimate_after=24`` gives. A
    flag is refused, though Python counts it a whole number, and so is a K
    whose ``K + 1`` -- where the fold starts counting past the rung -- is past
    the largest whole number it holds: no projection runs that far.
    """
    if isinstance(ultimate_after, bool) or not isinstance(
        ultimate_after, numbers.Integral
    ):
        msg = (
            f"g.clock('{state}', ultimate_after={ultimate_after!r}): ultimate_after "
            f"is a whole number of periods, such as ultimate_after=24, or None for "
            f"the full grid."
        )
        raise ValidationError(
            msg, parameter_name="ultimate_after", provided_value=ultimate_after
        )
    periods = int(ultimate_after)
    if periods < 1:
        msg = (
            f"g.clock('{state}', ultimate_after={periods}): ultimate_after=K "
            f"pools every life K or more periods into '{state}' on one rung, so "
            f"K = {periods} would pool them from the period they enter — "
            f"a state with no clock at all. Either drop g.clock('{state}') if "
            f"nothing out of '{state}' depends on the periods in it, or give a "
            f"positive K: the period from which rates and payments stop depending "
            f"on it (ultimate_after=24 pools periods 24 and up, months 24 and up "
            f"on a monthly projection)."
        )
        raise ValidationError(
            msg, parameter_name="ultimate_after", provided_value=ultimate_after
        )
    if periods >= I64_MAX:
        msg = (
            f"g.clock('{state}', ultimate_after={periods}): ultimate_after=K "
            f"pools every life K or more periods into '{state}' on one rung, and "
            f"K = {periods} is past every count of periods the fold holds: it "
            f"counts the periods past the rung from K + 1, and the largest whole "
            f"number it holds is {I64_MAX:,}. No projection runs that many "
            f"periods, so no life would reach the rung: write "
            f"g.clock('{state}', ultimate_after=None) for the full grid, which "
            f"values the same, or give K as the period from which the rates and "
            f"payments stop depending on the periods in '{state}'."
        )
        raise ValidationError(
            msg, parameter_name="ultimate_after", provided_value=ultimate_after
        )
    return periods


def _check_timing(timing: object, *, call: str, state: str) -> Timing:
    """Return the payment timing, refusing a missing or unknown one."""
    if timing == "beginning_of_period":
        return "beginning_of_period"
    if timing == "end_of_period":
        return "end_of_period"
    if timing == "mid_period":
        return "mid_period"
    opening = (
        f"{call} needs timing="
        if timing is None
        else f"{call}: timing={timing!r} is not a payment timing; pass timing="
    )
    msg = (
        f"{opening}'beginning_of_period', 'end_of_period' or 'mid_period'. With "
        f"'beginning_of_period' the payment is made at the start of each period, "
        f"for each life in '{state}' then (premiums, benefits in advance); with "
        f"'end_of_period' it is made at the end of the period, for each life "
        f"exposed during it (benefits in arrears); with 'mid_period' it is made "
        f"in the middle of the period, on the mean of the lives in '{state}' at "
        f"its start and at its end (a reserve by the trapezium rule). There is "
        f"no default, because a wrong timing is a silent valuation error."
    )
    raise ValidationError(
        msg,
        parameter_name="timing",
        provided_value=timing,
        valid_options=list(_TIMINGS),
    )


def _no_clock_message(state: str, *, use: str) -> str:
    return (
        f"state '{state}' has no clock — add g.clock('{state}') before {use}, or "
        f"key the rate on a value every life in '{state}' has, such as attained age."
    )


def _a_value_of_type(value: object) -> str:
    """Return what a refusal calls a value of an unexpected type: None, an int."""
    if value is None:
        return "None"
    name = type(value).__name__
    return f"{'an' if name[:1].lower() in 'aeiou' else 'a'} {name}"


def _order_shape(call: str) -> str:
    """Say what ``g.probabilities_in_order`` takes, for a refusal of its stages."""
    return (
        f"{call} takes the decrements in the order they apply, as a list of "
        f"dicts of the state entered to its rate, such as "
        f"[{{'dead': af.q}}, {{'lapsed': af.w}}]"
    )


def _summed(rates: list[IntoValue]) -> IntoValue:
    """Return ``rates`` added left to right: one stage's moves, as they leave."""
    total = rates[0]
    for rate in rates[1:]:
        total = total + rate
    return total


_STARTING: Final = "starting"
_STAYING: Final = "staying"


def _check_lives(lives: object, *, verb: str, on: object, timing: object) -> None:
    """Refuse a ``lives=`` a payment cannot be made on, naming the fix."""
    if lives not in (_STARTING, _STAYING):
        msg = (
            f"g.{verb}(lives={lives!r}): lives= says which lives in the state are "
            f"paid -- '{_STARTING}', those in it at the period's start (the "
            f"default), or '{_STAYING}', only those still in it at its end."
        )
        raise ValidationError(
            msg,
            parameter_name="lives",
            provided_value=lives,
            valid_options=[_STARTING, _STAYING],
        )
    if lives != _STAYING:
        return
    if on is not None:
        msg = (
            f"g.{verb}(on=..., lives='{_STAYING}'): a payment on a move is made "
            f"to the lives making the move, who do not stay. Pay the lives still "
            f"in a state with while_in='state', lives='{_STAYING}'."
        )
        raise ValidationError(msg, parameter_name="lives", provided_value=lives)
    if timing == "mid_period":
        msg = (
            f"g.{verb}(timing='mid_period', lives='{_STAYING}'): a mid-period "
            f"payment is already made on the mean of the lives at the period's "
            f"start and those still in the state at its end, so it takes no "
            f"lives=. Drop lives= for that mean, or pass "
            f"timing='end_of_period' to pay only the lives that stay."
        )
        raise ValidationError(
            msg,
            parameter_name="lives",
            provided_value=lives,
            valid_options=[_STARTING],
        )
    if timing == "beginning_of_period":
        msg = (
            f"g.{verb}(timing='beginning_of_period', lives='{_STAYING}'): the "
            f"lives still in the state are known only at the period's end, so a "
            f"payment to them is made then. Pass timing='end_of_period'."
        )
        raise ValidationError(
            msg,
            parameter_name="timing",
            provided_value=timing,
            valid_options=["end_of_period"],
        )


def _as_node(
    value: object,
    *,
    role: str,
    in_the_product: bool = True,
    a_list_is_per_period: bool = False,
    own: frozenset[tuple[str, str, str]] = frozenset(),
) -> OpNode:
    """Return ``value`` as an operation tree: an expression, a column or a number.

    A table, mortality, curve or schedule read hidden inside a raw engine
    expression is refused in any value. ``in_the_product`` is whether the
    tree is part of the product its fingerprint identifies -- a rate, a
    pattern, a value at entry -- where a raw engine expression is refused
    anywhere; an amount, which multiplies the stream outside the product, is
    not, and may be one. ``a_list_is_per_period`` is whether a list written
    into the tree is read as a value per period -- a rate's is, a value at
    entry's is not -- and so refused, a numpy array's numbers included, before
    the array could be refused as the raw expression it reaches the tree as.
    ``own`` is every run a valuation of the product being declared filed: its
    own lives, read inline, are refused as its own (``_refuse_the_lives_of``).
    """
    if isinstance(value, bool | np.bool_):
        msg = (
            f"{role} is {bool(value)!r}, a yes/no flag rather than a number; pass "
            f"a number or an expression, such as when(...).then(1.0).otherwise(0.0)."
        )
        raise ValidationError(msg, provided_value=value)
    if isinstance(value, numbers.Real):
        number = float(value)
        if not math.isfinite(number):
            msg = (
                f"{role} is {number!r}, which is not a finite number: a rate, an "
                f"amount or a pattern is a number a policy can hold. Find where the "
                f"value was computed -- a division by zero, an overflowing power -- "
                f"and pass the number it should be."
            )
            raise ValidationError(msg, provided_value=value)
        return Lit(number)
    if isinstance(value, str):
        spelled = _spelled_column(value)
        also = f" (or af[{value!r}])" if spelled.startswith("af.") else ""
        msg = (
            f"{role} is the string {value!r}, which is not read as a column here. "
            f"Pass the column itself, {spelled}{also}."
        )
        raise ValidationError(msg, provided_value=value)
    if isinstance(value, pl.Expr | ColumnProxy | ExpressionProxy | ConditionExpression):
        node = to_node(value)
        _refuse_a_hidden_read(node, role=role)
        if a_list_is_per_period:
            _refuse_a_list_per_period(node, role=role)
        if in_the_product:
            _refuse_another_product_s_lives(node, role=role, own=own)
            _refuse_an_engine_fragment(node, role=role)
        return node
    msg = (
        f"{role} must be an expression, a frame column or a number; got "
        f"{type(value).__name__}."
    )
    raise ValidationError(msg, provided_value=value, actual_type=type(value))


def _refuse_a_list_per_period(rate: OpNode, *, role: str) -> None:
    """Refuse a rate that reads a list written into it as a value per period.

    A rate reads a value per period from a column of the frame, which the
    projection lines up with each policy's periods. A list written into the
    rate -- a Python list, or a numpy array, which reaches the tree as the
    engine's literal of it -- is lined up with none: nothing says which period
    its first value belongs to. So it is refused here, by the edge, rather than
    when the product is valued, its numbers shown as the model wrote them.
    Stored as a column first, it is lined up as the frame lines up every column.
    """
    values = _a_list_read_as_a_value(rate)
    if values is None:
        return
    numbers_written = [_plainly(value) for value in values]
    shown = textwrap.shorten(repr(numbers_written), width=60, placeholder=" ...]")
    msg = (
        f"{role} reads a list written into it, {shown}, as a value "
        f"per period. A rate reads a value per period from a column of the "
        f"frame, which the projection lines up with each policy's periods; a "
        f"list written into the rate is lined up with none. Store it as a "
        f"column of the frame first -- af.q = af.load * [...] -- and read that "
        f"column in the rate."
    )
    raise ValidationError(msg, parameter_name="expr")


def _a_list_read_as_a_value(node: OpNode) -> tuple[object, ...] | None:
    """Return a list written into ``node`` where it is read as a value, or ``None``.

    A band's breakpoints, a set's members and a substitution's two sides are
    lists written in as what they are; anywhere else, a list is a value.
    """
    operands: tuple[OpNode, ...]
    match node:
        case Lit(value=tuple() as values):
            return values
        case EngineNative() as fragment:
            return _an_array_written_in(fragment)
        case Call(name=name, args=(first, *_)) if name in _SORTS_BY_A_LIST:
            operands = (first,)
        case Call(args=args):
            operands = args
        case BinOp(left=left, right=right):
            operands = (left, right)
        case WhenThen(cond=cond, then=then, otherwise=otherwise):
            operands = (cond, then, otherwise)
        case _:
            return None
    for operand in operands:
        found = _a_list_read_as_a_value(operand)
        if found is not None:
            return found
    return None


def _an_array_written_in(fragment: EngineNative) -> tuple[object, ...] | None:
    """Return the numbers of an array written into a tree, or ``None``.

    A numpy array reaches the tree as the engine's literal of it, recorded by
    Polars' display alone, ``Series[literal]``. Read back by its values it is
    the list the model wrote. ``None`` for a fragment that reads a column, is
    not a literal, or holds one value.
    """
    entry = NATIVE_REFS.get(id(fragment))
    if fragment.deps or entry is None or entry[0] is not fragment:
        return None
    try:
        if not entry[1].meta.is_literal():
            return None
        values = pl.select(entry[1]).to_series()
    except pl.exceptions.PolarsError:
        return None
    return tuple(values.to_list()) if values.len() > 1 else None


def _plainly(value: object) -> object:
    """Return a numpy number as the Python number it is, as a model writes it."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return value
    if isinstance(value, numbers.Integral):
        return int(value)
    return float(value)


def _refuse_a_hidden_read(node: OpNode, *, role: str) -> None:
    """Refuse a table, mortality, curve or schedule read inside a raw expression."""
    reads = hidden_reads(node)
    if not reads:
        return
    listed = "; ".join(read.described() for read in reads)
    msg = (
        f"{role} reads {listed} inside a raw Polars expression. Polars records "
        f"that expression by its own text, which names neither what was read nor "
        f"its content, so nothing would record which version of it {role} "
        f"reads, and nothing would move when it changed. Keep the read a step "
        f"of its own: write what surrounds it with gaspatchio's operations -- "
        f"when() from gaspatchio rather than pl.when(), keys read off the frame "
        f"as af.attained_age rather than pl.col('attained_age') -- or store the "
        f"read as a column of the frame first, af.<name> = <the read>, and read "
        f"that column in {role}."
    )
    raise ValidationError(msg)


def _refuse_another_product_s_lives(
    node: OpNode, *, role: str, own: frozenset[tuple[str, str, str]] = frozenset()
) -> None:
    """Refuse a tree of the product that reads a product's lives, or a value of them.

    A product's rates, patterns and values at entry read columns of the
    frame. A product's lives -- ``g.occupancy(...)`` written into the tree, a
    reserve or a cash flow struck from them, or a raw chain on one -- are a
    valuation of that product, folded where a line assigns them, not a column:
    inline, one fold would sit inside another, and the product's fingerprint
    would hold the other's valuation as if it were a value of the policy.
    Assigned to a column first, another product's lives are a column like any
    other. A product's own lives are refused without that move: they are
    folded from the very trees reading them (``own``).
    """
    for part in walk(node):
        if isinstance(part, Call) and (
            part.name == "state_graph" or part.name.startswith("state_graph.")
        ):
            attrs = dict(part.attrs)
            run = (
                str(attrs.get("fingerprint")),
                str(attrs.get("schedule")),
                str(attrs.get("bases")),
            )
            _refuse_the_lives_of(run, part, role, own=run in own)
        structs = (
            part.deps
            if isinstance(part, EngineNative)
            else (part.name,)
            if isinstance(part, Col)
            else ()
        )
        for struct in structs:
            folded = (
                state_graph_named_by(struct) if is_state_graph_column(struct) else None
            )
            if folded is not None:
                _refuse_the_lives_of(folded, None, role, own=folded in own)


# What a refusal calls each value a line reads of a product, and its noun.
_A_VALUE_OF: Final[dict[str, str]] = {
    "state_graph.cashflow": "cash",
    "state_graph.held": "reserve",
    "state_graph.value0": "value at the start",
}


def _read_said(read: Call | None) -> str:
    """Say what ``read`` reads of its product: its lives, or a stream's value."""
    if read is None or read.name not in _A_VALUE_OF:
        return "the lives"
    attrs = dict(read.attrs)
    payment, state = attrs.get("payment"), attrs.get("state")
    if read.name == "state_graph.cashflow":
        return f"the cash of {payment!r}"
    if read.name == "state_graph.held":
        return f"the reserve held in {state!r} for {payment!r}"
    return f"the value at the start of {payment!r}"


def _refuse_the_lives_of(
    run: tuple[str, str, str], read: Call | None, role: str, *, own: bool
) -> None:
    """Refuse ``role`` for reading the product filed under ``run``.

    ``read`` is the call reading it, or ``None`` for a raw chain on a column of
    its fold.
    ``own`` is whether the product is the one ``role`` belongs to: its lives
    are folded from ``role``'s own tree, so no column can stand for them, and
    the move another product's lives take would value another basis.
    """
    try:
        name = state_graph_for(*run).name
    except KeyError:
        name = None
    said = _read_said(read)
    if own:
        msg = (
            f"{role} reads {said} of StateGraph {name!r}, the product it is "
            f"declared on. A product's lives, and every value struck from them, "
            f"are folded from its own rates, patterns and values at entry, so "
            f"{role} would need the fold's answer before the fold could start, "
            f"and no column can stand in for it: one assigned from that read "
            f"holds the product as declared before this line, which is another "
            f"product. Write {role} from columns of the frame that read nothing "
            f"of StateGraph {name!r}."
        )
        raise ValidationError(msg)
    product = "another StateGraph" if name is None else f"StateGraph {name!r}"
    attrs = {} if read is None else dict(read.attrs)
    state = attrs.get("state")
    state = state if isinstance(state, str) else None
    if read is None or read.name not in _A_VALUE_OF:
        column = "_".join(part for part in (name, state or "lives") if part is not None)
        if not column.isidentifier() or keyword.iskeyword(column):
            column = "lives"
        passed = f"state={state!r}, ..." if state is not None else "state=..."
        msg = (
            f"{role} reads the lives {product} values; assign them to a column "
            f"first -- af.{column} = the same .occupancy(af, {passed}) read as "
            f"written here -- and read that column in {role}. A product's rates "
            f"read columns of the frame, and another product's lives are a "
            f"valuation of it, folded where a line assigns them, not a column "
            f"until one does."
        )
        raise ValidationError(msg)
    payment = attrs.get("payment")
    column = "_".join(
        part for part in (name, payment if isinstance(payment, str) else None) if part
    )
    if not column.isidentifier() or keyword.iskeyword(column):
        column = "value"
    msg = (
        f"{role} reads {said} of {product}; assign it to a column first -- "
        f"af.{column} = the same .{STATE_GRAPH_DOORS[read.name]}(af, ...) read as "
        f"written here -- and read that column in {role}. A product's rates read "
        f"columns of the frame, and another product's {_A_VALUE_OF[read.name]} "
        f"is a valuation of it, folded where a line assigns it, not a column "
        f"until one does."
    )
    raise ValidationError(msg)


def _refuse_an_engine_fragment(node: OpNode, *, role: str) -> None:
    """Refuse a raw engine expression anywhere in a tree of the product."""
    fragment = next(
        (current for current in walk(node) if isinstance(current, EngineNative)), None
    )
    if fragment is None:
        return
    shown = textwrap.shorten(fragment.text, width=80, placeholder=" ...")
    msg = (
        f"{role} holds a raw {fragment.engine} expression, {shown}. A state "
        f"graph is identified by its fingerprint, and the format records a raw "
        f"expression only by the engine's display of it, which can leave out its "
        f"arguments -- rolling_mean(2) and rolling_mean(12) display alike -- so "
        f"two different products could share one fingerprint. Write it with "
        f"gaspatchio's operations on the frame's columns, reading a column as "
        f"af.<column> rather than pl.col('<column>'), or build the part as a "
        f"column of the frame first{_from_a_column(fragment)} -- af.<name> = "
        f"<the expression> -- and read af.<name> in {role}."
    )
    raise ValidationError(msg)


__all__ = [
    "WILDCARD",
    "EdgeSpec",
    "EntrySpec",
    "PaymentSpec",
    "StateGraph",
]


def _listed(states: Sequence[str]) -> str:
    """List states as a refusal says them: ``'dead'``, ``'dead' and 'lapsed'``."""
    quoted = [f"'{state}'" for state in states]
    if len(quoted) == 1:
        return quoted[0]
    return f"{', '.join(quoted[:-1])} and {quoted[-1]}"
