# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The reference reader values a state graph's payment streams from the payload alone.

A ``state_graph.cashflow``, ``state_graph.held`` or ``state_graph.value0``
call names its product by fingerprint, where the lives start, the stream it
values and -- for a reserve held -- the state it is held in. The reader folds
each policy forward as occupancy does, then back from the end of its run over
the same cells, at an amount of one, discounting on the call's last operand: a
rate per year, one for every life or one per policy, or a curve's discount
factors at the projection's boundaries. The hand values below are worked in
each test's docstring; the per-cell referee of ``tests/multistate`` is the
second answer key, on a product that reads its clock, pays on two moves and
starts a claim open at valuation. Flat rates hide a timing error, so the same
streams are held at rates and discount factors that differ every period.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import math
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.curves import Curve
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.frame.graph.op_json import op_node_to_json
from gaspatchio.frame.lowering.state_graph_fold import stream_expr
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import compile_product
from gaspatchio.multistate._fold import fold, prepare
from tests.graph.test_the_reader_folds_a_state_graph import _filed, _table_read
from tests.multistate.referee import BOP, EOP, RefModel, Sojourn, Transition, solve
from tests.multistate.test_a_chain_with_no_absorbing_state import (
    EMPLOYMENT,
    EMPLOYMENT_STATES,
    WELL_SICK,
    WELL_SICK_STATES,
    _occupancy_by_hand,
    _value_by_hand,
)

_CONFORMANCE = Path(__file__).resolve().parents[4] / "spec/graph-artifact/conformance"
sys.path.insert(0, str(_CONFORMANCE))
from reader.shared import Column, DomainRefusal  # noqa: E402
from reference import Reader  # noqa: E402

_FINGERPRINT = "sha256:" + "ab" * 32
_ANNUAL = {
    "periods": "num_proj_months",
    "frequency": "annual",
    "intensity_basis": "annual",
}
_MONTHLY = {**_ANNUAL, "frequency": "monthly"}
_HAND = 1e-15
# The referee sums a period's cells in another order than the reader does.
_REFEREE = 1e-13
_STATES = ("active", "disabled", "dead")


def _col(name: str) -> dict[str, Any]:
    return {"op": "col", "name": name}


def _lit(value: object) -> dict[str, Any]:
    return {"op": "lit", "value": value}


def _on_claim_below(months: int) -> dict[str, Any]:
    return {
        "op": "binop",
        "kind": "lt",
        "left": {"op": "time_in", "state": "disabled"},
        "right": _lit(months),
    }


def _when(cond: dict[str, Any], then: object, otherwise: object) -> dict[str, Any]:
    return {
        "op": "when_then",
        "cond": cond,
        "then": _lit(then),
        "otherwise": _lit(otherwise),
    }


def _while_in(
    name: str,
    state: str,
    timing: str,
    pattern: dict[str, Any] | None = None,
    sign: int = 1,
) -> dict[str, Any]:
    return {
        "name": name,
        "sign": sign,
        "while_in": state,
        "timing": timing,
        "pattern": pattern,
    }


def _on(
    name: str, moves: list[tuple[str, str]], pattern: dict[str, Any] | None = None
) -> dict[str, Any]:
    return {
        "name": name,
        "sign": 1,
        "on": [{"from": a, "to": b} for a, b in moves],
        "timing": EOP,
        "pattern": pattern,
    }


def _payload(
    moves: list[tuple[str, str, dict[str, Any]]],
    payments: list[dict[str, Any]],
    *,
    clocks: dict[str, int | None] | None = None,
    axis: dict[str, Any] = _ANNUAL,
) -> dict[str, Any]:
    return {
        "name": "reader_values",
        "states": list(_STATES),
        "transitions": [
            {"from": a, "to": b, "probability": rate} for a, b, rate in moves
        ],
        "clocks": {s: {"ultimate_after": k} for s, k in (clocks or {}).items()},
        "entries": [],
        "payments": payments,
        "time_axis": dict(axis),
        "basis": [],
    }


def _call(
    name: str, payment: str, given: str, *args: dict[str, Any], state: str | None = None
) -> dict[str, Any]:
    attrs = {
        "fingerprint": _FINGERPRINT,
        "schedule": "sha256:" + "cd" * 32,
        "bases": "sha256:" + "ef" * 32,
        "given": given,
        "payment": payment,
    }
    if state is not None:
        attrs["state"] = state
    return {"op": "call", "name": name, "args": list(args), "attrs": attrs}


def _read(
    payload: dict[str, Any],
    inputs: dict[str, Column],
    call: dict[str, Any],
    assumptions: list[dict[str, Any]] = (),
) -> Column:
    call, compilations = _filed(call, payload)
    return Reader(inputs, list(assumptions), compilations).evaluate(call)


def _refusal(
    payload: dict[str, Any],
    inputs: dict[str, Column],
    call: dict[str, Any],
    assumptions: list[dict[str, Any]] = (),
) -> str:
    with pytest.raises(DomainRefusal) as refused:
        _read(payload, inputs, call, assumptions)
    return str(refused.value)


# --- three streams of mixed timing, by hand -----------------------------------

# Active lives fall ill and die at 25% a year each; the ill die at 50%. Two
# years, discounted at 100% a year: v = 0.5. Active 1, 0.5, 0.25; disabled 0,
# 0.25, 0.25; dead 0, 0.25, 0.5.
_MOVES = [
    ("active", "dead", _lit(0.25)),
    ("active", "disabled", _lit(0.25)),
    ("disabled", "dead", _lit(0.5)),
]
_STREAMS = [
    _while_in("benefit", "disabled", EOP),
    _on("death", [("active", "dead"), ("disabled", "dead")]),
    _while_in("premium", "active", BOP, sign=-1),
]
_YEARS = {"num_proj_months": Column("i64", [3])}
_HAND_FIGURES: dict[str, dict[str, Any]] = {
    # Paid at the start while active: V(1, active) = 1, V(0, active) = 1 + 0.5
    # x 0.5 x 1. Held on the 0.5 active at t=1: 0.5.
    "premium": {
        "cash": [1.0, 0.5, 0.0],
        "held": {"active": [1.25, 0.5, 0.0], "disabled": [0.0, 0.0, 0.0]},
        "value0": 1.25,
    },
    # Paid at the end while disabled: V(1, disabled) = 0.5 x 1; V(0, active) =
    # 0.5 x 0.25 x 0.5. Held on the 0.25 disabled at t=1: 0.125.
    "benefit": {
        "cash": [0.0, 0.25, 0.0],
        "held": {"active": [0.0625, 0.0, 0.0], "disabled": [0.0, 0.125, 0.0]},
        "value0": 0.0625,
    },
    # Paid on a death from either state: V(1, active) = 0.5 x 0.25; V(1,
    # disabled) = 0.5 x 0.5; V(0, active) = 0.5 x (0.25 x 0.25 + 0.25 x 1 +
    # 0.5 x 0.125) = 0.1875.
    "death": {
        "cash": [0.25, 0.25, 0.0],
        "held": {"active": [0.1875, 0.0625, 0.0], "disabled": [0.0, 0.0625, 0.0]},
        "value0": 0.1875,
    },
}


@pytest.mark.parametrize("stream", sorted(_HAND_FIGURES))
def test_three_streams_of_mixed_timing_value_to_the_hand_figures(stream: str) -> None:
    """A premium at the start, a benefit at the end and a lump sum on two moves."""
    payload = _payload(_MOVES, _STREAMS)
    want = _HAND_FIGURES[stream]
    cash = _read(payload, _YEARS, _call("state_graph.cashflow", stream, "active"))
    start = _read(
        payload, _YEARS, _call("state_graph.value0", stream, "active", _lit(1.0))
    )

    assert (cash.dtype, start.dtype) == ("list[f64]", "f64")
    assert cash.values == [pytest.approx(want["cash"], abs=_HAND)]
    assert start.values == [pytest.approx(want["value0"], abs=_HAND)]
    for state, held in want["held"].items():
        got = _read(
            payload,
            _YEARS,
            _call("state_graph.held", stream, "active", _lit(1.0), state=state),
        )
        assert got.values == [pytest.approx(held, abs=_HAND)], state


def test_the_hand_figures_are_the_referee_s() -> None:
    model = RefModel(
        states=_STATES,
        clocks={},
        edges=(("active", "dead"), ("active", "disabled"), ("disabled", "dead")),
        prob=lambda edge, _t, _d, _e: {
            ("active", "dead"): 0.25,
            ("active", "disabled"): 0.25,
            ("disabled", "dead"): 0.5,
        }[edge],
        horizon=2,
        v=lambda _t: 0.5,
        sojourns=(
            Sojourn("benefit", "disabled", EOP, lambda _t, _d, _e: 1.0),
            Sojourn("premium", "active", BOP, lambda _t, _d, _e: 1.0),
        ),
        transitions=(
            Transition("death", ("active", "dead"), lambda _t: 1.0),
            Transition("death", ("disabled", "dead"), lambda _t: 1.0),
        ),
    )
    referee = solve(model, "active")
    for stream, want in _HAND_FIGURES.items():
        assert referee.cashflow[stream] == pytest.approx(want["cash"], abs=_HAND)
        assert referee.value0[stream] == pytest.approx(want["value0"], abs=_HAND)
        for state, held in want["held"].items():
            assert referee.held[(state, stream)] == pytest.approx(held, abs=_HAND)


# --- a clocked product, against the referee -----------------------------------


def _clocked_payload() -> dict[str, Any]:
    """Recovery at 50% in a claim's first month and 20% after; a benefit for two months.

    The death benefit on either move is the period's own lump, read per period;
    the premium is the policy's loading.
    """
    recovery = _when(
        {
            "op": "binop",
            "kind": "eq",
            "left": {"op": "time_in", "state": "disabled"},
            "right": _lit(0),
        },
        0.5,
        0.2,
    )
    return _payload(
        [
            ("active", "dead", _lit(0.01)),
            ("active", "disabled", _lit(0.1)),
            ("disabled", "active", recovery),
            ("disabled", "dead", _lit(0.02)),
        ],
        [
            _while_in("benefit", "disabled", BOP, _when(_on_claim_below(2), 1.0, 0.0)),
            _on("death", [("active", "dead"), ("disabled", "dead")], _col("lump")),
            _while_in("premium", "active", BOP, _col("loading"), sign=-1),
        ],
        clocks={"disabled": None},
        axis=_MONTHLY,
    )


_LUMP = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
_CLOCKED_INPUTS = {
    "num_proj_months": Column("i64", [7, 7]),
    "lump": Column("list[f64]", [_LUMP, _LUMP]),
    "loading": Column("f64", [1.0, 1.5]),
}


def _clocked_referee(loading: float) -> RefModel:
    def prob(edge: tuple[str, str], _t: int, d: int | None, _e: int | None) -> float:
        if edge == ("disabled", "active"):
            return 0.5 if d == 0 else 0.2
        return {
            ("active", "dead"): 0.01,
            ("active", "disabled"): 0.1,
            ("disabled", "dead"): 0.02,
        }[edge]

    return RefModel(
        states=_STATES,
        clocks={"disabled": None},
        edges=(
            ("active", "dead"),
            ("active", "disabled"),
            ("disabled", "active"),
            ("disabled", "dead"),
        ),
        prob=prob,
        horizon=6,
        v=lambda _t: 1.04 ** (-1 / 12),
        sojourns=(
            Sojourn(
                "benefit",
                "disabled",
                BOP,
                lambda _t, d, _e: 1.0 if d is not None and d < 2 else 0.0,
            ),
            Sojourn("premium", "active", BOP, lambda _t, _d, _e: loading),
        ),
        transitions=(
            Transition("death", ("active", "dead"), lambda t: _LUMP[t]),
            Transition("death", ("disabled", "dead"), lambda t: _LUMP[t]),
        ),
    )


@pytest.mark.parametrize(
    ("given", "seeds", "seed_d"),
    [("active", (), 0), ("disabled", (_lit(1),), 1)],
    ids=["active lives", "a claim open one month"],
)
@pytest.mark.parametrize("stream", ["benefit", "death", "premium"])
def test_a_clocked_product_values_as_the_referee_does(
    given: str, seeds: tuple[dict[str, Any], ...], seed_d: int, stream: str
) -> None:
    payload = _clocked_payload()
    discount = _lit(0.04)
    cash = _read(
        payload, _CLOCKED_INPUTS, _call("state_graph.cashflow", stream, given, *seeds)
    )
    start = _read(
        payload,
        _CLOCKED_INPUTS,
        _call("state_graph.value0", stream, given, *seeds, discount),
    )
    held = {
        state: _read(
            payload,
            _CLOCKED_INPUTS,
            _call("state_graph.held", stream, given, *seeds, discount, state=state),
        )
        for state in _STATES
    }
    for row, loading in enumerate((1.0, 1.5)):
        referee = solve(_clocked_referee(loading), given, seed_d)
        assert cash.values[row] == pytest.approx(referee.cashflow[stream], abs=_REFEREE)
        assert start.values[row] == pytest.approx(referee.value0[stream], abs=_REFEREE)
        for state in _STATES:
            assert held[state].values[row] == pytest.approx(
                referee.held[(state, stream)], abs=_REFEREE
            ), state


# --- rates and a discount that differ every period ----------------------------

# Two years. Period 0: active lives die at 25% and fall ill at 50%, the ill die
# at 50%. Period 1: 50%, 25% and 75%. Zero rates rise 0% to 100% over two years,
# so DF(1) = 1/1.5 and DF(2) = 0.25: v(0) = 2/3 and v(1) = 0.375. Active 1, 0.25;
# disabled 0, 0.5. Every figure below moves if either discount is read at the
# other period, if a timing is swapped, or if a move's pay is left undiscounted.
_VARYING_MOVES = [
    ("active", "dead", _col("to_dead")),
    ("active", "disabled", _col("to_ill")),
    ("disabled", "dead", _col("ill_die")),
]
_VARYING_STREAMS = [
    _while_in("start", "disabled", BOP),
    _while_in("end", "disabled", EOP),
    _on("death", [("active", "dead"), ("disabled", "dead")]),
    _while_in("premium", "active", BOP),
    _while_in("arrears", "active", EOP),
]
_VARYING_BOOK = {
    "num_proj_months": Column("i64", [3]),
    "t": Column("list[f64]", [[0.0, 1.0, 2.0]]),
    "to_dead": Column("list[f64]", [[0.25, 0.5, 0.0]]),
    "to_ill": Column("list[f64]", [[0.5, 0.25, 0.0]]),
    "ill_die": Column("list[f64]", [[0.5, 0.75, 0.0]]),
}
_VARYING_FIGURES: dict[str, dict[str, Any]] = {
    # V(1, disabled) = 1; V(0, active) = 2/3 x 0.5 x 1.
    "start": {
        "cash": [0.0, 0.5, 0.0],
        "held": {"active": [1 / 3, 0.0, 0.0], "disabled": [0.0, 0.5, 0.0]},
        "value0": 1 / 3,
    },
    # V(1, disabled) = 0.375; V(0, active) = 2/3 x 0.5 x 0.375.
    "end": {
        "cash": [0.0, 0.5, 0.0],
        "held": {"active": [0.125, 0.0, 0.0], "disabled": [0.0, 0.1875, 0.0]},
        "value0": 0.125,
    },
    # V(1, active) = 0.375 x 0.5; V(1, disabled) = 0.375 x 0.75; V(0, active) =
    # 2/3 x (0.25 x 1 + 0.5 x 0.28125 + 0.25 x 0.1875) = 7/24.
    "death": {
        "cash": [0.25, 0.5, 0.0],
        "held": {"active": [7 / 24, 0.046875, 0.0], "disabled": [0.0, 0.140625, 0.0]},
        "value0": 7 / 24,
    },
    # V(1, active) = 1; V(0, active) = 1 + 2/3 x 0.25 x 1.
    "premium": {
        "cash": [1.0, 0.25, 0.0],
        "held": {"active": [7 / 6, 0.25, 0.0], "disabled": [0.0, 0.0, 0.0]},
        "value0": 7 / 6,
    },
    # V(1, active) = 0.375; V(0, active) = 2/3 x (1 + 0.25 x 0.375) = 35/48.
    "arrears": {
        "cash": [1.0, 0.25, 0.0],
        "held": {"active": [35 / 48, 0.09375, 0.0], "disabled": [0.0, 0.0, 0.0]},
        "value0": 35 / 48,
    },
}


@pytest.mark.parametrize("stream", sorted(_VARYING_FIGURES))
def test_rates_and_a_discount_that_vary_value_to_the_hand_figures(stream: str) -> None:
    """Start, end and on a move, each period at its own rates and its own discount."""
    discount, curves = _curve([0.0, 2.0], [0.0, 1.0])
    payload = _payload(_VARYING_MOVES, _VARYING_STREAMS)
    want = _VARYING_FIGURES[stream]

    cash = _read(
        payload, _VARYING_BOOK, _call("state_graph.cashflow", stream, "active")
    )
    assert cash.values == [pytest.approx(want["cash"], abs=_HAND)]
    start = _call("state_graph.value0", stream, "active", discount)
    assert _read(payload, _VARYING_BOOK, start, curves).values == [
        pytest.approx(want["value0"], abs=_HAND)
    ]
    for state, held in want["held"].items():
        call = _call("state_graph.held", stream, "active", discount, state=state)
        assert _read(payload, _VARYING_BOOK, call, curves).values == [
            pytest.approx(held, abs=_HAND)
        ], state


# Seven months of a clocked product, every rate different every month, on a curve
# whose zero rates rise steeply enough that no two months share a discount.
_MONTHS = 6
_INCIDENCE = [0.10, 0.05, 0.20, 0.02, 0.15, 0.08, 0.0]
_MORTALITY = [0.01, 0.03, 0.005, 0.02, 0.015, 0.04, 0.0]
_RECOVERY = [0.3, 0.1, 0.25, 0.05, 0.4, 0.15, 0.0]
_ZERO_RATES = (0.01, 0.2)
_ZERO_TENOR = 0.5
_VARYING_CLOCKED_INPUTS = {
    "num_proj_months": Column("i64", [_MONTHS + 1]),
    "t": Column("list[f64]", [[k / 12 for k in range(_MONTHS + 1)]]),
    "incidence": Column("list[f64]", [_INCIDENCE]),
    "mortality": Column("list[f64]", [_MORTALITY]),
    "recovery": Column("list[f64]", [_RECOVERY]),
    "lump": Column("list[f64]", [_LUMP]),
}
_ON_CLAIM_STREAMS = {
    "at the start": _while_in(
        "at the start", "disabled", BOP, _when(_on_claim_below(2), 1.0, 0.25)
    ),
    "at the end": _while_in(
        "at the end", "disabled", EOP, _when(_on_claim_below(2), 1.0, 0.25)
    ),
    "on two moves": _on(
        "on two moves", [("active", "dead"), ("disabled", "dead")], _col("lump")
    ),
    "on one move": _on("on one move", [("disabled", "active")], _col("lump")),
    "active, at the end": _while_in("active, at the end", "active", EOP, _col("lump")),
}


def _varying_clocked_payload() -> dict[str, Any]:
    recovers_more_at_first = {
        "op": "when_then",
        "cond": _on_claim_below(1),
        "then": {
            "op": "binop",
            "kind": "mul",
            "left": _col("recovery"),
            "right": _lit(2.0),
        },
        "otherwise": _col("recovery"),
    }
    return _payload(
        [
            ("active", "dead", _col("mortality")),
            ("active", "disabled", _col("incidence")),
            ("disabled", "active", recovers_more_at_first),
            ("disabled", "dead", _col("mortality")),
        ],
        list(_ON_CLAIM_STREAMS.values()),
        clocks={"disabled": None},
        axis=_MONTHLY,
    )


def _boundary_df(t: float) -> float:
    rate = _ZERO_RATES[0] + t / _ZERO_TENOR * (_ZERO_RATES[1] - _ZERO_RATES[0])
    return (1.0 + rate) ** -t


def _varying_clocked_referee() -> RefModel:
    def prob(edge: tuple[str, str], t: int, d: int | None, _e: int | None) -> float:
        if edge == ("disabled", "active"):
            return _RECOVERY[t] * (2.0 if d == 0 else 1.0)
        return (_INCIDENCE if edge == ("active", "disabled") else _MORTALITY)[t]

    def on_claim(_t: int, d: int | None, _e: int | None) -> float:
        return 1.0 if d is not None and d < 2 else 0.25

    return RefModel(
        states=_STATES,
        clocks={"disabled": None},
        edges=(
            ("active", "dead"),
            ("active", "disabled"),
            ("disabled", "active"),
            ("disabled", "dead"),
        ),
        prob=prob,
        horizon=_MONTHS,
        v=lambda t: _boundary_df((t + 1) / 12) / _boundary_df(t / 12),
        sojourns=(
            Sojourn("at the start", "disabled", BOP, on_claim),
            Sojourn("at the end", "disabled", EOP, on_claim),
            Sojourn("active, at the end", "active", EOP, lambda t, _d, _e: _LUMP[t]),
        ),
        transitions=(
            Transition("on two moves", ("active", "dead"), lambda t: _LUMP[t]),
            Transition("on two moves", ("disabled", "dead"), lambda t: _LUMP[t]),
            Transition("on one move", ("disabled", "active"), lambda t: _LUMP[t]),
        ),
    )


@pytest.mark.parametrize(
    ("given", "seeds", "seed_d"),
    [("active", (), 0), ("disabled", (_lit(1),), 1)],
    ids=["active lives", "a claim open one month"],
)
@pytest.mark.parametrize("stream", sorted(_ON_CLAIM_STREAMS))
def test_a_clocked_product_at_varying_rates_on_a_curve_values_as_the_referee_does(
    given: str, seeds: tuple[dict[str, Any], ...], seed_d: int, stream: str
) -> None:
    discount, curves = _curve([0.0, _ZERO_TENOR], list(_ZERO_RATES))
    payload = _varying_clocked_payload()
    referee = solve(_varying_clocked_referee(), given, seed_d)

    cash = _call("state_graph.cashflow", stream, given, *seeds)
    assert _read(payload, _VARYING_CLOCKED_INPUTS, cash).values == [
        pytest.approx(referee.cashflow[stream], abs=_REFEREE)
    ]
    start = _call("state_graph.value0", stream, given, *seeds, discount)
    assert _read(payload, _VARYING_CLOCKED_INPUTS, start, curves).values == [
        pytest.approx(referee.value0[stream], abs=_REFEREE)
    ]
    for state in _STATES:
        call = _call("state_graph.held", stream, given, *seeds, discount, state=state)
        assert _read(payload, _VARYING_CLOCKED_INPUTS, call, curves).values == [
            pytest.approx(referee.held[(state, stream)], abs=_REFEREE)
        ], state


# --- the discount -------------------------------------------------------------


def _benefit(*args: dict[str, Any], state: str | None = None) -> dict[str, Any]:
    name = "state_graph.held" if state is not None else "state_graph.value0"
    return _call(name, "benefit", "active", *args, state=state)


def test_a_rate_per_policy_values_each_policy_at_its_own_rate() -> None:
    """At 100% and 300% a year v is 0.5 and 0.25: 0.25 v^2 at the start, 0.25 v held."""
    payload = _payload(_MOVES, _STREAMS)
    inputs = {"num_proj_months": Column("i64", [3, 3]), "i": Column("f64", [1.0, 3.0])}

    assert _read(payload, inputs, _benefit(_col("i"))).values == [0.0625, 0.015625]
    assert _read(payload, inputs, _benefit(_col("i"), state="disabled")).values == [
        [0.0, 0.125, 0.0],
        [0.0, 0.0625, 0.0],
    ]


def _sha(recipe: dict[str, Any]) -> str:
    """Return a recipe's ``source_sha``: the digest of its canonical JSON."""
    raw = json.dumps(
        recipe,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode()
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _curve(
    tenors: list[float], rates: list[float]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return a discount read off a linear curve at each boundary, and its entry."""
    recipe = {
        "tenors": tenors,
        "rates": rates,
        "interpolation": "linear",
        "extrapolation": "flat",
    }
    sha = _sha(recipe)
    discount = {
        "op": "call",
        "name": "curve.discount_factor",
        "args": [_col("t")],
        "attrs": {"curve": sha},
    }
    return discount, [{"kind": "curve", "source_sha": sha, "payload": recipe}]


_BOUNDARIES = {
    "num_proj_months": Column("i64", [3]),
    "t": Column("list[f64]", [[0.0, 1.0, 2.0]]),
}


def test_a_flat_curve_discounts_as_its_rate_does() -> None:
    discount, curves = _curve([0.0, 2.0], [1.0, 1.0])
    payload = _payload(_MOVES, _STREAMS)
    assert _read(payload, _BOUNDARIES, _benefit(discount), curves).values == [0.0625]


def test_a_rising_curve_discounts_each_period_by_its_forward_factor() -> None:
    """Zero rates rising 0% to 100% over two years: DF(1) = 1/1.5, DF(2) = 0.25.

    Period 0 discounts by DF(1)/DF(0) = 2/3, period 1 by DF(2)/DF(1) = 0.375:
    held in disabled at t=1 is 0.25 x 0.375, and at the start 2/3 x 0.25 x 0.375.
    """
    discount, curves = _curve([0.0, 2.0], [0.0, 1.0])
    payload = _payload(_MOVES, _STREAMS)

    assert _read(
        payload, _BOUNDARIES, _benefit(discount, state="disabled"), curves
    ).values == [pytest.approx([0.0, 0.09375, 0.0], abs=_HAND)]
    assert _read(payload, _BOUNDARIES, _benefit(discount), curves).values == [
        pytest.approx(0.0625, abs=_HAND)
    ]


def test_the_factor_at_the_first_boundary_is_read_as_one() -> None:
    """A curve first read at half a year starts from 1, not from DF(0.5)."""
    discount, curves = _curve([0.0, 2.0], [0.0, 1.0])
    inputs = {**_BOUNDARIES, "t": Column("list[f64]", [[0.5, 1.0, 2.0]])}
    payload = _payload(_MOVES, _STREAMS)
    assert _read(payload, inputs, _benefit(discount), curves).values == [
        pytest.approx(0.0625, abs=_HAND)
    ]


def test_each_policy_reads_a_curve_over_its_own_boundaries() -> None:
    """A policy of two periods as above, and one of a single period at v = 2/3.

    A benefit paid while disabled starts in the second period, so the one-period
    policy pays none. On a death from either state the longer run is V(1, active)
    = 0.375 x 0.25, V(1, disabled) = 0.375 x 0.5 and V(0, active) = 2/3 x (0.25 x
    1 + 0.25 x 0.1875 + 0.5 x 0.09375) = 11/48; the shorter 2/3 x 0.25.
    """
    discount, curves = _curve([0.0, 2.0], [0.0, 1.0])
    inputs = {
        "num_proj_months": Column("i64", [3, 2]),
        "t": Column("list[f64]", [[0.0, 1.0, 2.0], [0.0, 1.0]]),
    }
    payload = _payload(_MOVES, _STREAMS)
    assert _read(payload, inputs, _benefit(discount), curves).values == [
        pytest.approx(0.0625, abs=_HAND),
        0.0,
    ]
    death = _call("state_graph.value0", "death", "active", discount)
    assert _read(payload, inputs, death, curves).values == [
        pytest.approx(11 / 48, abs=_HAND),
        pytest.approx(1 / 6, abs=_HAND),
    ]


@pytest.mark.parametrize(
    ("discount", "inputs", "code"),
    [
        (
            _col("i"),
            {"i": Column("list[f64]", [[0.04, 0.04, 0.04]])},
            "state-graph-discount-per-period",
        ),
        (_lit(-1.0), {}, "state-graph-discount-domain"),
        (_col("i"), {"i": Column("f64", [math.nan])}, "state-graph-discount-domain"),
        (_col("i"), {"i": Column("f64", [None])}, "state-graph-discount-domain"),
        (_lit(value=True), {}, "state-graph-discount-domain"),
        (_lit("x"), {}, "state-graph-discount-domain"),
        (_lit(math.inf), {}, "state-graph-discount-domain"),
        (_col("absent"), {}, "state-graph-capability"),
    ],
    ids=[
        "a rate per period",
        "-100%",
        "NaN",
        "null",
        "a flag",
        "text",
        "infinity",
        "no column",
    ],
)
def test_a_discount_that_is_no_annual_rate_is_refused(
    discount: dict[str, Any], inputs: dict[str, Column], code: str
) -> None:
    payload = _payload(_MOVES, _STREAMS)
    assert _refusal(payload, {**_YEARS, **inputs}, _benefit(discount)) == code


@pytest.mark.parametrize(
    ("boundaries", "dtype"),
    [
        ([0.0, 1.0, None], "list[f64]"),
        ([0.0, 1.0, math.nan], "list[f64]"),
        (1.0, "f64"),
    ],
    ids=["a null factor", "a NaN factor", "one value per policy"],
)
def test_a_curve_s_factors_that_are_no_discount_are_refused(
    boundaries: object, dtype: str
) -> None:
    discount, curves = _curve([0.0, 2.0], [1.0, 1.0])
    inputs = {**_YEARS, "t": Column(dtype, [boundaries])}
    payload = _payload(_MOVES, _STREAMS)
    assert _refusal(payload, inputs, _benefit(discount), curves) == (
        "state-graph-discount-domain"
    )


def test_a_curve_s_first_factor_is_not_read() -> None:
    """DF(t_0) is read as 1, so nothing at the first boundary can refuse."""
    discount, curves = _curve([0.0, 2.0], [0.0, 1.0])
    inputs = {**_YEARS, "t": Column("list[f64]", [[None, 1.0, 2.0]])}
    payload = _payload(_MOVES, _STREAMS)
    assert _read(payload, inputs, _benefit(discount), curves).values == [
        pytest.approx(0.0625, abs=_HAND)
    ]


def _month_end_grid(periods: int, frequency: str) -> tuple[str, dict[str, Any]]:
    """Return a shared calendar grid anchored on month end: its sha and its entry.

    The grid a projection lays from a start date and a count of periods.
    """
    recipe = {
        "kind": "from_calendar_grid",
        "frequency": frequency,
        "calendar": "NullCalendar",
        "convention": "Unadjusted",
        "day_count": "OneTwelfth",
        "n_periods": periods,
        "anchor": "month_end",
        "start_date": "2025-01-31",
    }
    sha = _sha(recipe)
    return sha, {"kind": "schedule", "source_sha": sha, "payload": recipe}


def _on_the_grid(name: str, sha: str) -> dict[str, Any]:
    return {"op": "call", "name": name, "args": [], "attrs": {"schedule": sha}}


@pytest.mark.parametrize(
    ("name", "dtype", "values"),
    [
        ("projection_frame.t_years", "list[f64]", [0.0, 1.0, 2.0]),
        ("projection_frame.year_fractions", "list[f64]", [1.0, 1.0]),
        ("projection_frame.anniversary_mask", "list[bool]", [True, True]),
        ("schedule.year_fractions", "list[f64]", [1.0, 1.0]),
    ],
    ids=["t_years", "year fractions", "anniversary mask", "the schedule's fractions"],
)
def test_what_a_month_end_grid_states_with_no_date_is_read(
    name: str, dtype: str, values: list[object]
) -> None:
    """Section 11.1.37 keeps other anchors out of its boundary dates, and no further.

    Times, fractions and masks are counted in periods of m months, which the
    recipe states whatever day each boundary falls on.
    """
    sha, entry = _month_end_grid(2, "1Y")
    answer = Reader(_YEARS, [entry], {}).evaluate(_on_the_grid(name, sha))
    assert (answer.dtype, answer.values) == (dtype, [values])


@pytest.mark.parametrize(
    "columns",
    [
        {"num_proj_months": Column("i64", [3])},
        {"num_proj_months": Column("i64", [])},
        {},
    ],
    ids=["a policy", "no policy", "no column"],
)
@pytest.mark.parametrize(
    "name",
    [
        "projection_frame.period_dates",
        "schedule.period_dates",
        "schedule.per_policy_period_dates",
    ],
)
def test_the_boundary_dates_of_a_month_end_grid_are_refused(
    name: str, columns: dict[str, Column]
) -> None:
    """From the recipe alone: the refusal needs no row of the book."""
    sha, entry = _month_end_grid(2, "1Y")
    with pytest.raises(DomainRefusal) as refused:
        Reader(columns, [entry], {}).evaluate(_on_the_grid(name, sha))
    assert str(refused.value) == "schedule-anchor-capability"


@pytest.mark.parametrize(
    ("name", "flag"),
    [("schedule.is_in_force", True), ("schedule.contract_boundary", False)],
    ids=["in force", "at the boundary"],
)
@pytest.mark.parametrize(
    "attrs", [{}, {"end_date_column": "ended"}], ids=["no end date", "an end date"]
)
def test_a_month_end_grid_is_in_force_every_period(
    name: str, *, flag: bool, attrs: dict[str, str]
) -> None:
    """Section 11.1.37 compares an end date on an inception grid and on no other.

    The end date lies before the projection, and neither flag reads it. The
    boundary is the flag's complement, not the flag.
    """
    sha, entry = _month_end_grid(2, "1Y")
    columns = {**_YEARS, "ended": Column("date", ["2020-01-01"])}
    call = _on_the_grid(name, sha)
    call["attrs"].update(attrs)
    answer = Reader(columns, [entry], {}).evaluate(call)
    assert (answer.dtype, answer.values) == ("list[bool]", [[flag, flag]])


def test_a_curve_read_at_a_month_end_grid_s_boundaries_discounts_its_periods() -> None:
    """The ordinary curve reserve, on an annual grid: v is 2/3, then 0.375.

    The discount is the curve read at ``projection_frame.t_years``, as a curve
    taken whole is published. The benefit's value is as on the rising curve.
    """
    sha, entry = _month_end_grid(2, "1Y")
    discount, curves = _curve([0.0, 2.0], [0.0, 1.0])
    discount["args"] = [_on_the_grid("projection_frame.t_years", sha)]
    payload = _payload(_MOVES, _STREAMS)

    assert _read(payload, _YEARS, _benefit(discount), [*curves, entry]).values == [
        pytest.approx(0.0625, abs=_HAND)
    ]
    held = _benefit(discount, state="disabled")
    assert _read(payload, _YEARS, held, [*curves, entry]).values == [
        pytest.approx([0.0, 0.09375, 0.0], abs=_HAND)
    ]


@pytest.mark.parametrize(
    "rate",
    [None, math.nan, math.inf, -1.0, -2.0, True, "text"],
    ids=["null", "NaN", "infinity", "-100%", "-200%", "a flag", "text"],
)
def test_a_policy_with_one_boundary_reads_no_rate(rate: object) -> None:
    """One boundary is no period: nothing is discounted, so its rate is not read.

    The value of no payment is 0.0 and the reserve held is the one boundary's
    0.0. The other policy, at 100% a year, values as the hand figures do.
    """
    payload = _payload(_MOVES, _STREAMS)
    inputs = {
        "num_proj_months": Column("i64", [1, 3]),
        "i": Column("f64", [rate, 1.0]),
    }
    assert _read(payload, inputs, _benefit(_col("i"))).values == [0.0, 0.0625]
    assert _read(payload, inputs, _benefit(_col("i"), state="disabled")).values == [
        [0.0],
        [0.0, 0.125, 0.0],
    ]


@pytest.mark.parametrize(
    ("counts", "rates"),
    [([1], [[0.04]]), ([0], [[]]), ([], [])],
    ids=["one boundary", "no boundary", "no policy"],
)
def test_a_rate_per_period_is_refused_whatever_the_book(
    counts: list[int], rates: list[list[float]]
) -> None:
    """Which form a discount takes is the operand's, read before any policy's run."""
    payload = _payload(_MOVES, _STREAMS)
    inputs = {
        "num_proj_months": Column("i64", counts),
        "i": Column("list[f64]", rates),
    }
    assert _refusal(payload, inputs, _benefit(_col("i"))) == (
        "state-graph-discount-per-period"
    )


@pytest.mark.parametrize(
    ("counts", "boundaries"),
    [([1], [0.0]), ([0], [0.0]), ([], [])],
    ids=["one boundary", "no boundary", "no policy"],
)
def test_a_curve_read_at_one_value_a_policy_is_refused_whatever_the_book(
    counts: list[int], boundaries: list[float]
) -> None:
    discount, curves = _curve([0.0, 2.0], [1.0, 1.0])
    payload = _payload(_MOVES, _STREAMS)
    inputs = {
        "num_proj_months": Column("i64", counts),
        "t": Column("f64", boundaries),
    }
    assert _refusal(payload, inputs, _benefit(discount), curves) == (
        "state-graph-discount-domain"
    )


@pytest.mark.parametrize(
    ("rate", "step"),
    [(-0.999999999, 100.0), (10**400, 1.0)],
    ids=["just above -100% on a long step", "past a double"],
)
def test_a_rate_no_double_can_carry_is_refused(rate: object, step: float) -> None:
    axis = {**_ANNUAL, "frequency": None, "step_years": step}
    payload = _payload(_MOVES, _STREAMS, axis=axis)
    inputs = {**_YEARS, "i": Column("f64", [rate])}
    assert _refusal(payload, inputs, _benefit(_col("i"))) == (
        "state-graph-discount-domain"
    )


@pytest.mark.parametrize(
    ("word", "token"),
    [
        ("monthly", "1M"),
        ("quarterly", "3M"),
        ("semi-annual", "6M"),
        ("annual", "1Y"),
    ],
)
def test_a_cadence_in_the_shorthand_is_the_same_cadence(word: str, token: str) -> None:
    """Section 11.1.37: a token already in the shorthand is itself."""
    start = _benefit(_lit(1.0))

    def valued(frequency: str) -> list[float]:
        axis = {**_ANNUAL, "frequency": frequency}
        return _read(_payload(_MOVES, _STREAMS, axis=axis), _YEARS, start).values

    assert valued(token) == valued(word)


@pytest.mark.parametrize("token", ["1W", "1D"])
def test_a_week_and_a_day_in_the_shorthand_have_no_length_in_years(token: str) -> None:
    axis = {**_ANNUAL, "frequency": token}
    payload = _payload(_MOVES, _STREAMS, axis=axis)
    assert _refusal(payload, _YEARS, _benefit(_lit(0.04))) == (
        "state-graph-axis-capability"
    )


def test_a_policy_with_one_boundary_still_holds_one_factor_of_a_curve() -> None:
    """T + 1 factors for a run of none is one: a curve is read whole on every run."""
    discount, curves = _curve([0.0, 2.0], [1.0, 1.0])
    payload = _payload(_MOVES, _STREAMS)
    one = {"num_proj_months": Column("i64", [1]), "t": Column("list[f64]", [[0.0]])}
    assert _read(payload, one, _benefit(discount), curves).values == [0.0]

    two = {**one, "t": Column("list[f64]", [[0.0, 1.0]])}
    assert _refusal(payload, two, _benefit(discount), curves) == (
        "state-graph-period-count"
    )


def test_any_discount_on_an_axis_with_no_length_in_years_is_refused() -> None:
    payload = _payload(_MOVES, _STREAMS, axis={**_ANNUAL, "frequency": "weekly"})
    assert (
        _refusal(payload, _YEARS, _benefit(_lit(0.04))) == "state-graph-axis-capability"
    )
    cash = _read(payload, _YEARS, _call("state_graph.cashflow", "benefit", "active"))
    assert cash.values == [[0.0, 0.25, 0.0]]


def test_a_curve_s_factors_of_another_length_are_refused() -> None:
    discount, curves = _curve([0.0, 2.0], [1.0, 1.0])
    inputs = {**_BOUNDARIES, "t": Column("list[f64]", [[0.0, 1.0]])}
    payload = _payload(_MOVES, _STREAMS)
    assert (
        _refusal(payload, inputs, _benefit(discount), curves)
        == "state-graph-period-count"
    )


# --- a valuation the product cannot hold --------------------------------------


def test_a_valuation_the_product_cannot_hold_is_refused() -> None:
    payload = _payload(_MOVES, _STREAMS)
    assert (
        _refusal(payload, _YEARS, _call("state_graph.cashflow", "pension", "active"))
        == "state-graph-payment"
    )
    assert (
        _refusal(payload, _YEARS, _benefit(_lit(1.0), state="retired"))
        == "state-graph-valuation"
    )
    assert (
        _refusal(
            payload,
            _YEARS,
            _call("state_graph.value0", "benefit", "retired", _lit(1.0)),
        )
        == "state-graph-valuation"
    )
    assert _refusal(payload, _YEARS, _benefit()) == "state-graph-valuation"
    no_state = _call("state_graph.held", "benefit", "active", _lit(1.0))
    assert _refusal(payload, _YEARS, no_state) == "state-graph-valuation"
    an_operand_too_many = _call("state_graph.cashflow", "benefit", "active", _lit(1.0))
    assert _refusal(payload, _YEARS, an_operand_too_many) == "state-graph-valuation"


@pytest.mark.parametrize(
    ("payment", "code"),
    [
        (
            {
                **_while_in("benefit", "disabled", EOP),
                "on": [{"from": "active", "to": "dead"}],
            },
            "state-graph-capability",
        ),
        (
            {**_on("death", [("active", "dead")]), "timing": BOP},
            "state-graph-capability",
        ),
        (_on("death", [("dead", "active")]), "state-graph-capability"),
        (
            {**_while_in("benefit", "disabled", EOP), "sign": 2},
            "state-graph-capability",
        ),
        (_while_in("benefit", "retired", EOP), "state-graph-capability"),
        (
            _while_in("benefit", "disabled", EOP, _col("missing")),
            "state-graph-capability",
        ),
        (
            _while_in("benefit", "active", BOP, _on_claim_below(2)),
            "state-graph-cell-domain",
        ),
        (
            _on("death", [("active", "dead")], _on_claim_below(2)),
            "state-graph-cell-domain",
        ),
        ("benefit", "state-graph-capability"),
        (
            {**_while_in("benefit", "disabled", EOP), "name": 7},
            "state-graph-capability",
        ),
        (
            {"name": "benefit", "sign": 1, "timing": EOP, "pattern": None},
            "state-graph-capability",
        ),
        ({**_on("death", []), "on": []}, "state-graph-capability"),
        (
            {**_on("death", []), "on": [{"from": ["active"], "to": "dead"}]},
            "state-graph-capability",
        ),
        (
            {**_while_in("benefit", "disabled", EOP), "timing": "mid_period"},
            "state-graph-capability",
        ),
        (
            {**_while_in("benefit", "disabled", EOP), "pattern": 1.0},
            "state-graph-capability",
        ),
        (
            {**_while_in("benefit", "disabled", EOP), "pattern": {}},
            "state-graph-capability",
        ),
    ],
    ids=[
        "in a state and on a move",
        "on a move at the start",
        "on an undeclared move",
        "a sign of 2",
        "in an undeclared state",
        "a pattern reading a column not given",
        "the clock read where there is none",
        "the clock read on a move",
        "not an object",
        "a name that is not text",
        "neither in a state nor on a move",
        "on no move",
        "on a move that is not two names",
        "a timing of neither kind",
        "a pattern that is not a tree",
        "a pattern that is an empty tree",
    ],
)
def test_a_payment_the_reader_cannot_read_is_refused(
    payment: dict[str, Any], code: str
) -> None:
    payload = _payload(_MOVES, [payment, _while_in("premium", "active", BOP)])
    call = _call("state_graph.cashflow", "premium", "active")
    assert _refusal(payload, _YEARS, call) == code


def test_a_pattern_on_a_clocked_state_that_reads_another_value_is_refused() -> None:
    running = {"op": "call", "name": "cum_sum", "args": [_col("lump")], "attrs": {}}
    payload = _payload(
        _MOVES,
        [_while_in("benefit", "disabled", EOP, running)],
        clocks={"disabled": None},
    )
    inputs = {**_YEARS, "lump": Column("list[f64]", [[1.0, 2.0, 3.0]])}
    call = _call("state_graph.cashflow", "benefit", "active")
    assert _refusal(payload, inputs, call) == "state-graph-cell-domain"


def test_a_list_literal_on_a_clocked_state_is_refused() -> None:
    """A list holds a value per period, which no cell of the clock has."""
    three = {"op": "lit", "values": [0.1, 0.2, 0.3]}
    as_a_rate = _payload(
        [*_MOVES[:2], ("disabled", "dead", three)],
        [_while_in("benefit", "disabled", EOP)],
        clocks={"disabled": None},
    )
    as_a_pattern = _payload(
        _MOVES,
        [_while_in("benefit", "disabled", EOP, three)],
        clocks={"disabled": None},
    )
    call = _call("state_graph.cashflow", "benefit", "active")
    assert _refusal(as_a_rate, _YEARS, call) == "state-graph-cell-domain"
    assert _refusal(as_a_pattern, _YEARS, call) == "state-graph-cell-domain"


def test_an_empty_tree_as_a_rate_is_refused() -> None:
    payload = _payload([*_MOVES[:2], ("disabled", "dead", {})], [])
    call = _call("state_graph.cashflow", "benefit", "active")
    assert _refusal(payload, _YEARS, call) == "state-graph-capability"


@pytest.mark.parametrize("value", [None, "text"], ids=["null", "text"])
def test_a_pattern_a_life_reads_that_is_no_number_is_refused(value: object) -> None:
    payload = _payload(_MOVES, [_while_in("benefit", "disabled", EOP, _lit(value))])
    call = _call("state_graph.cashflow", "benefit", "active")
    assert _refusal(payload, _YEARS, call) == "state-graph-rate-domain"


def test_a_pattern_no_life_reads_may_be_null() -> None:
    """The per-period pattern is null at t=0, when nobody is disabled yet."""
    payload = _payload(_MOVES, [_while_in("benefit", "disabled", EOP, _col("level"))])
    inputs = {**_YEARS, "level": Column("list[f64]", [[None, 2.0, None]])}
    cash = _read(payload, inputs, _call("state_graph.cashflow", "benefit", "active"))
    assert cash.values == [[0.0, 0.5, 0.0]]


def test_a_pattern_that_is_nan_comes_to_nan_on_every_value_that_reads_it() -> None:
    """A pattern is a number or it is refused: the reader does not hold it finite.

    A producer refuses a pattern that is not a finite number by name, so no
    published case holds one. Read here it stays visible rather than turning
    into a value: it reaches the cash, the reserve held and the start, from the
    first period a life is in the state.
    """
    payload = _payload(_MOVES, [_while_in("benefit", "disabled", EOP, _col("level"))])
    inputs = {**_YEARS, "level": Column("f64", [math.nan])}
    cash = _read(payload, inputs, _call("state_graph.cashflow", "benefit", "active"))
    held = _read(payload, inputs, _benefit(_lit(1.0), state="disabled"))
    start = _read(payload, inputs, _benefit(_lit(1.0)))

    assert cash.values[0][0] == 0.0
    assert math.isnan(cash.values[0][1])
    assert math.isnan(held.values[0][1])
    assert math.isnan(start.values[0])


def test_occupancy_refuses_a_payment_it_cannot_read_though_it_reads_none() -> None:
    """The product is read whole, so one bad stream refuses every line reading it."""
    payload = _payload(_MOVES, [_while_in("benefit", "retired", EOP)])
    call = {
        "op": "call",
        "name": "state_graph.occupancy",
        "args": [],
        "attrs": {"fingerprint": _FINGERPRINT, "state": "active", "given": "active"},
    }
    assert _refusal(payload, _YEARS, call) == "state-graph-capability"


def test_a_stream_named_twice_is_refused() -> None:
    payload = _payload(
        _MOVES,
        [_while_in("benefit", "disabled", EOP), _while_in("benefit", "active", BOP)],
    )
    call = _call("state_graph.cashflow", "benefit", "active")
    assert _refusal(payload, _YEARS, call) == "state-graph-capability"


# --- edges of the book --------------------------------------------------------


def test_a_policy_with_no_period_values_nothing_and_an_empty_book_no_rows() -> None:
    payload = _payload(_MOVES, _STREAMS)
    counts = {"num_proj_months": Column("i64", [0, 1])}
    assert _read(
        payload, counts, _call("state_graph.cashflow", "benefit", "active")
    ).values == [
        [],
        [0.0],
    ]
    assert _read(payload, counts, _benefit(_lit(1.0), state="disabled")).values == [
        [],
        [0.0],
    ]
    assert _read(payload, counts, _benefit(_lit(1.0))).values == [0.0, 0.0]

    empty = {"num_proj_months": Column("i64", [])}
    for call, dtype in (
        (_call("state_graph.cashflow", "benefit", "active"), "list[f64]"),
        (_benefit(_lit(1.0), state="disabled"), "list[f64]"),
        (_benefit(_lit(1.0)), "f64"),
    ):
        answer = _read(payload, empty, call)
        assert (answer.dtype, answer.values) == (dtype, [])


def test_no_value_is_negative_zero() -> None:
    """A negative pattern in a state reached by no life: every zero is +0.0."""
    payload = _payload(
        [
            ("active", "dead", _lit(0.5)),
            ("active", "disabled", _lit(0.0)),
            ("disabled", "dead", _lit(0.5)),
        ],
        [_while_in("benefit", "disabled", BOP, _lit(-1.0))],
    )
    cash = _read(payload, _YEARS, _call("state_graph.cashflow", "benefit", "active"))
    held = _read(payload, _YEARS, _benefit(_lit(1.0), state="disabled"))
    start = _read(payload, _YEARS, _benefit(_lit(1.0)))
    for value in [*cash.values[0], *held.values[0], *start.values]:
        assert value == 0.0
        assert math.copysign(1.0, value) == 1.0, value


def test_a_pattern_on_a_state_with_no_clock_is_read_only_where_lives_are() -> None:
    """A premium loading by age stops at the last age a life is active.

    Ages 40 and 41 load the premium 2 and 4; the policy is 42 at its last
    boundary, where nothing is paid, and the table has no row for 42.
    """
    tree, tables = _table_read("reader_premium_loading", [40, 41], [2.0, 4.0])
    payload = _payload(_MOVES, [_while_in("premium", "active", BOP, tree)])
    inputs = {**_YEARS, "age": Column("list[i64]", [[40, 41, 42]])}
    cash = _read(
        payload, inputs, _call("state_graph.cashflow", "premium", "active"), tables
    )
    assert cash.values == [[2.0, 2.0, 0.0]]


def test_a_pattern_on_a_move_is_read_only_where_lives_are() -> None:
    """A lump by age stops at the last age a life is active or disabled.

    Ages 40 and 41 pay 2 and 4; at 42, the last boundary, no life moves. Cash
    is the deaths each period times the lump: 0.25 x 2, then 0.25 x 4.
    """
    tree, tables = _table_read("reader_lump_by_age", [40, 41], [2.0, 4.0])
    payload = _payload(
        _MOVES, [_on("death", [("active", "dead"), ("disabled", "dead")], tree)]
    )
    inputs = {**_YEARS, "age": Column("list[i64]", [[40, 41, 42]])}
    cash = _read(
        payload, inputs, _call("state_graph.cashflow", "death", "active"), tables
    )
    assert cash.values == [[0.5, 1.0, 0.0]]


def test_a_rate_and_a_pattern_that_read_across_periods_stay_on_the_whole_run() -> None:
    """The running total at t reads t's and earlier, so it is read over the run.

    Levels 1, 2 and 4 total 1, 3, 7. A pattern of that total on the 0.5 active
    at t=1 pays 1.5; a rate of a tenth of it takes 0.1 and then 0.3 of the lives.
    """
    running = {"op": "call", "name": "cum_sum", "args": [_col("level")], "attrs": {}}
    inputs = {**_YEARS, "level": Column("list[f64]", [[1.0, 2.0, 4.0]])}

    paid = _payload(_MOVES, [_while_in("premium", "active", BOP, running)])
    cash = _read(paid, inputs, _call("state_graph.cashflow", "premium", "active"))
    assert cash.values == [pytest.approx([1.0, 1.5, 0.0], abs=_HAND)]

    tenth = {"op": "binop", "kind": "mul", "left": running, "right": _lit(0.1)}
    rated = _payload(
        [
            ("active", "dead", tenth),
            ("active", "disabled", _lit(0.0)),
            ("disabled", "dead", _lit(0.0)),
        ],
        [_on("death", [("active", "dead")])],
    )
    cash = _read(rated, inputs, _call("state_graph.cashflow", "death", "active"))
    assert cash.values == [pytest.approx([0.1, 0.27, 0.0], abs=_HAND)]


def test_a_rate_written_as_a_literal_list_is_read_at_its_period() -> None:
    """A list of three rates is one per period: 25% of lives, then half the rest."""
    rates = {"op": "lit", "values": [0.25, 0.5, 0.0]}
    payload = _payload(
        [
            ("active", "dead", rates),
            ("active", "disabled", _lit(0.0)),
            ("disabled", "dead", _lit(0.0)),
        ],
        [_on("death", [("active", "dead")])],
    )
    cash = _read(payload, _YEARS, _call("state_graph.cashflow", "death", "active"))
    assert cash.values == [[0.25, 0.375, 0.0]]


def test_a_payment_in_an_absorbing_state_is_valued_as_any_other() -> None:
    """Section 17 states no exception: 0.25 are dead at t=1 and paid at its start."""
    payload = _payload(_MOVES, [_while_in("pension", "dead", BOP)])
    cash = _read(payload, _YEARS, _call("state_graph.cashflow", "pension", "active"))
    start = _call("state_graph.value0", "pension", "active", _lit(1.0))
    assert cash.values == [[0.0, 0.25, 0.0]]
    assert _read(payload, _YEARS, start).values == [0.125]


def test_a_stream_on_a_move_out_of_a_clocked_state_is_paid_at_every_count() -> None:
    """Exits at 50% at any count, a lump of 1 on recovery: every count pays."""
    payload = _payload(
        [("active", "disabled", _lit(0.5)), ("disabled", "active", _lit(0.5))],
        [_on("back", [("disabled", "active")])],
        clocks={"disabled": None},
    )
    four_boundaries = {"num_proj_months": Column("i64", [4])}
    cash = _read(
        payload, four_boundaries, _call("state_graph.cashflow", "back", "active")
    )
    assert cash.values == [[0.0, 0.25, 0.25, 0.0]]


# --- a null inside a condition ------------------------------------------------

# Section 11.1.27 gives a column holding a value per period its own null policy:
# a condition with no truth value selects nothing, where one value per policy
# would take the otherwise. Reading a period must not change which column it is.
_ABOVE = {"op": "binop", "kind": "gt", "left": _col("x"), "right": _lit(0.5)}
_LIVES_FLAG = {"op": "binop", "kind": "gt", "left": _col("y"), "right": _lit(0.0)}
_NO_FLAG = {"op": "binop", "kind": "lt", "left": _col("y"), "right": _lit(0.0)}
_QUARTER = _lit(0.25)
_CONDITIONS = {
    "a comparison": _ABOVE,
    "and": {"op": "binop", "kind": "and", "left": _LIVES_FLAG, "right": _ABOVE},
    "or": {"op": "binop", "kind": "or", "left": _NO_FLAG, "right": _ABOVE},
    "eq": {"op": "binop", "kind": "eq", "left": _col("x"), "right": _QUARTER},
    "ne": {"op": "binop", "kind": "ne", "left": _col("x"), "right": _QUARTER},
}


def _rate_out_of(state: str, tree: dict[str, Any], clocks: dict[str, None]) -> dict:
    moves = {
        "active": [("active", "dead", tree), ("active", "disabled", _lit(0.25))],
        "disabled": [
            ("active", "dead", _lit(0.25)),
            ("active", "disabled", _lit(0.25)),
            ("disabled", "dead", tree),
        ],
    }[state]
    return _payload(moves, [_while_in("premium", "active", BOP)], clocks=clocks)


def _pattern_on(where: str, tree: dict[str, Any], clocks: dict[str, None]) -> dict:
    stream = {
        "active": _while_in("premium", "active", BOP, tree),
        "disabled": _while_in("premium", "disabled", EOP, tree),
        "a move": _on("premium", [("active", "dead")], tree),
    }[where]
    return _payload(_MOVES, [stream], clocks=clocks)


_ON_A_CLAIM = {"disabled": None}
_READS = {
    "a rate": lambda tree: _rate_out_of("active", tree, {}),
    "a clocked rate": lambda tree: _rate_out_of("disabled", tree, _ON_A_CLAIM),
    "a pattern": lambda tree: _pattern_on("active", tree, {}),
    "a clocked pattern": lambda tree: _pattern_on("disabled", tree, _ON_A_CLAIM),
    "a pattern on a move": lambda tree: _pattern_on("a move", tree, {}),
}


def _conditions_on(x: list[float | None]) -> dict[str, Column]:
    return {
        **_YEARS,
        "x": Column("list[f64]", [x]),
        "y": Column("list[f64]", [[1.0, 1.0, 1.0]]),
    }


@pytest.mark.parametrize("condition", sorted(_CONDITIONS))
@pytest.mark.parametrize("read", sorted(_READS))
def test_a_null_inside_a_condition_a_life_reads_is_refused(
    read: str, condition: str
) -> None:
    """Null at t=1, where both the active and the disabled hold lives."""
    tree = _when(_CONDITIONS[condition], 0.1, 0.2)
    call = _call("state_graph.cashflow", "premium", "active")
    assert _refusal(_READS[read](tree), _conditions_on([0.25, None, 0.75]), call) == (
        "state-graph-rate-domain"
    )


@pytest.mark.parametrize("read", sorted(_READS))
def test_a_null_inside_a_condition_no_life_reads_is_not_read(read: str) -> None:
    """Null at the last boundary, where no period is left to read it."""
    tree = _when(_ABOVE, 0.1, 0.2)
    call = _call("state_graph.cashflow", "premium", "active")
    answer = _read(_READS[read](tree), _conditions_on([0.25, 0.75, None]), call)
    assert answer.values[0][-1] == 0.0


def test_a_condition_reads_its_own_period_on_a_clock() -> None:
    """Half the lives fall ill in period 0 and die at 10% in period 1: x is 0.75."""
    payload = _payload(
        [
            ("active", "disabled", _lit(0.5)),
            ("disabled", "dead", _when(_ABOVE, 0.1, 0.2)),
        ],
        [_on("death", [("disabled", "dead")])],
        clocks={"disabled": None},
    )
    inputs = {**_YEARS, "x": Column("list[f64]", [[0.25, 0.75, 0.25]])}
    cash = _read(payload, inputs, _call("state_graph.cashflow", "death", "active"))
    assert cash.values == [[0.0, 0.05, 0.0]]


# --- a seeded claim's value at entry, read by a pattern -------------------------


@pytest.mark.parametrize(
    ("timing", "discounted"),
    [(BOP, Fraction(1)), (EOP, Fraction(1, 2))],
    ids=["at the start", "at the end"],
)
def test_a_pattern_reads_a_seeded_value_at_entry_and_a_new_claim_its_own(
    timing: str, discounted: Fraction
) -> None:
    """A claim open a year at a benefit of 3; a new claim fixes the level it enters at.

    Annual, v = 1/2. The ill recover at 1/2 and die at 1/4; the active fall ill
    at 1/2. The level is 10, 20, 40, 80 by period, so a claim opened in period
    1 is first in the state at t=2 and is paid 40; the seeded lives are paid 3
    for as long as they stay, and share no cell with it.

    Seeded lives 1, 1/4, 1/16; active 0, 1/2, 3/8; new claims 0, 0, 1/4. Paying
    at the start, V(2, seeded) = 3, V(2, new) = 40, V(1, active) = 1/2 x 1/2 x
    40 = 10, V(1, seeded) = 3 + 1/2 x 1/4 x 3 = 27/8 and V(0, seeded) = 3 + 1/2
    x (1/4 x 27/8 + 1/2 x 10) = 379/64. Paying at the end halves each of them.
    """
    level = {"op": "at_entry", "name": "level"}
    payload = {
        **_payload(
            [
                ("active", "disabled", _lit(0.5)),
                ("disabled", "active", _lit(0.5)),
                ("disabled", "dead", _lit(0.25)),
            ],
            [_while_in("benefit", "disabled", timing, level)],
            clocks={"disabled": None},
        ),
        "entries": [{"state": "disabled", "name": "level", "expr": _col("level")}],
    }
    inputs = {
        "num_proj_months": Column("i64", [4]),
        "level": Column("list[f64]", [[10.0, 20.0, 40.0, 80.0]]),
    }
    seeds = (_lit(1), _lit(3.0))
    rate = _lit(1.0)

    def exact(*figures: Fraction) -> list[float]:
        return [float(figure * discounted) for figure in figures]

    cash = _call("state_graph.cashflow", "benefit", "disabled", *seeds)
    assert _read(payload, inputs, cash).values == [
        [3.0, 0.75, float(Fraction(163, 16)), 0.0]
    ]
    start = _call("state_graph.value0", "benefit", "disabled", *seeds, rate)
    assert _read(payload, inputs, start).values == exact(Fraction(379, 64))
    held = {
        state: _call(
            "state_graph.held", "benefit", "disabled", *seeds, rate, state=state
        )
        for state in ("active", "disabled")
    }
    assert _read(payload, inputs, held["disabled"]).values == [
        exact(Fraction(379, 64), Fraction(27, 32), Fraction(163, 16), Fraction(0))
    ]
    assert _read(payload, inputs, held["active"]).values == [
        exact(Fraction(0), Fraction(5), Fraction(0), Fraction(0))
    ]


# --- a projection to an attained age ------------------------------------------


def _by_age(**recipe: object) -> tuple[str, dict[str, Any]]:
    """Return a per-policy grid running each policy to an attained age, quarterly."""
    written = {
        "kind": "per_policy_grid",
        "frequency": "3M",
        "calendar": "NullCalendar",
        "convention": "Unadjusted",
        "day_count": "OneTwelfth",
        "start_date": "2025-01-01",
        "until_kind": "maximum_age",
        "issue_age_column": "issue_age",
        **recipe,
    }
    sha = _sha(written)
    return sha, {"kind": "schedule", "source_sha": sha, "payload": written}


def _ages(*ages: float | None) -> dict[str, Column]:
    return {"issue_age": Column("f64", list(ages))}


def test_a_maximum_age_axis_counts_whole_years_to_the_age() -> None:
    """Age 100: 2.5 years truncates to 2, 8 quarters; 5 years is 20; at or past it, 0.

    A policy with no issue age has a count of zero too, as a null term has.
    """
    sha, entry = _by_age(maximum_age=100)
    count = Reader(_ages(97.5, 95, 100, 103, None), [entry], {}).evaluate(
        _on_the_grid("schedule.per_policy_period_count", sha)
    )
    assert count.values == [8, 20, 0, 0, 0]
    times = Reader(_ages(99.5, 99), [entry], {}).evaluate(
        _on_the_grid("projection_frame.t_years", sha)
    )
    assert times.values == [[0.0], [0.0, 0.25, 0.5, 0.75, 1.0]]


def test_a_maximum_age_axis_reads_each_policy_s_own_age() -> None:
    """Ages in a column: 99 less 97 is 2 years; a policy with no age counts zero."""
    sha, entry = _by_age(until_value_column="stops_at")
    columns = {**_ages(97, 95), "stops_at": Column("f64", [99, None])}
    count = Reader(columns, [entry], {}).evaluate(
        _on_the_grid("schedule.per_policy_period_count", sha)
    )
    assert count.values == [8, 0]


def test_the_boundary_dates_of_a_maximum_age_axis() -> None:
    sha, entry = _by_age(maximum_age=100)
    dates = Reader(_ages(99.5, 99), [entry], {}).evaluate(
        _on_the_grid("schedule.per_policy_period_dates", sha)
    )
    assert dates.values[0] == ["2025-01-01"]
    assert dates.values[1] == [
        "2025-01-01",
        "2025-04-01",
        "2025-07-01",
        "2025-10-01",
        "2026-01-01",
    ]


@pytest.mark.parametrize(
    "ages",
    [(None,), (101,), (100.5,)],
    ids=["no issue age", "past the age", "past it by less than a year"],
)
def test_a_policy_with_no_horizon_has_no_boundary_dates(ages: tuple[object]) -> None:
    """Their count is zero, but no boundary date follows from it (section 11.1.37)."""
    sha, entry = _by_age(maximum_age=100)
    with pytest.raises(DomainRefusal) as refused:
        Reader(_ages(*ages), [entry], {}).evaluate(
            _on_the_grid("schedule.per_policy_period_dates", sha)
        )
    assert str(refused.value) == "schedule-boundary-term-domain"


@pytest.mark.parametrize(
    ("recipe", "ages"),
    [
        ({"until_value_expr": "col('a') + 1"}, (97,)),
        ({"maximum_age": 100}, (math.nan,)),
        ({"maximum_age": 100}, (math.inf,)),
        ({"until_value_column": "absent"}, (97,)),
    ],
    ids=["an age as an expression", "a NaN age", "an infinite age", "no such column"],
)
def test_a_count_the_entry_does_not_state_is_refused(
    recipe: dict[str, object], ages: tuple[float]
) -> None:
    sha, entry = _by_age(**recipe)
    with pytest.raises(DomainRefusal) as refused:
        Reader(_ages(*ages), [entry], {}).evaluate(
            _on_the_grid("projection_frame.t_years", sha)
        )
    assert str(refused.value) == "schedule-horizon-capability"


def test_the_reader_values_a_curve_on_a_maximum_age_axis_as_the_producer_does() -> None:
    """Each policy to age 100 on a rising curve, from the operand as written.

    Issue ages 97.5, 95 and 100, and one 0.3 of a year past the age, which the
    projection counts as at it: runs of 8, 20, 0 and 0 quarters. (A life a whole
    year past the age states no horizon and is refused at set(), GitHub #189.)
    The reader's boundaries come from the recipe and the issue age, none of them
    from the producer's own column of times.
    """
    book = pl.DataFrame(
        {"policy_id": [1, 2, 3, 4], "issue_age": [97.5, 95.0, 100.0, 100.3]}
    )
    frame = ActuarialFrame(book).projection.set(
        valuation_date=datetime.date(2025, 1, 1),
        until="maximum_age",
        until_value=100,
        frequency="quarterly",
    )
    product = StateGraph("to_an_age", states=["active", "disabled", "dead"])
    product.probability("active", "disabled", 0.02)
    product.probability("active", "dead", 0.01)
    product.probability("disabled", "dead", 0.05)
    product.pays(1.0, while_in="disabled", timing="end_of_period", name="benefit")
    product.pays(1.0, on=("*", "dead"), name="death")
    product.collects(
        1.0, while_in="active", timing="beginning_of_period", name="premium"
    )
    rising = Curve.from_zero_rates(tenors=[1.0, 5.0, 30.0], rates=[0.03, 0.05, 0.04])

    discount = op_node_to_json(prepare(frame, product, discount=rising).discount)
    folded = fold(frame, product, discount=rising)
    frame.times = frame.projection.t_years()
    frame.factors = rising.discount_factor(frame.projection.t_years())
    document = json.loads(GraphExporter(frame).export(profile="executable"))
    recipes = [
        {
            "kind": entry["kind"],
            "payload": entry["payload"],
            "source_sha": entry["fingerprint"],
        }
        for entry in document["assumptions"]
        if entry["kind"] in {"schedule", "curve"}
    ]
    identity = compile_product(product)
    payload = {
        **identity.product,
        "time_axis": {
            "periods": "num_proj_months",
            "frequency": "quarterly",
            "intensity_basis": "annual",
        },
        "basis": [],
    }
    laid = frame.collect().sort("policy_id")
    assert laid["num_proj_months"].to_list() == [9, 21, 1, 1]
    inputs = {
        "num_proj_months": Column("i64", laid["num_proj_months"].to_list()),
        "issue_age": Column("f64", laid["issue_age"].to_list()),
    }
    reader = Reader(inputs, recipes, {identity.fingerprint: payload})

    def attrs(stream: str) -> dict[str, str]:
        return {
            "fingerprint": identity.fingerprint,
            "given": "active",
            "payment": stream,
        }

    for stream in ("benefit", "death", "premium"):
        want = (
            folded.plan.select(
                "policy_id",
                stream_expr(folded.spec, "value0", stream).alias("start"),
                stream_expr(folded.spec, "held", stream, state="active").alias("held"),
            )
            .collect()
            .sort("policy_id")
        )
        start = {
            "op": "call",
            "name": "state_graph.value0",
            "args": [discount],
            "attrs": attrs(stream),
        }
        held = {**start, "name": "state_graph.held"}
        held["attrs"] = {**attrs(stream), "state": "active"}
        assert reader.evaluate(start).values == pytest.approx(
            want["start"].to_list(), abs=_REFEREE
        )
        for got, expected in zip(
            reader.evaluate(held).values, want["held"].to_list(), strict=True
        ):
            assert got == pytest.approx(expected, abs=_REFEREE)


def test_the_reader_values_a_term_held_in_doubles_as_the_producer_does() -> None:
    """A term of whole months in a column of doubles, on a rising curve.

    The document is valid: the producer takes a whole term in a double. So the
    reader counts each policy's periods from it, and values what the producer
    does.
    """
    book = pl.DataFrame(
        {"policy_id": [1, 2, 3], "term": [12.0, 24.0, 0.0]},
        schema={"policy_id": pl.Int64, "term": pl.Float64},
    )
    frame = ActuarialFrame(book).projection.set(
        valuation_date=datetime.date(2025, 1, 1),
        until="term_months",
        until_value="term",
        frequency="quarterly",
    )
    product = StateGraph("to_a_term", states=["active", "dead"])
    product.probability("active", "dead", 0.01)
    product.pays(1.0, on=("active", "dead"), name="death")
    rising = Curve.from_zero_rates(tenors=[1.0, 5.0, 30.0], rates=[0.03, 0.05, 0.04])
    frame.start = product.reserve(
        frame, given="active", discount=rising, payments=["death"]
    )
    document = json.loads(GraphExporter(frame).export(profile="executable"))
    recipes = [
        {
            "kind": entry["kind"],
            "payload": entry["payload"],
            "source_sha": entry["fingerprint"],
        }
        for entry in document["assumptions"]
        if entry["kind"] in {"schedule", "curve"}
    ]
    (node,) = [n for n in document["nodes"] if n["column"] == "start"]
    (product_node,) = [n for n in document["nodes"] if n["kind"] == "state_graph"]
    laid = frame.collect().sort("policy_id")
    reader = Reader(
        {
            "num_proj_months": Column("i64", laid["num_proj_months"].to_list()),
            "term": Column("f64", laid["term"].to_list()),
        },
        recipes,
        {product_node["expr"]["attrs"]["fingerprint"]: product_node["state_graph"]},
    )

    got = reader.evaluate(node["expr"]["right"]).values

    assert got == pytest.approx(laid["start"].to_list(), abs=_REFEREE)
    assert got[0] > 0.0


@pytest.mark.parametrize("term", [1.5, math.nan, math.inf])
def test_a_term_that_is_no_whole_number_is_refused(term: float) -> None:
    sha, entry = _by_age(until_kind="term_months", until_value_column="term")
    inputs = {"term": Column("f64", [term])}

    with pytest.raises(DomainRefusal) as refused:
        Reader(inputs, [entry], {}).evaluate(
            _on_the_grid("projection_frame.t_years", sha)
        )

    assert str(refused.value) == "schedule-horizon-capability"


# --- a stream's amount, read only where the stream pays -----------------------


def _times(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    return {"op": "binop", "kind": "mul", "left": left, "right": right}


def _less(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    return {"op": "binop", "kind": "sub", "left": left, "right": right}


def _held(stream: str, state: str) -> dict[str, Any]:
    """Return one stream's held reserve at 100% a year, at an amount of one."""
    return _call("state_graph.held", stream, "active", _lit(1.0), state=state)


def _signs(values: list[float]) -> list[float]:
    """Return ``values`` with each zero's sign showing, -0.0 as -1.0."""
    return [math.copysign(1.0, value) for value in values]


@pytest.mark.parametrize(
    "amount",
    [None, math.nan, math.inf, -math.inf, -7.0],
    ids=["missing", "nan", "infinite", "minus-infinite", "negative"],
)
@pytest.mark.parametrize(
    "read_first", [False, True], ids=["amount-first", "read-first"]
)
def test_a_stream_that_pays_nothing_adds_exactly_nothing_whatever_its_amount(
    amount: float | None, *, read_first: bool
) -> None:
    """No life moves from 'disabled' to 'active', so no premium is held there."""
    payload = _payload(_MOVES, _STREAMS)
    inputs = {**_YEARS, "premium": Column("f64", [amount])}
    held = _held("premium", "disabled")
    start = _call("state_graph.value0", "premium", "disabled", _lit(1.0))
    line, value = (
        (_times(held, _col("premium")), _times(start, _col("premium")))
        if read_first
        else (_times(_col("premium"), held), _times(_col("premium"), start))
    )

    answered = _read(payload, inputs, line)
    valued = _read(payload, inputs, value)

    assert answered.dtype == "list[f64]"
    assert answered.values == [[0.0, 0.0, 0.0]]
    assert _signs(answered.values[0]) == [1.0, 1.0, 1.0]
    assert valued.values == [0.0]
    assert _signs(valued.values) == [1.0]


def test_a_line_keeps_the_stream_that_pays_beside_one_holding_no_amount() -> None:
    """The reserve held in 'disabled' is the benefit's, a missing premium or none."""
    payload = _payload(_MOVES, _STREAMS)
    inputs = {
        **_YEARS,
        "benefit": Column("f64", [100.0]),
        "premium": Column("f64", [None]),
    }
    line = _less(
        _times(_col("benefit"), _held("benefit", "disabled")),
        _times(_col("premium"), _held("premium", "disabled")),
    )

    assert _read(payload, inputs, line).values == [[0.0, 12.5, 0.0]]


@pytest.mark.parametrize(
    "amount", [None, math.nan, math.inf], ids=["missing", "nan", "infinite"]
)
@pytest.mark.parametrize(
    "call",
    [
        _call("state_graph.cashflow", "benefit", "active"),
        _call("state_graph.held", "benefit", "active", _lit(1.0), state="disabled"),
        _call("state_graph.value0", "benefit", "active", _lit(1.0)),
    ],
    ids=["cash", "held", "value"],
)
def test_an_amount_that_is_no_number_is_refused_where_the_stream_pays(
    call: dict[str, Any], amount: float | None
) -> None:
    payload = _payload(_MOVES, _STREAMS)
    inputs = {**_YEARS, "benefit": Column("f64", [amount])}

    assert _refusal(payload, inputs, _times(_col("benefit"), call)) == (
        "state-graph-amount"
    )


def test_a_negative_amount_answers_where_the_stream_pays_and_0_where_it_does_not() -> (
    None
):
    payload = _payload(_MOVES, _STREAMS)
    inputs = {**_YEARS, "benefit": Column("f64", [-100.0])}

    answered = _read(
        payload, inputs, _times(_col("benefit"), _held("benefit", "disabled"))
    )

    assert answered.values == [[0.0, -12.5, 0.0]]
    assert _signs(answered.values[0]) == [1.0, -1.0, 1.0]


@pytest.mark.parametrize(
    ("term", "held", "cash"),
    [(1, [0.0], [0.0]), (0, [], [])],
    ids=["no period", "no boundary"],
)
@pytest.mark.parametrize(
    "amount", [None, math.nan, -7.0], ids=["missing", "nan", "negative"]
)
def test_a_policy_with_no_period_answers_nothing_whatever_its_amount(
    term: int, held: list[float], cash: list[float], amount: float | None
) -> None:
    payload = _payload(_MOVES, _STREAMS)
    inputs = {
        "num_proj_months": Column("i64", [term]),
        "benefit": Column("f64", [amount]),
    }
    of = _col("benefit")
    reads = (
        _times(of, _call("state_graph.cashflow", "benefit", "active")),
        _times(of, _held("benefit", "disabled")),
        _times(of, _call("state_graph.value0", "benefit", "active", _lit(1.0))),
    )

    answers = [_read(payload, inputs, read).values for read in reads]

    assert answers == [[cash], [held], [0.0]]


def test_a_whole_number_past_a_double_s_reach_is_read_only_where_the_stream_pays() -> (
    None
):
    """The first policy's benefit pays nothing, so its amount's size is no matter.

    The move into 'disabled' is a column, and nought on that policy. On the
    second the stream pays, and the same amount is outside the stated domain.
    """
    moves = [
        ("active", "dead", _lit(0.25)),
        ("active", "disabled", _col("inception")),
        ("disabled", "dead", _lit(0.5)),
    ]
    payload = _payload(moves, _STREAMS)
    past = 2**53 + 1
    inputs = {
        "num_proj_months": Column("i64", [3, 3]),
        "inception": Column("f64", [0.0, 0.0]),
        "benefit": Column("i64", [past, 100]),
    }
    line = _times(_col("benefit"), _held("benefit", "disabled"))

    assert _read(payload, inputs, line).values == [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]

    paid = {**inputs, "inception": Column("f64", [0.0, 0.25])}
    paid["benefit"] = Column("i64", [100, past])
    assert _refusal(payload, paid, line) == "arithmetic-outside-exact-numeric-range"


# --- a chain no life need ever leave --------------------------------------------

# A finite projection of any chain is well defined. The payloads are the
# producer's own, so a product the producer refused would never reach a reader.
_TWELVE_MONTHS = {"num_proj_months": Column("i64", [13])}


def _compiled_chain(
    states: list[str], moves: dict[tuple[str, str], Fraction], *, pays: bool = False
) -> dict[str, Any]:
    g = StateGraph("chain", states=states)
    for (src, dst), rate in moves.items():
        g.probability(src, dst, float(rate))
    if pays:
        g.pays(1.0, while_in="sick", timing=EOP, name="benefit")
        g.collects(1.0, while_in="well", timing=BOP, name="premium")
    return {**compile_product(g).product, "time_axis": _MONTHLY, "basis": []}


def _occupancy_read(state: str, given: str) -> dict[str, Any]:
    return {
        "op": "call",
        "name": "state_graph.occupancy",
        "args": [],
        "attrs": {
            "fingerprint": _FINGERPRINT,
            "schedule": "sha256:" + "cd" * 32,
            "state": state,
            "given": given,
        },
    }


@pytest.mark.parametrize(
    ("states", "moves", "given"),
    [
        (EMPLOYMENT_STATES, EMPLOYMENT, "employed"),
        (WELL_SICK_STATES, WELL_SICK, "well"),
    ],
    ids=["moves-out-of-dead-at-zero", "well-sick-with-no-exit"],
)
def test_the_reader_folds_a_chain_with_no_absorbing_state(
    states: list[str], moves: dict[tuple[str, str], Fraction], given: str
) -> None:
    """Every state's lives, period by period, are the exact fractions' to 1e-12."""
    payload = _compiled_chain(states, moves)
    by_hand = _occupancy_by_hand(moves, states, given)
    for state in states:
        got = _read(payload, _TWELVE_MONTHS, _occupancy_read(state, given))
        assert got.values == [
            pytest.approx([float(lives[state]) for lives in by_hand], abs=1e-12)
        ], state


def test_the_reader_values_a_chain_with_no_exit() -> None:
    """Undiscounted, a reserve on well-sick is the fractions' to 1e-12.

    Each stream at an amount of one, as the reader values it before its sign
    and amount are applied: the benefit at the end of a month sick, the
    premium at the start of a month well.
    """
    payload = _compiled_chain(WELL_SICK_STATES, WELL_SICK, pays=True)
    lives = _occupancy_by_hand(WELL_SICK, WELL_SICK_STATES, "well")
    values = _value_by_hand(
        WELL_SICK,
        WELL_SICK_STATES,
        bop={"well": Fraction(1)},
        eop={"sick": Fraction(1)},
        v=Fraction(1),
    )

    def read(name: str, stream: str, state: str | None = None) -> Any:  # noqa: ANN401
        call = _call(name, stream, "well", _lit(0.0), state=state)
        return _read(payload, _TWELVE_MONTHS, call).values[0]

    start = read("state_graph.value0", "benefit") + read(
        "state_graph.value0", "premium"
    )
    assert start == pytest.approx(float(values[0]["well"]), abs=1e-12)
    for state in WELL_SICK_STATES:
        paid = read("state_graph.held", "benefit", state)
        collected = read("state_graph.held", "premium", state)
        assert [a + b for a, b in zip(paid, collected, strict=True)] == pytest.approx(
            [float(lives[t][state] * values[t][state]) for t in range(13)], abs=1e-12
        ), state
