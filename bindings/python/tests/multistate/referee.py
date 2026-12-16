# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Independent per-cell referee for clocked multi-state models.

Plain loops over cells, one policy at a time. Shares no code with
``gaspatchio.multistate``: it is the answer key the engine is held to.

A cell is ``(state, d, seed)``. ``d`` is the months-in-state counter of a
clocked state and ``None`` for an unclocked one. ``seed`` is ``True`` only on the
lane of lives that start in a clocked state at valuation, so a claim open at
valuation never shares a cell with a claim the projection opened.

For each period ``t = 0 .. T-1``:

1. lives are in their cells at the start of ``t``;
2. beginning-of-period payments go to lives in the state at the start of ``t``;
3. transitions happen during ``t`` with probability ``prob(edge, t, d, entry_t)``
   and pay at the end of the period; exits from one state are dependent rates,
   so the stay probability is ``1 - sum(exits)``;
4. end-of-period payments go to the lives in the state at the start of ``t``,
   discounted one period; mid-period ones to the mean of those lives and the
   ones still in the state at the end of ``t``, discounted ``sqrt(v(t))``;
5. stayers' counters go up by 1; lives entering a clocked state start at 0.

Values fold backward from ``V[T] = 0``::

    V[t, c] = bop(t, c) + v(t) * (eop(t, c)
              + sum_e p_e(t, c) * (b_e(t) + V[t+1, entry(e)])
              + p_stay(t, c) * V[t+1, next(c)])
              + sqrt(v(t)) * ((1 + p_stay(t, c)) / 2 * mid(t, c))

and the held reserve of a state is ``sum_c occ[t, c] * V[t, c]`` over its cells.

``entry_t`` is the period the life entered the state, ``t - d``. A seeded lane's
entry period is before valuation, so it is negative. Under ``ultimate_after=K``
(``clocks[state] = K``) counters ``d >= K`` share one pooled rung ``d = K``, and
the pooled rung passes ``entry_t=None``: a rate or pattern that still reads the
entry period there fails loudly instead of averaging over claim starts.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

Cell = tuple[str, int | None, bool]
Edge = tuple[str, str]
BOP = "beginning_of_period"
EOP = "end_of_period"
MID = "mid_period"
_TIMINGS = (BOP, EOP, MID)
# Dependent exits that sum to 1 can leave a stay of -1e-17 by rounding alone.
_STAY_TOLERANCE = 1e-12


@dataclass(frozen=True)
class Sojourn:
    """A payment while in ``state``: ``pattern(t, d, entry_t)`` is the cash."""

    name: str
    state: str
    timing: str
    pattern: Callable[[int, int | None, int | None], float]


@dataclass(frozen=True)
class Transition:
    """A payment on ``edge`` at the end of the period: ``pattern(t)`` is the cash."""

    name: str
    edge: Edge
    pattern: Callable[[int], float]


@dataclass(frozen=True)
class RefModel:
    """A product: states, clocks, edges with probabilities, payments.

    ``clocks`` maps each clocked state to its ``ultimate_after`` (``None``: the
    full grid). ``prob(edge, t, d, entry_t)`` is the per-period probability of
    ``edge``; ``v(t)`` discounts period ``t + 1`` back to ``t``.
    """

    states: tuple[str, ...]
    clocks: dict[str, int | None]
    edges: tuple[Edge, ...]
    prob: Callable[[Edge, int, int | None, int | None], float]
    horizon: int
    v: Callable[[int], float]
    sojourns: tuple[Sojourn, ...] = ()
    transitions: tuple[Transition, ...] = ()


@dataclass
class RefResult:
    """Per-period answers, each a list over t = 0..T.

    ``occupancy[state]`` and ``held[(state, stream)]`` are summed over the
    state's cells; ``cashflow[stream]`` is undiscounted and attributed to the
    period it is paid for; ``value0[stream]`` is the value at the starting cell;
    ``occ_cells[t]`` keeps every cell for audit.
    """

    occupancy: dict[str, list[float]] = field(default_factory=dict)
    cashflow: dict[str, list[float]] = field(default_factory=dict)
    held: dict[tuple[str, str], list[float]] = field(default_factory=dict)
    value0: dict[str, float] = field(default_factory=dict)
    occ_cells: list[dict[Cell, float]] = field(default_factory=list)


@dataclass(frozen=True)
class _Forward:
    """The forward fold: lives per cell per period, and the rates it used."""

    occ: list[dict[Cell, float]]
    probs: dict[tuple[int, Cell, Edge], float]
    out_edges: dict[str, list[Edge]]


def _next(model: RefModel, cell: Cell) -> Cell:
    state, d, seed = cell
    if state not in model.clocks:
        return cell
    k = model.clocks[state]
    assert d is not None  # a clocked state's cells always carry a counter
    nd = d + 1 if k is None else min(d + 1, k)
    return (state, nd, seed)


def _entry_cell(model: RefModel, state: str) -> Cell:
    return (state, 0, False) if state in model.clocks else (state, None, False)


def _entry_t(model: RefModel, cell: Cell, t: int) -> int | None:
    state, d, _ = cell
    if state not in model.clocks or d is None:
        return None
    k = model.clocks[state]
    if k is not None and d >= k:
        return None
    return t - d


def _validate(model: RefModel) -> None:
    known = set(model.states)
    problems = [f"clock on unknown state {s!r}" for s in model.clocks if s not in known]
    problems += [
        f"clock on {s!r} has negative ultimate_after {k}"
        for s, k in model.clocks.items()
        if k is not None and k < 0
    ]
    problems += [
        f"edge {e!r} names an unknown state"
        for e in model.edges
        if e[0] not in known or e[1] not in known
    ]
    if len(set(model.edges)) != len(model.edges):
        problems.append("duplicate edges")
    problems += [
        f"payment {s.name!r} has timing {s.timing!r}; use {BOP!r}, {EOP!r} or {MID!r}"
        for s in model.sojourns
        if s.timing not in _TIMINGS
    ]
    problems += [
        f"payment {s.name!r} is while in unknown state {s.state!r}"
        for s in model.sojourns
        if s.state not in known
    ]
    problems += [
        f"payment {s.name!r} is on {s.edge!r}, which is not an edge"
        for s in model.transitions
        if s.edge not in model.edges
    ]
    if model.horizon < 0:
        problems.append(f"negative horizon {model.horizon}")
    if problems:
        msg = "referee model refused: " + "; ".join(problems)
        raise ValueError(msg)


def _start_cell(model: RefModel, given: str, seed_d: int) -> Cell:
    if given not in model.states:
        msg = f"given={given!r} is an unknown state; states are {model.states}"
        raise ValueError(msg)
    if seed_d < 0:
        msg = f"seed_d={seed_d} is negative; a counter starts at 0"
        raise ValueError(msg)
    if given not in model.clocks:
        if seed_d != 0:
            msg = f"state {given!r} has no clock, so seed_d={seed_d} cannot place it"
            raise ValueError(msg)
        return (given, None, False)
    k = model.clocks[given]
    # Counters at or beyond K live on the pooled rung d = K.
    return (given, seed_d if k is None else min(seed_d, k), True)


def _forward(model: RefModel, start: Cell) -> _Forward:
    out_edges: dict[str, list[Edge]] = defaultdict(list)
    for e in model.edges:
        out_edges[e[0]].append(e)
    occ: list[defaultdict[Cell, float]] = [
        defaultdict(float) for _ in range(model.horizon + 1)
    ]
    occ[0][start] = 1.0
    probs: dict[tuple[int, Cell, Edge], float] = {}
    for t in range(model.horizon):
        for cell, x in list(occ[t].items()):
            stay = 1.0
            for e in out_edges[cell[0]]:
                p = model.prob(e, t, cell[1], _entry_t(model, cell, t))
                if not 0.0 <= p <= 1.0:
                    msg = f"probability {p} on {e} at t={t}, cell {cell}"
                    raise ValueError(msg)
                probs[(t, cell, e)] = p
                stay -= p
                occ[t + 1][_entry_cell(model, e[1])] += x * p
            if stay < -_STAY_TOLERANCE:
                msg = f"exits from {cell} at t={t} sum to {1.0 - stay} > 1"
                raise ValueError(msg)
            occ[t + 1][_next(model, cell)] += x * stay
    return _Forward([dict(o) for o in occ], probs, dict(out_edges))


def _payments(model: RefModel, name: str) -> tuple[list[Sojourn], list[Transition]]:
    soj = [s for s in model.sojourns if s.name == name]
    trs = [s for s in model.transitions if s.name == name]
    return soj, trs


def _backward(model: RefModel, name: str, fwd: _Forward) -> list[dict[Cell, float]]:
    soj, trs = _payments(model, name)
    values: list[dict[Cell, float]] = [{} for _ in range(model.horizon + 1)]
    for t in reversed(range(model.horizon)):
        v = model.v(t)
        after = values[t + 1]
        for cell in fwd.occ[t]:
            state, d, _ = cell
            et = _entry_t(model, cell, t)
            here = [s for s in soj if s.state == state]
            bop = sum(s.pattern(t, d, et) for s in here if s.timing == BOP)
            eop = sum(s.pattern(t, d, et) for s in here if s.timing == EOP)
            stay = 1.0
            tail = 0.0
            for e in fwd.out_edges.get(state, []):
                p = fwd.probs[(t, cell, e)]
                stay -= p
                pay = sum(s.pattern(t) for s in trs if s.edge == e)
                tail += p * (pay + after.get(_entry_cell(model, e[1]), 0.0))
            tail += stay * after.get(_next(model, cell), 0.0)
            value = bop + v * (eop + tail)
            if any(s.timing == MID for s in here):
                mid = sum(s.pattern(t, d, et) for s in here if s.timing == MID)
                value += math.sqrt(v) * ((0.5 * (1.0 + stay)) * mid)
            values[t][cell] = value
    return values


def _accumulate(
    model: RefModel, name: str, fwd: _Forward, values: list[dict[Cell, float]]
) -> tuple[list[float], dict[str, list[float]]]:
    soj, trs = _payments(model, name)
    big_t = model.horizon
    cash = [0.0] * (big_t + 1)
    held = {s: [0.0] * (big_t + 1) for s in model.states}
    for t in range(big_t):
        for cell, x in fwd.occ[t].items():
            state, d, _ = cell
            et = _entry_t(model, cell, t)
            here = [s for s in soj if s.state == state]
            cash[t] += x * sum(s.pattern(t, d, et) for s in here if s.timing != MID)
            if any(s.timing == MID for s in here):
                stay = 1.0
                for e in fwd.out_edges.get(state, []):
                    stay -= fwd.probs[(t, cell, e)]
                mid = sum(s.pattern(t, d, et) for s in here if s.timing == MID)
                cash[t] += x * ((0.5 * (1.0 + stay)) * mid)
            for e in fwd.out_edges.get(state, []):
                pay = sum(s.pattern(t) for s in trs if s.edge == e)
                cash[t] += x * fwd.probs[(t, cell, e)] * pay
            held[state][t] += x * values[t][cell]
    return cash, held


def solve(model: RefModel, given: str, seed_d: int = 0) -> RefResult:
    """Fold one policy forward (occupancy) and backward (values).

    The policy starts as one life in ``given``. For a clocked ``given`` it
    starts on the seeded lane at counter ``seed_d`` (pooled at ``K`` when the
    counter is at or beyond ``ultimate_after=K``).
    """
    _validate(model)
    start = _start_cell(model, given, seed_d)
    fwd = _forward(model, start)
    res = RefResult(occ_cells=fwd.occ)
    for state in model.states:
        res.occupancy[state] = [
            sum(x for c, x in cells.items() if c[0] == state) for cells in fwd.occ
        ]
    names = [s.name for s in model.sojourns] + [s.name for s in model.transitions]
    for name in dict.fromkeys(names):
        values = _backward(model, name, fwd)
        cash, held = _accumulate(model, name, fwd, values)
        res.cashflow[name] = cash
        for state in model.states:
            res.held[(state, name)] = held[state]
        res.value0[name] = values[0].get(start, 0.0)
    return res
