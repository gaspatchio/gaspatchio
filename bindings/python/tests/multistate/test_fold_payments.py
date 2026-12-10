# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A product's payments in the fold: each stream's cash, reserve and value at start.

The fold sends the kernel every payment the product declares, in the order
its payload writes them -- by name, a payment on several moves once per move
in ``(from, to)`` order -- and reads each stream back by its name, the sum of
its moves' fields. Lives read no payment. The values are held to numbers
worked by hand and to the per-cell referee.
"""

from __future__ import annotations

import datetime
import math
import re
import struct
from fractions import Fraction
from typing import TYPE_CHECKING

import polars as pl
import polars.selectors as cs
import pytest

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio.assumptions import Table
from gaspatchio.frame.lowering import artefacts
from gaspatchio.frame.lowering.state_graph_fold import kernel_kwargs, stream_expr
from gaspatchio.frame.lowering.state_graph_refusal import FoldRefusals
from gaspatchio.frame.lowering.state_graph_spec import (
    STATE_GRAPH_PREFIX,
    fold_column,
    fold_columns,
    kernel_payments,
    stream_fields,
    struct_dtype,
)
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._fold import Folded, fold, prepare
from tests.multistate.collected import collected
from tests.multistate.ip_book import ip_tables, policies, projected
from tests.multistate.referee import BOP, EOP, RefModel, Sojourn, Transition, solve
from tests.multistate.test_dlr_declaration import declare
from tests.multistate.test_fold_plan import TOL, assert_each_policy_once, gap

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

# Per-period probabilities of the three-state product the payments are worked on.
TO_DISABLED, ACTIVE_DIES, DISABLED_DIES = 0.1, 0.02, 0.05
# A field of the fold's answer as the kernel names it: no refusal may say one.
KERNEL_FIELD = re.compile(r"\b(?:occ|cf|held|v0)_\d")


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    return ip_tables("fold_payments")


def three_state(
    *,
    periods: int = 3,
    steps_per_year: int = 12,
    reverse: bool = False,
    pays: bool = True,
) -> tuple[ActuarialFrame, StateGraph]:
    """Return one policy on a fixed step, and a product paying each way a payment can.

    A premium collected at the start of each period while active, a benefit
    paid at the end of each period while disabled, and a death benefit on
    every move into 'dead': ``on=('*', 'dead')``, two moves. ``reverse``
    declares the same lines in the opposite order, and ``pays=False`` the
    same moves with no payment.
    """
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1]})).projection.set(
        n_periods=periods, steps_per_year=steps_per_year
    )
    g = StateGraph("three", states=["active", "disabled", "dead"])
    moves = [
        ("active", "disabled", TO_DISABLED),
        ("active", "dead", ACTIVE_DIES),
        ("disabled", "dead", DISABLED_DIES),
    ]
    for src, dst, p in reversed(moves) if reverse else moves:
        g.probability(src, dst, p)
    payments = [
        lambda: g.collects(
            1.0, while_in="active", timing="beginning_of_period", name="premium"
        ),
        lambda: g.pays(
            1.0, while_in="disabled", timing="end_of_period", name="benefit"
        ),
        lambda: g.pays(1.0, on=("*", "dead"), name="death"),
    ]
    for declare_one in (reversed(payments) if reverse else payments) if pays else ():
        declare_one()
    return af, g


def read(folded: Folded, **exprs: pl.Expr) -> dict[int, dict[str, object]]:
    """Return each policy's ``exprs`` read off the folded plan, by policy."""
    out = collected(
        folded.plan.select(
            "policy_id", *(expr.alias(name) for name, expr in exprs.items())
        )
    )
    assert_each_policy_once(out)
    return {row.pop("policy_id"): row for row in out.to_dicts()}


def test_the_kernel_is_sent_each_payment_a_payment_on_moves_once_per_move() -> None:
    """By name; 'death' on ('*', 'dead') is the two moves into 'dead', (from, to) order.

    The moves are laid in the fingerprint's order: ('active', 'dead') is
    move 0, ('active', 'disabled') move 1, ('disabled', 'dead') move 2.
    """
    af, g = three_state()

    sent = kernel_kwargs(prepare(af, g).spec)

    assert sent["edges"] == [[0, 2], [0, 1], [1, 2]]
    assert sent["payments"] == [
        {"kind": "sojourn", "state": 1, "timing": "end_of_period"},
        {"kind": "transition", "edge": 0},
        {"kind": "transition", "edge": 2},
        {"kind": "sojourn", "state": 0, "timing": "beginning_of_period"},
    ]
    assert sent["payment_names"] == ["benefit", "death", "death", "premium"]


def test_the_struct_holds_each_payment_s_cash_reserve_and_value_at_start() -> None:
    """In the kernel's order; the value at start is one number per policy."""
    af, g = three_state()
    lists = pl.List(pl.Float64)

    struct = struct_dtype(prepare(af, g).spec)

    assert [(field.name, field.dtype) for field in struct.fields] == [
        *((f"occ_{i}", lists) for i in range(3)),
        *((f"cf_{k}", lists) for k in range(4)),
        *((f"held_{i}_{k}", lists) for i in range(3) for k in range(4)),
        *((f"v0_{k}", pl.Float64) for k in range(4)),
    ]


def test_two_declaring_orders_send_the_kernel_one_order() -> None:
    """Moves and payments declared backwards: the same payments, the same struct."""
    af, g = three_state()
    backwards_af, backwards = three_state(reverse=True)

    spec, other = prepare(af, g).spec, prepare(backwards_af, backwards).spec

    assert kernel_kwargs(other) == kernel_kwargs(spec)
    assert struct_dtype(other) == struct_dtype(spec)


def test_a_stream_is_the_sum_of_its_moves_fields_in_the_kernel_s_order() -> None:
    af, g = three_state()
    spec = prepare(af, g).spec

    assert stream_fields(spec, "cashflow", "death") == ("cf_1", "cf_2")
    assert stream_fields(spec, "value0", "premium") == ("v0_3",)
    assert stream_fields(spec, "held", "benefit", state="disabled") == ("held_1_0",)
    assert stream_fields(spec, "held", "death", state="active") == (
        "held_0_1",
        "held_0_2",
    )


def test_a_stream_the_product_does_not_declare_is_refused_by_its_name() -> None:
    af, g = three_state()
    with pytest.raises(
        ValueError,
        match=(
            r"StateGraph 'three' declares no payment named 'lapse'; its payments "
            r"are 'benefit', 'death', 'premium'"
        ),
    ):
        stream_fields(prepare(af, g).spec, "cashflow", "lapse")


def test_a_stream_read_off_a_product_with_no_payments_says_it_has_none() -> None:
    af, g = three_state(pays=False)

    with pytest.raises(
        ValueError,
        match=(
            r"StateGraph 'three' declares no payments, so it has no payment named "
            r"'benefit' to read\. Declare it on the product with g\.pays\(\.\.\., "
            r"name='benefit'\) or g\.collects\(\.\.\., name='benefit'\), or read a "
            r"product that declares it\."
        ),
    ) as refused:
        stream_fields(prepare(af, g).spec, "cashflow", "benefit")

    assert "none" not in str(refused.value)


def bits(values: Iterable[float]) -> list[bytes]:
    """Return each number's eight bytes: ``==`` reads -0.0 as 0.0, and these do not."""
    return [struct.pack(">d", value) for value in values]


def test_lives_are_the_same_whatever_the_product_pays(
    tables: dict[str, Table],
) -> None:
    """A premium and a benefit, a benefit, no payment at all: bit for bit, every state.

    The forward fold reads no payment, so no payment can move a life, and a
    product with none folds as it did before payments reached the fold: only
    the lives, and no payment sent.
    """
    af = projected(policies([55, 60], monthly_premium=[0.03, 0.03]))
    both = fold(af, declare(af, tables, collects_premium=True))
    benefit = fold(af, declare(af, tables))
    free = fold(af, declare(af, tables, pays_benefit=False))

    def lives(folded: Folded) -> dict[int, dict[str, list[bytes]]]:
        states = folded.spec.states
        got = read(
            folded, **{state: pl.col(folded.occupancy(state)) for state in states}
        )
        return {
            policy: {state: bits(row[state]) for state in states}
            for policy, row in got.items()
        }

    assert [paid.name for paid in both.spec.payments] == ["benefit", "premium"]
    assert [paid.name for paid in benefit.spec.payments] == ["benefit"]
    assert free.spec.payments == ()
    sent = kernel_kwargs(free.spec)
    assert (sent["payments"], sent["payment_names"]) == ([], [])
    assert struct_dtype(free.spec).fields == [
        pl.Field(f"occ_{i}", pl.List(pl.Float64)) for i in range(len(free.spec.states))
    ]
    held = lives(free)
    assert any(cell != bits([0.0])[0] for cell in held[1]["disabled"])
    assert lives(both) == held
    assert lives(benefit) == held


def test_a_policy_the_projection_lays_no_period_is_worth_nothing_at_start(
    tables: dict[str, Table],
) -> None:
    """The second policy's term is 0: no period runs, so no payment is made.

    The projection lays it one boundary (a null term is refused at set(),
    GitHub #189). Its cash and reserve are that one boundary's 0.0, as long as
    its month, and its value at the start is 0.0, the value of no payments --
    not a list, and not -0.0.
    """
    book = policies([55, 60]).with_columns(term_months=pl.Series([120, 0]))
    af = projected(book)
    folded = fold(af, declare(af, tables))

    got = read(
        folded,
        cash=stream_expr(folded.spec, "cashflow", "benefit"),
        held=stream_expr(folded.spec, "held", "benefit", state="disabled"),
        start=stream_expr(folded.spec, "value0", "benefit"),
    )[2]

    assert got["cash"] == [0.0]
    assert got["held"] == [0.0]
    assert got["start"] == 0.0
    assert str(got["start"]) == "0.0"


def assert_in_the_model_s_words(said: str) -> None:
    """Assert a refusal names the product, and no hidden column or kernel field."""
    assert "StateGraph 'three'" in said, said
    assert STATE_GRAPH_PREFIX not in said, said
    assert not KERNEL_FIELD.search(said), said
    assert "kernel" not in said, said


def assigned(selection: pl.Expr) -> Callable[[ActuarialFrame], ActuarialFrame]:
    """Return the line writing ``selection`` to the column ``total``."""

    def line(af: ActuarialFrame) -> ActuarialFrame:
        af.total = selection
        return af

    return line


def valued(*, pays: bool = True) -> ActuarialFrame:
    """Return a frame holding a model's float column and a read of the lives."""
    af, g = three_state(pays=pays)
    af.rate = af.policy_id * 0.5
    af.x = g.occupancy(af, state="disabled")
    return af


_FLOATS = pl.sum_horizontal(pl.col(pl.Float64))
# Each line reaches the one plain float a model holds here, 0.5, by its type:
# the value at start is the fold's first plain number, so it reaches that too.
_OVER_THE_FLOATS: dict[str, Callable[[ActuarialFrame], ActuarialFrame]] = {
    "a column of the type": assigned(_FLOATS),
    "a selector of the type": assigned(pl.sum_horizontal(cs.by_dtype(pl.Float64))),
    "a filter": lambda af: af.filter(_FLOATS > 0.25),
    "a sort": lambda af: af.sort(pl.col(pl.Float64)),
}
_CASH = assigned(pl.col(r"^.*_cf_\d+$").list.sum())


@pytest.mark.parametrize(
    ("line", "reaches_the_model"),
    [
        pytest.param(_CASH, False, id="a regex on the cash"),
        *(pytest.param(line, True, id=name) for name, line in _OVER_THE_FLOATS.items()),
    ],
)
def test_a_line_cannot_reach_a_payment_through_a_selection(
    line: Callable[[ActuarialFrame], ActuarialFrame], *, reaches_the_model: bool
) -> None:
    """A payment's cash and its value at start sit where the lives do, and are refused.

    The refusal names what the line reaches of the model's own columns, so the
    model can name them instead.
    """
    af = valued()
    columns = list(af.columns)

    with pytest.raises(ValueError, match="selection of columns") as refused:
        line(af)

    said = str(refused.value)
    assert_in_the_model_s_words(said)
    assert ("Of the model's columns it reaches rate." in said) is reaches_the_model
    assert af.columns == columns


@pytest.mark.parametrize("line", list(_OVER_THE_FLOATS))
@pytest.mark.parametrize(
    "held",
    [
        pytest.param(lambda: valued().materialize(), id="frozen"),
        pytest.param(lambda: valued(pays=False), id="a product with no payments"),
    ],
)
def test_the_line_runs_where_no_payment_sits_among_the_model_s_columns(
    line: str, held: Callable[[], ActuarialFrame]
) -> None:
    """Freezing the frame drops the fold's columns; a product with no payments has none.

    Either way the type reaches the model's one float and nothing else, so the
    line answers from it alone: ``total`` where it writes one, ``rate`` where
    it only chooses or orders the policy.
    """
    out = _OVER_THE_FLOATS[line](held()).collect()

    assert out["policy_id"].to_list() == [1]
    assert out.get_column("total", default=out["rate"]).to_list() == [0.5]


@pytest.mark.parametrize(
    ("field", "answers"),
    [
        ("cf_1", "the cash of 'death'"),
        ("cf_2", "the cash of 'death'"),
        ("held_1_0", "the reserve held in 'disabled' for 'benefit'"),
        ("v0_3", "the value at the start of 'premium'"),
    ],
)
def test_a_payment_read_given_no_name_is_refused_without_its_column(
    field: str, answers: str
) -> None:
    """A stream's field names the stream, and the state a reserve is held in.

    A stream on two moves is two fields, each said as the stream.
    """
    af, g = three_state()
    af.x = g.occupancy(af, state="disabled")
    (valuation,) = af._state_graph_runs  # noqa: SLF001

    with pytest.raises(ValueError, match="no name of its own") as refused:
        af.with_columns(pl.col(fold_column(valuation, field)))

    said = str(refused.value)
    assert_in_the_model_s_words(said)
    assert f"This line reads {answers} of StateGraph 'three'" in said


# --- each payment on its own timing, undiscounted ------------------------------

# The three-state product worked by hand at a discount of one.
# Lives at the start of t = 0, 1, 2: active 1, 22/25, 484/625 (0.88 stay);
# disabled 0, 1/10, 183/1000 (0.95 stay, 0.1 of the active arriving). Cash for
# period t sits at t whatever its timing, and is 0 at T = 3:
#   premium (start, while active)   a(t)
#   benefit (end, while disabled)   d(t)
#   death (end, every move in)      0.02 a(t) + 0.05 d(t)
# Values fold back from V(3) = 0, a start-of-period payment undiscounted, the
# rest one period on (v = 1 here):
#   V_d(t) = [benefit] + 0.05 [death] + 0.95 V_d(t+1)
#   V_a(t) = [premium] + 0.02 [death] + 0.1 V_d(t+1) + 0.88 V_a(t+1)
# and the reserve held in a state is its lives times its value.
CASH = {
    "benefit": [0, Fraction(1, 10), Fraction(183, 1000), 0],
    "death": [Fraction(1, 50), Fraction(113, 5000), Fraction(12319, 500000), 0],
    "premium": [1, Fraction(22, 25), Fraction(484, 625), 0],
}
HELD_UNDISCOUNTED = {
    ("active", "benefit"): [Fraction(283, 1000), Fraction(11, 125), 0, 0],
    ("active", "death"): [
        Fraction(33619, 500000),
        Fraction(2343, 62500),
        Fraction(242, 15625),
        0,
    ],
    ("active", "premium"): [
        Fraction(1659, 625),
        Fraction(1034, 625),
        Fraction(484, 625),
        0,
    ],
    ("disabled", "benefit"): [0, Fraction(39, 200), Fraction(183, 1000), 0],
    ("disabled", "death"): [0, Fraction(39, 4000), Fraction(183, 20000), 0],
    ("disabled", "premium"): [0, 0, 0, 0],
}
START_UNDISCOUNTED = {
    "benefit": Fraction(283, 1000),
    "death": Fraction(33619, 500000),
    "premium": Fraction(1659, 625),
}
STREAMS = ("benefit", "death", "premium")


def three_state_referee(v: float) -> RefModel:
    """Return the three-state product as the per-cell referee states it."""
    p = {
        ("active", "dead"): ACTIVE_DIES,
        ("active", "disabled"): TO_DISABLED,
        ("disabled", "dead"): DISABLED_DIES,
    }
    return RefModel(
        states=("active", "disabled", "dead"),
        clocks={},
        edges=tuple(p),
        prob=lambda e, _t, _d, _et: p[e],
        horizon=3,
        v=lambda _t: v,
        sojourns=(
            Sojourn("premium", "active", BOP, lambda _t, _d, _et: 1.0),
            Sojourn("benefit", "disabled", EOP, lambda _t, _d, _et: 1.0),
        ),
        transitions=(
            Transition("death", ("active", "dead"), lambda _t: 1.0),
            Transition("death", ("disabled", "dead"), lambda _t: 1.0),
        ),
    )


def streams(folded: Folded) -> dict[str, object]:
    """Return policy 1's cash, reserve in each state and value at start, by stream."""
    exprs: dict[str, pl.Expr] = {}
    for name in STREAMS:
        exprs[f"cash {name}"] = stream_expr(folded.spec, "cashflow", name)
        exprs[f"start {name}"] = stream_expr(folded.spec, "value0", name)
        for state in ("active", "disabled"):
            exprs[f"held {state} {name}"] = stream_expr(
                folded.spec, "held", name, state=state
            )
    return read(folded, **exprs)[1]


def exact(values: list[Fraction | int]) -> list[float]:
    return [float(value) for value in values]


def test_each_payment_s_cash_lands_at_its_own_period_whatever_its_timing() -> None:
    """A premium at the start, a benefit at the end, a payment on a move: all at t."""
    af, g = three_state()
    got = streams(fold(af, g))
    ref = solve(three_state_referee(1.0), "active")
    for name, hand in CASH.items():
        assert gap(got[f"cash {name}"], exact(hand)) <= TOL, name
        assert gap(got[f"cash {name}"], ref.cashflow[name]) <= TOL, name


def test_the_reserve_and_the_value_at_start_undiscounted_are_the_hand_figures() -> None:
    af, g = three_state()
    got = streams(fold(af, g))
    ref = solve(three_state_referee(1.0), "active")
    for (state, name), hand in HELD_UNDISCOUNTED.items():
        held = got[f"held {state} {name}"]
        assert gap(held, exact(hand)) <= TOL, (state, name)
        assert gap(held, ref.held[(state, name)]) <= TOL, (state, name)
    for name, hand in START_UNDISCOUNTED.items():
        assert gap([got[f"start {name}"]], [float(hand)]) <= TOL, name
        assert gap([got[f"start {name}"]], [ref.value0[name]]) <= TOL, name


def test_no_stream_holds_a_negative_zero() -> None:
    """A state that holds no value of a stream holds +0.0, never -0.0.

    'disabled' holds none of the premium, and every stream is 0 at T. -0.0
    equals 0 and passes every tolerance; a sign test, a CSV and the conformance
    reader, which counts from +0.0, tell the two apart.
    """
    af, g = three_state()
    got = streams(fold(af, g))
    signed = {
        key: value
        for key, value in got.items()
        if any(
            math.isnan(x) or math.copysign(1.0, x) < 0
            for x in (value if isinstance(value, list) else [value])
        )
    }
    assert not signed, signed


# --- a refusal in a pattern names the pattern --------------------------------------


def _by_age_to(last_age: int, name: str) -> Table:
    ages = list(range(18, last_age + 1))
    return Table(
        name=name,
        source=pl.DataFrame({"age": ages, "s": [1.0] * len(ages)}),
        dimensions={"age": "age"},
        value="s",
    )


def test_a_pattern_that_misses_its_table_is_refused_by_its_stream() -> None:
    """A benefit scale to age 61 for lives on claim to 64, in a state with no clock.

    The pattern acts on one value, so it is read only where lives are paid,
    and the miss is at the ages they reach. The product is valued whole, so
    a read of the lives alone is refused by it too.
    """
    af = projected(policies([58, 60]))
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.05)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.02)
    scale = _by_age_to(61, "fold_pattern_to_61")
    g.pays(
        1.0,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
        pattern=scale.lookup(age=af.attained_age),
    )
    folded = fold(af, g)

    with pytest.raises(pl.exceptions.PolarsError) as caught:
        read(folded, cash=stream_expr(folded.spec, "cashflow", "benefit"))
    message = str(caught.value)
    assert message.startswith(
        "StateGraph 'ip': the pattern of 'benefit': Lookup on table "
        "'fold_pattern_to_61' has missing keys"
    ), message
    assert "the rate on" not in message, message
    with pytest.raises(pl.exceptions.PolarsError, match="the pattern of 'benefit'"):
        read(folded, lives=pl.col(folded.occupancy("disabled")))


def test_a_pattern_keyed_on_the_clock_is_refused_on_the_seed_lane_with_the_cap() -> (
    None
):
    """Claims 30 months old, a benefit scale by months on claim to 23.

    No life returns to 'disabled', so the claims' grid is never reached and
    the lane is where the pattern is read and refused.
    """
    af = projected(policies([55, 60], months_on_claim=[30, 30]))
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.01)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.02)
    scale = Table(
        name="fold_scale_by_month",
        source=pl.DataFrame({"m": list(range(24)), "s": [1.0] * 24}),
        dimensions={"m": "m"},
        value="s",
    )
    g.pays(
        1.0,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
        pattern=scale.lookup(m=g.time_in("disabled")),
    )
    folded = fold(af, g, given="disabled", time_in=af.months_on_claim)

    with pytest.raises(pl.exceptions.PolarsError) as caught:
        read(folded, cash=stream_expr(folded.spec, "cashflow", "benefit"))
    message = str(caught.value)
    assert message.startswith(
        "StateGraph 'ip': the pattern of 'benefit' on the seed lane: Lookup on "
        "table 'fold_scale_by_month' has missing keys"
    ), message
    assert (
        "The table's 'm' runs to 23. Where a life spends more periods in "
        "'disabled' than that and the pattern is the same from 23 periods on, cap "
        "the count where the table stops: "
        "g.time_in('disabled').clip(upper_bound=23)"
    ) in message, message


def test_a_pattern_that_is_text_is_refused_by_its_stream_where_the_fold_is_laid() -> (
    None
):
    af = projected(policies([55, 60], code=["a", "b"]))
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.05)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.02)
    g.pays(
        1.0,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
        pattern=af.code,
    )

    with pytest.raises(
        TypeError,
        match=(
            r"^the pattern of 'benefit': the value it reads -- the column 'code' -- "
            r"is text, and the pattern of 'benefit' reads a number"
        ),
    ) as caught:
        fold(af, g)
    assert "the pattern of 'benefit': the pattern of" not in str(caught.value)


# --- a pattern that is not a finite number --------------------------------------

NOT_FINITE = {"NaN": math.nan, "infinity": math.inf, "minus infinity": -math.inf}
# Each period of the pattern is held in a column of T + 1, so T is read nowhere.
PERIODS = 4


def pattern_with(value: float, at: int) -> list[float]:
    """Return one list of a pattern over the boundaries, ``value`` at period ``at``."""
    cells = [1.0 + t / 10 for t in range(PERIODS + 1)]
    cells[at] = value
    return cells


def on_pattern(
    pattern: list[float], *, seed: int | None = None, periods: int = PERIODS
) -> ActuarialFrame:
    """Return one policy over ``periods``, its pattern a column, its seed another."""
    return ActuarialFrame(
        pl.DataFrame({"policy_id": [1], "pat": [pattern], "d0": [seed or 0]})
    ).projection.set(n_periods=periods, steps_per_year=12)


def moves_of(g: StateGraph, *, onto: float = 0.1, back: bool = False) -> None:
    """Declare 'active' -> 'disabled' at ``onto``, and the rest of the three states."""
    g.probability("active", "disabled", onto)
    g.probability("active", "dead", 0.02)
    g.probability("disabled", "dead", 0.05)
    if back:
        g.probability("disabled", "active", 0.03)


def paid_in_disabled(  # noqa: PLR0913 -- the product's knobs
    pattern: list[float],
    *,
    clock: bool = True,
    pooled: int | None = None,
    onto: float = 0.1,
    seed: int | None = None,
    back: bool = False,
) -> Folded:
    """Return a benefit paid while in 'disabled', its pattern ``pattern``."""
    af = on_pattern(pattern, seed=seed)
    g = StateGraph("nf", states=["active", "disabled", "dead"])
    if clock:
        g.clock("disabled", ultimate_after=pooled)
    moves_of(g, onto=onto, back=back)
    g.pays(1.0, while_in="disabled", timing="end_of_period", name="s", pattern=af.pat)
    if seed is None:
        return fold(af, g)
    return fold(af, g, given="disabled", time_in=af.d0)


def paid_on_every_death(pattern: list[float]) -> Folded:
    """Return a payment on both moves into 'dead', its pattern ``pattern``."""
    af = on_pattern(pattern)
    g = StateGraph("nf", states=["active", "disabled", "dead"])
    moves_of(g)
    g.pays(1.0, on=("*", "dead"), name="s", pattern=af.pat)
    return fold(af, g)


# Where a pattern can be held, and a period a life can be paid it at. 'disabled'
# is first reached at t = 1, from 'active'; a seeded life is there from t = 0.
WHERE_A_LIFE_IS: dict[str, tuple[Callable[[list[float]], Folded], int]] = {
    "with no clock": (lambda p: paid_in_disabled(p, clock=False), 2),
    "on the full grid": (paid_in_disabled, 2),
    "on the full grid, on its diagonal": (paid_in_disabled, 1),
    "pooled": (lambda p: paid_in_disabled(p, pooled=2), 3),
    "seeded, on the lane": (lambda p: paid_in_disabled(p, seed=1), 0),
    "seeded, with lives returning": (
        lambda p: paid_in_disabled(p, seed=1, back=True),
        3,
    ),
    "in a state only a seed reaches": (
        lambda p: paid_in_disabled(p, seed=3),
        2,
    ),
    "with no lives in the state": (lambda p: paid_in_disabled(p, onto=0.0), 2),
    "on a stream of two moves": (paid_on_every_death, 2),
    "on the one move of two read at t = 0": (paid_on_every_death, 0),
}


def raw(
    folded: Folded, monkeypatch: pytest.MonkeyPatch
) -> list[dict[str, list[float]]]:
    """Return each kernel payment's cash, reserves and value at start, unrefused."""
    monkeypatch.setattr(FoldRefusals, "refuse_a_pattern_not_finite", lambda *_: None)
    columns = {
        name: fold_column(folded.spec.column, name)
        for name in (field.name for field in struct_dtype(folded.spec).fields)
    }
    assert set(columns.values()) == set(fold_columns(folded.spec))
    row = read(
        folded,
        **{name: pl.col(column) for name, column in columns.items()},
    )[1]
    states = range(len(folded.spec.states))
    return [
        {
            "cells": [
                *row[f"cf_{k}"],
                *(cell for i in states for cell in row[f"held_{i}_{k}"]),
            ],
            "start": [row[f"v0_{k}"]],
        }
        for k in range(len(kernel_payments(folded.spec)))
    ]


@pytest.mark.parametrize("value", NOT_FINITE.values(), ids=NOT_FINITE)
@pytest.mark.parametrize("where", WHERE_A_LIFE_IS)
def test_a_pattern_not_finite_where_a_life_is_is_refused_by_its_stream(
    where: str, value: float
) -> None:
    """The stream, the period and the policies, in the words a rate is refused in."""
    built, at = WHERE_A_LIFE_IS[where]
    folded = built(pattern_with(value, at))

    with pytest.raises(pl.exceptions.ComputeError) as refused:
        read(folded, cash=stream_expr(folded.spec, "cashflow", "s"))

    said = str(refused.value)
    assert said.startswith(
        f"StateGraph 'nf': the pattern of 's' at t={at} is not a finite number: "
        f"the cash it comes to in that period is "
    ), said
    assert "correct the value where it is computed" in said, said
    assert "The policies it refuses" in said, said
    assert STATE_GRAPH_PREFIX not in said, said
    assert not KERNEL_FIELD.search(said), said
    assert "kernel" not in said, said


@pytest.mark.parametrize("value", NOT_FINITE.values(), ids=NOT_FINITE)
@pytest.mark.parametrize("where", WHERE_A_LIFE_IS)
def test_the_value_at_start_shows_every_cell_that_is_not_finite(
    where: str, value: float, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What the refusal looks at: a value at start, for every cash and reserve cell.

    With the refusal lifted, a kernel payment with any cell not finite has a
    value at start not finite. The check reads that number alone, so this is
    what it stands on: a state with no lives (0 x NaN), a state only a seed
    reaches, each move of a stream, each pool.
    """
    built, at = WHERE_A_LIFE_IS[where]
    payments = raw(built(pattern_with(value, at)), monkeypatch)

    assert any(not all(map(math.isfinite, paid["cells"])) for paid in payments)
    for paid in payments:
        if not all(map(math.isfinite, paid["cells"])):
            assert not math.isfinite(paid["start"][0]), paid


# Where no life is. 'disabled' has no life at t = 0 unless a seed puts one there,
# and T is read by nobody.
WHERE_NO_LIFE_IS: dict[str, tuple[Callable[[list[float]], Folded], tuple[int, ...]]] = {
    "with no clock": (lambda p: paid_in_disabled(p, clock=False), (0, PERIODS)),
    "on the full grid": (paid_in_disabled, (0, PERIODS)),
    "pooled": (lambda p: paid_in_disabled(p, pooled=2), (0, PERIODS)),
    "seeded": (lambda p: paid_in_disabled(p, seed=1), (PERIODS,)),
    "on a stream of two moves": (paid_on_every_death, (PERIODS,)),
}


@pytest.mark.parametrize("value", NOT_FINITE.values(), ids=NOT_FINITE)
@pytest.mark.parametrize("where", WHERE_NO_LIFE_IS)
def test_a_pattern_not_finite_where_no_life_is_changes_nothing(
    where: str, value: float
) -> None:
    """Never read, so never refused: every value is the one a clean pattern gives."""
    built, periods = WHERE_NO_LIFE_IS[where]
    clean = pattern_with(1.0, 0)

    def answered(pattern: list[float]) -> dict[str, object]:
        folded = built(pattern)
        return read(
            folded,
            cash=stream_expr(folded.spec, "cashflow", "s"),
            start=stream_expr(folded.spec, "value0", "s"),
        )[1]

    for at in periods:
        dirty = list(clean)
        dirty[at] = value
        assert answered(dirty) == answered(clean), at


def test_a_pattern_on_a_policy_with_no_period_left_is_not_read() -> None:
    """One boundary and no period: a NaN its pattern holds is read by no one."""
    af = projected(policies([55, 65], level=[1.0, math.nan]))
    g = StateGraph("nf", states=["active", "disabled", "dead"])
    moves_of(g)
    g.pays(1.0, while_in="disabled", timing="end_of_period", name="s", pattern=af.level)
    folded = fold(af, g)

    got = read(folded, start=stream_expr(folded.spec, "value0", "s"))

    assert got[2]["start"] == 0.0


def test_the_policies_refused_are_named_by_the_pattern_s_value() -> None:
    """Two policies, one a ratio's 0/0: its cohort, and not the other, is named."""
    af = projected(policies([55, 60], num=[0.0, 1.0], den=[0.0, 2.0]))
    af.ratio = af.num / af.den
    g = StateGraph("nf", states=["active", "disabled", "dead"])
    moves_of(g)
    g.pays(1.0, on=("disabled", "dead"), name="s", pattern=af.ratio)
    folded = fold(af, g)

    with pytest.raises(pl.exceptions.ComputeError) as refused:
        read(folded, start=stream_expr(folded.spec, "value0", "s"))

    said = str(refused.value)
    assert said.startswith("StateGraph 'nf': the pattern of 's' at t=1 "), said
    assert "af.ratio=nan" in said, said


def test_a_finite_pattern_past_what_a_double_adds_up_to_is_said_of_the_total() -> None:
    """Every cash is finite, and their sum is not: no period is to blame."""
    pattern = [1.0e308] * (PERIODS + 1)
    af = on_pattern(pattern)
    g = StateGraph("nf", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.5)
    g.probability("disabled", "dead", 0.01)
    g.pays(1.0, while_in="disabled", timing="end_of_period", name="s", pattern=af.pat)
    folded = fold(af, g)

    with pytest.raises(pl.exceptions.ComputeError) as refused:
        read(folded, start=stream_expr(folded.spec, "value0", "s"))

    said = str(refused.value)
    assert said.startswith(
        "StateGraph 'nf': the pattern of 's': the value at the start comes to inf, "
        "though no period's cash does"
    ), said


# --- one tree's proof is its own ----------------------------------------------

RUNG = 3
# Long enough that a life is on the cells past the rung.
PAST_THE_RUNG = 9


def on_the_rung(**columns: int) -> ActuarialFrame:
    """Return one policy that runs past the rung, with ``columns``."""
    return ActuarialFrame(pl.DataFrame({"policy_id": [1], **columns})).projection.set(
        n_periods=PAST_THE_RUNG, steps_per_year=12
    )


def pool(*, rate: str, pattern: str) -> Folded:
    """Return one state pooled at the rung, its rate and pattern each written one way.

    'written' settles on the rung by a number in the tree; 'table' as well, its
    table read only below the rung and stopping there, so read past it, it
    misses; 'column' settles at the same count, read from a column, which the
    tree cannot prove. Every way holds the same values.
    """
    af = on_the_rung(rung=RUNG)
    g = StateGraph("nf", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=RUNG)
    on_claim = g.time_in("disabled")

    def tree(way: str, role: str, *, below: float, above: float) -> object:
        if way == "column":
            return when(on_claim < af.rung).then(below).otherwise(above)
        if way == "written":
            return when(on_claim < RUNG).then(below).otherwise(above)
        months = list(range(RUNG + 1))
        table = Table(
            name=f"fold_proof_{rate}_{pattern}_{role}",
            source=pl.DataFrame({"m": months, "x": [below] * len(months)}),
            dimensions={"m": "m"},
            value="x",
        )
        return when(on_claim < RUNG).then(table.lookup(m=on_claim)).otherwise(above)

    g.probability("active", "disabled", 0.1)
    g.probability("active", "dead", 0.02)
    g.probability("disabled", "dead", tree(rate, "rate", below=0.02, above=0.03))
    g.pays(
        1.0,
        while_in="disabled",
        timing="end_of_period",
        name="s",
        pattern=tree(pattern, "pattern", below=1.0, above=0.25),
    )
    return fold(af, g)


def stream_values(folded: Folded) -> dict[str, object]:
    return read(
        folded,
        cash=stream_expr(folded.spec, "cashflow", "s"),
        held=stream_expr(folded.spec, "held", "s", state="disabled"),
        start=stream_expr(folded.spec, "value0", "s"),
    )[1]


@pytest.mark.parametrize(
    ("unproved", "beside"),
    [
        pytest.param({"pattern": "column"}, {"rate": "table"}, id="a rate proved"),
        pytest.param({"rate": "column"}, {"pattern": "table"}, id="a pattern proved"),
    ],
)
def test_a_proved_tree_is_not_read_past_the_rung_for_its_neighbour(
    unproved: dict[str, str], beside: dict[str, str]
) -> None:
    """One tree asks for the check, and only that one is read past the rung.

    The other's table stops on the rung, so read there it would refuse a book
    every value of which is the one the run with no check gives.
    """
    checked = pool(**unproved, **beside)
    unchecked = pool(**dict.fromkeys(unproved, "written"), **beside)

    assert stream_values(checked) == stream_values(unchecked)


def test_a_tree_the_pool_is_not_proved_for_is_still_held_to_the_rung() -> None:
    """A rate on a column that moves past the rung, beside a pattern that is proved."""
    af = on_the_rung(later=RUNG + 1)
    g = StateGraph("nf", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=RUNG)
    on_claim = g.time_in("disabled")
    g.probability("active", "disabled", 0.1)
    g.probability("active", "dead", 0.02)
    g.probability(
        "disabled", "dead", when(on_claim < af.later).then(0.02).otherwise(0.03)
    )
    g.pays(1.0, while_in="disabled", timing="end_of_period", name="s")
    folded = fold(af, g)

    with pytest.raises(pl.exceptions.ComputeError, match="'disabled' pools every life"):
        stream_values(folded)


# --- patterns and rates that move with the period ------------------------------

# Four monthly periods, every rate and pattern a function of t, worked exactly in
# fractions, cell by cell, by a recursion that shares nothing with the fold or the
# referee. active -> disabled (t + 1)/100, active -> dead (t + 2)/200,
# disabled -> active (t + 1)/50, disabled -> dead (t + 3)/150. A premium of
# 1 + t/4 at the start while active, a benefit of 2 - t/10 at the end while
# disabled, 10 + t on every move into 'dead', and 1/(t + 1) on a recovery.
BY_PERIOD_CASH = {
    "premium": [
        1,
        Fraction(49, 40),
        Fraction(28383, 20000),
        Fraction(6303717, 4000000),
    ],
    "benefit": [
        0,
        Fraction(19, 1000),
        Fraction(651, 12500),
        Fraction(8356231, 90000000),
    ],
    "death": [
        Fraction(1, 10),
        Fraction(4939, 30000),
        Fraction(89489, 375000),
        Fraction(577931107, 1800000000),
    ],
    "recovery": [
        0,
        Fraction(1, 5000),
        Fraction(217, 375000),
        Fraction(491543, 450000000),
    ],
}
BY_PERIOD_START = {
    "premium": Fraction(20880317, 4000000),
    "benefit": Fraction(14753431, 90000000),
    "death": Fraction(1483818307, 1800000000),
    "recovery": Fraction(841943, 450000000),
}
# The same moves and move payments from a claim two months old, the rate out to
# 'dead' (d + 1)/100 + t/400 at d months on claim, and the benefit 1 + d/10 at
# the start of each month on claim.
SEEDED_CASH = {
    "benefit": [
        Fraction(6, 5),
        Fraction(247, 200),
        Fraction(48827, 40000),
        Fraction(18547331, 16000000),
    ],
    "death": [
        Fraction(3, 10),
        Fraction(17897, 40000),
        Fraction(1178193, 2000000),
        Fraction(2278759327, 3200000000),
    ],
    "recovery": [
        Fraction(1, 50),
        Fraction(19, 1000),
        Fraction(34881, 2000000),
        Fraction(6187817, 400000000),
    ],
}
SEEDED_START = {
    "benefit": Fraction(77038131, 16000000),
    "death": Fraction(6555628127, 3200000000),
    "recovery": Fraction(28764017, 400000000),
}


def by_the_period(*, months_on_claim: int | None = None) -> Folded:
    """Return the worked product over four periods; seeded where ``months_on_claim``."""
    af = ActuarialFrame(
        pl.DataFrame({"policy_id": [1], "d0": [months_on_claim or 0]})
    ).projection.set(n_periods=PERIODS, steps_per_year=12)
    af.tm = af.month * 1.0
    g = StateGraph("nf", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", (af.tm + 1) / 100)
    g.probability("active", "dead", (af.tm + 2) / 200)
    g.probability("disabled", "active", (af.tm + 1) / 50)
    g.pays(1.0, on=("*", "dead"), name="death", pattern=10 + af.tm)
    g.pays(1.0, on=("disabled", "active"), name="recovery", pattern=1 / (af.tm + 1))
    if months_on_claim is None:
        g.probability("disabled", "dead", (af.tm + 3) / 150)
        g.collects(
            1.0,
            while_in="active",
            timing="beginning_of_period",
            name="premium",
            pattern=1 + af.tm / 4,
        )
        g.pays(
            1.0,
            while_in="disabled",
            timing="end_of_period",
            name="benefit",
            pattern=2 - af.tm / 10,
        )
        return fold(af, g)
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    g.probability("disabled", "dead", (on_claim + 1) / 100 + af.tm / 400)
    g.pays(
        1.0,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
        pattern=1 + on_claim / 10,
    )
    return fold(af, g, given="disabled", time_in=af.d0)


@pytest.mark.parametrize(
    ("folded", "cash", "start"),
    [
        pytest.param(by_the_period, BY_PERIOD_CASH, BY_PERIOD_START, id="no clock"),
        pytest.param(
            lambda: by_the_period(months_on_claim=2),
            SEEDED_CASH,
            SEEDED_START,
            id="a claim open at valuation",
        ),
    ],
)
def test_a_pattern_is_read_at_the_period_it_is_paid_for(
    folded: Callable[[], Folded],
    cash: dict[str, list[Fraction | int]],
    start: dict[str, Fraction],
) -> None:
    """Each stream's cash and value at start, against exact fractions.

    A pattern read a period out moves both, and a flat one would not show it.
    """
    laid = folded()
    got = read(
        laid,
        **{name: stream_expr(laid.spec, "cashflow", name) for name in cash},
        **{
            f"{name} at start": stream_expr(laid.spec, "value0", name) for name in start
        },
    )[1]

    for name, hand in cash.items():
        assert gap(got[name], [*exact(hand), 0.0]) <= TOL, name
    for name, hand in start.items():
        assert gap([got[f"{name} at start"]], [float(hand)]) <= TOL, name


# --- a pattern's refusals, in a pattern's words --------------------------------


def _read_by(way: str, tree: Callable[[ActuarialFrame], object]) -> Folded:
    """Return a stream with a pattern ``tree`` on the frame, on one way of paying it."""
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1],
                "d0": [0],
                "history": [[1.0, 2.0, 3.0]],
                "issued": [datetime.date(2026, 1, 1)],
                "waiting": [datetime.timedelta(days=30)],
            }
        )
    ).projection.set(n_periods=PERIODS, steps_per_year=12)
    g = StateGraph("nf", states=["active", "disabled", "dead"])
    if way in {"on the clock", "on the lane"}:
        g.clock("disabled")
    moves_of(g)
    if way == "on a move":
        g.pays(1.0, on=("disabled", "dead"), name="s", pattern=tree(af))
    else:
        g.pays(
            1.0,
            while_in="disabled",
            timing="end_of_period",
            name="s",
            pattern=tree(af),
        )
    if way == "on the lane":
        return fold(af, g, given="disabled", time_in=af.d0)
    return fold(af, g)


WAYS = ("with no clock", "on the clock", "on the lane", "on a move")


@pytest.mark.parametrize("way", ["with no clock", "on the clock", "on a move"])
def test_a_list_only_a_pattern_reads_is_refused_in_the_pattern_s_words(
    way: str,
) -> None:
    """Its length, said of the stream that reads it, and no rate is named."""
    folded = _read_by(way, lambda af: af.history * 2.0)

    with pytest.raises(pl.exceptions.ShapeError) as refused:
        read(folded, cash=stream_expr(folded.spec, "cashflow", "s"))

    said = str(refused.value)
    assert "af.history holds 3 values" in said, said
    assert "The pattern of 's' reads a per-period column period by period" in said
    assert "the pattern of 's' reads it only as one value per policy" in said
    assert "write in the pattern the value the basis takes from it" in said
    assert "rate" not in said, said


@pytest.mark.parametrize("reader", ["rate", "pattern"])
def test_a_clocked_reader_of_a_list_is_told_to_build_the_column_first(
    reader: str,
) -> None:
    """A clocked grid refuses a reduction, so the advice is a column built first."""
    af = projected(policies([55], history=[[0.1, 0.2, 0.3]]))
    g = StateGraph("cc", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.1)
    if reader == "rate":
        g.probability("disabled", "dead", af.history * 0.1)
    else:
        g.probability("disabled", "dead", 0.1)
        g.pays(
            1.0,
            while_in="disabled",
            timing="end_of_period",
            name="s",
            pattern=af.history * 2.0,
        )

    if reader == "rate":
        af.out = g.occupancy(af, state="disabled")
    else:
        af.out = g.cashflow(af, "s")
    with pytest.raises(pl.exceptions.ShapeError) as refused:
        af.collect()

    said = str(refused.value)
    assert "af.history holds 3 values" in said, said
    assert (
        "built first as a column of the frame, af.<name> = af.history.list.mean() "
        "or af.history.list.get(0), say, and read that column in" in said
    ), said
    assert "the fold reads the list whole" not in said, said


def test_following_the_advice_for_a_clocked_reader_values_the_product() -> None:
    """The mean of [0.1, 0.2, 0.3] is 0.2, read at 2% a month on the clock."""
    af = projected(policies([55], history=[[0.1, 0.2, 0.3]]))
    af.basis = af.history.list.mean()
    g = StateGraph("cc", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.1)
    g.probability("disabled", "dead", af.basis * 0.1)
    af.lives = g.occupancy(af, state="disabled")
    lives = af.collect()["lives"].to_list()[0][:3]
    assert lives == pytest.approx([0.0, 0.1, 0.9 * 0.1 + 0.1 * (1.0 - 0.02)])


def test_a_list_a_rate_reads_too_keeps_the_rate_s_words() -> None:
    af = projected(policies([55], history=[[0.001, 0.002, 0.003]]))
    g = StateGraph("nf", states=["active", "dead"])
    g.probability("active", "dead", af.history * 1.0)
    g.pays(1.0, on=("active", "dead"), name="s", pattern=af.history * 2.0)
    folded = fold(af, g)

    with pytest.raises(pl.exceptions.ShapeError) as refused:
        read(folded, cash=stream_expr(folded.spec, "cashflow", "s"))

    said = str(refused.value)
    assert "A rate reads a per-period column period by period" in said, said
    assert "write in the rate the value the basis takes from it" in said, said
    assert "the pattern" not in said, said


@pytest.mark.parametrize(
    ("kind", "column"),
    [("A date", "issued"), ("A length of time", "waiting")],
    ids=["a date", "a duration"],
)
@pytest.mark.parametrize("way", WAYS)
def test_a_pattern_that_is_a_moment_is_given_a_pattern_s_move(
    way: str, kind: str, column: str
) -> None:
    """The move a rate has, in the word the model reads the value by."""
    with pytest.raises(TypeError) as refused:
        _read_by(way, lambda af: getattr(af, column))

    said = str(refused.value)
    assert said.startswith("the pattern of 's': the value it reads -- "), said
    assert f"{kind} is not a pattern, and no count of one is." in said, said
    assert "If the pattern depends on it, build" in said, said
    assert "the count finds the pattern in the basis" in said, said
    assert "rate" not in said, said
