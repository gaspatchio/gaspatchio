# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Published synthetic vectors exercise the producer and a standalone reader."""

from __future__ import annotations

import builtins
import hashlib
import importlib
import json
import math
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, cast
from zipfile import ZipFile

import jsonschema
import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape
from gaspatchio._dtypes import UnmappedDtypeError, neutral_dtype
from gaspatchio._semantic.ir import BinOp
from gaspatchio.assumptions import Table
from gaspatchio.column import ExpressionProxy
from gaspatchio.column.condition_expression import ConditionExpression
from gaspatchio.curves import Curve
from gaspatchio.curves._curve import Curve as RuntimeCurve
from gaspatchio.errors import ValidationError
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.graph.fingerprint import formulas_tree
from gaspatchio.frame.graph.op_json import (
    op_node_from_json,
    op_node_to_json,
    payload_tree_from_json,
)
from gaspatchio.frame.lowering import artefacts
from gaspatchio.frame.lowering.artefacts import (
    register_curve,
    register_schedule,
    register_table,
)
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate.graph import WILDCARD
from gaspatchio.rollforward import RollforwardBuilder, compile_rollforward
from gaspatchio.rollforward._canonical import compiled_identity
from gaspatchio.schedule import Schedule
from gaspatchio.schedule._schedule import Schedule as RuntimeSchedule

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

_ROOT = Path(__file__).resolve().parents[4]
_VECTORS = _ROOT / "bindings/python/gaspatchio/schemas/vectors"
_REFERENCE = _ROOT / "spec/graph-artifact/conformance/reference.py"
_IDENTITY = _REFERENCE.with_name("identity.py")
_CORPUS = _VECTORS.parent / "conformance/corpus.json"


# What reads, in a reviewed-boundary sentence, as a claim about nulls. Matches
# "null", "nulls" and "nullable", which are the three spellings the checklist
# uses, and nothing else -- a claim worded some other way is not caught, so
# this is a floor under the evidence rather than a proof of completeness.
_A_NULL_BOUNDARY = re.compile(r"\bnull", re.IGNORECASE)


def _cases() -> Iterator[dict[str, Any]]:
    for path in sorted(_VECTORS.glob("*.json")):
        bundle = json.loads(path.read_text())
        yield from bundle["cases"]


def _carries_a_null(value: object) -> bool:
    """Return True when ``value`` is a null or holds one at any depth."""
    if value is None:
        return True
    return isinstance(value, list) and any(_carries_a_null(item) for item in value)


def _inputs_carry_a_null(case: dict[str, Any]) -> bool:
    """Return True when any input column of ``case`` carries a null value."""
    return any(_carries_a_null(column["values"]) for column in case["inputs"].values())


def _decode(value: object) -> object:
    if isinstance(value, list):
        return [_decode(item) for item in value]
    if isinstance(value, dict) and set(value) == {"nonfinite"}:
        return {"nan": math.nan, "+inf": math.inf, "-inf": -math.inf}[
            value["nonfinite"]
        ]
    return value


# The input-only dtype names the envelope added for the conversion clauses:
# the storage types a column arrives in that section 10 has no name for, and
# that a conversion is the door out of. They appear on inputs and never on an
# expected result, which is why they are listed apart from the five above.
_ARRIVING_FROM_OUTSIDE: Final[frozenset[str]] = frozenset(
    {"u64", "i128", "u128", "categorical", "duration"}
)


def _dtype(name: str) -> pl.DataType | type[pl.DataType]:
    if name.startswith("list["):
        return pl.List(_dtype(name[5:-1]))
    if name.startswith("array["):
        element, _, width = name[len("array[") : -1].rpartition(",")
        return pl.Array(_dtype(element), int(width))
    return {
        "i64": pl.Int64,
        "f64": pl.Float64,
        "bool": pl.Boolean,
        "str": pl.String,
        "date": pl.Date,
        "u64": pl.UInt64,
        "i128": pl.Int128,
        "u128": pl.UInt128,
        "categorical": pl.Categorical,
        # A whole number of microseconds per value (the envelope's input-only name).
        "duration": pl.Duration("us"),
    }[name]


def _arrives_from_outside(dtype: str) -> bool:
    """Return whether an input column's type is one section 10 cannot name."""
    return dtype in _ARRIVING_FROM_OUTSIDE or dtype.startswith("array[")


def _date_values(value: object) -> object:
    if isinstance(value, list):
        return [_date_values(item) for item in value]
    return date.fromisoformat(value) if isinstance(value, str) else value


def _schedule(payload: dict[str, Any]) -> Schedule:
    if payload["kind"] == "fixed_step":
        return Schedule.fixed_step(
            n_periods=payload["n_periods"],
            step_years=payload.get("step_years"),
            steps_per_year=payload.get("steps_per_year"),
        )
    if payload["kind"] == "from_inception":
        return Schedule.from_inception(
            inception_column=payload["inception_column"],
            n_periods=payload["n_periods"],
            frequency=payload["frequency"],
        )
    if payload.get("until_kind") == "maximum_age":
        return Schedule._to_maximum_age(  # noqa: SLF001 -- how projection.set builds it
            start_date=date.fromisoformat(payload["start_date"]),
            frequency=payload["frequency"],
            issue_age_column=payload["issue_age_column"],
            maximum_age=payload.get("maximum_age"),
            until_value_column=payload.get("until_value_column"),
        )
    if payload["kind"] == "per_policy_grid":
        return Schedule.from_per_policy_grid(
            start_date=date.fromisoformat(payload["start_date"]),
            frequency=payload["frequency"],
            until_kind=payload["until_kind"],
            until_value_column=payload["until_value_column"],
        )
    return Schedule.from_calendar_grid(
        start_date=date.fromisoformat(payload["start_date"]),
        n_periods=payload["n_periods"],
        frequency=payload["frequency"],
        anchor=payload["anchor"],
    )


def _register_assumptions(case: dict[str, Any]) -> None:
    for assumption in case.get("assumptions", []):
        payload = assumption["payload"]
        if assumption["kind"] == "schedule":
            schedule = _schedule(payload)
            # Public stubs currently redeclare these runtime classes.
            assert isinstance(schedule, RuntimeSchedule)
            assert schedule.canonical_form() == payload
            assert register_schedule(schedule) == assumption["source_sha"]
        elif assumption["kind"] == "table":
            source = pl.DataFrame(
                payload["rows"],
                schema=[
                    (column["name"], _dtype(column["dtype"]))
                    for column in payload["columns"]
                ],
                orient="row",
            )
            table = Table(
                name=assumption["name"],
                source=source,
                dimensions={name: name for name in payload["dimensions"]},
                value=payload["value"],
                storage_mode=case.get("producer_setup", {}).get(
                    "table_storage", "auto"
                ),
            )
            assert register_table(table) == assumption["fingerprint"]
        else:
            curve = Curve.from_zero_rates(
                tenors=payload["tenors"],
                rates=payload["rates"],
                interpolation=payload["interpolation"],
            )
            assert isinstance(curve, RuntimeCurve)
            assert curve.canonical_form() == payload
            assert register_curve(curve) == assumption["source_sha"]


def _register_compilation(case: dict[str, Any], frame: ActuarialFrame) -> None:
    build = case.get("producer_build")
    if build is None:
        return
    builder = RollforwardBuilder(
        # A state opens at a named column, or at one number for every policy.
        states={
            name: frame[opening] if isinstance(opening, str) else opening
            for name, opening in build["states"].items()
        },
        schedule=_schedule(build["schedule"]),
        track_increments=build["track_increments"],
    )
    for step in build["steps"]:
        target = builder[step["state"]]
        if step["method"] == "add":
            target.add(frame[step["operand"]], label=step["label"])
        elif step["method"] == "subtract":
            target.subtract(frame[step["operand"]], label=step["label"])
        elif step["method"] == "grow":
            target.grow(frame[step["operand"]], label=step["label"])
        else:
            assert step["method"] == "charge"
            target.charge(frame[step["operand"]], label=step["label"])
    compiled = compile_rollforward(builder)
    assert compiled.fingerprint() == case["expr"]["attrs"]["fingerprint"]
    # Emitting the extraction files the compilation with the replay registry.
    attrs = case["expr"]["attrs"]
    if case["expr"]["name"] == "rollforward.increment":
        compiled.increment_for(attrs["label"])
    elif case["expr"]["name"] == "rollforward.struct":
        compiled.plugin_expr()
    else:
        compiled.expr_for(attrs["state"])


def _recorded_door(case: dict[str, Any], frame: ActuarialFrame) -> ActuarialFrame:
    setup = case["producer_setup"]
    if setup["kind"] == "projection_set" and "start_date" not in setup:
        return frame.projection.set(
            n_periods=setup["n_periods"],
            step_years=setup.get("step_years"),
            steps_per_year=setup.get("steps_per_year"),
        )
    if setup["kind"] == "projection_set":
        return frame.projection.set(
            start_date=date.fromisoformat(setup["start_date"]),
            n_periods=setup["n_periods"],
            frequency=setup["frequency"],
        )
    return frame.join(
        pl.DataFrame(setup["right"]),
        on=setup["on"],
        how=setup["how"],
        on_missing=setup.get("on_missing", "raise"),
    )


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


# The columns a projection stamps. A state-graph case carries them among its
# inputs, for the reader, which reads the horizon from the column
# ``time_axis.periods`` names; the producer lays them again from
# ``producer_setup``, and ``projection.set`` refuses a frame holding ``month``.
_STAMPED: Final = ("month", "num_proj_months")


def _declared_product(payload: dict[str, Any]) -> StateGraph:
    """Declare the product a ``state_graph`` payload carries, as a model declares one.

    Clocks first, then each value fixed on entry in the payload's order, then
    each move, then each payment stream, so every tree meets the leaves it
    reads already declared. A payload whose clocked rate breaks the one-value
    rule is refused here, by the declaration's own check, as a model writing
    it would be.
    """

    def tree(written: dict[str, Any]) -> ExpressionProxy:
        return ExpressionProxy._from_node(payload_tree_from_json(written), None)  # noqa: SLF001

    graph = StateGraph(payload["name"], states=payload["states"])
    for state, clock in payload["clocks"].items():
        graph.clock(state, ultimate_after=clock["ultimate_after"])
    for entry in payload["entries"]:
        graph.at_entry(entry["state"], tree(entry["expr"]), name=entry["name"])
    for move in payload["transitions"]:
        if "intensity" in move:
            graph.intensity(move["from"], move["to"], tree(move["intensity"]))
        else:
            graph.probability(move["from"], move["to"], tree(move["probability"]))
    for payment in payload["payments"]:
        _declare_payment(graph, payment, tree)
    return graph


def _declare_payment(
    graph: StateGraph,
    payment: dict[str, Any],
    tree: Callable[[dict[str, Any]], ExpressionProxy],
) -> None:
    """Declare one stream as a model writes it, at an amount of 1.

    The payload carries no amount (section 17): a line's amount multiplies the
    stream's read outside the call a case publishes, so the stream is declared
    at 1. A stream on several moves into one state is a model's
    ``on=("*", state)``, which the payload writes as each move into it.
    """
    declare = graph.pays if payment["sign"] == 1 else graph.collects
    pattern = None if payment["pattern"] is None else tree(payment["pattern"])
    if "while_in" in payment:
        declare(
            1.0,
            while_in=payment["while_in"],
            timing=payment["timing"],
            name=payment["name"],
            pattern=pattern,
        )
        return
    moves = [(move["from"], move["to"]) for move in payment["on"]]
    entered = {dst for _, dst in moves}
    assert len(entered) == 1, "a stream on several moves is every move into one state"
    on = moves[0] if len(moves) == 1 else (WILDCARD, entered.pop())
    declare(
        1.0,
        on=on,
        timing=payment["timing"],
        name=payment["name"],
        pattern=pattern,
    )


# The reads of a product's payments, one stream at an amount of 1 each, and
# the two that carry the discount as their last operand.
_UNIT_READS: Final = frozenset(
    {"state_graph.cashflow", "state_graph.held", "state_graph.value0"}
)
_DISCOUNTED: Final = frozenset({"state_graph.held", "state_graph.value0"})


def _calls_in(written: object) -> Iterator[dict[str, Any]]:
    """Yield every call in a tree as JSON writes it, outermost first."""
    if isinstance(written, dict):
        if written.get("op") == "call":
            yield written
        for member in written.values():
            yield from _calls_in(member)
    elif isinstance(written, list):
        for member in written:
            yield from _calls_in(member)


def _discount_as_passed(
    written: dict[str, Any], case: dict[str, Any], frame: ActuarialFrame
) -> object:
    """Return the discount a model passes for a call's last operand.

    A number as the number; a curve taken whole as the ``Curve`` the case's
    assumptions carry under the ``source_sha`` its calls name; anything else,
    a rate per policy, as the tree itself on the frame.
    """
    if written["op"] == "lit":
        return written["value"]
    curves = {
        call["attrs"]["curve"]
        for call in _calls_in(written)
        if str(call["name"]).startswith("curve.")
    }
    if not curves:
        return ExpressionProxy._from_node(op_node_from_json(written), frame)  # noqa: SLF001
    (sha,) = curves
    (payload,) = [
        assumption["payload"]
        for assumption in case["assumptions"]
        if assumption["kind"] == "curve" and assumption["source_sha"] == sha
    ]
    return Curve.from_zero_rates(
        tenors=payload["tenors"],
        rates=payload["rates"],
        interpolation=payload["interpolation"],
    )


def _reads_of_a_product(case: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the reads of a product a state-graph case's ``expr`` is written over.

    The call itself, or each call of a model's whole line: arithmetic over
    reads, whose root is an operator. Empty for any other case, a read of a
    product inside another family's operation among them.
    """
    expr = case["expr"]
    if expr["op"] == "call" and str(expr["name"]).startswith("state_graph."):
        return [expr]
    if expr["op"] != "binop" or "state_graph" not in case.get("structural_covers", []):
        return []
    return [call for call in _calls_in(expr) if call["name"] in _UNIT_READS]


def _seat_state_graph(case: dict[str, Any], frame: ActuarialFrame) -> ActuarialFrame:
    """Give a state-graph case's frame its projection, and file the product it reads.

    Each call names its product by fingerprint and its axis by the schedule's
    digest, and the product itself is the payload the case carries in
    ``compilations``. So the product is declared again from that payload, its
    streams at an amount of 1, and held to the call's fingerprint; the frame is
    projected as ``producer_setup`` says, the stamped columns dropped first;
    and the product is read once more as the producer reads it --
    ``g.occupancy`` for the lives, and for one stream's cash, held reserve or
    value at the start the read ``g.cashflow``, ``g.held_reserve`` and
    ``g.reserve`` multiply by its amount -- which files it where the call's
    lowering finds it. Each emission is held to the published call, byte for
    byte. Any other case's frame is returned as it came.

    Raises:
        ValidationError: Where the product's own declaration refuses it, which
            a refusal case expects.

    """
    reads = _reads_of_a_product(case)
    if not reads:
        return frame
    fingerprint = reads[0]["attrs"]["fingerprint"]
    payload = case["compilations"][fingerprint]
    graph = _declared_product(payload)
    assert graph.fingerprint() == fingerprint
    stamped = [name for name in _STAMPED if name in frame.columns]
    frame = _recorded_door(case, frame.drop(*stamped) if stamped else frame)
    for read in reads:
        _read_again(graph, payload, read, case, frame)
    return frame


def _read_again(
    graph: StateGraph,
    payload: dict[str, Any],
    read: dict[str, Any],
    case: dict[str, Any],
    frame: ActuarialFrame,
) -> None:
    """Emit one published call as the producer does, holding it to the case."""
    identifier = str(read["name"])
    attrs = read["attrs"]
    written = list(read["args"])
    discount = (
        _discount_as_passed(written.pop(), case, frame)
        if identifier in _DISCOUNTED
        else None
    )
    valuation = _valuation_as_passed(payload, attrs, written, frame)
    if identifier == "state_graph.movements":
        emitted = graph.movements(frame, attrs["src"], attrs["dst"], **valuation)
    elif identifier in _UNIT_READS:
        emitted = graph._unit_read(  # noqa: SLF001 -- the call one stream's line multiplies
            frame,
            identifier,
            payment=attrs["payment"],
            state=attrs.get("state"),
            discount=discount,
            **valuation,
        )
    else:
        emitted = graph.occupancy(frame, state=attrs["state"], **valuation)
    assert emitted._node == op_node_from_json(read)  # noqa: SLF001


def _valuation_as_passed(
    payload: dict[str, Any],
    attrs: dict[str, Any],
    written: list[Any],
    frame: ActuarialFrame,
) -> dict[str, Any]:
    """Return a published read's valuation as a line passes it to the door.

    A ``given`` attribute starts every policy in one state, its seeds the
    operands. With none, the first operand is each policy's start, the second
    the starts listed, and the seeds follow: the periods already spent, then
    the value at entry of each listed clocked state, in the order ``entries``
    lists them (section 17.1, *A start per policy*).
    """

    def proxied(arg: Any) -> ExpressionProxy:
        return ExpressionProxy._from_node(op_node_from_json(arg), frame)  # noqa: SLF001

    if "given" in attrs:
        given: Any = attrs["given"]
        owners = {given}
        starts = None
        seeds = [proxied(arg) for arg in written]
    else:
        given = proxied(written[0])
        starts = list(written[1]["values"])
        owners = {state for state in starts if state in (payload.get("clocks") or {})}
        seeds = [proxied(arg) for arg in written[2:]]
    owned = [entry["name"] for entry in payload["entries"] if entry["state"] in owners]
    valuation: dict[str, Any] = {
        "given": given,
        "time_in": seeds[0] if seeds else None,
        "entry": dict(zip(owned, seeds[1:], strict=True)) or None,
    }
    if starts is not None:
        valuation["starts"] = starts
    return valuation


def _assert_values(actual: object, expected: object, atol: float, rtol: float) -> None:
    if isinstance(actual, date):
        actual = actual.isoformat()
    if isinstance(expected, list):
        assert isinstance(actual, list)
        assert len(actual) == len(expected)
        for received, wanted in zip(actual, expected, strict=True):
            _assert_values(received, wanted, atol, rtol)
        return
    if expected is None or isinstance(expected, (bool, str)):
        assert type(actual) is type(expected)
        assert actual == expected
        return
    if isinstance(expected, float) and math.isnan(expected):
        assert isinstance(actual, float)
        assert math.isnan(actual)
        return
    assert isinstance(actual, (int, float))
    assert not isinstance(actual, bool)
    assert isinstance(expected, (int, float))
    if not math.isfinite(expected):
        assert actual == expected
        return
    assert actual == expected or abs(actual - expected) <= atol + rtol * abs(expected)


@pytest.mark.parametrize(
    "case",
    [pytest.param(case, id=case["id"]) for case in _cases() if case["producer_check"]],
)
def test_producer_agrees_with_published_vector(case: dict[str, Any]) -> None:
    columns = {
        name: pl.Series(
            name,
            cast(
                "list[object]",
                _date_values(item["values"])
                if "date" in item["dtype"]
                else _decode(item["values"]),
            ),
            dtype=_dtype(item["dtype"]),
        )
        for name, item in case["inputs"].items()
    }
    frame = _selected(case, ActuarialFrame(pl.DataFrame(columns)))
    _register_assumptions(case)
    _register_compilation(case, frame)
    try:
        frame = _seat_state_graph(case, frame)
    except ValidationError as refused:
        if "refusal" not in case:
            raise
        assert re.search(case["producer_message"], str(refused))
        return
    node = op_node_from_json(case["expr"])
    # Exercise semantic replay through the same proxy/assignment door as a formula.
    if case["case_kind"] == "recording-door-value":
        frame = _recorded_door(case, frame)
    elif case.get("producer_setup", {}).get("kind") == "join" and "refusal" in case:
        # A door that refuses where it is written: the join that leaves a
        # policy without a row refuses before the frame changes (11.1.2).
        with pytest.raises(ValueError, match=case["producer_message"]):
            _recorded_door(case, frame)
        return
    elif isinstance(node, BinOp) and node.op in {"lt", "le", "gt", "ge", "eq", "ne"}:
        frame.answer = ConditionExpression(node, frame)
    else:
        # A conversion refuses a type it has no form for while the formula is
        # being written, not while it runs: the type is known then, and a
        # refusal that waits for data would let the model be built wrong. So
        # a refusal case accepts either door, and says which it took. A
        # calendar operation over a value per period is refused where the
        # line is written too, as a ValueError naming the operand (11.1.33).
        try:
            frame.answer = ExpressionProxy._from_node(node, frame)  # noqa: SLF001
        except (TypeError, ValueError) as refused:
            if "refusal" not in case:
                raise
            assert re.search(case["producer_message"], str(refused))
            return
    if "refusal" in case:
        if case["case_kind"] == "artifact-type-refusal":
            for profile in ("audit", "executable"):
                with pytest.raises(UnmappedDtypeError, match=case["producer_message"]):
                    GraphExporter(frame).export(profile=profile)
            return
        with pytest.raises(
            pl.exceptions.PolarsError,
            match=case.get("producer_message", "stored numeric predicate"),
        ):
            frame.collect()
        return
    output_column = case.get("output_column", "answer")
    values = frame.collect()
    if "sort_output_by" in case:
        # Streaming row position is not row identity after a relational join.
        values = values.sort(case["sort_output_by"])
    result = values[output_column]
    assert neutral_dtype(result.dtype, column="answer") == case["expected"]["dtype"]
    _assert_values(
        result.to_list(),
        _decode(case["expected"]["values"]),
        case["comparison"]["atol"],
        case["comparison"]["rtol"],
    )
    # An input column arriving in a type section 10 cannot name is the one
    # the conversion exists to get out of, and it cannot stay on an exported
    # frame -- which is the refusal that names the conversion in the first
    # place. Dropping it is what an author following that refusal does.
    exportable = frame.drop(
        *[
            name
            for name, item in case["inputs"].items()
            if _arrives_from_outside(item["dtype"])
        ]
    )
    artifact = GraphExporter(exportable).export(profile="executable")
    assert validate_artifact(artifact, deep=True).ok
    answer = next(
        n for n in json.loads(artifact)["nodes"] if n["column"] == output_column
    )
    assert answer["tier"] == "core"
    assert answer["expr"] == case["expr"]
    # The record carries each step a selection case states as the case states
    # it, a join's right side under the digest the case publishes (section 7.6).
    recorded = json.loads(artifact).get("selection", [])
    assert [(step["kind"], step["expr"]) for step in recorded] == [
        (step["kind"], step["expr"]) for step in case.get("selection", [])
    ]


def _selected(case: dict[str, Any], frame: ActuarialFrame) -> ActuarialFrame:
    """Take each of a selection case's steps on the frame, as a model writes them."""
    for step in case.get("selection", []):
        if step["kind"] == "filter":
            predicate = op_node_from_json(step["expr"])
            frame = frame.filter(ExpressionProxy._from_node(predicate, frame))  # noqa: SLF001
            continue
        attrs = step["expr"]["attrs"]
        frame = frame.join(
            pl.DataFrame(step["right"]), on=attrs["on"], how=step["kind"]
        )
    return frame


def test_broadcast_records_the_implicit_axis_dependency() -> None:
    """Changing the timeline must propagate through a broadcast in the graph."""
    frame = ActuarialFrame({"rate": [0.02], "month": [[0, 1, 2]]})
    frame.answer = frame.rate.projection.broadcast_to_periods()
    assert set(frame.graph.precedents("answer")) == {"rate", "month"}
    assert "answer@1" in frame.graph.affected("month")
    artifact = json.loads(GraphExporter(frame).export(profile="executable"))
    answer = next(node for node in artifact["nodes"] if node["column"] == "answer")
    assert answer["expr"]["args"] == [
        {"op": "col", "name": "rate"},
        {"op": "col", "name": "month"},
    ]
    assert frame.collect()["answer"].to_list() == [[0.02, 0.02, 0.02]]


def test_independent_standard_library_reader_accepts_vectors() -> None:
    result = subprocess.run(  # noqa: S603 -- fixed local interpreter and repository fixtures
        [
            sys.executable,
            "-I",
            str(_REFERENCE),
            *map(str, sorted(_VECTORS.glob("*.json"))),
        ],
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert report["cases"] == len(list(_cases()))
    assert report["failures"] == {}


def test_independent_reader_rejects_a_wrong_expected_answer(tmp_path: Path) -> None:
    bundle = json.loads((_VECTORS / "base.json").read_text())
    case = bundle["cases"][0]
    case["expected"]["values"][0] = 123456
    bundle["cases"] = [case]
    source = tmp_path / "wrong-answer.json"
    source.write_text(json.dumps(bundle))
    result = subprocess.run(  # noqa: S603 -- fixed local verifier and a synthetic wrong answer
        [sys.executable, "-I", str(_REFERENCE), str(source)],
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1
    assert case["id"] in json.loads(result.stdout)["failures"]


def _kit_module(monkeypatch: pytest.MonkeyPatch, name: str) -> Any:  # noqa: ANN401
    """Return one of the kit's standard-library modules, imported as its reader does."""
    monkeypatch.syspath_prepend(str(_REFERENCE.parent))
    return importlib.import_module(name)


def test_the_reader_recomputes_a_product_s_identity(tmp_path: Path) -> None:
    """A product's rate edited under its published key is refused, not folded.

    Without the recompute the reader folds the edited rate and reports a wrong
    value at best; a payload moved under a key it does not hash to is the
    silent failure, and the refusal names it before a life is read.
    """
    bundle = json.loads((_VECTORS / "state-graph.json").read_text())
    case = next(
        case
        for case in bundle["cases"]
        if case["id"] == "state_graph-occupancy-pooled-at-a-rung-its-rate-proves"
    )
    (payload,) = case["compilations"].values()
    move = next(
        move
        for move in payload["transitions"]
        if (move["from"], move["to"]) == ("disabled", "dead")
    )
    move["probability"] = {"op": "lit", "value": 0.0}
    bundle["cases"] = [case]
    source = tmp_path / "edited-payload.json"
    source.write_text(json.dumps(bundle))
    result = subprocess.run(  # noqa: S603 -- fixed local verifier and a synthetic edit
        [sys.executable, "-I", str(_REFERENCE), str(source)],
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["failures"] == {
        case["id"]: ["unexpected refusal: state-graph-payload-identity"]
    }


def _rollforward_bodies() -> list[tuple[str, str, dict[str, Any]]]:
    """Return each published machine: its case, the key it is filed under, its body."""
    return [
        (case["id"], key, body)
        for case in _cases()
        if case["expr"].get("name", "").startswith("rollforward")
        for key, body in case.get("compilations", {}).items()
    ]


def test_the_reader_recomputes_every_rollforward_s_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The kit reaches each machine's key from its body, and the producer's own.

    A consumer holding only the file recomputes the identity a compiled
    rollforward is filed under, with the standard library alone. Every
    published body but the ones a case refuses as edited must reach its key,
    and the producer must reach the same string.
    """
    rollforward = _kit_module(monkeypatch, "reader.rollforward")
    edited = {
        case["id"]
        for case in _cases()
        if case.get("refusal") == "rollforward-payload-identity"
    }
    bodies = [entry for entry in _rollforward_bodies() if entry[0] not in edited]
    # 38 published machines, less the two filed under a key they do not reach.
    # The one moved onto another schedule still reaches its key: the schedule
    # is outside the identity, which is why its case is refused by schedule.
    assert len(bodies) == 36
    for case_id, key, body in bodies:
        assert rollforward.compiled_identity(body) == key, case_id
        assert compiled_identity(body) == key, case_id


def test_the_reader_recomputes_a_rollforward_s_identity(tmp_path: Path) -> None:
    """A machine's charge read as a growth under its published key is refused.

    Without the recompute the reader runs the edited machine and reports a
    wrong fund; a body moved under a key it does not hash to is the silent
    failure, and the refusal names it before a policy is read.
    """
    bundle = json.loads((_VECTORS / "rollforward.json").read_text())
    case = next(
        case for case in bundle["cases"] if case["id"] == "rollforward-bounded-state"
    )
    (body,) = case["compilations"].values()
    (fee,) = [step for step in body["increments"] if step["label"] == "fee"]
    fee["operation"] = "Grow"
    bundle["cases"] = [case]
    source = tmp_path / "edited-machine.json"
    source.write_text(json.dumps(bundle))
    result = subprocess.run(  # noqa: S603 -- fixed local verifier and a synthetic edit
        [sys.executable, "-I", str(_REFERENCE), str(source)],
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["failures"] == {
        case["id"]: ["unexpected refusal: rollforward-payload-identity"]
    }


def test_the_reader_holds_a_machine_to_the_schedule_its_call_names(
    tmp_path: Path,
) -> None:
    """A machine moved onto another published schedule is refused, not run.

    The ``schedule`` member is outside the identity, so the moved body still
    reaches its key, and the April schedule it names is published with a
    payload that hashes to it: without the comparison the reader runs the
    two months re-dated and reports 1010 and 1020.1 as if nothing moved.
    """
    (case,) = [
        case
        for case in json.loads((_VECTORS / "rollforward.json").read_text())["cases"]
        if case["id"] == "rollforward-opens-at-a-number"
    ]
    (moved,) = [
        case
        for case in json.loads((_VECTORS / "integrity.json").read_text())["cases"]
        if case["id"] == "rollforward-schedule-change"
    ]
    case["compilations"] = moved["compilations"]
    case["assumptions"] = moved["assumptions"]
    source = tmp_path / "moved-schedule.json"
    source.write_text(json.dumps({"cases": [case]}))
    result = subprocess.run(  # noqa: S603 -- fixed local verifier and a synthetic edit
        [sys.executable, "-I", str(_REFERENCE), str(source)],
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["failures"] == {
        case["id"]: ["unexpected refusal: rollforward-schedule-disagrees"]
    }


@pytest.mark.parametrize(
    ("bundle", "case_id", "kind", "refusal"),
    [
        (
            "rollforward.json",
            "rollforward-opens-at-a-number",
            "value",
            None,
        ),
        (
            "integrity.json",
            "rollforward-payload-change",
            "integrity-mutation",
            "rollforward-payload-identity",
        ),
        (
            "boundaries.json",
            "compilation-extra-body-field",
            "integrity-mutation",
            "rollforward-payload-identity",
        ),
        (
            "integrity.json",
            "rollforward-schedule-change",
            "integrity-mutation",
            "rollforward-schedule-disagrees",
        ),
    ],
)
def test_the_kit_states_a_rollforward_s_identity_and_its_opening_number(
    bundle: str, case_id: str, kind: str, refusal: str | None
) -> None:
    """The kit publishes a machine opening at a number, and three edited bodies.

    A state opening at 1000 and growing 1% a month is 1010 then 1020.1. A
    body whose growth is read as a charge under the key it was filed under
    is refused by identity, and so is one carrying a member the closed
    schema does not hold: its identity is taken over the members the format
    defines, so the extra member is an edit no identity covers. A body moved
    onto another schedule reaches its key and is refused by its schedule.
    """
    (case,) = [
        case
        for case in json.loads((_VECTORS / bundle).read_text())["cases"]
        if case["id"] == case_id
    ]
    assert case["case_kind"] == kind
    assert case.get("refusal") == refusal
    if refusal is None:
        (body,) = case["compilations"].values()
        assert [state["init"] for state in body["states"]] == [
            {"op": "lit", "value": 1000.0}
        ]
        assert _decode(case["expected"]["values"]) == [[1010.0, 1020.1]]


def test_the_reader_s_fold_needs_no_compensated_sum(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every published occupancy is the same under ``sum`` and under a plain left fold.

    ``sum`` of floats is compensated on CPython 3.12 and later and is not on
    3.11, which the kit also supports, so a reader leaning on it answers
    differently by interpreter. Replacing it with a naive left fold must move
    nothing.
    """
    reference = _kit_module(monkeypatch, "reference")
    cases = [
        case
        for case in _cases()
        if case["expr"].get("name") == "state_graph.occupancy" and "expected" in case
    ]
    assert cases

    def answers() -> list[object]:
        return [
            reference.Reader(
                {
                    name: reference.Column(
                        item["dtype"], reference.decode(item["values"])
                    )
                    for name, item in case["inputs"].items()
                },
                case.get("assumptions", []),
                case["compilations"],
            )
            .answer(case["expr"])
            .values
            for case in cases
        ]

    def naive_left_fold(values: Iterable[float], /, start: float = 0) -> float:
        total = start
        for value in values:
            total = total + value
        return total

    as_written = answers()
    monkeypatch.setattr(builtins, "sum", naive_left_fold)
    assert answers() == as_written


def _trees_of(payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Yield every operation tree a ``state_graph`` payload carries."""
    for move in payload["transitions"]:
        yield move["intensity"] if "intensity" in move else move["probability"]
    for entry in payload["entries"]:
        yield entry["expr"]
    for payment in payload["payments"]:
        if payment["pattern"] is not None:
            yield payment["pattern"]


def test_the_kit_s_masking_agrees_with_the_producer_on_every_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The standard-library masking writes each published tree as the producer does.

    The form is what a product's identity is hashed over, so one tree written
    differently is a fingerprint the reader cannot reach.
    """
    masking = _kit_module(monkeypatch, "masking")
    payloads = [
        payload
        for case in _cases()
        for payload in case.get("compilations", {}).values()
        if "transitions" in payload
    ]
    assert len(payloads) >= 26
    for payload in payloads:
        for tree in _trees_of(payload):
            producer = op_node_to_json(formulas_tree(payload_tree_from_json(tree)))
            assert masking.masked(tree) == producer


@pytest.mark.parametrize(
    ("name", "attrs"),
    [
        ("lookup", {"table": "t", "table_fingerprint": "sha256:a"}),
        ("join", {"right_fingerprint": "sha256:a", "on": "k"}),
        ("mortality.at", {"mortality": "sha256:a", "table_fingerprint": "sha256:b"}),
        ("injected", {"content": "sha256:a", "origin": "series"}),
        (
            "projection_set",
            {"schedule_source_sha": "sha256:a", "start": "s", "frequency": "f"},
        ),
        ("projection_set", {"start": "s", "frequency": "f"}),
        ("curve.spot_rate", {"curve": "sha256:a"}),
        ("schedule.period_dates", {"schedule": "sha256:a"}),
        ("projection_frame.t_years", {"schedule": "sha256:a"}),
        ("rollforward", {"fingerprint": "sha256:f", "schedule": "sha256:a"}),
        ("rollforward.state", {"fingerprint": "sha256:f", "schedule": "sha256:a"}),
        ("state_graph", {"fingerprint": "sha256:f", "schedule": "s", "bases": "b"}),
        (
            "state_graph.occupancy",
            {"fingerprint": "sha256:f", "schedule": "s", "bases": "b"},
        ),
    ],
)
def test_the_kit_s_masking_names_the_producer_s_content_attributes(
    monkeypatch: pytest.MonkeyPatch, name: str, attrs: dict[str, Any]
) -> None:
    """Each family's content attributes are masked where the producer masks them."""
    masking = _kit_module(monkeypatch, "masking")
    call = {"op": "call", "name": name, "args": [], "attrs": attrs}
    producer = op_node_to_json(formulas_tree(payload_tree_from_json(call)))
    assert masking.masked(call) == producer


def test_independent_current_token_identity_reader() -> None:
    """The grammar proof also travels with the schema, without private inputs."""
    original = Path(__file__).parent / "goldens/conformance_corpus.json"
    assert _CORPUS.read_bytes() == original.read_bytes()
    result = subprocess.run(  # noqa: S603 -- local independent verifier and published corpus
        [sys.executable, "-I", str(_IDENTITY), str(_CORPUS)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout) == {
        "algorithm": "gspv0-preview-3",
        "nodes": 12,
        "failures": [],
    }


def test_independent_identity_reader_detects_a_mutation(tmp_path: Path) -> None:
    """It recomputes a local digest instead of trusting the published value."""
    artifact = json.loads(_CORPUS.read_text())
    artifact["nodes"][0]["local_fingerprint"] = "sha256:" + "0" * 64
    source = tmp_path / "mutated-corpus.json"
    source.write_text(json.dumps(artifact))
    result = subprocess.run(  # noqa: S603 -- local verifier over an intentional mutation
        [sys.executable, "-I", str(_IDENTITY), str(source)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["failures"] == [
        "sum_assured: local_fingerprint",
        "document_digest",
    ]


def test_independent_identity_reader_recomputes_the_formulas_fingerprint(
    tmp_path: Path,
) -> None:
    """A moved formulas-only figure is caught even under a seal taken again over it.

    Section 12.6's figure is published in the corpus beside its graph
    fingerprint, so the kit's reader recomputes it from the masked trees rather
    than reading it as written. The mutation is re-sealed, so the seal cannot
    be what catches it.
    """
    artifact = json.loads(_CORPUS.read_text())
    artifact["formulas_fingerprint"] = "sha256:" + "0" * 64
    unsealed = {
        key: value for key, value in artifact.items() if key != "document_digest"
    }
    artifact["document_digest"] = (
        "sha256:"
        + hashlib.sha256(
            json.dumps(
                unsealed,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
                allow_nan=False,
            ).encode()
        ).hexdigest()
    )
    source = tmp_path / "resealed-corpus.json"
    source.write_text(json.dumps(artifact))
    result = subprocess.run(  # noqa: S603 -- local verifier over an intentional mutation
        [sys.executable, "-I", str(_IDENTITY), str(source)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["failures"] == ["formulas_fingerprint"]


def test_vector_envelopes_and_index_agree() -> None:
    directory = _CORPUS.parent
    schema = json.loads((directory / "vector-envelope.schema.json").read_text())
    jsonschema.Draft202012Validator.check_schema(schema)
    validator = jsonschema.Draft202012Validator(schema)
    for source in sorted(_VECTORS.glob("*.json")):
        validator.validate(json.loads(source.read_text()))
    index = json.loads((directory / "index.json").read_text())
    assert index["case_counts"] == Counter(c["case_kind"] for c in _cases())
    assert len({c["id"] for c in _cases()}) == len(list(_cases()))
    # That the map's identifiers are the producer's own table is held once,
    # in that table's census: ``test_vocabulary.py`` compares the checked-in
    # bytes with what the generator prints from the rows, and holds ``TIERS``
    # to the same rows' tier column. Here the map is what the kit's index is
    # read against.
    contracts = json.loads((_REFERENCE.parent / "contracts.json").read_text())
    assert {op["identifier"] for op in index["operations"]} == set(contracts)
    assert Counter(op["status"] for op in index["operations"]) == {
        "bounded-value": 106,
        "structural-identity": 2,
        "excluded-output": 1,
    }
    for operation in index["operations"]:
        assert operation["clause"] == contracts[operation["identifier"]]
        if operation["status"] == "bounded-value":
            assert any(
                example["kind"] in {"value", "recording-door-value"}
                for example in operation["examples"]
            )


def test_archive_carries_current_reader_source() -> None:
    sources = [
        _REFERENCE,
        _IDENTITY,
        _REFERENCE.with_name("content.py"),
        _REFERENCE.with_name("masking.py"),
        _REFERENCE.with_name("citation.py"),
        *(_REFERENCE.parent / "reader").glob("*.py"),
    ]
    with ZipFile(_CORPUS.parent / "reader.pyz") as archive:
        expected = {str(path.relative_to(_REFERENCE.parent)) for path in sources}
        assert set(archive.namelist()) == expected | {"__main__.py"}
        for source in sources:
            assert archive.read(str(source.relative_to(_REFERENCE.parent))) == (
                source.read_bytes()
            )


def test_boundary_review_covers_every_clause_with_resolvable_evidence() -> None:
    """A packaged checklist must not claim missing cases or omit a contract clause.

    The claim a checklist makes is that a boundary was reviewed against the
    cases it lists, so a boundary named in the prose with no case exhibiting
    it is a claim with nothing behind it -- and the prose being non-empty is
    no evidence that anything was reviewed. Nulls are where that is checked
    here: a clause naming an identifier and claiming a reviewed null boundary
    must list at least one case with a null in its inputs.

    Clauses naming no identifier -- section 10's type vocabulary, 11.1.11's
    signature schedule -- are outside this check, because their claims are
    about the format rather than about an operation and their evidence is
    spread across every clause that carries a value.
    """
    path = _CORPUS.parent / "boundary-review.json"
    review = json.loads(path.read_text())
    index = json.loads((_CORPUS.parent / "index.json").read_text())
    assert (
        index["boundary_review"]["sha256"]
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )
    clauses = {row["clause"]: row for row in review["clauses"]}
    assert len(clauses) == len(review["clauses"])
    assert {operation["clause"] for operation in index["operations"]} <= clauses.keys()
    by_id = {case["id"]: case for case in _cases()}
    ids = set(by_id)
    for row in clauses.values():
        assert row["reviewed_boundaries"]
        assert row["limits"]
        assert row["case_ids"] or row["producer_tests"]
        assert set(row["case_ids"]) <= ids
        if row["identifiers"] and _A_NULL_BOUNDARY.search(row["reviewed_boundaries"]):
            evidence = [
                case_id
                for case_id in row["case_ids"]
                if _inputs_carry_a_null(by_id[case_id])
            ]
            assert evidence, (
                f"clause {row['clause']} says it reviewed a null boundary, and "
                f"none of its {len(row['case_ids'])} cases for "
                f"{row['identifiers']} has a null anywhere in its inputs"
            )
        for source in row["producer_tests"]:
            assert (_ROOT / "bindings/python" / source).is_file()
    for operation in index["operations"]:
        assert operation["identifier"] in clauses[operation["clause"]]["identifiers"]
        if operation["status"] == "bounded-value":
            assert "empty-portfolio-" + operation["identifier"] in ids


@pytest.mark.parametrize("identity", [False, True])
def test_packaged_reader_runs_outside_the_repository(
    tmp_path: Path, *, identity: bool
) -> None:
    """Only distributed data and the standard-library archive travel to the reader."""
    directory = shutil.copytree(_CORPUS.parent, tmp_path / "conformance")
    vectors = shutil.copytree(_VECTORS, tmp_path / "vectors")
    arguments = (
        ["--identity", str(directory / "corpus.json")]
        if identity
        else list(map(str, sorted(vectors.glob("*.json"))))
    )
    result = subprocess.run(  # noqa: S603 -- fixed interpreter and synthetic copied package data
        [sys.executable, "-I", str(directory / "reader.pyz"), *arguments],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)
    if identity:
        assert report["nodes"] == 12
        assert report["failures"] == []
    else:
        assert report["cases"] == len(list(_cases()))
        assert report["failures"] == {}
