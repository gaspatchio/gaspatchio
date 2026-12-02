# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A product's payments valued on a frame: its cash, reserve held and value at start.

A model writes ``af.dlr = g.held_reserve(af, state="disabled", discount=0.04)``.
Each stream the product pays or collects is read off the valuation's fold at an
amount of 1, and the line multiplies each read by the stream's amount, the
collected streams subtracted from the paid ones, so the reserve's formula is
the recombination a reviewer reads. These tests hold the values to hand figures
-- dyadic rates, undiscounted, exact in binary -- and to the per-cell referee
(``tests/multistate/referee.py``) where a discount makes them irrational; the
line to the recombination as written, in the payload's order; each refusal to
the stream, the state, the argument or the amount the model wrote; and every
door a book runs through -- ``collect()``, the two batch runners, a read before
``with_scenarios`` and ``gspio audit export`` -- to an answer, a policy with
nothing left to value included. The JAX engine's refusal by name is held in
``engines/jax/tests/test_state_graph_refused.py``, where that engine is
installed.
"""

from __future__ import annotations

import ast
import datetime
import json
import math
import struct
import textwrap
from typing import TYPE_CHECKING, Literal

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio._semantic.ir import BinOp, Call, Col, Lit
from gaspatchio.cli import app
from gaspatchio.curves import Curve
from gaspatchio.errors import ValidationError
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.lowering import artefacts, state_graph_fold
from gaspatchio.frame.lowering.rules.state_graph import _lower_held
from gaspatchio.multistate import StateGraph
from gaspatchio.scenarios import (
    PeriodSum,
    Sum,
    run_aggregated,
    run_to_parquet,
    with_scenarios,
)
from tests.multistate.referee import (
    BOP,
    EOP,
    RefModel,
    RefResult,
    Sojourn,
    Transition,
    solve,
)
from tests.multistate.test_fold_plan import TOL, gap

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from typing import Any

    from gaspatchio.column import ExpressionProxy

START = datetime.date(2025, 1, 31)
PERIODS = 3
STATES = ("active", "disabled", "dead")
MOVES = (("active", "disabled"), ("active", "dead"), ("disabled", "dead"))
# Dyadic rates and round amounts, so every undiscounted hand figure below is
# exact in binary and the line's answer is held to it bit for bit.
BOOK = pl.DataFrame(
    {
        "policy_id": [1, 2, 3],
        "inception": [0.125, 0.0625, 0.25],
        "death": [0.0625, 0.03125, 0.125],
        "benefit": [100.0, 200.0, 50.0],
        "sum_assured": [1000.0, 2000.0, 500.0],
        "premium": [10.0, 20.0, 5.0],
        "val_rate": [0.03, 0.04, 0.05],
    }
)
# A rising curve, 3% at a year to 4.2% at thirty.
RFR = Curve.from_zero_rates(
    tenors=[1.0, 5.0, 10.0, 30.0], rates=[0.03, 0.035, 0.04, 0.042]
)
# The frame each door's docstring example runs on.
DOCSTRING_BOOK = {
    "policy_id": [1],
    "inception": [0.125],
    "death": [0.0625],
    "benefit": [100.0],
    "premium": [10.0],
}
MODEL_SRC = """
import datetime

from gaspatchio import ActuarialFrame
from gaspatchio.multistate import StateGraph


def main(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(af.benefit, while_in="disabled", timing="end_of_period", name="benefit")
    g.collects(
        af.premium, while_in="active", timing="beginning_of_period", name="premium"
    )
    af.dlr = g.held_reserve(af, state="disabled", discount=0.04)
    return af
"""


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def _projected(book: pl.DataFrame = BOOK) -> ActuarialFrame:
    return ActuarialFrame(book).projection.set(
        start_date=START, n_periods=PERIODS, frequency="monthly"
    )


def _ip(af: ActuarialFrame) -> StateGraph:
    """Return income protection paying on claim and on death, for a premium.

    A benefit at the end of each month on claim, a lump sum at the end of the
    month a life dies in, from either state, and a premium at the start of
    each month active.
    """
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(af.benefit, while_in="disabled", timing="end_of_period", name="benefit")
    g.pays(af.sum_assured, on=("*", "dead"), name="death")
    g.collects(
        af.premium, while_in="active", timing="beginning_of_period", name="premium"
    )
    return g


def _solved(row: dict[str, float], *, rate: float = 0.0) -> RefResult:
    """Return ``_ip`` for one policy, the per-cell referee's fold at ``rate`` a year."""
    rates = {
        ("active", "disabled"): row["inception"],
        ("active", "dead"): row["death"],
        ("disabled", "dead"): 0.25,
    }
    v = (1.0 + rate) ** (-1.0 / 12.0)
    model = RefModel(
        states=STATES,
        clocks={},
        edges=MOVES,
        prob=lambda edge, _t, _d, _e: rates[edge],
        horizon=PERIODS,
        v=lambda _t: v,
        sojourns=(
            Sojourn("benefit", "disabled", EOP, lambda _t, _d, _e: 1.0),
            Sojourn("premium", "active", BOP, lambda _t, _d, _e: 1.0),
        ),
        transitions=(
            Transition("death", ("active", "dead"), lambda _t: 1.0),
            Transition("death", ("disabled", "dead"), lambda _t: 1.0),
        ),
    )
    return solve(model, "active")


def _held_line(row: dict[str, float], solved: RefResult, state: str) -> list[float]:
    """Return the held reserve's line by hand: benefit and lump sum less premium."""
    return [
        row["benefit"] * b + row["sum_assured"] * x - row["premium"] * p
        for b, x, p in zip(
            solved.held[(state, "benefit")],
            solved.held[(state, "death")],
            solved.held[(state, "premium")],
            strict=True,
        )
    ]


def _reserve_by_hand(row: dict[str, float], solved: RefResult) -> float:
    """Return the value at the start by hand: benefit and lump sum, less the premium."""
    return (
        row["benefit"] * solved.value0["benefit"]
        + row["sum_assured"] * solved.value0["death"]
        - row["premium"] * solved.value0["premium"]
    )


def _column(af: ActuarialFrame, name: str) -> list[object]:
    return af.collect().sort("policy_id")[name].to_list()


def _no_negative_zero(values: object) -> bool:
    """Return whether no value in ``values``, at any depth, is -0.0."""
    if isinstance(values, list):
        return all(_no_negative_zero(value) for value in values)
    return not (values == 0.0 and math.copysign(1.0, float(values)) < 0)


# --- what each door's docstring states ---------------------------------------


def _docstring_example(door: Callable[..., object]) -> tuple[str, str, object]:
    """Return the first ``::`` block of ``door``'s docstring, its column and its answer.

    The block as code to run, the column it assigns, and the answer its
    closing comment states for that column, so the docstring is held to what
    it prints.
    """
    doc = door.__doc__
    assert doc is not None
    lines = doc.splitlines()
    opens = next(i for i, line in enumerate(lines) if line.rstrip().endswith("::"))
    indent = len(lines[opens]) - len(lines[opens].lstrip())
    block: list[str] = []
    for line in lines[opens + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        block.append(line)
    code = textwrap.dedent("\n".join(block)).strip()
    stated = code.splitlines()[-1]
    assert stated.startswith("# ")
    column, _, answer = stated.removeprefix("# ").partition(": ")
    return code, column, ast.literal_eval(answer)


def _as_printed(got: object, stated: object) -> bool:
    """Return whether ``got`` rounds to ``stated``, the digits a docstring prints."""
    if isinstance(stated, list):
        return (
            isinstance(got, list)
            and len(got) == len(stated)
            and all(_as_printed(x, y) for x, y in zip(got, stated, strict=True))
        )
    return isinstance(got, float) and abs(got - float(stated)) <= 5e-7


@pytest.mark.parametrize(
    "door",
    [StateGraph.cashflow, StateGraph.held_reserve, StateGraph.reserve],
    ids=["cashflow", "held_reserve", "reserve"],
)
def test_each_door_s_docstring_example_answers_what_it_states(
    door: Callable[..., object],
) -> None:
    code, column, stated = _docstring_example(door)
    scope: dict[str, object] = {
        "af": ActuarialFrame(DOCSTRING_BOOK),
        "datetime": datetime,
        "StateGraph": StateGraph,
    }

    exec(code, scope)  # noqa: S102 -- the docstring's own example, run as written

    valued = scope["af"]
    assert isinstance(valued, ActuarialFrame)
    (got,) = valued.collect()[column].to_list()
    assert _as_printed(got, stated), (got, stated)


# --- the cash: each stream at the period it is for ----------------------------


def test_each_stream_s_cash_sits_at_the_period_it_is_for_whatever_its_timing() -> None:
    """A premium at the start, a benefit at the end, a lump sum on a move.

    Each is the cash for period t at position t: the benefit for month 1 is
    paid at its end on the 0.125 lives that fell ill in month 0, and sits at
    position 1. The premium is collected, so it is negative; the last
    position, the projection's end, is 0.0 for every stream.
    """
    af = _projected()
    g = _ip(af)
    af.premium_cash = g.cashflow(af, "premium")
    af.benefit_cash = g.cashflow(af, "benefit")
    af.death_cash = g.cashflow(af, "death")

    assert _column(af, "premium_cash")[0] == [-10.0, -8.125, -6.6015625, 0.0]
    assert _column(af, "benefit_cash")[0] == [0.0, 12.5, 19.53125, 0.0]
    assert _column(af, "death_cash")[0] == [62.5, 82.03125, 90.087890625, 0.0]
    for row, premium, benefit, death in zip(
        BOOK.sort("policy_id").to_dicts(),
        _column(af, "premium_cash"),
        _column(af, "benefit_cash"),
        _column(af, "death_cash"),
        strict=True,
    ):
        cash = _solved(row).cashflow
        assert gap(premium, [-row["premium"] * c for c in cash["premium"]]) <= TOL
        assert gap(benefit, [row["benefit"] * c for c in cash["benefit"]]) <= TOL
        assert gap(death, [row["sum_assured"] * c for c in cash["death"]]) <= TOL


# --- the recombination: paid less collected, in the payload's order -----------


def test_a_held_reserve_is_paid_less_collected_over_every_stream() -> None:
    """Benefit and lump sum less premium, undiscounted, against hand figures.

    Policy 1 by hand: on claim the benefit holds [0, 0.21875, 0.1953125, 0]
    and the lump sum [0, 0.0546875, 0.048828125, 0] per unit; active, the
    benefit [0.3203125, 0.1015625, 0, 0], the lump sum
    [0.234619140625, 0.117431640625, 0.041259765625, 0] and the premium
    [2.47265625, 1.47265625, 0.66015625, 0].
    """
    af = _projected()
    g = _ip(af)
    af.dlr = g.held_reserve(af, state="disabled", discount=0.0)
    af.alr = g.held_reserve(af, state="active", discount=0.0)

    assert _column(af, "dlr")[0] == [0.0, 76.5625, 68.359375, 0.0]
    assert _column(af, "alr")[0] == [241.923828125, 112.861328125, 34.658203125, 0.0]
    for row, dlr, alr in zip(
        BOOK.sort("policy_id").to_dicts(),
        _column(af, "dlr"),
        _column(af, "alr"),
        strict=True,
    ):
        solved = _solved(row)
        assert gap(dlr, _held_line(row, solved, "disabled")) <= TOL
        assert gap(alr, _held_line(row, solved, "active")) <= TOL


def test_the_value_at_the_start_is_paid_less_collected_per_life() -> None:
    """32.03125 + 234.619140625 - 24.7265625 for policy 1, undiscounted."""
    af = _projected()
    af.value_at_start = _ip(af).reserve(af, given="active", discount=0.0)

    assert _column(af, "value_at_start")[0] == 241.923828125
    for row, got in zip(
        BOOK.sort("policy_id").to_dicts(), _column(af, "value_at_start"), strict=True
    ):
        assert gap([got], [_reserve_by_hand(row, _solved(row))]) <= TOL


def test_a_discounted_reserve_is_the_referee_s() -> None:
    """At 4% a year, each period discounted at 1.04 ** (-1/12)."""
    af = _projected()
    g = _ip(af)
    af.dlr = g.held_reserve(af, state="disabled", discount=0.04)
    af.value_at_start = g.reserve(af, given="active", discount=0.04)

    for row, dlr, value in zip(
        BOOK.sort("policy_id").to_dicts(),
        _column(af, "dlr"),
        _column(af, "value_at_start"),
        strict=True,
    ):
        solved = _solved(row, rate=0.04)
        assert gap(dlr, _held_line(row, solved, "disabled")) <= TOL, row["policy_id"]
        assert gap([value], [_reserve_by_hand(row, solved)]) <= TOL, row["policy_id"]


def test_a_rate_per_policy_discounts_each_policy_at_its_own() -> None:
    """A statutory valuation rate, one per policy: 3%, 4% and 5%."""
    af = _projected()
    af.dlr = _ip(af).held_reserve(af, state="disabled", discount=af.val_rate)

    for row, dlr in zip(
        BOOK.sort("policy_id").to_dicts(), _column(af, "dlr"), strict=True
    ):
        solved = _solved(row, rate=row["val_rate"])
        assert gap(dlr, _held_line(row, solved, "disabled")) <= TOL, row["policy_id"]


def test_payments_chooses_the_streams_a_line_values() -> None:
    af = _projected()
    g = _ip(af)
    af.benefit_only = g.held_reserve(
        af, state="disabled", discount=0.0, payments=["benefit"]
    )
    af.premium_only = g.held_reserve(
        af, state="active", discount=0.0, payments=["premium"]
    )

    assert _column(af, "benefit_only")[0] == [0.0, 21.875, 19.53125, 0.0]
    assert _column(af, "premium_only")[0] == [-24.7265625, -14.7265625, -6.6015625, 0.0]


def test_a_stream_valued_at_nothing_writes_no_negative_zero() -> None:
    """A collected stream is subtracted, never multiplied by minus one.

    The premium holds nothing on claim, and nothing at the projection's end;
    a life starting dead holds nothing at all. Each of those zeros is 0.0.
    """
    af = _projected()
    g = _ip(af)
    af.premium_on_claim = g.held_reserve(
        af, state="disabled", discount=0.04, payments=["premium"]
    )
    af.premium_cash = g.cashflow(af, "premium")
    af.from_death = g.reserve(af, given="dead", discount=0.04, payments=["premium"])

    assert _column(af, "premium_on_claim") == [[0.0] * (PERIODS + 1)] * 3
    for name in ("premium_on_claim", "premium_cash", "from_death"):
        assert _no_negative_zero(_column(af, name)), name
    assert _column(af, "from_death") == [0.0, 0.0, 0.0]


def test_the_line_is_the_recombination_in_the_payload_s_order() -> None:
    """Each amount times its stream's read, paid streams summed, the premium subtracted.

    In the order the payload writes the streams, by name, whatever order they
    were declared in: the same tree from two declarations.
    """
    af = _projected()
    line = _ip(af).held_reserve(af, state="disabled", discount=0.04)
    again = StateGraph("ip", states=list(STATES))
    again.collects(
        af.premium, while_in="active", timing="beginning_of_period", name="premium"
    )
    again.pays(af.sum_assured, on=("*", "dead"), name="death")
    again.pays(af.benefit, while_in="disabled", timing="end_of_period", name="benefit")
    again.probability("disabled", "dead", 0.25)
    again.probability("active", "dead", af.death)
    again.probability("active", "disabled", af.inception)

    node = line._node  # noqa: SLF001 -- the line's tree
    assert node == again.held_reserve(af, state="disabled", discount=0.04)._node  # noqa: SLF001
    assert isinstance(node, BinOp)
    assert node.op == "sub"
    assert isinstance(node.left, BinOp)
    assert node.left.op == "add"
    terms = [node.left.left, node.left.right, node.right]
    assert all(isinstance(term, BinOp) and term.op == "mul" for term in terms)
    assert [term.left for term in terms] == [
        Col("benefit"),
        Col("sum_assured"),
        Col("premium"),
    ]
    calls = [term.right for term in terms]
    assert all(
        isinstance(call, Call) and call.name == "state_graph.held" for call in calls
    )
    assert [dict(call.attrs)["payment"] for call in calls] == [
        "benefit",
        "death",
        "premium",
    ]
    assert [key for key, _ in calls[0].attrs] == [
        "fingerprint",
        "schedule",
        "bases",
        "given",
        "state",
        "payment",
    ]
    assert calls[0].args == (Lit(0.04),)


def test_the_record_holds_the_reserve_as_one_line_reading_the_product() -> None:
    af = _projected()
    g = _ip(af)
    af.dlr = g.held_reserve(af, state="disabled", discount=0.04)
    af.benefit_cash = g.cashflow(af, "benefit")
    document = json.loads(GraphExporter(af).export(profile="executable"))

    (parent,) = [n for n in document["nodes"] if n["kind"] == "state_graph"]
    (dlr,) = [n for n in document["nodes"] if n["column"] == "dlr"]
    assert parent["id"] in dlr["reads"]
    assert dlr["tier"] == "core"
    assert dlr["extracts"] == [
        {
            "compilation": parent["id"],
            "quantity": "held",
            "state": "disabled",
            "payment": name,
        }
        for name in ("benefit", "death", "premium")
    ]
    (cash,) = [n for n in document["nodes"] if n["column"] == "benefit_cash"]
    assert cash["extracts"] == {
        "compilation": parent["id"],
        "quantity": "cashflow",
        "payment": "benefit",
    }
    assert validate_artifact(json.dumps(document), deep=True).ok


# --- what a line valuing a product refuses ------------------------------------


def test_a_payment_the_product_does_not_declare_is_refused_with_the_near_one() -> None:
    af = _projected()
    g = _ip(af)

    with pytest.raises(ValidationError, match=r"did you mean 'benefit'") as refused:
        g.cashflow(af, "benfit")
    message = str(refused.value)
    assert message.startswith("payment= names 'benfit', which is no payment stream")
    assert "'benefit', 'death', 'premium'" in message
    assert refused.value.context.parameter_name == "payment"

    with pytest.raises(ValidationError, match=r"did you mean 'premium'") as refused:
        g.held_reserve(af, state="active", discount=0.04, payments=["premum"])
    assert str(refused.value).startswith("payments= names 'premum'")
    assert "__" not in str(refused.value)


@pytest.mark.parametrize("door", ["cashflow", "held_reserve", "reserve"])
def test_a_product_with_no_payment_is_refused_by_each_door(door: str) -> None:
    af = _projected()
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    lines: dict[str, Callable[[], object]] = {
        "cashflow": lambda: g.cashflow(af, "benefit"),
        "held_reserve": lambda: g.held_reserve(af, state="disabled", discount=0.04),
        "reserve": lambda: g.reserve(af, given="active", discount=0.04),
    }

    with pytest.raises(ValidationError) as refused:
        lines[door]()

    message = str(refused.value)
    assert message.startswith(
        f"StateGraph 'ip' declares no payment, so g.{door}(...) has nothing to value."
    ), message
    assert "g.occupancy(af, state=...) values the lives alone" in message


@pytest.mark.parametrize(
    ("payments", "said"),
    [
        ("benefit", r"on its own\. Pass payments=\['benefit'\]"),
        ([], r"payments=\[\] names no stream"),
        (["benefit", "benefit"], r"names 'benefit' twice"),
        ([3], r"as text; got an int"),
        (3, r"such as payments=\['benefit'\]; got an int"),
    ],
)
def test_payments_written_as_anything_but_a_list_of_names_is_refused(
    payments: object, said: str
) -> None:
    af = _projected()

    with pytest.raises(ValidationError, match=said) as refused:
        _ip(af).held_reserve(af, state="disabled", discount=0.04, payments=payments)

    assert refused.value.context.parameter_name == "payments"


@pytest.mark.parametrize("door", ["cashflow", "held_reserve", "reserve"])
def test_an_amount_holding_a_value_per_period_is_refused_by_each_door(
    door: str,
) -> None:
    """A per-period amount times a value gathering every later period is no reserve."""
    af = _projected()
    af.rising_benefit = af.benefit * (1.0 + af.month * 0.01)
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(
        af.rising_benefit, while_in="disabled", timing="end_of_period", name="benefit"
    )
    lines: dict[str, Callable[[], object]] = {
        "cashflow": lambda: g.cashflow(af, "benefit"),
        "held_reserve": lambda: g.held_reserve(af, state="disabled", discount=0.04),
        "reserve": lambda: g.reserve(af, given="active", discount=0.04),
    }

    with pytest.raises(ValidationError) as refused:
        lines[door]()

    message = str(refused.value)
    assert message.startswith(
        "the amount of g.pays(..., name='benefit') holds a value per period"
    ), message
    assert "into the stream's pattern=" in message
    assert refused.value.context.parameter_name == "amount"


@pytest.mark.parametrize(
    ("dtype", "said"),
    [
        (pl.Array(pl.Float64, 2), "holds several values"),
        (pl.Struct({"a": pl.Float64, "b": pl.Float64}), "holds several values"),
    ],
    ids=["array", "struct"],
)
def test_an_amount_holding_several_values_is_refused_in_the_model_s_words(
    dtype: pl.DataType, said: str
) -> None:
    """Not a raw cast's error, printing the hidden column it was bound for."""
    held: list[object] = (
        [[1.0, 2.0]] * 3 if isinstance(dtype, pl.Array) else [{"a": 1.0, "b": 2.0}] * 3
    )
    af = _projected(BOOK.with_columns(pl.Series("tiers", held, dtype=dtype)))
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "dead", af.death)
    g.pays(af.tiers, on=("active", "dead"), name="death")

    with pytest.raises(ValidationError) as refused:
        g.cashflow(af, "death")

    message = str(refused.value)
    assert message.startswith(f"the amount of g.pays(..., name='death') {said}"), (
        message
    )
    assert "__" not in message, message
    assert refused.value.context.parameter_name == "amount"


def test_a_raw_polars_amount_is_refused_where_it_is_valued() -> None:
    af = _projected()
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(
        pl.col("benefit") * 2.0,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
    )

    with pytest.raises(ValidationError) as refused:
        g.held_reserve(af, state="disabled", discount=0.04)

    message = str(refused.value)
    assert message.startswith(
        "the amount of g.pays(..., name='benefit') is a raw polars expression"
    ), message
    assert "af.<name> = <the expression>" in message
    assert "__" not in message


def test_an_amount_reading_a_column_the_frame_lacks_is_refused() -> None:
    af = _projected()
    g = _ip(af)
    other = _projected(BOOK.drop("sum_assured"))

    with pytest.raises(ValidationError) as refused:
        g.reserve(other, given="active", discount=0.04)

    assert str(refused.value).startswith(
        "the amount of g.pays(..., name='death') reads af.sum_assured, which this "
        "frame does not have."
    )


@pytest.mark.parametrize("door", ["held_reserve", "reserve"])
def test_a_reserve_with_no_discount_is_refused_naming_the_forms(door: str) -> None:
    af = _projected()
    g = _ip(af)
    lines: dict[str, Callable[[], object]] = {
        "held_reserve": lambda: g.held_reserve(af, state="disabled", discount=None),
        "reserve": lambda: g.reserve(af, given="active", discount=None),
    }

    with pytest.raises(ValidationError) as refused:
        lines[door]()

    message = str(refused.value)
    assert "and discount= is None" in message
    assert "discount=0.04" in message
    assert "or a Curve, taken whole" in message
    assert "discount=0.0 values the payments undiscounted" in message
    assert refused.value.context.parameter_name == "discount"


def test_a_value_at_the_start_with_no_state_to_start_in_is_refused() -> None:
    """Valued from the first state it would be a number for another life."""
    af = _projected()

    with pytest.raises(ValidationError) as refused:
        _ip(af).reserve(af, given=None, discount=0.04)  # type: ignore[arg-type]

    message = str(refused.value)
    assert message.startswith("given=None names no state of StateGraph 'ip'"), message
    assert "'active', 'disabled', 'dead'" in message
    assert refused.value.context.parameter_name == "given"


def test_a_held_reserve_in_a_state_the_product_lacks_is_refused() -> None:
    af = _projected()

    with pytest.raises(ValidationError, match=r"did you mean state='disabled'"):
        _ip(af).held_reserve(af, state="disabld", discount=0.04)


def test_a_record_naming_a_stream_the_product_lacks_is_refused_by_the_rule() -> None:
    """A call edited by hand reaches the lowering; it names the product's streams."""
    af = _projected()
    line = _ip(af).held_reserve(
        af, state="disabled", discount=0.04, payments=["benefit"]
    )
    product = line._node  # noqa: SLF001
    assert isinstance(product, BinOp)
    written = product.right
    assert isinstance(written, Call)
    edited = Call(
        written.name,
        written.args,
        tuple((k, "pension" if k == "payment" else v) for k, v in written.attrs),
    )

    with pytest.raises(ValueError, match=r"payment='pension'") as refused:
        _lower_held(edited, None)

    message = str(refused.value)
    assert "StateGraph 'ip'" in message
    assert "'benefit', 'death', 'premium'" in message
    assert "g.held_reserve" in message
    assert "__" not in message


def test_a_held_record_with_no_discount_operand_is_refused_by_the_rule() -> None:
    af = _projected()
    line = _ip(af).held_reserve(
        af, state="disabled", discount=0.04, payments=["benefit"]
    )
    product = line._node  # noqa: SLF001
    assert isinstance(product, BinOp)
    written = product.right
    assert isinstance(written, Call)

    with pytest.raises(ValueError, match=r"carries no operand") as refused:
        _lower_held(Call(written.name, (), written.attrs), None)

    assert "the discount last, after the seeds" in str(refused.value)


# --- one model, one fold per valuation, every door a book runs through --------


def test_occupancy_cash_and_a_reserve_at_one_discount_lay_one_fold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The discounted fold, laid first, answers the lives and the cash too.

    A held reserve and a value at the start at 4% from lives starting active
    are one valuation; the lives in a state and a stream's cash read no
    discount, so they read the same fold. A second discount is a second fold.
    """
    laid: list[str] = []
    original = state_graph_fold.materialise

    def counting(*args: object, **kwargs: object) -> object:
        laid.append(str(getattr(kwargs["spec"], "column", "")))
        return original(*args, **kwargs)

    monkeypatch.setattr(state_graph_fold, "materialise", counting)
    af = _projected()
    g = _ip(af)
    af.dlr = g.held_reserve(af, state="disabled", discount=0.04)
    af.value_at_start = g.reserve(af, given="active", discount=0.04)
    af.on_claim = g.occupancy(af, state="disabled")
    af.benefit_cash = g.cashflow(af, "benefit")
    assert len(laid) == 1, laid

    af.dlr_at_5 = g.held_reserve(af, state="disabled", discount=0.05)
    assert len(laid) == 2, laid

    assert _column(af, "on_claim")[0] == [0.0, 0.125, 0.1953125, 0.22900390625]
    assert _column(af, "benefit_cash")[0] == [0.0, 12.5, 19.53125, 0.0]
    row = BOOK.sort("policy_id").to_dicts()[0]
    at_5 = _held_line(row, _solved(row, rate=0.05), "disabled")
    assert gap(_column(af, "dlr_at_5")[0], at_5) <= TOL


def test_the_lives_read_first_cost_one_more_fold_and_one_line_reading_both_lays_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The sharing runs one way, through the lines a model writes.

    Lives read before the reserve lay their own fold and the reserve a second;
    one line reading the lives and a reserve lays the reserve's fold first and
    reads the lives off it. The lives are the same bits either way: they fold
    forward and read no discount.
    """
    laid: list[str] = []
    original = state_graph_fold.materialise

    def counting(*args: object, **kwargs: object) -> object:
        laid.append(str(getattr(kwargs["spec"], "column", "")))
        return original(*args, **kwargs)

    monkeypatch.setattr(state_graph_fold, "materialise", counting)
    first = _projected()
    g = _ip(first)
    first.on_claim = g.occupancy(first, state="disabled")
    first.dlr = g.held_reserve(first, state="disabled", discount=0.04)
    assert len(laid) == 2, laid

    laid.clear()
    both = _projected()
    h = _ip(both)
    both.on_claim_and_dlr = h.occupancy(both, state="disabled") + h.held_reserve(
        both, state="disabled", discount=0.04
    )
    assert len(laid) == 1, laid

    assert _column(first, "on_claim")[0] == [0.0, 0.125, 0.1953125, 0.22900390625]
    for lives, dlr, line in zip(
        _column(first, "on_claim"),
        _column(first, "dlr"),
        _column(both, "on_claim_and_dlr"),
        strict=True,
    ):
        assert line == [a + b for a, b in zip(lives, dlr, strict=True)]


def _model(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(start_date=START, n_periods=PERIODS, frequency="monthly")
    g = _ip(af)
    af.dlr = g.held_reserve(af, state="disabled", discount=0.04)
    af.value_at_start = g.reserve(af, given="active", discount=0.04)
    return af


def test_the_batch_runners_answer_the_whole_book_s_reserve(tmp_path: Path) -> None:
    """One policy a batch, so each fold sees one row: the answer is the book's."""
    whole = _model(ActuarialFrame(BOOK)).collect().sort("policy_id")

    spilled = run_to_parquet(_model, BOOK, tmp_path / "spill", batch_size=1)
    assert spilled.n_batches == 3
    written = pl.read_parquet(tmp_path / "spill" / "*.parquet").sort("policy_id")
    assert written["dlr"].to_list() == whole["dlr"].to_list()
    assert written["value_at_start"].to_list() == whole["value_at_start"].to_list()
    assert not [c for c in written.columns if c.startswith("__")]

    folded = run_aggregated(
        _model,
        BOOK,
        aggregations=(
            PeriodSum("dlr").alias("dlr"),
            Sum("value_at_start").alias("value_at_start"),
        ),
        batch_size=1,
    )
    totals = [
        sum(line[t] for line in whole["dlr"].to_list()) for t in range(PERIODS + 1)
    ]
    assert gap(folded.aggregations["dlr"].tolist(), totals) <= TOL
    assert gap([folded.value_at_start], [sum(whole["value_at_start"].to_list())]) <= TOL


def test_a_reserve_read_before_the_scenarios_answers_in_every_scenario() -> None:
    """Read on the projected frame, then widened: each scenario reads its policy's."""
    af = _model(ActuarialFrame(BOOK))
    whole = af.collect().sort("policy_id")

    widened = with_scenarios(af, ["BASE", "UP"])
    out = widened.collect()

    assert out.height == 2 * BOOK.height
    assert not [c for c in out.columns if c.startswith("__")]
    for row in whole.to_dicts():
        mine = out.filter(pl.col("policy_id") == row["policy_id"])
        assert mine["dlr"].to_list() == [row["dlr"]] * 2
        assert mine["value_at_start"].to_list() == [row["value_at_start"]] * 2


def test_calc_graph_writes_the_product_and_the_reserve_line(tmp_path: Path) -> None:
    model_path = tmp_path / "model.py"
    model_path.write_text(MODEL_SRC)
    points_path = tmp_path / "model_points.parquet"
    BOOK.write_parquet(points_path)
    out = tmp_path / "graph.json"

    result = CliRunner().invoke(
        app, ["audit", "export", str(model_path), str(points_path), "-o", str(out)]
    )

    assert result.exit_code == 0, result.output
    nodes = json.loads(out.read_text())["nodes"]
    assert [node["kind"] for node in nodes].count("state_graph") == 1
    (dlr,) = [node for node in nodes if node["column"] == "dlr"]
    assert [e["payment"] for e in dlr["extracts"]] == ["benefit", "premium"]


# --- a policy with nothing left to value --------------------------------------


def test_a_policy_with_no_period_has_nothing_to_value() -> None:
    """A term of 3 months, of none, and missing: a run, one boundary, no boundary.

    The second policy runs no period, so its cash and held lines are one
    boundary of 0.0 and its value at the start 0.0; the third has no
    boundary at all, so its lines are empty, and its value at the start is
    still 0.0, the value of no payment.
    """
    book = BOOK.with_columns(term_months=pl.Series([3, 0, None], dtype=pl.Int64))
    af = ActuarialFrame(book).projection.set(
        valuation_date=datetime.date(2025, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = _ip(af)
    af.dlr = g.held_reserve(af, state="disabled", discount=0.0)
    af.death_cash = g.cashflow(af, "death")
    af.value_at_start = g.reserve(af, given="active", discount=0.0)

    assert _column(af, "dlr") == [[0.0, 76.5625, 68.359375, 0.0], [0.0], []]
    assert _column(af, "death_cash") == [[62.5, 82.03125, 90.087890625, 0.0], [0.0], []]
    assert _column(af, "value_at_start") == [241.923828125, 0.0, 0.0]
    for name in ("dlr", "death_cash", "value_at_start"):
        assert _no_negative_zero(_column(af, name)), name


def test_a_book_of_no_policies_answers_no_rows() -> None:
    af = _model(ActuarialFrame(BOOK.clear()))

    out = af.collect()

    assert out.height == 0
    assert out.schema["dlr"] == pl.List(pl.Float64)
    assert out.schema["value_at_start"] == pl.Float64


def test_a_claim_past_its_benefit_period_holds_nothing_and_never_nan() -> None:
    """Claims open at valuation, a month and three months on claim, paid for two.

    The first claim's benefit is paid once more, at the end of month 0; the
    second claim is past its benefit period, so it holds 0.0 throughout while
    its lives on claim still run off at 25% a month.
    """
    book = pl.DataFrame(
        {
            "policy_id": [1, 2],
            "inception": [0.125, 0.125],
            "death": [0.0625, 0.0625],
            "benefit": [100.0, 100.0],
            "months_on_claim": [1, 3],
            "benefit_months": [2, 2],
        }
    )
    af = _projected(book)
    g = StateGraph("ip", states=list(STATES))
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=when(on_claim < af.benefit_months).then(1.0).otherwise(0.0),
    )
    claims = {"given": "disabled", "time_in": af.months_on_claim}
    af.on_claim = g.occupancy(af, state="disabled", **claims)
    af.dlr = g.held_reserve(af, state="disabled", discount=0.0, **claims)
    af.benefit_cash = g.cashflow(af, "benefit", **claims)
    af.value_at_start = g.reserve(af, discount=0.0, **claims)

    assert _column(af, "on_claim") == [[1.0, 0.75, 0.5625, 0.421875]] * 2
    assert _column(af, "dlr") == [[100.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]]
    assert _column(af, "benefit_cash") == [[100.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]]
    assert _column(af, "value_at_start") == [100.0, 0.0]
    for name in ("dlr", "benefit_cash", "value_at_start"):
        assert _no_negative_zero(_column(af, name)), name


# --- the published vectors ----------------------------------------------------


def test_the_published_cases_are_what_the_generator_derives() -> None:
    """A vector left behind by a change of the producer or the referee fails here.

    The generator runs at the kit's generation and nowhere else, so nothing
    else holds a published figure to the line that wrote it.
    """
    # Imported here because importing it puts the kit's reader on the path.
    from tests.multistate import make_reserve_vectors

    derived = make_reserve_vectors.reserve_cases()
    bundle = json.loads(make_reserve_vectors.BUNDLE.read_text("utf-8"))
    published = {case["id"]: case for case in bundle["cases"]}

    for case in derived:
        written = json.loads(json.dumps(case, allow_nan=False))
        assert written == published[case["id"]], case["id"]


# --- a line handed over with no name of its own -------------------------------


def _lines(g: StateGraph, af: ActuarialFrame) -> dict[str, ExpressionProxy]:
    """Return one line through each door, and one starting from the number 0.0."""
    return {
        "cashflow": g.cashflow(af, "benefit"),
        "held_reserve": g.held_reserve(af, state="disabled", discount=0.04),
        "reserve": g.reserve(af, given="active", discount=0.04),
        "cashflow collected": g.cashflow(af, "premium"),
        "held_reserve collected": g.held_reserve(
            af, state="active", discount=0.04, payments=["premium"]
        ),
        "reserve collected": g.reserve(
            af, given="active", discount=0.04, payments=["premium"]
        ),
    }


@pytest.mark.parametrize(
    "door", ["select", "with_columns"], ids=["select", "with_columns"]
)
@pytest.mark.parametrize(
    "line",
    [
        "cashflow",
        "held_reserve",
        "reserve",
        "cashflow collected",
        "held_reserve collected",
        "reserve collected",
    ],
)
def test_a_line_given_no_name_is_refused_in_the_model_s_words(
    line: str, door: str
) -> None:
    """A line takes its first column's name, or a number's: neither is its own.

    Through ``select`` and ``with_columns`` alike, a line reading a paid stream
    would land on the amount's column, and one starting from 0.0 on a column
    called ``literal``, where a second such line in one call would replace it.
    """
    af = _projected()
    read = _lines(_ip(af), af)[line]

    with pytest.raises(ValueError, match="no name of its own") as refused:
        getattr(af, door)(read)

    message = str(refused.value)
    assert "__" not in message, message
    assert "kernel" not in message, message
    assert "=" in message, message


@pytest.mark.parametrize("door", ["select", "with_columns"])
def test_a_line_over_several_streams_given_no_name_names_every_stream(
    door: str,
) -> None:
    """A reserve over the benefit, the lump sum and the premium reads all three."""
    af = _projected()
    read = _ip(af).reserve(af, given="active", discount=0.04)

    with pytest.raises(ValueError, match="no name of its own") as refused:
        getattr(af, door)(read)

    assert (
        "This line reads the value at the start of 'benefit', the value at the "
        "start of 'death' and the value at the start of 'premium' of StateGraph "
        "'ip' but gives the answer no name of its own"
    ) in str(refused.value), refused.value


def test_a_moved_column_only_a_pattern_reads_is_said_of_the_pattern() -> None:
    """No rate reads the cover, so the move for later values is not about rates."""
    af = _projected(BOOK.with_columns(cover=pl.Series([1.0, 0.5, 1.0])))
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=af.cover,
    )
    af.first = g.cashflow(af, "benefit")
    af.cover = af.cover * 2.0

    with pytest.raises(ValueError, match="input 'cover' was written again") as refused:
        af.later = g.cashflow(af, "benefit")

    message = str(refused.value)
    assert (
        "write them under a name of their own and declare the pattern of 'benefit' "
        "on that column in a StateGraph of its own, which is another product"
    ) in message, message
    assert "rates" not in message, message


def test_a_number_a_model_named_literal_is_no_refusal() -> None:
    """The column is the model's where the model gave it that name."""
    af = _projected()
    read = _ip(af).cashflow(af, "premium")

    named = af.select(literal=read)

    assert named.collect()["literal"].to_list()[0] == [-10.0, -8.125, -6.6015625, 0.0]


# --- an amount that is no number ----------------------------------------------


@pytest.mark.parametrize(
    "bad", [math.nan, math.inf, None], ids=["nan", "infinite", "missing"]
)
@pytest.mark.parametrize("door", ["cashflow", "held_reserve", "reserve"])
def test_an_amount_that_is_no_number_is_refused_naming_its_stream(
    door: str, bad: float | None
) -> None:
    """The fold holds a stream's own values, and the amount meets them on the line.

    Left alone, the policy's line reads NaN or nothing in every position and
    the reserve over the book reads the same, or leaves the policy out.
    """
    book = BOOK.with_columns(
        benefit=pl.Series([100.0, bad, 50.0], dtype=pl.Float64),
    )
    af = _projected(book)
    g = _ip(af)
    lines: dict[str, Callable[[], object]] = {
        "cashflow": lambda: g.cashflow(af, "benefit"),
        "held_reserve": lambda: g.held_reserve(af, state="disabled", discount=0.04),
        "reserve": lambda: g.reserve(af, given="active", discount=0.04),
    }
    af.line = lines[door]()

    with pytest.raises(pl.exceptions.InvalidOperationError) as refused:
        af.collect()

    message = str(refused.value)
    assert message.startswith(
        "The amount of the payment stream 'benefit' is missing, NaN or infinite "
        "for a policy the stream pays"
    ), message
    assert "__" not in message, message
    assert "Failing column: 'line'" in message, message


def test_a_stream_named_apart_from_its_amount_is_never_called_a_column() -> None:
    """'death' pays af.sum_assured: the frame has no column called 'death'."""
    book = BOOK.with_columns(sum_assured=pl.Series([1000.0, math.nan, 500.0]))
    af = _projected(book)
    af.line = _ip(af).cashflow(af, "death")

    with pytest.raises(pl.exceptions.InvalidOperationError) as refused:
        af.collect()

    message = str(refused.value)
    assert message.startswith(
        "The amount of the payment stream 'death' is missing, NaN or infinite "
        "for a policy the stream pays"
    ), message
    assert "column 'death'" not in message, message
    assert "stream 'death'" in message.split("\n\n", 1)[1], message


def test_an_amount_that_is_no_number_is_refused_in_a_batch() -> None:
    def model(af: ActuarialFrame) -> ActuarialFrame:
        af = af.projection.set(start_date=START, n_periods=PERIODS, frequency="monthly")
        af.dlr = _ip(af).held_reserve(af, state="disabled", discount=0.04)
        return af

    book = BOOK.with_columns(benefit=pl.Series([100.0, math.nan, 50.0]))

    with pytest.raises(pl.exceptions.InvalidOperationError) as refused:
        run_aggregated(
            model, book, aggregations=(PeriodSum("dlr").alias("dlr"),), batch_size=1
        )

    assert "The amount of the payment stream 'benefit'" in str(refused.value)


# Every amount a policy can hold that is not one it can be paid, and one it can.
_NO_AMOUNT = pytest.mark.parametrize(
    "amount",
    [None, math.nan, math.inf, -math.inf, -7.0],
    ids=["missing", "nan", "infinite", "minus-infinite", "negative"],
)
_ENGINES = pytest.mark.parametrize("engine", ["streaming", "in-memory"])


def _with_amount(book: pl.DataFrame, column: str, amount: float | None) -> pl.DataFrame:
    """Return ``book`` with the third policy's ``column`` set to ``amount``."""
    held = book[column].to_list()
    return book.with_columns(
        pl.Series(column, [*held[:2], amount, *held[3:]], dtype=pl.Float64)
    )


def _row(book: pl.DataFrame, index: int) -> dict[str, float]:
    return book.sort("policy_id").row(index, named=True)


@_ENGINES
@_NO_AMOUNT
def test_a_paid_up_policy_keeps_its_claim_reserve_whatever_its_premium(
    amount: float | None, engine: str
) -> None:
    """No life recovers, so no premium is collected from 'disabled'.

    The benefit and the lump sum are really held there, and the premium's
    amount is not read: it adds exactly nothing to a line reading three
    streams, and never takes the policy out of it.
    """
    book = _with_amount(BOOK, "premium", amount)
    af = _projected(book)
    af.dlr = _ip(af).held_reserve(af, state="disabled", discount=0.0)

    third = af.collect(engine=engine).sort("policy_id")["dlr"].to_list()[2]

    row = {**_row(BOOK, 2), "premium": 0.0}
    assert third == _held_line(row, _solved(row), "disabled")
    assert third[1] > 0.0
    assert _no_negative_zero(third)


@_NO_AMOUNT
def test_an_open_claim_keeps_its_value_whatever_its_premium(
    amount: float | None,
) -> None:
    """Every life starts on claim, so the premium's read is 0.0 for each policy."""
    book = BOOK.with_columns(pl.Series("premium", [amount] * 3, dtype=pl.Float64))
    af = _projected(book)
    af.v0 = _ip(af).reserve(af, given="disabled", discount=0.0)

    answers = _column(af, "v0")

    assert answers == [_claim_value(row) for row in book.iter_rows(named=True)]
    assert all(value > 0.0 for value in answers)


def _claim_value(row: dict[str, float]) -> float:
    """Return a life on claim for three months: the benefit, and death at a quarter.

    Lives on claim are 1, 3/4 and 9/16 at the three periods, and a quarter of
    them die in each.
    """
    lives = 1.0 + 0.75 + 0.5625
    return row["benefit"] * lives + row["sum_assured"] * 0.25 * lives


@_NO_AMOUNT
def test_a_policy_no_life_of_which_reaches_a_claim_is_valued_without_the_benefit(
    amount: float | None,
) -> None:
    """Inception of nought: the benefit is never paid and its amount never read."""
    book = BOOK.with_columns(inception=pl.Series([0.125, 0.0625, 0.0]))
    book = _with_amount(book, "benefit", amount)
    af = _projected(book)
    g = _ip(af)
    af.alr = g.held_reserve(af, state="active", discount=0.0)
    af.v0 = g.reserve(af, given="active", discount=0.0)
    af.cash = g.cashflow(af, "benefit")

    done = af.collect().sort("policy_id")

    row = {**_row(book, 2), "benefit": 0.0}
    solved = _solved(row)
    assert done["alr"].to_list()[2] == _held_line(row, solved, "active")
    assert done["v0"].to_list()[2] == _reserve_by_hand(row, solved)
    assert done["cash"].to_list()[2] == [0.0, 0.0, 0.0, 0.0]


@_NO_AMOUNT
def test_a_batch_runner_totals_the_book_with_the_policy_in_it(
    amount: float | None, tmp_path: Path
) -> None:
    """A total reads the policy as it reads any other, in every batch runner."""

    def model(af: ActuarialFrame) -> ActuarialFrame:
        af = af.projection.set(start_date=START, n_periods=PERIODS, frequency="monthly")
        g = _ip(af)
        af.dlr = g.held_reserve(af, state="disabled", discount=0.0)
        af.v0 = g.reserve(af, given="disabled", discount=0.0)
        return af

    aggregations = (Sum("v0").alias("v0"), PeriodSum("dlr").alias("dlr"))
    book = _with_amount(BOOK, "premium", amount)
    want = run_aggregated(
        model,
        _with_amount(BOOK, "premium", 0.0),
        aggregations=aggregations,
        batch_size=1,
    )

    got = run_aggregated(model, book, aggregations=aggregations, batch_size=1)
    run_to_parquet(model, book, tmp_path / "book", batch_size=1)

    assert got.aggregations["dlr"].tolist() == want.aggregations["dlr"].tolist()
    assert got.v0 == want.v0 > 0.0
    written = pl.read_parquet(tmp_path / "book" / "*.parquet")
    assert written["v0"].sum() == want.v0


@pytest.mark.parametrize("amount", [None, math.nan], ids=["missing", "nan"])
def test_a_read_on_the_left_of_its_amount_is_read_alike(amount: float | None) -> None:
    """The rule is the read's: the order of the two operands does not move it."""
    af = _projected(_with_amount(BOOK, "premium", amount))
    read = _ip(af)._unit_read(  # noqa: SLF001 -- one stream's call, as a line multiplies it
        af, "state_graph.held", payment="premium", state="disabled", discount=0.0
    )
    af.line = read * af.premium

    assert _column(af, "line")[2] == [0.0, 0.0, 0.0, 0.0]


def test_a_negative_amount_answers_where_it_pays_and_nothing_where_it_does_not() -> (
    None
):
    """Minus a hundred times nothing is 0.0, and the amount stands where it pays."""
    book = BOOK.with_columns(
        benefit=pl.Series([-100.0, -200.0, -50.0]),
        sum_assured=pl.Series([-1000.0, -2000.0, -500.0]),
        premium=pl.Series([-10.0, -20.0, -5.0]),
    )
    af = _projected(book)
    g = _ip(af)
    af.held = g.held_reserve(af, state="disabled", discount=0.0, payments=["benefit"])
    af.cash = g.cashflow(af, "benefit")
    af.gone = g.reserve(af, given="dead", discount=0.0)
    af.alr = g.held_reserve(af, state="active", discount=0.0)
    af.v0 = g.reserve(af, given="active", discount=0.0)

    done = af.collect().sort("policy_id")

    assert done["cash"].to_list()[0] == [0.0, -12.5, -19.53125, 0.0]
    assert done["held"].to_list()[0][1] == -21.875
    assert done["gone"].to_list() == [0.0, 0.0, 0.0]
    for at, row in enumerate(book.iter_rows(named=True)):
        solved = _solved(row)
        assert done["alr"].to_list()[at] == _held_line(row, solved, "active")
        assert done["v0"].to_list()[at] == _reserve_by_hand(row, solved)
    for name in ("held", "cash", "gone", "alr", "v0"):
        assert _no_negative_zero(done[name].to_list()), name


@pytest.mark.parametrize("amount", [-100.0, -0.0], ids=["negative", "negative-zero"])
def test_a_number_amount_writes_no_negative_zero(amount: float) -> None:
    """An amount the declaration holds meets the read as a column's does."""
    af = _projected()
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(amount, while_in="disabled", timing="end_of_period", name="benefit")
    af.held = g.held_reserve(af, state="disabled", discount=0.0)
    af.cash = g.cashflow(af, "benefit")
    af.gone = g.reserve(af, given="dead", discount=0.0)

    done = af.collect().sort("policy_id")

    for name in ("held", "cash", "gone"):
        assert _no_negative_zero(done[name].to_list()), name
    assert done["cash"].to_list()[0][1] == 0.125 * amount


def test_a_negative_zero_amount_column_writes_no_negative_zero() -> None:
    """The read is paid, and the amount is nought."""
    af = _projected(BOOK.with_columns(benefit=pl.Series([-0.0, -0.0, -0.0])))
    af.cash = _ip(af).cashflow(af, "benefit")

    assert _no_negative_zero(_column(af, "cash"))


# A zero's sign is a matter of how many rows a batch holds: an engine's kernels
# treat one row, and one operand held as a scalar, otherwise than a column.
_SIGNED_BOOK = pl.DataFrame(
    {
        "policy_id": list(range(1, 9)),
        "inception": [0.125, 0.0] * 4,
        "death": [0.0625] * 8,
        "benefit": [-100.0] * 8,
        "sum_assured": [-1000.0] * 8,
        "premium": [10.0] * 8,
    }
)


def _signed_lines(af: ActuarialFrame) -> ActuarialFrame:
    """Value every shape of line: paid only, collected only, both, each door."""
    g = _ip(af)
    af.held_paid = g.held_reserve(
        af, state="disabled", discount=0.04, payments=["benefit", "death"]
    )
    af.held_one = g.held_reserve(
        af, state="disabled", discount=0.04, payments=["benefit"]
    )
    af.held_collected = g.held_reserve(
        af, state="disabled", discount=0.04, payments=["premium"]
    )
    af.held_all = g.held_reserve(af, state="active", discount=0.04)
    af.cash_paid = g.cashflow(af, "benefit")
    af.cash_collected = g.cashflow(af, "premium")
    af.start_paid = g.reserve(
        af, given="dead", discount=0.04, payments=["benefit", "death"]
    )
    af.start_collected = g.reserve(
        af, given="dead", discount=0.04, payments=["premium"]
    )
    af.start_all = g.reserve(af, given="dead", discount=0.04)
    return af


_SIGNED_LINES = (
    "held_paid",
    "held_one",
    "held_collected",
    "held_all",
    "cash_paid",
    "cash_collected",
    "start_paid",
    "start_collected",
    "start_all",
)


def _bits(values: object) -> object:
    """Return ``values`` at any depth as each float's bit pattern."""
    if isinstance(values, list):
        return [_bits(value) for value in values]
    return struct.pack(">d", float(values)).hex()  # type: ignore[arg-type]


def _signed_model(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(start_date=START, n_periods=PERIODS, frequency="monthly")
    return _signed_lines(af)


@_ENGINES
@pytest.mark.parametrize("policies", [1, 2, 4, 5, 8])
def test_no_line_writes_a_negative_zero_whatever_the_size_of_the_book(
    policies: int, engine: str
) -> None:
    """Up to four policies a batch's lists come out one way, and from five another."""
    af = _signed_model(ActuarialFrame(_SIGNED_BOOK.head(policies)))

    done = af.collect(engine=engine).sort("policy_id")

    for name in _SIGNED_LINES:
        assert _no_negative_zero(done[name].to_list()), name


def test_a_book_cut_into_batches_writes_the_same_bits(tmp_path: Path) -> None:
    """One policy a batch, or all eight at once: the file holds one number."""
    written = {}
    for size in (1, 8):
        run_to_parquet(
            _signed_model, _SIGNED_BOOK, tmp_path / str(size), batch_size=size
        )
        pattern = tmp_path / str(size) / "*.parquet"
        written[size] = pl.read_parquet(pattern).sort("policy_id")

    for name in _SIGNED_LINES:
        assert _bits(written[1][name].to_list()) == _bits(written[8][name].to_list())
        assert _no_negative_zero(written[1][name].to_list()), name


@pytest.mark.parametrize("policies", [2, 5, 8])
def test_a_line_of_positive_amounts_starting_from_nought_writes_no_negative_zero(
    policies: int,
) -> None:
    """Nothing is negative here, and 0.0 less 0.0 is still 0.0."""
    book = _SIGNED_BOOK.head(policies).with_columns(benefit=pl.lit(100.0))
    af = _projected(book)
    af.line = _ip(af).reserve(af, given="dead", discount=0.04, payments=["premium"])

    assert _column(af, "line") == [0.0] * policies
    assert _no_negative_zero(_column(af, "line"))


@pytest.mark.parametrize("by_column", [True, False], ids=["column", "number"])
def test_a_method_chained_on_a_line_finds_its_period_axis(*, by_column: bool) -> None:
    """A line reads its fold's column more than once, and is typed all the same."""
    af = _projected()
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("disabled", "dead", 0.25)
    g.pays(
        af.benefit if by_column else 100.0,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
    )

    af.top = g.held_reserve(af, state="disabled", discount=0.0).list.max()

    assert _column(af, "top")[0] == 21.875


def _a_book_holding(amount: pl.Series) -> pl.DataFrame:
    return BOOK.with_columns(amount.alias("held"))


_OF_TIME = pl.Series("held", [datetime.timedelta(days=30)] * 3)
_OF_BYTES = pl.Series("held", [b"100"] * 3)
_OF_DATES = pl.Series("held", [datetime.date(2025, 1, 31)] * 3)
_OF_MOMENTS = pl.Series(
    "held", [datetime.datetime(2025, 1, 31, 12, tzinfo=datetime.UTC)] * 3
)
_OF_TEXT = pl.Series("held", ["100"] * 3)
_OF_CATEGORIES = pl.Series("held", ["100"] * 3, dtype=pl.Categorical)


@pytest.mark.parametrize(
    ("held", "said"),
    [
        (_OF_TIME, "holds a length of time"),
        (_OF_BYTES, "holds bytes"),
        (_OF_DATES, "holds a date"),
        (_OF_MOMENTS, "holds a date"),
        (_OF_TEXT, "holds text"),
        (_OF_CATEGORIES, "holds text"),
    ],
    ids=["duration", "binary", "date", "datetime", "text", "categorical"],
)
@pytest.mark.parametrize("streams", [("benefit",), ("benefit", "premium")])
@pytest.mark.parametrize("door", ["cashflow", "held_reserve", "reserve"])
def test_an_amount_that_is_no_number_at_all_is_refused_by_each_door(
    door: str, streams: tuple[str, ...], held: pl.Series, said: str
) -> None:
    """Read as a number a duration is a count of ticks, and looks like a reserve."""
    af = _projected(_a_book_holding(held))
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(af.held, while_in="disabled", timing="end_of_period", name="benefit")
    g.collects(
        af.premium, while_in="active", timing="beginning_of_period", name="premium"
    )
    payments = list(streams)
    lines: dict[str, Callable[[], object]] = {
        "cashflow": lambda: g.cashflow(af, "benefit"),
        "held_reserve": lambda: g.held_reserve(
            af, state="active", discount=0.04, payments=payments
        ),
        "reserve": lambda: g.reserve(
            af, given="active", discount=0.04, payments=payments
        ),
    }

    with pytest.raises(ValidationError) as refused:
        lines[door]()

    message = str(refused.value)
    assert message.startswith(f"the amount of g.pays(..., name='benefit') {said}")
    assert "__" not in message, message
    assert refused.value.context.parameter_name == "amount"


_NO_NUMBER = pytest.mark.parametrize(
    "held",
    [
        pl.Series("held", [b"100"] * 3),
        pl.Series("held", [object()] * 3, dtype=pl.Object),
    ],
    ids=["bytes", "object"],
)


@_NO_NUMBER
@pytest.mark.parametrize("door", ["cashflow", "held_reserve", "reserve"])
def test_arithmetic_on_an_amount_of_no_number_is_refused_by_each_door(
    door: str, held: pl.Series
) -> None:
    """No engine types bytes times two, and its own refusal prints hidden names."""
    af = _projected(_a_book_holding(held))
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(af.held * 2.0, while_in="disabled", timing="end_of_period", name="benefit")
    lines: dict[str, Callable[[], object]] = {
        "cashflow": lambda: g.cashflow(af, "benefit"),
        "held_reserve": lambda: g.held_reserve(af, state="disabled", discount=0.04),
        "reserve": lambda: g.reserve(af, given="active", discount=0.04),
    }

    with pytest.raises(ValidationError) as refused:
        lines[door]()

    message = str(refused.value)
    assert message.startswith(
        "the amount of g.pays(..., name='benefit') holds no number, "
        "and an amount is a number."
    ), message
    assert "__" not in message, message
    assert refused.value.context.parameter_name == "amount"


def test_an_object_amount_is_refused_as_no_number() -> None:
    held = pl.Series("held", [object()] * 3, dtype=pl.Object)
    af = _projected(_a_book_holding(held))
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(af.held, while_in="disabled", timing="end_of_period", name="benefit")

    with pytest.raises(ValidationError, match="holds no number"):
        g.cashflow(af, "benefit")


@pytest.mark.parametrize("unit", ["ms", "us", "ns"])
def test_a_duration_refusal_says_the_column_s_own_unit(
    unit: Literal["ms", "us", "ns"],
) -> None:
    held = _OF_TIME.cast(pl.Duration(unit))
    af = _projected(_a_book_holding(held))
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(af.held, while_in="disabled", timing="end_of_period", name="benefit")

    with pytest.raises(ValidationError, match="the column's own time unit"):
        g.cashflow(af, "benefit")


@pytest.mark.parametrize(
    "amount",
    [
        lambda af: af.benefit,
        lambda af: af.benefit * 1.0,
        lambda af: when(af.benefit > 0.0).then(af.benefit).otherwise(af.benefit),
        lambda af: af.benefit.round(2),
        lambda af: af.benefit.abs(),
        lambda af: af.benefit.sqrt() * af.benefit.sqrt(),
        lambda af: af.mapped,
        lambda af: af.mapped_typed,
        lambda af: af.mapped * 1.0,
    ],
    ids=[
        "column",
        "times one",
        "when",
        "round",
        "abs",
        "sqrt",
        "map_batches",
        "map_batches typed",
        "map_batches times one",
    ],
)
def test_every_number_passes_the_refusal_of_no_number(
    amount: Callable[[ActuarialFrame], object],
) -> None:
    """Each spelling of the same number values the stream as the column does."""
    plain = _projected()
    plain.line = _ip(plain).cashflow(plain, "benefit")

    af = _projected()
    af.mapped = af.benefit.polars_native().map_batches(lambda s: s)
    af.mapped_typed = af.benefit.polars_native().map_batches(
        lambda s: s, return_dtype=pl.Float64
    )
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(amount(af), while_in="disabled", timing="end_of_period", name="benefit")
    af.line = g.cashflow(af, "benefit")

    for got, want in zip(_column(af, "line"), _column(plain, "line"), strict=True):
        assert got == pytest.approx(want)


def test_a_duration_worked_out_on_the_line_is_refused_as_one_held_in_a_column() -> None:
    """The amount is arithmetic, whose type no column states."""
    book = BOOK.with_columns(
        start=pl.lit(datetime.date(2025, 1, 1)), end=pl.lit(datetime.date(2025, 3, 1))
    )
    af = _projected(book)
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.pays(af.end - af.start, while_in="disabled", timing="end_of_period", name="sick")
    g.collects(
        af.premium, while_in="active", timing="beginning_of_period", name="premium"
    )

    with pytest.raises(ValidationError, match="holds a length of time"):
        g.reserve(af, given="active", discount=0.04)


def test_following_the_duration_refusal_values_the_stream_in_days() -> None:
    """Its advice, word for word, reaches a number and the line takes it."""
    af = _projected(_a_book_holding(_OF_TIME))
    af.days = af.held.polars_native().dt.total_days()
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(af.days, while_in="disabled", timing="end_of_period", name="benefit")
    af.cash = g.cashflow(af, "benefit")

    assert _column(af, "cash")[0][1] == 0.125 * 30


@pytest.mark.parametrize(
    "amount",
    [None, math.nan, math.inf, -7.0],
    ids=["missing", "nan", "infinite", "negative"],
)
def test_a_policy_with_no_period_answers_nothing_whatever_its_amount(
    amount: float | None,
) -> None:
    """A term of nought lays one boundary and no period; a null term none.

    The first answers 0.0 at that boundary, the second no boundary at all,
    and each is worth 0.0 at the start.
    """
    book = BOOK.with_columns(
        term_months=pl.Series([3, 0, None], dtype=pl.Int64),
        benefit=pl.Series([100.0, amount, amount], dtype=pl.Float64),
    )
    af = ActuarialFrame(book).projection.set(
        valuation_date=datetime.date(2025, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = _ip(af)
    af.cash = g.cashflow(af, "benefit")
    af.dlr = g.held_reserve(af, state="disabled", discount=0.04, payments=["benefit"])
    af.v0 = g.reserve(af, given="active", discount=0.04, payments=["benefit"])

    done = af.collect().sort("policy_id")

    assert done["cash"].to_list()[1:] == [[0.0], []]
    assert done["dlr"].to_list()[1:] == [[0.0], []]
    assert done["v0"].to_list()[1:] == [0.0, 0.0]
    for name in ("cash", "dlr", "v0"):
        assert _no_negative_zero(done[name].to_list()), name


# --- what a line reads beside the product -------------------------------------


def _on_a_curve(af: ActuarialFrame) -> ExpressionProxy:
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(af.benefit, while_in="disabled", timing="end_of_period", name="benefit")
    return g.held_reserve(af, state="disabled", discount=RFR)


def _node_of(document: dict[str, Any], column: str) -> dict[str, Any]:
    (node,) = [n for n in document["nodes"] if n.get("column") == column]
    return node


def test_a_raw_chain_on_a_reserve_names_the_curve_it_is_discounted_on() -> None:
    """The only line in the model, so the document has the curve from it or not at all.

    A curve is no column, so the fragment's reads never carried it: the line
    names it as the direct line does, and the document's directory holds it.
    """
    direct = _projected()
    direct.line = _on_a_curve(direct)
    wrote = json.loads(GraphExporter(direct).export(profile="executable"))

    af = _projected()
    af.line = _on_a_curve(af).polars_native().list.head(2)
    artifact = GraphExporter(af).export(profile="executable")
    document = json.loads(artifact)

    assert validate_artifact(artifact, deep=True).ok
    named = _node_of(document, "line")["reads_assumptions"]
    assert named == _node_of(wrote, "line")["reads_assumptions"]
    assert any(name.startswith("curve:") for name in named)
    assert {entry["name"] for entry in document["assumptions"]} >= set(named)


@pytest.mark.parametrize("discount", [0.04, "val_rate"], ids=["number", "column"])
def test_a_raw_chain_on_a_number_or_a_column_rate_names_no_base(
    discount: object,
) -> None:
    """Neither is an assumption base, and both go on working."""
    af = _projected()
    g = _ip(af)
    rate = af.val_rate if discount == "val_rate" else discount
    af.line = (
        g.held_reserve(af, state="disabled", discount=rate).polars_native().list.head(2)
    )

    artifact = GraphExporter(af).export(profile="executable")

    assert validate_artifact(artifact, deep=True).ok
    named = _node_of(json.loads(artifact), "line")["reads_assumptions"]
    assert not [name for name in named if name.startswith("curve:")]
    assert af.collect()["line"].to_list()[0] is not None


def test_a_raw_chain_on_no_product_is_written_as_it_was() -> None:
    """A line reading no valuation names no base and gains no read."""
    af = ActuarialFrame(BOOK)
    af.doubled = pl.col("benefit") * 2.0

    document = json.loads(GraphExporter(af).export(profile="executable"))

    node = _node_of(document, "doubled")
    assert node["reads_assumptions"] == []
    assert node["reads"] == ["benefit"]
    assert document["assumptions"] == []


def test_a_raw_chain_on_a_reserve_still_reads_its_rate() -> None:
    """The fragment names a column of the fold, which stands for the product.

    The rate is the valuation's and no rate of the product's, so it stays the
    line's own read, and a move of it reaches the line.
    """
    af = _projected()
    g = _ip(af)
    line = g.held_reserve(af, state="disabled", discount=af.val_rate)
    af.total = line.polars_native().list.head(2)

    assert "total@1" in af.graph.affected("val_rate")
    assert "val_rate" in af.graph.precedents("total")
    assert validate_artifact(GraphExporter(af).export(), deep=True).ok
