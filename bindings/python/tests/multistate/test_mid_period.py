# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A payment made mid-period: the trapezium rule of a reserve.

``g.pays(..., timing="mid_period")`` pays each period on the mean of the lives
in the state at its start and those still in it at its end, and discounts it
half a period: by the square root of the period's discount factor, the force
of interest constant within the period. It is how a disabled life reserve or
an annuity paid continuously is valued, and the closest earlier form -- half
at the start, half at the end to the lives that stay -- got the lives right
and discounted each half from its own end of the period.
"""

from __future__ import annotations

import datetime
import json
import math
from typing import TypedDict

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio.errors.validation import ValidationError
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.lowering import artefacts
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import compile_product

Q = [0.01, 0.02, 0.015]
R = [0.1, 0.2, 0.05]
AMOUNT = [100.0, 50.0, 80.0]
PERIODS = 6
RATE = 0.05
# The month's discount factor at 5% a year, and half of it.
V = (1 + RATE) ** (-1 / 12)


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def _frame() -> ActuarialFrame:
    book = pl.DataFrame(
        {"policy_id": [1, 2, 3], "q": Q, "r": R, "amount": AMOUNT, "cap": [3, 3, 3]}
    )
    return ActuarialFrame(book).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=PERIODS, frequency="monthly"
    )


def _claims(af: ActuarialFrame, *, clocked: bool = False) -> StateGraph:
    """Claims leave for recovery and death, read on a clock or not."""
    g = StateGraph("claims", states=["claim", "active", "dead"])
    if clocked:
        g.clock("claim")
    g.probability("claim", "active", af.r)
    g.probability("claim", "dead", af.q)
    return g


class _Start(TypedDict, total=False):
    """Where a door starts its lives: the state, and on a clock the count."""

    given: str
    time_in: int


def _start(*, clocked: bool) -> _Start:
    return {"given": "claim", "time_in": 0} if clocked else {"given": "claim"}


def _valued_half_a_period_on(cash: list[float]) -> list[float]:
    """Return, at each boundary, the rest of ``cash`` valued half a period on."""
    held = [0.0] * (PERIODS + 1)
    for t in reversed(range(PERIODS)):
        held[t] = math.sqrt(V) * cash[t] + V * held[t + 1]
    return held


@pytest.mark.parametrize("clocked", [False, True], ids=["no clock", "clocked"])
def test_the_stream_pays_the_mean_of_the_lives_at_the_start_and_the_end(
    *, clocked: bool
) -> None:
    """Closed form: the lives at the start, the mean with those staying, the amount."""
    af = _frame()
    g = _claims(af, clocked=clocked)
    g.pays(af.amount, while_in="claim", timing="mid_period", name="paid")
    af.lives = g.occupancy(af, state="claim", **_start(clocked=clocked))
    af.cash = g.cashflow(af, "paid", **_start(clocked=clocked))
    out = af.collect()
    for q, r, amount, lives, cash in zip(
        Q, R, AMOUNT, out["lives"].to_list(), out["cash"].to_list(), strict=True
    ):
        stay = (1.0 - r) - q
        assert cash[:PERIODS] == pytest.approx(
            [lives[t] * (0.5 * (1.0 + stay)) * amount for t in range(PERIODS)],
            rel=1e-14,
        )
        # No life enters the claim here, so the mean is of this period's lives
        # and the next's.
        assert cash[:PERIODS] == pytest.approx(
            [0.5 * (lives[t] + lives[t + 1]) * amount for t in range(PERIODS)],
            rel=1e-14,
        )
        assert cash[PERIODS] == 0.0


@pytest.mark.parametrize("clocked", [False, True], ids=["no clock", "clocked"])
def test_the_reserve_discounts_each_period_s_cash_half_a_period(*, clocked: bool) -> None:
    """The reserve held is the rest of the cash line, each at sqrt(v) beyond its period."""
    af = _frame()
    g = _claims(af, clocked=clocked)
    g.pays(af.amount, while_in="claim", timing="mid_period", name="paid")
    start = _start(clocked=clocked)
    af.cash = g.cashflow(af, "paid", **start)
    af.held = g.held_reserve(af, state="claim", discount=RATE, **start)
    af.value = g.reserve(af, discount=RATE, payments=["paid"], **start)
    out = af.collect()
    for cash, held, value in zip(
        out["cash"].to_list(), out["held"].to_list(), out["value"].to_list(), strict=True
    ):
        expected = _valued_half_a_period_on(cash)
        assert held == pytest.approx(expected, rel=1e-13)
        assert value == pytest.approx(expected[0], rel=1e-13)


def test_it_lies_between_paying_all_at_the_start_and_the_two_halves() -> None:
    """Half at the start plus half at the end to the stayers: same lives, other discount.

    The two-stream form pays the same mean lives, so its cash is the same. In
    a period where ``start`` lives begin and a share ``s`` of them stay, it is
    worth ``start + s * start * v`` halved, where the mid-period payment is
    worth ``(start + s * start) / 2 * sqrt(v)``. Their ratio,
    ``(1 + s v) / ((1 + s) sqrt(v))``, falls as ``s`` rises: ``1 / sqrt(v)``
    when nobody stays and ``(1 + v) / (2 sqrt(v))`` when everybody does. Each
    period's term lies between the two, so a reserve summing them does too;
    lives leave each period, so it sits strictly above the floor.
    """
    af = _frame()
    g = _claims(af)
    g.pays(af.amount, while_in="claim", timing="mid_period", name="mid")
    g.pays(0.5 * af.amount, while_in="claim", timing="beginning_of_period", name="a")
    g.pays(
        0.5 * af.amount,
        while_in="claim",
        timing="end_of_period",
        lives="staying",
        name="b",
    )
    af.mid = g.cashflow(af, "mid", given="claim")
    af.a = g.cashflow(af, "a", given="claim")
    af.b = g.cashflow(af, "b", given="claim")
    af.v_mid = g.reserve(af, given="claim", discount=RATE, payments=["mid"])
    af.v_two = g.reserve(af, given="claim", discount=RATE, payments=["a", "b"])
    out = af.collect()
    low, high = (1 + V) / (2 * math.sqrt(V)), 1 / math.sqrt(V)
    for row in out.iter_rows(named=True):
        two = [a + b for a, b in zip(row["a"], row["b"], strict=True)]
        assert row["mid"] == pytest.approx(two, rel=1e-14)
        ratio = row["v_two"] / row["v_mid"]
        # Lives leave, so the ratio sits strictly above its all-stay floor.
        assert low * (1 + 1e-9) < ratio <= high * (1 + 1e-12)


def test_a_pattern_on_the_clock_is_paid_on_the_mean_lives() -> None:
    af = _frame()
    g = _claims(af, clocked=True)
    on_claim = g.time_in("claim")
    g.pays(
        af.amount,
        while_in="claim",
        timing="mid_period",
        name="paid",
        pattern=when(on_claim < 2).then(0.0).otherwise(1.0),
    )
    af.cash = g.cashflow(af, "paid", given="claim", time_in=0)
    af.lives = g.occupancy(af, state="claim", given="claim", time_in=0)
    out = af.collect()
    for q, r, amount, lives, cash in zip(
        Q, R, AMOUNT, out["lives"].to_list(), out["cash"].to_list(), strict=True
    ):
        expected = [
            0.0 if t < 2 else lives[t] * (0.5 * (1.0 + ((1 - r) - q))) * amount
            for t in range(PERIODS)
        ]
        assert cash[:PERIODS] == pytest.approx(expected, rel=1e-14)


def test_the_record_writes_mid_period_as_the_stream_s_timing() -> None:
    af = _frame()
    g = _claims(af)
    g.pays(1.0, while_in="claim", timing="mid_period", name="a")
    (payment,) = compile_product(g).product["payments"]
    assert payment["timing"] == "mid_period"
    assert payment["pattern"] is None


def test_mid_period_is_a_different_product() -> None:
    def declared(timing: str) -> str:
        g = StateGraph("p", states=["claim", "dead"])
        g.probability("claim", "dead", 0.01)
        g.pays(1.0, while_in="claim", timing=timing, name="x")
        return g.fingerprint()

    fingerprints = {declared(t) for t in ("beginning_of_period", "end_of_period")}
    assert declared("mid_period") not in fingerprints


def test_an_export_paying_mid_period_validates() -> None:
    af = _frame()
    g = _claims(af, clocked=True)
    g.pays(af.amount, while_in="claim", timing="mid_period", name="paid")
    af.held = g.held_reserve(af, state="claim", discount=RATE, given="claim", time_in=0)
    af.collect()
    assert validate_artifact(
        GraphExporter(af).export(profile="executable"), deep=True
    ).ok


def _exported_with(payment: dict[str, object]) -> dict[str, object]:
    """Return a valid export whose product's one payment is replaced by ``payment``."""
    af = _frame()
    g = _claims(af)
    g.pays(af.amount, while_in="claim", timing="end_of_period", name="paid")
    af.cash = g.cashflow(af, "paid", given="claim")
    af.collect()
    document: dict[str, object] = json.loads(
        GraphExporter(af).export(profile="executable")
    )
    nodes = document["nodes"]
    assert isinstance(nodes, list)
    for node in nodes:
        if isinstance(node.get("state_graph"), dict):
            node["state_graph"]["payments"] = [payment]
    return document


@pytest.mark.parametrize(
    ("payment", "says"),
    [
        pytest.param(
            {
                "name": "paid",
                "sign": 1,
                "on": [{"from": "claim", "to": "dead"}],
                "timing": "mid_period",
                "pattern": None,
            },
            "is made on a move at 'mid_period'",
            id="on a move",
        ),
        pytest.param(
            {
                "name": "paid",
                "sign": 1,
                "while_in": "claim",
                "timing": "mid_period",
                "pattern": {"op": "stay", "state": "claim"},
            },
            "would count the staying lives twice",
            id="with a stay",
        ),
    ],
)
def test_validate_refuses_mid_period_where_section_17_does_not_place_it(
    payment: dict[str, object], says: str
) -> None:
    report = validate_artifact(_exported_with(payment), deep=False)
    assert not report.ok
    assert any(says in finding.message for finding in report.findings), report


@pytest.mark.parametrize(
    ("declare", "match"),
    [
        pytest.param(
            {"on": ("claim", "dead"), "timing": "mid_period"},
            r"is a transition payment, made at the end of the period",
            id="on a move",
        ),
        pytest.param(
            {"while_in": "claim", "timing": "mid_period", "lives": "staying"},
            r"timing='mid_period', lives='staying'\): a mid-period payment is "
            r"already made on the mean",
            id="staying",
        ),
        pytest.param(
            {"while_in": "claim", "timing": "middle"},
            r"timing='middle' is not a payment timing; pass "
            r"timing='beginning_of_period', 'end_of_period' or 'mid_period'",
            id="unknown",
        ),
    ],
)
def test_the_builder_refuses_mid_period_by_name(
    declare: dict[str, object], match: str
) -> None:
    g = StateGraph("p", states=["claim", "dead"])
    g.probability("claim", "dead", 0.01)
    with pytest.raises(ValidationError, match=match):
        g.pays(1.0, name="x", **declare)  # type: ignore[arg-type]


def test_the_grid_shows_the_stay_and_the_cash_on_the_mean_lives() -> None:
    af = ActuarialFrame(
        pl.DataFrame({"policy_id": [1], "q": [0.01], "r": [0.1], "amount": [100.0]})
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=4, frequency="monthly"
    )
    g = StateGraph("claims", states=["active", "claim", "dead"])
    g.clock("claim")
    g.probability("active", "claim", 0.05)
    g.probability("claim", "active", af.r)
    g.probability("claim", "dead", af.q)
    g.pays(af.amount, while_in="claim", timing="mid_period", name="x")
    af.cash = g.cashflow(af, "x")
    grid = g.grid(af, of="cash")
    assert "stay" in grid.columns
    claim = grid.filter(pl.col("state") == "claim", pl.col("period") < 4)
    assert claim.height > 0
    for row in claim.iter_rows(named=True):
        assert row["cashflow"] == pytest.approx(
            row["lives"] * (0.5 * (1.0 + row["stay"])) * 100.0, rel=1e-14
        )
