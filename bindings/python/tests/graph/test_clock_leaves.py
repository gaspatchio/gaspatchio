# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The two clock leaves of a state graph's grid, in the operation tree (section 17).

``TimeIn`` is the periods a life has spent in a clocked state, and
``AtEntry`` a value that state fixed when the life entered it. Both are
values of one cell of the state's months-in-state grid. They stand in a
state graph's rates and payment patterns and are written into its payload,
and never stand in a column's own tree: the byte grammar has no tag for
either, and Polars refuses to lower either as a column of the frame.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import jsonschema
import polars as pl
import pytest

import gaspatchio
from gaspatchio import ActuarialFrame, when
from gaspatchio._authoring.emit import deferred
from gaspatchio._semantic.ir import (
    AtEntry,
    BinOp,
    Call,
    Col,
    Lit,
    TimeIn,
    WhenThen,
    cell_leaves,
    col_refs,
    walk,
)
from gaspatchio.assumptions import Table
from gaspatchio.column.expression_proxy import ExpressionProxy
from gaspatchio.column.proxy_aware_expr import ProxyAwareExpr
from gaspatchio.curves import Curve
from gaspatchio.frame.graph.fingerprint import canonical_bytes, formulas_tree
from gaspatchio.frame.graph.op_json import (
    op_node_from_json,
    op_node_to_json,
    payload_tree_from_json,
)
from gaspatchio.frame.graph.tiers import tier_of
from gaspatchio.frame.lowering.ingress import to_node
from gaspatchio.frame.lowering.polars import LoweringError, lower_polars
from gaspatchio.mortality import MortalityTable
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import compile_product

if TYPE_CHECKING:
    from collections.abc import Callable

_SCHEMA = (
    Path(gaspatchio.__file__).parent / "schemas" / "gaspatchio-graph-v0.schema.json"
)

# The recovery rate's shape: the select read keyed on both leaves.
_RECOVERY = WhenThen(
    cond=BinOp("lt", TimeIn("disabled"), Lit(3)),
    then=Call(
        "lookup",
        (
            AtEntry("age_at_claim"),
            Call("clip", (TimeIn("disabled"), Lit(0), Lit(2)), (("bounds", "both"),)),
        ),
        (
            ("table", "ctr_select"),
            ("table_fingerprint", "sha256:" + "ab" * 32),
            ("on_missing", "raise"),
            ("fill_value", None),
        ),
    ),
    otherwise=Lit(0.01),
)


def test_each_leaf_is_a_frozen_value_compared_by_what_it_holds() -> None:
    assert TimeIn("disabled") == TimeIn("disabled")
    assert hash(AtEntry("age_at_claim")) == hash(AtEntry("age_at_claim"))
    assert TimeIn("disabled") != TimeIn("active")
    with pytest.raises(AttributeError):
        TimeIn("disabled").state = "active"  # type: ignore[misc]


def test_a_leaf_has_no_children_and_reads_no_column() -> None:
    assert list(walk(TimeIn("disabled"))) == [TimeIn("disabled")]
    assert col_refs(BinOp("mul", Col("benefit"), TimeIn("disabled"))) == ("benefit",)
    assert col_refs(AtEntry("age_at_claim")) == ()


def test_cell_leaves_names_each_leaf_once_in_reading_order() -> None:
    assert cell_leaves(_RECOVERY) == (TimeIn("disabled"), AtEntry("age_at_claim"))
    assert cell_leaves(Col("attained_age")) == ()


def test_a_leaf_is_written_as_the_schema_names_it() -> None:
    assert op_node_to_json(TimeIn("disabled")) == {"op": "time_in", "state": "disabled"}
    assert op_node_to_json(AtEntry("age_at_claim")) == {
        "op": "at_entry",
        "name": "age_at_claim",
    }


def test_a_tree_holding_leaves_is_a_tree_the_schema_accepts() -> None:
    schema = json.loads(_SCHEMA.read_text("utf-8"))
    validator = jsonschema.Draft202012Validator(
        {"$ref": "#/$defs/expr", "$defs": schema["$defs"]}
    )
    assert list(validator.iter_errors(op_node_to_json(_RECOVERY))) == []


def test_a_node_s_own_tree_still_refuses_a_leaf_when_read_back() -> None:
    with pytest.raises(ValueError, match="state_graph payload"):
        op_node_from_json(op_node_to_json(TimeIn("disabled")))


def test_a_node_s_own_tree_refuses_a_leaf_at_any_depth() -> None:
    """The refusal reaches a leaf inside arithmetic, not only one standing alone."""
    nested = op_node_to_json(BinOp("mul", Col("benefit"), TimeIn("disabled")))

    with pytest.raises(ValueError, match="state_graph payload"):
        op_node_from_json(nested)


def test_a_payload_s_tree_reads_both_leaves_back_at_any_depth() -> None:
    """The recovery rate holds both leaves inside a when, a lookup and a clip."""
    assert payload_tree_from_json(op_node_to_json(_RECOVERY)) == _RECOVERY


def test_every_tree_a_compiled_product_writes_reads_back_to_itself() -> None:
    """Rates, a value fixed on entry and a payment pattern: the payload, whole.

    A reader rebuilding a product from its payload -- the conformance kit's
    harness, an engine -- parses each tree and writes back the bytes the
    producer wrote.
    """
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "age": pl.Series([[40.0, 40.1, 40.2]], dtype=pl.List(pl.Float64)),
                "inc": pl.Series([[0.01, 0.01, 0.01]], dtype=pl.List(pl.Float64)),
                "q": [0.001],
                "benefit": [100.0],
            }
        )
    )
    g = StateGraph("payload_trees", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=12)
    on_claim = g.time_in("disabled")
    age_at_claim = g.at_entry("disabled", af.age, name="age_at_claim")
    g.probability("active", "disabled", af.inc)
    g.probability("active", "dead", af.q)
    g.probability(
        "disabled",
        "active",
        when(on_claim.clip(0, 3) < 3).then(age_at_claim * 0.002).otherwise(0.05),
    )
    g.probability("disabled", "dead", af.q * 3.0)
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="end_of_period",
        name="income",
        pattern=when(on_claim < 24).then(1.0).otherwise(0.0),
    )
    product = compile_product(g).product
    trees = [move["probability"] for move in product["transitions"]]
    trees += [entry["expr"] for entry in product["entries"]]
    trees += [payment["pattern"] for payment in product["payments"]]

    assert len(trees) == 6
    for tree in trees:
        assert op_node_to_json(payload_tree_from_json(tree)) == tree


@pytest.mark.parametrize(
    ("payload", "error", "says"),
    [
        ({"op": "time_in"}, TypeError, "'time_in' node's 'state' must be text"),
        (
            {"op": "at_entry", "name": 3},
            TypeError,
            "'at_entry' node's 'name' must be text",
        ),
        ({"op": "cell"}, ValueError, "names 'cell'"),
    ],
)
def test_a_payload_s_tree_still_refuses_what_it_cannot_read(
    payload: dict[str, object], error: type[Exception], says: str
) -> None:
    with pytest.raises(error, match=says):
        payload_tree_from_json(payload)


@pytest.mark.parametrize("read", [op_node_from_json, payload_tree_from_json])
@pytest.mark.parametrize("root", ["inc", ["x"], 3, None])
def test_a_tree_that_is_not_an_object_is_refused_by_name(
    read: Callable[[Any], object], root: object
) -> None:
    """A tree read out of a vector is refused, not crashed on, when it is no object.

    A child that is not an object is already refused in words; the tree's own
    root is held to the same rule, by both readers, so a hand-edited rate
    holding a bare name answers with what is wrong rather than an error from
    inside the reader.
    """
    with pytest.raises(TypeError, match="must be an object carrying its own 'op'"):
        read(root)


def test_each_reader_names_the_vocabulary_it_reads_when_refusing_a_name() -> None:
    """The payload's reader lists all nine names; the node's reader keeps its seven.

    A payload's tree may hold the two clock leaves, so telling its reader that
    the seven node names are all there is would send a modeller looking for
    a leaf the format does hold.
    """
    with pytest.raises(ValueError, match="names 'cell'") as from_node:
        op_node_from_json({"op": "cell"})
    with pytest.raises(ValueError, match="names 'cell'") as from_payload:
        payload_tree_from_json({"op": "cell"})

    assert str(from_node.value) == (
        "An operation tree names 'cell'. Every node carries an 'op' naming one "
        "of ['col', 'lit', 'binop', 'call', 'when_then', 'state', "
        "'engine_native'] -- the seven the format's own byte grammar tags -- "
        "and nothing else is a node. A document using another name was "
        "written against a different vocabulary; read it under the schema its "
        "producer published."
    )
    assert "['col', 'lit', 'binop', 'call', 'when_then', 'state', " in str(
        from_payload.value
    )
    assert "'engine_native', 'time_in', 'at_entry', 'stay']" in str(from_payload.value)


@pytest.mark.parametrize("leaf", [TimeIn("disabled"), AtEntry("age_at_claim")])
def test_the_byte_grammar_has_no_tag_for_a_leaf(leaf: TimeIn | AtEntry) -> None:
    with pytest.raises(ValueError, match=r"section 12\.1") as caught:
        canonical_bytes(BinOp("mul", Col("benefit"), leaf))
    assert "section 17" in str(caught.value)


def test_masking_a_tree_keeps_its_leaves_where_they_were() -> None:
    masked = formulas_tree(_RECOVERY)
    assert isinstance(masked, WhenThen)
    assert masked.cond == _RECOVERY.cond
    assert isinstance(masked.then, Call)
    assert masked.then.args == _RECOVERY.then.args  # type: ignore[union-attr]
    assert dict(masked.then.attrs)["table_fingerprint"] == "masked"


def test_a_tree_holding_leaves_is_core() -> None:
    assert tier_of(_RECOVERY) == "core"


@pytest.mark.parametrize(
    ("leaf", "spelled"),
    [
        (TimeIn("disabled"), "time_in('disabled')"),
        (AtEntry("age_at_claim"), "at_entry('age_at_claim')"),
    ],
)
def test_polars_refuses_to_lower_a_leaf_as_a_column(
    leaf: TimeIn | AtEntry, spelled: str
) -> None:
    with pytest.raises(LoweringError, match=re.escape(spelled)) as caught:
        lower_polars(BinOp("mul", Col("benefit"), leaf), None)
    assert "section 17" in str(caught.value)
    assert "build the value as a column of the frame" in str(caught.value)


def test_the_leaf_refusal_says_where_the_value_cannot_be_computed() -> None:
    """The refusal is reached from inside a rate too, so it never points back there.

    A rate's operation that computes at once -- one reading other rows of
    the frame -- lowers the leaf as surely as a column assignment does.
    """
    with pytest.raises(LoweringError) as caught:
        lower_polars(TimeIn("disabled"), None)
    message = str(caught.value)
    assert "Use it in g.probability" not in message
    assert "a column assignment" in message
    assert "an operation that computes its answer at once" in message
    assert "build the value as a column of the frame" in message


def test_a_carried_leaf_keeps_its_tree_through_what_a_rate_uses() -> None:
    on_claim = deferred(TimeIn("disabled"), None)
    pattern = when(on_claim < 24).then(1.0).otherwise(0.0)
    assert to_node(on_claim) == TimeIn("disabled")
    assert to_node(on_claim.clip(0, 23)) == Call(
        "clip", (TimeIn("disabled"), Lit(0), Lit(23)), (("bounds", "both"),)
    )
    assert to_node(on_claim + 3) == BinOp("add", TimeIn("disabled"), Lit(3))
    assert to_node(pattern) == WhenThen(
        BinOp("lt", TimeIn("disabled"), Lit(24)), Lit(1.0), Lit(0.0)
    )


# --- assigned as a column, and read through a lookup ---------------------------


def _select() -> Table:
    return Table(
        name="clock_leaf_test_select",
        source=pl.DataFrame(
            {
                "age_at_claim": [40, 40, 41, 41],
                "claim_month": [0, 1, 0, 1],
                "rate": [0.1, 0.09, 0.2, 0.18],
            }
        ),
        dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
        value="rate",
    )


def _frame() -> ActuarialFrame:
    return ActuarialFrame(pl.DataFrame({"attained_age": [40, 41]}))


def test_a_lookup_keyed_on_the_clock_stays_a_tree() -> None:
    read = _select().lookup(
        age_at_claim=deferred(AtEntry("age_at_claim"), None),
        claim_month=deferred(TimeIn("disabled"), None).clip(0, 1),
    )
    assert isinstance(read, ExpressionProxy)
    node = to_node(read)
    assert isinstance(node, Call)
    assert node.name == "lookup"
    assert node.args == (
        AtEntry("age_at_claim"),
        Call("clip", (TimeIn("disabled"), Lit(0), Lit(1)), (("bounds", "both"),)),
    )
    assert dict(node.attrs)["table"] == "clock_leaf_test_select"
    assert to_node(read * 1.1) == BinOp("mul", node, Lit(1.1))


def test_a_lookup_keyed_on_frame_columns_is_lowered_as_before() -> None:
    af = _frame()
    read = _select().lookup(age_at_claim=af.attained_age, claim_month=0)
    assert isinstance(read, ProxyAwareExpr)
    af.rate = read
    assert af.collect()["rate"].to_list() == [0.1, 0.2]


def test_assigning_a_lookup_keyed_on_the_clock_is_refused_by_name() -> None:
    af = _frame()
    read = _select().lookup(
        age_at_claim=af.attained_age, claim_month=deferred(TimeIn("disabled"), None)
    )
    with pytest.raises(LoweringError) as caught:
        af.rate = read
    message = str(caught.value)
    assert message.startswith("Error setting column 'rate'")
    assert "time_in('disabled')" in message
    assert "section 17" in message
    assert "rate" not in af.columns


def test_a_bare_clock_leaf_assigned_as_a_column_is_refused_by_name() -> None:
    af = _frame()
    with pytest.raises(LoweringError, match=re.escape("at_entry('age_at_claim')")):
        af.age = deferred(AtEntry("age_at_claim"), None)


def test_selecting_a_clock_leaf_is_refused_by_name() -> None:
    af = _frame()
    with pytest.raises(LoweringError) as caught:
        af.select(deferred(TimeIn("disabled"), None))
    assert str(caught.value).startswith("Error selecting columns")
    assert "time_in('disabled')" in str(caught.value)


def test_an_unknown_call_assigned_as_a_column_keeps_its_refusal() -> None:
    """The frame re-raised every error with its message alone.

    A ``LoweringError`` is built from the refusing node and the reason, so
    the user saw a ``TypeError`` about the constructor instead of the
    refusal -- for an unknown call, and for a bare rollforward state.
    """
    af = _frame()
    with pytest.raises(LoweringError, match=re.escape("call 'test.typo'")) as caught:
        af.x = deferred(Call("test.typo", (Col("attained_age"),)), af)
    assert str(caught.value).startswith("Error setting column 'x'")
    assert caught.value.node == Call("test.typo", (Col("attained_age"),))


# --- mortality and curve reads keyed on the clock ---------------------------------


def _disabled_mortality() -> MortalityTable:
    """Disabled lives' mortality, select by age at claim and months on claim."""
    return MortalityTable(
        table=Table(
            name="clock_leaf_test_disabled_mortality",
            source=pl.DataFrame(
                {
                    "age": [40, 40, 41, 41],
                    "duration": [1, 2, 1, 2],
                    "qx": [0.03, 0.02, 0.035, 0.025],
                }
            ),
            dimensions={"age": "age", "duration": "duration"},
            value="qx",
        ),
        age_basis="age_last_birthday",
        structure="select_ultimate",
        select_period=2,
    )


def _curve() -> Curve:
    return Curve.from_zero_rates(tenors=[1.0, 5.0], rates=[0.03, 0.04])


def _claim_frame() -> ActuarialFrame:
    return ActuarialFrame(
        pl.DataFrame(
            {"attained_age": [40, 41], "months_on_claim": [1, 2], "t": [1.0, 5.0]}
        )
    )


def test_a_mortality_read_keyed_on_the_clock_stays_a_tree() -> None:
    read = _disabled_mortality().at(
        age=deferred(AtEntry("age_at_claim"), None),  # type: ignore[arg-type]
        duration=deferred(TimeIn("disabled"), None) + 1,  # type: ignore[arg-type]
    )
    assert isinstance(read, ExpressionProxy)
    node = to_node(read)
    assert isinstance(node, Call)
    assert node.name == "mortality.at"
    assert node.args == (
        AtEntry("age_at_claim"),
        BinOp("add", TimeIn("disabled"), Lit(1)),
    )
    assert dict(node.attrs)["table"] == "clock_leaf_test_disabled_mortality"


@pytest.mark.parametrize("read", ["discount_factor", "spot_rate"])
def test_a_curve_read_keyed_on_the_clock_stays_a_tree(read: str) -> None:
    years_on_claim = deferred(TimeIn("disabled"), None) / 12
    value = getattr(_curve(), read)(years_on_claim)
    assert isinstance(value, ExpressionProxy)
    node = to_node(value)
    assert isinstance(node, Call)
    assert node.name == f"curve.{read}"
    assert node.args == (to_node(years_on_claim),)
    assert cell_leaves(node) == (TimeIn("disabled"),)


@pytest.mark.parametrize("read", ["mortality", "curve"])
def test_assigning_a_mortality_or_curve_read_keyed_on_the_clock_is_refused_by_name(
    read: str,
) -> None:
    af = _claim_frame()
    on_claim = deferred(TimeIn("disabled"), None)
    value = (
        _disabled_mortality().at(age=af.attained_age, duration=on_claim)  # type: ignore[arg-type]
        if read == "mortality"
        else _curve().discount_factor(on_claim / 12)  # type: ignore[arg-type]
    )
    with pytest.raises(LoweringError) as caught:
        af.rate = value
    message = str(caught.value)
    assert message.startswith("Error setting column 'rate'")
    assert "time_in('disabled')" in message
    assert "section 17" in message
    assert "rate" not in af.columns


def test_a_mortality_or_curve_read_keyed_on_frame_columns_is_lowered_as_before() -> (
    None
):
    af = _claim_frame()
    qx = _disabled_mortality().at(age=af.attained_age, duration=af.months_on_claim)  # type: ignore[arg-type]
    discount = _curve().discount_factor(af.t)  # type: ignore[arg-type]
    assert isinstance(qx, ProxyAwareExpr)
    assert isinstance(discount, ProxyAwareExpr)
    af.qx = qx
    af.discount = discount
    collected = af.collect()
    assert collected["qx"].to_list() == [0.03, 0.025]
    assert collected["discount"].to_list() == pytest.approx([1.03**-1.0, 1.04**-5.0])
