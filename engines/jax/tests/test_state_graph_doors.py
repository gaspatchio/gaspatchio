# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A product of states, read through its four doors, against the core's own run.

Each model is exported with the core's own ``gspio audit export --profile
executable`` and reference answers from ``gspio run --every-node``, the
same way every shipped model is measured here, then run through this engine
and compared by the agreement rule. The rates vary by period and the book is
jagged, so a period's rate read at the wrong cell, or a padded cell read at
all, shows in the numbers.
"""

from __future__ import annotations

import json
import math
import subprocess
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

import gaspatchio_jax  # noqa: F401 -- turns on 64-bit doubles
from gaspatchio.engines import engine_named
from gaspatchio.engines.compare import compare_results
from gaspatchio.engines.format import op_node_from_json
from gaspatchio.engines.protocol import FrameSink, read_manifest
from gaspatchio.engines.report import EngineRefusal
from gaspatchio_jax.checks import FlagBook, recording
from gaspatchio_jax.lowerings import state_graph as lowering
from gaspatchio_jax.plan import ExecutionPlan, _calls_inside, _records
from tests.conftest import PROJECT
from tests.helpers import release_of

if TYPE_CHECKING:
    from pathlib import Path

CORE = PROJECT.parents[1] / "bindings/python"
CORE_GSPIO = CORE / ".venv/bin/gspio"
BAND = 1e-12

BOOK: dict[str, list[Any]] = {
    "policy_id": [1, 2, 3, 4],
    "issue_age": [40, 50, 60, 45],
    "term_months": [24, 12, 7, 60],
    "monthly_benefit": [100.0, 250.5, 50.0, 80.0],
    "monthly_premium": [10.0, 25.0, 6.0, 8.0],
    "sum_assured": [50000.0, 80000.0, 40000.0, 60000.0],
    "months_on_claim": [0, 3, 1, 2],
    "age_at_claim": [40.0, 50.0, 60.0, 45.0],
    "valuation_rate": [0.04, 0.03, 0.05, 0.02],
}

# A product with a pooled clock, a premium, a benefit and a death benefit; the
# rates vary with attained age and clock, and read a value at entry.
PRODUCT = """
import datetime
from gaspatchio import ActuarialFrame, when
from gaspatchio.multistate import StateGraph

def product(af):
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.attained_age = (af.issue_age + af.month // 12).to_float()
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=6)
    on_claim = g.time_in("disabled")
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    g.probability("active", "disabled", 0.001 + af.attained_age * 2e-5)
    g.probability("active", "dead", 0.0005 + af.attained_age * 1e-5)
    g.probability(
        "disabled",
        "active",
        when(on_claim.clip(0, 6) < 6).then(0.05 + age_at_claim * 1e-4).otherwise(0.01),
    )
    g.probability("disabled", "dead", 0.003 + af.attained_age * 3e-5)
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=when(on_claim.clip(0, 6) < 1).then(0.0).otherwise(1.0),
    )
    g.collects(
        af.monthly_premium,
        while_in="active",
        timing="beginning_of_period",
        name="premium",
    )
    g.pays(af.sum_assured, on=("*", "dead"), name="death")
    return af, g


def main(af: ActuarialFrame) -> ActuarialFrame:
"""

DOORS: dict[str, str] = {
    "occupancy": """
    af, g = product(af)
    af.line = g.occupancy(af, state="disabled")
    return af
""",
    "cashflow": """
    af, g = product(af)
    af.line = g.cashflow(af, "benefit")
    return af
""",
    "held": """
    af, g = product(af)
    af.line = g.held_reserve(af, state="disabled", discount=af.valuation_rate)
    return af
""",
    "value0": """
    af, g = product(af)
    af.line = g.reserve(af, given="active", discount=0.04)
    return af
""",
}


def _exported(
    body: str, workspace: Path, book: dict[str, list[Any]] | None = None
) -> tuple[dict[str, Any], pl.DataFrame, Path, Path]:
    """Return one model's artifact, book, and where its file and book stand."""
    model = workspace / "model.py"
    model.write_text(PRODUCT + body, encoding="utf-8")
    points = workspace / "book.parquet"
    frame = pl.DataFrame(BOOK if book is None else book)
    frame.write_parquet(points)
    artifact = workspace / "model.artifact.json"
    exported = subprocess.run(  # noqa: S603 -- the core's own venv and our own model
        [
            str(CORE_GSPIO),
            "audit",
            "export",
            str(model),
            str(points),
            "--profile",
            "executable",
            "--policies",
            ":1",
            "--no-versions",
            "-o",
            str(artifact),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
        cwd=CORE,
    )
    assert exported.returncode == 0, exported.stdout + exported.stderr
    return json.loads(artifact.read_text("utf-8")), frame, model, points


def _reference(model: Path, points: Path, workspace: Path) -> Path:
    """Return the core's every-node answers for one model, as a file."""
    out = workspace / "reference.parquet"
    finished = subprocess.run(  # noqa: S603 -- as above
        [
            str(CORE_GSPIO),
            "run",
            "--every-node",
            str(model),
            str(points),
            "-o",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
        cwd=CORE,
    )
    assert finished.returncode == 0, finished.stdout + finished.stderr
    return out


@pytest.mark.parametrize("door", list(DOORS))
def test_each_door_answers(door: str, tmp_path: Path) -> None:
    artifact, frame, model, points = _exported(DOORS[door], tmp_path)
    reference = _reference(model, points, tmp_path)
    result = engine_named("jax").run(artifact, frame, FrameSink(), every_node=True)
    report = compare_results(
        artifact,
        pl.read_parquet(reference),
        result.columns,
        before_manifest=read_manifest(reference),
        after_manifest=result.manifest,
    )
    assert report.missing == ()
    assert report.same_inputs
    disagreeing = [one for one in report.lines if one.verdict != "agree"]
    assert report.verdict == "agree", disagreeing
    measured = [one for one in report.lines if one.max_ratio is not None]
    at = max(measured, key=lambda one: one.max_ratio or 0.0)
    print(  # noqa: T201 -- the measurement is the point of this test
        f"{door}: {len(report.lines)} lines, worst ratio "
        f"{at.max_ratio or 0.0:.6e} at {at.node_id}"
    )


def test_occupancy_and_cashflow_share_a_fold_across_discounts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One fold per valuation: the lives and the cash read no discount."""
    body = """
    af, g = product(af)
    af.lives = g.occupancy(af, state="disabled")
    af.cash = g.cashflow(af, "benefit")
    af.held_low = g.held_reserve(af, state="disabled", discount=0.03)
    af.held_high = g.held_reserve(af, state="disabled", discount=0.06)
    return af
"""
    # One term, so the book is one bucket, one program and one pass of the memo.
    book = {**BOOK, "term_months": [24, 24, 24, 24]}
    artifact, frame, _model, _points = _exported(body, tmp_path, book)
    folds = 0
    folding = lowering.fold

    def counted(*args: Any, **kwargs: Any) -> Any:  # noqa: ANN401 -- a passthrough
        nonlocal folds
        folds += 1
        return folding(*args, **kwargs)

    monkeypatch.setattr(lowering, "fold", counted)
    result = engine_named("jax").run(artifact, frame, FrameSink())
    assert folds == 2  # one fold per discount
    assert result.columns["cash"].to_list() != []


def test_a_stream_that_never_pays_for_a_policy_reads_no_amount(tmp_path: Path) -> None:
    """The amount is read only where the stream pays.

    A premium collected while active is 0.0 for a policy that starts on claim
    and never moves back to active, whatever the premium amount holds. A null
    for one such policy and a NaN for another would take the policy out of the
    line under IEEE arithmetic; here the term is exactly +0.0.
    """
    body = """
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph("cap", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.01)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.02)
    g.pays(
        af.monthly_benefit, while_in="disabled", timing="end_of_period", name="benefit"
    )
    g.collects(
        af.monthly_premium,
        while_in="active",
        timing="beginning_of_period",
        name="premium",
    )
    af.line = g.held_reserve(
        af, given="disabled", state="disabled", time_in=af.months_on_claim,
        discount=0.04,
    )
    return af
"""
    book = {**BOOK, "monthly_premium": [None, math.nan, 6.0, -8.0]}
    artifact, frame, model, points = _exported(body, tmp_path, book)
    result = engine_named("jax").run(artifact, frame, FrameSink())
    lines = result.columns["line"].to_list()
    assert all(
        cell == 0.0 and math.copysign(1.0, cell) == 1.0
        for row in lines
        for cell in row[-1:]
    )
    notes = " ".join(result.report.notes)
    assert "'monthly_premium' carries 1 amounts that are not there" in notes
    assert "keys that are not there" not in notes
    reference = pl.read_parquet(_reference(model, points, tmp_path))
    node_id = next(
        node["id"]
        for node in artifact["nodes"]
        if node.get("column") == "line" and node["kind"] == "computed"
    )
    for got, wanted in zip(lines, reference[node_id].to_list(), strict=True):
        assert got == pytest.approx(wanted, abs=BAND)


ACROSS_PERIODS = """
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.rate = (af.month.to_float() * 1e-5 + 0.001)
    af.accrued = af.rate.projection.previous_period(fill_value=0.001)
    g = StateGraph("fp", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.01)
    g.probability("active", "dead", af.accrued)
    g.probability("disabled", "dead", 0.02)
    af.line = g.occupancy(af, state="disabled")
    return af
"""


def test_a_rate_that_reads_across_periods_on_a_state_with_no_clock_is_answered(
    tmp_path: Path,
) -> None:
    """A rate out of a state with no clock may read the previous period."""
    artifact, frame, model, points = _exported(ACROSS_PERIODS, tmp_path)
    reference = pl.read_parquet(_reference(model, points, tmp_path))
    result = engine_named("jax").run(artifact, frame, FrameSink())
    node_id = next(
        node["id"] for node in artifact["nodes"] if node.get("column") == "line"
    )
    for got, wanted in zip(
        result.columns["line"].to_list(), reference[node_id].to_list(), strict=True
    ):
        assert got == pytest.approx(wanted, abs=BAND)


def _product_node(artifact: dict[str, Any]) -> dict[str, Any]:
    """Return the ``state_graph`` node of one document."""
    return next(node for node in artifact["nodes"] if node["kind"] == "state_graph")


def _inspected(artifact: dict[str, Any]) -> list[lowering.Finding]:
    """Return what inspection finds of a document's product and its reads.

    The edits below are hand-made, so a sealed document would be refused for
    its digests before this question is asked; the questions here are the
    product's and its lines', which is what ``stage_inspect`` asks after the
    validator has passed the document.
    """
    records = _records(artifact)
    node = _product_node(artifact)
    doors = [
        lowering.Door(record.node_id, call, record.read_dtypes)
        for record in records.values()
        if record.expr is not None
        for call in _calls_inside(op_node_from_json(record.expr))
        if call.name in lowering.DOORS
    ]
    return lowering.inspect_product(
        node, lowering.InspectionContext(records[node["id"]], doors)
    )


def _given_nowhere(artifact: dict[str, Any]) -> None:
    door = next(
        node
        for node in artifact["nodes"]
        if node["kind"] == "computed"
        and str((node.get("expr") or {}).get("name", "")).startswith("state_graph.")
    )
    door["expr"]["attrs"]["given"] = "nowhere"


def _a_weekly_axis(artifact: dict[str, Any]) -> None:
    _product_node(artifact)["state_graph"]["time_axis"]["frequency"] = "weekly"


def _annual_forces_on_a_weekly_axis(artifact: dict[str, Any]) -> None:
    payload = _product_node(artifact)["state_graph"]
    payload["time_axis"]["frequency"] = "weekly"
    for move in payload["transitions"]:
        if move["from"] == "active":
            move["intensity"] = move.pop("probability")


def _claim_rate(artifact: dict[str, Any]) -> dict[str, Any]:
    payload = _product_node(artifact)["state_graph"]
    return next(
        one
        for one in payload["transitions"]
        if one["from"] == "disabled" and one["to"] == "active"
    )


def _a_set_per_policy(artifact: dict[str, Any]) -> None:
    _claim_rate(artifact)["probability"]["cond"] = {
        "op": "call",
        "name": "is_in",
        "args": [
            {"op": "time_in", "state": "disabled"},
            {"op": "col", "name": "months_on_claim"},
        ],
        "attrs": {"nulls_equal": False},
    }


def _an_operation_it_cannot_lower(artifact: dict[str, Any]) -> None:
    move = _claim_rate(artifact)
    move["probability"]["then"] = {
        "op": "call",
        "name": "to_list",
        "args": [move["probability"]["then"]],
        "attrs": {},
    }


def _a_date_rate(artifact: dict[str, Any]) -> None:
    payload = _product_node(artifact)["state_graph"]
    payload["entries"][0]["expr"] = {"op": "col", "name": "valuation_date"}
    _claim_rate(artifact)["probability"] = {"op": "at_entry", "name": "age_at_claim"}
    # The column the entry reads is a date on the node's own record.
    node = _product_node(artifact)
    node["reads"] = [*node["reads"], "valuation_date"]
    artifact["nodes"].insert(
        0,
        {
            **next(n for n in artifact["nodes"] if n["kind"] == "input"),
            "id": "valuation_date",
            "column": "valuation_date",
            "dtype": "date",
        },
    )


@pytest.mark.parametrize(
    ("door", "edit", "sentence", "clause"),
    [
        ("occupancy", _given_nowhere, "declares no such state", "17.1"),
        ("held", _a_weekly_axis, "no length in years", "17.2"),
        ("occupancy", _annual_forces_on_a_weekly_axis, "annual force", "17.1"),
        ("occupancy", _a_set_per_policy, "a set per policy", "17"),
        ("occupancy", _an_operation_it_cannot_lower, "to_list", "17"),
        ("occupancy", _a_date_rate, "a date", "17"),
    ],
    ids=[
        "a-given-not-declared",
        "a-discount-on-a-weekly-axis",
        "an-annual-force-on-a-weekly-axis",
        "is-in-a-set-per-policy",
        "a-cell-tree-it-cannot-lower",
        "a-date-valued-rate",
    ],
)
def test_refused_by_name_at_inspection(
    door: str,
    edit: Any,  # noqa: ANN401 -- a callable taking the document
    sentence: str,
    clause: str,
    tmp_path: Path,
) -> None:
    artifact, _frame, _model, _points = _exported(DOORS[door], tmp_path)
    edit(artifact)
    findings = _inspected(artifact)
    assert any(sentence in one.what and one.clause == clause for one in findings), (
        findings
    )


# Bodies for the fix: a clean book exports, and the run reads a book whose
# one bad policy the record of a sampled export never saw.
A_LATER_DISCOUNT = """
    af, g = product(af)
    af.lives = g.occupancy(af, state="disabled")
    af.rate = af.valuation_rate + 0.01
    af.v = g.reserve(af, given="active", discount=af.rate)
    return af
"""
A_DISCOUNT_READ_FROM_THE_LIVES = """
    af, g = product(af)
    af.lives = g.occupancy(af, state="disabled")
    af.rate = af.valuation_rate + af.lives.list.sum() * 1e-6
    af.v = g.reserve(af, given="active", discount=af.rate)
    return af
"""


@pytest.mark.parametrize(
    "body",
    [A_LATER_DISCOUNT, A_DISCOUNT_READ_FROM_THE_LIVES],
    ids=["a-rate-after-the-lives", "a-rate-read-from-the-lives"],
)
def test_a_discount_the_run_has_not_reached_costs_a_fold_not_a_refusal(
    body: str, tmp_path: Path
) -> None:
    """Occupancy folds first and the discount stands on a later column: both answer."""
    artifact, frame, model, points = _exported(body, tmp_path)
    reference = _reference(model, points, tmp_path)
    result = engine_named("jax").run(artifact, frame, FrameSink(), every_node=True)
    report = compare_results(
        artifact,
        pl.read_parquet(reference),
        result.columns,
        before_manifest=read_manifest(reference),
        after_manifest=result.manifest,
    )
    assert report.verdict == "agree", report.lines


def test_a_reserve_of_several_streams_on_a_curve_answers(tmp_path: Path) -> None:
    """A curve read once per stream lays one axis, not an ambiguous one.

    Three streams on a jagged book make one line carry the same elapsed-years
    read three times, and the width behind it has to be known on the host.
    """
    body = """
    from gaspatchio.curves import Curve
    rising = Curve.from_zero_rates(tenors=[1.0, 30.0], rates=[0.03, 0.042])
    af, g = product(af)
    af.line = g.reserve(af, given="active", discount=rising)
    return af
"""
    artifact, frame, model, points = _exported(body, tmp_path)
    reference = _reference(model, points, tmp_path)
    result = engine_named("jax").run(artifact, frame, FrameSink(), every_node=True)
    report = compare_results(
        artifact,
        pl.read_parquet(reference),
        result.columns,
        before_manifest=read_manifest(reference),
        after_manifest=result.manifest,
    )
    assert report.verdict == "agree", report.lines


CLOCKED_AND_PROJECTED = """
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph("m", states=["active", "disabled", "dead"])
"""
A_SHORT_TABLE = (
    CLOCKED_AND_PROJECTED
    + """
    from gaspatchio.assumptions import Table
    import polars as pl
    table = Table(
        name="ctr_short",
        source=pl.DataFrame({"claim_month": list(range(12)), "ctr": [0.01] * 12}),
        dimensions={"claim_month": "claim_month"},
        value="ctr",
    )
    g.clock("disabled")
    g.probability("active", "disabled", 0.05)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", table.lookup(claim_month=g.time_in("disabled")))
    af.line = g.occupancy(af, state="disabled")
    return af
"""
)
PROBABILITY_BY_COLUMN = (
    CLOCKED_AND_PROJECTED
    + """
    g.probability("active", "disabled", 0.01)
    g.probability("active", "dead", af.q)
    g.probability("disabled", "dead", 0.02)
    af.line = g.occupancy(af, state="disabled")
    return af
"""
)
EXITS_PAST_ONE = (
    CLOCKED_AND_PROJECTED
    + """
    g.probability("active", "disabled", 0.6)
    g.probability("active", "dead", af.q)
    g.probability("disabled", "dead", 0.02)
    af.line = g.occupancy(af, state="disabled")
    return af
"""
)
OFF_THE_RUNG = (
    CLOCKED_AND_PROJECTED
    + """
    g.clock("disabled", ultimate_after=2)
    g.probability("active", "disabled", 0.05)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.01 + g.time_in("disabled") * 1e-3)
    af.line = g.occupancy(af, state="disabled")
    return af
"""
)
A_PATTERN_OFF_THE_RUNG = (
    CLOCKED_AND_PROJECTED
    + """
    g.clock("disabled", ultimate_after=2)
    g.probability("active", "disabled", 0.05)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.01)
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=g.time_in("disabled") * 1.0,
    )
    af.line = g.cashflow(af, "benefit")
    return af
"""
)


def _refused(
    body: str,
    clean: dict[str, list[Any]],
    book: dict[str, list[Any]],
    workspace: Path,
) -> str:
    """Return what the engine says of a book the export's clean one never showed."""
    artifact, _frame, _model, _points = _exported(body, workspace, clean)
    with pytest.raises(EngineRefusal) as refused:
        engine_named("jax").run(artifact, pl.DataFrame(book), FrameSink())
    return refused.value.report.render()


def test_a_miss_on_a_clocked_rate_names_the_cell_it_is_on(tmp_path: Path) -> None:
    """A check on a state's cells names its period and the count there."""
    clean = {**BOOK, "term_months": [7, 7, 7, 7]}
    book = {**BOOK, "term_months": [7, 24, 7, 7]}
    rendered = _refused(A_SHORT_TABLE, clean, book, tmp_path)
    assert "policy_id=2 (row 1), period 13 with 12 periods in the state" in rendered
    assert "lookup" in rendered


@pytest.mark.parametrize(
    ("body", "q", "named", "check"),
    [
        (PROBABILITY_BY_COLUMN, 1.5, "the move 'active' -> 'dead'", "probability"),
        (EXITS_PAST_ONE, 0.7, "the exits from 'active'", "exits"),
        (OFF_THE_RUNG, None, "the move 'disabled' -> 'dead'", "pool"),
        (A_PATTERN_OFF_THE_RUNG, None, "the stream 'benefit'", "pool"),
    ],
    ids=[
        "a-rate-that-is-no-probability",
        "exits-past-one",
        "a-rate-off-its-rung",
        "a-pattern-off-its-rung",
    ],
)
def test_a_fold_check_names_the_move_the_state_or_the_stream(
    body: str, q: float | None, named: str, check: str, tmp_path: Path
) -> None:
    columns = {**BOOK, "q": [0.002, 0.002, 0.002, 0.002]}
    clean = {**columns, "term_months": [4, 4, 4, 4]}
    bad = dict(columns)
    if q is not None:
        bad["q"] = [0.002, q, 0.002, 0.002]
    rendered = _refused(body, clean, bad, tmp_path)
    assert named in rendered
    assert f"state_graph.{check}" in rendered


def test_the_product_validates_and_runs_without_a_facet(tmp_path: Path) -> None:
    artifact, frame, _model, _points = _exported(DOORS["held"], tmp_path)
    assert "gaspatchio_state_graph_ir" not in artifact.get("facets", {})
    plan = ExecutionPlan.stage_inspect(artifact)
    assert not [one for one in plan.statuses if one.status == "refused"]
    with recording() as flags:
        assert isinstance(flags, FlagBook)
    result = engine_named("jax").run(artifact, frame, FrameSink())
    assert result.columns.height == frame.height


# The final review's shapes: what a line wrote, as the core answers it.


def _agrees(
    body: str, workspace: Path, book: dict[str, list[Any]] | None = None
) -> None:
    """Hold every line of one model to the core's own run, by the agreement rule."""
    artifact, frame, model, points = _exported(body, workspace, book)
    reference = _reference(model, points, workspace)
    result = engine_named("jax").run(artifact, frame, FrameSink(), every_node=True)
    report = compare_results(
        artifact,
        pl.read_parquet(reference),
        result.columns,
        before_manifest=read_manifest(reference),
        after_manifest=result.manifest,
    )
    assert report.missing == ()
    assert report.verdict == "agree", report.lines


A_SEED_MOVED_BETWEEN_VALUATIONS = """
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=12)
    g.probability("active", "disabled", 0.01)
    g.probability("active", "dead", 0.001)
    # The recovery reads the clock, so where the seed stands moves the numbers.
    g.probability(
        "disabled",
        "active",
        0.02 + g.time_in("disabled").clip(0, 12).to_float() * 0.01,
    )
    g.probability("disabled", "dead", 0.003)
    g.pays(af.monthly_benefit, while_in="disabled", timing="end_of_period", name="b")
    af.on_claim = af.months_on_claim
    af.lives = g.occupancy(af, state="disabled", given="disabled", time_in=af.on_claim)
    af.on_claim = af.months_on_claim + 7
    af.reserve = g.held_reserve(
        af, state="disabled", given="disabled", time_in=af.on_claim, discount=0.04
    )
    return af
"""


def test_a_seed_written_again_between_two_valuations_is_two_folds(
    tmp_path: Path,
) -> None:
    """A column written again between two reads is two valuations, not one fold."""
    _agrees(A_SEED_MOVED_BETWEEN_VALUATIONS, tmp_path)


_A_CLAIM_PRODUCT = A_SEED_MOVED_BETWEEN_VALUATIONS.split("    af.on_claim =", 1)[0]
_LIVES_AT_THE_SEED = (
    'g.occupancy(af, state="disabled", given="disabled", time_in=af.on_claim)'
)
_RESERVE_AT_THE_SEED = (
    'g.held_reserve(af, state="disabled", given="disabled", time_in=af.on_claim, '
    "discount=0.04)"
)


def _a_seed_written_from_its_own(read: str, first: str, second: str) -> str:
    """Return a model whose seed is written again from the valuation it seeds."""
    return (
        _A_CLAIM_PRODUCT
        + f"""
    af.on_claim = af.months_on_claim
    af.first = {first}
    af.on_claim = (
        when({read}.list.sum() > -1.0)
        .then(af.months_on_claim + 7)
        .otherwise(af.months_on_claim)
    )
    af.second = {second}
    return af
"""
    )


@pytest.mark.parametrize(
    ("read", "first", "second"),
    [
        (_LIVES_AT_THE_SEED, _LIVES_AT_THE_SEED, _LIVES_AT_THE_SEED),
        (_LIVES_AT_THE_SEED, _RESERVE_AT_THE_SEED, _LIVES_AT_THE_SEED),
        (_RESERVE_AT_THE_SEED, _RESERVE_AT_THE_SEED, _RESERVE_AT_THE_SEED),
    ],
    ids=["lives-then-lives", "reserve-then-lives", "reserve-then-reserve"],
)
def test_a_seed_written_from_its_own_valuation_holds_the_fold(
    read: str, first: str, second: str, tmp_path: Path
) -> None:
    """The core names a valuation by what was written: a later read is the same one.

    A seed written from the valuation's own answer does not start another
    valuation, so the read after that write is answered from the first fold.
    """
    _agrees(_a_seed_written_from_its_own(read, first, second), tmp_path)


AN_INTENSITY_STATE_PROVED_ON_ONE_EXIT_ONLY = """
    from gaspatchio.assumptions import Table
    import polars as pl
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.attained_age = (af.issue_age + af.month // 12).to_float()
    recovery = Table(
        name="ctr",
        source=pl.DataFrame({"claim_month": list(range(80)), "rate": [0.25] * 80}),
        dimensions={"claim_month": "claim_month"},
        value="rate",
    )
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=12)
    g.intensity("active", "disabled", 0.05 + af.attained_age * 1e-4)
    g.intensity("active", "dead", 0.002 + af.attained_age * 1e-5)
    # The recovery reads the clock with no clip, so it cannot be proved on the
    # rung; death reads no clock and can.
    g.intensity(
        "disabled", "active", recovery.lookup(claim_month=g.time_in("disabled"))
    )
    g.intensity("disabled", "dead", 0.01 + af.attained_age * 2e-5)
    g.pays(af.monthly_benefit, while_in="disabled", timing="end_of_period", name="b")
    af.lives = g.occupancy(af, state="disabled")
    af.reserve = g.held_reserve(af, state="disabled", discount=0.04)
    af.seeded = g.held_reserve(
        af,
        state="disabled",
        given="disabled",
        time_in=af.months_on_claim,
        discount=0.04,
    )
    return af
"""


def test_an_intensity_state_proved_on_one_exit_is_read_past_its_rung_whole(
    tmp_path: Path,
) -> None:
    """Converting a force reads its siblings, so every exit is read past the rung."""
    _agrees(AN_INTENSITY_STATE_PROVED_ON_ONE_EXIT_ONLY, tmp_path)


A_SEEDED_LINE = """
    af, g = product(af)
    af.line = g.occupancy(
        af,
        state="disabled",
        given="disabled",
        time_in=af.months_on_claim,
        entry={"age_at_claim": af.age_at_claim},
    )
    return af
"""
I64_MAX = 2**63 - 1


def test_a_seed_too_large_to_count_on_from_is_refused(tmp_path: Path) -> None:
    """A value standing for 'unknown' wraps the clock; the core refuses it."""
    book = {**BOOK, "months_on_claim": [0, I64_MAX, 1, 2]}
    rendered = _refused(A_SEEDED_LINE, BOOK, book, tmp_path)
    assert "too large to count on from" in rendered
    assert "state_graph.seed" in rendered


def test_a_seed_at_the_largest_count_is_answered(tmp_path: Path) -> None:
    """The largest seed the policy's boundaries can count on from is a seed."""
    # Policy 2 lays 13 boundaries: the core refuses anything above this one.
    book = {**BOOK, "months_on_claim": [0, I64_MAX - 13, 1, 2]}
    artifact, _frame, model, points = _exported(A_SEEDED_LINE, tmp_path, BOOK)
    pl.DataFrame(book).write_parquet(points)
    reference = pl.read_parquet(_reference(model, points, tmp_path))
    result = engine_named("jax").run(artifact, pl.DataFrame(book), FrameSink())
    node_id = next(
        node["id"]
        for node in artifact["nodes"]
        if node.get("column") == "line" and node["kind"] == "computed"
    )
    for got, wanted in zip(
        result.columns["line"].to_list(), reference[node_id].to_list(), strict=True
    ):
        assert got == pytest.approx(wanted, abs=BAND)


A_RATE_BY_COLUMN_OUT_OF_ACTIVE = (
    CLOCKED_AND_PROJECTED
    + """
    g.clock("disabled")
    g.probability("active", "disabled", af.q)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.02)
    af.line = g.occupancy(af, state="disabled")
    return af
"""
)
A_RATE_BY_COLUMN_OUT_OF_A_CLOCKED_STATE = (
    CLOCKED_AND_PROJECTED
    + """
    g.clock("disabled")
    g.probability("active", "disabled", 0.01)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", af.q)
    af.line = g.occupancy(af, state="disabled")
    return af
"""
)
A_REDUCED_HISTORY = (
    CLOCKED_AND_PROJECTED
    + """
    g.clock("disabled")
    g.probability("active", "disabled", af.q.list.mean())
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.02)
    af.line = g.occupancy(af, state="disabled")
    return af
"""
)
ONE_TERM = {**BOOK, "term_months": [12, 12, 12, 12]}


def _a_list_of(values: int) -> list[float]:
    return [0.01 + i * 1e-4 for i in range(values)]


def _with_q(values: int) -> dict[str, list[Any]]:
    """Return a book whose second policy's ``q`` holds ``values`` values."""
    q = [_a_list_of(13), _a_list_of(values), _a_list_of(13), _a_list_of(13)]
    return {**ONE_TERM, "q": q}


@pytest.mark.parametrize(
    "body",
    [A_RATE_BY_COLUMN_OUT_OF_ACTIVE, A_RATE_BY_COLUMN_OUT_OF_A_CLOCKED_STATE],
    ids=["a-state-with-no-clock", "a-clocked-state"],
)
@pytest.mark.parametrize("values", [20, 12, 7], ids=["longer", "one-short", "short"])
def test_a_list_of_another_projection_s_length_is_refused(
    body: str, values: int, tmp_path: Path
) -> None:
    """Read by position it would put one projection's values in another's periods."""
    rendered = _refused(body, _with_q(13), _with_q(values), tmp_path)
    assert f"'q' holds {values} values" in rendered
    assert "lays 13 boundaries" in rendered
    assert "af.projection.set(...)" in rendered


def test_a_list_read_with_no_clock_is_told_to_reduce_it_where_it_is_read(
    tmp_path: Path,
) -> None:
    """The real route through a state with no clock: its cell plan is off the clock."""
    rendered = _refused(
        A_RATE_BY_COLUMN_OUT_OF_ACTIVE, _with_q(13), _with_q(12), tmp_path
    )
    assert ".list.mean() or .list.get(0), say, and the list is read whole" in rendered


def test_a_list_of_the_projection_s_length_is_read(tmp_path: Path) -> None:
    _agrees(A_RATE_BY_COLUMN_OUT_OF_ACTIVE, tmp_path, _with_q(13))


def test_a_list_a_rate_reduces_to_one_value_is_not_held_to_the_projection(
    tmp_path: Path,
) -> None:
    """A rate reading a list's mean reads it whole, whatever its length."""
    _agrees(A_REDUCED_HISTORY, tmp_path, _with_q(5))


A_MOVE_PATTERN_READING_ACROSS_PERIODS = (
    CLOCKED_AND_PROJECTED
    + """
    g.clock("disabled")
    g.probability("active", "disabled", 0.01)
    g.probability("disabled", "dead", 0.02)
    af.base = 1.0 + af.month / 100.0
    g.pays(
        af.monthly_benefit,
        on=("disabled", "dead"),
        name="lump",
        pattern=af.base.projection.previous_period(fill_value=1.0),
    )
    af.lives = g.occupancy(af, state="disabled")
    af.cash = g.cashflow(af, "lump")
    return af
"""
)


A_MOVE_PATTERN_ON_A_LIST = (
    CLOCKED_AND_PROJECTED
    + """
    g.clock("disabled")
    g.probability("active", "disabled", 0.01)
    g.probability("disabled", "dead", 0.02)
    g.pays(
        af.monthly_benefit,
        on=("disabled", "dead"),
        name="lump",
        pattern=af.q.projection.previous_period(fill_value=1.0),
    )
    af.cash = g.cashflow(af, "lump")
    return af
"""
)


def test_a_move_pattern_of_another_length_is_refused_as_a_pattern(
    tmp_path: Path,
) -> None:
    """A move pattern read across periods is said of the pattern, not of a rate."""
    rendered = _refused(A_MOVE_PATTERN_ON_A_LIST, _with_q(13), _with_q(20), tmp_path)
    assert "the pattern of the payment 'lump' holds 20 values" in rendered
    assert "lays 13 boundaries" in rendered
    assert "a rate that reads across" not in rendered
    assert "write in the rate" not in rendered


def test_a_pattern_on_a_move_out_of_a_clocked_state_is_not_a_cell_tree(
    tmp_path: Path,
) -> None:
    """Section 17 says only a payment while in a state is read on its cells."""
    _agrees(A_MOVE_PATTERN_READING_ACROSS_PERIODS, tmp_path)


ONE_RATE_AND_ONE_DISCOUNT = """
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=6)
    g.probability("active", "disabled", 0.01)
    g.probability("active", "dead", af.q)
    g.probability("disabled", "dead", 0.02)
    g.pays(af.monthly_benefit, while_in="disabled", timing="end_of_period", name="b")
    af.line = g.reserve(af, given="active", discount=af.disc)
    return af
"""


@pytest.mark.parametrize(
    ("column", "value", "named"),
    [
        ("q", float("nan"), "state_graph.probability"),
        ("disc", -1.0, "state_graph.discount"),
    ],
    ids=["a-nan-rate", "a-discount-at-minus-one"],
)
def test_a_value_caught_by_the_rate_or_the_discount_is_not_blamed_on_the_pattern(
    column: str, value: float, named: str, tmp_path: Path
) -> None:
    """A NaN answer already explained names its cause, not a pattern that is fine."""
    clean = {**BOOK, "q": [0.002] * 4, "disc": [0.04] * 4}
    bad = {
        **clean,
        column: [0.002 if column == "q" else 0.04, value, *clean[column][2:]],
    }
    rendered = _refused(ONE_RATE_AND_ONE_DISCOUNT, clean, bad, tmp_path)
    assert named in rendered
    assert "state_graph.pattern" not in rendered


TWO_CLOCKED_STATES = """
    from gaspatchio.curves import Curve
    rising = Curve.from_zero_rates(tenors=[1.0, 30.0], rates=[0.03, 0.042])
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph("two", states=["active", "disabled", "lapsed", "dead"])
    g.clock("disabled", ultimate_after=6)
    g.clock("lapsed")
    on_claim = g.time_in("disabled")
    since_lapse = g.time_in("lapsed")
    g.probability("active", "disabled", 0.02)
    g.probability("active", "lapsed", 0.03)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "active", when(on_claim < 6).then(0.1).otherwise(0.02))
    g.probability("disabled", "dead", 0.004)
    g.probability("lapsed", "active", when(since_lapse < 3).then(0.05).otherwise(0.01))
    g.probability("lapsed", "dead", 0.002)
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=when(on_claim < 2).then(0.0).otherwise(1.0),
    )
    g.pays(
        af.monthly_benefit,
        while_in="lapsed",
        timing="beginning_of_period",
        name="lapse_bonus",
        pattern=when(since_lapse < 1).then(1.0).otherwise(0.0),
    )
    af.lives = g.occupancy(af, state="lapsed")
    af.res = g.held_reserve(af, state="disabled", discount=rising)
    af.value_on_claim = g.reserve(
        af, given="disabled", discount=0.03, time_in=af.months_on_claim
    )
    af.res_on_lapse = g.held_reserve(
        af, state="lapsed", given="lapsed", discount=rising, time_in=af.months_on_claim
    )
    return af
"""


def test_two_clocked_states_one_pooled_and_one_full_are_each_on_their_own_cells(
    tmp_path: Path,
) -> None:
    """Each clock pools or does not by its own setting, with a seeded lane on each."""
    _agrees(TWO_CLOCKED_STATES, tmp_path)


@pytest.mark.parametrize(
    ("version", "wanted"),
    [("0.11.2", (0, 11, 2)), ("0.12.0rc1", (0, 12, 0)), ("1.dev0", (1,)), ("x", ())],
)
def test_a_jax_version_parses_tolerantly(version: str, wanted: tuple[int, ...]) -> None:
    """A pre-release must not break collection, where the gate is built."""
    assert release_of(version) == wanted
