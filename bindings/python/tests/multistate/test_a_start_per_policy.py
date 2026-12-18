# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A start per policy: ``given=`` a column, ``starts=`` the states it may name.

A book holds lives active at valuation beside claims already open, so a line
values each policy from the state its own column names. Each listed start is
valued by its own fold and each policy reads its own start's answer, so the
column form answers exactly what the ``when()`` workaround it replaces
answered: every start read for every policy, and the status picking one.

The record carries the start column and the listed starts as the call's first
two operands, then the seeds, and never a ``given`` attribute (section 17.1):
a reader that finds no ``given`` and does not read the start operand must
refuse the file rather than value every policy from one state. A start the
line does not list, a missing one, and a clocked start with no seed are
refused when the plan runs, with how many policies hold them; the rest are
refused when the line is written.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

import polars as pl
import pytest

import gaspatchio
from gaspatchio import ActuarialFrame
from gaspatchio._semantic.ir import Call, Col, Lit
from gaspatchio.errors import ValidationError
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.graph.op_json import op_node_from_json, op_node_to_json
from gaspatchio.frame.lowering.rules.state_graph import _valuations
from gaspatchio.runner import load_model_from_path

if TYPE_CHECKING:
    from collections.abc import Callable

    from gaspatchio.multistate import StateGraph

TUTORIAL = Path(gaspatchio.__file__).parent / "tutorials/patterns/disability-income"
STARTS = ["active", "disabled"]
DISCOUNT = 0.04


@pytest.fixture(scope="module")
def book() -> pl.DataFrame:
    return pl.read_parquet(TUTORIAL / "model_points.parquet")


def _product(book: pl.DataFrame) -> tuple[ActuarialFrame, StateGraph]:
    """Return the reserves step's frame and product: it reads a start per policy."""
    model = load_model_from_path(TUTORIAL / "05_reserves.py", "model")
    return model(ActuarialFrame(book))


def _start(af: ActuarialFrame, **changed: object) -> dict[str, object]:
    passed: dict[str, object] = {
        "given": af.status,
        "starts": STARTS,
        "time_in": af.months_on_claim,
        "entry": {"age_at_claim": af.age_at_claim},
    }
    passed.update(changed)
    return {key: value for key, value in passed.items() if value is not None}


def _calls(af: ActuarialFrame) -> dict[str, list[Call]]:
    """Return each column's state graph calls, as its record carries them."""
    found: dict[str, list[Call]] = {}

    def walk(node: object, into: list[Call]) -> None:
        if isinstance(node, Call):
            if node.name.startswith("state_graph."):
                into.append(node)
                return
            for arg in node.args:
                walk(arg, into)
            return
        for name in ("left", "right", "operand", "cond", "then", "otherwise"):
            child = getattr(node, name, None)
            if child is not None:
                walk(child, into)
        for branch in getattr(node, "branches", ()) or ():
            for part in branch:
                walk(part, into)

    for record in af._calculation_records():  # noqa: SLF001 -- the frame's own log
        calls: list[Call] = []
        walk(record.node, calls)
        if calls:
            found[record.column] = calls
    return found


# --- the answers ------------------------------------------------------------


def test_each_door_answers_what_reading_every_start_and_picking_answered(
    book: pl.DataFrame,
) -> None:
    af, g = _product(book)
    seeds = {"time_in": af.months_on_claim, "entry": {"age_at_claim": af.age_at_claim}}
    picked: dict[str, Callable[..., object]] = {
        "on_claim": lambda **kw: g.occupancy(af, state="disabled", **kw),
        "benefit_outgo": lambda **kw: g.cashflow(af, "benefit", **kw),
        "dlr": lambda **kw: g.held_reserve(
            af, state="disabled", discount=DISCOUNT, **kw
        ),
    }
    for name, door in picked.items():
        setattr(af, f"{name}_new", door())
        setattr(af, f"{name}_open", door(given="disabled", **seeds))
    af.value_new = g.reserve(af, given="active", discount=DISCOUNT)
    af.value_open = g.reserve(af, given="disabled", discount=DISCOUNT, **seeds)
    af.value = g.reserve(af, discount=DISCOUNT, **_start(af))
    out = af.collect()
    is_open = out["status"] == "disabled"
    for name in (*picked, "value"):
        workaround = pl.select(
            pl.when(pl.lit(is_open))
            .then(pl.lit(out[f"{name}_open"]))
            .otherwise(pl.lit(out[f"{name}_new"]))
        ).to_series()
        assert out[name].equals(workaround.alias(name)), name


def test_a_policy_starting_with_no_clock_takes_no_seed(book: pl.DataFrame) -> None:
    unseeded = book.with_columns(
        pl.when(pl.col("status") == "active")
        .then(None)
        .otherwise(pl.col(name))
        .alias(name)
        for name in ("months_on_claim", "age_at_claim")
    )
    out = _product(unseeded)[0].collect()
    expected = _product(book)[0].collect()
    for name in ("on_claim", "benefit_outgo", "dlr", "alr"):
        assert out[name].equals(expected[name]), name


def test_the_grid_lays_out_the_policy_s_own_start(book: pl.DataFrame) -> None:
    claim = book.filter(pl.col("status") == "disabled").head(1)
    af, g = _product(claim)
    grid = g.grid(af, of="dlr")
    assert grid.filter(pl.col("from_start"))["state"].unique().to_list() == ["disabled"]


# --- the record -------------------------------------------------------------


def test_a_start_column_writes_no_given_attribute_on_any_door(
    book: pl.DataFrame,
) -> None:
    af = _product(book)[0]
    calls = _calls(af)
    expected_args = (
        Col("status"),
        Lit(("active", "disabled")),
        Col("months_on_claim"),
        Col("age_at_claim"),
    )
    doors = {
        "on_claim": "state_graph.occupancy",
        "benefit_outgo": "state_graph.cashflow",
        "dlr": "state_graph.held",
    }
    for column, identifier in doors.items():
        for call in calls[column]:
            assert call.name == identifier
            assert all(key != "given" for key, _ in call.attrs), column
            assert call.args[: len(expected_args)] == expected_args, column


def _given_beside_the_list(call: Call) -> Call:
    return Call(call.name, call.args, (*call.attrs, ("given", "active")))


def _a_start_naming_no_state(call: Call) -> Call:
    return Call(
        call.name,
        (call.args[0], Lit(("active", "nowhere")), *call.args[2:]),
        call.attrs,
    )


def _a_start_listed_twice(call: Call) -> Call:
    return Call(
        call.name, (call.args[0], Lit(("active", "active")), *call.args[2:]), call.attrs
    )


def _no_list_of_starts(call: Call) -> Call:
    return Call(call.name, (call.args[0], *call.args[2:]), call.attrs)


HAND_WRITTEN: dict[str, tuple[Callable[[Call], Call], str]] = {
    "given-beside-the-list": (_given_beside_the_list, "carries the list of starts"),
    "a-start-naming-no-state": (_a_start_naming_no_state, "not each a state"),
    "a-start-listed-twice": (_a_start_listed_twice, "not each a state"),
    "no-list-of-starts": (_no_list_of_starts, "no list of starts"),
}


@pytest.mark.parametrize("edit", sorted(HAND_WRITTEN))
def test_a_start_written_by_hand_is_refused_when_the_plan_is_laid(
    book: pl.DataFrame, edit: str
) -> None:
    """A sealed record can still carry a start no door writes: the rule refuses it.

    Both forms at once, a list naming no state or one state twice, and no
    list at all, each refused before any policy is valued from a start the
    line did not mean.
    """
    af = _product(book)[0]
    written = _calls(af)["on_claim"][0]
    edited = HAND_WRITTEN[edit][0](written)
    attrs = dict(edited.attrs)
    run = (str(attrs["fingerprint"]), str(attrs["schedule"]), str(attrs["bases"]))

    with pytest.raises(ValueError, match=HAND_WRITTEN[edit][1]) as refused:
        _valuations(edited, run)
    assert "not written by g.occupancy" in str(refused.value), str(refused.value)


@pytest.mark.parametrize(
    ("edit", "said"),
    [
        (_given_beside_the_list, "carrying a list of starts"),
        (_a_start_naming_no_state, "are not each a state of the product it reads"),
        (_a_start_listed_twice, "are not each a state of the product it reads"),
        (_no_list_of_starts, "no given and no list of starts"),
    ],
    ids=list(HAND_WRITTEN),
)
def test_validate_finds_a_start_written_by_hand(
    book: pl.DataFrame, edit: Callable[[Call], Call], said: str
) -> None:
    """The validator reads each read's start off the file, as section 17.1 writes it.

    It holds every read without valuing anything, so a file carrying a start
    no door writes is refused at validation, not first at a replay.
    """
    af, _ = _product(book)
    document = json.loads(GraphExporter(af).export(af.collect(), profile="executable"))
    node = next(
        one
        for one in document["nodes"]
        if (one.get("expr") or {}).get("name") == "state_graph.occupancy"
    )
    node["expr"] = op_node_to_json(edit(op_node_from_json(node["expr"])))
    messages = [
        finding.message
        for finding in validate_artifact(document).findings
        if finding.section == "semantic" and finding.severity == "error"
    ]
    assert any(said in message and "section 17.1" in message for message in messages), (
        messages
    )


def test_one_start_for_every_policy_is_recorded_as_before(book: pl.DataFrame) -> None:
    af, g = _product(book)
    af.one = g.occupancy(af, state="disabled", given="active")
    (call,) = _calls(af)["one"]
    assert ("given", "active") in call.attrs
    assert call.args == ()


# --- refused when the line is written ----------------------------------------


@pytest.mark.parametrize(
    ("changed", "words"),
    [
        (
            {"starts": None},
            "reads each policy's start from a column, so it needs starts= listing "
            "the states a policy may start in -- each is valued on its own. Add "
            "starts=[...], such as starts=['active', 'disabled'].",
        ),
        (
            {"starts": ["active", "disabld"]},
            "starts= names 'disabld', which is no state of StateGraph "
            "'disability_income' — did you mean 'disabled'? Its states are "
            "'active', 'disabled', 'exited'.",
        ),
        (
            {"starts": ["active", "disabled", "active"]},
            "starts= lists 'active' twice. List each state once.",
        ),
        (
            {"time_in": None},
            "starts= lists 'disabled', which has a clock, so a policy starting "
            "there starts some periods into the state with the values fixed when "
            "it entered -- a claim already open at valuation. Missing: time_in= "
            "(the periods each life has already spent in 'disabled').",
        ),
    ],
    ids=["no-starts", "unknown", "twice", "no-time-in"],
)
def test_a_start_list_is_refused_when_written(
    book: pl.DataFrame, changed: dict[str, object], words: str
) -> None:
    af, g = _product(book)
    with pytest.raises(ValidationError, match=re.escape(words)):
        af.x = g.occupancy(af, state="disabled", **_start(af, **changed))


def test_starts_without_a_column_is_refused(book: pl.DataFrame) -> None:
    af, g = _product(book)
    words = (
        "g.occupancy(starts=['active', 'disabled']) lists the states a policy may "
        "start in, which is read only with given= a column of each policy's "
        'start. Pass given=af["<column>"], or drop starts= and name one state, '
        "given='active'."
    )
    with pytest.raises(ValidationError, match=re.escape(words)):
        af.x = g.occupancy(af, state="disabled", starts=STARTS)


def test_a_start_column_that_is_not_text_is_refused(book: pl.DataFrame) -> None:
    af, g = _product(book)
    words = (
        "given=af.months_on_claim holds Int64, but a start is named by its state: "
        "text, or a categorical or enum of the states 'active', 'disabled', "
        "'exited'. Map the column to the state names before valuing the product."
    )
    with pytest.raises(ValidationError, match=re.escape(words)):
        af.x = g.occupancy(af, state="disabled", **_start(af, given=af.months_on_claim))


# --- refused when the plan runs, with the count -----------------------------


def _refused(book: pl.DataFrame, words: str) -> None:
    with pytest.raises(pl.exceptions.ComputeError, match=re.escape(words)):
        _product(book)[0].collect()


def test_a_start_the_line_does_not_list_is_refused_with_its_count(
    book: pl.DataFrame,
) -> None:
    lapsed = book.with_columns(
        pl.when(pl.int_range(pl.len()) < 3)
        .then(pl.lit("exited"))
        .otherwise(pl.col("status"))
        .alias("status")
    )
    _refused(
        lapsed,
        "starts=['active', 'disabled'] does not list 'exited', which 3 policies "
        "start in: list it in starts=, or correct the book.\n"
        "The policies it refuses include every one holding af.status='exited'; "
        "filter the frame on those values to find them.",
    )


def test_a_start_naming_no_state_is_refused_with_its_count(book: pl.DataFrame) -> None:
    typo = book.with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit("disabld"))
        .otherwise(pl.col("status"))
        .alias("status")
    )
    _refused(
        typo,
        "1 policy starts in 'disabld', which is no state of StateGraph "
        "'disability_income' — did you mean 'disabled'?",
    )


def test_a_missing_start_is_refused_with_its_count(book: pl.DataFrame) -> None:
    missing = book.with_columns(
        pl.when(pl.int_range(pl.len()) < 2)
        .then(None)
        .otherwise(pl.col("status"))
        .alias("status")
    )
    _refused(
        missing,
        "2 policies have no start in given=af.status: every policy starts in one "
        "of starts=['active', 'disabled']. Fill the column, or filter those "
        "policies out first.\n"
        "The policies it refuses include every one holding af.status=null; "
        "filter the frame on those values to find them.",
    )


@pytest.mark.parametrize(
    ("column", "words"),
    [
        (
            "months_on_claim",
            "4 policies starting in 'disabled' have no time_in= (the periods "
            "already spent in 'disabled'): a policy starting in a clocked state "
            "needs one. Fill the column for those policies.\n"
            "The policies it refuses include every one holding "
            "af.status='disabled' and time_in=null (as passed with time_in=); "
            "filter the frame on those values to find them.",
        ),
        (
            "age_at_claim",
            "4 policies starting in 'disabled' have no entry= 'age_at_claim' "
            "(fixed on entry to 'disabled'): a policy starting in a clocked state "
            "needs one. Fill the column for those policies.\n"
            "The policies it refuses include every one holding "
            "af.status='disabled' and entry={'age_at_claim': null} (as passed "
            "with entry=); filter the frame on those values to find them.",
        ),
    ],
    ids=["time-in", "entry"],
)
def test_a_clocked_start_with_no_seed_is_refused_with_its_count(
    book: pl.DataFrame, column: str, words: str
) -> None:
    unseeded = book.with_columns(
        pl.when(pl.col("status") == "disabled")
        .then(None)
        .otherwise(pl.col(column))
        .alias(column)
    )
    _refused(unseeded, words)
