# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state-graph model exports past one policy, and what crosses the axis.

A declared product is a node of the record and never a column of the frame: it
holds no value for any policy, in a one-policy document or a thousand-policy
one. Section 16's rule that a node with ``in_final_schema: false`` carries no
enrichment without ``retained: true`` names the running state as the one
exception, so the writer leaves the axis's arrays off the product's node rather
than writing a null for every policy. A rollforward's compilation and running
state are a different matter: the first carries movements and the second the
closing balance, per policy, and those arrays stay.

Every row of the policy-axis grammar reaches the same writer. So each form below
is run through ``audit export``, and read back with the validator the consumer
reads it with.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio import _shape
from gaspatchio.cli import app
from gaspatchio.frame.graph import validate_artifact
from gaspatchio.frame.lowering import artefacts

if TYPE_CHECKING:
    from pathlib import Path

runner = CliRunner()

# Three policies, of three terms. The hand values below are written from these.
_BOOK = {
    "policy_id": [1, 2, 3],
    "term": [3, 4, 5],
    "qx": [0.1, 0.2, 0.05],
    "sa": [1000.0, 2000.0, 500.0],
}

_MODEL = """\
import datetime
from gaspatchio.multistate import StateGraph
from gaspatchio.scenarios import Sum

AGGREGATIONS = (Sum("res").alias("res_total"),)


def main(af, params=None):
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term",
        frequency="monthly",
    )
    graph = StateGraph("axis_product", states=["alive", "dead"])
    graph.probability("alive", "dead", af.qx)
    graph.pays(af.sa, on=("alive", "dead"), name="death_benefit")
    af.occupied = graph.occupancy(af, state="alive")
    af.res = graph.reserve(af, given="alive", discount=0.02)
    return af
"""

_ROLLFORWARD_MODEL = """\
import datetime
from gaspatchio.rollforward._compile import compile_rollforward


def main(af, params=None):
    af = af.projection.set(
        start_date=datetime.date(2024, 1, 31), n_periods=2, frequency="monthly"
    )
    builder = af.projection.rollforward(states={"fund": af.opening})
    builder["fund"].grow(af.rate)
    af.fund = compile_rollforward(builder).expr_for("fund")
    return af
"""

_SCENARIO_PLAN = """\
from gaspatchio import ScenarioRun
from gaspatchio.scenarios import MultiplicativeShock, Sum
import scen_model

SCENARIO_RUN = ScenarioRun(
    shocks={
        "BASE": [],
        "UP": [MultiplicativeShock(table="axis_rate", factor=1.5)],
    },
    aggregations=(Sum("res").alias("res_total").over("scenario_id"),),
)
MODEL_FN = scen_model.main
"""

_SCENARIO_MODEL = """\
import datetime
import polars as pl
from gaspatchio.assumptions import Table
from gaspatchio.multistate import StateGraph

RATE = Table(
    name="axis_rate",
    source=pl.DataFrame({"k": [0, 1], "r": [0.1, 0.2]}),
    dimensions={"k": "k"},
    value="r",
)


def main(af, params=None):
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term",
        frequency="monthly",
    )
    af.k = af.term % 2
    graph = StateGraph("axis_scenario", states=["alive", "dead"])
    graph.probability("alive", "dead", RATE.lookup(k=af.k))
    graph.pays(af.sa, on=("alive", "dead"), name="death_benefit")
    af.res = graph.reserve(af, given="alive", discount=0.02)
    return af
"""


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def _files(tmp_path: Path, body: str = _MODEL) -> tuple[Path, Path]:
    model = tmp_path / "model.py"
    model.write_text(body, encoding="utf-8")
    book = tmp_path / "book.parquet"
    pl.DataFrame(_BOOK).write_parquet(book)
    return model, book


def _export(model: Path, book: Path, out: Path, *extra: str) -> dict[str, Any]:
    result = runner.invoke(
        app,
        [
            "audit",
            "export",
            str(model),
            str(book),
            "--profile",
            "executable",
            "-o",
            str(out),
            *extra,
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text("utf-8"))


def _node_of_kind(document: dict[str, Any], kind: str) -> dict[str, Any]:
    return next(node for node in document["nodes"] if node["kind"] == kind)


def _node(document: dict[str, Any], node_id: str) -> dict[str, Any]:
    return next(node for node in document["nodes"] if node["id"] == node_id)


def _occupied(q: float, months: int) -> list[float]:
    """Return the chance of being alive at each boundary, by hand."""
    return [(1.0 - q) ** month for month in range(months + 1)]


def _reserve(q: float, months: int, sum_assured: float) -> float:
    """Return the prospective death benefit at issue, by hand."""
    v = 1.02 ** (-1 / 12)
    return sum(
        (1.0 - q) ** month * q * sum_assured * v ** (month + 1)
        for month in range(months)
    )


@pytest.mark.parametrize(
    ("selection", "policies"),
    [
        (":2", [0, 1]),
        ("2,3", [1, 2]),
        ("all", [0, 1, 2]),
        ("spread:2@sa", [2, 1]),
    ],
)
def test_the_product_node_carries_nothing_along_the_axis(
    tmp_path: Path, selection: str, policies: list[int]
) -> None:
    model, book = _files(tmp_path)
    document = _export(model, book, tmp_path / "m.json", "--policies", selection)

    report = validate_artifact(document, deep=True)
    assert report.ok, report.findings

    product = _node_of_kind(document, "state_graph")
    assert product["value_sample"] is None
    assert product["trace"] is None

    occupied = _node(document, "occupied@1")["value_sample"]
    reserve = _node(document, "res@1")["value_sample"]
    assert len(occupied) == len(document["policies"]) == len(policies)
    for position, row in enumerate(policies):
        q = _BOOK["qx"][row]
        months = _BOOK["term"][row]
        assert occupied[position] == pytest.approx(_occupied(q, months))
        assert reserve[position] == pytest.approx(_reserve(q, months, _BOOK["sa"][row]))


def test_a_policy_named_by_id_is_exported(tmp_path: Path) -> None:
    # One policy is one entry and the arrays do not arise: this names the id
    # route, and two of them names the plural one.
    model, book = _files(tmp_path)
    document = _export(
        model, book, tmp_path / "m.json", "--policies", "id:2", "--policies", "id:3"
    )

    assert validate_artifact(document, deep=True).ok
    assert _node_of_kind(document, "state_graph")["value_sample"] is None
    assert _node(document, "res@1")["value_sample"][1] == pytest.approx(
        _reserve(0.05, 5, 500.0)
    )


@pytest.mark.parametrize(
    "flags",
    [("--portfolio",), ("--portfolio-by", "sum:res")],
)
def test_a_portfolio_fold_leaves_the_product_node_empty(
    tmp_path: Path, flags: tuple[str, ...]
) -> None:
    model, book = _files(tmp_path)
    document = _export(model, book, tmp_path / "m.json", "--policies", ":2", *flags)

    assert validate_artifact(document, deep=True).ok
    product = _node_of_kind(document, "state_graph")
    assert product["value_sample"] is None
    # The fold is the head of the axis: the book's reserve, then two policies.
    res = _node(document, "res@1")["value_sample"]
    assert res[0] == pytest.approx(
        _reserve(0.1, 3, 1000.0) + _reserve(0.2, 4, 2000.0) + _reserve(0.05, 5, 500.0)
    )
    assert res[1] == pytest.approx(_reserve(0.1, 3, 1000.0))
    assert res[2] == pytest.approx(_reserve(0.2, 4, 2000.0))


def test_a_scenario_run_of_a_product_exports(tmp_path: Path) -> None:
    model, book = _files(tmp_path, _SCENARIO_MODEL)
    (tmp_path / "scen_model.py").write_text(_SCENARIO_MODEL, encoding="utf-8")
    plan = tmp_path / "plan.py"
    plan.write_text(_SCENARIO_PLAN, encoding="utf-8")

    document = _export(
        model, book, tmp_path / "m.json", "--scenarios", str(plan), "--policies", ":2"
    )

    assert validate_artifact(document, deep=True).ok
    product = _node_of_kind(document, "state_graph")
    assert product["value_sample"] is None
    assert product["trace"] is None


def test_a_rollforward_keeps_its_arrays(tmp_path: Path) -> None:
    model = tmp_path / "model.py"
    model.write_text(_ROLLFORWARD_MODEL, encoding="utf-8")
    book = tmp_path / "book.parquet"
    pl.DataFrame({"opening": [100.0, 200.0], "rate": [0.1, 0.2]}).write_parquet(book)

    document = _export(model, book, tmp_path / "m.json", "--policies", "all")

    assert validate_artifact(document, deep=True).ok
    state = _node_of_kind(document, "state")
    # 100 grows by 10% twice to 110 then 121; 200 by 20% twice to 240 then 288.
    assert state["value_sample"] == [
        pytest.approx([110.0, 121.0]),
        pytest.approx([240.0, 288.0]),
    ]
    # The compilation keeps its axis: one null per policy, an array and not a null.
    assert _node_of_kind(document, "rollforward")["value_sample"] == [None, None]


def test_the_one_policy_export_still_states_nulls(tmp_path: Path) -> None:
    # The first policy alone stands on one row and writes no array at all,
    # exactly as it did before there was an axis.
    model, book = _files(tmp_path)
    document = _export(model, book, tmp_path / "m.json", "--policies", ":1")

    assert validate_artifact(document, deep=True).ok
    product = _node_of_kind(document, "state_graph")
    assert product["value_sample"] is None
    assert product["trace"] is None
    assert _node(document, "res@1")["value_sample"] == pytest.approx(
        _reserve(0.1, 3, 1000.0)
    )
