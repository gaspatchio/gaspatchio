# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Write the published cases for a stream's cash, held reserve and value at the start.

Twenty-five cases join ``state-graph.json``. A disability product pays a benefit
at the end of each month on claim, collects a premium at the start of each
month active, and pays a lump sum on every move into death. Its streams are
read as cash, as a reserve held in a state, and as a value at the start; from
lives starting active and from claims open at valuation, inside and past their
benefit period; on a clock pooled at a rung the benefit's pattern proves;
discounted at an annual effective rate, a rate per policy and a curve taken
whole; and for a book of no policies, one case per call. Four more pay the
benefit mid-period instead, on the mean of the lives on claim at the start and
the end of each month and half a month discounted: as cash, held pooled and
from claims open at valuation, and valued on the curve. Three more are the
line a model writes, each stream's amount times its read, paid less collected:
one with every amount a number, and two where a stream pays a policy nothing,
whose amount is missing, NaN or negative and adds exactly 0.0. Four cases
refuse: a stream the product does not declare, a rate per period, a rate of -1
and a missing amount on a stream that pays. One more writes a product's moves,
payments and each payment's moves in the reverse of the order the record holds
them, under the same fingerprint, and must answer the same. The last three are
section 17's newer reads: a count of every move into death, held to the lump
sum's cash at an amount of one, with its book of no policies, and a stream's
cash with each policy's start read off a column, an active life beside a claim
open at valuation.

Nothing here is typed by hand but the rule each case states. Every ``expr`` of
one stream's read is the line the producer's executable record writes at an
amount of 1 -- ``g._unit_read``, the call ``g.cashflow``, ``g.held_reserve``
and ``g.reserve`` multiply by the stream's amount -- held to the call those
doors write into their own line for the stream; every other ``expr`` is the
door's own line, held to the same reads. Every product is the payload
its ``state_graph`` node carries. Every expected value is the producer's own
answer off a collected frame, held to the per-cell referee
(``tests/multistate/referee.py``) before it is written, a line's terms each
the amount times the referee's read and exactly 0.0 where that read is, and to
the reference reader after. A producer answering anything else cannot write a
bundle, and neither can an answer holding a negative zero. A refusal is checked
twice: the producer refuses the read in its own words, and the reference reader
with the code the case publishes.

Idempotent: a case is replaced by id where it stands, so running twice leaves
the same bytes, and the occupancy cases ``make_occupancy_vectors.py`` writes
into the same bundle stay where they are.

Run from ``bindings/python``::

    .venv/bin/python -B tests/multistate/make_reserve_vectors.py
    .venv/bin/python -B ../../spec/graph-artifact/conformance/make_boundary_review.py
    .venv/bin/python -B ../../spec/graph-artifact/conformance/build_kit.py
"""

from __future__ import annotations

import copy
import json
import math
import re
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import polars as pl

sys.path.insert(0, str(Path.cwd()))
CONFORMANCE = Path("../../spec/graph-artifact/conformance").resolve()
sys.path.insert(1, str(CONFORMANCE))

from reference import verify  # noqa: E402

from gaspatchio import ActuarialFrame, when  # noqa: E402
from gaspatchio._dtypes import neutral_dtype  # noqa: E402
from gaspatchio._semantic.ir import Lit, col_refs, walk  # noqa: E402
from gaspatchio.curves import Curve  # noqa: E402
from gaspatchio.errors import ValidationError  # noqa: E402
from gaspatchio.frame.graph import GraphExporter  # noqa: E402
from gaspatchio.frame.graph.fingerprint import state_graph_fingerprint  # noqa: E402
from gaspatchio.frame.graph.op_json import (  # noqa: E402
    op_node_from_json,
    op_node_to_json,
)
from tests.multistate.make_occupancy_vectors import (  # noqa: E402
    BUNDLE,
    COMPARISON,
    FULL_GRID,
    HAND,
    MOVES,
    PERIOD_YEARS,
    PERIODS,
    POOLED,
    SETUP,
    STATES,
    Product,
    _as_published,
    _book,
    _frame,
    _rows,
    _seeded,
    _write,
)
from tests.multistate.referee import (  # noqa: E402
    BOP,
    EOP,
    MID,
    RefModel,
    RefResult,
    Sojourn,
    Transition,
    solve,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from gaspatchio.column import ExpressionProxy
    from gaspatchio.multistate import StateGraph
    from tests.multistate.make_occupancy_vectors import Inputs, Row

# The calls reading one stream, at an amount of 1.
_STREAM_READS = frozenset(
    {
        "state_graph.cashflow",
        "state_graph.held",
        "state_graph.value0",
        "state_graph.movements",
    }
)
# A rising curve, 3% at a year to 4.2% at thirty.
RFR = Curve.from_zero_rates(
    tenors=[1.0, 5.0, 10.0, 30.0], rates=[0.03, 0.035, 0.04, 0.042]
)


@dataclass(frozen=True)
class Priced:
    """A product with its three streams, and its benefit's pattern for the referee.

    ``benefit(row, t, d, entry_t)`` is the benefit's pattern on the cell
    ``d`` periods into 'disabled' at period ``t``; the premium and the lump
    sum carry none.
    """

    product: Product
    declare: Callable[[ActuarialFrame], StateGraph]
    benefit: Callable[[Row, int, int | None, int | None], float]
    benefit_timing: str = EOP


@dataclass(frozen=True)
class Discount:
    """A discount as a model passes it, and its one-period factors by the referee."""

    passed: Callable[[ActuarialFrame], object]
    v: Callable[[Row, int], float]


@dataclass(frozen=True)
class Read:
    """One stream's read: the call, the stream, and the valuation it is read under."""

    identifier: str
    payment: str
    state: str | None = None
    given: str | None = None
    discount: Discount | None = None
    seeded: bool = False


# --- the products -------------------------------------------------------------

# The column each stream's amount is held in, on a case a model's line values.
AMOUNTS = {
    "benefit": "benefit_amount",
    "premium": "premium_amount",
    "death": "lump_sum",
}
# How a line takes each stream: the paid ones added, the collected one taken off.
SIGNS = {"benefit": 1.0, "death": 1.0, "premium": -1.0}


def _paying(
    declare: Callable[[ActuarialFrame], StateGraph],
    benefit: Callable[[ActuarialFrame, StateGraph], object],
    *,
    amounts: bool = False,
    benefit_timing: str = EOP,
) -> Callable[[ActuarialFrame], StateGraph]:
    """Return ``declare`` with the three streams, each at an amount of 1.

    With ``amounts``, each at the column ``AMOUNTS`` names for it instead: the
    product's fingerprint does not move, since the payload carries no amount.
    """

    def declared(af: ActuarialFrame) -> StateGraph:
        g = declare(af)
        paid = {
            stream: af[column] if amounts else 1.0 for stream, column in AMOUNTS.items()
        }
        g.pays(
            paid["benefit"],
            while_in="disabled",
            timing=benefit_timing,
            name="benefit",
            pattern=benefit(af, g),
        )
        g.collects(
            paid["premium"],
            while_in="active",
            timing="beginning_of_period",
            name="premium",
        )
        g.pays(paid["death"], on=("*", "dead"), name="death")
        return g

    return declared


def _after_a_waiting_month(_af: ActuarialFrame, g: StateGraph) -> object:
    """Pay nothing in a claim's first month; the clip proves it fixed from the rung."""
    return when(g.time_in("disabled").clip(0, 3) < 1).then(0.0).otherwise(1.0)


def _waiting_month(_row: Row, _t: int, d: int | None, _e: int | None) -> float:
    assert d is not None
    return 0.0 if min(max(d, 0), 3) < 1 else 1.0


def _for_the_benefit_period(af: ActuarialFrame, g: StateGraph) -> object:
    """Pay the benefit for as many months on claim as the policy's benefit period."""
    return when(g.time_in("disabled") < af.benefit_months).then(1.0).otherwise(0.0)


def _benefit_period(row: Row, _t: int, d: int | None, _e: int | None) -> float:
    assert d is not None
    return 1.0 if d < row["benefit_months"] else 0.0


POOLED_PAYS = Priced(
    POOLED, _paying(POOLED.declare, _after_a_waiting_month), _waiting_month
)
OPEN_PAYS = Priced(
    FULL_GRID, _paying(FULL_GRID.declare, _for_the_benefit_period), _benefit_period
)
AT_EACH_AMOUNT = Priced(
    POOLED,
    _paying(POOLED.declare, _after_a_waiting_month, amounts=True),
    _waiting_month,
)
# The benefit paid mid-period: on the mean of the lives on claim at the start
# of each month and those still on claim at its end, half a month discounted.
POOLED_MID = Priced(
    POOLED,
    _paying(POOLED.declare, _after_a_waiting_month, benefit_timing=MID),
    _waiting_month,
    MID,
)
OPEN_MID = Priced(
    FULL_GRID,
    _paying(FULL_GRID.declare, _for_the_benefit_period, benefit_timing=MID),
    _benefit_period,
    MID,
)


# --- the discounts ------------------------------------------------------------


def _annual(rate: float) -> Discount:
    """Return one annual effective rate for every policy."""
    return Discount(lambda _af: rate, lambda _row, _t: (1.0 + rate) ** -PERIOD_YEARS)


def _discount_factor(t_years: float) -> float:
    """Return the curve's discount factor, 1 at the projection's start."""
    return 1.0 if t_years == 0 else float(RFR.discount_factor(t_years))


PER_POLICY = Discount(
    lambda af: af.val_rate, lambda row, _t: (1.0 + row["val_rate"]) ** -PERIOD_YEARS
)
ON_THE_CURVE = Discount(
    lambda _af: RFR,
    lambda _row, t: (
        _discount_factor((t + 1) * PERIOD_YEARS) / _discount_factor(t * PERIOD_YEARS)
    ),
)


# --- the cases ----------------------------------------------------------------


def _solved(
    priced: Priced, row: Row, *, given: str, discount: Discount | None
) -> RefResult:
    """Return the per-cell referee's fold of ``priced`` for one policy."""
    product = priced.product
    model = RefModel(
        states=STATES,
        clocks=product.clocks,
        edges=MOVES,
        prob=lambda move, t, d, e: product.rate(row, move, t, d, e),
        horizon=PERIODS,
        v=(lambda _t: 1.0) if discount is None else (lambda t: discount.v(row, t)),
        sojourns=(
            Sojourn(
                "benefit",
                "disabled",
                priced.benefit_timing,
                lambda t, d, e: priced.benefit(row, t, d, e),
            ),
            Sojourn("premium", "active", BOP, lambda _t, _d, _e: 1.0),
        ),
        transitions=(
            Transition("death", ("active", "dead"), lambda _t: 1.0),
            Transition("death", ("disabled", "dead"), lambda _t: 1.0),
        ),
    )
    return solve(model, given, int(row.get("months_on_claim", 0)))


def _hand(read: Read, solved: RefResult) -> float | list[float]:
    """Return the referee's answer for ``read``."""
    if read.identifier == "state_graph.cashflow":
        return solved.cashflow[read.payment]
    if read.identifier == "state_graph.held":
        assert read.state is not None
        return solved.held[(read.state, read.payment)]
    return solved.value0[read.payment]


def _close(got: object, want: object) -> bool:
    if isinstance(want, list):
        return (
            isinstance(got, list)
            and len(got) == len(want)
            and all(_close(x, y) for x, y in zip(got, want, strict=True))
        )
    assert isinstance(want, float)
    return isinstance(got, float) and abs(got - want) <= HAND * max(1.0, abs(want))


def _a_negative_zero(values: object) -> bool:
    if isinstance(values, list):
        return any(_a_negative_zero(value) for value in values)
    return (
        isinstance(values, float) and values == 0.0 and math.copysign(1.0, values) < 0
    )


def _the_door_s_line(
    g: StateGraph,
    frame: ActuarialFrame,
    read: Read,
    passed: object,
    streams: tuple[str, ...] | None = None,
) -> ExpressionProxy:
    """Return the line a model writes through the public door.

    For ``streams``, or ``read``'s own stream alone.
    """
    valuation = _seeded(frame) if read.seeded else {}
    payments = list(streams or (read.payment,))
    if read.identifier == "state_graph.cashflow":
        return g.cashflow(frame, read.payment, given=read.given, **valuation)
    if read.identifier == "state_graph.held":
        assert read.state is not None
        return g.held_reserve(
            frame,
            state=read.state,
            discount=passed,
            given=read.given,
            payments=payments,
            **valuation,
        )
    return g.reserve(
        frame,
        given=read.given or STATES[0],
        discount=passed,
        payments=payments,
        **valuation,
    )


def reserve_case(
    identifier: str, priced: Priced, inputs: Inputs, read: Read
) -> dict[str, Any]:
    """Return one value case, refusing to write it where the producer disagrees.

    Raises:
        ValueError: If the door's own line does not carry the published call;
            the producer's type or values differ from the referee's; or they
            hold a negative zero, or the payload's form misses the call's
            fingerprint.

    """
    frame = _frame(inputs)
    g = priced.declare(frame)
    passed = None if read.discount is None else read.discount.passed(frame)
    unit = g._unit_read(  # noqa: SLF001 -- one stream's call, as a line multiplies it
        frame,
        read.identifier,
        payment=read.payment,
        state=read.state,
        given=read.given,
        discount=passed,
        **(_seeded(frame) if read.seeded else {}),
    )
    door = _the_door_s_line(g, frame, read, passed)
    if not any(part == unit._node for part in walk(door._node)):  # noqa: SLF001
        msg = (
            f"{identifier}: the door's own line does not carry the call "
            "published for it"
        )
        raise ValueError(msg)
    frame.answer = unit
    collected = frame.collect()
    answers = collected["answer"].to_list()
    document = json.loads(GraphExporter(frame).export(collected, profile="executable"))
    node = next(n for n in document["nodes"] if n["column"] == "answer")
    dtype = _dtype_of(read)
    start = read.given or STATES[0]
    hand = [
        _hand(read, _solved(priced, row, given=start, discount=read.discount))
        for row in _rows(inputs)
    ]
    if node["dtype"] != dtype or not _close(answers, hand):
        msg = (
            f"{identifier}: the producer answers {node['dtype']} {answers!r}; "
            f"the referee {hand!r}"
        )
        raise ValueError(msg)
    if _a_negative_zero(answers):
        msg = f"{identifier}: the producer writes -0.0 in {answers!r}"
        raise ValueError(msg)
    return _the_case(identifier, read, inputs, (collected, document), answers=answers)


def _held_to_the_referee(
    identifier: str, answers: list[Any], hand: list[Any], dtype: str
) -> None:
    """Refuse to write a case the producer answers otherwise than the referee.

    Raises:
        ValueError: If the values differ, or hold a negative zero.

    """
    if not _close(answers, hand):
        msg = f"{identifier}: the producer answers {dtype} {answers!r}; the referee {hand!r}"
        raise ValueError(msg)
    if _a_negative_zero(answers):
        msg = f"{identifier}: the producer writes -0.0 in {answers!r}"
        raise ValueError(msg)


def movements_case(identifier: str, priced: Priced, inputs: Inputs) -> dict[str, Any]:
    """Return the case for a count of every move into death (section 17.3).

    The count is the cash of a stream paying 1 on each move counted, so the
    referee's answer is the lump sum's cash at an amount of one: the stream
    the product pays on the same moves.
    """
    frame = _frame(inputs)
    g = priced.declare(frame)
    frame.answer = g.movements(frame, "*", "dead")
    collected = frame.collect()
    answers = collected["answer"].to_list()
    document = json.loads(GraphExporter(frame).export(collected, profile="executable"))
    hand = [
        _solved(priced, row, given=STATES[0], discount=None).cashflow["death"]
        for row in _rows(inputs)
    ]
    _held_to_the_referee(identifier, answers, hand, "list[f64]")
    read = Read("state_graph.movements", "death")
    return _the_case(identifier, read, inputs, (collected, document), answers=answers)


def start_column_case(
    identifier: str, priced: Priced, inputs: Inputs, starts: tuple[str, ...]
) -> dict[str, Any]:
    """Return the case for a stream's cash with each policy's start off a column.

    Section 17.1, *A start per policy*: every policy is held to the referee
    started where its own ``status`` says, a claim open at valuation seeded
    with its own periods on claim, an active life with none.
    """
    frame = _frame(inputs)
    g = priced.declare(frame)
    frame.answer = g._unit_read(  # noqa: SLF001 -- one stream's call, as a line multiplies it
        frame,
        "state_graph.cashflow",
        payment="benefit",
        given=frame["status"],
        starts=list(starts),
        **_seeded(frame),
    )
    collected = frame.collect()
    answers = collected["answer"].to_list()
    document = json.loads(GraphExporter(frame).export(collected, profile="executable"))
    hand = []
    for row in _rows(inputs):
        start = str(row["status"])
        own = row if start == "disabled" else {**row, "months_on_claim": 0}
        hand.append(
            _solved(priced, own, given=start, discount=None).cashflow["benefit"]
        )
    _held_to_the_referee(identifier, answers, hand, "list[f64]")
    read = Read("state_graph.cashflow", "benefit")
    return _the_case(identifier, read, inputs, (collected, document), answers=answers)


def _encoded(values: list[Any]) -> list[Any]:
    """Return an input's values as JSON carries them, a NaN by name."""
    return [
        {"nonfinite": "nan"}
        if isinstance(value, float) and math.isnan(value)
        else value
        for value in values
    ]


def _the_case(
    identifier: str,
    read: Read,
    inputs: Inputs,
    run: tuple[pl.DataFrame, dict[str, Any]],
    *,
    answers: object,
) -> dict[str, Any]:
    """Return the published case for the line ``answer`` of a collected run.

    Raises:
        ValueError: If the payload's form misses the call's fingerprint.

    """
    collected, document = run
    node = next(n for n in document["nodes"] if n["column"] == "answer")
    (parent,) = [n for n in document["nodes"] if n["kind"] == "state_graph"]
    dtype = _dtype_of(read)
    written: dict[str, Any] = {
        name: {"dtype": kind, "values": _encoded(values)}
        for name, (kind, values) in inputs.items()
    }
    written["num_proj_months"] = {
        "dtype": "i64",
        "values": collected["num_proj_months"].to_list(),
    }
    for name in col_refs(op_node_from_json(node["expr"])):
        if name not in written:
            written[name] = {
                "dtype": neutral_dtype(collected[name].dtype, column=name),
                "values": collected[name].to_list(),
            }
    fingerprint = _reads_of(node["expr"])[0]["attrs"]["fingerprint"]
    if state_graph_fingerprint(parent["state_graph"]) != fingerprint:
        msg = (
            f"{identifier}: the payload's own form does not reach the call's "
            "fingerprint"
        )
        raise ValueError(msg)
    case: dict[str, Any] = {
        "id": identifier,
        "covers": [read.identifier],
        "structural_covers": ["state_graph"],
        "inputs": written,
        "expr": node["expr"],
        "producer_check": True,
        "case_kind": "value",
        "expected": {"dtype": dtype, "values": answers},
        "comparison": dict(COMPARISON),
        "compilations": {fingerprint: parent["state_graph"]},
        "producer_setup": dict(SETUP),
    }
    read_by = set(node["reads_assumptions"]) | set(parent["reads_assumptions"])
    if read_by:
        case["assumptions"] = [
            _as_published(entry)
            for entry in document["assumptions"]
            if entry["name"] in read_by
        ]
    return case


def _dtype_of(read: Read) -> str:
    return "f64" if read.identifier == "state_graph.value0" else "list[f64]"


def _reads_of(tree: dict[str, Any]) -> list[dict[str, Any]]:
    """Return every read of a stream in a tree as JSON writes it, left to right."""
    if tree.get("op") == "call" and tree.get("name") in _STREAM_READS:
        return [tree]
    return [
        read
        for side in ("left", "right")
        if side in tree
        for read in _reads_of(tree[side])
    ]


def _term(amount: float, read: float) -> float:
    """Return a stream's amount times its read, 0.0 where it pays nothing."""
    return 0.0 if read == 0.0 else amount * read


def _line_by_hand(
    row: Row, read: Read, streams: tuple[str, ...], solved: RefResult
) -> float | list[float]:
    """Return a model's line for one policy from the referee's read of each stream."""
    terms = [
        (
            SIGNS[stream],
            row[AMOUNTS[stream]],
            _hand(replace(read, payment=stream), solved),
        )
        for stream in streams
    ]
    if read.identifier == "state_graph.value0":
        return sum(sign * _term(amount, v) for sign, amount, v in terms) + 0.0
    return [
        sum(sign * _term(amount, values[t]) for sign, amount, values in terms) + 0.0
        for t in range(PERIODS + 1)
    ]


def _a_model_s_line(
    frame: ActuarialFrame,
    priced: Priced,
    read: Read,
    streams: tuple[str, ...],
) -> ExpressionProxy:
    """Return the door's line valuing ``streams`` as a model writes it."""
    assert read.discount is not None
    g = priced.declare(frame)
    return _the_door_s_line(g, frame, read, read.discount.passed(frame), streams)


def line_case(
    identifier: str,
    priced: Priced,
    inputs: Inputs,
    read: Read,
    streams: tuple[str, ...],
) -> dict[str, Any]:
    """Return one case publishing a model's whole line over ``streams``.

    Raises:
        ValueError: If the producer's values differ from the referee's or hold
            a negative zero.

    """
    frame = _frame(inputs)
    frame.answer = _a_model_s_line(frame, priced, read, streams)
    collected = frame.collect()
    answers = collected["answer"].to_list()
    document = json.loads(GraphExporter(frame).export(collected, profile="executable"))
    start = read.given or STATES[0]
    hand = [
        _line_by_hand(
            row,
            read,
            streams,
            _solved(priced, row, given=start, discount=read.discount),
        )
        for row in _rows(inputs)
    ]
    if not _close(answers, hand):
        msg = f"{identifier}: the producer answers {answers!r}; the referee {hand!r}"
        raise ValueError(msg)
    if _a_negative_zero(answers):
        msg = f"{identifier}: the producer writes -0.0 in {answers!r}"
        raise ValueError(msg)
    return _the_case(identifier, read, inputs, (collected, document), answers=answers)


def refused_amount_case(  # noqa: PLR0913 -- the case, what it reads and its streams
    identifier: str,
    of: dict[str, Any],
    priced: Priced,
    inputs: Inputs,
    read: Read,
    *,
    streams: tuple[str, ...],
) -> dict[str, Any]:
    """Return ``of`` with the inputs ``inputs`` state, whose amount is refused.

    Raises:
        ValueError: If the producer writes the line, or refuses it in other words.

    """
    code, said = "state-graph-amount", "is missing, NaN or infinite"
    frame = _frame(inputs)
    frame.answer = _a_model_s_line(frame, priced, read, streams)
    try:
        frame.collect()
    except pl.exceptions.InvalidOperationError as refused:
        if said not in str(refused):
            msg = f"{identifier}: the producer refuses in other words: {refused}"
            raise ValueError(msg) from refused
    else:
        msg = f"{identifier}: the producer writes the line"
        raise ValueError(msg)
    case = copy.deepcopy(of)
    case["id"] = identifier
    case["case_kind"] = "portable-domain-refusal"
    case["refusal"] = code
    case["producer_message"] = said
    for name, (dtype, values) in inputs.items():
        case["inputs"][name] = {"dtype": dtype, "values": _encoded(values)}
    del case["expected"], case["comparison"]
    return case


def refused_case(  # noqa: PLR0913 -- the case, what it reads and how each refuses it
    identifier: str,
    of: dict[str, Any],
    priced: Priced,
    inputs: Inputs,
    read: Read,
    *,
    refusal: tuple[str, str],
) -> dict[str, Any]:
    """Return ``of`` edited to the read ``read`` states, which is refused.

    ``refusal`` is the code the reader publishes and what the producer says.
    ``read.payment`` is the stream the call names, ``read.discount`` what it is
    discounted at, and ``of`` keeps the rest of its call, so no declaration has
    to hold what the producer refuses.

    Raises:
        ValueError: If the producer writes the read, or refuses it in other words.

    """
    code, said = refusal
    frame = _frame(inputs)
    g = priced.declare(frame)
    passed = None if read.discount is None else read.discount.passed(frame)
    try:
        g._unit_read(  # noqa: SLF001 -- one stream's call, as a line multiplies it
            frame,
            read.identifier,
            payment=read.payment,
            state=read.state,
            given=read.given,
            discount=passed,
        )
    except ValidationError as refused:
        if not re.search(said, str(refused)):
            msg = f"{identifier}: the producer refuses in other words: {refused}"
            raise ValueError(msg) from refused
    else:
        msg = f"{identifier}: the producer writes the read"
        raise ValueError(msg)
    case = copy.deepcopy(of)
    case["id"] = identifier
    case["case_kind"] = "portable-domain-refusal"
    case["refusal"] = code
    case["producer_message"] = said
    case["expr"]["attrs"]["payment"] = read.payment
    if passed is not None:
        written = Lit(passed) if isinstance(passed, float) else passed._node  # noqa: SLF001
        case["expr"]["args"][-1] = op_node_to_json(written)
    for name, (dtype, values) in inputs.items():
        case["inputs"].setdefault(name, {"dtype": dtype, "values": values})
    del case["expected"], case["comparison"]
    return case


def reversed_order_case(of: dict[str, Any]) -> dict[str, Any]:
    """Return ``of`` with its payload's moves and payments written backwards.

    Section 17 takes a product's identity over its sorted form, so the order
    a payload holds them in moves neither the key nor the answer.
    """
    case = copy.deepcopy(of)
    (payload,) = case["compilations"].values()
    payload["transitions"].reverse()
    payload["payments"].reverse()
    for payment in payload["payments"]:
        if "on" in payment:
            payment["on"].reverse()
    case["id"] = "state_graph-value0-moves-and-payments-written-in-reverse-order"
    return case


def reserve_cases() -> list[dict[str, Any]]:
    """Return the twenty-five cases this generator writes into ``state-graph.json``."""
    book = _book(2)
    open_claims: Inputs = {
        **_book(2),
        "months_on_claim": ("i64", [1, 4]),
        "age_at_claim": ("f64", [39.5, 45.0]),
        "benefit_months": ("i64", [3, 3]),
    }
    # An active life beside a claim open at valuation: each starts where its
    # status says, and the active life holds no seed, which it does not read.
    starting: Inputs = {
        **_book(2),
        "status": ("str", ["active", "disabled"]),
        "months_on_claim": ("i64", [None, 4]),
        "age_at_claim": ("f64", [None, 45.0]),
        "benefit_months": ("i64", [3, 3]),
    }
    rated: Inputs = {**_book(2), "val_rate": ("f64", [0.02, 0.06])}
    empty: Inputs = {name: (dtype, []) for name, (dtype, _) in _book(1).items()}
    by_period: Inputs = {
        **_book(2),
        "spot": ("list[f64]", [[0.03] * (PERIODS + 1), [0.04] * (PERIODS + 1)]),
    }
    cash, held, value = "state_graph.cashflow", "state_graph.held", "state_graph.value0"
    amounts: Inputs = {
        **_book(2),
        "benefit_amount": ("f64", [100.0, 200.0]),
        "premium_amount": ("f64", [10.0, 20.0]),
        "lump_sum": ("f64", [1000.0, 2000.0]),
    }
    # The first policy pays every stream. No life of the other seven reaches a
    # claim, so the benefit pays them nothing, whatever amount each holds. Eight
    # because a zero's sign moves with the size of a batch, and a book of four
    # would not show it.
    no_claim = [[0.0] * 7] * 7
    never_claims: Inputs = {
        **_book(8),
        "inc": ("list[f64]", [_book(1)["inc"][1][0], *no_claim]),
        "benefit_amount": ("f64", [100.0, *[None, math.nan, -50.0] * 2, None]),
        "premium_amount": ("f64", [10.0 * (at + 1) for at in range(8)]),
        "lump_sum": ("f64", [1000.0 * (at + 1) for at in range(8)]),
    }
    missing_benefit: Inputs = {
        **amounts,
        "benefit_amount": ("f64", [None, 200.0]),
    }
    paid_less_collected = ("benefit", "premium")
    valued = [
        reserve_case(
            "state_graph-cashflow-a-benefit-at-the-end-after-a-waiting-month",
            POOLED_PAYS,
            book,
            Read(cash, "benefit"),
        ),
        reserve_case(
            "state_graph-cashflow-a-lump-sum-on-every-move-into-death",
            POOLED_PAYS,
            book,
            Read(cash, "death"),
        ),
        reserve_case(
            "state_graph-held-a-premium-collected-at-the-start-while-active",
            POOLED_PAYS,
            book,
            Read(held, "premium", state="active", discount=_annual(0.05)),
        ),
        reserve_case(
            "state_graph-held-a-benefit-pooled-at-a-rung-its-pattern-proves",
            POOLED_PAYS,
            book,
            Read(held, "benefit", state="disabled", discount=_annual(0.04)),
        ),
        reserve_case(
            "state_graph-held-claims-open-inside-and-past-their-benefit-period",
            OPEN_PAYS,
            open_claims,
            Read(
                held,
                "benefit",
                state="disabled",
                given="disabled",
                discount=_annual(0.03),
                seeded=True,
            ),
        ),
        reserve_case(
            "state_graph-value0-a-lump-sum-at-a-rate-per-policy",
            POOLED_PAYS,
            rated,
            Read(value, "death", discount=PER_POLICY),
        ),
        reserve_case(
            "state_graph-value0-a-benefit-on-a-curve-taken-whole",
            POOLED_PAYS,
            book,
            Read(value, "benefit", discount=ON_THE_CURVE),
        ),
        reserve_case(
            "state_graph-cashflow-a-benefit-mid-period-on-the-mean-of-the-lives",
            POOLED_MID,
            book,
            Read(cash, "benefit"),
        ),
        reserve_case(
            "state_graph-held-a-benefit-mid-period-pooled-at-a-rung",
            POOLED_MID,
            book,
            Read(held, "benefit", state="disabled", discount=_annual(0.04)),
        ),
        reserve_case(
            "state_graph-held-claims-open-paid-mid-period",
            OPEN_MID,
            open_claims,
            Read(
                held,
                "benefit",
                state="disabled",
                given="disabled",
                discount=_annual(0.03),
                seeded=True,
            ),
        ),
        reserve_case(
            "state_graph-value0-a-benefit-mid-period-on-a-curve-taken-whole",
            POOLED_MID,
            book,
            Read(value, "benefit", discount=ON_THE_CURVE),
        ),
        reserve_case(
            "empty-portfolio-state_graph.cashflow",
            POOLED_PAYS,
            empty,
            Read(cash, "benefit"),
        ),
        reserve_case(
            "empty-portfolio-state_graph.held",
            POOLED_PAYS,
            empty,
            Read(held, "benefit", state="disabled", discount=_annual(0.04)),
        ),
        reserve_case(
            "empty-portfolio-state_graph.value0",
            POOLED_PAYS,
            empty,
            Read(value, "benefit", discount=_annual(0.04)),
        ),
    ]
    lines = [
        line_case(
            "state_graph-held-a-model-s-line-a-benefit-paid-less-a-premium-collected",
            AT_EACH_AMOUNT,
            amounts,
            Read(held, "benefit", state="active", discount=_annual(0.04)),
            paid_less_collected,
        ),
        line_case(
            "state_graph-held-a-stream-that-pays-nothing-adds-nothing-at-any-amount",
            AT_EACH_AMOUNT,
            never_claims,
            Read(held, "benefit", state="active", discount=_annual(0.04)),
            paid_less_collected,
        ),
        line_case(
            "state_graph-value0-a-stream-that-pays-nothing-adds-nothing-at-any-amount",
            AT_EACH_AMOUNT,
            never_claims,
            Read(value, "benefit", discount=_annual(0.04)),
            paid_less_collected,
        ),
    ]
    of = {case["id"]: case for case in [*valued, *lines]}
    return [
        *valued,
        *lines,
        reversed_order_case(of["state_graph-value0-a-lump-sum-at-a-rate-per-policy"]),
        refused_amount_case(
            "state_graph-held-a-missing-amount-on-a-stream-that-pays-refuses",
            of[
                "state_graph-held-a-model-s-line-a-benefit-paid-less-a-premium-collected"
            ],
            AT_EACH_AMOUNT,
            missing_benefit,
            Read(held, "benefit", state="active", discount=_annual(0.04)),
            streams=paid_less_collected,
        ),
        refused_case(
            "state_graph-cashflow-a-stream-the-product-does-not-declare-refuses",
            of["state_graph-cashflow-a-benefit-at-the-end-after-a-waiting-month"],
            POOLED_PAYS,
            book,
            Read(cash, "pension"),
            refusal=("state-graph-payment", "which is no payment stream"),
        ),
        refused_case(
            "state_graph-held-a-rate-per-period-refuses",
            of["state_graph-held-a-benefit-pooled-at-a-rung-its-pattern-proves"],
            POOLED_PAYS,
            by_period,
            Read(
                held,
                "benefit",
                state="disabled",
                discount=Discount(lambda af: af.spot, lambda _row, _t: 1.0),
            ),
            refusal=("state-graph-discount-per-period", "holds a value per period"),
        ),
        refused_case(
            "state_graph-value0-a-rate-of-minus-one-refuses",
            of["state_graph-value0-a-lump-sum-at-a-rate-per-policy"],
            POOLED_PAYS,
            book,
            Read(value, "death", discount=_annual(-1.0)),
            refusal=("state-graph-discount-domain", "a rate of -1 or less"),
        ),
        movements_case(
            "state_graph-movements-every-move-into-death-counted",
            POOLED_PAYS,
            book,
        ),
        movements_case("empty-portfolio-state_graph.movements", POOLED_PAYS, empty),
        start_column_case(
            "state_graph-cashflow-each-policy-starting-where-its-status-says",
            OPEN_PAYS,
            starting,
            ("active", "disabled"),
        ),
    ]


def main() -> None:
    """Replace these cases in their bundle, each checked against the reader first."""
    cases = reserve_cases()
    for case in cases:
        failures = verify(case)
        if failures:
            msg = f"{case['id']}: the reference reader disagrees: {failures}"
            raise ValueError(msg)
    _write(BUNDLE, cases)
    for case in cases:
        said = case.get("refusal") or json.dumps(case["expected"]["values"])[:80]
        print(case["id"], "->", said)  # noqa: T201


if __name__ == "__main__":
    main()
