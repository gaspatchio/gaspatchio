# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""``g.probabilities_in_order`` declares a state's decrements applied in turn.

Each stage applies among the lives the stages before it leave: a move in
stage k takes its own rate times, for each earlier stage, one less that
stage's rates summed. The call declares ordinary probabilities with that
composition written out, so the product records the moves a modeller would
have written by hand, tree for tree, and a reviewer reads the order in them.
"""

from __future__ import annotations

import datetime
import re
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape
from gaspatchio.errors.validation import ValidationError
from gaspatchio.frame.lowering import artefacts
from gaspatchio.multistate import StateGraph

STATES = ["active", "dead", "lapsed", "sick"]


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def _frame() -> ActuarialFrame:
    book = pl.DataFrame(
        {
            "policy_id": [1, 2],
            "q": [0.01, 0.02],
            "w": [0.05, 0.03],
            "i": [0.002, 0.004],
            "r": [0.2, 0.1],
        }
    )
    return ActuarialFrame(book).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=6, frequency="monthly"
    )


def test_each_move_is_the_composition_a_modeller_writes_by_hand() -> None:
    """Death, then lapse among survivors, then inception among survivors of both."""
    af = _frame()
    ordered = StateGraph("ip", states=STATES)
    ordered.probabilities_in_order(
        "active", [{"dead": af.q}, {"lapsed": af.w}, {"sick": af.i}]
    )
    by_hand = StateGraph("ip", states=STATES)
    by_hand.probability("active", "dead", af.q)
    by_hand.probability("active", "lapsed", (1.0 - af.q) * af.w)
    by_hand.probability("active", "sick", (1.0 - af.q) * (1.0 - af.w) * af.i)

    assert [(e.dst, e.kind, e.rate) for e in ordered.edges] == [
        (e.dst, e.kind, e.rate) for e in by_hand.edges
    ]
    assert ordered.fingerprint() == by_hand.fingerprint()


def test_moves_in_one_stage_share_the_survivors_of_the_stages_before() -> None:
    """Death first, then recovery and lapse competing among the survivors."""
    af = _frame()
    ordered = StateGraph("sick", states=["sick", "active", "lapsed", "dead"])
    ordered.probabilities_in_order(
        "sick", [{"dead": af.q}, {"active": af.r, "lapsed": af.w}]
    )
    by_hand = StateGraph("sick", states=["sick", "active", "lapsed", "dead"])
    by_hand.probability("sick", "dead", af.q)
    by_hand.probability("sick", "active", (1.0 - af.q) * af.r)
    by_hand.probability("sick", "lapsed", (1.0 - af.q) * af.w)
    assert ordered.fingerprint() == by_hand.fingerprint()


def test_a_third_stage_reads_one_less_the_second_stage_summed() -> None:
    af = _frame()
    g = StateGraph("three", states=[*STATES, "sick2"])
    g.probabilities_in_order(
        "active", [{"dead": af.q}, {"lapsed": af.w, "sick": af.r}, {"sick2": af.i}]
    )
    by_hand = StateGraph("three", states=[*STATES, "sick2"])
    by_hand.probability("active", "dead", af.q)
    by_hand.probability("active", "lapsed", (1.0 - af.q) * af.w)
    by_hand.probability("active", "sick", (1.0 - af.q) * af.r)
    by_hand.probability("active", "sick2", (1.0 - af.q) * (1.0 - (af.w + af.r)) * af.i)
    assert g.fingerprint() == by_hand.fingerprint()


def test_the_lives_move_as_the_order_says() -> None:
    """Closed form: each period keeps (1 - q)(1 - w)(1 - i) of the active lives."""
    af = _frame()
    g = StateGraph("ip", states=STATES)
    g.probabilities_in_order(
        "active", [{"dead": af.q}, {"lapsed": af.w}, {"sick": af.i}]
    )
    af.active = g.occupancy(af, state="active")
    af.sick = g.occupancy(af, state="sick")
    out = af.collect()
    for q, w, i, active, sick in zip(
        [0.01, 0.02],
        [0.05, 0.03],
        [0.002, 0.004],
        out["active"].to_list(),
        out["sick"].to_list(),
        strict=True,
    ):
        stay = (1 - q) * (1 - w) * (1 - i)
        inception = (1 - q) * (1 - w) * i
        assert active == pytest.approx([stay**t for t in range(7)], rel=1e-14)
        assert sick == pytest.approx(
            [inception * sum(stay**s for s in range(t)) for t in range(7)], rel=1e-14
        )


def test_a_rate_may_read_its_states_clock() -> None:
    """Out of a clocked state each composed rate is read on the cells, as declared."""
    af = _frame()
    g = StateGraph("claim", states=["sick", "active", "dead"])
    g.clock("sick")
    on_claim = g.time_in("sick")
    g.probabilities_in_order(
        "sick", [{"dead": af.q}, {"active": 0.1 + 0.01 * on_claim}]
    )
    af.back = g.occupancy(af, state="active", given="sick", time_in=0)
    first = af.collect()["back"].to_list()[0]
    assert first[1] == pytest.approx((1 - 0.01) * 0.1)


def _refused(declare: Any, match: str) -> None:  # noqa: ANN401
    with pytest.raises(ValidationError, match=match):
        declare()


@pytest.mark.parametrize(
    ("stages", "match"),
    [
        pytest.param({"dead": 0.01}, r"as a list of dicts.*got dict", id="a dict"),
        pytest.param("dead", r"as a list of dicts.*got str", id="text"),
        pytest.param([], r"got an empty list, which declares no exit", id="empty"),
        pytest.param([{"dead": 0.01}, {}], r"stage 2 is empty", id="empty stage"),
        pytest.param([("dead", 0.01)], r"stage 1 is tuple, not a dict", id="a pair"),
        pytest.param(
            [{"dead": 0.01}, {"dead": 0.02}],
            r"'dead' is named in stage 1 and again in stage 2",
            id="twice",
        ),
        pytest.param([{"active": 0.01}], r"stage 1 names 'active' itself", id="itself"),
        pytest.param([{"gone": 0.01}], r"gone", id="no such state"),
    ],
)
def test_stages_not_as_documented_are_refused(stages: object, match: str) -> None:
    g = StateGraph("bad", states=STATES)
    _refused(lambda: g.probabilities_in_order("active", stages), match)  # type: ignore[arg-type]
    assert not g.edges


def test_a_state_declared_by_another_call_is_refused() -> None:
    g = StateGraph("twice", states=STATES)
    g.probability("active", "dead", 0.01)
    _refused(
        lambda: g.probabilities_in_order("active", [{"lapsed": 0.05}]),
        re.escape("already declared, with g.probability('active', 'dead', ...)"),
    )


def test_a_state_of_forces_is_refused_with_why_it_has_no_order() -> None:
    g = StateGraph("forces", states=STATES)
    g.intensity("active", "dead", 0.01)
    _refused(
        lambda: g.probabilities_in_order("active", [{"lapsed": 0.05}]),
        r"annual forces, which compete rather than apply in turn",
    )


def test_a_state_declared_in_order_takes_no_other_exit() -> None:
    g = StateGraph("whole", states=STATES)
    g.probabilities_in_order("active", [{"dead": 0.01}])
    _refused(
        lambda: g.probability("active", "lapsed", 0.05),
        re.escape("declared by g.probabilities_in_order('active', ...), whole"),
    )
    _refused(
        lambda: g.intensity("active", "lapsed", 0.05),
        re.escape("declared by g.probabilities_in_order('active', ...), whole"),
    )
    _refused(
        lambda: g.probabilities_in_order("active", [{"lapsed": 0.05}]),
        re.escape("by an earlier g.probabilities_in_order('active', ...)"),
    )
    assert [(e.src, e.dst) for e in g.edges] == [("active", "dead")]


@pytest.mark.parametrize("stage", [0, 1, 2])
def test_a_rate_named_by_its_column_is_refused_as_g_probability_refuses_it(
    stage: int,
) -> None:
    """In any stage, in g.probability's own words, and nothing is declared."""
    af = _frame()
    stages: list[dict[str, Any]] = [{"dead": af.q}, {"lapsed": af.w}, {"sick": af.i}]
    dst = next(iter(stages[stage]))
    stages[stage] = {dst: "w"}
    g = StateGraph("named", states=STATES)
    with pytest.raises(ValidationError) as in_order:
        g.probabilities_in_order("active", stages)
    with pytest.raises(ValidationError) as alone:
        StateGraph("named", states=STATES).probability("active", dst, "w")  # type: ignore[arg-type]
    assert str(in_order.value) == str(alone.value)
    assert not g.edges


@pytest.mark.parametrize(
    ("stages", "match"),
    [
        pytest.param(
            [{"dead": 0.01}, {"lapsed": True}],
            r"the rate on the edge 'active' -> 'lapsed' is True",
            id="a flag, read before any move",
        ),
        pytest.param(
            "placement",
            r"time_in\('sick'\)",
            id="refused as the move is declared",
        ),
    ],
)
def test_a_call_refused_part_way_declares_nothing(stages: object, match: str) -> None:
    """All or nothing: the corrected call declares the state afresh."""
    g = StateGraph("whole", states=STATES)
    g.clock("sick")
    if stages == "placement":
        # Stage 2 reads another state's clock, which g.probability refuses as
        # its move is declared, after stage 1's move.
        stages = [{"dead": 0.01}, {"lapsed": 0.05 + g.time_in("sick")}]
    _refused(lambda: g.probabilities_in_order("active", stages), match)  # type: ignore[arg-type]
    assert not g.edges
    g.probabilities_in_order("active", [{"dead": 0.01}, {"lapsed": 0.05}])
    assert [(e.src, e.dst) for e in g.edges] == [
        ("active", "dead"),
        ("active", "lapsed"),
    ]
