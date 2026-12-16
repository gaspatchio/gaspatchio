# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Section 17.2's values of a payment stream: its cash, the reserve held, its start.

A ``state_graph.cashflow``, ``state_graph.held`` or ``state_graph.value0`` call
names its ``state_graph`` payload by fingerprint, the state the lives start in
(``given``) and the stream it values (``payment``); ``held`` names the state the
reserve is held in too. Each values the stream at an amount of one and leaves
its sign out: the amount and the sign are the line's own arithmetic. That
arithmetic has one rule of its own, ``stream_term``: a ``mul`` over one of these
calls reads its other operand only where the call does not answer 0.

Each policy's life is walked forward as occupancy walks it, keeping every
period's cells and chances, and folded back from the end of its run, V(T) = 0:

    V(t, c) = bop(t, c) + v(t) (eop(t, c) + sum_e p_e (b_e(t) + V(t + 1, entry(e)))
                                + p_stay V(t + 1, next(c)))
              + sqrt(v(t)) ((1 + p_stay) / 2 mid(t, c))

on the same cells, the seeded lane its own, the last term added only for a
stream paid mid-period. A stream paid while in a state at the start or the end
is paid on the lives in it at the start of the period, at the start or one
period's discount later; at mid_period on the mean of those lives and the
ones still in the state at the period's end, half a period's discount later;
a stream on a move at the end of the period, on the lives that made it. A
pattern multiplies the stream where it is paid: on a clocked state's cells
it reads the clock; anywhere else it is read as a rate out of a state with
no clock is, at the periods a life is there where it acts on one value and
over the policy's whole run where it reads across periods.

The cash at position t is period t's, whatever its timing; the reserve held in
a state at boundary t is the sum over its cells of lives times value, this
period's payments at the start included; both are 0 at T. The value at the
start is the value of the cell the life starts in, 0.0 for a policy with no
period. Every zero is +0.0.

The fold back runs from the last period to the first, one binary64 step a
period, as section 11.1.14 folds a run; nothing is summed with compensation. A
sum across one period's cells is taken in the order the walk holds them, which
is not the producer's, so it agrees with the producer within the band the
vectors state, not to the bit.

The discount is the call's last operand. A number, or a tree with one value per
policy, is an annual effective rate i, and a period of h years discounts by
(1 + i)^-h. A ``curve.discount_factor`` call is a curve taken whole: its value
per policy is the discount factor at each boundary, DF(t_0) .. DF(t_T), and
period k discounts by DF(t_k+1) / DF(t_k), DF(t_0) read as 1. A rate per period
is refused, and so is any discount on an axis with no length in years. A policy
with no period discounts nothing, so its rate is not read.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .base import arithmetic
from .shared import Column, DomainRefusal, map_values
from .state_graph import (
    Evaluate,
    _axis_years,
    _boundaries,
    _check_columns,
    _Fold,
    _period_years,
    _product,
    starts,
)

_AT_THE_START = "beginning_of_period"
_MID_PERIOD = "mid_period"
_CURVE = "curve.discount_factor"
_HELD = "state_graph.held"
_MOVEMENTS = "state_graph.movements"
_STREAM_READS = frozenset({"state_graph.cashflow", _HELD, "state_graph.value0"})
_ANY_STATE = "*"


def reads_a_stream(tree: dict) -> bool:
    """Say whether a tree is one call valuing a payment stream at an amount of one."""
    return tree.get("op") == "call" and tree.get("name") in _STREAM_READS


def stream_term(amount: Column, read: Column) -> Column:
    """Return a ``mul`` with a stream's read as an operand, as section 17.2 reads it.

    Where the read is 0.0 the stream pays nothing and the amount is not read:
    the term is 0.0, whatever it holds, so arithmetic is handed nothing there
    and no rule of operands looks at it. Where the read is anything else the
    ``mul`` is arithmetic's, every rule of type and range kept, the amount is
    held to a finite number, and a zero written with a sign is 0.0.
    """

    def where_paid(held, paid):
        return None if paid == 0.0 else held

    product = arithmetic(
        "mul", map_values(where_paid, [amount, read], amount.inner), read
    )

    def cell(held, paid, answer):
        if paid == 0.0:
            return 0.0
        if held is None or not math.isfinite(held):
            raise DomainRefusal("state-graph-amount")
        return answer + 0.0

    return map_values(cell, [amount, read, product], "f64")


def cashflow_value(
    tree: dict,
    inputs: dict[str, Column],
    compilations: dict,
    evaluate: Evaluate,
) -> Column:
    """Return the stream's cash at t = 0..T per policy, at an amount of one.

    Position t holds period t's cash whatever its timing, and T holds 0.0. A
    policy whose projection lays no boundary answers an empty list.
    """
    valued = _each_policy(tree, inputs, compilations, evaluate, discounted=False)
    return Column("list[f64]", [[] if one is None else one.cash for one in valued])


def movements_value(
    tree: dict,
    inputs: dict[str, Column],
    compilations: dict,
    evaluate: Evaluate,
) -> Column:
    """Return the expected lives making the counted moves at t = 0..T, per policy.

    Section 17.3: the cash of a stream paying 1 at the end of each period on
    each move counted, with no pattern -- ``src`` and ``dst`` name the move,
    ``*`` on one side standing for every state -- so it is that stream's
    cash, read as a count. T holds 0.0; a policy with no boundary answers an
    empty list.
    """
    valued = _each_policy(tree, inputs, compilations, evaluate, discounted=False)
    return Column("list[f64]", [[] if one is None else one.cash for one in valued])


def held_value(
    tree: dict,
    inputs: dict[str, Column],
    compilations: dict,
    evaluate: Evaluate,
) -> Column:
    """Return the reserve held in ``attrs.state`` at t = 0..T per policy.

    At boundary t, the lives in the state's cells times their values, this
    period's payments at the start included, at an amount of one; 0.0 at T,
    and an empty list for a policy with no boundary.
    """
    valued = _each_policy(tree, inputs, compilations, evaluate, discounted=True)
    state = tree["attrs"]["state"]
    return Column(
        "list[f64]", [[] if one is None else one.held[state] for one in valued]
    )


def value0_value(
    tree: dict,
    inputs: dict[str, Column],
    compilations: dict,
    evaluate: Evaluate,
) -> Column:
    """Return the stream's value at the start per policy, at an amount of one.

    The value of the cell the life starts in; 0.0 for a policy with no period.
    """
    valued = _each_policy(tree, inputs, compilations, evaluate, discounted=True)
    return Column("f64", [0.0 if one is None else one.start for one in valued])


@dataclass(frozen=True)
class _Valued:
    """One policy's answers for one stream."""

    cash: list[float]
    held: dict[str, list[float]]
    start: float


def _each_policy(
    tree: dict,
    inputs: dict[str, Column],
    compilations: dict,
    evaluate: Evaluate,
    *,
    discounted: bool,
) -> list[_Valued | None]:
    """Fold each policy once and value the call's stream on it; None for no period."""
    product = _product(tree, compilations)
    _check_columns(product, tree, inputs)
    attrs = tree["attrs"]
    if tree["name"] == _HELD and attrs.get("state") not in product["states"]:
        raise DomainRefusal("state-graph-valuation")
    stream = _stream(tree, product)
    operands = list(tree.get("args") or [])
    discount = None
    if discounted:
        if not operands:
            raise DomainRefusal("state-graph-valuation")
        discount = operands.pop()
    boundaries = _boundaries(product["time_axis"], inputs)
    years = _axis_years(product["time_axis"])
    if discounted and years is None:
        raise DomainRefusal("state-graph-axis-capability")
    start_of = starts(tree, product, inputs, evaluate, operands)
    rates = None if discount is None else evaluate(discount, inputs)
    if discount is not None and rates is not None:
        _check_discount_form(discount, rates)
    forces = _period_years(product)
    answer: list[_Valued | None] = []
    for row in range(len(boundaries.values)):
        count = boundaries.values[row]
        if type(count) is not int or count < 0:
            raise DomainRefusal("state-graph-horizon")
        start = start_of(row)
        if count == 0:
            answer.append(None)
            continue
        policy = {
            name: Column(column.dtype, [column.values[row]])
            for name, column in inputs.items()
        }
        fold = _Fold(product, policy, count - 1, forces, evaluate)
        walked = fold.walk(start)
        factors = (
            None
            if discount is None or rates is None or years is None
            else _factors(discount, rates.values[row], count, years)
        )
        answer.append(_value(fold, walked, stream, factors, start[0]))
    return answer


def _stream(tree: dict, product: dict) -> dict:
    """Return the payment the call values: by the name it carries, or a count's.

    A count of moves values a stream of its own, paying 1 on each declared
    move ``src`` and ``dst`` name, and is refused where they name none.
    """
    attrs = tree["attrs"]
    if tree["name"] == _MOVEMENTS:
        src, dst = attrs.get("src"), attrs.get("dst")
        moves = sorted(
            (move["from"], move["to"])
            for move in product.get("transitions") or []
            if src in (_ANY_STATE, move["from"]) and dst in (_ANY_STATE, move["to"])
        )
        if (src, dst) == (_ANY_STATE, _ANY_STATE) or not moves:
            raise DomainRefusal("state-graph-valuation")
        return {
            "name": None,
            "while_in": None,
            "on": [{"from": one, "to": other} for one, other in moves],
            "timing": "end_of_period",
            "pattern": None,
        }
    name = attrs.get("payment")
    for payment in product.get("payments") or []:
        if payment["name"] == name:
            return payment
    raise DomainRefusal("state-graph-payment")


def _is_curve(discount: dict) -> bool:
    return discount.get("op") == "call" and discount.get("name") == _CURVE


def _check_discount_form(discount: dict, rates: Column) -> None:
    """Refuse a discount of no form the call reads, whatever any policy's run.

    The form is the operand's, so a book of no policies, or of none with a
    period, is held to it too.
    """
    if _is_curve(discount) and not rates.listed:
        raise DomainRefusal("state-graph-discount-domain")
    if rates.listed and not _is_curve(discount):
        raise DomainRefusal("state-graph-discount-per-period")


def _factors(discount: dict, value: object, count: int, years: float) -> list[float]:
    """Return one policy's discount over each of its periods, v(0) .. v(T - 1).

    A curve is held to its T + 1 factors on every run. A rate is read only
    where it discounts a period, so one boundary reads none.
    """
    if _is_curve(discount):
        if not isinstance(value, list):
            raise DomainRefusal("state-graph-discount-domain")
        if len(value) != count:
            raise DomainRefusal("state-graph-period-count")
        factors: list[float] = []
        before = 1.0
        for factor in value[1:]:
            if (
                not isinstance(factor, (int, float))
                or isinstance(factor, bool)
                or not math.isfinite(factor)
                or factor <= 0.0
            ):
                raise DomainRefusal("state-graph-discount-domain")
            factors.append(factor / before)
            before = float(factor)
        return factors
    if count == 1:
        return []
    return [_rate_factor(value, years)] * (count - 1)


def _rate_factor(value: object, years: float) -> float:
    """Return a period's discount at an annual effective rate.

    A rate no double carries, and one whose factor over the period no double
    carries, is refused with the rest of the rates outside the domain.
    """
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise DomainRefusal("state-graph-discount-domain")
    try:
        rate = float(value)
        if not math.isfinite(rate) or rate <= -1.0:
            raise DomainRefusal("state-graph-discount-domain")
        return (1.0 + rate) ** -years
    except OverflowError as overflow:
        raise DomainRefusal("state-graph-discount-domain") from overflow


class _Paid:
    """The stream's cash at one cell or on one move, each read once per period."""

    def __init__(self, fold: _Fold, stream: dict) -> None:
        self.fold = fold
        self.state = stream.get("while_in")
        self.at_the_start = stream["timing"] == _AT_THE_START
        self.mid_period = stream["timing"] == _MID_PERIOD
        self.moves = {(move["from"], move["to"]) for move in stream.get("on") or []}
        self.pattern = stream.get("pattern")
        self.read: dict[tuple, float] = {}

    def in_cell(self, t: int, cell: tuple) -> float:
        """Return the cash paid in ``cell`` in period ``t``: 0.0 outside its state."""
        state, d, lane = cell
        return self._at(t, state, d, lane) if state == self.state else 0.0

    def timed(self, t: int, cell: tuple) -> tuple[float, float]:
        """Return the cash paid in ``cell`` at the start and at the end of ``t``."""
        if self.mid_period:
            return (0.0, 0.0)
        cash = self.in_cell(t, cell)
        return (cash, 0.0) if self.at_the_start else (0.0, cash)

    def mid(self, t: int, cell: tuple, stay: float) -> float:
        """Return the cash paid in ``cell`` mid-period in ``t``, on the mean lives."""
        return (0.5 * (1.0 + stay)) * self.in_cell(t, cell)

    def on_move(self, t: int, cell: tuple, target: str) -> float:
        """Return the cash paid on the move out of ``cell`` into ``target`` in ``t``."""
        state, _, lane = cell
        if (state, target) not in self.moves:
            return 0.0
        return self._at(t, state, None, lane)

    def _at(self, t: int, state: str, d: int | None, lane: bool) -> float:
        if self.pattern is None:
            return 1.0
        key = (t, state, d, lane)
        if key not in self.read:
            self.read[key] = self.fold.rate(
                self.pattern, state, d, lane, t, self.fold.seeded
            )
        return self.read[key]


def _stay(fold: _Fold, t: int, cell: tuple) -> float:
    """Return the share of ``cell``'s lives still in its state at the end of ``t``."""
    stay = 1.0
    for _, chance in fold.made[t, cell]:
        stay -= chance
    return stay


def _value(
    fold: _Fold,
    walked: list[dict[tuple, float]],
    stream: dict,
    factors: list[float] | None,
    start: tuple,
) -> _Valued:
    """Value one stream on one policy's walk: its cash, the reserves held, its start.

    Without ``factors`` -- a cashflow, which reads no discount -- only the cash
    is folded.
    """
    paid = _Paid(fold, stream)
    horizon = fold.horizon
    cash: list[float] = []
    for t in range(horizon):
        total = 0.0
        for cell, mass in walked[t].items():
            if paid.mid_period:
                total += mass * paid.mid(t, cell, _stay(fold, t, cell))
            else:
                total += mass * paid.in_cell(t, cell)
            for target, chance in fold.made[t, cell]:
                total += mass * chance * paid.on_move(t, cell, target)
        cash.append(total + 0.0)
    cash.append(0.0)
    states = fold.product["states"]
    if factors is None:
        return _Valued(cash, {state: [] for state in states}, 0.0)
    values: list[dict[tuple, float]] = [{} for _ in range(horizon + 1)]
    for t in reversed(range(horizon)):
        after = values[t + 1]
        for cell in walked[t]:
            stay = 1.0
            tail = 0.0
            for target, chance in fold.made[t, cell]:
                stay -= chance
                landed = after.get(fold.entered(target), 0.0)
                tail += chance * (paid.on_move(t, cell, target) + landed)
            tail += stay * after.get(fold.kept(cell), 0.0)
            bop, eop = paid.timed(t, cell)
            value = bop + factors[t] * (eop + tail)
            if paid.mid_period:
                value += math.sqrt(factors[t]) * paid.mid(t, cell, stay)
            values[t][cell] = value
    held: dict[str, list[float]] = {state: [] for state in states}
    for t in range(horizon):
        for state in states:
            total = 0.0
            for cell, mass in walked[t].items():
                if cell[0] == state:
                    total += mass * values[t][cell]
            held[state].append(total + 0.0)
    for state in states:
        held[state].append(0.0)
    return _Valued(cash, held, values[0].get(start, 0.0) + 0.0)
