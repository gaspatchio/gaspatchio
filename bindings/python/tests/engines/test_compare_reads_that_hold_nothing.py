# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Which reads that hold no values are out of reach, and which are not.

The agreement scale is the largest magnitude among a node's own values and the
values of every node its reads name. A declared product is a node of the record
that holds no values in any file a run can write, so it has nothing to supply: a
line reading one is decided by the full rule, and a real gap on it is a
disagreement.

A compiled rollforward holds no values either, and it is read through. A
compiled line reads only the compilation, so the operands its scale rests on are
one hop further on, in the compilation's own reads, and the scale is taken from
them. Two correct engines closing a balance that cancels part by a few units in
the last place of its operands, and against the operands that gap agrees; a
gap the operands cannot absorb disagrees. Where an operand is not in both files,
or the compilation names none, the scale in hand is only a floor and the line
stays indeterminate, printed with the scale that would decide it. A hole is out
of reach for a different reason: what it stood for is genuinely unknown. So is
a column the file did not carry.
"""

from __future__ import annotations

import dataclasses
import datetime
import json
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio import ActuarialFrame, _shape
from gaspatchio.cli import app
from gaspatchio.engines.compare import (
    CompareReport,
    LineComparison,
    compare_results,
)
from gaspatchio.engines.protocol import ResultManifest, write_with_manifest
from gaspatchio.engines.reference import polars_reference
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.frame.lowering import artefacts
from gaspatchio.multistate import StateGraph
from gaspatchio.rollforward._compile import compile_rollforward
from gaspatchio.scenarios import with_scenarios

if TYPE_CHECKING:
    from pathlib import Path

FINGERPRINT = "sha256:" + "ab" * 32
BOOK = "sha256:" + "11" * 32
PRODUCT = "state_graph"
COMPILATION = "rollforward"
# The exit a comparison ends with when a verdict is left open.
_INDETERMINATE_EXIT = 4
# The exit a comparison ends with when a line disagrees.
_DISAGREE_EXIT = 1


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def _node(
    node_id: str,
    *,
    reads: tuple[str, ...] = (),
    kind: str = "computed",
    final: bool = False,
) -> dict[str, Any]:
    column, _, version = node_id.partition("@")
    return {
        "id": node_id,
        "column": column,
        "version": int(version) if version.isdigit() else None,
        "kind": kind,
        "dtype": "f64",
        "shape": "scalar",
        "reads": list(reads),
        "in_final_schema": final,
    }


def _document(nodes: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "schema": "gaspatchio-graph/v0-preview.3",
        "profile": "executable",
        "graph_fingerprint": FINGERPRINT,
        "nodes": nodes,
    }


def _manifest(scope: str, columns: tuple[str, ...]) -> ResultManifest:
    return ResultManifest(
        scope=scope,  # type: ignore[arg-type]
        columns={name: name for name in columns},
        dtypes=dict.fromkeys(columns, "f64"),
        row_identity=None,
        graph_fingerprint=FINGERPRINT,
        inputs_digest=BOOK,
        producer="polars",
        versions={},
    )


def _line(report: CompareReport, node_id: str) -> LineComparison:
    return next(line for line in report.lines if line.node_id == node_id)


def _compared(
    nodes: list[dict[str, Any]],
    before: dict[str, list[float]],
    after: dict[str, list[float]],
    *,
    scope: str = "every-node",
) -> CompareReport:
    return compare_results(
        _document(nodes),
        pl.DataFrame(before),
        pl.DataFrame(after),
        before_manifest=_manifest(scope, tuple(before)),
        after_manifest=_manifest(scope, tuple(after)),
    )


def test_a_real_gap_on_a_line_reading_a_product_disagrees() -> None:
    report = _compared(
        [_node("source", kind=PRODUCT), _node("net@1", reads=("source",))],
        {"net@1": [1.0]},
        {"net@1": [1.0 + 1e-6]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ()
    assert net.verdict == "disagree"
    assert net.lower_bound is None
    # 1e-6 against a scale of 1 + 1e-6, the line's own largest value.
    assert net.max_ratio == pytest.approx(1e-6 / (1 + 1e-6), rel=1e-6)
    assert report.verdict == "disagree"


def test_an_agreeing_line_reading_a_product_names_no_read_out_of_reach() -> None:
    report = _compared(
        [_node("source", kind=PRODUCT), _node("net@1", reads=("source",))],
        {"net@1": [1.0]},
        {"net@1": [1.0]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ()
    assert net.verdict == "agree"


def test_the_other_reads_still_supply_the_scale_of_a_product_line() -> None:
    # 1e-10 of a difference against a read of 17,000 is 1e-10 / 17000, about
    # 5.9e-15, well inside 1e-12. Against the line's own 1e-10 it would be 1.
    report = _compared(
        [
            _node("source", kind=PRODUCT),
            _node("a", kind="input"),
            _node("net@1", reads=("source", "a")),
        ],
        {"a": [17000.0], "net@1": [0.0]},
        {"a": [17000.0], "net@1": [1e-10]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ()
    assert net.scale == pytest.approx(17000.0)
    assert net.verdict == "agree"


def test_a_real_gap_on_a_line_reading_a_compilation_stays_out_of_reach() -> None:
    report = _compared(
        [_node("source", kind=COMPILATION), _node("net@1", reads=("source",))],
        {"net@1": [1.0]},
        {"net@1": [1.0 + 1e-6]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ("source",)
    assert net.verdict == "indeterminate"
    # The scale that would pass a 1e-6 gap at 1e-12 of it.
    assert net.lower_bound == pytest.approx(1e-6 / 1e-12, rel=1e-6)
    assert report.verdict == "indeterminate"


def _compilation(
    node_id: str, states: dict[str, tuple[str, ...]], *, reads: tuple[str, ...] = ()
) -> dict[str, Any]:
    """Return a compilation whose states open on their first column.

    Each state's later columns are added to it each period. The node reads
    every column any state names, as a compiled rollforward's node does, and
    ``reads`` beside them.
    """
    named = tuple(column for columns in states.values() for column in columns)
    node = _node(node_id, kind=COMPILATION, reads=(*named, *reads))
    node["rollforward"] = {
        "states": [
            {"name": state, "init": {"op": "col", "name": columns[0]}}
            for state, columns in states.items()
        ],
        "increments": [
            {
                "operation": "Add",
                "target": f"{state}@eop",
                "operands": [{"op": "col", "name": column}],
                "settings": {},
            }
            for state, columns in states.items()
            for column in columns[1:]
        ],
    }
    return node


def _balance(node_id: str, compilation: str, state: str) -> dict[str, Any]:
    """Return a line extracting one state's balance from a compilation."""
    node = _node(node_id, reads=(compilation,))
    node["expr"] = {
        "op": "call",
        "name": "rollforward.state",
        "args": [],
        "attrs": {"state": state, "point": "eop"},
    }
    return node


def test_a_compilation_s_operands_supply_the_scale_of_its_line() -> None:
    # The line closes at 0; its operands are 17,000. A 7e-10 gap is about
    # 4.1e-14 of them, inside 1e-12, where the line's own 7e-10 would not be.
    report = _compared(
        [
            _node("a", kind="input"),
            _node("b", kind="input"),
            _compilation("source", {"fund": ("a", "b")}),
            _balance("net@1", "source", "fund"),
        ],
        {"a": [17000.0], "b": [-17000.0], "net@1": [0.0]},
        {"a": [17000.0], "b": [-17000.0], "net@1": [7e-10]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ()
    assert net.scale == pytest.approx(17000.0)
    assert net.verdict == "agree"


def test_a_real_gap_against_a_compilation_s_operands_disagrees() -> None:
    report = _compared(
        [
            _node("a", kind="input"),
            _compilation("source", {"fund": ("a",)}),
            _balance("net@1", "source", "fund"),
        ],
        {"a": [17000.0], "net@1": [0.0]},
        {"a": [17000.0], "net@1": [1e-6]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ()
    assert net.max_ratio == pytest.approx(1e-6 / 17000.0, rel=1e-6)
    assert net.verdict == "disagree"
    assert net.lower_bound is None
    assert report.verdict == "disagree"


def test_a_line_takes_only_its_own_state_s_operands() -> None:
    # One compilation carries a fund of a billion beside a fund of a hundred.
    # A 1e-6 gap on the small one is 1e-8 of its own operands, a disagreement;
    # against the large fund's billion it would have read as agreement.
    report = _compared(
        [
            _node("big_open", kind="input"),
            _node("big_in", kind="input"),
            _node("small_open", kind="input"),
            _node("small_in", kind="input"),
            _compilation(
                "source",
                {"big": ("big_open", "big_in"), "small": ("small_open", "small_in")},
            ),
            _balance("big@1", "source", "big"),
            _balance("small@1", "source", "small"),
        ],
        {
            "big_open": [1e9],
            "big_in": [1e9],
            "small_open": [0.0],
            "small_in": [100.0],
            "big@1": [2e9],
            "small@1": [100.0],
        },
        {
            "big_open": [1e9],
            "big_in": [1e9],
            "small_open": [0.0],
            "small_in": [100.0],
            "big@1": [2e9],
            "small@1": [100.0 + 1e-6],
        },
    )

    small = _line(report, "small@1")
    assert small.reads_absent == ()
    assert small.scale == pytest.approx(100.0 + 1e-6)
    assert small.verdict == "disagree"
    assert _line(report, "big@1").verdict == "agree"


def test_a_line_whose_state_reads_another_state_keeps_the_compilation_absent() -> None:
    # The small fund's increment reads the big fund's balance, so the big
    # fund's magnitude is part of the small one's scale and no column the
    # file carries states it. The compilation stays out of reach.
    compilation = _compilation(
        "source", {"big": ("big_open",), "small": ("small_open",)}
    )
    compilation["rollforward"]["increments"].append(
        {
            "operation": "Add",
            "target": "small@eop",
            "operands": [{"op": "state", "name": "big@bop"}],
            "settings": {},
        }
    )
    report = _compared(
        [
            _node("big_open", kind="input"),
            _node("small_open", kind="input"),
            compilation,
            _balance("small@1", "source", "small"),
        ],
        {"big_open": [1e9], "small_open": [0.0], "small@1": [100.0]},
        {"big_open": [1e9], "small_open": [0.0], "small@1": [100.0 + 1e-6]},
    )

    small = _line(report, "small@1")
    assert small.reads_absent == ("source",)
    assert small.verdict == "indeterminate"


def _two_funds(*, term: bool = True, **stop: object) -> CompareReport:
    """Compare a small fund compiled beside a big one, with a stop rule set.

    The file carries the small fund's own operands and the big fund's opening,
    but not ``big_in``, the big fund's flow; the small fund moves by 1e-6. The
    compilation also reads ``term``, which the file carries where ``term``.
    """
    compilation = _compilation(
        "source",
        {"big": ("big_open", "big_in"), "small": ("small_open", "small_in")},
        reads=("term",),
    )
    compilation["rollforward"]["lapse_when_all_non_positive"] = []
    compilation["rollforward"]["contract_boundary"] = None
    compilation["rollforward"].update(stop)
    values = {"big_open": [1e9], "small_open": [0.0], "small_in": [100.0]}
    return _compared(
        [
            _node("big_open", kind="input"),
            _node("big_in", kind="input"),
            _node("small_open", kind="input"),
            _node("small_in", kind="input"),
            _node("term", kind="input"),
            compilation,
            _balance("small@1", "source", "small"),
        ],
        {**values, **({"term": [12.0]} if term else {}), "small@1": [100.0]},
        {**values, **({"term": [12.0]} if term else {}), "small@1": [100.0 + 1e-6]},
    )


def test_no_stop_rule_leaves_the_line_judged_on_its_own_operands() -> None:
    small = _line(_two_funds(), "small@1")
    assert small.reads_absent == ()
    assert small.verdict == "disagree"


def test_a_lapse_rule_naming_another_state_keeps_the_compilation_absent() -> None:
    # The machine stops once both funds have fallen to nought, so the small
    # fund's balance turns on the big fund's, whose flow the file lacks.
    small = _line(_two_funds(lapse_when_all_non_positive=["big", "small"]), "small@1")
    assert small.reads_absent == ("source",)
    assert small.verdict == "indeterminate"


def test_a_lapse_rule_on_the_line_s_own_state_alone_is_its_own() -> None:
    small = _line(_two_funds(lapse_when_all_non_positive=["small"]), "small@1")
    assert small.reads_absent == ()
    assert small.verdict == "disagree"


def test_a_contract_boundary_s_columns_join_the_line_s_operands() -> None:
    boundary = {
        "op": "binop",
        "operator": "ge",
        "left": {"op": "col", "name": "term"},
        "right": {"op": "lit", "value": 12},
    }
    carried = _line(_two_funds(contract_boundary=boundary), "small@1")
    assert carried.reads_absent == ()
    assert carried.verdict == "disagree"

    # Without the column the boundary reads, the stop is not in reach.
    lacking = _line(_two_funds(term=False, contract_boundary=boundary), "small@1")
    assert lacking.reads_absent == ("term",)
    assert lacking.verdict == "indeterminate"


def test_a_contract_boundary_reading_another_state_keeps_the_compilation_absent() -> (
    None
):
    boundary = {
        "op": "binop",
        "operator": "le",
        "left": {"op": "state", "name": "big@eop"},
        "right": {"op": "lit", "value": 0},
    }
    small = _line(_two_funds(contract_boundary=boundary), "small@1")
    assert small.reads_absent == ("source",)
    assert small.verdict == "indeterminate"


def test_a_line_that_is_not_a_state_s_balance_keeps_the_compilation_absent() -> None:
    report = _compared(
        [
            _node("a", kind="input"),
            _compilation("source", {"fund": ("a",)}),
            _node("net@1", reads=("source",)),
        ],
        {"a": [17000.0], "net@1": [0.0]},
        {"a": [17000.0], "net@1": [1e-6]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ("source",)
    assert net.verdict == "indeterminate"


def test_an_operand_of_a_compilation_absent_from_a_file_is_named() -> None:
    report = _compared(
        [
            _node("a", kind="input"),
            _node("b", kind="input"),
            _compilation("source", {"fund": ("a", "b")}),
            _balance("net@1", "source", "fund"),
        ],
        {"a": [17000.0], "net@1": [0.0]},
        {"a": [17000.0], "net@1": [1e-6]},
    )

    net = _line(report, "net@1")
    # The operand that is missing is named, not the compilation it sits under.
    assert net.reads_absent == ("b",)
    assert net.verdict == "indeterminate"


def test_a_compilation_is_read_through_one_hop_and_no_further() -> None:
    # The outer compilation's state opens on a node that is itself a
    # compilation. Its operands are two hops from the line, so they are not
    # looked at, and the inner one is out of reach.
    report = _compared(
        [
            _node("a", kind="input"),
            _compilation("inner", {"fund": ("a",)}),
            _compilation("outer", {"fund": ("inner",)}),
            _balance("net@1", "outer", "fund"),
        ],
        {"a": [17000.0], "net@1": [0.0]},
        {"a": [17000.0], "net@1": [1e-6]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ("inner",)
    assert net.verdict == "indeterminate"


def test_a_product_read_by_a_compilation_adds_nothing_and_is_not_absent() -> None:
    report = _compared(
        [
            _node("graph", kind=PRODUCT),
            _node("a", kind="input"),
            _compilation("source", {"fund": ("a", "graph")}),
            _balance("net@1", "source", "fund"),
        ],
        {"a": [17000.0], "net@1": [0.0]},
        {"a": [17000.0], "net@1": [1e-6]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ()
    assert net.verdict == "disagree"


def test_an_agreeing_line_reading_a_compilation_keeps_its_note() -> None:
    report = _compared(
        [_node("source", kind=COMPILATION), _node("net@1", reads=("source",))],
        {"net@1": [1.0]},
        {"net@1": [1.0]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ("source",)
    assert net.verdict == "agree"


def test_a_read_of_a_hole_stays_out_of_reach() -> None:
    report = _compared(
        [_node("mystery", kind="hole"), _node("net@1", reads=("mystery",))],
        {"net@1": [1.0]},
        {"net@1": [1.0 + 1e-6]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ("mystery",)
    assert net.verdict == "indeterminate"
    # The scale that would pass a 1e-6 gap at 1e-12 of it.
    assert net.lower_bound == pytest.approx(1e-6 / 1e-12, rel=1e-6)
    assert report.verdict == "indeterminate"


def test_an_input_a_final_schema_file_lacks_stays_out_of_reach() -> None:
    report = _compared(
        [
            _node("source", kind=PRODUCT),
            _node("a", kind="input"),
            _node("net@1", reads=("source", "a"), final=True),
        ],
        {"net@1": [1.0]},
        {"net@1": [1.0 + 1e-6]},
        scope="final-schema",
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ("a",)
    assert net.verdict == "indeterminate"


def test_a_read_no_node_declares_stays_out_of_reach() -> None:
    report = _compared(
        [_node("net@1", reads=("nowhere",))],
        {"net@1": [1.0]},
        {"net@1": [1.0 + 1e-6]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ("nowhere",)
    assert net.verdict == "indeterminate"


def test_a_running_state_is_read_like_any_column() -> None:
    report = _compared(
        [
            _node("state:fund@eop", kind="state"),
            _node("net@1", reads=("state:fund@eop",)),
        ],
        {"state:fund@eop": [500.0], "net@1": [1.0]},
        {"state:fund@eop": [500.0], "net@1": [1.0 + 1e-6]},
    )

    net = _line(report, "net@1")
    assert net.reads_absent == ()
    # 1e-6 against the state's 500.
    assert net.max_ratio == pytest.approx(1e-6 / 500.0, rel=1e-6)
    assert net.verdict == "disagree"


def _product(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    graph = StateGraph("compared", states=["well", "sick", "gone"])
    graph.probability("well", "sick", af.inc)
    graph.probability("sick", "gone", 0.5)
    graph.pays(af.ben, while_in="sick", timing="beginning_of_period", name="benefit")
    af.occ = graph.occupancy(af, state="sick")
    af.cash = graph.cashflow(af, "benefit")
    af.held = graph.held_reserve(af, state="sick", discount=0.04)
    af.res = graph.reserve(af, given="well", discount=0.04)
    af.plainline = af.ben * 3.0
    return af


def _product_book() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy_id": [1, 2],
            "term_months": [4, 6],
            "inc": [0.25, 0.5],
            "ben": [100.0, 40.0],
        }
    )


def _tampered(frame: pl.DataFrame, column: str, by: float) -> pl.DataFrame:
    """Return the frame with policy 2's value moved, at period 3 on a list line."""
    held = frame.get_column(column).to_list()
    if isinstance(held[1], list):
        held[1] = list(held[1])
        held[1][3] += by
    else:
        held[1] += by
    return frame.with_columns(pl.Series(column, held, dtype=frame.schema[column]))


@pytest.mark.parametrize("line", ["occ@1", "cash@1", "held@1", "res@1"])
def test_every_door_of_a_product_reaches_disagree_on_a_real_gap(line: str) -> None:
    af = _product(ActuarialFrame(_product_book()))
    reference, manifest = polars_reference(af, every_node=True)
    artifact = json.loads(GraphExporter(af).export(profile="executable"))
    moved = _tampered(reference, manifest.columns[line], 1.5e-5)

    report = compare_results(
        artifact, reference, moved, before_manifest=manifest, after_manifest=manifest
    )

    found = _line(report, line)
    assert found.reads_absent == ()
    assert found.verdict == "disagree"
    assert found.lower_bound is None
    assert report.verdict == "disagree"


def test_a_cashflow_gap_is_measured_against_the_line_s_own_scale() -> None:
    # Policy 2 pays 40 while sick: the largest magnitude on the line is the
    # benefit it reads, 40, above every paid amount (at most 20). A move of
    # 1.5e-5 is 1.5e-5 / 40 = 3.75e-7 of that scale.
    af = _product(ActuarialFrame(_product_book()))
    reference, manifest = polars_reference(af, every_node=True)
    artifact = json.loads(GraphExporter(af).export(profile="executable"))
    moved = _tampered(reference, manifest.columns["cash@1"], 1.5e-5)

    report = compare_results(
        artifact, reference, moved, before_manifest=manifest, after_manifest=manifest
    )

    cash = _line(report, "cash@1")
    assert cash.reads_absent == ()
    assert cash.scale == pytest.approx(40.0)
    assert cash.max_ratio == pytest.approx(1.5e-5 / 40.0, rel=1e-6)
    assert cash.verdict == "disagree"


def test_an_agreeing_product_names_no_read_out_of_reach() -> None:
    af = _product(ActuarialFrame(_product_book()))
    reference, manifest = polars_reference(af, every_node=True)
    artifact = json.loads(GraphExporter(af).export(profile="executable"))

    report = compare_results(
        artifact,
        reference,
        reference,
        before_manifest=manifest,
        after_manifest=manifest,
    )

    assert report.verdict == "agree"
    assert [line.node_id for line in report.lines if line.reads_absent] == []


def test_a_scenario_crossed_product_reaches_disagree_on_a_real_gap() -> None:
    crossed = with_scenarios(ActuarialFrame(_product_book()), ["BASE", "UP"])
    af = _product(crossed)
    reference, manifest = polars_reference(
        af, every_node=True, row_identity=("policy_id", "scenario_id")
    )
    artifact = json.loads(GraphExporter(af).export(profile="executable"))
    moved = _tampered(reference, manifest.columns["cash@1"], 1.5e-5)

    report = compare_results(
        artifact, reference, moved, before_manifest=manifest, after_manifest=manifest
    )

    cash = _line(report, "cash@1")
    assert cash.reads_absent == ()
    assert cash.verdict == "disagree"
    assert report.rows_matched_by == "identity"
    assert report.verdict == "disagree"


def _compiled(frame: ActuarialFrame) -> ActuarialFrame:
    """Return the frame with a fund compiled from opening, inflow and outflow."""
    frame = frame.projection.set(
        start_date=datetime.date(2024, 1, 31), n_periods=2, frequency="monthly"
    )
    builder = frame.projection.rollforward(states={"fund": frame.opening})
    builder["fund"].add(frame.inflow).subtract(frame.outflow)
    frame.fund = compile_rollforward(builder).expr_for("fund")
    return frame


def _moved_last(frame: pl.DataFrame, column: str, by: float) -> pl.DataFrame:
    """Return the frame with policy 2's last period moved."""
    held = frame.get_column(column).to_list()
    held[1] = list(held[1])
    held[1][-1] += by
    return frame.with_columns(pl.Series(column, held, dtype=frame.schema[column]))


def test_a_compiled_line_reaches_disagree_on_a_real_gap() -> None:
    frame = ActuarialFrame(
        pl.DataFrame({"opening": [100.0], "returns": [[0.1, -0.05]]})
    )
    frame = frame.projection.set(
        start_date=datetime.date(2024, 1, 31), n_periods=2, frequency="monthly"
    )
    builder = frame.projection.rollforward(states={"fund": frame.opening})
    builder["fund"].grow(frame.returns)
    frame.fund = compile_rollforward(builder).expr_for("fund")
    reference, manifest = polars_reference(frame, every_node=True)
    artifact = json.loads(GraphExporter(frame).export(profile="executable"))
    column = manifest.columns["fund@1"]
    # The fund grows 100 by 10% to 110 and by -5% to 104.5.
    moved = reference.with_columns(
        pl.Series(column, [[110.0, 104.5 + 1e-6]], dtype=reference.schema[column])
    )

    report = compare_results(
        artifact, reference, moved, before_manifest=manifest, after_manifest=manifest
    )

    fund = _line(report, "fund@1")
    # The compilation is read through to its operands, the opening 100 and the
    # returns, and every one of them is in both files.
    assert fund.reads_absent == ()
    assert fund.verdict == "disagree"
    assert fund.lower_bound is None
    # 1e-6 against the largest balance on the line, 110.
    assert fund.max_ratio == pytest.approx(1e-6 / 110.0, rel=1e-3)
    assert report.verdict == "disagree"


def test_a_compiled_line_agreeing_with_itself_names_no_read_out_of_reach() -> None:
    frame = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1, 2],
                "opening": [0.0, 0.0],
                "inflow": [10.0, 20.0],
                "outflow": [1.0, 2.0],
            }
        )
    )
    frame = _compiled(frame)
    reference, manifest = polars_reference(frame, every_node=True)
    artifact = json.loads(GraphExporter(frame).export(profile="executable"))

    report = compare_results(
        artifact,
        reference,
        reference,
        before_manifest=manifest,
        after_manifest=manifest,
    )

    fund = _line(report, "fund@1")
    assert fund.verdict == "agree"
    assert fund.reads_absent == ()


def _cancelling() -> ActuarialFrame:
    """Return a fund that adds 17000.1 and takes 17000.1 away each period."""
    return _compiled(
        ActuarialFrame(
            pl.DataFrame(
                {
                    "policy_id": [1, 2],
                    "opening": [0.0, 0.0],
                    "inflow": [17000.1, 17000.1],
                    "outflow": [17000.1, 17000.1],
                }
            )
        )
    )


@pytest.mark.parametrize("every_node", [True, False])
def test_a_cancelling_balance_is_judged_against_its_operands(
    *, every_node: bool
) -> None:
    # The balance closes at exactly 0. Against the operands, 7e-10 is
    # 7e-10 / 17000.1, about 4.1e-14, inside 1e-12: two correct engines may
    # part by that much. A 1e-6 gap is about 5.9e-11 of them, outside it.
    frame = _cancelling()
    reference, manifest = polars_reference(
        frame, every_node=every_node, row_identity="policy_id"
    )
    artifact = json.loads(GraphExporter(frame).export(profile="executable"))
    column = manifest.columns["fund@1"]

    for gap, verdict in ((7e-10, "agree"), (1e-6, "disagree")):
        moved = _moved_last(reference, column, gap)
        report = compare_results(
            artifact,
            reference,
            moved,
            before_manifest=manifest,
            after_manifest=manifest,
        )
        fund = _line(report, "fund@1")
        assert fund.reads_absent == ()
        assert fund.scale == pytest.approx(17000.1)
        assert fund.verdict == verdict, gap


@pytest.mark.parametrize("every_node", [True, False])
def test_two_balances_in_one_compilation_each_take_their_own_scale(
    *, every_node: bool
) -> None:
    # A fund of a billion beside a fund of a hundred whose flows cancel, in
    # one compilation. A 1e-6 gap on the small fund is 1e-8 of its own flows:
    # a disagreement. Judged against the big fund's billion it would agree.
    frame = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1, 2],
                "big_open": [1e9, 1e9],
                "big_in": [1e9, 1e9],
                "small_open": [0.0, 0.0],
                "small_in": [100.1, 100.1],
                "small_out": [100.1, 100.1],
            }
        )
    )
    frame = frame.projection.set(
        start_date=datetime.date(2024, 1, 31), n_periods=2, frequency="monthly"
    )
    builder = frame.projection.rollforward(
        states={"big": frame.big_open, "small": frame.small_open}
    )
    builder["big"].add(frame.big_in)
    builder["small"].add(frame.small_in).subtract(frame.small_out)
    compiled = compile_rollforward(builder)
    frame.big = compiled.expr_for("big")
    frame.small = compiled.expr_for("small")
    reference, manifest = polars_reference(
        frame, every_node=every_node, row_identity="policy_id"
    )
    artifact = json.loads(GraphExporter(frame).export(profile="executable"))
    moved = _moved_last(reference, manifest.columns["small@1"], 1e-6)

    report = compare_results(
        artifact, reference, moved, before_manifest=manifest, after_manifest=manifest
    )

    small = _line(report, "small@1")
    assert small.reads_absent == ()
    assert small.scale == pytest.approx(100.1)
    assert small.verdict == "disagree"
    assert _line(report, "big@1").verdict == "agree"


def test_a_cancelling_balance_disagrees_through_the_command(
    tmp_path: Path,
) -> None:
    frame = _cancelling()
    reference, manifest = polars_reference(frame, row_identity="policy_id")
    assert manifest.scope == "final-schema"
    artifact = json.loads(GraphExporter(frame).export(profile="executable"))
    moved = _moved_last(reference, manifest.columns["fund@1"], 1e-6)

    document = tmp_path / "artifact.json"
    document.write_text(json.dumps(artifact), encoding="utf-8")
    before = tmp_path / "before.parquet"
    after = tmp_path / "after.parquet"
    write_with_manifest(reference, manifest, before)
    write_with_manifest(moved, manifest, after)
    result = CliRunner().invoke(
        app, ["audit", "compare", str(document), str(before), str(after)]
    )

    assert result.exit_code == _DISAGREE_EXIT, result.output


def test_a_cancelling_balance_with_its_flows_missing_is_indeterminate(
    tmp_path: Path,
) -> None:
    # The file carries the fund but not the two flows it was closed with, so
    # the scale in hand is a floor: the opening, 0, and the line's own values.
    # The bound is the gap over the tolerance, 7e-10 / 1e-12 = 700.
    frame = _cancelling()
    reference, manifest = polars_reference(frame, row_identity="policy_id")
    artifact = json.loads(GraphExporter(frame).export(profile="executable"))
    dropped = {manifest.columns["inflow"], manifest.columns["outflow"]}
    manifest = dataclasses.replace(
        manifest,
        columns={
            node: name for node, name in manifest.columns.items() if name not in dropped
        },
        dtypes={
            name: dtype
            for name, dtype in manifest.dtypes.items()
            if name not in dropped
        },
    )
    reference = reference.drop(dropped)
    moved = _moved_last(reference, manifest.columns["fund@1"], 7e-10)

    report = compare_results(
        artifact, reference, moved, before_manifest=manifest, after_manifest=manifest
    )
    fund = _line(report, "fund@1")
    assert fund.reads_absent == ("inflow", "outflow")
    assert fund.verdict == "indeterminate"
    assert fund.lower_bound == pytest.approx(7e-10 / 1e-12, rel=1e-9)
    assert report.verdict == "indeterminate"

    document = tmp_path / "artifact.json"
    document.write_text(json.dumps(artifact), encoding="utf-8")
    before = tmp_path / "before.parquet"
    after = tmp_path / "after.parquet"
    write_with_manifest(reference, manifest, before)
    write_with_manifest(moved, manifest, after)
    result = CliRunner().invoke(
        app, ["audit", "compare", str(document), str(before), str(after)]
    )

    assert result.exit_code == _INDETERMINATE_EXIT, result.output
    said = " ".join(result.output.split())
    assert "reads not in reach" in said
    assert "a scale of 700 would decide it" in said


def test_a_compiled_line_over_hole_operands_stays_out_of_reach() -> None:
    # The operands came back through a bare frame, so the model cannot say what
    # made them. The balance closes at 0 and a 1e-11 gap is the whole of it.
    made = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1, 2],
                "opening": [0.0, 0.0],
                "made_in": [17000.1, 17000.1],
                "made_out": [17000.1, 17000.1],
            }
        )
    )
    made.inflow = made.made_in * 1.0
    made.outflow = made.made_out * 1.0
    frame = _compiled(ActuarialFrame(made.collect()))
    reference, manifest = polars_reference(frame, every_node=True)
    artifact = json.loads(GraphExporter(frame).export(profile="executable"))
    assert any(node["kind"] == "hole" for node in artifact["nodes"])
    moved = _moved_last(reference, manifest.columns["fund@1"], 1e-11)

    report = compare_results(
        artifact, reference, moved, before_manifest=manifest, after_manifest=manifest
    )

    fund = _line(report, "fund@1")
    # The compilation is read through, and its two operands are the holes.
    assert fund.reads_absent == ("inflow", "outflow")
    assert all(
        node["kind"] == "hole"
        for node in artifact["nodes"]
        if node["id"] in fund.reads_absent
    )
    assert fund.verdict == "indeterminate"
    # The gap over the tolerance: 1e-11 / 1e-12 = 10.
    assert fund.lower_bound == pytest.approx(1e-11 / 1e-12, rel=1e-9)
