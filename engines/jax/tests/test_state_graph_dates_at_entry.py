# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A date fixed when a life enters a state, read on the state's cells.

Section 17 places no date exclusion on a value at entry: a claim's start date
fixed on entry, compared with a date column or differenced to a valuation date,
is an ordinary tree on the cells. Each case is run through this engine and the
core's own Polars lowering in one process, and against the lives worked out by
hand (the plain two-state recurrence, in exact fractions), so a date read as a
number shows either in the words of a refusal or in a wrong rate.
"""

from __future__ import annotations

import datetime as dt
import json
from fractions import Fraction
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

import gaspatchio_jax  # noqa: F401 -- turns on 64-bit doubles
from gaspatchio import ActuarialFrame, when
from gaspatchio._authoring import emit
from gaspatchio.engines import engine_named
from gaspatchio.engines.format import op_node_from_json
from gaspatchio.engines.protocol import FrameSink
from gaspatchio.engines.report import EngineRefusal
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.frame.lowering.polars import lower_arg
from gaspatchio.frame.lowering.rules import excel as calendar_rules
from gaspatchio.multistate import StateGraph
from gaspatchio_jax.lowerings import state_graph as lowering
from gaspatchio_jax.plan import _calls_inside, _records

if TYPE_CHECKING:
    from collections.abc import Callable

BAND = 1e-12
VALUATION = dt.date(2025, 1, 1)
CUT = dt.date(2024, 7, 1)
ONSET_1 = dt.date(2024, 1, 15)
ONSET_2 = dt.date(2024, 12, 31)

BOOK = pl.DataFrame(
    {
        "policy_id": [11, 12],
        "term_months": [4, 4],
        "months_on_claim": [2, 8],
        "val": [VALUATION, VALUATION],
        "onset": [ONSET_1, ONSET_2],
        "claim_start": [dt.date(2024, 11, 1), dt.date(2024, 5, 1)],
        "other": [dt.date(2024, 6, 1), dt.date(2025, 3, 1)],
        "flag": [True, False],
    }
)

_MONTHS_CUT = 5


def _hand(rate: Fraction, *, seeded: bool = False) -> list[Fraction]:
    """Return lives in the claim state at each boundary, by the plain recurrence.

    ``seeded`` starts every life on claim. Otherwise a life starts healthy, and
    moves on claim at 0.2 a period and out of the claim state at ``rate``.
    """
    enter = Fraction(1, 5)
    healthy, claim = Fraction(0 if seeded else 1), Fraction(1 if seeded else 0)
    lives = [claim]
    for _ in range(4):
        healthy, claim = (
            healthy * (1 - enter),
            claim * (1 - rate) + healthy * enter,
        )
        lives.append(claim)
    return lives


def _rate(*, high: bool) -> Fraction:
    """Return the rate one policy reads: 0.4 where the date test holds."""
    return Fraction(2, 5) if high else Fraction(1, 10)


def _bound(entry: Any, af: Any) -> Any:  # noqa: ANN401 -- a proxy handed through
    """Bind a value at entry to its frame, so the excel accessor can spell a call."""
    entry._parent = af  # noqa: SLF001 -- only the accessors that need a frame read it
    return entry


def _indicator(test: Any) -> Any:  # noqa: ANN401 -- a proxy handed through
    """Return 0.4 where the date test holds, and 0.1 where it does not."""
    return when(test).then(0.4).otherwise(0.1)


# What the rate reads the date at entry through, and whether the test holds for
# each policy: the first onset 2024-01-15, the second 2024-12-31.
_READS: dict[str, tuple[Callable[[Any, Any], Any], tuple[bool, bool]]] = {
    "lt literal": (lambda _af, e: _indicator(e < CUT), (True, False)),
    "gt literal": (lambda _af, e: _indicator(e > CUT), (False, True)),
    "ge a column": (lambda af, e: _indicator(e >= af.other), (False, False)),
    "eq literal": (lambda _af, e: _indicator(e == ONSET_1), (True, False)),
    "ne a column": (lambda af, e: _indicator(e != af.other), (True, True)),
    "months_between to the valuation": (
        lambda af, e: _indicator(e.date.months_between(af.val) > 6),
        (True, False),
    ),
    "months_between from the valuation": (
        lambda af, e: _indicator(af.val.date.months_between(e) < -6),
        (True, False),
    ),
    "date.offset_by": (
        lambda af, e: _indicator(
            emit.call("date.offset_by", (e._node,), af, (("duration", "3mo"),)) < CUT  # noqa: SLF001
        ),
        (True, False),
    ),
    "date.to_period": (
        lambda _af, e: _indicator(e.date.to_period("M") == dt.date(2024, 1, 1)),
        (True, False),
    ),
    "excel.days": (lambda af, e: _indicator(af.val.excel.days(e) > 200), (True, False)),
    "excel.edate": (
        lambda af, e: _indicator(_bound(e, af).excel.edate(3) < CUT),
        (True, False),
    ),
    "excel.eomonth": (
        lambda af, e: _indicator(
            _bound(e, af).excel.eomonth(0) == dt.date(2024, 1, 31)
        ),
        (True, False),
    ),
    "excel.yearfrac as the end date": (
        lambda af, e: _indicator(af.val.excel.yearfrac(e) < -0.1),
        (False, False),
    ),
    "excel.yearfrac as the start date": (
        lambda af, e: _indicator(_bound(e, af).excel.yearfrac(af.val) > 0.5),
        (True, False),
    ),
    "a when branch": (
        lambda af, e: _indicator(when(af.flag).then(e).otherwise(af.other) < CUT),
        (True, False),
    ),
}


def _model(af: Any, read: Callable[[Any, Any], Any], name: str) -> Any:  # noqa: ANN401
    """Return a frame whose exit from the claim state reads the date at entry."""
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph(name, states=["healthy", "sick", "gone"])
    g.clock("sick")
    e = g.at_entry("sick", af.onset, name="e")
    g.probability("healthy", "sick", 0.2)
    g.probability("sick", "gone", read(af, e))
    af.z = g.occupancy(af, state="sick")
    return af


def _seeded(af: Any, read: Callable[[Any, Any], Any], name: str) -> Any:  # noqa: ANN401
    """Return a frame valued on claim, the entry's date seeded from the book."""
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph(name, states=["healthy", "sick", "gone"])
    g.clock("sick")
    e = g.at_entry("sick", af.val, name="e")
    g.probability("healthy", "sick", 0.2)
    g.probability("sick", "gone", read(af, e))
    af.z = g.occupancy(
        af,
        state="sick",
        given="sick",
        time_in=af.months_on_claim,
        entry={"e": af.claim_start},
    )
    return af


def _sorted_lines(frame: pl.DataFrame) -> list[list[float]]:
    return frame.sort("policy_id")["z"].to_list()


def _bit_equal(ran: list[list[float]], polars: list[list[float]]) -> bool:
    return [[one.hex() for one in row] for row in ran] == [
        [one.hex() for one in row] for row in polars
    ]


def _artifact_and_polars(af: Any) -> tuple[dict[str, Any], list[list[float]]]:  # noqa: ANN401
    polars = _sorted_lines(af.collect())
    doc = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    return doc, polars


@pytest.mark.parametrize("label", list(_READS))
def test_a_date_at_entry_reads_as_a_date(label: str) -> None:
    """The lives agree with the hand recurrence and with Polars, to the bit."""
    read, holds = _READS[label]
    af = _model(ActuarialFrame(BOOK), read, f"date {label}")
    document, polars = _artifact_and_polars(af)
    answered = _sorted_lines(
        engine_named("jax").run(document, BOOK, FrameSink()).columns
    )
    assert _bit_equal(answered, polars)
    for row, policy_holds in zip(answered, holds, strict=True):
        expected = _hand(_rate(high=policy_holds))
        assert row == pytest.approx([float(one) for one in expected], abs=BAND)


@pytest.mark.parametrize(
    "label",
    ["lt", "months_between", "edate"],
)
def test_a_seeded_date_at_entry_reads_as_a_date(label: str) -> None:
    """A claim book's seeded start date is the date the lane reads."""
    reads: dict[str, Callable[[Any, Any], Any]] = {
        "lt": lambda _af, e: _indicator(e < dt.date(2024, 8, 1)),
        "months_between": lambda af, e: _indicator(e.date.months_between(af.val) > 6),
        "edate": lambda af, e: _indicator(_bound(e, af).excel.edate(1) < CUT),
    }
    af = _seeded(ActuarialFrame(BOOK), reads[label], f"seeded {label}")
    document, polars = _artifact_and_polars(af)
    answered = _sorted_lines(
        engine_named("jax").run(document, BOOK, FrameSink()).columns
    )
    assert _bit_equal(answered, polars)
    # 2024-11-01 is on the later side of every test and 2024-05-01 on the earlier:
    # a seeded life stays on claim, so each reads its own rate from period one.
    for row, high in zip(answered, (False, True), strict=True):
        expected = _hand(_rate(high=high), seeded=True)
        assert row == pytest.approx([float(one) for one in expected], abs=BAND)


def test_a_month_count_at_entry_moves_a_policy_date() -> None:
    """A whole number fixed at entry, moving a date, is one value on each cell."""

    def main(af: Any) -> Any:  # noqa: ANN401 -- proxies handed through
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        g = StateGraph("months", states=["healthy", "sick", "gone"])
        g.clock("sick")
        e = g.at_entry("sick", af.months_on_claim, name="e")
        g.probability("healthy", "sick", 0.2)
        g.probability(
            "sick",
            "gone",
            _indicator(af.val.excel.edate(e) > dt.date(2025, 6, 1)),
        )
        af.z = g.occupancy(af, state="sick")
        return af

    af = main(ActuarialFrame(BOOK))
    document, polars = _artifact_and_polars(af)
    answered = _sorted_lines(
        engine_named("jax").run(document, BOOK, FrameSink()).columns
    )
    assert _bit_equal(answered, polars)
    for row, policy_months in zip(answered, (2, 8), strict=True):
        expected = _hand(_rate(high=policy_months > _MONTHS_CUT))
        assert row == pytest.approx([float(one) for one in expected], abs=BAND)


def test_period_dates_at_entry_is_refused_by_name_before_the_book() -> None:
    """The axis laid inside an entry's tree refuses at inspection, not by crashing."""

    def main(af: Any) -> Any:  # noqa: ANN401 -- proxies handed through
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        g = StateGraph("axis", states=["healthy", "sick", "gone"])
        g.clock("sick")
        e = g.at_entry("sick", af.projection.period_dates(), name="e")
        g.probability("healthy", "sick", 0.2)
        g.probability("sick", "gone", _indicator(e < dt.date(2025, 3, 1)))
        af.z = g.occupancy(af, state="sick")
        return af

    af = main(ActuarialFrame(BOOK))
    document, _ = _artifact_and_polars(af)
    with pytest.raises(EngineRefusal) as refused:
        engine_named("jax").run(document, BOOK, FrameSink())
    words = str(refused.value)
    assert "the value at entry 'e' reads the projection's own axis" in words
    assert "before any book" in words
    assert "as a column on the frame" in words


def test_the_refused_axis_at_entry_has_a_move_that_works() -> None:
    """Building the dates as a column first, as the refusal says, answers Polars."""

    def main(af: Any) -> Any:  # noqa: ANN401 -- proxies handed through
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        af.when_entered = af.projection.period_dates()
        g = StateGraph("axis-column", states=["healthy", "sick", "gone"])
        g.clock("sick")
        e = g.at_entry("sick", af.when_entered, name="e")
        g.probability("healthy", "sick", 0.2)
        g.probability("sick", "gone", _indicator(e < dt.date(2025, 3, 1)))
        af.z = g.occupancy(af, state="sick")
        return af

    af = main(ActuarialFrame(BOOK))
    document, polars = _artifact_and_polars(af)
    answered = _sorted_lines(
        engine_named("jax").run(document, BOOK, FrameSink()).columns
    )
    assert _bit_equal(answered, polars)


def test_a_seeded_date_used_as_the_rate_is_refused() -> None:
    """A rate reading a value at entry a door seeds with a date moves no lives."""

    def main(af: Any) -> Any:  # noqa: ANN401 -- proxies handed through
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        g = StateGraph("seed-rate", states=["healthy", "sick", "gone"])
        g.clock("sick")
        e = g.at_entry("sick", af.months_on_claim, name="e")
        g.probability("healthy", "sick", 0.2)
        g.probability("sick", "gone", e)
        af.z = g.occupancy(
            af,
            state="sick",
            given="sick",
            time_in=af.months_on_claim,
            entry={"e": af.months_on_claim},
        )
        return af

    af = main(ActuarialFrame(BOOK))
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    records = _records(document)
    node = next(n for n in document["nodes"] if n.get("kind") == "state_graph")
    doors = [
        lowering.Door(
            record.node_id,
            call,
            {**record.read_dtypes, "months_on_claim": "date"},
        )
        for record in records.values()
        if record.expr is not None
        for call in _calls_inside(op_node_from_json(record.expr))
        if call.name in lowering.DOORS
    ]
    found = lowering.inspect_product(
        node, lowering.InspectionContext(records[node["id"]], doors)
    )
    assert any("reads a date" in finding.what for finding in found)


def test_a_datetime_entry_is_refused_by_name_at_the_book_door() -> None:
    """A date and time has no carrier here: the door says so, in the book's words."""

    def main(af: Any) -> Any:  # noqa: ANN401 -- proxies handed through
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        g = StateGraph("instant", states=["healthy", "sick", "gone"])
        g.clock("sick")
        e = g.at_entry("sick", af.stamp, name="e")
        g.probability("healthy", "sick", 0.2)
        g.probability("sick", "gone", _indicator(e < af.later))
        af.z = g.occupancy(af, state="sick")
        return af

    stamps = [dt.datetime(2024, 1, 15, 6), dt.datetime(2024, 12, 31, 6)]  # noqa: DTZ001
    book = BOOK.with_columns(
        stamp=pl.Series(stamps, dtype=pl.Datetime("us")),
        later=pl.Series(stamps[::-1], dtype=pl.Datetime("us")),
    )
    af = main(ActuarialFrame(book))
    document, _ = _artifact_and_polars(af)
    with pytest.raises(EngineRefusal) as refused:
        engine_named("jax").run(document, book, FrameSink())
    words = str(refused.value)
    assert "'stamp' as datetime" in words
    assert "this engine carries no date and time" in words


def _period_date_entry_model(
    read: Callable[[Any, Any], Any], name: str
) -> Callable[[Any], Any]:
    """Return a model whose value at entry is a per-period date column."""

    def main(af: Any) -> Any:  # noqa: ANN401 -- proxies handed through
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        af.dates = af.projection.period_dates()
        g = StateGraph(name, states=["healthy", "sick", "gone"])
        g.clock("sick")
        e = g.at_entry("sick", af.dates, name="e")
        g.probability("healthy", "sick", 0.2)
        g.probability("sick", "gone", read(af, e))
        af.z = g.occupancy(af, state="sick")
        return af

    return main


_ONE_DATE_READS: dict[str, Callable[[Any, Any], Any]] = {
    "months_between": lambda af, e: _indicator(e.date.months_between(af.val) > 1),
    "months_between, second operand": lambda af, e: _indicator(
        af.val.date.months_between(e) < -1
    ),
    "to_period": lambda _af, e: _indicator(e.date.to_period("M") < dt.date(2025, 3, 1)),
    "offset_by": lambda af, e: _indicator(
        emit.call("date.offset_by", (e._node,), af, (("duration", "1mo"),))  # noqa: SLF001
        < dt.date(2025, 3, 31)
    ),
    "excel.days": lambda af, e: _indicator(af.val.excel.days(e) < -40),
    "excel.days, under a when": lambda af, e: _indicator(
        af.val.excel.days(when(af.flag).then(e).otherwise(af.val)) < -40
    ),
}


def _operands_as_written(node: Any, ctx: Any) -> list[pl.Expr]:  # noqa: ANN401
    """Return a calendar operation's operands with no rule read over them."""
    return [lower_arg(argument, ctx)[0] for argument in node.args]


def _written_by_a_producer_without_the_rule(
    main: Callable[[Any], Any], monkeypatch: pytest.MonkeyPatch
) -> dict[str, Any]:
    """Return the document of a model this producer refuses where it is written.

    The reference engine refuses a calendar operation over a date held per
    period at the line that assigns the graph's answer, so it writes no such
    document. The format is published and another producer may write one: the
    model is built here with the rule set aside, and fails in Polars' own
    words when it is run, as it does for a producer that holds no such rule.
    """
    with monkeypatch.context() as without:
        without.setattr(calendar_rules, "_per_policy_operands", _operands_as_written)
        af = main(ActuarialFrame(BOOK))
    with pytest.raises(Exception, match="list"):
        af.collect()
    return json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )


@pytest.mark.parametrize("label", list(_ONE_DATE_READS))
def test_a_per_period_date_at_entry_read_as_one_date_is_refused(
    label: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both engines refuse it: the producer at its line, this one by the document."""
    main = _period_date_entry_model(_ONE_DATE_READS[label], f"list {label}")
    with pytest.raises(ValueError, match="the rate on 'sick' -> 'gone'") as at_the_line:
        main(ActuarialFrame(BOOK))
    assert "holds one value per period" in str(at_the_line.value)
    document = _written_by_a_producer_without_the_rule(main, monkeypatch)
    engine = engine_named("jax")
    refused = [
        one.condition or ""
        for one in engine.validate_tree(document)
        if one.status == "refused"
    ]
    assert refused
    assert "which holds a date per period" in refused[0]
    with pytest.raises(EngineRefusal) as run:
        engine.run(document, BOOK, FrameSink())
    assert refused[0] in str(run.value)


@pytest.mark.parametrize(
    "read",
    [
        lambda _af, e: _indicator(e < dt.date(2025, 3, 1)),
        lambda af, e: _indicator(af.val.excel.yearfrac(e) > 0.1),
    ],
    ids=["a comparison", "excel.yearfrac"],
)
def test_a_per_period_date_at_entry_read_period_by_period_still_answers(
    read: Callable[[Any, Any], Any],
) -> None:
    """The refused reads are the one-date ones: these stay bit-equal, the move's."""
    af = _period_date_entry_model(read, "list ok")(ActuarialFrame(BOOK))
    document, polars = _artifact_and_polars(af)
    answered = _sorted_lines(
        engine_named("jax").run(document, BOOK, FrameSink()).columns
    )
    assert _bit_equal(answered, polars)


def test_a_per_period_date_on_a_state_no_read_reaches_keeps_answering() -> None:
    """A fold never reads the state, so its rate reads nothing: the model runs."""

    def main(af: Any) -> Any:  # noqa: ANN401 -- proxies handed through
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        af.dates = af.projection.period_dates()
        g = StateGraph("unreached", states=["healthy", "sick", "cut_off", "gone"])
        g.clock("cut_off")
        e = g.at_entry("cut_off", af.dates, name="e")
        g.probability("healthy", "sick", 0.2)
        g.probability("cut_off", "gone", _indicator(e.date.months_between(af.val) > 1))
        g.probability("sick", "gone", 0.1)
        af.z = g.occupancy(af, state="sick")
        return af

    af = main(ActuarialFrame(BOOK))
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    polars = _sorted_lines(af.collect())
    engine = engine_named("jax")
    assert not [
        one for one in engine.validate_tree(document) if one.status == "refused"
    ]
    answered = _sorted_lines(engine.run(document, BOOK, FrameSink()).columns)
    assert _bit_equal(answered, polars)
    # By hand: the lives on sick, entered at 0.2 a period and left at 0.1.
    healthy, sick = Fraction(1), Fraction(0)
    expected = [sick]
    for _ in range(4):
        healthy, sick = (
            healthy * Fraction(4, 5),
            sick * Fraction(9, 10) + healthy * Fraction(1, 5),
        )
        expected.append(sick)
    assert answered[0] == pytest.approx([float(one) for one in expected], abs=BAND)


def _months_after_a_date_literal(af: Any, e: Any) -> Any:  # noqa: ANN401
    return _indicator(e.date.months_between(af.val) > 1)


def test_a_date_literal_held_per_period_at_entry_is_refused_as_one_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A when over the period, of two date literals, holds a date per period."""

    def main(af: Any) -> Any:  # noqa: ANN401 -- proxies handed through
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        g = StateGraph("literal-per-period", states=["healthy", "sick", "gone"])
        g.clock("sick")
        e = g.at_entry(
            "sick",
            when(af.month > 0).then(dt.date(2025, 2, 28)).otherwise(ONSET_1),
            name="e",
        )
        g.probability("healthy", "sick", 0.2)
        g.probability("sick", "gone", _months_after_a_date_literal(af, e))
        af.z = g.occupancy(af, state="sick")
        return af

    with pytest.raises(ValueError, match="the rate on 'sick' -> 'gone'") as at_the_line:
        main(ActuarialFrame(BOOK))
    assert "the value at entry 'e' holds one value per period" in str(at_the_line.value)
    document = _written_by_a_producer_without_the_rule(main, monkeypatch)
    engine = engine_named("jax")
    refused = [
        one.condition or ""
        for one in engine.validate_tree(document)
        if one.status == "refused"
    ]
    assert refused
    assert "which holds a date per period" in refused[0]
    with pytest.raises(EngineRefusal):
        engine.run(document, BOOK, FrameSink())


def test_a_scalar_date_literal_at_entry_still_answers() -> None:
    """A when over a per-policy flag, of two date literals, is one date a policy."""

    def main(af: Any) -> Any:  # noqa: ANN401 -- proxies handed through
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        g = StateGraph("literal-per-policy", states=["healthy", "sick", "gone"])
        g.clock("sick")
        e = g.at_entry(
            "sick",
            when(af.flag).then(ONSET_1).otherwise(ONSET_2),
            name="e",
        )
        g.probability("healthy", "sick", 0.2)
        g.probability("sick", "gone", _months_after_a_date_literal(af, e))
        af.z = g.occupancy(af, state="sick")
        return af

    af = main(ActuarialFrame(BOOK))
    document, polars = _artifact_and_polars(af)
    answered = _sorted_lines(
        engine_named("jax").run(document, BOOK, FrameSink()).columns
    )
    assert _bit_equal(answered, polars)
    # 2024-01-15 is 12 months before the valuation; 2024-12-31 is 1: only the
    # first reads the 0.4 rate.
    for row, holds in zip(answered, (True, False), strict=True):
        expected = _hand(_rate(high=holds))
        assert row == pytest.approx([float(one) for one in expected], abs=BAND)
