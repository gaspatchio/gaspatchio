# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The compiled fold, called from Polars, against the per-cell referee.

Each test lays a referee model's rates and payment patterns out in the
kernel's grid layout by hand -- ``t(t+1)/2 + d`` on the full months-in-state
grid, ``t(K+1) + d`` pooled at ``K``, one value per period for an unclocked
state, and one value per period on the seed lane of a life that starts in a
clocked state -- runs the fold on a frame, and holds every output to the
referee's answer.
"""

from __future__ import annotations

import dataclasses
import functools
import math
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest
from polars.exceptions import ComputeError

from gaspatchio.frame.lowering._polars.plugins import multistate_clock_kernel
from tests.multistate.ip_models import ip_ref_model
from tests.multistate.referee import EOP, Edge, RefModel, Sojourn, Transition, solve

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

TOL = 1e-10
BENEFIT = 5000.0

# A cell as the referee's rates read it: months-in-state ``d`` (None for an
# unclocked state) and the period the life entered the state (None for an
# unclocked state and on a pooled rung).
Slot = tuple[int | None, int | None]


@dataclasses.dataclass(frozen=True)
class Laid:
    """One policy's kernel inputs, the graph they run on, and stream names."""

    kwargs: dict[str, Any]
    row: dict[str, Any]
    payments: tuple[str, ...]


def _clock_setting(model: RefModel, state: str) -> int:
    """Give the kernel's clock: -1 unclocked, 0 the full grid, K pooled from K."""
    if state not in model.clocks:
        return -1
    k = model.clocks[state]
    if k == 0:
        msg = "ultimate_after=0 has no kernel clock setting (0 is the full grid)"
        raise ValueError(msg)
    return 0 if k is None else k


def _grid_slots(model: RefModel, state: str, t: int) -> list[Slot]:
    """List the cells of ``state`` at period ``t``, in grid order."""
    if state not in model.clocks:
        return [(None, None)]
    k = model.clocks[state]
    if k is None:
        full: list[Slot] = [(d, t - d) for d in range(t + 1)]
        return full
    pooled: list[Slot] = [(d, t - d) for d in range(k)]
    pooled.append((k, None))
    return pooled


def _lane_slot(model: RefModel, state: str, seed_d: int, t: int) -> Slot:
    """Give the seed lane's cell at period ``t``: ``seed_d + t``, capped at K."""
    k = model.clocks[state]
    d = seed_d + t if k is None else min(seed_d + t, k)
    return d, (None if k is not None and d >= k else t - d)


def _at(f: Callable[[int, int | None, int | None], float], t: int, slot: Slot) -> float:
    """Ask the referee for a cell's number, or 0.0 where it cannot give one.

    Grid cells no life can reach -- months-in-state longer than the state has
    been reachable -- can ask a rate for a claim start that does not exist.
    The kernel never reads those cells, so any finite filler serves.
    """
    try:
        return f(t, *slot)
    except (ValueError, KeyError):
        return 0.0


def lay_out(model: RefModel, given: str, seed_d: int = 0) -> Laid:
    """Lay ``model`` out as the kernel's positional inputs for one policy."""
    index = {state: i for i, state in enumerate(model.states)}
    seeded = given in model.clocks
    horizon = model.horizon

    def grid(
        state: str, f: Callable[[int, int | None, int | None], float]
    ) -> list[float]:
        return [
            _at(f, t, slot)
            for t in range(horizon)
            for slot in _grid_slots(model, state, t)
        ]

    def lane(
        state: str, f: Callable[[int, int | None, int | None], float]
    ) -> list[float]:
        if not (seeded and state == given):
            return []
        return [_at(f, t, _lane_slot(model, state, seed_d, t)) for t in range(horizon)]

    row: dict[str, Any] = {
        "horizon": horizon,
        "seed_d": seed_d,
        "v": [model.v(t) for t in range(horizon)],
    }
    for e, edge in enumerate(model.edges):
        rate = functools.partial(model.prob, edge)
        row[f"edge_grid_{e}"] = grid(edge[0], rate)
        row[f"edge_seed_{e}"] = lane(edge[0], rate)
    payments: list[dict[str, Any]] = []
    for p, sojourn in enumerate(model.sojourns):
        row[f"pay_grid_{p}"] = grid(sojourn.state, sojourn.pattern)
        row[f"pay_seed_{p}"] = lane(sojourn.state, sojourn.pattern)
        payments.append(
            {"kind": "sojourn", "state": index[sojourn.state], "timing": sojourn.timing}
        )
    for p, transition in enumerate(model.transitions, start=len(model.sojourns)):
        row[f"pay_grid_{p}"] = [transition.pattern(t) for t in range(horizon)]
        row[f"pay_seed_{p}"] = []
        payments.append(
            {"kind": "transition", "edge": model.edges.index(transition.edge)}
        )
    names = tuple(s.name for s in model.sojourns) + tuple(
        s.name for s in model.transitions
    )
    assert len(set(names)) == len(names), "one kernel payment per referee stream"
    kwargs: dict[str, Any] = {
        "n_states": len(model.states),
        "clock": [_clock_setting(model, state) for state in model.states],
        "edges": [[index[a], index[b]] for a, b in model.edges],
        "payments": payments,
        "given": index[given],
    }
    return Laid(kwargs=kwargs, row=row, payments=names)


def fold_expr(
    kwargs: dict[str, Any], *, past: Mapping[int, str] | None = None
) -> pl.Expr:
    """Call the fold on the columns ``frame`` lays out, as ``out``.

    The pooled check's four groups follow the fold's own. Each is an empty
    list -- no check asked for -- except the edges named in ``past``, whose
    cells past the rung are read from the column ``past[edge]``.
    """
    n_edges = len(kwargs["edges"])
    n_pay = len(kwargs["payments"])
    past = past or {}
    no_check = pl.lit([], dtype=pl.List(pl.Float64))
    args = (
        pl.col("horizon"),
        pl.col("seed_d"),
        pl.col("v"),
        *(pl.col(f"edge_grid_{e}") for e in range(n_edges)),
        *(pl.col(f"edge_seed_{e}") for e in range(n_edges)),
        *(pl.col(f"pay_grid_{p}") for p in range(n_pay)),
        *(pl.col(f"pay_seed_{p}") for p in range(n_pay)),
        *(pl.col(past[e]) if e in past else no_check for e in range(n_edges)),
        *(no_check for _ in range(n_edges + 2 * n_pay)),
    )
    return multistate_clock_kernel(args, kwargs).alias("out")


def frame(rows: Sequence[dict[str, Any]]) -> pl.DataFrame:
    """One row per policy: whole numbers for horizon and seed, else lists."""
    schema = {
        name: pl.Int64 if name in {"horizon", "seed_d"} else pl.List(pl.Float64)
        for name in rows[0]
    }
    return pl.DataFrame(list(rows), schema=schema)


def run_kernel(model: RefModel, given: str, seed_d: int = 0) -> dict[str, Any]:
    """Run the fold for one policy of ``model`` starting in ``given``."""
    laid = lay_out(model, given, seed_d)
    out: dict[str, Any] = frame([laid.row]).select(fold_expr(laid.kwargs))["out"][0]
    return out


def _assert_lists(got: list[float], want: list[float], what: str) -> None:
    assert len(got) == len(want), (what, len(got), len(want))
    for t, (x, y) in enumerate(zip(got, want, strict=True)):
        assert math.isclose(x, y, rel_tol=TOL, abs_tol=TOL), (what, t, x, y)


def assert_matches_referee(
    model: RefModel, given: str, seed_d: int = 0
) -> dict[str, Any]:
    """Hold occupancy, cashflows, held reserves and values to the referee."""
    laid = lay_out(model, given, seed_d)
    got = run_kernel(model, given, seed_d)
    ref = solve(model, given, seed_d)
    for i, state in enumerate(model.states):
        _assert_lists(got[f"occ_{i}"], ref.occupancy[state], f"occupancy {state}")
    for p, name in enumerate(laid.payments):
        _assert_lists(got[f"cf_{p}"], ref.cashflow[name], f"cashflow {name}")
        for i, state in enumerate(model.states):
            _assert_lists(
                got[f"held_{i}_{p}"], ref.held[(state, name)], f"held {state} {name}"
            )
        value = got[f"v0_{p}"]
        want = ref.value0[name]
        assert math.isclose(value, want, rel_tol=TOL, abs_tol=TOL), (name, value, want)
    return got


THREE_STATE_RATES = {
    ("active", "disabled"): 0.08,
    ("active", "dead"): 0.02,
    ("disabled", "active"): 0.20,
    ("disabled", "dead"): 0.05,
}


def three_state() -> RefModel:
    """Three periods, every payment at the end of the period, v = 1/1.04."""
    return RefModel(
        states=("active", "disabled", "dead"),
        clocks={},
        edges=tuple(THREE_STATE_RATES),
        prob=lambda e, _t, _d, _et: THREE_STATE_RATES[e],
        horizon=3,
        v=lambda _t: 1 / 1.04,
        sojourns=(
            Sojourn("premium", "active", EOP, lambda _t, _d, _et: -1200.0),
            Sojourn("annuity", "disabled", EOP, lambda _t, _d, _et: 12000.0),
        ),
        transitions=(
            Transition("death_a", ("active", "dead"), lambda _t: 100000.0),
            Transition("death_d", ("disabled", "dead"), lambda _t: 100000.0),
        ),
    )


@pytest.mark.parametrize(
    ("given", "value"), [("active", 5274.66), ("disabled", 37259.70)]
)
def test_three_state_worked_example_matches_the_hand_values(
    given: str, value: float
) -> None:
    """V_A(0) = 5,274.6643 and V_D(0) = 37,259.7043, worked by hand.

    The derivation, period by period, is in ``test_referee``'s worked example;
    here the kernel reaches the same totals and every per-period output.
    """
    got = assert_matches_referee(three_state(), given)
    total = sum(got[f"v0_{p}"] for p in range(4))
    assert math.isclose(total, value, abs_tol=0.01)


@pytest.mark.parametrize("k", [None, 24])
def test_income_protection_policy_aged_55_matches_the_referee(k: int | None) -> None:
    model = ip_ref_model(55, BENEFIT, k)
    assert model.horizon == 120
    assert_matches_referee(model, "active")


@pytest.mark.parametrize("k", [None, 24])
def test_recovered_lives_reenter_the_clock_at_zero_as_the_referee_does(
    k: int | None,
) -> None:
    """Disabled lives recover to active and can claim again from d = 0."""
    model = ip_ref_model(55, BENEFIT, k, recovery_share=0.4)
    got = assert_matches_referee(model, "active")
    # Recoveries are flowing: actives at the end exceed the no-recovery model.
    whole = run_kernel(ip_ref_model(55, BENEFIT, k), "active")
    assert got["occ_0"][-1] > whole["occ_0"][-1]


@pytest.mark.parametrize("k", [None, 24])
@pytest.mark.parametrize("seed_d", [5, 30])
def test_claim_open_at_valuation_runs_on_its_lane_as_the_referee_does(
    k: int | None, seed_d: int
) -> None:
    """A claim seeded at months-in-state ``seed_d``, before and past K = 24."""
    model = ip_ref_model(55, BENEFIT, k, recovery_share=0.4)
    assert_matches_referee(model, "disabled", seed_d)


@pytest.mark.parametrize(
    ("given", "seeds"), [("active", (0, 0)), ("disabled", (2, 30))]
)
def test_rows_of_different_horizons_fold_as_they_would_alone(
    given: str, seeds: tuple[int, int]
) -> None:
    """T = 3 and T = 7 in one frame: ragged grids, each row its own length."""
    model = ip_ref_model(55, BENEFIT, None, recovery_share=0.4)
    horizons = (3, 7)
    laid = [
        lay_out(dataclasses.replace(model, horizon=horizon), given, seed)
        for horizon, seed in zip(horizons, seeds, strict=True)
    ]
    assert laid[0].kwargs == laid[1].kwargs
    together = frame([x.row for x in laid])
    expr = fold_expr(laid[0].kwargs)
    rows = together.select(expr)["out"].to_list()
    streamed = together.lazy().select(expr).collect(engine="streaming")["out"]
    assert streamed.to_list() == rows
    for got, x, horizon in zip(rows, laid, horizons, strict=True):
        alone = frame([x.row]).select(fold_expr(x.kwargs))["out"][0]
        assert got == alone
        for name, value in got.items():
            if not name.startswith("v0_"):
                assert len(value) == horizon + 1, name


def _two_exits(excess: float) -> RefModel:
    """Make the exits from clocked ``disabled`` sum to ``1 + excess`` at t=2, d=1."""

    def prob(e: Edge, t: int, d: int | None, _et: int | None) -> float:
        if e == ("active", "disabled"):
            return 0.5
        if e == ("disabled", "active"):
            return 0.4
        return 0.6 + excess if (t, d) == (2, 1) else 0.1

    return RefModel(
        states=("active", "disabled", "dead"),
        clocks={"disabled": None},
        edges=(("active", "disabled"), ("disabled", "active"), ("disabled", "dead")),
        prob=prob,
        horizon=4,
        v=lambda _t: 0.99,
        sojourns=(Sojourn("benefit", "disabled", EOP, lambda _t, _d, _et: 1.0),),
    )


def test_exits_summing_above_one_are_refused_naming_edge_period_and_clock() -> None:
    with pytest.raises(ComputeError) as caught:
        run_kernel(_two_exits(1e-9), "active")
    message = str(caught.value)
    assert "1->2" in message, message
    assert "t=2" in message, message
    assert "d=1" in message, message


def test_exits_summing_to_exactly_one_pass() -> None:
    assert 0.4 + 0.6 == 1.0
    got = assert_matches_referee(_two_exits(0.0), "active")
    assert got["occ_1"][3] > 0.0


@pytest.mark.parametrize(("given", "seed_d"), [("active", 0), ("disabled", 3)])
def test_a_zero_horizon_leaves_the_life_where_it_starts(
    given: str, seed_d: int
) -> None:
    model = dataclasses.replace(
        ip_ref_model(55, BENEFIT, 24, recovery_share=0.4), horizon=0
    )
    got = assert_matches_referee(model, given, seed_d)
    for i, state in enumerate(model.states):
        assert got[f"occ_{i}"] == ([1.0] if state == given else [0.0]), state
        assert got[f"held_{i}_0"] == [0.0], state
    assert got["cf_0"] == [0.0]
    assert got["v0_0"] == 0.0


def test_the_declared_schema_is_the_struct_the_fold_returns() -> None:
    model = three_state()
    laid = lay_out(model, "active")
    one = frame([laid.row])
    expr = fold_expr(laid.kwargs)
    declared = one.lazy().select(expr).collect_schema()["out"]
    produced = one.select(expr)["out"].dtype
    assert declared == produced
    assert isinstance(produced, pl.Struct)
    n_states, n_pay = len(model.states), len(laid.payments)
    names = [f"occ_{i}" for i in range(n_states)]
    names += [f"cf_{p}" for p in range(n_pay)]
    names += [f"held_{i}_{p}" for i in range(n_states) for p in range(n_pay)]
    names += [f"v0_{p}" for p in range(n_pay)]
    assert [field.name for field in produced.fields] == names


def test_named_states_name_the_state_and_edges_a_refusal_is_about() -> None:
    laid = lay_out(_two_exits(1e-9), "active")
    kwargs = {**laid.kwargs, "state_names": ["active", "disabled", "dead"]}
    with pytest.raises(ComputeError) as caught:
        frame([laid.row]).select(fold_expr(kwargs))
    message = str(caught.value)
    assert "the exits from 'disabled' at t=2, d=1" in message, message
    assert "'disabled' -> 'active', 'disabled' -> 'dead'" in message, message


def _past_the_rung(
    model: RefModel,
    edge: Edge,
    k: int,
    prob: Callable[[Edge, int, int | None, int | None], float],
) -> list[float]:
    """Lay ``edge``'s rate out past the rung pooled at ``k``, cell by cell.

    Cell ``(t, d)``, ``d = k+1 ..= t`` at each ``t > k``, entered at ``t - d``.
    """
    return [
        prob(edge, t, d, t - d)
        for t in range(k + 1, model.horizon)
        for d in range(k + 1, t + 1)
    ]


def test_the_plugin_holds_a_pooled_rung_to_the_cells_past_it() -> None:
    """Past 24 months on claim the IP rate is ultimate, so pooling there is exact.

    A rate that keeps falling with the months on claim past the rung is not,
    and the fold refuses it at the first cell a life can reach past the rung:
    disabled is first reached at t = 1, so that is (t, d) = (26, 25).
    """
    model = ip_ref_model(55, BENEFIT, 24)
    laid = lay_out(model, "active")
    edge = ("disabled", "off_claim")
    e = model.edges.index(edge)
    exact = _past_the_rung(model, edge, 24, model.prob)
    got = frame([{**laid.row, "past": exact}]).select(
        fold_expr(laid.kwargs, past={e: "past"})
    )["out"][0]
    _assert_lists(
        got["occ_1"], solve(model, "active").occupancy["disabled"], "occupancy disabled"
    )

    def falling(edge_: Edge, t: int, d: int | None, et: int | None) -> float:
        rate = model.prob(edge_, t, d, et)
        return rate * (1 - 1e-3 * (d - 24)) if d is not None and d > 24 else rate

    drifting = _past_the_rung(model, edge, 24, falling)
    with pytest.raises(ComputeError) as caught:
        frame([{**laid.row, "past": drifting}]).select(
            fold_expr(laid.kwargs, past={e: "past"})
        )
    message = str(caught.value)
    assert "at t=26, d=25" in message, message
    assert "-- the pooled rung --" in message, message
