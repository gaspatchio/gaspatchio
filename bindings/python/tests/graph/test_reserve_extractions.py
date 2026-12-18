# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A column valuing a declared product says which of its quantities it holds.

A product is read four ways: its lives in a state, a stream's cash, the
reserve held in a state for a stream and a stream's value at the start. The
line's ``extracts`` names the product's node, the quantity -- occupancy's too --
and the state and stream the quantity takes, and ``validate`` holds the record
to the product's payload: a state it declares, a stream it pays or collects,
the shape the quantity has. A reserve line reads the product's node and its
own seeds and discount; a filter on one is named by its stream. The reserve's
doors arrive with their rows, so these tests build the three new calls
directly, each over the read of the product's lives, so the frame lays the one
fold the call names.
"""

from __future__ import annotations

import copy
import datetime
import json
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape
from gaspatchio._canonical import short_fingerprint
from gaspatchio._semantic.ir import BinOp, Call, Col, OpNode
from gaspatchio.column.proxy_aware_expr import ProxyAwareExpr
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.graph.edges import (
    EXTRACTIONS,
    STATE_GRAPH_EXTRACTIONS,
    STATE_GRAPH_QUANTITIES,
    valuation_operands,
)
from gaspatchio.frame.graph.graph_builder import _read_by, _read_said
from gaspatchio.frame.graph.graph_builder import fold as fold_graph
from gaspatchio.frame.graph.graph_models import Extraction
from gaspatchio.frame.graph.lineage import Lineage
from gaspatchio.frame.graph.selection import _read_named
from gaspatchio.frame.lowering import artefacts
from gaspatchio.frame.lowering.state_graph_spec import STATE_GRAPH_DOORS
from gaspatchio.multistate import StateGraph

START = datetime.date(2025, 1, 31)
BOOK = pl.DataFrame(
    {
        "policy_id": [1, 2],
        "inception": [0.125, 0.0625],
        "death": [0.0625, 0.03125],
        "benefit": [100.0, 200.0],
        "premium": [10.0, 20.0],
        "val_rate": [0.04, 0.05],
    }
)


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


@pytest.fixture
def af() -> ActuarialFrame:
    return ActuarialFrame(BOOK).projection.set(
        start_date=START, n_periods=3, frequency="monthly"
    )


@pytest.fixture
def g(af: ActuarialFrame) -> StateGraph:
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(
        af.benefit, while_in="disabled", timing="beginning_of_period", name="benefit"
    )
    g.collects(
        af.premium, while_in="active", timing="beginning_of_period", name="premium"
    )
    return g


def _call(
    af: ActuarialFrame,
    g: StateGraph,
    identifier: str,
    *,
    payment: str,
    state: str | None = None,
    discount: OpNode | None = None,
) -> tuple[Call, pl.Expr]:
    """Return a valuing call as its door will write it, and the lives' expression.

    The call carries the product's run and ``given`` as occupancy's does, then
    ``state`` where the quantity takes one, then ``payment``; its operands are
    the seeds, then the discount where the quantity reads one.
    """
    lives = g.occupancy(af, state=state or "active")
    read = lives._node  # noqa: SLF001
    assert isinstance(read, Call)
    attrs = [(key, value) for key, value in read.attrs if key != "state"]
    if state is not None:
        attrs.append(("state", state))
    attrs.append(("payment", payment))
    operands = read.args if discount is None else (*read.args, discount)
    return Call(identifier, operands, tuple(attrs)), lives._expr  # noqa: SLF001


def _line(af: ActuarialFrame, node: OpNode, expr: pl.Expr) -> ProxyAwareExpr:
    """Return a line carrying ``node`` as its tree, over a fold the frame lays."""
    return ProxyAwareExpr.wrap(expr, node=node, parent=af)


def _reserve_lines(af: ActuarialFrame, g: StateGraph) -> None:
    """Value the product four ways, and recombine a reserve by hand."""
    af.on_claim = g.occupancy(af, state="disabled")
    held, lives = _call(
        af,
        g,
        "state_graph.held",
        payment="benefit",
        state="disabled",
        discount=Col("val_rate"),
    )
    collected, _ = _call(
        af,
        g,
        "state_graph.held",
        payment="premium",
        state="disabled",
        discount=Col("val_rate"),
    )
    cash, _ = _call(af, g, "state_graph.cashflow", payment="benefit")
    start, _ = _call(
        af, g, "state_graph.value0", payment="premium", discount=Col("val_rate")
    )
    af.held_benefit = _line(af, held, lives)
    af.cash_benefit = _line(af, cash, lives)
    af.value_premium = _line(af, start, lives)
    af.dlr = _line(
        af,
        BinOp(
            "sub",
            BinOp("mul", held, Col("benefit")),
            BinOp("mul", collected, Col("premium")),
        ),
        lives * pl.col("benefit") - lives * pl.col("premium"),
    )
    af.twice = _line(af, BinOp("add", held, held), lives + lives)


def _exported(af: ActuarialFrame) -> dict[str, Any]:
    return json.loads(GraphExporter(af).export(profile="audit", include_source=False))


def _node(document: dict[str, Any], node_id: str) -> dict[str, Any]:
    (found,) = [node for node in document["nodes"] if node["id"] == node_id]
    return found


def _errors(document: dict[str, Any]) -> list[str]:
    report = validate_artifact(document)
    return [f.message for f in report.findings if f.severity == "error"]


# --- the four calls are extractions ----------------------------------------------------


def test_every_read_of_a_product_is_an_extraction_of_one_quantity() -> None:
    assert dict(STATE_GRAPH_QUANTITIES) == {
        "state_graph.occupancy": "occupancy",
        "state_graph.cashflow": "cashflow",
        "state_graph.held": "held",
        "state_graph.value0": "value0",
        "state_graph.movements": "movements",
    }
    assert STATE_GRAPH_EXTRACTIONS == frozenset(STATE_GRAPH_DOORS)
    assert STATE_GRAPH_EXTRACTIONS <= EXTRACTIONS
    held = Call("state_graph.held", (Col("months"), Col("val_rate")), ())
    assert valuation_operands(held) == (Col("months"), Col("val_rate"))


def test_each_line_states_its_quantity_its_state_and_its_stream(
    af: ActuarialFrame, g: StateGraph
) -> None:
    _reserve_lines(af, g)
    graph = fold_graph(af)
    product = f"state_graph:{short_fingerprint(g.fingerprint())}"

    def extracts(column: str) -> tuple[Extraction, ...] | None:
        return graph.nodes[f"{column}@1"].data.extracts

    assert extracts("on_claim") == (
        Extraction(compilation=product, state="disabled", quantity="occupancy"),
    )
    held = Extraction(
        compilation=product, state="disabled", payment="benefit", quantity="held"
    )
    assert extracts("held_benefit") == (held,)
    assert extracts("cash_benefit") == (
        Extraction(compilation=product, payment="benefit", quantity="cashflow"),
    )
    assert extracts("value_premium") == (
        Extraction(compilation=product, payment="premium", quantity="value0"),
    )
    assert extracts("dlr") == (
        held,
        Extraction(
            compilation=product, state="disabled", payment="premium", quantity="held"
        ),
    )
    assert extracts("twice") == (held,)
    assert graph.nodes["dlr@1"].data.reads == (
        product,
        "val_rate",
        "benefit",
        "premium",
    )
    assert graph.nodes["cash_benefit@1"].data.reads == (product,)


def test_the_wire_writes_each_record_with_the_members_it_carries(
    af: ActuarialFrame, g: StateGraph
) -> None:
    _reserve_lines(af, g)
    document = _exported(af)
    product = f"state_graph:{short_fingerprint(g.fingerprint())}"

    assert _node(document, "on_claim@1")["extracts"] == {
        "compilation": product,
        "state": "disabled",
        "quantity": "occupancy",
    }
    assert _node(document, "cash_benefit@1")["extracts"] == {
        "compilation": product,
        "payment": "benefit",
        "quantity": "cashflow",
    }
    assert _node(document, "dlr@1")["extracts"] == [
        {
            "compilation": product,
            "state": "disabled",
            "payment": "benefit",
            "quantity": "held",
        },
        {
            "compilation": product,
            "state": "disabled",
            "payment": "premium",
            "quantity": "held",
        },
    ]
    assert _errors(document) == []


def test_a_discount_column_moves_the_reserve_lines_and_not_the_lives(
    af: ActuarialFrame, g: StateGraph
) -> None:
    _reserve_lines(af, g)
    affected = set(af.graph.affected("val_rate"))
    assert {"held_benefit@1", "value_premium@1", "dlr@1"} <= affected
    assert "on_claim@1" not in affected
    assert "cash_benefit@1" not in affected


def test_lineage_seeds_forward_questions_from_a_rollforward_s_balances_only(
    af: ActuarialFrame, g: StateGraph
) -> None:
    _reserve_lines(af, g)
    lineage = Lineage.of_graph(fold_graph(af))
    from_document = Lineage.of_document(_exported(af)["nodes"])
    for held in (lineage, from_document):
        for column in ("on_claim", "held_benefit", "cash_benefit", "dlr"):
            assert held._nodes[f"{column}@1"].extracts == (), column  # noqa: SLF001


# --- validate holds the record to the payload ---------------------------------------------


@pytest.mark.parametrize(
    ("node_id", "edit", "said"),
    [
        (
            "held_benefit@1",
            {"payment": "pension"},
            "and 'state_graph:{p}' pays and collects no stream named 'pension': "
            "its streams are 'benefit', 'premium'",
        ),
        (
            "held_benefit@1",
            {"state": None},
            "held names both the state its reserve is held in and the stream",
        ),
        (
            "cash_benefit@1",
            {"state": "disabled"},
            "cashflow names a stream and no state",
        ),
        (
            "value_premium@1",
            {"state": "active"},
            "value0 names a stream and no state",
        ),
        (
            "on_claim@1",
            {"payment": "benefit"},
            "occupancy names a state and no stream",
        ),
        (
            "on_claim@1",
            {"quantity": None},
            "names no quantity it holds",
        ),
        (
            "held_benefit@1",
            {"state": "retired"},
            "holds the reserve held in 'retired' for 'benefit' of the state graph "
            "'state_graph:{p}', and 'state_graph:{p}' declares no such state",
        ),
    ],
    ids=[
        "an unknown stream",
        "a reserve in no state",
        "cash in a state",
        "a value at the start in a state",
        "lives of a stream",
        "no quantity",
        "an unknown state",
    ],
)
def test_validate_holds_a_product_s_extraction_to_its_payload(
    af: ActuarialFrame, g: StateGraph, node_id: str, edit: dict[str, Any], said: str
) -> None:
    _reserve_lines(af, g)
    document = _exported(af)
    record = _node(document, node_id)["extracts"]
    for key, value in edit.items():
        if value is None:
            record.pop(key)
        else:
            record[key] = value
    messages = _errors(document)
    expected = said.format(p=short_fingerprint(g.fingerprint()))
    assert any(expected in message for message in messages), messages


@pytest.mark.parametrize(
    "payments", [None, []], ids=["left out of the payload", "written empty"]
)
def test_a_stream_of_a_product_stating_no_streams_is_found(
    af: ActuarialFrame, g: StateGraph, payments: list[Any] | None
) -> None:
    """A payload with no streams is not one the record goes unchecked against."""
    _reserve_lines(af, g)
    document = _exported(af)
    product = f"state_graph:{short_fingerprint(g.fingerprint())}"
    payload = _node(document, product)["state_graph"]
    if payments is None:
        del payload["payments"]
    else:
        payload["payments"] = payments
    _node(document, "held_benefit@1")["extracts"]["payment"] = "pension"
    messages = _errors(document)
    assert any(
        "pays and collects no stream named 'pension': its streams are none" in message
        for message in messages
    ), messages


@pytest.mark.parametrize(
    ("edit", "said"),
    [
        ({"state": None}, "holds the reserve held for 'benefit' of the state graph"),
        ({"payment": None}, "holds the reserve held in 'disabled' for a stream of"),
        ({"quantity": None}, "holds a quantity of the state graph"),
    ],
    ids=["no state", "no stream", "no quantity"],
)
def test_a_record_its_column_does_not_read_is_said_as_far_as_it_goes(
    af: ActuarialFrame, g: StateGraph, edit: dict[str, None], said: str
) -> None:
    """A member the record left out is not printed as the word None."""
    _reserve_lines(af, g)
    document = _exported(af)
    node = _node(document, "held_benefit@1")
    node["reads"].remove(f"state_graph:{short_fingerprint(g.fingerprint())}")
    for key in edit:
        node["extracts"].pop(key)
    messages = [m for m in _errors(document) if "is not among what it reads" in m]
    assert messages, _errors(document)
    assert any(said in message for message in messages), messages
    assert not any("None" in message for message in messages), messages


def test_a_quantity_on_a_node_that_is_no_product_is_found(
    af: ActuarialFrame, g: StateGraph
) -> None:
    _reserve_lines(af, g)
    document = _exported(af)
    _node(document, "held_benefit@1")["extracts"]["compilation"] = "val_rate"
    messages = _errors(document)
    assert any(
        "holds the quantity 'held' of 'val_rate', which is not a declared state graph"
        in message
        for message in messages
    ), messages


@pytest.mark.parametrize(
    "edit",
    [{"amount": "benefit"}, {"quantity": "lives"}],
    ids=["a member", "a quantity"],
)
def test_the_schema_refuses_what_an_extraction_cannot_carry(
    af: ActuarialFrame, g: StateGraph, edit: dict[str, str]
) -> None:
    _reserve_lines(af, g)
    document = _exported(af)
    _node(document, "cash_benefit@1")["extracts"].update(edit)
    report = validate_artifact(copy.deepcopy(document))
    assert not report.ok
    assert any(finding.section == "schema" for finding in report.findings), (
        report.findings
    )


# --- a filter on a reserve ----------------------------------------------------------------

_READ = "state_graph:abcdef012345"
_FINGERPRINT = "sha256:abcdef012345" + "0" * 52


def _read(name: str, **attrs: str) -> dict[str, Any]:
    return {
        "op": "call",
        "name": name,
        "args": [],
        "attrs": {"fingerprint": _FINGERPRINT, **attrs},
    }


# --- a refusal says what the line reads -----------------------------------------------


def _valuing(af: ActuarialFrame, g: StateGraph, identifier: str) -> ProxyAwareExpr:
    """Return a line reading ``identifier``, as ``_call`` writes it."""
    held = identifier == "state_graph.held"
    node, lives = _call(
        af,
        g,
        identifier,
        payment="benefit",
        state="disabled" if held else None,
        discount=None if identifier == "state_graph.cashflow" else Col("val_rate"),
    )
    return _line(af, node, lives)


@pytest.mark.parametrize(
    ("identifier", "said"),
    [
        ("state_graph.cashflow", "the cash of 'benefit'"),
        ("state_graph.held", "the reserve held in 'disabled' for 'benefit'"),
        ("state_graph.value0", "the value at the start of 'benefit'"),
    ],
    ids=["cash", "a reserve", "a value at the start"],
)
def test_a_refusal_of_a_product_never_valued_says_what_the_line_reads(
    af: ActuarialFrame,
    g: StateGraph,
    monkeypatch: pytest.MonkeyPatch,
    identifier: str,
    said: str,
) -> None:
    af.line = _valuing(af, g, identifier)
    monkeypatch.setattr(artefacts, "_STATE_GRAPHS", {})
    with pytest.raises(ValueError, match="never valued in this process") as refused:
        fold_graph(af)
    assert f"This model reads {said} of a state graph (" in str(refused.value)
    assert "the lives" not in str(refused.value)


def test_a_refusal_of_two_projections_says_what_each_line_reads(
    af: ActuarialFrame, g: StateGraph
) -> None:
    af.cash_a = _valuing(af, g, "state_graph.cashflow")
    moved = af.projection.set(
        start_date=START + datetime.timedelta(days=31), n_periods=3, frequency="monthly"
    )
    moved.held_other = _valuing(moved, g, "state_graph.held")
    with pytest.raises(ValueError, match="is valued on two projections") as refused:
        fold_graph(moved)
    said = str(refused.value)
    assert (
        "the cash of 'benefit' the column 'cash_a' reads on one, and the reserve "
        "held in 'disabled' for 'benefit' the column 'held_other' reads on the other"
    ) in said
    assert "lives" not in said


@pytest.mark.parametrize(
    ("reader", "said"),
    [
        ("cash_a", "the cash of 'benefit' the column 'cash_a' reads"),
        (None, "the cash of 'benefit' a step choosing the rows reads"),
    ],
    ids=["a column", "a step"],
)
def test_a_record_reading_a_product_is_named_by_what_it_reads(
    reader: str | None, said: str
) -> None:
    read = Call("state_graph.cashflow", (), (("payment", "benefit"),))
    assert _read_by(_read_said(read), reader) == said


def test_a_read_of_the_lives_is_still_said_as_the_lives() -> None:
    assert _read_said(Call("state_graph.occupancy", (), (("state", "disabled"),))) == (
        "the lives"
    )


def test_a_filter_on_a_reserve_is_named_by_its_stream_and_its_state() -> None:
    nodes = {_READ: {"state_graph": {"name": "ip"}}}
    step = {
        "expr": {
            "op": "binop",
            "kind": "gt",
            "left": _read("state_graph.held", state="disabled", payment="benefit"),
            "right": {"op": "lit", "value": 0.0},
        }
    }
    assert _read_named(step, _READ, nodes) == (
        f"the reserve held in 'disabled' for 'benefit' of StateGraph 'ip' ({_READ})"
    )


@pytest.mark.parametrize("field", ["occ_1", "cf_0", "held_1_0", "v0_0"])
def test_a_filter_on_a_raw_chain_is_named_by_the_valuation(field: str) -> None:
    """A fold's column says no quantity the model wrote, so none is claimed."""
    nodes = {_READ: {"state_graph": {"name": "ip"}}}
    column = f"__state_graph_{'0' * 16}_{'0' * 8}_{field}"
    step = {"expr": {"op": "engine_native", "text": "...", "deps": [column]}}
    assert (
        _read_named(step, _READ, nodes) == f"the valuation of StateGraph 'ip' ({_READ})"
    )


def test_a_filter_on_lives_and_streams_names_each_once_in_its_order() -> None:
    nodes = {_READ: {"state_graph": {"name": "ip"}}}
    lives = _read("state_graph.occupancy", state="disabled")
    step = {
        "expr": {
            "op": "binop",
            "kind": "and",
            "left": {
                "op": "binop",
                "kind": "gt",
                "left": lives,
                "right": _read("state_graph.cashflow", payment="benefit"),
            },
            "right": {
                "op": "binop",
                "kind": "gt",
                "left": _read("state_graph.value0", payment="premium"),
                "right": lives,
            },
        }
    }
    assert _read_named(step, _READ, nodes) == (
        "the lives in 'disabled', the cash of 'benefit' and the value at the start "
        f"of 'premium' of StateGraph 'ip' ({_READ})"
    )
