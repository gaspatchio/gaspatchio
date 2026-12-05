# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A flag key read off a state graph's clock is written into the published product.

Section 11.1.24: a Boolean key against a dimension the table holds as numbers is
read as its 0 or 1, and the producer writes the reading into the operand as
``mul(key, 1.0)``, so the document is a numeric query every reader answers alike.
These tests export a product with each shape of flag key, in a rate and in a
payment pattern, from lives starting active, on a pooled clock and from claims
open at valuation, and hand the document to the standard-library reader. The
reader reads the payload and nothing the producer computed, so an answer it
refuses or differs on is a document the producer should not have written.

The product and the fingerprint are one tree: the fingerprint is recomputed here
from the payload alone, as a consumer holding only the document would. The kind
of a column is read where the model declares the product, so a product that was
never valued and one that was carry one fingerprint.
"""

from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

import gaspatchio
from gaspatchio import ActuarialFrame, when
from gaspatchio._canonical import source_sha_of
from gaspatchio._semantic.ir import Lit, walk
from gaspatchio._warning import GaspatchioWarning
from gaspatchio.assumptions import Table
from gaspatchio.errors import ValidationError
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.frame.graph.fingerprint import formulas_tree
from gaspatchio.frame.graph.op_json import op_node_to_json, payload_tree_from_json
from gaspatchio.frame.lowering.cell_domain import pools_exactly
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import as_recorded, compile_product

_CONFORMANCE = Path(__file__).resolve().parents[4] / "spec/graph-artifact/conformance"
sys.path.insert(0, str(_CONFORMANCE))
from reference import verify  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Callable

    from gaspatchio.column import ExpressionProxy

    type Key = Callable[[ActuarialFrame, StateGraph, ExpressionProxy], ExpressionProxy]

START = datetime.date(2025, 1, 31)
PERIODS = 6
PERIOD_YEARS = 1 / 12
READER = {"atol": 1e-12, "rtol": 0.0}
SLICE_TOLERANCE = 1e-10
DISCOUNT = 0.04
AT_ENTRY = "fixed_at_claim"
KIT_CASE = "state_graph-occupancy-flag-keys-written-as-their-numbers"
MONTHS_SEEDED = [0, 2, 5]

# The rate read for false, and the rate read for true: held apart, so an answer
# shows which side of the flag it read.
FALSE_RATE = 0.25
TRUE_RATE = 0.5


def _flag_table(name: str, keys: list[object], rates: list[float]) -> Table:
    return Table(
        name=name,
        source=pl.DataFrame({"w": keys, "q": rates}),
        dimensions={"w": "w"},
        value="q",
    )


FLAGS = _flag_table("flag_keys_record", [0, 1], [FALSE_RATE, TRUE_RATE])
CODES = _flag_table("flag_keys_codes", [1, 2], [FALSE_RATE, TRUE_RATE])
LETTERS = _flag_table("flag_keys_letters", ["N", "Y"], [FALSE_RATE, TRUE_RATE])


def _book() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy_id": [1, 2, 3],
            "inc": [0.125, 0.0625, 0.03125],
            "smoker": [True, False, True],
            "numbered": [1.0, 0.0, 1.0],
            "q": [0.001, 0.002, 0.003],
            "months_on_claim": MONTHS_SEEDED,
            "after_a_month": [[month >= 2 for month in range(PERIODS + 1)]] * 3,
            "patchy": [True, None, True],
        }
    )


def _projected(book: pl.DataFrame | None = None) -> ActuarialFrame:
    af = ActuarialFrame(_book() if book is None else book)
    return af.projection.set(start_date=START, n_periods=PERIODS, frequency="monthly")


def _fixed(g: StateGraph, value: object) -> ExpressionProxy:
    return g.at_entry("disabled", value, name=AT_ENTRY)


_PER_PERIOD = "a flag fixed on entry from a per-period column"
KEYS: dict[str, Key] = {
    "a comparison of the clock": lambda _af, _g, on_claim: on_claim >= 3,
    "not_ of a comparison": lambda _af, _g, on_claim: ~(on_claim >= 3),
    "and of two comparisons": lambda _af, _g, c: (c >= 1) & (c < 3),
    "or of two comparisons": lambda _af, _g, c: (c < 1) | (c >= 3),
    "a comparison with a column": lambda af, _g, on_claim: on_claim >= af.q,
    "a flag fixed on entry from a stored column": lambda af, g, _c: _fixed(
        g, af.smoker
    ),
    "a flag fixed on entry from a comparison": lambda af, g, _c: _fixed(
        g, af.q > 0.0015
    ),
    _PER_PERIOD: lambda af, g, _c: _fixed(g, af.after_a_month),
    "a flag fixed on entry with its gaps filled": lambda af, g, _c: _fixed(
        g,
        af.patchy.fill_null(False),  # noqa: FBT003 -- the value a gap holds
    ),
    "a when() of stored flags": lambda af, _g, c: (
        when(c >= 1).then(af.smoker).otherwise(af.smoker)
    ),
    "a when() of written flags": lambda _af, _g, c: (
        when(c >= 1).then(True).otherwise(False)  # noqa: FBT003 -- the answers
    ),
    "a when() of a stored entry and a comparison": lambda af, g, c: (
        when(c >= 1).then(_fixed(g, af.smoker)).otherwise(c >= 3)
    ),
    "a test of a value": lambda _af, _g, on_claim: on_claim.is_null(),
    "a when() on a read of a flag key": lambda af, _g, c: (
        when(FLAGS.lookup(w=c >= 1) > 0.3).then(af.smoker).otherwise(af.smoker)
    ),
}
PLACES = ("a rate", "a payment pattern")
ROUTES = ("lives starting active", "a pooled clock", "claims open at valuation")


def _declare(
    af: ActuarialFrame, name: str, key: Key, place: str, route: str
) -> StateGraph:
    g = StateGraph(name, states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=3 if route == "a pooled clock" else None)
    g.probability("active", "disabled", af.inc)
    read = FLAGS.lookup(w=key(af, g, g.time_in("disabled")))
    if place == "a rate":
        g.probability("disabled", "dead", read)
    else:
        g.probability("disabled", "dead", 0.25)
        g.pays(
            1.0,
            while_in="disabled",
            timing="end_of_period",
            name="benefit",
            pattern=read,
        )
    return g


def _valuation(af: ActuarialFrame, g: StateGraph, route: str) -> dict[str, Any]:
    if route != "claims open at valuation":
        return {}
    seeds: dict[str, Any] = {"given": "disabled", "time_in": af.months_on_claim}
    if g.entries:
        seeds["entry"] = {AT_ENTRY: af.smoker}
    return seeds


def _exported(
    key: Key, place: str, route: str, name: str
) -> tuple[dict[str, Any], dict[str, Any], list[list[float]]]:
    """Value the product, returning a reader's case, the payload and the answers."""
    af = _projected()
    g = _declare(af, name, key, place, route)
    valuation = _valuation(af, g, route)
    if place == "a rate":
        af.answer = g.occupancy(af, state="dead", **valuation)
    else:
        af.answer = g.cashflow(af, "benefit", **valuation)
    collected = af.collect()
    document = json.loads(GraphExporter(af).export(collected, profile="executable"))
    case = _case(name, document, collected, "answer")
    (parent,) = [n for n in document["nodes"] if n["kind"] == "state_graph"]
    return case, parent["state_graph"], collected["answer"].to_list()


def _case(
    name: str, document: dict[str, Any], collected: pl.DataFrame, column: str
) -> dict[str, Any]:
    """Return the reader's case for one line of a run, from its document alone."""
    node = next(n for n in document["nodes"] if n["column"] == column)
    (parent,) = [n for n in document["nodes"] if n["kind"] == "state_graph"]
    call = next(
        part
        for part in _trees_within(node["expr"])
        if part.get("name", "").startswith("state_graph.")
    )
    columns = {
        "inc": "f64",
        "smoker": "bool",
        "q": "f64",
        "months_on_claim": "i64",
        "after_a_month": "list[bool]",
        "numbered": "f64",
        "patchy": "bool",
        "num_proj_months": "i64",
    }
    return {
        "id": name,
        "inputs": {
            input_column: {"dtype": dtype, "values": collected[input_column].to_list()}
            for input_column, dtype in columns.items()
        },
        "expr": node["expr"],
        "case_kind": "value",
        "expected": {"dtype": "list[f64]", "values": collected[column].to_list()},
        "comparison": dict(READER),
        "compilations": {call["attrs"]["fingerprint"]: parent["state_graph"]},
        "producer_setup": {
            "kind": "projection_set",
            "start_date": START.isoformat(),
            "n_periods": PERIODS,
            "frequency": "monthly",
        },
        "assumptions": [e for e in document["assumptions"] if e["kind"] == "table"],
    }


def _trees_within(tree: object) -> list[dict[str, Any]]:
    """Return every operation written anywhere inside a JSON tree."""
    if isinstance(tree, list):
        return [part for item in tree for part in _trees_within(item)]
    if not isinstance(tree, dict):
        return []
    found = [tree] if "op" in tree else []
    return found + [part for item in tree.values() for part in _trees_within(item)]


def _lookups_of(payload: dict[str, Any]) -> list[dict[str, Any]]:
    trees = [
        *(move.get("probability") for move in payload["transitions"]),
        *(line["pattern"] for line in payload["payments"]),
    ]
    return [
        part
        for tree in trees
        for part in _trees_within(tree)
        if part.get("name") == "lookup"
    ]


def _named(what: str, shape: str, place: str, route: str | None = None) -> str:
    """Return a product name of its own: a fingerprint names the product."""
    where = "" if route is None else f"_{ROUTES.index(route)}"
    return f"{what}_{list(KEYS).index(shape)}_{PLACES.index(place)}{where}"


def _valued_routes() -> list[tuple[str, str]]:
    """Return each key's routes: a pooled rung holds no one period's value at entry."""
    return [
        (shape, route)
        for shape in KEYS
        for route in ROUTES
        if (shape, route) != (_PER_PERIOD, "a pooled clock")
    ]


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize(("shape", "route"), _valued_routes())
def test_the_reader_answers_what_the_producer_answers(
    shape: str, route: str, place: str
) -> None:
    case, _, _ = _exported(
        KEYS[shape], place, route, _named("reader", shape, place, route)
    )
    assert verify(case) == []


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize("shape", KEYS)
def test_the_payload_writes_the_key_as_its_number(shape: str, place: str) -> None:
    """The operand is ``mul(key, 1.0)``, once, whatever the shape of the key."""
    _, payload, _ = _exported(
        KEYS[shape],
        place,
        "lives starting active",
        _named("written", shape, place),
    )
    (operand,) = _lookups_of(payload)[0]["args"]
    assert operand["op"] == "binop", operand
    assert operand["kind"] == "mul", operand
    assert operand["right"] == op_node_to_json(Lit(1.0))
    inner = operand["left"]
    assert (inner["op"], inner.get("kind")) != ("binop", "mul"), operand


@pytest.mark.parametrize("shape", KEYS)
def test_a_written_key_is_proved_on_the_rung_as_the_key_is(shape: str) -> None:
    """Writing a key as its number leaves what a pooled clock can prove of it."""
    af = _projected()
    name = _named("proved", shape, "a rate")
    g = _declare(af, name, KEYS[shape], "a rate", "a pooled clock")
    (declared,) = [edge.rate for edge in g.edges if edge.src == "disabled"]
    written = as_recorded(g)(declared)

    assert written != declared
    assert pools_exactly(
        written, state="disabled", ultimate_after=3, entries=g.entries
    ) == pools_exactly(declared, state="disabled", ultimate_after=3, entries=g.entries)


def _recomputed(payload: dict[str, Any]) -> str:
    """Return the fingerprint a consumer holding only the payload reaches.

    Section 12.6's formulas-only reading: each tree with the content of what it
    reads masked, the members in the product's fixed order, with the basis an
    intensity is a force over.
    """

    def masked(tree: dict[str, Any] | None) -> dict[str, Any] | None:
        return (
            None
            if tree is None
            else op_node_to_json(formulas_tree(payload_tree_from_json(tree)))
        )

    def move(line: dict[str, Any]) -> dict[str, Any]:
        return {
            key: masked(value) if key in {"probability", "intensity"} else value
            for key, value in line.items()
        }

    return source_sha_of(
        {
            "kind": "state_graph",
            "name": payload["name"],
            "states": payload["states"],
            "intensity_basis": "annual",
            "clocks": payload["clocks"],
            "transitions": [move(line) for line in payload["transitions"]],
            "entries": [
                {**line, "expr": masked(line["expr"])} for line in payload["entries"]
            ],
            "payments": [
                {**line, "pattern": masked(line["pattern"])}
                for line in payload["payments"]
            ],
        }
    )


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize("shape", KEYS)
def test_the_fingerprint_is_read_off_the_payload(shape: str, place: str) -> None:
    """A payload and its fingerprint are over one tree, and the graph agrees."""
    name = _named("over_one_tree", shape, place)
    af = _projected()
    g = _declare(af, name, KEYS[shape], place, "lives starting active")
    compiled = compile_product(g)
    assert compiled.fingerprint == _recomputed(compiled.product)
    assert compiled.fingerprint == g.fingerprint()


def test_a_product_fingerprints_alike_before_and_after_it_is_valued() -> None:
    """The kind is read at the declaration, so valuing the product moves nothing."""
    key = KEYS["a flag fixed on entry from a stored column"]
    af = _projected()
    g = _declare(af, "valued_alike", key, "a rate", "lives starting active")
    before = g.fingerprint()
    af.answer = g.occupancy(af, state="dead")
    collected = af.collect()
    document = json.loads(GraphExporter(af).export(collected, profile="executable"))
    (parent,) = [n for n in document["nodes"] if n["kind"] == "state_graph"]
    assert g.fingerprint() == before
    assert _recomputed(parent["state_graph"]) == before


def test_one_product_declared_on_two_frames_reaches_one_fingerprint() -> None:
    """Another book of the same columns, another row count: the same product."""
    key = KEYS["a flag fixed on entry from a stored column"]
    other = _book().head(1).with_columns(pl.lit(value=False).alias("smoker"))
    one = _declare(_projected(), "two_frames", key, "a rate", "lives starting active")
    two = _declare(
        _projected(other), "two_frames", key, "a rate", "lives starting active"
    )
    assert one.fingerprint() == two.fingerprint()


def test_the_order_of_the_declaring_lines_leaves_a_flag_key_s_fingerprint() -> None:
    """The kind is kept for the whole declaration, whichever line read the frame."""

    def declared(*, flag_first: bool) -> StateGraph:
        af = _projected()
        g = StateGraph("declared_in_order", states=["active", "disabled", "dead"])
        g.clock("disabled")
        if flag_first:
            fixed = _fixed(g, af.smoker)
            g.probability("disabled", "dead", FLAGS.lookup(w=fixed))
            g.probability("active", "disabled", af.inc)
        else:
            g.probability("active", "disabled", af.inc)
            fixed = _fixed(g, af.smoker)
            g.probability("disabled", "dead", FLAGS.lookup(w=fixed))
        return g

    assert (
        declared(flag_first=True).fingerprint()
        == declared(flag_first=False).fingerprint()
    )


def test_a_value_at_entry_stored_as_a_number_is_a_number() -> None:
    """A 0/1 number is no flag: it stays as declared, as every other key does."""

    def numbered(_af: ActuarialFrame, g: StateGraph, _c: object) -> ExpressionProxy:
        return _fixed(g, _af.numbered)

    case, payload, _ = _exported(
        numbered, "a rate", "lives starting active", "entered_as_a_number"
    )
    (lookup,) = _lookups_of(payload)
    assert lookup["args"] == [{"op": "at_entry", "name": AT_ENTRY}]
    assert verify(case) == []


def test_a_key_the_model_wrote_as_a_number_is_converted_once() -> None:
    """``(flag) * 1.0`` is already a number, on the cells and in the record."""

    def written(_af: ActuarialFrame, _g: StateGraph, c: Any) -> Any:  # noqa: ANN401
        return (c >= 3) * 1.0

    plain = KEYS["a comparison of the clock"]
    case, ours, answers = _exported(
        written, "a rate", "lives starting active", "converted_once"
    )
    _, theirs, want = _exported(
        plain, "a rate", "lives starting active", "converted_once"
    )
    assert ours == theirs
    assert answers == want
    assert verify(case) == []


def test_the_fingerprint_of_a_superseded_table_s_product_stays() -> None:
    """A table re-sourced under its name leaves a declared product's fingerprint."""
    table = _flag_table("flag_keys_superseded", [0, 1], [FALSE_RATE, TRUE_RATE])
    af = _projected()
    g = StateGraph("superseded", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", af.inc)
    g.probability("disabled", "dead", table.lookup(w=g.time_in("disabled") >= 1))
    before = g.fingerprint()

    with pytest.warns(GaspatchioWarning, match="re-registered"):
        _flag_table("flag_keys_superseded", [0, 1], [TRUE_RATE, FALSE_RATE])

    assert g.fingerprint() == before


def test_a_number_at_entry_seeded_from_a_flag_is_written_in_the_call() -> None:
    """The seed stands in for a number, so the call says so: ``seed * 1.0``.

    The product is untouched: its value at entry is a number, the key is as
    declared and the fingerprint is the unseeded product's. Claims open at
    valuation end at 0.5 a month for a smoker and 0.25 otherwise.
    """
    af = _projected()
    g = StateGraph("seeded_from_a_flag", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", af.inc)
    g.probability("disabled", "dead", FLAGS.lookup(w=_fixed(g, af.numbered)))
    declared = g.fingerprint()

    af.dead = g.occupancy(
        af,
        state="dead",
        given="disabled",
        time_in=af.months_on_claim,
        entry={AT_ENTRY: af.smoker},
    )

    collected = af.collect()
    (smoker, other, _) = collected["dead"].to_list()
    assert smoker[:3] == pytest.approx([0.0, TRUE_RATE, 0.75], abs=1e-15)
    assert other[:3] == pytest.approx([0.0, FALSE_RATE, 0.4375], abs=1e-15)

    document = json.loads(GraphExporter(af).export(collected, profile="executable"))
    case = _case("seeded_from_a_flag", document, collected, "dead")
    (_months, seed) = next(
        part["args"]
        for part in _trees_within(case["expr"])
        if part.get("name") == "state_graph.occupancy"
    )
    assert seed == {
        "op": "binop",
        "kind": "mul",
        "left": {"op": "col", "name": "smoker"},
        "right": op_node_to_json(Lit(1.0)),
    }
    (payload,) = case["compilations"].values()
    (lookup,) = _lookups_of(payload)
    assert lookup["args"] == [{"op": "at_entry", "name": AT_ENTRY}]
    assert g.fingerprint() == declared
    assert verify(case) == []


def test_a_flag_seed_that_is_missing_is_named_as_the_model_passed_it() -> None:
    """The call writes ``seed * 1.0``; the refusal says what the model wrote."""
    af = _projected()
    g = StateGraph("seed_missing", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", af.inc)
    g.probability("disabled", "dead", FLAGS.lookup(w=_fixed(g, af.numbered)))
    af.dead = g.occupancy(
        af,
        state="dead",
        given="disabled",
        time_in=af.months_on_claim,
        entry={AT_ENTRY: af.patchy},
    )

    with pytest.raises(pl.exceptions.ComputeError) as refused:
        af.collect()

    assert str(refused.value) == (
        f"StateGraph 'seed_missing': entry= '{AT_ENTRY}' (af.patchy) is missing for "
        "one or more policies. It is the value fixed when each life entered "
        "'disabled', and a rate or a pattern reads it. Supply it for every policy."
    )


def test_a_flag_at_entry_seeded_from_a_flag_stays_as_passed() -> None:
    """The record reads the value at entry as a flag, so the seed needs no writing."""
    af = _projected()
    g = _declare(
        af,
        "seeded_as_declared",
        KEYS["a flag fixed on entry from a stored column"],
        "a rate",
        "claims open at valuation",
    )
    af.dead = g.occupancy(
        af, state="dead", **_valuation(af, g, "claims open at valuation")
    )
    collected = af.collect()
    document = json.loads(GraphExporter(af).export(collected, profile="executable"))
    case = _case("seeded_as_declared", document, collected, "dead")
    (_months, seed) = next(
        part["args"]
        for part in _trees_within(case["expr"])
        if part.get("name") == "state_graph.occupancy"
    )
    assert seed == {"op": "col", "name": "smoker"}
    assert verify(case) == []


def test_a_flag_only_the_valuing_frame_shows_is_read_and_the_reader_refuses() -> None:
    """Declared where the column is a number, valued where it is a flag.

    The payload is free of any frame, so the record holds what the declaration
    held, and the reader refuses that document with ``lookup-key-type``. On the
    frame the key is read as its 0 or 1, so the answer is the hand's. No value
    is wrong and no refusal is raised at the frame.
    """
    declared_on = _projected(_book().with_columns(pl.col("numbered").alias("held")))
    g = StateGraph("kind_moved", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", declared_on.inc)
    g.probability("disabled", "dead", FLAGS.lookup(w=_fixed(g, declared_on.held)))

    af = _projected(_book().with_columns(pl.col("smoker").alias("held")))
    af.dead = g.occupancy(af, state="dead")
    collected = af.collect()

    book = _book()
    for got, inc, smoker in zip(
        collected["dead"].to_list(), book["inc"], book["smoker"], strict=True
    ):
        assert got == pytest.approx(
            _by_hand(inc, smoker=smoker)[0], rel=SLICE_TOLERANCE, abs=1e-14
        )
    document = json.loads(GraphExporter(af).export(collected, profile="executable"))
    case = _case("kind_moved", document, collected, "dead")
    case["inputs"]["held"] = {"dtype": "bool", "values": collected["held"].to_list()}
    assert verify(case) == ["unexpected refusal: lookup-key-type"]


def test_the_kit_holds_a_flag_key_the_producer_wrote() -> None:
    """A published case carries a stored flag and ``not_``, each as its number."""
    bundle = json.loads(
        (
            Path(gaspatchio.__file__).parent / "schemas/vectors/state-graph.json"
        ).read_text("utf-8")
    )
    case = next(c for c in bundle["cases"] if c["id"] == KIT_CASE)
    (payload,) = case["compilations"].values()
    (lookup,) = _lookups_of(payload)
    (settled, smoker) = lookup["args"]
    one = op_node_to_json(Lit(1.0))
    assert smoker == {
        "op": "binop",
        "kind": "mul",
        "left": {"op": "at_entry", "name": "smoker_at_claim"},
        "right": one,
    }
    assert (settled["kind"], settled["left"]["name"]) == ("mul", "not_")
    assert case["inputs"]["smoker"]["dtype"] == "bool"
    assert verify(case) == []


# --- which lines the fingerprint hears ------------------------------------------


def _key_from_when(af: ActuarialFrame, c: ExpressionProxy) -> ExpressionProxy:
    """Return a key off the clock that names its flag column only in its branches."""
    return when(c >= 1).then(af.smoker).otherwise(af.smoker)


def _literal_rates(af: ActuarialFrame, name: str = "heard") -> StateGraph:
    """Declare a product whose one read of the frame is the ``when()`` in its key."""
    g = StateGraph(name, states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.1)
    g.probability(
        "disabled", "dead", FLAGS.lookup(w=_key_from_when(af, g.time_in("disabled")))
    )
    return g


def _a_line_with_no_frame(af: ActuarialFrame, name: str) -> StateGraph:
    """Declare a product whose rate holds no frame: its first operand has none."""
    g = StateGraph(name, states=["active", "disabled", "dead"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    g.probability("active", "disabled", 0.1)
    g.probability(
        "disabled",
        "dead",
        (on_claim >= 0) * FLAGS.lookup(w=_key_from_when(af, on_claim)),
    )
    return g


def test_a_key_built_from_when_speaks_for_its_own_column() -> None:
    """No other line reads the frame, and the document still holds a number."""
    af = _projected()
    g = _literal_rates(af)
    (lookup,) = _lookups_of(compile_product(g).product)
    (operand,) = lookup["args"]
    assert operand["kind"] == "mul", operand

    af.dead = g.occupancy(af, state="dead")
    collected = af.collect()
    document = json.loads(GraphExporter(af).export(collected, profile="executable"))
    assert verify(_case("heard", document, collected, "dead")) == []


def test_a_key_behind_an_operator_with_no_frame_is_still_written() -> None:
    """The key's own ``when()`` knows its column, whatever is written around it."""
    af = _projected()
    g = _a_line_with_no_frame(af, "behind_an_operator")
    (lookup,) = _lookups_of(compile_product(g).product)
    (operand,) = lookup["args"]
    assert operand["kind"] == "mul", operand

    af.dead = g.occupancy(af, state="dead")
    collected = af.collect()
    document = json.loads(GraphExporter(af).export(collected, profile="executable"))
    assert verify(_case("behind_an_operator", document, collected, "dead")) == []


def test_a_when_on_no_frame_holds_none_for_its_branches() -> None:
    """A state graph's need leaves the public door: the chain's frame is its own."""
    af = _projected()
    chain = when(pl.col("smoker")).then(af.q).otherwise(0.0)
    assert chain._parent is None  # noqa: SLF001 -- what every later read of it turns on


def test_a_when_on_no_frame_is_still_lowered_on_the_frame_it_is_assigned_to() -> None:
    """A name that is one value on the branch's frame and a list on this one."""
    other = ActuarialFrame(pl.DataFrame({"flag": [True, False], "v": [1.0, 2.0]}))
    here = ActuarialFrame(
        pl.DataFrame({"flag": [True, False], "v": [[1.0, 2.0], [3.0, 4.0]]})
    )
    here.y = when(pl.col("flag")).then(other.v).otherwise(0.0)
    assert here.collect()["y"].to_list() == [[1.0, 2.0], [0.0, 0.0]]


def test_a_column_s_kind_tells_two_keys_built_from_when_apart() -> None:
    """Every other line a literal: a flag and a number are two trees."""
    flagged = _literal_rates(_projected())
    numbered = _literal_rates(
        _projected(_book().with_columns(pl.col("numbered").alias("smoker")))
    )
    assert flagged.fingerprint() != numbered.fingerprint()


@pytest.mark.parametrize("paid", ["a number", "a column", "the flag column"])
def test_an_amount_never_enters_a_flag_key_s_fingerprint(paid: str) -> None:
    """A payment's amount multiplies the stream outside the product."""
    amounts: dict[str, Callable[[ActuarialFrame], object]] = {
        "a number": lambda _af: 250.0,
        "a column": lambda af: af.q,
        "the flag column": lambda af: af.smoker,
    }

    def declared(
        declare: Callable[[ActuarialFrame, str], StateGraph],
        amount: Callable[[ActuarialFrame], object],
    ) -> str:
        af = _projected()
        g = declare(af, "paid")
        g.pays(amount(af), while_in="disabled", timing="end_of_period", name="benefit")
        return g.fingerprint()

    for declare in (_literal_rates, _a_line_with_no_frame):
        assert declared(declare, lambda _af: 100.0) == declared(declare, amounts[paid])


def _a_refused_entry(g: StateGraph, af: ActuarialFrame) -> None:
    g.at_entry("disabled", af.smoker * 1.0 + g.time_in("disabled"), name="refused")


def _a_refused_payment(g: StateGraph, af: ActuarialFrame) -> None:
    g.pays(
        af.smoker * 1.0 + g.time_in("disabled"),
        while_in="disabled",
        timing="end_of_period",
        name="refused",
    )


def _a_refused_rate(g: StateGraph, af: ActuarialFrame) -> None:
    g.probability(
        "active",
        "dead",
        when(af.smoker).then(0.1).otherwise(0.2) * (g.time_in("disabled") + 1),
    )


def _a_refused_pattern(g: StateGraph, af: ActuarialFrame) -> None:
    g.pays(
        1.0,
        on=("disabled", "dead"),
        name="refused",
        pattern=af.smoker * 0.1 + g.time_in("disabled"),
    )


@pytest.mark.parametrize(
    "refused",
    [_a_refused_entry, _a_refused_payment, _a_refused_rate, _a_refused_pattern],
)
@pytest.mark.parametrize("declare", [_literal_rates, _a_line_with_no_frame])
def test_a_refused_line_leaves_a_flag_key_s_fingerprint(
    declare: Callable[[ActuarialFrame, str], StateGraph],
    refused: Callable[[StateGraph, ActuarialFrame], None],
) -> None:
    """A model that catches a refusal has declared nothing by that line."""
    af = _projected()
    g = declare(af, "refused_line")
    before = g.fingerprint()

    with pytest.raises(ValidationError):
        refused(g, af)

    assert g.fingerprint() == before


@pytest.mark.parametrize(
    "assigned",
    [
        ("number", "flag"),
        ("flag", "number"),
    ],
)
def test_a_line_either_side_of_a_column_s_assignment_leaves_a_fingerprint(
    assigned: tuple[str, str],
) -> None:
    """Another line reads the column before or after it changes kind.

    The kind is the one the key's own line read, so the line moving leaves the
    tree where it stands.
    """

    def held(af: ActuarialFrame, kind: str) -> ExpressionProxy:
        return af.numbered.is_not_null() if kind == "flag" else af.numbered * 2.0

    def declared(*, line_first: bool) -> str:
        af = _projected()
        af.rewritten = held(af, assigned[0])
        g = StateGraph("assigned", states=["active", "disabled", "dead"])
        g.clock("disabled")
        if line_first:
            g.probability("active", "disabled", af.rewritten * 0.01)
        af.rewritten = held(af, assigned[1])
        g.probability(
            "disabled",
            "dead",
            FLAGS.lookup(
                w=when(g.time_in("disabled") >= 1)
                .then(af.rewritten)
                .otherwise(af.rewritten)
            ),
        )
        if not line_first:
            g.probability("active", "disabled", af.rewritten * 0.01)
        return g.fingerprint()

    assert declared(line_first=True) == declared(line_first=False)


def test_a_flag_key_s_table_off_0_and_1_moves_the_fingerprint() -> None:
    """The one table move that does: the tree is written against the table's keys.

    The table cannot be valued, so no published fingerprint moves with it.
    """

    def declared(table: Table) -> StateGraph:
        af = _projected()
        g = StateGraph("keys_moved", states=["active", "disabled", "dead"])
        g.clock("disabled")
        g.probability("active", "disabled", af.inc)
        g.probability("disabled", "dead", table.lookup(w=g.time_in("disabled") >= 1))
        return g

    written = declared(_flag_table("flag_keys_moved_01", [0, 1], [0.1, 0.2]))
    refused = declared(_flag_table("flag_keys_moved_12", [1, 2], [0.1, 0.2]))
    (one,) = _lookups_of(compile_product(written).product)
    (other,) = _lookups_of(compile_product(refused).product)
    assert one["args"] != other["args"]


# --- a product with no flag key --------------------------------------------------


def test_a_product_with_no_flag_key_is_written_as_it_always_was() -> None:
    """Its bytes and its fingerprint, as they stood before flags were written."""
    table = Table(
        name="no_flag_key_select",
        source=pl.DataFrame(
            {
                "age_at_claim": [40, 40, 41, 41],
                "claim_month": [0, 1, 0, 1],
                "ctr": [0.08, 0.06, 0.09, 0.07],
            }
        ),
        dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
        value="ctr",
    )
    af = _projected()
    af.whole_age = af.q * 0 + 40
    g = StateGraph("no_flag_key", states=["active", "disabled", "dead"])
    g.clock("disabled")
    at_claim = g.at_entry("disabled", af.whole_age, name="age_at_claim")
    on_claim = g.time_in("disabled")
    g.probability("active", "disabled", af.inc)
    g.probability(
        "disabled",
        "dead",
        table.lookup(age_at_claim=at_claim, claim_month=on_claim.clip(0, 1)),
    )
    g.pays(
        1.0,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=when(on_claim >= 1).then(1.0).otherwise(0.0),
    )
    compiled = compile_product(g)
    written = json.dumps(compiled.product, sort_keys=True, allow_nan=False)
    assert source_sha_of({"written": written}) == NO_FLAG_KEY_PAYLOAD
    assert compiled.fingerprint == NO_FLAG_KEY_FINGERPRINT


NO_FLAG_KEY_PAYLOAD = (
    "sha256:865125057da4260804985b8ea48ff4df0aa112337f98d50777ddf70c57f62a86"
)
NO_FLAG_KEY_FINGERPRINT = (
    "sha256:8fd91b20e323ba5bdbeb794aad4f57586a71e5c44d723c3e05092ac784d3e66f"
)


# --- a flag against keys that are not 0 and 1 ------------------------------------

_ON_CLAIM = "g.time_in('disabled') >= 1"
_REFUSED_BY_CODES = (
    "Error setting column 'answer': {line}: Table 'flag_keys_codes' cannot be "
    "looked up on dimension 'w' with a flag: {said} is true or false, which reads "
    "as 1 or 0, and this table's keys are 1, 2. A flag against keys that are not 0 "
    "and 1 would read as a code it was never meant as (a 1/2 smoker code would "
    "answer true as the non-smoker's row). The key is read on the state graph's "
    "cells, where no column of the model points holds it, so write the code the "
    "table means in the rate itself: look the table up by {key}, with the codes "
    "the table uses. Value type: ExpressionProxy"
)
_REFUSED_BY_TEXT = {
    "a rate": (
        "Error setting column 'answer': the rate on 'disabled' -> 'dead': Table "
        "'flag_keys_letters' cannot be looked up on dimension 'w' with a flag: "
        "{said} is true or false, and this table holds the dimension's keys as "
        "text, so no key would ever match. The key is read on the state graph's "
        "cells, where no column of the model points holds it, so write the key the "
        "table means in the rate itself: look the table up by {key}, answering the "
        "table's own key for true and for false. Value type: ExpressionProxy"
    ),
    "a payment pattern": (
        "Error setting column 'answer': the pattern of 'benefit': Table "
        "'flag_keys_letters' cannot be looked up on dimension 'w' with flags "
        "(Boolean): {held} holds them, and the table holds 'w' as text (String). A "
        "key of that kind never equals one of these, so it is refused rather than "
        "reported as a miss. Convert the key while setting up the model points: "
        "pl.when(pl.col('key')).then(<the label for true>).... Value type: "
        "ExpressionProxy"
    ),
}
_LINES = {
    "a rate": "the rate on 'disabled' -> 'dead'",
    "a payment pattern": "the pattern of 'benefit'",
}


def _keyed_by(place: str, table: Table, flag: str, name: str) -> tuple[Any, Any]:
    af = _projected()
    g = StateGraph(name, states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", af.inc)
    key = g.time_in("disabled") >= 1 if flag == "on the clock" else _fixed(g, af.smoker)
    if place == "a rate":
        g.probability("disabled", "dead", table.lookup(w=key))
    else:
        g.probability("disabled", "dead", 0.25)
        g.pays(
            1.0,
            while_in="disabled",
            timing="end_of_period",
            name="benefit",
            pattern=table.lookup(w=key),
        )
    return af, g


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize(
    ("flag", "said", "key"),
    [
        ("on the clock", _ON_CLAIM, f"when({_ON_CLAIM}).then(2).otherwise(1)"),
        (
            "at entry",
            f"the value at entry '{AT_ENTRY}'",
            (
                f"a when() on the value at entry '{AT_ENTRY}' that answers the code "
                "for true and for false"
            ),
        ),
    ],
)
def test_a_flag_against_codes_is_refused_as_it_always_was(
    place: str, flag: str, said: str, key: str
) -> None:
    af, g = _keyed_by(place, CODES, flag, f"against_codes_{len(flag)}_{len(place)}")
    with pytest.raises(TypeError) as refused:
        af.answer = g.occupancy(af, state="dead")
    assert str(refused.value) == _REFUSED_BY_CODES.format(
        line=_LINES[place], said=said, key=key
    )


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize(
    ("flag", "said", "held", "key"),
    [
        (
            "on the clock",
            _ON_CLAIM,
            "the key",
            f"when({_ON_CLAIM}).then(...).otherwise(...)",
        ),
        (
            "at entry",
            f"the value at entry '{AT_ENTRY}'",
            f"the value at entry '{AT_ENTRY}'",
            f"a when() on the value at entry '{AT_ENTRY}'",
        ),
    ],
)
def test_a_flag_against_text_is_refused_as_it_always_was(
    place: str, flag: str, said: str, held: str, key: str
) -> None:
    af, g = _keyed_by(place, LETTERS, flag, f"against_text_{len(flag)}_{len(place)}")
    with pytest.raises(TypeError) as refused:
        af.answer = g.occupancy(af, state="dead")
    assert str(refused.value) == _REFUSED_BY_TEXT[place].format(
        said=said, held=held, key=key
    )


# --- the reference: an exact recursion by hand ------------------------------------


def _hand_product(af: ActuarialFrame) -> StateGraph:
    """Declare a claim whose ending and whose payment each read a flag key.

    A claim ends at 50% a month for a smoker at claim and 25% otherwise. A
    benefit of 1 is paid at the end of each month on claim, at 0.25 in the first
    month and 0.5 after.
    """
    g = StateGraph("by_hand", states=["active", "disabled", "dead"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    g.probability("active", "disabled", af.inc)
    g.probability("disabled", "dead", FLAGS.lookup(w=_fixed(g, af.smoker)))
    g.pays(
        1.0,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=FLAGS.lookup(w=(on_claim >= 1) & (on_claim < PERIODS)),
    )
    return g


def _by_hand(
    inc: float, *, smoker: bool
) -> tuple[list[float], list[float], list[float]]:
    """Return the lives dead, the cash and the reserve held, by plain recursion.

    Forward: a life is active with probability ``active``, and ``claims[d]`` is
    the probability of a claim ``d`` periods old. Backward from V(T) = 0:
    V(t, d) = v (pay(d) + (1 - end) V(t + 1, d + 1)).
    """
    end = TRUE_RATE if smoker else FALSE_RATE
    v = (1.0 + DISCOUNT) ** -PERIOD_YEARS

    def pay(d: int) -> float:
        return TRUE_RATE if 1 <= d < PERIODS else FALSE_RATE

    active = 1.0
    claims: list[float] = [0.0] * (PERIODS + 1)
    dead = [0.0]
    cash: list[float] = []
    walked: list[list[float]] = []
    for _ in range(PERIODS):
        walked.append(list(claims))
        cash.append(sum(claims[d] * pay(d) for d in range(PERIODS)))
        died = sum(claims) * end
        aged = [0.0, *(lives * (1.0 - end) for lives in claims[:-1])]
        aged[0] = active * inc
        claims, active = aged, active * (1.0 - inc)
        dead.append(dead[-1] + died)
    cash.append(0.0)
    walked.append(list(claims))

    values = [0.0] * (PERIODS + 2)
    held = [0.0] * (PERIODS + 1)
    for t in range(PERIODS - 1, -1, -1):
        following = values
        values = [0.0] * (PERIODS + 2)
        for d in range(PERIODS + 1):
            values[d] = v * (pay(d) + (1.0 - end) * following[d + 1])
        held[t] = sum(walked[t][d] * values[d] for d in range(PERIODS + 1))
    return dead, cash, held


def test_a_flag_key_product_is_held_to_a_recursion_by_hand() -> None:
    """The producer's columns and the reader's, each against the hand, at 1e-10."""
    af = _projected()
    g = _hand_product(af)
    af.dead = g.occupancy(af, state="dead")
    af.cash = g.cashflow(af, "benefit")
    af.held = g.held_reserve(af, state="disabled", discount=DISCOUNT)
    collected = af.collect()
    document = json.loads(GraphExporter(af).export(collected, profile="executable"))

    book = _book()
    hand = [
        _by_hand(inc, smoker=smoker)
        for inc, smoker in zip(book["inc"], book["smoker"], strict=True)
    ]
    for position, column in enumerate(("dead", "cash", "held")):
        want = [row[position] for row in hand]
        for got, expected in zip(collected[column].to_list(), want, strict=True):
            assert got == pytest.approx(expected, rel=SLICE_TOLERANCE, abs=1e-14)
        case = _case(f"by_hand_{column}", document, collected, column)
        case["expected"]["values"] = want
        case["comparison"] = {"atol": 1e-14, "rtol": SLICE_TOLERANCE}
        assert verify(case) == [], column


def test_the_hand_s_product_keeps_its_keys_as_numbers_in_the_record() -> None:
    compiled = compile_product(_hand_product(_projected()))
    lookups = _lookups_of(compiled.product)
    assert len(lookups) == 2
    for lookup in lookups:
        (operand,) = lookup["args"]
        assert operand["kind"] == "mul", operand


def test_a_record_holds_no_tree_it_cannot_read_back() -> None:
    """Every written tree is the op-tree it says, so a consumer rebuilds it whole."""
    compiled = compile_product(_hand_product(_projected()))
    for lookup in _lookups_of(compiled.product):
        rebuilt = payload_tree_from_json(lookup)
        assert op_node_to_json(rebuilt) == lookup
        assert any(
            isinstance(part, Lit) and part.value == 1.0 for part in walk(rebuilt)
        )
