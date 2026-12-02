# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A declared product's node in the calculation graph, and the columns reading it.

The graph mints one node for a declared product, ``state_graph:<12 hex>``, at
the first record that reads its lives, whichever valuation that record reads,
and every later line valuing the product reads the same node. The node's
reads are the product's -- every column its trees read, then the horizon --
bound at that first read, so its fingerprint moves with neither the order the
lines were declared in nor which valuation is read first. A column reading
the lives reads the node and its own valuation's seeds, and says which state
it holds. A raw Polars chain on a read reaches the node too. A product this
process never valued, and two declarations of one logic over different bases,
are refused by name.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio._canonical import short_fingerprint
from gaspatchio._semantic.ir import Call, Col
from gaspatchio._warning import GaspatchioWarning
from gaspatchio.assumptions import Table
from gaspatchio.column.expression_proxy import ExpressionProxy
from gaspatchio.column.proxy_aware_expr import ProxyAwareExpr
from gaspatchio.curves import Curve
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.frame.graph.edges import (
    AGGREGATION,
    FIRST,
    LAST,
    Periods,
    ReadWay,
    classify_reads,
    valuation_operands,
)
from gaspatchio.frame.graph.execution import _tree_reads
from gaspatchio.frame.graph.fingerprint import fingerprints_for
from gaspatchio.frame.graph.graph_builder import _references, _state_graph_id
from gaspatchio.frame.graph.graph_builder import fold as fold_graph
from gaspatchio.frame.graph.graph_models import Extraction, NodeType
from gaspatchio.frame.lowering import artefacts, state_graph_fold
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import compile_product
from tests.multistate import ip_basis
from tests.multistate.ip_book import VALUATION, ip_tables, policies, projected
from tests.multistate.occupancy_reads import read
from tests.multistate.test_dlr_declaration import declare

if TYPE_CHECKING:
    from gaspatchio.frame.graph.graph_builder import CalcGraph
    from gaspatchio.frame.graph.graph_models import GraphNode
    from gaspatchio.frame.lowering.state_graph_spec import FoldSpec

CLAIMS = [(55, 3), (60, 30)]


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    return ip_tables("state_graph_seat")


def book() -> pl.DataFrame:
    return policies(
        [age for age, _ in CLAIMS],
        months_on_claim=[d for _, d in CLAIMS],
        age_at_claim=[age + (-d) // 12 for age, d in CLAIMS],
    )


@pytest.fixture
def af() -> ActuarialFrame:
    return projected(book())


def claims(af: ActuarialFrame) -> dict[str, object]:
    return {
        "given": "disabled",
        "time_in": af.months_on_claim,
        "entry": {"age_at_claim": af.age_at_claim},
    }


def products(graph: CalcGraph) -> list[GraphNode]:
    return [node for node in graph.nodes.values() if node.kind is NodeType.STATE_GRAPH]


def test_the_first_read_mints_the_product_s_node(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    af.on_claim = read(af, g, state="disabled")
    graph = fold_graph(af)

    (product,) = products(graph)
    compiled = compile_product(g)
    assert product.id == f"state_graph:{short_fingerprint(compiled.fingerprint)}"
    assert product.data.column is None
    assert product.data.version is None
    assert product.data.provenance is None
    assert product.data.reads == ("attained_age@1", "num_proj_months@1")
    assert product.data.state_graph == compiled.product
    tree = graph.op_trees[product.id]
    assert isinstance(tree, Call)
    assert (tree.name, tree.args) == ("state_graph", ())
    attrs = dict(tree.attrs)
    assert attrs["fingerprint"] == compiled.fingerprint
    assert attrs["schedule"] == af._projection.source_sha()  # noqa: SLF001
    held = artefacts.state_graph_for(
        str(attrs["fingerprint"]), str(attrs["schedule"]), str(attrs["bases"])
    )
    assert graph.state_graph_trees[product.id] == held.trees
    product.data.state_graph["states"].append("lapsed")
    assert held.payload["states"] == compiled.product["states"]

    reading = graph.nodes["on_claim@1"]
    assert reading.kind is NodeType.COMPUTED
    assert reading.data.reads == (product.id,)
    assert reading.data.extracts == (
        Extraction(compilation=product.id, state="disabled", quantity="occupancy"),
    )
    assert graph.get_node_stats()["state_graph_nodes"] == 1


def test_the_product_reads_each_column_over_the_whole_run(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """A rate at every period of a policy's run can move the product's answer."""
    af.on_claim = read(af, declare(af, tables), state="disabled")
    graph = fold_graph(af)
    (product,) = products(graph)
    into = {edge.source: edge for edge in graph.edges if edge.target == product.id}
    assert set(into) == {"attained_age@1", "num_proj_months@1"}
    assert {(edge.relationship, edge.subtype) for edge in into.values()} == {
        ("DIRECT", "AGGREGATION")
    }
    assert into["attained_age@1"].ways == (
        ReadWay("AGGREGATION", Periods(FIRST, LAST)),
    )
    assert into["num_proj_months@1"].ways == ()


def test_moving_a_rate_at_the_first_period_moves_every_later_period_s_lives() -> None:
    """The product's reads reach back to the first period: lives read earlier rates.

    One life, three months, a monthly probability of death q. With q = 0.01
    throughout, the lives alive are 1, 0.99, 0.9801 and 0.970299. Moving q at
    month 0 alone to 0.02 moves every later month: 1, 0.98, 0.9702, 0.960498.
    """

    def alive(first: float) -> list[float]:
        af = ActuarialFrame(pl.DataFrame({"policy_id": [1], "term_months": [3]}))
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        af.q = when(af.month == 0).then(first).otherwise(0.01)
        g = StateGraph("one_life", states=["alive", "dead"])
        g.probability("alive", "dead", af.q)
        af.alive = read(af, g, state="alive")
        return af.collect()["alive"][0].to_list()

    assert alive(0.01) == pytest.approx([1.0, 0.99, 0.9801, 0.970299], rel=1e-12)
    assert alive(0.02) == pytest.approx([1.0, 0.98, 0.9702, 0.960498], rel=1e-12)


def test_two_valuations_of_one_product_read_one_node(
    af: ActuarialFrame, tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lives active and claims open at valuation, two states of each."""
    laid: list[str] = []
    real = state_graph_fold.materialise

    def counting(
        plan: pl.LazyFrame, *, frame: object, spec: FoldSpec, **rest: object
    ) -> pl.LazyFrame:
        laid.append(spec.column)
        return real(plan, frame=frame, spec=spec, **rest)

    monkeypatch.setattr(state_graph_fold, "materialise", counting)
    g = declare(af, tables)
    af.active = read(af, g, state="active")
    af.on_claim = read(af, g, state="disabled")
    af.open_on_claim = read(af, g, state="disabled", **claims(af))
    af.open_dead = read(af, g, state="dead", **claims(af))
    assert len(laid) == 2

    graph = fold_graph(af)
    (product,) = products(graph)
    for column, state in (("active", "active"), ("on_claim", "disabled")):
        node = graph.nodes[f"{column}@1"]
        assert node.data.reads == (product.id,), column
        assert node.data.extracts == (
            Extraction(compilation=product.id, state=state, quantity="occupancy"),
        )
    for column, state in (("open_on_claim", "disabled"), ("open_dead", "dead")):
        node = graph.nodes[f"{column}@1"]
        assert node.data.reads == (product.id, "months_on_claim", "age_at_claim"), (
            column
        )
        assert node.data.extracts == (
            Extraction(compilation=product.id, state=state, quantity="occupancy"),
        )
        seeds = {
            edge.source: edge.subtype
            for edge in graph.edges
            if edge.target == node.id and edge.source != product.id
        }
        assert seeds == {
            "months_on_claim": "AGGREGATION",
            "age_at_claim": "AGGREGATION",
        }


def test_the_product_s_node_is_one_whichever_valuation_is_read_first(
    tables: dict[str, Table],
) -> None:
    """The node reads the product's columns; its fingerprint holds either way."""

    def built(*, open_claims_first: bool) -> CalcGraph:
        af = projected(book())
        g = declare(af, tables)
        lines: list[tuple[str, dict[str, object]]] = [
            ("open_on_claim", claims(af)),
            ("on_claim", {}),
        ]
        for column, valuation in lines if open_claims_first else lines[::-1]:
            af[column] = read(af, g, state="disabled", **valuation)
        return fold_graph(af)

    one, other = built(open_claims_first=True), built(open_claims_first=False)
    (first,), (second,) = products(one), products(other)
    assert first.id == second.id
    assert first.data.reads == second.data.reads
    assert (
        fingerprints_for(one)[first.id].merkle
        == fingerprints_for(other)[second.id].merkle
    )


def test_the_product_s_node_holds_as_the_declaring_lines_swap() -> None:
    """Its reads are in the fingerprint's order: the moves by (from, to)."""

    def built(order: list[tuple[str, str]]) -> CalcGraph:
        af = projected(policies([55]))
        af.qx = 0.0004 * 1.09 ** (af.attained_age - 30)
        af.ix = 0.0011 * 1.05 ** (af.attained_age - 30)
        moves = {("active", "dead"): af.qx, ("active", "disabled"): af.ix}
        g = StateGraph("ordered", states=["active", "disabled", "dead"])
        for src, dst in order:
            g.probability(src, dst, moves[src, dst])
        af.dead = read(af, g, state="dead")
        return fold_graph(af)

    backward = built([("active", "disabled"), ("active", "dead")])
    forward = built([("active", "dead"), ("active", "disabled")])
    (one,), (other,) = products(forward), products(backward)
    assert one.data.reads == other.data.reads == ("qx@1", "ix@1", "num_proj_months@1")
    assert (
        fingerprints_for(forward)[one.id].merkle
        == fingerprints_for(backward)[other.id].merkle
    )
    # The declaration valued first is the one written in the other order, and
    # the payload still writes the moves by (from, to).
    for product in (one, other):
        assert product.data.state_graph is not None
        moves = [(t["from"], t["to"]) for t in product.data.state_graph["transitions"]]
        assert moves == [("active", "dead"), ("active", "disabled")]


def test_one_product_declared_in_two_line_orders_is_one_node_in_one_order() -> None:
    """The node writes the product by name, and each line's seeds ride in that order.

    Two declarations of one product, their values at entry fixed in two
    orders, are one run, and each compiles to one payload: the values at
    entry by name, whichever order they were declared in and whichever was
    filed first. So the graph holds one node, and both reading lines carry
    their seeds in the order that payload writes the values at entry.
    """
    af = projected(book())

    def declared(order: list[str]) -> StateGraph:
        g = StateGraph("two_entries", states=["active", "disabled", "dead"])
        g.clock("disabled")
        values = {
            "age_at_claim": af.attained_age,
            "benefit_at_claim": af.monthly_benefit,
        }
        fixed = {
            name: g.at_entry("disabled", values[name], name=name) for name in order
        }
        g.probability("active", "disabled", 0.01)
        g.probability(
            "disabled",
            "dead",
            0.001 * fixed["age_at_claim"]
            + 0.0 * fixed["benefit_at_claim"]
            + 0.0 * g.time_in("disabled"),
        )
        return g

    seeds = {
        "given": "disabled",
        "time_in": af.months_on_claim,
        "entry": {
            "age_at_claim": af.age_at_claim,
            "benefit_at_claim": af.monthly_benefit,
        },
    }
    first = declared(["benefit_at_claim", "age_at_claim"])
    second = declared(["age_at_claim", "benefit_at_claim"])
    af.dead_first = read(af, first, state="dead", **seeds)
    af.dead_second = read(af, second, state="dead", **seeds)
    graph = fold_graph(af)

    (product,) = products(graph)
    payload = product.data.state_graph
    assert payload is not None
    assert payload == compile_product(first).product == compile_product(second).product
    written = [entry["name"] for entry in payload["entries"]]
    assert written == ["age_at_claim", "benefit_at_claim"]
    for column in ("dead_first", "dead_second"):
        call = graph.op_trees[f"{column}@1"]
        assert isinstance(call, Call), column
        assert call.args == (
            Col("months_on_claim"),
            Col("age_at_claim"),
            Col("monthly_benefit"),
        ), column
        assert graph.nodes[f"{column}@1"].data.reads == (
            product.id,
            "months_on_claim",
            "age_at_claim",
            "monthly_benefit",
        ), column


def test_raw_polars_on_a_read_of_the_lives_reads_the_product(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The record keeps only the struct's name; it resolves to the product's node."""
    occupancy = read(af, declare(af, tables), state="disabled")
    af.doubled = occupancy.polars_native().list.eval(pl.element() * 2)
    graph = fold_graph(af)
    (product,) = products(graph)
    assert graph.nodes["doubled@1"].data.reads == (product.id,)
    assert graph.nodes["doubled@1"].data.extracts is None


def doubled_raw(af: ActuarialFrame, tables: dict[str, Table]) -> None:
    """Assign ``doubled``, a raw Polars chain on the lives struct a read names."""
    occupancy = read(af, declare(af, tables), state="disabled")
    plain = occupancy._expr  # noqa: SLF001 -- the read's own Polars expression
    af.doubled = ExpressionProxy(plain, af).polars_native().list.eval(pl.element() * 2)


def test_raw_polars_on_the_lives_struct_reads_the_product(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The same raw chain, built on the read's Polars expression: the struct's name.

    What the graph is handed is the chain's dependency on the struct and
    nothing else of which product was read, and that resolves to the
    product's node. The chain above, through ``.polars_native()`` on the read,
    reaches the same record.
    """
    doubled_raw(af, tables)
    graph = fold_graph(af)
    (product,) = products(graph)
    assert graph.nodes["doubled@1"].data.reads == (product.id,)
    assert graph.nodes["doubled@1"].data.extracts is None
    edge = next(edge for edge in graph.edges if edge.target == "doubled@1")
    assert (edge.source, edge.relationship) == (product.id, "DIRECT")


def test_execution_reads_a_raw_chain_on_the_lives_as_the_product(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """Execution's walk binds the struct's name where the fold does: the product."""
    doubled_raw(af, tables)
    graph = fold_graph(af)
    (product,) = products(graph)
    tree = graph.op_trees[product.id]
    assert isinstance(tree, Call)
    fingerprint = dict(tree.attrs)["fingerprint"]
    assert list(_tree_reads(graph.op_trees["doubled@1"])) == [
        ("compilation", fingerprint)
    ]


def test_the_three_walks_read_a_valuation_alike() -> None:
    """The product by the call's attributes; the seeds as the line's own reads."""
    fingerprint = "sha256:" + "a" * 64
    call = Call(
        "state_graph.occupancy",
        (Col("months_on_claim"), Col("age_at_claim")),
        (
            ("fingerprint", fingerprint),
            ("schedule", "sha256:" + "b" * 64),
            ("bases", "sha256:" + "c" * 64),
            ("given", "disabled"),
            ("state", "disabled"),
        ),
    )
    assert valuation_operands(call) == (Col("months_on_claim"), Col("age_at_claim"))
    assert list(_references(call)) == [call, "months_on_claim", "age_at_claim"]
    claims_read = classify_reads(call)
    assert set(claims_read) == {call, "months_on_claim", "age_at_claim"}
    assert claims_read["months_on_claim"].edge == AGGREGATION
    assert list(_tree_reads(call)) == [
        ("compilation", fingerprint),
        ("column", "months_on_claim"),
        ("column", "age_at_claim"),
    ]
    assert valuation_operands(Call("rollforward.state", (Col("rate"),))) == ()


def test_a_product_s_node_id_is_spelled_once() -> None:
    """The namespace, then the first twelve hex digits of the fingerprint."""
    fingerprint = "sha256:0123456789ab" + "c" * 52
    assert _state_graph_id(fingerprint) == "state_graph:0123456789ab"


def test_a_product_this_process_never_valued_is_refused_at_mint(
    af: ActuarialFrame, tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    af.on_claim = read(af, declare(af, tables), state="disabled")
    monkeypatch.setattr(artefacts, "_STATE_GRAPHS", {})
    with pytest.raises(ValueError, match=r"never valued in this process.*af\.graph"):
        fold_graph(af)


def test_a_raw_chain_on_lives_this_process_never_valued_is_refused_at_mint(
    af: ActuarialFrame,
    tables: dict[str, Table],
    monkeypatch: pytest.MonkeyPatch,
    recwarn: pytest.WarningsRecorder,
) -> None:
    """A log that travelled names a struct no valuation here wrote: refused, unnamed.

    The struct's name is the frame's own working, so neither the refusal nor
    a warning repeats it, and no node is minted under it.
    """
    doubled_raw(af, tables)
    monkeypatch.setattr(artefacts, "_STATE_GRAPH_FOLDS", {})
    with pytest.raises(
        ValueError, match=r"never valued in this process.*af\.graph"
    ) as refused:
        fold_graph(af)
    assert "__state_graph_" not in str(refused.value)
    assert "This model reads the valuation of a state graph" in str(refused.value)
    assert [str(w.message) for w in recwarn if "__state_graph_" in str(w.message)] == []


def test_one_declaration_on_two_projections_is_refused_naming_both_lines() -> None:
    """Re-setting the projection and reading again puts two runs under one id."""

    def frame(valuation: date) -> ActuarialFrame:
        af = ActuarialFrame(pl.DataFrame({"policy_id": [1, 2], "term_months": [3, 4]}))
        return af.projection.set(
            valuation_date=valuation,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )

    af = frame(date(2025, 1, 1))
    af.q = af.month * 0 + 0.01
    g = StateGraph("one_life", states=["alive", "dead"])
    g.probability("alive", "dead", af.q)
    af.alive = read(af, g, state="alive")
    moved = af.projection.set(
        valuation_date=date(2025, 6, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    moved.alive_later = read(moved, g, state="alive")
    with pytest.raises(
        ValueError, match="StateGraph 'one_life' is valued on two projections"
    ) as refused:
        fold_graph(moved)
    said = str(refused.value)
    assert "the column 'alive'" in said
    assert "the column 'alive_later'" in said
    assert "Keep the second valuation in a frame of its own" in said
    assert "the frame's own projection" not in said


def test_one_logic_over_two_sets_of_tables_is_refused_naming_both_lines(
    af: ActuarialFrame,
) -> None:
    """Re-sourcing a table between two reads makes two declarations on one id."""
    base = dict(ip_tables("state_graph_seat_resourced"))
    af.on_claim = read(af, declare(af, base), state="disabled")
    heavier = ip_basis.ctr_ultimate().with_columns(pl.col("ctr") * 1.1)
    with pytest.warns(GaspatchioWarning, match="re-registered with different data"):
        base["ultimate"] = Table(
            name="state_graph_seat_resourced_ctr_ultimate",
            source=heavier,
            dimensions={"age": "age"},
            value="ctr",
        )
    af.on_claim_heavier = read(af, declare(af, base), state="disabled")
    with pytest.raises(
        ValueError,
        match=(
            r"Two declarations of StateGraph 'ip' read different bases: the lives "
            r"the column 'on_claim' reads and the lives the column "
            r"'on_claim_heavier' reads"
        ),
    ):
        fold_graph(af)


def test_two_declarations_of_a_stream_are_refused_saying_what_each_line_reads(
    af: ActuarialFrame,
) -> None:
    """Over different bases, a cash line and a value line are named as what they are."""

    def valued(table: dict[str, Table], identifier: str) -> ProxyAwareExpr:
        lives = read(af, declare(af, table), state="disabled")
        node = lives._node  # noqa: SLF001
        assert isinstance(node, Call)
        attrs = (*[kv for kv in node.attrs if kv[0] != "state"], ("payment", "benefit"))
        return ProxyAwareExpr.wrap(
            lives._expr,  # noqa: SLF001
            node=Call(identifier, node.args, attrs),
            parent=af,
        )

    base = dict(ip_tables("state_graph_seat_two_streams"))
    af.cash_a = valued(base, "state_graph.cashflow")
    heavier = ip_basis.ctr_ultimate().with_columns(pl.col("ctr") * 1.1)
    with pytest.warns(GaspatchioWarning, match="re-registered with different data"):
        base["ultimate"] = Table(
            name="state_graph_seat_two_streams_ctr_ultimate",
            source=heavier,
            dimensions={"age": "age"},
            value="ctr",
        )
    af.value_b = valued(base, "state_graph.value0")
    with pytest.raises(ValueError, match="read different bases") as refused:
        fold_graph(af)
    said = str(refused.value)
    assert (
        "the cash of 'benefit' the column 'cash_a' reads and the value at the start "
        "of 'benefit' the column 'value_b' reads"
    ) in said
    assert "lives" not in said


def test_two_products_reading_curves_in_swapped_places_are_refused_naming_both() -> (
    None
):
    """Dead on 3% and lapse on 10%, then the other way round, in one model.

    One fingerprint and one set of curves, so one node id: only where each
    curve is read tells the two declarations apart. The graph could not say
    which line's lives were valued over which, so it refuses, naming both
    lines and the bases they read -- not calling them one product.
    """
    af = projected(policies([40, 50]))
    af.tt = af.month / 12.0 + 1.0
    low = Curve.from_zero_rates(tenors=[1.0, 50.0], rates=[0.03, 0.03])
    high = Curve.from_zero_rates(tenors=[1.0, 50.0], rates=[0.10, 0.10])

    def declared(dead: Curve, lapse: Curve) -> StateGraph:
        g = StateGraph("swap", states=["active", "lapsed", "dead"])
        g.probability("active", "dead", dead.spot_rate(af.tt))
        g.probability("active", "lapsed", lapse.spot_rate(af.tt))
        return g

    first, second = declared(low, high), declared(high, low)
    assert compile_product(first).fingerprint == compile_product(second).fingerprint
    af.dead_low = read(af, first, state="dead")
    af.dead_high = read(af, second, state="dead")
    with pytest.raises(ValueError, match="read different bases") as refused:
        fold_graph(af)
    said = str(refused.value)
    assert "StateGraph 'swap'" in said
    assert "the column 'dead_low'" in said
    assert "the column 'dead_high'" in said
    assert "one product" not in said
    assert "schedules" not in said
    assert "another name" in said


def test_a_replayed_filter_on_the_lives_is_refused_naming_the_product() -> None:
    """The executable profile replays a filter on the book; the lives are not on it.

    The refusal names what the filter chose rows on as the model wrote it:
    the lives in 'disabled' of the product it declared, its id after.
    """
    af = projected(policies([55, 60]))
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.01 + 0.0 * af.issue_age)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.25)
    af = af.filter(read(af, g, state="disabled").list.get(1) > 0.0)
    af.on_claim = read(af, g, state="disabled")

    with pytest.raises(ValueError, match="which the model calculates") as refused:
        GraphExporter(af).export(profile="executable")

    message = str(refused.value)
    node = f"state_graph:{short_fingerprint(g.fingerprint())}"
    assert f"chooses rows on the lives in 'disabled' of StateGraph 'ip' ({node})" in (
        message
    ), message
    assert f"rows on {node!r}" not in message, message
