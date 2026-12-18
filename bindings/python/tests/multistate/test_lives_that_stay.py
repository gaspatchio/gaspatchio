# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A payment made only to the lives still in its state at the period's end.

``g.pays(..., lives="staying")`` records the leaf ``stay`` as the factor of
the stream's pattern: the share of the state's lives at the period's start
still in it at its end, one less each move out of the state's probability,
subtracted in the product's order of its moves -- the stay the fold moves the
lives on. A changed rate moves the payment with the moves, and with forces
the stay is the converted one, which no pattern written by hand could reach
without the period's length. ``on=(src, "*")`` pays every move out of
``src``, so a month paid in full to those who stay and half to those who
leave is two streams.
"""

from __future__ import annotations

import datetime
import json
import math
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio._semantic.ir import BinOp, Col, Lit, Stay
from gaspatchio.errors.validation import ValidationError
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.graph.op_json import (
    op_node_from_json,
    op_node_to_json,
    payload_tree_from_json,
)
from gaspatchio.frame.graph.validate import _stay_findings
from gaspatchio.frame.lowering import artefacts
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import compile_product

Q = [0.01, 0.02, 0.015]
R = [0.1, 0.2, 0.05]
AMOUNT = [100.0, 50.0, 80.0]
PERIODS = 6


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


def _claims(af: ActuarialFrame, kind: str, *, clocked: bool = False) -> StateGraph:
    """Claims leave for recovery and death, read on a clock or not."""
    g = StateGraph("claims", states=["claim", "active", "dead"])
    if clocked:
        g.clock("claim")
    declare = g.probability if kind == "probability" else g.intensity
    declare("claim", "active", af.r)
    declare("claim", "dead", af.q)
    return g


def _stay(kind: str, q: float, r: float) -> float:
    """Return the claim's stay as the kernel computes it, active first."""
    if kind == "probability":
        to_active, to_dead = r, q
    else:
        total, h = r + q, 1 / 12
        leaving = 1 - math.exp(-h * total)
        to_active, to_dead = leaving / total * r, leaving / total * q
    return (1.0 - to_active) - to_dead


def _start(clocked: bool) -> dict[str, Any]:  # noqa: FBT001 -- the one switch
    return {"given": "claim", **({"time_in": 0} if clocked else {})}


@pytest.mark.parametrize("clocked", [False, True], ids=["no clock", "clocked"])
@pytest.mark.parametrize("kind", ["probability", "intensity"])
def test_the_stream_pays_the_lives_that_stay(kind: str, clocked: bool) -> None:  # noqa: FBT001
    """Closed form: the cash is the lives at the start, the stay and the amount."""
    af = _frame()
    g = _claims(af, kind, clocked=clocked)
    g.pays(
        af.amount,
        while_in="claim",
        timing="end_of_period",
        lives="staying",
        name="paid",
    )
    af.lives = g.occupancy(af, state="claim", **_start(clocked))
    af.cash = g.cashflow(af, "paid", **_start(clocked))
    out = af.collect()
    for q, r, amount, lives, cash in zip(
        Q, R, AMOUNT, out["lives"].to_list(), out["cash"].to_list(), strict=True
    ):
        stay = _stay(kind, q, r)
        assert cash[:PERIODS] == pytest.approx(
            [lives[t] * stay * amount for t in range(PERIODS)], rel=1e-14
        )
        # No life enters the claim here, so the lives that stay are the next
        # period's lives: the stream pays them.
        assert cash[:PERIODS] == pytest.approx(
            [lives[t + 1] * amount for t in range(PERIODS)], rel=1e-14
        )


def test_with_forces_the_stay_is_the_conversion_s() -> None:
    """exp(-h H) up to rounding: no pattern written by hand reaches it without h."""
    af = _frame()
    g = _claims(af, "intensity")
    g.pays(1.0, while_in="claim", timing="end_of_period", lives="staying", name="x")
    af.lives = g.occupancy(af, state="claim", given="claim")
    af.cash = g.cashflow(af, "x", given="claim")
    out = af.collect()
    for q, r, lives, cash in zip(
        Q, R, out["lives"].to_list(), out["cash"].to_list(), strict=True
    ):
        assert cash[0] / lives[0] == pytest.approx(math.exp(-(q + r) / 12), rel=1e-12)


def test_the_rest_of_the_pattern_is_paid_on_the_lives_that_stay() -> None:
    af = _frame()
    g = _claims(af, "probability", clocked=True)
    on_claim = g.time_in("claim")
    g.pays(
        af.amount,
        while_in="claim",
        timing="end_of_period",
        lives="staying",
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
            0.0 if t < 2 else lives[t] * (1 - r - q) * amount for t in range(PERIODS)
        ]
        assert cash[:PERIODS] == pytest.approx(expected, rel=1e-14)


def test_the_record_writes_the_stay_as_the_pattern_s_factor() -> None:
    af = _frame()
    g = _claims(af, "probability")
    g.pays(1.0, while_in="claim", timing="end_of_period", lives="staying", name="a")
    g.pays(
        1.0,
        while_in="claim",
        timing="end_of_period",
        lives="staying",
        name="b",
        pattern=af.amount,
    )
    g.pays(1.0, while_in="claim", timing="end_of_period", name="c")
    payments = {p["name"]: p for p in compile_product(g).product["payments"]}
    assert payments["a"]["pattern"] == {"op": "stay", "state": "claim"}
    assert payments["b"]["pattern"] == op_node_to_json(
        BinOp("mul", Stay("claim"), Col("amount"))
    )
    assert payments["c"]["pattern"] is None


def test_paying_the_lives_that_stay_is_a_different_product() -> None:
    def declared(lives: str) -> str:
        g = StateGraph("p", states=["claim", "dead"])
        g.probability("claim", "dead", 0.01)
        g.pays(1.0, while_in="claim", timing="end_of_period", lives=lives, name="x")
        return g.fingerprint()

    assert declared("staying") != declared("starting")


def test_the_leaf_reads_back_from_a_payload_and_nowhere_else() -> None:
    written = op_node_to_json(Stay("claim"))
    assert written == {"op": "stay", "state": "claim"}
    assert payload_tree_from_json(written) == Stay("claim")
    with pytest.raises(ValueError, match="'stay' is the share of a state's lives"):
        op_node_from_json(written)


def test_a_month_full_to_those_staying_and_half_to_those_leaving() -> None:
    """Two streams: the lives that stay at the full amount, every move out at half."""
    af = _frame()
    g = _claims(af, "probability")
    g.pays(
        af.amount,
        while_in="claim",
        timing="end_of_period",
        lives="staying",
        name="stay",
    )
    g.pays(0.5 * af.amount, on=("claim", "*"), name="leave")
    on = {p["name"]: p for p in compile_product(g).product["payments"]}["leave"]["on"]
    assert on == [{"from": "claim", "to": "active"}, {"from": "claim", "to": "dead"}]
    af.lives = g.occupancy(af, state="claim", given="claim")
    af.stay = g.cashflow(af, "stay", given="claim")
    af.leave = g.cashflow(af, "leave", given="claim")
    out = af.collect()
    for q, r, amount, lives, stay, leave in zip(
        Q,
        R,
        AMOUNT,
        out["lives"].to_list(),
        out["stay"].to_list(),
        out["leave"].to_list(),
        strict=True,
    ):
        for t in range(PERIODS):
            assert stay[t] + leave[t] == pytest.approx(
                lives[t] * amount * ((1 - r - q) + 0.5 * (r + q)), rel=1e-14
            )


def test_a_pooled_state_pays_as_its_full_grid_does() -> None:
    """The stay is proved on the rung where its moves' rates are, and pays alike."""

    def paid(ultimate_after: int | None) -> list[float]:
        af = _frame()
        g = StateGraph("pooled", states=["active", "claim", "dead"])
        g.clock("claim", ultimate_after=ultimate_after)
        on_claim = g.time_in("claim")
        g.probability("active", "claim", 0.05)
        g.probability("claim", "active", af.r * (1 + on_claim.clip(upper_bound=3)))
        # Capped at a column holding 3: the same on the rung, which no tree
        # proves, so the stay is checked there too.
        g.probability("claim", "dead", af.q * (1 + on_claim.clip(upper_bound=af.cap)))
        g.pays(1.0, while_in="claim", timing="end_of_period", lives="staying", name="x")
        af.cash = g.cashflow(af, "x")
        return [value for cash in af.collect()["cash"].to_list() for value in cash]

    pooled, full = paid(3), paid(None)
    assert any(value > 0 for value in full)
    assert pooled == pytest.approx(full, rel=1e-14)


def _grid(lives: str) -> pl.DataFrame:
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
    g.pays(af.amount, while_in="claim", timing="end_of_period", lives=lives, name="x")
    af.cash = g.cashflow(af, "x")
    return g.grid(af, of="cash")


def test_the_grid_shows_the_stay_and_keeps_the_lives_at_the_start() -> None:
    staying, starting = _grid("staying"), _grid("starting")
    assert "stay" in staying.columns
    assert "stay" not in starting.columns
    assert staying["lives"].to_list() == starting["lives"].to_list()
    claim = staying.filter(pl.col("state") == "claim", pl.col("period") < 4)
    for row in claim.iter_rows(named=True):
        assert (
            row["stay"] == (1.0 - row["rate__claim__active"]) - row["rate__claim__dead"]
        )
        assert row["cashflow"] == pytest.approx(
            row["lives"] * row["stay"] * 100.0, rel=1e-14
        )


def test_an_export_paying_the_lives_that_stay_validates() -> None:
    af = _frame()
    g = _claims(af, "intensity", clocked=True)
    g.pays(
        af.amount,
        while_in="claim",
        timing="end_of_period",
        lives="staying",
        name="paid",
        pattern=0.5 + 0.0 * af.q,
    )
    af.cash = g.cashflow(af, "paid", given="claim", time_in=0)
    af.collect()
    assert validate_artifact(
        GraphExporter(af).export(profile="executable"), deep=True
    ).ok


@pytest.mark.parametrize(
    ("declare", "match"),
    [
        pytest.param(
            {"while_in": "claim", "timing": "end_of_period", "lives": "stayers"},
            r"^g.pays\(lives='stayers'\): lives= says which lives",
            id="neither",
        ),
        pytest.param(
            {"on": ("claim", "dead"), "lives": "staying"},
            r"^g.pays\(on=\.\.\., lives='staying'\): a payment on a move",
            id="on a move",
        ),
        pytest.param(
            {"while_in": "claim", "timing": "beginning_of_period", "lives": "staying"},
            r"Pass timing='end_of_period'\.$",
            id="at the start",
        ),
        pytest.param(
            {"on": ("*", "*")},
            r"^g.pays\(on=\('\*', '\*'\)\) names no move",
            id="every move",
        ),
    ],
)
def test_a_payment_the_lives_cannot_be_paid_on_is_refused(
    declare: dict[str, Any], match: str
) -> None:
    g = _claims(_frame(), "probability")
    with pytest.raises(ValidationError, match=match):
        g.pays(1.0, name="x", **declare)
    assert not g.payments


def test_every_move_out_of_a_state_none_leaves_is_refused() -> None:
    g = StateGraph("p", states=["claim", "active", "dead"])
    g.probability("claim", "dead", 0.01)
    g.pays(1.0, on=("dead", "*"), name="x")
    with pytest.raises(ValidationError, match="no edge leaves 'dead'"):
        g.validate()


_STAY = {"op": "stay", "state": "claim"}


def _paid(pattern: dict[str, Any], **member: Any) -> dict[str, Any]:  # noqa: ANN401
    return {"name": "x", "sign": 1, "timing": "end_of_period", "pattern": pattern} | {
        "while_in": "claim",
        **member,
    }


@pytest.mark.parametrize(
    ("payload", "said"),
    [
        pytest.param(
            {
                "payments": [
                    _paid(
                        {
                            "op": "binop",
                            "kind": "mul",
                            "left": {"op": "stay", "state": "active"},
                            "right": op_node_to_json(Lit(1.0)),
                        }
                    )
                ]
            },
            "but the payment is made while in 'claim'",
            id="another state",
        ),
        pytest.param(
            {"transitions": [{"from": "claim", "to": "dead", "probability": _STAY}]},
            "the rate of the move from 'claim' to 'dead' reads stay('claim')",
            id="in a rate",
        ),
        pytest.param(
            {
                "payments": [
                    {
                        "name": "x",
                        "sign": 1,
                        "timing": "end_of_period",
                        "pattern": _STAY,
                        "on": [{"from": "claim", "to": "dead"}],
                    }
                ]
            },
            "the lives making a move do not stay",
            id="on a move",
        ),
        pytest.param(
            {"payments": [_paid(_STAY, timing="beginning_of_period")]},
            "is paid at 'beginning_of_period'",
            id="at the start",
        ),
        pytest.param(
            {
                "payments": [
                    _paid(
                        {
                            "op": "when_then",
                            "cond": op_node_to_json(Lit(value=True)),
                            "then": _STAY,
                            "otherwise": op_node_to_json(Lit(0.0)),
                        }
                    )
                ]
            },
            "reads stay where section 17 does not place it",
            id="inside a when",
        ),
    ],
)
def test_a_stay_placed_off_its_factor_is_refused(
    payload: dict[str, Any], said: str
) -> None:
    leaving = {"from": "claim", "to": "dead", "probability": op_node_to_json(Lit(0.01))}
    payload = {"transitions": [leaving], **payload}
    (finding,) = _stay_findings("n", payload)
    assert said in finding.message, finding.message
    assert json.dumps(payload)  # the payload is a document a reader holds


def test_a_stay_in_a_state_no_move_leaves_is_refused() -> None:
    """As a payment while in such a state is: its lives stay to the end."""
    payload = {
        "transitions": [
            {"from": "claim", "to": "dead", "probability": op_node_to_json(Lit(0.01))}
        ],
        "payments": [_paid({"op": "stay", "state": "dead"}, while_in="dead")],
    }
    (finding,) = _stay_findings("n", payload)
    assert "reads stay('dead'), but no move leaves 'dead'" in finding.message


@pytest.mark.parametrize(
    "clock_first", [True, False], ids=["clock first", "clock after"]
)
def test_the_clock_may_be_declared_after_the_staying_payment(clock_first: bool) -> None:  # noqa: FBT001
    """A clock declared later checks the payment on the grid, the stay passing."""
    af = _frame()
    g = StateGraph("late", states=["claim", "active", "dead"])
    if clock_first:
        g.clock("claim")
    g.probability("claim", "active", af.r)
    g.probability("claim", "dead", af.q)
    g.pays(
        af.amount, while_in="claim", timing="end_of_period", lives="staying", name="x"
    )
    if not clock_first:
        g.clock("claim")
    af.cash = g.cashflow(af, "x", given="claim", time_in=0)
    af.lives = g.occupancy(af, state="claim", given="claim", time_in=0)
    out = af.collect()
    for q, r, amount, lives, cash in zip(
        Q, R, AMOUNT, out["lives"].to_list(), out["cash"].to_list(), strict=True
    ):
        assert cash[:PERIODS] == pytest.approx(
            [lives[t] * (1 - r - q) * amount for t in range(PERIODS)], rel=1e-14
        )
