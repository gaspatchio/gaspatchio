# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The reference reader values ``is_in``, ``replace`` and ``cut`` written on cells.

Section 17 keeps a list out of a cell-domain tree because a literal list holds
a value per period, which no cell has. The set ``is_in`` tests against, the
two sides ``replace`` maps between and the breakpoints and labels ``cut``
bands by are lists of another kind: each is written out once, for every
period alike, and the operation still acts on one value. These products are
built by the producer, its own record is read by the kit, and each answer is
held to a hand value and to the frame's own. Every count is written out below:
a life falls ill at 1/2 a period, and the clock is the periods since.
"""

from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.multistate import StateGraph
from tests.graph.test_the_reader_values_a_state_graph import (
    _YEARS,
    _call,
    _lit,
    _payload,
    _read,
    _refusal,
    _while_in,
)

if TYPE_CHECKING:
    from collections.abc import Callable

_CONFORMANCE = Path(__file__).resolve().parents[4] / "spec/graph-artifact/conformance"
sys.path.insert(0, str(_CONFORMANCE))
from reader.shared import Column  # noqa: E402
from reference import Reader  # noqa: E402

_HAND = 1e-15
_TERM = 4
_BOOK = pl.DataFrame({"policy_id": [1], "term": [_TERM]})
_COLUMNS = {
    "Int32": "i64",
    "Int64": "i64",
    "Float64": "f64",
    "List(Int64)": "list[i64]",
    "List(Float64)": "list[f64]",
}


def _projected() -> ActuarialFrame:
    return ActuarialFrame(_BOOK.lazy()).projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term",
        frequency="monthly",
    )


def _kit_and_polars(
    frame: ActuarialFrame, line: str
) -> tuple[list[float], list[float]]:
    """Return what the kit reads off the frame's own record, and the frame's answer."""
    collected = frame.collect()
    document = json.loads(
        GraphExporter(frame).export(
            collected, profile="executable", include_source=False
        )
    )
    compilations = {
        node["expr"]["attrs"]["fingerprint"]: node["state_graph"]
        for node in document["nodes"]
        if node["kind"] == "state_graph"
    }
    assumptions = [
        entry
        if entry["kind"] not in {"schedule", "curve"}
        else {
            "kind": entry["kind"],
            "payload": entry["payload"],
            "source_sha": entry["fingerprint"],
        }
        for entry in document["assumptions"]
    ]
    inputs = {
        name: Column(_COLUMNS[str(dtype)], collected[name].to_list())
        for name, dtype in collected.schema.items()
        if str(dtype) in _COLUMNS
    }
    node = next(n for n in document["nodes"] if n["column"] == line)
    answer = Reader(inputs, assumptions, compilations).evaluate(node["expr"])
    return answer.values[0], collected[line].to_list()[0]


def _ill_lives(r0: float, r1: float, r2: float) -> list[float]:
    """Return the lives ill at 0..4, leaving at r0, r1, r2 by periods on claim.

    A cohort falls ill each period, 1/2, 1/4, 1/8, 1/16 of the book, and each
    stays by surviving the exits of the counts it has passed through.
    """
    return [
        0.0,
        1 / 2,
        1 / 4 + 1 / 2 * (1 - r0),
        1 / 8 + 1 / 4 * (1 - r0) + 1 / 2 * (1 - r0) * (1 - r1),
        1 / 16
        + 1 / 8 * (1 - r0)
        + 1 / 4 * (1 - r0) * (1 - r1)
        + 1 / 2 * (1 - r0) * (1 - r1) * (1 - r2),
    ]


def _ill_cash(p0: float, p1: float, p2: float) -> list[float]:
    """Return the benefit paid at the end of each period, by periods on claim.

    Half the ill leave each period, so at boundary t each count holds (1/2)^t,
    and the pattern each count pays is p0, p1, p2.
    """
    return [
        0.0,
        1 / 2 * p0,
        1 / 4 * (p0 + p1),
        1 / 8 * (p0 + p1 + p2),
        0.0,
    ]


def _ill_lives_unclocked(r1: float, r2: float, r3: float) -> list[float]:
    """Return the lives ill at 0..4 with no clock, leaving at r1, r2, r3 by month.

    No life is ill in month 0, so its rate is never read.
    """
    ill = [0.0, 1 / 2]
    ill.append(ill[1] * (1 - r1) + 1 / 4)
    ill.append(ill[2] * (1 - r2) + 1 / 8)
    ill.append(ill[3] * (1 - r3) + 1 / 16)
    return ill


# Each operation written over a value, and what it answers at counts 0, 1, 2:
# a rate out of a clock, the pattern a claim pays, the key a table is read at.
_RATE: dict[str, tuple[Callable[[Any], Any], tuple[float, float, float]]] = {
    "is_in": (
        lambda value: when(value.is_in([0, 3])).then(0.25).otherwise(0.0625),
        (1 / 4, 1 / 16, 1 / 16),
    ),
    "replace": (
        lambda value: value.replace({0: 4, 1: 2}) * 0.0625,
        (4 / 16, 2 / 16, 2 / 16),
    ),
    "cut": (
        lambda value: (
            when(value.cut([1], labels=["a", "b"]) == "a").then(0.25).otherwise(0.125)
        ),
        (1 / 4, 1 / 4, 1 / 8),
    ),
}
_PATTERN: dict[str, tuple[Callable[[Any], Any], tuple[float, float, float]]] = {
    "is_in": (
        lambda value: when(value.is_in([0, 3])).then(2.0).otherwise(1.0),
        (2.0, 1.0, 1.0),
    ),
    "replace": (
        lambda value: value.replace({0: 4, 1: 2}) * 1.0,
        (4.0, 2.0, 2.0),
    ),
    "cut": (
        lambda value: (
            when(value.cut([1], labels=["a", "b"]) == "a").then(2.0).otherwise(1.0)
        ),
        (2.0, 2.0, 1.0),
    ),
}
_FLAGS = Table(
    name="reader_list_operand_flags",
    source=pl.DataFrame({"flag": [0, 1], "rate": [1 / 16, 1 / 4]}),
    dimensions={"flag": "flag"},
    value="rate",
)
_NUMBERS = Table(
    name="reader_list_operand_numbers",
    source=pl.DataFrame({"number": [2, 5], "rate": [1 / 8, 1 / 4]}),
    dimensions={"number": "number"},
    value="rate",
)
_BANDS = Table(
    name="reader_list_operand_bands",
    source=pl.DataFrame({"band": ["early", "late"], "rate": [1 / 4, 1 / 8]}),
    dimensions={"band": "band"},
    value="rate",
)
_KEY: dict[str, tuple[Callable[[Any], Any], tuple[float, float, float]]] = {
    "is_in": (
        lambda value: _FLAGS.lookup(
            flag=when(value.is_in([0, 3])).then(1).otherwise(0)
        ),
        (1 / 4, 1 / 16, 1 / 16),
    ),
    "replace": (
        lambda value: _NUMBERS.lookup(number=value.replace({0: 5, 1: 5})),
        (1 / 4, 1 / 4, 1 / 8),
    ),
    "cut": (
        lambda value: _BANDS.lookup(band=value.cut([1], labels=["early", "late"])),
        (1 / 4, 1 / 4, 1 / 8),
    ),
}
# The rate each operation makes at months 1, 2, 3 of a state with no clock.
_MONTHLY_RATE: dict[str, tuple[Callable[[Any], Any], tuple[float, float, float]]] = {
    "is_in": (
        lambda value: when(value.is_in([0, 3])).then(0.25).otherwise(0.0625),
        (1 / 16, 1 / 16, 1 / 4),
    ),
    "replace": (
        lambda value: value.replace({1: 4, 3: 8}) * 0.0625,
        (4 / 16, 2 / 16, 8 / 16),
    ),
    "cut": (
        lambda value: (
            when(value.cut([1], labels=["a", "b"]) == "a").then(0.25).otherwise(0.125)
        ),
        (1 / 4, 1 / 8, 1 / 8),
    ),
}
_OPERATIONS = ["is_in", "replace", "cut"]


def _held(answer: list[float], polars: list[float], hand: list[float]) -> None:
    assert answer == pytest.approx(hand, abs=_HAND)
    assert polars == pytest.approx(hand, abs=_HAND)


@pytest.mark.parametrize("operation", _OPERATIONS)
def test_a_list_it_names_in_a_clocked_rate_is_read(operation: str) -> None:
    written, rates = _RATE[operation]
    af = _projected()
    g = StateGraph("own", states=["well", "ill", "out"])
    g.clock("ill")
    g.probability("well", "ill", 0.5)
    g.probability("ill", "out", written(g.time_in("ill")))
    af.ill_lives = g.occupancy(af, state="ill")
    _held(*_kit_and_polars(af, "ill_lives"), _ill_lives(*rates))


@pytest.mark.parametrize("operation", _OPERATIONS)
def test_a_list_it_names_in_a_clocked_pattern_is_read(operation: str) -> None:
    written, pattern = _PATTERN[operation]
    af = _projected()
    g = StateGraph("own", states=["well", "ill", "out"])
    g.clock("ill")
    g.probability("well", "ill", 0.5)
    g.probability("ill", "out", 0.5)
    g.pays(
        1.0,
        while_in="ill",
        timing="end_of_period",
        name="benefit",
        pattern=written(g.time_in("ill")),
    )
    af.benefit = g.cashflow(af, "benefit")
    _held(*_kit_and_polars(af, "benefit"), _ill_cash(*pattern))


@pytest.mark.parametrize("operation", _OPERATIONS)
def test_a_list_it_names_in_a_lookup_key_on_the_cells_is_read(operation: str) -> None:
    written, rates = _KEY[operation]
    af = _projected()
    g = StateGraph("own", states=["well", "ill", "out"])
    g.clock("ill")
    g.probability("well", "ill", 0.5)
    g.probability("ill", "out", written(g.time_in("ill")))
    af.ill_lives = g.occupancy(af, state="ill")
    _held(*_kit_and_polars(af, "ill_lives"), _ill_lives(*rates))


@pytest.mark.parametrize("operation", _OPERATIONS)
def test_a_list_it_names_in_a_rate_with_no_clock_is_read(operation: str) -> None:
    written, rates = _MONTHLY_RATE[operation]
    af = _projected()
    g = StateGraph("own", states=["well", "ill", "out"])
    g.probability("well", "ill", 0.5)
    g.probability("ill", "out", written(af.month))
    af.ill_lives = g.occupancy(af, state="ill")
    _held(*_kit_and_polars(af, "ill_lives"), _ill_lives_unclocked(*rates))


def test_a_set_it_names_keeps_a_rate_read_only_where_lives_are() -> None:
    """A rate that tests a set is still one that acts on one value (section 17.1).

    Months 1, 2 and 3 die by their rates in the table, 1/4, 1/2 and 1/8 where
    months 1 and 3 are members of the set; month 0, when no life is ill, has no
    row. Ill: 1/2, 1/2 x 3/4 + 1/4 = 5/8, 5/8 x 1/2 + 1/8 = 7/16, 7/16 x 7/8 +
    1/16 = 57/128.
    """
    table = Table(
        name="reader_list_operand_to_month_3",
        source=pl.DataFrame({"m": [1, 2, 3], "rate": [1 / 4, 1 / 2, 1 / 8]}),
        dimensions={"m": "m"},
        value="rate",
    )
    af = _projected()
    g = StateGraph("own", states=["well", "ill", "out"])
    g.probability("well", "ill", 0.5)
    g.probability(
        "ill",
        "out",
        when(af.month.is_in([1, 3]))
        .then(table.lookup(m=af.month))
        .otherwise(table.lookup(m=af.month)),
    )
    af.ill_lives = g.occupancy(af, state="ill")
    _held(
        *_kit_and_polars(af, "ill_lives"),
        [0.0, 1 / 2, 5 / 8, 7 / 16, 57 / 128],
    )


# --- what a clock still refuses ---------------------------------------------


_THREE = {"op": "lit", "values": [1, 2, 3]}
_ON_CLAIM = {"op": "time_in", "state": "disabled"}


def _call_of(name: str, *args: dict[str, Any], **attrs: object) -> dict[str, Any]:
    return {"op": "call", "name": name, "args": list(args), "attrs": attrs}


def _clocked_rate(tree: dict[str, Any]) -> dict[str, Any]:
    return _payload(
        [
            ("active", "dead", _lit(0.25)),
            ("active", "disabled", _lit(0.25)),
            ("disabled", "dead", tree),
        ],
        [_while_in("benefit", "disabled", "end_of_period")],
        clocks={"disabled": None},
    )


_CALL = _call("state_graph.cashflow", "benefit", "active")


@pytest.mark.parametrize(
    "tree",
    [
        _call_of("is_in", _THREE, {"op": "lit", "values": [1]}, nulls_equal=False),
        _call_of("replace", _THREE, _THREE, _THREE),
        _call_of(
            "cut",
            _THREE,
            {"op": "lit", "values": [2]},
            {"op": "lit", "values": ["a", "b"]},
            left_closed=False,
            include_breaks=False,
        ),
        _call_of(
            "cut",
            _ON_CLAIM,
            {"op": "lit", "values": [2]},
            left_closed=False,
            include_breaks=False,
        ),
        _call_of(
            "is_in",
            _ON_CLAIM,
            {"op": "binop", "kind": "add", "left": _THREE, "right": _THREE},
            nulls_equal=False,
        ),
        _call_of("clip", _ON_CLAIM, _THREE, _lit(1.0), bounds="both"),
        _call_of("fill_null", _ON_CLAIM, _THREE),
    ],
    ids=[
        "the-value-is_in-tests",
        "the-value-replace-maps",
        "the-value-cut-bands",
        "a-cut-with-no-labels",
        "arithmetic-on-a-set",
        "clip-against-a-list",
        "fill_null-with-a-list",
    ],
)
def test_a_list_that_holds_values_stays_refused_on_a_cell(tree: dict[str, Any]) -> None:
    """A literal list is a value per period wherever the operation does not name it."""
    assert _refusal(_clocked_rate(tree), _YEARS, _CALL) == "state-graph-cell-domain"


_ONE = {"op": "lit", "values": [1]}
_HALF = {"op": "lit", "values": [0.5]}
_TWO_LABELS = {"op": "lit", "values": ["a", "b"]}
_LISTED_COLUMNS = {
    **_YEARS,
    "breaks": Column("list[i64]", [[1, 1, 1]]),
    "labels": Column("list[str]", [["a", "a", "b"]]),
    "old": Column("list[i64]", [[0, 1, 2]]),
    "new": Column("list[i64]", [[5, 6, 7]]),
    "members": Column("list[i64]", [[0, 1, 2]]),
}
_BREAKS_COLUMN = {"op": "col", "name": "breaks"}
_LABELS_COLUMN = {"op": "col", "name": "labels"}
_OLD_COLUMN = {"op": "col", "name": "old"}
_NEW_COLUMN = {"op": "col", "name": "new"}
_CUT_ATTRS: dict[str, object] = {"left_closed": False, "include_breaks": False}


@pytest.mark.parametrize(
    "tree",
    [
        _call_of("cut", _ON_CLAIM, _BREAKS_COLUMN, _TWO_LABELS, **_CUT_ATTRS),
        _call_of("cut", _ON_CLAIM, _BREAKS_COLUMN, _LABELS_COLUMN, **_CUT_ATTRS),
        _call_of("cut", _ON_CLAIM, _ONE, _LABELS_COLUMN, **_CUT_ATTRS),
        _call_of(
            "cut", _ON_CLAIM, _ONE, _TWO_LABELS, left_closed=False, include_breaks=True
        ),
        _call_of("cut", _ON_CLAIM, _ONE, {"op": "lit", "values": ["a"]}, **_CUT_ATTRS),
        _call_of(
            "cut",
            _ON_CLAIM,
            _ONE,
            {"op": "lit", "values": ["a", "b", "c"]},
            **_CUT_ATTRS,
        ),
        _call_of("cut", _ON_CLAIM, _ONE, _TWO_LABELS, include_breaks=False),
        _call_of("cut", _ON_CLAIM, _TWO_LABELS, _TWO_LABELS, **_CUT_ATTRS),
        _call_of("cut", _ON_CLAIM, _ONE, _ONE, **_CUT_ATTRS),
        _call_of("replace", _ON_CLAIM, _THREE, {"op": "lit", "values": [5]}),
        _call_of("replace", _ON_CLAIM, _OLD_COLUMN, _THREE),
        _call_of("replace", _ON_CLAIM, _OLD_COLUMN, _lit(5)),
        _call_of("replace", _ON_CLAIM, _OLD_COLUMN, _NEW_COLUMN),
        _call_of("replace", _ON_CLAIM, _THREE, _NEW_COLUMN),
        _call_of("is_in", _ON_CLAIM, _ONE),
    ],
    ids=[
        "cut-breaks-a-column",
        "cut-breaks-and-labels-columns",
        "cut-labels-a-column",
        "cut-include_breaks-true",
        "cut-too-few-labels",
        "cut-too-many-labels",
        "cut-left_closed-missing",
        "cut-breaks-of-text",
        "cut-labels-of-numbers",
        "replace-sides-unequal",
        "replace-old-a-column",
        "replace-old-a-column-one-new-value",
        "replace-both-sides-columns",
        "replace-new-a-column",
        "is_in-nulls_equal-missing",
    ],
)
def test_a_list_operand_of_the_wrong_form_is_refused_on_a_cell(
    tree: dict[str, Any],
) -> None:
    """Each operand a clause writes as a literal must be that literal, and fit.

    A band needs one more label than it has breakpoints, a mapping as many new
    values as old, and neither reads a column for them; ``include_breaks``
    answers a shape no cell holds.
    """
    assert (
        _refusal(_clocked_rate(tree), _LISTED_COLUMNS, _CALL)
        == "state-graph-cell-domain"
    )


@pytest.mark.parametrize(
    ("tree", "hand"),
    [
        (
            _call_of("replace", _ON_CLAIM, _THREE, _lit(0.5)),
            1 / 4 * (1 - 0) + 1 / 8,
        ),
        (
            _call_of("replace", _ON_CLAIM, {"op": "lit", "values": [0]}, _HALF),
            1 / 4 * (1 - 1 / 2) + 1 / 8,
        ),
    ],
    ids=["one-new-value", "sides-of-one"],
)
def test_a_mapping_of_the_right_form_is_read_on_a_cell(
    tree: dict[str, Any], hand: float
) -> None:
    """The benefit paid at t=2 is the disabled at t=2, the rate of count 0 applied.

    A quarter of the book falls ill in the first year and an eighth in the
    second. Count 0 is not among 1, 2, 3, so it stays 0 and nobody leaves; mapped
    to 0.5, half of them do.
    """
    inputs = {"num_proj_months": Column("i64", [4])}
    assert _read(_clocked_rate(tree), inputs, _CALL).values[0][2] == pytest.approx(
        hand, abs=_HAND
    )


def test_a_set_column_not_the_projection_s_length_stays_refused_on_a_cell() -> None:
    """A set that varies by policy is not a list the formula names.

    The producer refuses it where the rate is written, and the kit reads such a
    column by the period it is at, so a set of another length than the projection
    is refused there too.
    """
    book = pl.DataFrame({"policy_id": [1], "term": [_TERM], "members": [[0, 3]]})
    af = ActuarialFrame(book.lazy()).projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term",
        frequency="monthly",
    )
    g = StateGraph("own", states=["well", "ill", "out"])
    g.clock("ill")
    g.probability("well", "ill", 0.5)
    g.probability(
        "ill",
        "out",
        when(g.time_in("ill").is_in(af.members)).then(0.25).otherwise(0.0625),
    )
    with pytest.raises(ValueError, match="a set written into the formula"):
        af.ill_lives = g.occupancy(af, state="ill")
    tree = _call_of(
        "is_in", _ON_CLAIM, {"op": "col", "name": "members"}, nulls_equal=False
    )
    inputs = {**_YEARS, "members": Column("list[i64]", [[0, 3]])}
    rate = {
        "op": "when_then",
        "cond": tree,
        "then": _lit(0.25),
        "otherwise": _lit(0.0625),
    }
    assert _refusal(_clocked_rate(rate), inputs, _CALL) == "state-graph-period-count"
