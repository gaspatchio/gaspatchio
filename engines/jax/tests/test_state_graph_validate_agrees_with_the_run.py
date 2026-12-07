# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""``validate --engine jax`` names what the run will do with a product's trees.

The report reads a state graph's rates, patterns and values at entry, and every
door's seeds and discount, before the book is opened. A curve recipe this
engine does not evaluate, or an operand whose status a line's own tree would
report as refused, has to read refused there and refuse the run in the same
sentence; a valid model has to keep reading lowered. Each refusal is checked
against the run on the same document, and each lowered form against Polars.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

import gaspatchio_jax  # noqa: F401 -- turns on 64-bit doubles
from gaspatchio import ActuarialFrame
from gaspatchio.curves import Curve
from gaspatchio.engines import engine_named
from gaspatchio.engines.protocol import FrameSink
from gaspatchio.engines.report import EngineRefusal
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.multistate import StateGraph
from gaspatchio_jax.plan import ExecutionPlan
from tests.agreement_band import assert_agrees

if TYPE_CHECKING:
    from collections.abc import Callable

VALUATION = dt.date(2025, 1, 1)
LOG_LINEAR = Curve.from_zero_rates(
    tenors=[1.0, 30.0], rates=[0.03, 0.05], interpolation="log_linear"
)
LINEAR = Curve.from_zero_rates(tenors=[1.0, 30.0], rates=[0.03, 0.05])
SMITH_WILSON = Curve.fit_smith_wilson(
    tenors=[1.0, 5.0, 10.0], rates=[0.03, 0.035, 0.04]
)

BOOK = pl.DataFrame(
    {
        "policy_id": [1, 2, 3],
        "term_months": [6, 6, 6],
        "months_on_claim": [1, 2, 3],
        "rate": [0.04, 0.03, 0.02],
        "benefit": [100.0, 200.0, 150.0],
        "duration": [0.5, 1.0, 2.0],
        "flag": [True, False, True],
    }
)


def _product(
    af: Any,  # noqa: ANN401 -- a proxy handed through
    name: str,
    *,
    rate: Callable[[Any], Any] | float = 0.1,
    pattern: Callable[[Any], Any] | None = None,
    entry: Callable[[Any], Any] | None = None,
) -> tuple[Any, StateGraph]:
    """Return a frame and a product whose rate, pattern and entry can read a curve."""
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph(name, states=["healthy", "sick", "gone"])
    g.clock("sick")
    if entry is not None:
        g.at_entry("sick", entry(af), name="e")
    g.probability("healthy", "sick", 0.2)
    g.probability("sick", "gone", rate(af) if callable(rate) else rate)
    g.pays(
        af.benefit,
        while_in="sick",
        timing="end_of_period",
        name="benefit",
        pattern=None if pattern is None else pattern(af),
    )
    return af, g


def _document(af: Any) -> dict[str, Any]:  # noqa: ANN401
    af.collect()
    return json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )


def _refused(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        (one.node_id, one.condition or "")
        for one in engine_named("jax").validate_tree(document)
        if one.status == "refused"
    ]


def _run_refusal(document: dict[str, Any]) -> str:
    with pytest.raises(EngineRefusal) as refused:
        engine_named("jax").run(document, BOOK, FrameSink())
    return str(refused.value)


def _bits(frame: pl.DataFrame, line: str) -> list[list[str]]:
    return [[v.hex() for v in row] for row in frame.sort("policy_id")[line].to_list()]


def _reserve(af: Any, g: StateGraph, discount: object) -> Any:  # noqa: ANN401
    af.z = g.reserve(af, given="healthy", discount=discount)
    return af


CURVE_CASES: dict[str, Callable[[Any], Any]] = {
    "a discount": lambda af: _reserve(*_product(af, "discount"), LOG_LINEAR),
    "a rate": lambda af: _occupancy(
        _product(af, "rate", rate=lambda af: LOG_LINEAR.spot_rate(af.duration) * 0.1)
    ),
    "a pattern": lambda af: _cashflow(
        _product(af, "pattern", pattern=lambda af: LOG_LINEAR.spot_rate(af.duration))
    ),
    "a value at entry": lambda af: _occupancy(
        _product(af, "entry", entry=lambda af: LOG_LINEAR.spot_rate(af.duration))
    ),
}


def _occupancy(made: tuple[Any, StateGraph]) -> Any:  # noqa: ANN401
    af, g = made
    af.z = g.occupancy(af, state="sick")
    return af


def _cashflow(made: tuple[Any, StateGraph]) -> Any:  # noqa: ANN401
    af, g = made
    af.z = g.cashflow(af, "benefit")
    return af


@pytest.mark.parametrize("label", list(CURVE_CASES))
def test_a_curve_the_engine_cannot_evaluate_reads_refused_at_validate(
    label: str,
) -> None:
    """A log-linear recipe is refused before the book, and the run says the same."""
    af = CURVE_CASES[label](ActuarialFrame(BOOK))
    document = _document(af)
    refused = _refused(document)
    assert refused, "validate reported the model lowered"
    node, words = refused[0]
    assert "log_linear" in words
    assert "evaluates a linear knot curve" in words
    run = _run_refusal(document)
    assert words in run
    assert node in run


def test_a_seed_reading_such_a_curve_reads_refused_at_validate() -> None:
    """The seed's own tree is read as the line's, on the line that carries it."""
    af = ActuarialFrame(BOOK).projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph("seed", states=["healthy", "sick", "gone"])
    g.clock("sick")
    entry = g.at_entry("sick", af.duration, name="e")
    g.probability("healthy", "sick", 0.2)
    g.probability("sick", "gone", 0.1 + entry * 0.01)
    af.z = g.occupancy(
        af,
        state="sick",
        given="sick",
        time_in=af.months_on_claim,
        entry={"e": LOG_LINEAR.spot_rate(af.duration)},
    )
    document = _document(af)
    refused = _refused(document)
    assert refused
    assert "log_linear" in refused[0][1]
    assert refused[0][1] in _run_refusal(document)


@pytest.mark.parametrize(
    "label", ["a discount", "a rate", "a pattern", "a value at entry"]
)
def test_a_linear_curve_keeps_reading_lowered_and_runs(label: str) -> None:
    """The curve the engine does evaluate is not refused: the run agrees with Polars."""
    builders: dict[str, Callable[[Any], Any]] = {
        "a discount": lambda af: _reserve(*_product(af, "discount"), LINEAR),
        "a rate": lambda af: _occupancy(
            _product(af, "rate", rate=lambda af: LINEAR.spot_rate(af.duration) * 0.1)
        ),
        "a pattern": lambda af: _cashflow(
            _product(af, "pattern", pattern=lambda af: LINEAR.spot_rate(af.duration))
        ),
        "a value at entry": lambda af: _occupancy(
            _product(af, "entry", entry=lambda af: LINEAR.spot_rate(af.duration))
        ),
    }
    af = builders[label](ActuarialFrame(BOOK))
    polars = af.collect().sort("policy_id")["z"].to_list()
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    assert _refused(document) == []
    answered = (
        engine_named("jax").run(document, BOOK, FrameSink()).columns.sort("policy_id")
    )["z"].to_list()
    assert_agrees(answered, polars, f"{label}: z against Polars")


@pytest.mark.parametrize(
    "written",
    [
        "af.rate * 2.0",
        "af.rate.round(2)",
        "af.rate.fill_null(0.03)",
        "af.rate.clip(0.0, 1.0)",
        "af.rate + 0.01",
    ],
)
def test_a_discount_the_run_answers_is_not_refused(written: str) -> None:
    """The status walk reads an ordinary discount as a line would: lowered."""

    def build(af: Any) -> Any:  # noqa: ANN401
        made_af, g = _product(af, "ok-discount")
        return _reserve(made_af, g, eval(written, {"af": made_af}))  # noqa: S307

    af = build(ActuarialFrame(BOOK))
    polars = af.collect().sort("policy_id")["z"].to_list()
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    assert _refused(document) == []
    answered = (
        engine_named("jax").run(document, BOOK, FrameSink()).columns.sort("policy_id")
    )["z"].to_list()
    assert_agrees(answered, polars, f"{written}: z against Polars")


def _claim_book_valuation(
    build: Callable[[Any], tuple[Any, StateGraph]],
) -> Callable[[Any], Any]:
    """Return a model valuing a book on claim: its lives never stand in ``healthy``."""

    def main(af: Any) -> Any:  # noqa: ANN401
        made, g = build(af)
        made.z = g.reserve(
            made, given="sick", time_in=made.months_on_claim, discount=0.04
        )
        return made

    return main


def _rate_into_claim(af: Any) -> tuple[Any, StateGraph]:  # noqa: ANN401
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph("unreached-rate", states=["healthy", "sick", "gone"])
    g.clock("sick")
    g.probability("healthy", "sick", LOG_LINEAR.spot_rate(af.duration) * 0.1)
    g.probability("sick", "gone", 0.1)
    g.pays(af.benefit, while_in="sick", timing="end_of_period", name="benefit")
    return af, g


def _pattern_in_healthy(af: Any) -> tuple[Any, StateGraph]:  # noqa: ANN401
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph("unreached-pattern", states=["healthy", "sick", "gone"])
    g.clock("sick")
    g.probability("healthy", "sick", 0.2)
    g.probability("sick", "gone", 0.1)
    g.pays(af.benefit, while_in="sick", timing="end_of_period", name="benefit")
    g.pays(
        af.benefit,
        while_in="healthy",
        timing="beginning_of_period",
        name="premium",
        pattern=LOG_LINEAR.spot_rate(af.duration),
    )
    return af, g


def _pattern_on_the_move_in(af: Any) -> tuple[Any, StateGraph]:  # noqa: ANN401
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph("unreached-move", states=["healthy", "sick", "gone"])
    g.clock("sick")
    g.probability("healthy", "sick", 0.2)
    g.probability("sick", "gone", 0.1)
    g.pays(af.benefit, while_in="sick", timing="end_of_period", name="benefit")
    g.pays(
        af.benefit,
        on=("healthy", "sick"),
        name="lump",
        pattern=LOG_LINEAR.spot_rate(af.duration),
    )
    return af, g


@pytest.mark.parametrize(
    "build",
    [_rate_into_claim, _pattern_in_healthy, _pattern_on_the_move_in],
    ids=[
        "a rate into the claim state",
        "a pattern in healthy",
        "a pattern on the move in",
    ],
)
def test_a_curve_a_fold_never_reads_keeps_answering(
    build: Callable[[Any], tuple[Any, StateGraph]],
) -> None:
    """A claims book never stands in the state whose tree reads the curve: it runs."""
    af = _claim_book_valuation(build)(ActuarialFrame(BOOK))
    polars = af.collect().sort("policy_id")["z"].to_list()
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    assert _refused(document) == []
    answered = (
        engine_named("jax").run(document, BOOK, FrameSink()).columns.sort("policy_id")
    )["z"].to_list()
    assert_agrees(answered, polars, "a claims book: z against Polars")


def _claim_exit(curve: Curve, site: str) -> Callable[[Any], Any]:
    """Return a claims-book valuation whose own state's tree reads ``curve``.

    The clocked ``given`` has no way back, so no life is ever on its grid, and
    the fold reads the state only on the seed lane.
    """

    def main(af: Any) -> Any:  # noqa: ANN401
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        spot = curve.spot_rate(af.duration)
        g = StateGraph(f"lane-{site}", states=["healthy", "sick", "gone"])
        g.clock("sick")
        g.probability("healthy", "sick", 0.2)
        g.probability("sick", "gone", spot * 0.1 if site == "rate" else 0.1)
        if site == "on-move":
            g.pays(af.benefit, on=("sick", "gone"), name="benefit", pattern=spot)
        else:
            g.pays(
                af.benefit,
                while_in="sick",
                timing="end_of_period",
                name="benefit",
                pattern=spot if site == "pattern" else None,
            )
        af.z = g.reserve(af, given="sick", time_in=af.months_on_claim, discount=0.04)
        return af

    return main


@pytest.mark.parametrize("site", ["rate", "pattern", "on-move"])
@pytest.mark.parametrize(
    ("curve", "words"),
    [(LOG_LINEAR, "log_linear"), (SMITH_WILSON, "fitted parameters")],
    ids=["log-linear", "Smith-Wilson"],
)
def test_a_curve_on_a_clocked_given_s_own_lane_is_refused_at_validate(
    curve: Curve, words: str, site: str
) -> None:
    """A seeded life stands in its ``given`` from the start: the fold reads it."""
    document = _document(_claim_exit(curve, site)(ActuarialFrame(BOOK)))
    refused = _refused(document)
    assert refused, "validate reported the model lowered"
    assert words in refused[0][1]
    assert refused[0][1] in _run_refusal(document)


def test_a_curve_a_second_read_reaches_is_refused_on_the_product() -> None:
    """One door reading the state is enough for the run to refuse the fold."""

    def main(af: Any) -> Any:  # noqa: ANN401
        made, g = _rate_into_claim(af)
        made.z = g.reserve(
            made, given="sick", time_in=made.months_on_claim, discount=0.04
        )
        made.y = g.reserve(made, given="healthy", discount=0.04)
        return made

    document = _document(main(ActuarialFrame(BOOK)))
    refused = _refused(document)
    assert refused
    assert "log_linear" in refused[0][1]
    assert refused[0][1] in _run_refusal(document)


def _door_of(tree: dict[str, Any]) -> dict[str, Any] | None:
    """Return the state graph door inside one line's tree, or None."""
    if tree.get("op") == "call" and str(tree.get("name")).startswith("state_graph."):
        return tree
    for key in ("left", "right", "cond", "then", "otherwise"):
        child = tree.get(key)
        if isinstance(child, dict):
            found = _door_of(child)
            if found is not None:
                return found
    for argument in tree.get("args") or ():
        if isinstance(argument, dict):
            found = _door_of(argument)
            if found is not None:
                return found
    return None


# An operand carrying an operation this engine refuses by its status. No model
# of this framework's own can write one -- the core refuses a raw expression in
# a discount or a seed, and writes no such call -- but a document from another
# producer can, and a line's own status walk reads it the same way.
_REFUSED_OPERATION: dict[str, Any] = {
    "op": "call",
    "name": "to_list",
    "args": [{"op": "col", "name": "rate"}],
    "attrs": {},
}


def _findings_for(
    made: tuple[Any, StateGraph],
    set_operand: Callable[[dict[str, Any]], None],
) -> dict[str, Any]:
    """Return the product inspection's findings, one door operand rewritten."""
    af, g = made
    af = (
        _reserve(af, g, af.rate)
        if set_operand is _in_the_discount
        else _occupied(af, g)
    )
    document = _document(af)
    plan = ExecutionPlan.stage_inspect(document)
    node = next(
        one for one in document["nodes"] if str(one.get("column") or "").startswith("z")
    )
    record = plan.records[str(node["id"])]
    door = _door_of(record.expr or {})
    assert door is not None
    set_operand(door)
    return plan._inspect_products()  # noqa: SLF001 -- the report's own step


def _occupied(af: Any, g: StateGraph) -> Any:  # noqa: ANN401
    af.z = g.occupancy(af, state="sick", given="sick", time_in=af.months_on_claim)
    return af


def _in_the_discount(door: dict[str, Any]) -> None:
    door["args"][-1] = dict(_REFUSED_OPERATION)


def _in_the_seed(door: dict[str, Any]) -> None:
    door["args"][0] = dict(_REFUSED_OPERATION)


@pytest.mark.parametrize(
    "rewrite",
    [_in_the_discount, _in_the_seed],
    ids=["a discount", "a seed"],
)
def test_a_refused_operation_in_an_operand_reads_refused_at_inspection(
    rewrite: Callable[[dict[str, Any]], None],
) -> None:
    """The status walk reads a door's operands as a line reads its own."""
    made = _product(ActuarialFrame(BOOK), f"refused-{rewrite.__name__}")
    found = _findings_for(made, rewrite)
    assert any(key.startswith("z") for key in found)
