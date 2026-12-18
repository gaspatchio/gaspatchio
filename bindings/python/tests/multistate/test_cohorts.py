# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""How many cohorts a state graph folds, said in the model's words, and what it costs.

Policies that agree on every column a product's fold reads -- the rates'
columns, the values at entry, each policy's term and the seeds of a claim
open at valuation -- fold once between them. Each time the plan runs the fold
logs how many rows it valued as how many cohorts, on which columns; where the
cohorts are more than a quarter of the rows and the fold evaluated millions of
rate values, it warns, naming the column that keeps them apart.
"""

from __future__ import annotations

import datetime
import functools
import json
import math
import re
import time
import warnings
from typing import TYPE_CHECKING, Any, Literal

import polars as pl
import pytest
from loguru import logger

from gaspatchio import ActuarialFrame, PerformanceWarning, _shape, when
from gaspatchio.assumptions import Table
from gaspatchio.frame import _across_rows
from gaspatchio.frame.lowering import artefacts, state_graph_fold
from gaspatchio.frame.lowering.state_graph_spec import COHORT_COUNT
from gaspatchio.multistate import StateGraph
from gaspatchio.scenarios import Sum, run_aggregated, with_scenarios
from tests.multistate.ip_book import ip_tables, projected
from tests.multistate.test_dlr_declaration import declare
from tests.multistate.test_dlr_gates import gates_book

if TYPE_CHECKING:
    from collections.abc import Iterator

    from gaspatchio.column.expression_proxy import ExpressionProxy

type EngineType = Literal["streaming", "in-memory"]


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


@pytest.fixture
def said() -> Iterator[list[str]]:
    """Collect what gaspatchio logs at INFO while a test runs."""
    lines: list[str] = []
    sink = logger.add(
        lambda message: lines.append(message.record["message"]), level="INFO"
    )
    try:
        yield lines
    finally:
        logger.remove(sink)


def book(n: int) -> pl.DataFrame:
    """``n`` policies alike in every rate, and a key that differs by policy."""
    return pl.DataFrame(
        {
            "policy_id": list(range(1, n + 1)),
            "inception": [0.1] * n,
            "key": [float(i) for i in range(n)],
        }
    )


def valued(frame: pl.DataFrame, *, keyed: bool) -> ActuarialFrame:
    """Read the book's lives on claim; ``keyed`` has the inception read the key."""
    return valued_on(ActuarialFrame(frame), keyed=keyed)


def valued_on(af: ActuarialFrame, *, keyed: bool) -> ActuarialFrame:
    """Project ``af`` three months and read its lives on claim."""
    af = af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )
    inception = af.inception * (1.0 + 0.0 * af.key) if keyed else af.inception
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", inception)
    g.probability("active", "dead", 0.01)
    g.probability("disabled", "dead", 0.25)
    af.on_claim = g.occupancy(af, state="disabled")
    return af


def folded_lines(said: list[str]) -> list[str]:
    return [line for line in said if line.startswith("StateGraph 'ip': valued")]


def per_policy_warnings(caught: list[warnings.WarningMessage]) -> list[str]:
    return [
        str(w.message) for w in caught if issubclass(w.category, PerformanceWarning)
    ]


def test_the_fold_says_how_many_rows_it_valued_as_how_many_cohorts(
    said: list[str],
) -> None:
    valued(book(8), keyed=False).collect()

    (line,) = folded_lines(said)
    assert re.fullmatch(
        r"StateGraph 'ip': valued 8 rows as 1 cohort on af\.inception and each "
        r"policy's term \(num_proj_months\); [\d,.]+( million)? rate values folded "
        r"in \d+\.\d\d s\.",
        line,
    ), line


def test_a_seed_is_said_as_the_model_passed_it(said: list[str]) -> None:
    tables = ip_tables("cohorts")
    claims = pl.DataFrame(
        {
            "policy_id": [1, 2, 3],
            "issue_age": [50, 50, 55],
            "term_months": [180, 180, 120],
            "monthly_benefit": [1.0, 1.0, 1.0],
            "months_on_claim": [3, 3, 30],
            "age_at_claim": [49, 49, 52],
        }
    )
    af = projected(claims)
    g = declare(af, tables)
    af.claims = g.occupancy(
        af,
        state="disabled",
        given="disabled",
        time_in=af.months_on_claim,
        entry={"age_at_claim": af.age_at_claim},
    )
    af.collect()

    (line,) = [one for one in said if one.startswith("StateGraph 'ip': valued 3")]
    assert "valued 3 rows as 2 cohorts on " in line, line
    assert "time_in=af.months_on_claim" in line, line
    assert "entry= 'age_at_claim' (af.age_at_claim)" in line, line
    assert "each policy's term (num_proj_months);" in line, line
    assert "__state_graph_" not in line


def test_a_fold_of_one_cohort_per_policy_warns_naming_the_column_that_keeps_them_apart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(state_graph_fold, "_COHORT_WARNING_CELLS", 1)
    with pytest.warns(PerformanceWarning) as caught:
        valued(book(8), keyed=True).collect()

    (message,) = per_policy_warnings(caught.list)
    assert re.match(
        r"StateGraph 'ip': 8 rows made 8 cohorts on af\.inception, af\.key and "
        r"each policy's term \(num_proj_months\), so the cohorts share little: "
        r"[\d,.]+( million)? rate values\. Of these, af\.key takes the most values "
        r"\(8\)\. Policies that agree on every one of these columns fold once "
        r"between them\. A rating factor read as a few levels",
        message,
    ), message
    assert message.endswith(
        "If af.key truly differs by policy, folding per policy is the cost of that "
        "basis."
    ), message
    assert "ultimate_after" not in message  # the product keeps no clock


def test_a_fold_kept_apart_by_its_terms_says_so_and_what_bounds_the_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(state_graph_fold, "_COHORT_WARNING_CELLS", 1)
    tables = ip_tables("cohorts")
    af = projected(gates_book())
    af.on_claim = declare(af, tables).occupancy(af, state="disabled")
    with pytest.warns(PerformanceWarning) as caught:
        af.collect()

    (message,) = per_policy_warnings(caught.list)
    assert (
        "Of these, each policy's term (num_proj_months) takes the most values (23): "
        "policies whose terms differ fold apart" in message
    ), message
    assert "rating factor" not in message
    assert "truly differs by policy" not in message
    assert message.endswith(
        "Where the basis makes the rates of 'disabled' the same from some number of "
        "periods K on, g.clock('disabled', ultimate_after=K) bounds the cells each "
        "policy folds there."
    ), message


@pytest.mark.parametrize(
    ("label", "frame"),
    [("one policy", book(1)), ("eight policies, eight cohorts", book(8))],
)
def test_a_book_below_the_floor_does_not_warn(label: str, frame: pl.DataFrame) -> None:
    """Both are past N/4, on a few hundred rate values: nothing a model feels."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        valued(frame, keyed=True).collect()
    assert per_policy_warnings(caught) == [], label


def test_the_disability_gates_book_folds_without_a_warning(said: list[str]) -> None:
    """23 cohorts of 40 policies is more than a quarter, and below the floor."""
    tables = ip_tables("cohorts")
    af = projected(gates_book())
    af.on_claim = declare(af, tables).occupancy(af, state="disabled")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        af.collect()

    assert per_policy_warnings(caught) == []
    assert any("valued 40 rows as 23 cohorts" in line for line in said), said


def test_a_batch_runner_says_each_batch(said: list[str]) -> None:
    def model(af: ActuarialFrame) -> ActuarialFrame:
        out = valued_on(af, keyed=False)
        out.total = out.on_claim.list.sum()
        return out

    run_aggregated(model, book(8), [Sum("total").alias("total")], batch_size=4)
    lines = folded_lines(said)

    assert lines, said
    assert all(
        line.startswith("StateGraph 'ip': valued this batch of 4 rows as 1 cohort")
        for line in lines
    ), lines


def test_the_count_never_reaches_the_frame() -> None:
    out = valued(book(3), keyed=False).collect()
    assert COHORT_COUNT not in out.columns
    assert COHORT_COUNT.startswith(state_graph_fold.STATE_GRAPH_PREFIX)


# --- the batch guard reads the fold and its fields as each policy's own ------------


def _written(af: ActuarialFrame) -> dict[str, Any]:
    """Return the plan as Polars writes it."""
    plan = af._df  # noqa: SLF001 -- the plan the batch guard reads
    assert plan is not None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        written: dict[str, Any] = json.loads(
            _across_rows._without_tables(plan.serialize(format="json"))  # noqa: SLF001
        )
    return written


def _expressions(node: object) -> Iterator[dict[str, Any]]:
    """Yield every expression a ``with_columns`` step of the plan writes."""
    if isinstance(node, dict):
        for kind, body in node.items():
            if kind == "HStack" and isinstance(body, dict):
                yield from body["exprs"]
            yield from _expressions(body)
    elif isinstance(node, list):
        for child in node:
            yield from _expressions(child)


def _the_fold_s(af: ActuarialFrame) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return the fold's expression and those that gather its fields onto the rows."""
    own = [e for e in _expressions(_written(af)) if _across_rows._the_fold_s_own(e)]  # noqa: SLF001
    (fold,) = [e for e in own if "AnonymousFunction" in e["Alias"][0]]
    return fold, [e for e in own if e is not fold]


def test_the_batch_guard_reads_the_fold_and_its_fields_as_each_policy_s_own() -> None:
    af = valued(book(3), keyed=False)
    fold, fields = _the_fold_s(af)

    valuation = fold["Alias"][1]
    spec, _ = artefacts._STATE_GRAPH_FOLDS[valuation]  # noqa: SLF001
    assert valuation not in af.columns
    assert [field["Alias"][1] for field in fields] == list(
        state_graph_fold.fold_columns(spec)
    )
    assert _across_rows._read_the_plan(af._df) is None  # noqa: SLF001


@pytest.mark.parametrize(
    "change",
    [
        "the_fold_named_as_no_valuation",
        "the_fold_reading_a_calculation",
        "the_fold_reading_two_structs",
        "a_field_named_as_another_valuation",
        "a_field_read_from_no_pack",
        "a_field_gathered_by_another_field",
        "a_field_gathered_to_one_value",
        "a_field_taken_from_a_column",
    ],
)
def test_an_expression_shaped_almost_like_the_fold_s_is_not_read_as_it(
    change: str,
) -> None:
    af = valued(book(3), keyed=False)
    fold, (field, *_) = _the_fold_s(af)
    function = fold["Alias"][0]["AnonymousFunction"]
    gather = field["Alias"][0]["Gather"]
    if change == "the_fold_named_as_no_valuation":
        fold["Alias"][1] = "__state_graph_0123456789abcdef_01234567"
        changed = fold
    elif change == "the_fold_reading_a_calculation":
        struct = function["input"][0]["Function"]["input"]
        struct[0] = {"Alias": [struct[0], "x"]}
        changed = fold
    elif change == "the_fold_reading_two_structs":
        function["input"] = function["input"] * 2
        changed = fold
    elif change == "a_field_named_as_another_valuation":
        field["Alias"][1] = "__state_graph_0123456789abcdef_01234567_occ_0"
        changed = field
    elif change == "a_field_read_from_no_pack":
        read = gather["expr"]["Function"]["input"][0]["Function"]["function"]
        read["StructExpr"]["FieldByName"] = "__state_graph_count"
        changed = field
    elif change == "a_field_gathered_by_another_field":
        idx = gather["idx"]["Function"]["function"]
        idx["StructExpr"]["FieldByName"] = "__state_graph_pack_0"
        changed = field
    elif change == "a_field_gathered_to_one_value":
        gather["returns_scalar"] = True
        changed = field
    else:
        gather["expr"]["Function"]["input"][0] = {"Column": "inception"}
        changed = field

    assert not _across_rows._the_fold_s_own(changed)  # noqa: SLF001


# --- the height the fold says is the plan's -----------------------------------------


def unequal(n: int = 8) -> pl.DataFrame:
    """Return ``n`` policies in two cohorts of unequal size, the first the larger."""
    held = n - 3
    return book(n).with_columns(
        inception=pl.Series([0.1] * held + [0.2] * 3),
    )


ENGINES = ("streaming", "in-memory")


@pytest.mark.parametrize("engine", ENGINES)
def test_the_line_counts_every_row_whichever_cohort_comes_first(
    said: list[str], engine: EngineType
) -> None:
    valued(unequal(), keyed=False).collect(engine=engine)

    (line,) = folded_lines(said)
    assert "valued 8 rows as 2 cohorts" in line, line


@pytest.mark.parametrize("engine", ENGINES)
def test_a_filter_before_the_fold_is_counted(
    said: list[str], engine: EngineType
) -> None:
    af = ActuarialFrame(unequal())
    valued_on(af.filter(af.policy_id <= 6), keyed=False).collect(engine=engine)

    (line,) = folded_lines(said)
    assert "valued 6 rows as 2 cohorts" in line, line


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("kept", ["policy_id", "inception"])
def test_a_filter_after_the_fold_does_not_reach_beneath_the_height(
    said: list[str], engine: EngineType, kept: str
) -> None:
    """A filter on a key could reach the cohorts; the fold valued the whole plan."""
    af = valued(unequal(), keyed=False)
    out = af.filter(af.policy_id <= 2 if kept == "policy_id" else af.inception > 0.15)
    out.collect(engine=engine)

    (line,) = folded_lines(said)
    assert "valued 8 rows as" in line, line


@pytest.mark.parametrize("engine", ENGINES)
def test_a_line_no_one_keeps_leaves_the_height_as_it_was(
    said: list[str], engine: EngineType
) -> None:
    valued(unequal(), keyed=False).select("policy_id").collect(engine=engine)

    assert all("valued 8 rows as 2 cohorts" in line for line in folded_lines(said))


@pytest.mark.parametrize("engine", ENGINES)
def test_a_row_held_twice_is_counted_twice(said: list[str], engine: EngineType) -> None:
    valued(pl.concat([book(4), book(4)]), keyed=False).collect(engine=engine)

    (line,) = folded_lines(said)
    assert "valued 8 rows as 1 cohort" in line, line


@pytest.mark.parametrize("engine", ENGINES)
def test_a_book_of_no_rows_says_nothing(said: list[str], engine: EngineType) -> None:
    out = valued(book(3).clear(), keyed=False).collect(engine=engine)

    assert out.height == 0
    assert folded_lines(said) == []


def test_a_row_of_a_scenario_axis_is_said_as_a_row(said: list[str]) -> None:
    """Four policies in three scenarios are twelve rows, not twelve policies."""
    af = with_scenarios(ActuarialFrame(book(4)), [1, 2, 3])
    valued_on(af, keyed=False).collect()

    (line,) = folded_lines(said)
    assert line.startswith("StateGraph 'ip': valued 12 rows as 1 cohort"), line


# --- a seed is a claim's own state, so no banding is advised --------------------------


def test_a_seed_that_keeps_the_cohorts_apart_is_not_advised_to_be_rounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(state_graph_fold, "_COHORT_WARNING_CELLS", 1)
    tables = ip_tables("cohorts")
    n = 6
    claims = pl.DataFrame(
        {
            "policy_id": list(range(1, n + 1)),
            "issue_age": [50] * n,
            "term_months": [180] * n,
            "monthly_benefit": [1.0] * n,
            "months_on_claim": [3, 4, 5, 6, 7, 8],
            "age_at_claim": [49] * n,
        }
    )
    af = projected(claims)
    g = declare(af, tables)
    af.claims = g.occupancy(
        af,
        state="disabled",
        given="disabled",
        time_in=af.months_on_claim,
        entry={"age_at_claim": af.age_at_claim},
    )
    with pytest.warns(PerformanceWarning) as caught:
        af.collect()

    (message,) = per_policy_warnings(caught.list)
    assert "Of these, time_in=af.months_on_claim takes the most values (6)." in message
    assert (
        "time_in=af.months_on_claim is each claim's own state at valuation: claims "
        "that differ on it fold apart, and rounding it would value a different claim."
    ) in message
    for banding in ("band or round", "rating factor", "levels"):
        assert banding not in message, message


def test_a_scenario_that_keeps_the_cohorts_apart_is_not_advised_to_be_rounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(state_graph_fold, "_COHORT_WARNING_CELLS", 1)
    scenarios = list(range(1, 21))
    rates = Table(
        name="cohorts_by_scenario",
        source=pl.DataFrame(
            {"s": scenarios, "rate": [0.01 * scenario for scenario in scenarios]}
        ),
        dimensions={"s": "s"},
        value="rate",
    )
    af = with_scenarios(ActuarialFrame(book(2)), scenarios).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", rates.lookup(s=af.scenario_id))
    g.probability("active", "dead", 0.01)
    g.probability("disabled", "dead", 0.25)
    af.on_claim = g.occupancy(af, state="disabled")
    with pytest.warns(PerformanceWarning) as caught:
        af.collect()

    (message,) = per_policy_warnings(caught.list)
    assert "Of these, af.scenario_id takes the most values (20)." in message
    assert (
        "af.scenario_id differs by scenario, not by policy: rounding it would value "
        "another scenario"
    ) in message
    for banding in ("band or round", "rating factor", "truly differs by policy"):
        assert banding not in message, message


# --- a term only a payment's pattern reads is the contract's, so no banding ----------


def a_benefit_period_to_expiry(
    af: ActuarialFrame, *, death: float | ExpressionProxy = 0.01
) -> StateGraph:
    """Declare a disability benefit paid for each policy's benefit period.

    The pattern alone reads the benefit period, unless ``death`` does too. "To
    expiry" is written as each policy's own term, as a rated book writes it,
    so the column takes a value per term.
    """
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    g.probability("active", "disabled", 0.1)
    g.probability("active", "dead", death)
    g.probability("disabled", "dead", 0.05 + 0.01 * on_claim)
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
        pattern=when(on_claim < af.benefit_period).then(1.0).otherwise(0.0),
    )
    return g


def test_a_term_only_a_pattern_reads_is_not_advised_to_be_rounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(state_graph_fold, "_COHORT_WARNING_CELLS", 1)
    n = 8
    rated = pl.DataFrame(
        {
            "policy_id": list(range(1, n + 1)),
            "benefit": [100.0] * n,
            "benefit_period": [1, 2, 3, 4, 5, 6, 7, 8],
        }
    )
    af = ActuarialFrame(rated).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=12, frequency="monthly"
    )
    af.benefit_cf = a_benefit_period_to_expiry(af).cashflow(af, "benefit")
    with pytest.warns(PerformanceWarning) as caught:
        af.collect()

    (message,) = per_policy_warnings(caught.list)
    assert "Of these, af.benefit_period takes the most values (8)." in message
    assert (
        "af.benefit_period is read only by the pattern of 'benefit', so it is a "
        "term of the contract, not a rating factor of the basis: banding or "
        "rounding it would value a different benefit. Policies whose terms of the "
        "contract differ fold apart, and that is the cost of the terms the book "
        "holds."
    ) in message, message
    for banding in ("band or round", "levels", "truly differs by policy"):
        assert banding not in message, message


def test_a_column_a_rate_reads_beside_a_pattern_keeps_the_rating_advice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(state_graph_fold, "_COHORT_WARNING_CELLS", 1)
    n = 8
    rated = pl.DataFrame(
        {
            "policy_id": list(range(1, n + 1)),
            "benefit": [100.0] * n,
            "benefit_period": [1, 2, 3, 4, 5, 6, 7, 8],
        }
    )
    af = ActuarialFrame(rated).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=12, frequency="monthly"
    )
    g = a_benefit_period_to_expiry(af, death=0.001 * af.benefit_period)
    af.benefit_cf = g.cashflow(af, "benefit")
    with pytest.warns(PerformanceWarning) as caught:
        af.collect()

    (message,) = per_policy_warnings(caught.list)
    assert "band or round the column it reads" in message, message
    assert "term of the contract" not in message, message


def test_one_cohort_is_never_said_to_share_little(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One row is one cohort and past N/4; nothing was folded apart from anything."""
    monkeypatch.setattr(state_graph_fold, "_COHORT_WARNING_CELLS", 1)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        valued(book(1), keyed=True).collect()

    assert per_policy_warnings(caught) == []


# --- a key's sign reaches the fold --------------------------------------------------


def zeros(order: list[float], *, per_period: bool) -> ActuarialFrame:
    """Value lives on a rate of 0.1 where ``1/x`` is +inf and 0.2 where it is -inf."""
    n = len(order)
    af = ActuarialFrame(
        pl.DataFrame({"policy_id": list(range(1, n + 1)), "x": order})
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=2, frequency="monthly"
    )
    if per_period:
        # On a list column a product keeps a zero's sign, as ``af.x + 0.0``
        # does; ``0.0 + af.x`` clears it.
        af.x = af.x * (af.month * 0 + 1)
    g = StateGraph("sz", states=["a", "b"])
    g.probability("a", "b", when(1.0 / af.x > 0.0).then(0.1).otherwise(0.2))
    af.b = g.occupancy(af, state="b")
    return af


def reached_b(af: ActuarialFrame, engine: EngineType) -> list[float]:
    """Return each policy's lives in ``b`` after one period: its rate, by hand."""
    out = af.collect(engine=engine).sort("policy_id")
    return [lives[1] for lives in out["b"].to_list()]


@pytest.mark.parametrize("per_period", [False, True], ids=["one_value", "per_period"])
@pytest.mark.parametrize("engine", ENGINES)
def test_a_policy_with_a_negative_zero_key_folds_on_its_own_rate(
    engine: EngineType, *, per_period: bool
) -> None:
    """1/-0.0 is -inf, so its rate is 0.2; a key rewritten as +0.0 would read 0.1."""
    assert reached_b(zeros([-0.0], per_period=per_period), engine) == [0.2]


@pytest.mark.parametrize("per_period", [False, True], ids=["one_value", "per_period"])
@pytest.mark.parametrize("order", [[-0.0, 0.0], [0.0, -0.0]], ids=["minus", "plus"])
def test_both_engines_fold_a_book_of_both_zeros_alike(
    order: list[float], *, per_period: bool
) -> None:
    streaming = reached_b(zeros(order, per_period=per_period), "streaming")
    in_memory = reached_b(zeros(order, per_period=per_period), "in-memory")
    assert streaming == in_memory


@pytest.mark.parametrize("engine", ENGINES)
def test_a_book_of_both_zeros_folds_each_on_its_own_rate(engine: EngineType) -> None:
    assert reached_b(zeros([-0.0, 0.0], per_period=False), engine) == [0.2, 0.1]


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize(
    "order", [[0.0, -0.0], [-0.0, 0.0]], ids=["plus_first", "minus_first"]
)
@pytest.mark.parametrize("shape", ["one_value", "per_period"])
def test_a_rate_that_tells_a_zero_s_sign_apart_folds_the_two_apart(
    order: list[float], shape: str, engine: EngineType
) -> None:
    """1/x reads +0.0 as +inf and -0.0 as -inf, so the two policies take two rates.

    Grouped on the values alone they shared one cohort, and both took the
    first row's lives, whichever row came first.
    """
    af = zeros(order, per_period=shape == "per_period")
    af.own = when(1.0 / af.x > 0.0).then(0.1).otherwise(0.2)
    out = af.collect(engine=engine).sort("policy_id")

    want = [0.1 if math.copysign(1.0, x) > 0 else 0.2 for x in order]
    assert [lives[1] for lives in out["b"].to_list()] == want
    if shape == "one_value":
        assert out["own"].to_list() == want


def test_the_signs_never_reach_the_frame() -> None:
    out = zeros([-0.0, 0.0], per_period=True).collect()

    assert [
        c for c in out.columns if c.startswith(state_graph_fold.STATE_GRAPH_PREFIX)
    ] == []


@pytest.mark.parametrize("batch_size", [1, 2, 4])
def test_a_batch_runner_keeps_both_zeros_apart(batch_size: int) -> None:
    """Over two periods a life reaches b by 0.2 + 0.36, or by 0.1 + 0.19."""

    def model(af: ActuarialFrame) -> ActuarialFrame:
        af = af.projection.set(
            start_date=datetime.date(2025, 1, 31), n_periods=2, frequency="monthly"
        )
        af.y = af.x * (af.month * 0 + 1)
        g = StateGraph("sz", states=["a", "b"])
        g.probability("a", "b", when(1.0 / af.y > 0.0).then(0.1).otherwise(0.2))
        af.b = g.occupancy(af, state="b")
        af.total = af.b.list.sum()
        return af

    book_of_zeros = pl.DataFrame(
        {"policy_id": [1, 2, 3, 4], "x": [-0.0, 0.0, 0.0, -0.0]}
    )
    result = run_aggregated(
        model, book_of_zeros, [Sum("total").alias("total")], batch_size=batch_size
    )

    assert result.aggregations["total"] == pytest.approx(2 * (0.56 + 0.29), abs=1e-12)


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize(
    "order", [[0.0, -0.0], [-0.0, 0.0]], ids=["plus_first", "minus_first"]
)
def test_a_zero_nested_in_lists_keeps_its_sign(
    order: list[float], engine: EngineType
) -> None:
    """A rate reaches into the list of lists, so the key's sign is as deep as it."""
    af = ActuarialFrame(
        pl.DataFrame(
            {"policy_id": [1, 2], "n": [[[zero]] for zero in order]},
            schema_overrides={"n": pl.List(pl.List(pl.Float64))},
        )
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=2, frequency="monthly"
    )
    g = StateGraph("sz", states=["a", "b"])
    x = af.n.list.get(0).list.get(0)
    g.probability("a", "b", when(1.0 / x > 0.0).then(0.1).otherwise(0.2))
    af.b = g.occupancy(af, state="b")

    want = [0.1 if math.copysign(1.0, zero) > 0 else 0.2 for zero in order]
    assert reached_b(af, engine) == want


@pytest.mark.parametrize("engine", ENGINES)
def test_a_list_holding_zeros_of_both_signs_folds_each_period_on_its_own_rate(
    engine: EngineType,
) -> None:
    """Rates 0.2 then 0.1, or 0.1 then 0.2: the same zeros, in another order."""
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1, 2],
                "z": [[-0.0, 0.0, 0.0], [0.0, -0.0, 0.0]],
            }
        )
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=2, frequency="monthly"
    )
    g = StateGraph("sz", states=["a", "b"])
    g.probability("a", "b", when(1.0 / af.z > 0.0).then(0.1).otherwise(0.2))
    af.b = g.occupancy(af, state="b")

    out = af.collect(engine=engine).sort("policy_id")
    first, second = out["b"].to_list()
    assert first == pytest.approx([0.0, 0.2, 0.28], abs=1e-12)
    assert second == pytest.approx([0.0, 0.1, 0.28], abs=1e-12)


# --- zeros that differ only in sign keep the cohorts apart ---------------------------


def deferred(*, one_zero: bool) -> ActuarialFrame:
    """Value six policies on a rate reading a zero whose sign turns at deferral."""
    n = 6
    af = ActuarialFrame(
        pl.DataFrame({"policy_id": list(range(1, n + 1)), "deferral": list(range(n))})
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=12, frequency="monthly"
    )
    af.y = (af.month - af.deferral) * 0.0
    if one_zero:
        af.y = when(af.y == 0.0).then(0.0).otherwise(af.y)
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.01 + af.y)
    g.probability("active", "dead", 0.01)
    g.probability("disabled", "dead", 0.25)
    af.on_claim = g.occupancy(af, state="disabled")
    return af


def test_cohorts_kept_apart_by_a_zero_s_sign_are_said_to_be(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(state_graph_fold, "_COHORT_WARNING_CELLS", 1)
    with pytest.warns(PerformanceWarning) as caught:
        deferred(one_zero=False).collect()

    (message,) = per_policy_warnings(caught.list)
    assert (
        "On their values alone they are 1 cohort: the sign of a zero in af.y keeps "
        "the rest apart, which a rate can read, 1/x being +inf at 0.0 and -inf at "
        "-0.0. Policies that agree on every one of these columns, down to the sign "
        "of a zero, fold once between them. If this basis never reads the sign, "
        "write each such column with one zero: "
        "when(x == 0.0).then(0.0).otherwise(x)."
    ) in message
    for false_cause in ("takes the most values", "terms differ", "band or round"):
        assert false_cause not in message, message


def test_a_column_of_mixed_signs_and_no_zero_is_not_said_to_hold_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rows of one value and two signs make a signed key: a sign alone does not."""
    monkeypatch.setattr(state_graph_fold, "_COHORT_WARNING_CELLS", 1)
    n = 12
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": list(range(1, n + 1)),
                "deferral": list(range(n)),
                "s": [0.001 if i % 2 else -0.001 for i in range(n)],
            }
        )
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=12, frequency="monthly"
    )
    af.y = (af.month - af.deferral) * 0.0
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.01 + af.y + af.s)
    g.probability("active", "dead", 0.01)
    g.probability("disabled", "dead", 0.25)
    af.on_claim = g.occupancy(af, state="disabled")

    with pytest.warns(PerformanceWarning) as caught:
        af.collect()

    (message,) = per_policy_warnings(caught.list)
    assert "the sign of a zero in af.y keeps the rest apart" in message, message


def test_writing_the_column_with_one_zero_takes_the_cohorts_back_down(
    said: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(state_graph_fold, "_COHORT_WARNING_CELLS", 1)
    with pytest.warns(PerformanceWarning):
        before = deferred(one_zero=False).collect()
    (split,) = folded_lines(said)
    assert "valued 6 rows as 6 cohorts" in split, split

    said.clear()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        after = deferred(one_zero=True).collect()
    (joined,) = folded_lines(said)

    assert "valued 6 rows as 1 cohort" in joined, joined
    assert per_policy_warnings(caught) == []
    assert before.sort("policy_id")["on_claim"].to_list() == (
        after.sort("policy_id")["on_claim"].to_list()
    )


def test_a_column_that_differs_on_its_values_keeps_its_own_sentence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Signs beside values that keep the cohorts apart anyway change no advice."""
    monkeypatch.setattr(state_graph_fold, "_COHORT_WARNING_CELLS", 1)
    with pytest.warns(PerformanceWarning) as caught:
        valued(book(8), keyed=True).collect()

    (message,) = per_policy_warnings(caught.list)
    assert "the sign of a zero" not in message
    assert "Of these, af.key takes the most values (8)." in message


# --- a pool no life reaches lays the full grid ------------------------------------


def test_a_pool_past_every_policy_s_horizon_lays_the_grid_it_never_pools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pooled at 480, no life on a 456-month book reaches the rung.

    The fold lays the full months-on-claim grid, T(T+1)/2 cells, where it laid
    T(K+1), and gives what it gave.
    """
    laid: list[tuple[int, int | None]] = []
    grid_cells = state_graph_fold.grid_cells

    def recording(horizon: int, ultimate_after: int | None, first: int | None) -> Any:  # noqa: ANN401
        laid.append((horizon, ultimate_after))
        return grid_cells(horizon, ultimate_after, first)

    monkeypatch.setattr(state_graph_fold, "grid_cells", recording)
    tables = ip_tables("cohorts")
    af = projected(gates_book())
    af.on_claim = declare(af, tables, ultimate_after=480).occupancy(
        af, state="disabled"
    )
    af.collect()

    assert laid
    assert {ultimate_after for _, ultimate_after in laid} == {None}


def on_claim(af: ActuarialFrame, *, ultimate_after: int | None) -> StateGraph:
    """Declare income protection a claim's every input reads the clock of.

    A premium and a benefit are paid while on claim, each on a pattern of the
    months on claim that no tree proves the same past a rung, so a pool sends
    each its cells past the rung, and a lump sum on the move to dead reads the
    period. The tests below hold it to numbers worked cell by cell.
    """
    g = StateGraph("hand", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=ultimate_after)
    d = g.time_in("disabled")
    g.probability("active", "disabled", 0.1)
    g.probability("active", "dead", 0.02)
    g.probability("disabled", "dead", 0.1 + 0.05 * d)
    g.probability("disabled", "active", 0.2)
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=1.0 + 0.5 * d,
    )
    g.collects(
        af.premium,
        while_in="disabled",
        timing="beginning_of_period",
        name="premium",
        pattern=1.0 / (1.0 + d),
    )
    g.pays(af.lump, on=("disabled", "dead"), name="death", pattern=1.0 + 0.1 * af.t)
    return g


def three_years(seeds: list[int]) -> ActuarialFrame:
    """Return one policy per seed over three annual periods: v = 0.8 at 25%."""
    n = len(seeds)
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": list(range(1, n + 1)),
                "benefit": [100.0] * n,
                "premium": [10.0] * n,
                "lump": [1000.0] * n,
                "seed": seeds,
            }
        )
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="annual"
    )
    af.t = af.month // 12
    return af


def every_line(
    af: ActuarialFrame,
    g: StateGraph,
    *,
    engine: EngineType = "streaming",
    **given: object,
) -> dict[str, list[Any]]:
    """Read every state's lives and each stream's cash, reserve and value at start."""
    for state in g.states:
        af[f"lives_{state}"] = g.occupancy(af, state=state, **given)
    for stream in ("benefit", "premium", "death"):
        af[f"cash_{stream}"] = g.cashflow(af, stream, **given)
        af[f"held_{stream}"] = g.held_reserve(
            af, state="disabled", discount=0.25, payments=[stream], **given
        )
        af[f"start_{stream}"] = g.reserve(af, discount=0.25, payments=[stream], **given)
    out = af.collect(engine=engine).sort("policy_id")
    return {column: out[column].to_list() for column in out.columns}


def folded_on_the_grid(monkeypatch: pytest.MonkeyPatch) -> list[frozenset[int]]:
    """Record the states each horizon folds on the full grid, as it finds them."""
    found: list[frozenset[int]] = []
    never_pooled = state_graph_fold._Fold._never_pooled  # noqa: SLF001

    def recording(fold: Any, group: pl.DataFrame, horizon: int) -> frozenset[int]:  # noqa: ANN401
        found.append(never_pooled(fold, group, horizon))
        return found[-1]

    monkeypatch.setattr(state_graph_fold._Fold, "_never_pooled", recording)  # noqa: SLF001
    return found


def worked(line: list[float], by_hand: list[float]) -> None:
    assert line == pytest.approx(by_hand, abs=1e-10), line


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("ultimate_after", [2, 3, 40])
def test_a_pool_no_life_reaches_pays_every_stream_the_hand_answer(
    ultimate_after: int, engine: EngineType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Three periods reach a count of 2 at most, so a rung at 2 never binds.

    Period by period, from one life active, stopping on claim with
    ``1 - (0.1 + 0.05 d) - 0.2``:

    * on claim at t=1: 0.1 at d=0;
    * at t=2: 0.88 x 0.1 = 0.088 at d=0, and 0.1 x 0.7 = 0.07 at d=1;
    * at t=3: 0.7944 x 0.1 = 0.07944 at d=0, 0.0616 at d=1, 0.0455 at d=2.

    The benefit's cash is ``lives x 100 x (1 + d/2)``: 10 at t=1, and
    8.8 + 10.5 = 19.3 at t=2. The premium's is ``lives x 10 / (1 + d)``:
    1, and 0.88 + 0.35 = 1.23. The lump's is ``lives x (0.1 + 0.05 d) x 1000
    x (1 + t/10)``: 11, and (8.8 + 10.5) x 1.2 = 23.16. Each reserve folds the
    same cells back at v = 0.8.
    """
    fold_on = folded_on_the_grid(monkeypatch)
    af = three_years([0])
    line = every_line(
        af, on_claim(af, ultimate_after=ultimate_after), engine=engine, given="active"
    )

    assert {1} in [set(states) for states in fold_on]
    worked(line["lives_active"][0], [1.0, 0.88, 0.7944, 0.730672])
    worked(line["lives_disabled"][0], [0.0, 0.1, 0.158, 0.18654])
    worked(line["lives_dead"][0], [0.0, 0.02, 0.0476, 0.082788])
    worked(line["cash_benefit"][0], [0.0, 10.0, 19.3, 0.0])
    worked(line["cash_premium"][0], [0.0, -1.0, -1.23, 0.0])
    worked(line["cash_death"][0], [0.0, 11.0, 23.16, 0.0])
    worked(line["held_benefit"][0], [0.0, 14.72, 15.44, 0.0])
    worked(line["held_premium"][0], [0.0, -1.28, -1.23, 0.0])
    worked(line["held_death"][0], [0.0, 16.864, 18.528, 0.0])
    assert line["start_benefit"][0] == pytest.approx(16.2816, abs=1e-10)
    assert line["start_premium"][0] == pytest.approx(-1.5872, abs=1e-10)
    assert line["start_death"][0] == pytest.approx(18.89792, abs=1e-10)


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("ultimate_after", [3, 9])
def test_a_claim_open_at_valuation_short_of_the_rung_pays_the_hand_answer(
    ultimate_after: int, engine: EngineType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A claim one period in reaches a count of 1 + 2 = 3: a rung at 3 never binds.

    On the lane: 1 at d=1, 0.65 at d=2, 0.65 x 0.6 = 0.39 at d=3. A life that
    recovers can claim again: 0.2 x 0.1 = 0.02 on the grid at t=2, d=0, so
    0.41 on claim there. The benefit's cash is 1 x 150, 0.65 x 200, and
    0.39 x 250 + 0.02 x 100 = 99.5.
    """
    fold_on = folded_on_the_grid(monkeypatch)
    af = three_years([1])
    line = every_line(
        af,
        on_claim(af, ultimate_after=ultimate_after),
        engine=engine,
        given="disabled",
        time_in=af.seed,
    )

    assert {1} in [set(states) for states in fold_on]
    worked(line["lives_active"][0], [0.0, 0.2, 0.306, 0.35128])
    worked(line["lives_disabled"][0], [1.0, 0.65, 0.41, 0.2591])
    worked(line["lives_dead"][0], [0.0, 0.15, 0.284, 0.38962])
    worked(line["cash_benefit"][0], [150.0, 130.0, 99.5, 0.0])
    worked(line["cash_premium"][0], [-5.0, -13.0 / 6.0, -1.175, 0.0])
    worked(line["cash_death"][0], [150.0, 143.0, 119.4, 0.0])
    worked(line["held_benefit"][0], [254.144, 166.4, 79.6, 0.0])
    worked(line["held_premium"][0], [-112.28 / 15.0, -2.21 / 0.75, -1.175, 0.0])
    worked(line["held_death"][0], [272.6528, 189.28, 95.52, 0.0])
    assert line["start_benefit"][0] == pytest.approx(254.144, abs=1e-10)
    assert line["start_death"][0] == pytest.approx(272.6528, abs=1e-10)


@pytest.mark.parametrize("seeds", [[1], [0, 1]], ids=["one", "the_largest_of_two"])
def test_a_claim_that_passes_the_rung_keeps_every_cohort_on_the_pool(
    seeds: list[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A seed of 1 reaches a count of 3 past a rung at 2, and the pool is held to it.

    The largest seed of the policies on a horizon decides, so the policy that
    starts at 0 stays pooled beside it, and the check past the rung still runs.
    """
    fold_on = folded_on_the_grid(monkeypatch)
    af = three_years(seeds)
    g = on_claim(af, ultimate_after=2)
    af.lives = g.occupancy(af, state="disabled", given="disabled", time_in=af.seed)

    with pytest.raises(pl.exceptions.ComputeError, match="pools every life 2 or more"):
        af.collect()
    assert set(fold_on) == {frozenset()}


def a_book_of_terms() -> pl.DataFrame:
    """Return policies from no period to ten, on claim for a few at valuation."""
    terms = [0, 1, 2, 3, 6, 7, 10, 10]
    n = len(terms)
    return pl.DataFrame(
        {
            "policy_id": list(range(1, n + 1)),
            "term_months": terms,
            "age0": [30 + 5 * (i % 3) for i in range(n)],
            "months_in": [i % 3 for i in range(n)],
            "pool_at": [6] * n,
            "benefit": [100.0 + 7.0 * i for i in range(n)],
            "premium": [3.0] * n,
            "lump": [1000.0] * n,
        }
    )


def a_product_of_every_input(af: ActuarialFrame, *, ultimate_after: int) -> StateGraph:
    """Declare a clocked product reading a rate, a pattern and a value at entry.

    The months on claim settle at ``af.pool_at``, which no tree can read ahead,
    so a pool at 6 is sent the cells past its rung, and holds; the value at
    entry is read only short of the rung.
    """
    g = StateGraph("every", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=ultimate_after)
    d = g.time_in("disabled")
    settled = when(d < af.pool_at).then(d).otherwise(af.pool_at)
    short = when(d < af.pool_at).then(1.0).otherwise(0.0)
    at_claim = g.at_entry("disabled", af.age, name="age_at_claim")
    g.intensity("active", "disabled", 0.05 + 0.001 * af.age)
    g.intensity("active", "dead", 0.01)
    g.probability(
        "disabled", "dead", 0.03 + 0.007 * settled + 0.0001 * short * at_claim
    )
    g.probability("disabled", "active", 0.11)
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=1.0 + 0.13 * settled,
    )
    g.collects(
        af.premium,
        while_in="disabled",
        timing="beginning_of_period",
        name="premium",
        pattern=1.0 / (1.0 + settled),
    )
    g.collects(af.premium, while_in="active", timing="beginning_of_period", name="paid")
    g.pays(af.lump, on=("disabled", "dead"), name="death", pattern=1.0 + 0.1 * af.month)
    return g


def every_bit(engine: EngineType, **valuation: object) -> dict[str, list[str]]:
    """Value the book of terms, every line as the hex of each of its doubles."""
    af = ActuarialFrame(a_book_of_terms()).projection.set(
        valuation_date=datetime.date(2025, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.age = af.age0 + af.month // 12
    seeded = (
        {
            "given": "disabled",
            "time_in": af.months_in,
            "entry": {"age_at_claim": af.age0},
        }
        if valuation.pop("seeded")
        else {"given": "active"}
    )
    g = a_product_of_every_input(af, **valuation)
    lines = {
        f"lives_{state}": g.occupancy(af, state=state, **seeded) for state in g.states
    }
    for stream in ("benefit", "premium", "paid", "death"):
        lines[f"cash_{stream}"] = g.cashflow(af, stream, **seeded)
        lines[f"held_{stream}"] = g.held_reserve(
            af, state="disabled", discount=0.04, payments=[stream], **seeded
        )
        lines[f"start_{stream}"] = g.reserve(
            af, discount=0.04, payments=[stream], **seeded
        )
    for name, line in lines.items():
        af[name] = line
    out = af.collect(engine=engine).sort("policy_id")
    return {
        name: [
            float(v).hex()
            if not isinstance(v, list)
            else str([float(x).hex() for x in v])
            for v in out[name].to_list()
        ]
        for name in lines
    }


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("seeded", [False, True], ids=["active", "on_claim"])
@pytest.mark.parametrize("ultimate_after", [6, 7, 8, 9, 11, 40])
def test_the_full_grid_gives_the_pool_s_bits(
    ultimate_after: int,
    seeded: bool,  # noqa: FBT001 -- a parametrised case
    engine: EngineType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every line, every double, on a book of terms each side of the rung."""
    with monkeypatch.context() as held_on_the_pool:
        held_on_the_pool.setattr(
            state_graph_fold._Fold,  # noqa: SLF001
            "_never_pooled",
            lambda *_: frozenset(),
        )
        pooled = every_bit(engine, ultimate_after=ultimate_after, seeded=seeded)
    fold_on = folded_on_the_grid(monkeypatch)
    on_the_grid = every_bit(engine, ultimate_after=ultimate_after, seeded=seeded)

    assert any(fold_on)
    assert on_the_grid == pooled


def test_each_horizon_decides_for_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pooled at 6, terms to 7 lay the full grid, and ten periods lay the pool."""
    laid: list[tuple[int, int | None]] = []
    grid_cells = state_graph_fold.grid_cells

    def recording(horizon: int, ultimate_after: int | None, first: int | None) -> Any:  # noqa: ANN401
        laid.append((horizon, ultimate_after))
        return grid_cells(horizon, ultimate_after, first)

    monkeypatch.setattr(state_graph_fold, "grid_cells", recording)
    every_bit("streaming", ultimate_after=6, seeded=False)

    assert dict(laid) == {
        0: None,
        1: None,
        2: None,
        3: None,
        6: None,
        7: None,
        10: 6,
    }


def pooled_alike(af: ActuarialFrame) -> StateGraph:
    """Declare two states pooled at 2 and first reached together, in period 2."""
    g = StateGraph("alike", states=["start", "mid", "last", "dead"])
    g.clock("start", ultimate_after=2)
    g.clock("last", ultimate_after=2)
    g.probability("start", "mid", 0.3)
    g.probability("mid", "start", 0.2)
    g.probability("mid", "last", 0.1)
    g.probability("last", "dead", 0.4)
    g.pays(af.benefit, while_in="start", timing="end_of_period", name="first")
    g.pays(af.benefit, while_in="last", timing="end_of_period", name="second")
    return g


def alike_lines(af: ActuarialFrame) -> dict[str, list[Any]]:
    g = pooled_alike(af)
    start = {"given": "start", "time_in": af.seed}
    af.lives_start = g.occupancy(af, state="start", **start)
    af.lives_last = g.occupancy(af, state="last", **start)
    af.value_first = g.reserve(af, discount=0.25, payments=["first"], **start)
    af.value_second = g.reserve(af, discount=0.25, payments=["second"], **start)
    out = af.collect()
    return {column: out[column].to_list() for column in out.columns}


def test_two_states_laid_alike_part_where_a_life_reaches_one_rung(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A claim seeded at 1 passes the rung of its own state and no other.

    The two ask for the same cells while both are pooled, and for different
    ones here, so they cannot share one laying out.
    """
    with monkeypatch.context() as held_on_the_pool:
        held_on_the_pool.setattr(
            state_graph_fold._Fold,  # noqa: SLF001
            "_never_pooled",
            lambda *_: frozenset(),
        )
        pooled = alike_lines(three_years([1]))

    laid: list[tuple[int, int | None]] = []
    grid_cells = state_graph_fold.grid_cells

    def recording(horizon: int, ultimate_after: int | None, first: int | None) -> Any:  # noqa: ANN401
        laid.append((horizon, ultimate_after))
        return grid_cells(horizon, ultimate_after, first)

    monkeypatch.setattr(state_graph_fold, "grid_cells", recording)
    assert alike_lines(three_years([1])) == pooled
    assert set(laid) == {(3, 2), (3, None)}


def test_a_refusal_on_the_full_grid_is_said_as_it_was_on_the_pool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A rate out of range is refused by its move, at its cell, either way."""

    def refused() -> str:
        af = three_years([0])
        g = StateGraph("over", states=["active", "disabled", "dead"])
        g.clock("disabled", ultimate_after=40)
        g.probability("active", "disabled", 0.5)
        g.probability("disabled", "dead", 0.1 + 2.0 * g.time_in("disabled"))
        af.lives = g.occupancy(af, state="disabled")
        with pytest.raises(pl.exceptions.ComputeError) as caught:
            af.collect()
        return str(caught.value)

    with monkeypatch.context() as held_on_the_pool:
        held_on_the_pool.setattr(
            state_graph_fold._Fold,  # noqa: SLF001
            "_never_pooled",
            lambda *_: frozenset(),
        )
        pooled = refused()
    fold_on = folded_on_the_grid(monkeypatch)
    said_on_the_grid = refused()

    assert any(fold_on)
    assert said_on_the_grid == pooled
    assert "'disabled' -> 'dead'" in said_on_the_grid
    assert "d=1" in said_on_the_grid


# --- a state's total force is evaluated once, not once per exit --------------------


@functools.cache
def _force_table() -> Table:
    """Register once a force by attained age and months in the state."""
    ages = list(range(18, 120))
    return Table(
        name="cohorts_force",
        source=pl.DataFrame(
            {
                "age": [a for a in ages for _ in range(241)],
                "d": [d for _ in ages for d in range(241)],
                "mu": [
                    0.01 + 0.0001 * a + 0.00001 * d for a in ages for d in range(241)
                ],
            }
        ),
        dimensions={"age": "age", "d": "d"},
        value="mu",
    )


def _forces(n_exits: int, *, kind: str) -> tuple[ActuarialFrame, StateGraph]:
    table = _force_table()
    af = ActuarialFrame(
        pl.DataFrame(
            {"policy_id": list(range(1, 41)), "age0": [30 + i % 20 for i in range(40)]}
        )
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=240, frequency="monthly"
    )
    af.age = af.age0 + af.month // 12
    g = StateGraph(
        f"exits_{kind}", states=["a", "s", *[f"x{i}" for i in range(n_exits)]]
    )
    g.clock("s")
    move = g.intensity if kind == "intensity" else g.probability
    move("a", "s", 0.05)
    scale = 0.1 if kind == "probability" else 1.0
    for i in range(n_exits):
        move("a", f"x{i}", 0.001)
        move(
            "s",
            f"x{i}",
            table.lookup(age=af.age, d=g.time_in("s")) * (1 + i / 10) * scale,
        )
    return af, g


def _fold_seconds(af: ActuarialFrame, g: StateGraph) -> float:
    seconds: list[float] = []
    run = state_graph_fold._Fold.run  # noqa: SLF001 -- the fold's own step, timed

    def timed(self: Any, cohorts: pl.DataFrame) -> pl.DataFrame:  # noqa: ANN401
        started = time.perf_counter()
        try:
            return run(self, cohorts)
        finally:
            seconds.append(time.perf_counter() - started)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(state_graph_fold._Fold, "run", timed)  # noqa: SLF001
        af.lives = g.occupancy(af, state="s")
        af.collect()
    return sum(seconds)


@pytest.mark.performance
def test_competing_forces_cost_about_what_competing_probabilities_cost() -> None:
    """Six exits: the total force once per cell, not three times inside every exit."""
    forces = min(_fold_seconds(*_forces(6, kind="intensity")) for _ in range(2))
    chances = min(_fold_seconds(*_forces(6, kind="probability")) for _ in range(2))

    assert forces <= 8 * chances + 0.2, (forces, chances)


_SECONDS = re.compile(r"in \d+\.\d\d s\.")


def _bits(value: object) -> object:
    if isinstance(value, list):
        return [_bits(one) for one in value]
    return value.hex() if isinstance(value, float) else value


def _force_book(n: int = 4, periods: int = 18, **columns: object) -> ActuarialFrame:
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": list(range(1, n + 1)),
                "age0": [30 + i % 2 for i in range(n)],
                "months_in": [i % 4 for i in range(n)],
                "benefit": [100.0 + i for i in range(n)],
                **columns,
            }
        )
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=periods, frequency="monthly"
    )
    af.age = af.age0 + af.month // 12
    return af


@functools.cache
def _short_tables() -> tuple[Table, Table, Table]:
    """Two forces that stop at 12 months in the state, and one by age to 31."""
    tables = tuple(
        Table(
            name=f"cohorts_short_{i}",
            source=pl.DataFrame(
                {
                    "age": [a for a in range(18, 120) for _ in range(13)],
                    "d": [d for _ in range(18, 120) for d in range(13)],
                    "mu": [
                        0.03 + 0.01 * i + 0.0001 * d
                        for _ in range(18, 120)
                        for d in range(13)
                    ],
                }
            ),
            dimensions={"age": "age", "d": "d"},
            value="mu",
        )
        for i in range(2)
    )
    by_age = Table(
        name="cohorts_to_31",
        source=pl.DataFrame({"age": list(range(18, 32)), "mu": [0.01] * 14}),
        dimensions={"age": "age"},
        value="mu",
    )
    return (*tables, by_age)


def _exits(af: ActuarialFrame, name: str, pool: int | None = None) -> StateGraph:
    """Three moves out of a clocked state, the benefit paid while in it."""
    g = StateGraph(name, states=["a", "s", "x0", "x1", "x2"])
    g.clock("s", ultimate_after=pool)
    g.intensity("a", "s", 0.05)
    g.pays(af.benefit, while_in="s", timing="beginning_of_period", name="benefit")
    return g


def _on_the_grid() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book()
    g = _exits(af, "grid")
    on = g.time_in("s")
    g.intensity("s", "x0", _force_table().lookup(age=af.age, d=on))
    g.intensity("s", "x1", 0.02)
    g.intensity("s", "x2", _force_table().lookup(age=af.age, d=on) * af.age0 / 40.0)
    return af, g, {}


def _on_the_seed_lane() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book()
    g = _exits(af, "lane")
    on = g.time_in("s")
    entered = g.at_entry("s", af.age, name="entered")
    g.intensity("s", "x0", _force_table().lookup(age=entered, d=on))
    g.intensity("s", "x1", _force_table().lookup(age=af.age, d=on) * 0.5)
    seeds = {"given": "s", "time_in": af.months_in, "entry": {"entered": af.age0}}
    return af, g, seeds


def _checked_past_the_rung() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book(pool_at=[6] * 4)
    g = _exits(af, "past", pool=6)
    on = g.time_in("s")
    capped = when(on < af.pool_at).then(on).otherwise(af.pool_at)
    g.intensity("s", "x0", _force_table().lookup(age=af.age, d=capped))
    g.intensity("s", "x1", _force_table().lookup(age=af.age, d=capped) * 2.0)
    g.intensity("s", "x2", 0.01)
    return af, g, {"given": "s", "time_in": af.months_in}


def _a_rung_no_life_reaches() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    """Hold a rung past every life: a check there would miss, and nothing reads it."""
    af = _force_book(periods=12, pool_at=[11] * 4)
    g = _exits(af, "rung", pool=11)
    on = g.time_in("s")
    capped = when(on < af.pool_at).then(on).otherwise(on)
    g.intensity("s", "x0", _short_tables()[0].lookup(age=af.age, d=capped))
    g.intensity("s", "x1", 0.01)
    return af, g, {}


def _forces_proved_beside_a_pattern_that_is_not() -> tuple[
    ActuarialFrame, StateGraph, dict[str, Any]
]:
    """Hold a pattern checked past the rung, and forces the rung need not read."""
    af = _force_book(pool_at=[12] * 4)
    g = StateGraph("proved", states=["a", "s", "x0", "x1"])
    g.clock("s", ultimate_after=12)
    on = g.time_in("s")
    g.intensity("a", "s", 0.05)
    g.intensity(
        "s",
        "x0",
        when(on < 12).then(_short_tables()[0].lookup(age=af.age, d=on)).otherwise(0.03),
    )
    g.intensity("s", "x1", 0.01)
    capped = when(on < af.pool_at).then(on).otherwise(af.pool_at)
    g.pays(
        af.benefit,
        while_in="s",
        timing="beginning_of_period",
        name="benefit",
        pattern=capped * 1.0,
    )
    return af, g, {}


def _a_state_first_reached_after_the_horizon() -> tuple[
    ActuarialFrame, StateGraph, dict[str, Any]
]:
    """Hold a rate that would miss out of a state no period reaches."""
    af = _force_book(periods=2)
    g = StateGraph("late", states=["a", "b", "c", "d", "e"])
    g.clock("d")
    g.intensity("a", "b", 0.1)
    g.intensity("b", "c", 0.1)
    g.intensity("c", "d", 0.1)
    g.intensity("d", "e", _short_tables()[0].lookup(age=af.age, d=g.time_in("d") + 99))
    return af, g, {}


def _over_periods() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book()
    g = StateGraph("periods", states=["a", "s", "x0", "x1"])
    g.intensity("a", "s", 0.05)
    g.intensity("s", "x0", af.age * 0.001)
    g.intensity("s", "x1", 0.02)
    return af, g, {}


def _a_sibling_read_across_periods() -> tuple[
    ActuarialFrame, StateGraph, dict[str, Any]
]:
    """Read one force across periods, so its sibling is read to the last boundary."""
    af = _force_book(1, 24)
    af.q = af.age * 0.0001
    g = StateGraph("across", states=["a", "s", "x0", "x1"])
    g.intensity("a", "s", 0.05)
    g.intensity("s", "x0", af.q.projection.previous_period(fill_value=0.01) + 0.1)
    g.intensity("s", "x1", _short_tables()[2].lookup(age=af.age))
    return af, g, {}


def _forces_in_floats() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book()
    af.mu = af.age * 0.000123
    af.single = af.mu.polars_native().cast(pl.List(pl.Float32))
    g = _exits(af, "floats")
    g.intensity("s", "x0", af.single)
    g.intensity("s", "x1", af.single * 1.1)
    return af, g, {}


def _whole_numbers() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book(mu=[2**62, 2**53 + 1, 3, 4])
    g = _exits(af, "whole")
    g.intensity("s", "x0", af.mu)
    g.intensity("s", "x1", af.mu)
    return af, g, {}


def _signed_zeros() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book(mu=[0.0, -0.0, 0.0, -0.0], nu=[0.0, 0.0, -0.0, -0.0])
    g = _exits(af, "signs")
    g.intensity("s", "x0", af.mu)
    g.intensity("s", "x1", af.nu * _force_table().lookup(age=af.age, d=g.time_in("s")))
    return af, g, {}


def _a_miss_in_a_sibling() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book()
    g = _exits(af, "sibling")
    g.intensity("s", "x0", 0.01)
    g.intensity("s", "x2", _short_tables()[0].lookup(age=af.age, d=g.time_in("s")))
    return af, g, {}


def _two_forces_miss_one_table() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book()
    g = _exits(af, "together")
    missing = _short_tables()[0].lookup(age=af.age, d=g.time_in("s"))
    g.intensity("s", "x0", missing)
    g.intensity("s", "x1", missing * 2.0)
    return af, g, {}


def _two_tables_miss() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book()
    g = _exits(af, "two")
    g.intensity("s", "x0", _short_tables()[1].lookup(age=af.age, d=g.time_in("s")))
    g.intensity("s", "x1", _short_tables()[0].lookup(age=af.age, d=g.time_in("s")))
    return af, g, {}


def _a_force_of_another_length() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book(mu=[[0.01] * 5] * 4)
    g = _exits(af, "length")
    g.intensity("s", "x0", af.mu)
    g.intensity("s", "x1", 0.01)
    return af, g, {}


def _a_missing_force() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book(mu=[0.01, None, 0.01, 0.01])
    g = _exits(af, "missing")
    g.intensity("s", "x0", af.mu)
    g.intensity("s", "x1", _force_table().lookup(age=af.age, d=g.time_in("s")))
    return af, g, {}


def _negative_forces_cancelling() -> tuple[ActuarialFrame, StateGraph, dict[str, Any]]:
    af = _force_book()
    g = _exits(af, "cancels")
    force = _force_table().lookup(age=af.age, d=g.time_in("s"))
    g.intensity("s", "x0", force)
    g.intensity("s", "x1", force * -1.0)
    return af, g, {}


def _a_seed_past_the_rung_on_a_force_that_varies() -> tuple[
    ActuarialFrame, StateGraph, dict[str, Any]
]:
    """Start lives past the rung on a force that moves there: the pool is refused."""
    af = _force_book(months_in=[9, 10, 11, 12])
    g = _exits(af, "varies", pool=6)
    g.intensity("s", "x0", _force_table().lookup(age=af.age, d=g.time_in("s")))
    g.intensity("s", "x1", 0.01)
    return af, g, {"given": "s", "time_in": af.months_in}


def _a_miss_only_the_lane_past_the_rung_reads() -> tuple[
    ActuarialFrame, StateGraph, dict[str, Any]
]:
    """Read to 13 months past the rung, and only 6 once the rung caps the count."""
    af = _force_book(periods=6, months_in=[2, 8, 8, 8], pool_at=[6] * 4)
    g = _exits(af, "past_lane", pool=6)
    on = g.time_in("s")
    capped = when(on < af.pool_at).then(on).otherwise(on)
    g.intensity("s", "x0", _short_tables()[0].lookup(age=af.age, d=capped))
    g.intensity("s", "x1", 0.01)
    return af, g, {"given": "s", "time_in": af.months_in}


def _a_proved_pool_whose_table_stops_at_the_rung() -> tuple[
    ActuarialFrame, StateGraph, dict[str, Any]
]:
    """Seed past the rung: the lane reads the count capped, and no further."""
    af = _force_book(months_in=[10, 13, 15, 20])
    g = _exits(af, "proved_rung", pool=12)
    on = g.time_in("s")
    g.intensity(
        "s",
        "x0",
        when(on < 12).then(_short_tables()[0].lookup(age=af.age, d=on)).otherwise(0.03),
    )
    g.intensity("s", "x1", 0.01)
    return af, g, {"given": "s", "time_in": af.months_in}


def _a_miss_before_a_state_without_a_clock_is_reached() -> tuple[
    ActuarialFrame, StateGraph, dict[str, Any]
]:
    """Key a force on a table that opens at month 2, the first a life is there."""
    af = _force_book(periods=12)
    opens = Table(
        name="cohorts_from_month_2",
        source=pl.DataFrame(
            {"m": list(range(2, 13)), "mu": [0.01 + 0.001 * m for m in range(2, 13)]}
        ),
        dimensions={"m": "m"},
        value="mu",
    )
    g = StateGraph("opens", states=["a", "b", "c", "d", "e"])
    g.intensity("a", "b", 0.1)
    g.intensity("b", "c", 0.1)
    g.intensity("c", "d", opens.lookup(m=af.month))
    g.intensity("c", "e", 0.02)
    return af, g, {}


def _a_force_per_policy_that_misses_out_of_a_late_pooled_state() -> tuple[
    ActuarialFrame, StateGraph, dict[str, Any]
]:
    """Hold a miss one value per policy, out of a state no period reaches."""
    af = _force_book(periods=3, pool_at=[1] * 4)
    g = StateGraph("late_pool", states=["a", "b", "c", "d", "e", "f"])
    g.clock("d", ultimate_after=1)
    on = g.time_in("d")
    g.intensity("a", "b", 0.1)
    g.intensity("b", "c", 0.1)
    g.intensity("c", "d", 0.1)
    g.intensity("d", "e", when(on < af.pool_at).then(on * 0.01).otherwise(on * 0.02))
    g.intensity("d", "f", _short_tables()[2].lookup(age=af.age0 + 5))
    return af, g, {}


_SHAPES = (
    _on_the_grid,
    _on_the_seed_lane,
    _checked_past_the_rung,
    _a_rung_no_life_reaches,
    _forces_proved_beside_a_pattern_that_is_not,
    _a_state_first_reached_after_the_horizon,
    _over_periods,
    _a_sibling_read_across_periods,
    _forces_in_floats,
    _whole_numbers,
    _signed_zeros,
    _a_miss_in_a_sibling,
    _two_forces_miss_one_table,
    _two_tables_miss,
    _a_force_of_another_length,
    _a_missing_force,
    _negative_forces_cancelling,
    _a_seed_past_the_rung_on_a_force_that_varies,
    _a_miss_only_the_lane_past_the_rung_reads,
    _a_proved_pool_whose_table_stops_at_the_rung,
    _a_miss_before_a_state_without_a_clock_is_reached,
    _a_force_per_policy_that_misses_out_of_a_late_pooled_state,
)


def _what_the_product_says(
    shape: Any,  # noqa: ANN401
    engine: EngineType,
) -> tuple[object, list[str]]:
    """Return every line as hex, or the refusal whole, and the fold's log line."""
    af, g, valuation = shape()
    given = valuation.pop("given", None)
    lines = [f"lives_{state}" for state in g.states]
    said: list[str] = []
    sink = logger.add(
        lambda message: said.append(_SECONDS.sub("", message.record["message"])),
        level="INFO",
    )
    try:
        for state in g.states:
            af[f"lives_{state}"] = g.occupancy(
                af, state=state, given=given, **valuation
            )
        for payment in g.payments:
            af[f"cash_{payment.name}"] = g.cashflow(
                af, payment.name, given=given, **valuation
            )
            lines.append(f"cash_{payment.name}")
        if g.payments:
            af.held = g.held_reserve(
                af, state="s", discount=0.04, given=given, **valuation
            )
            lines.append("held")
        out = af.collect(engine=engine).sort("policy_id")
    except (pl.exceptions.PolarsError, TypeError) as refused:
        return (type(refused).__name__, str(refused)), said
    finally:
        logger.remove(sink)
    return {line: _bits(out[line].to_list()) for line in lines}, said


@pytest.mark.parametrize("engine", ["streaming", "in-memory"])
@pytest.mark.parametrize("shape", _SHAPES, ids=lambda shape: shape.__name__.strip("_"))
def test_the_forces_laid_once_say_what_the_trees_as_written_say(
    shape: Any,  # noqa: ANN401
    engine: EngineType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every double, every refusal whole and the log line, with and without."""
    staged = _what_the_product_says(shape, engine)
    monkeypatch.setattr(state_graph_fold._Stager, "_lay", lambda *_, **__: None)  # noqa: SLF001

    assert _what_the_product_says(shape, engine) == staged


def test_an_exit_reads_its_forces_from_their_columns_and_a_refusal_the_trees(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each force is laid once: only what traces a refusal still reads the table."""
    seen: list[state_graph_fold._Args] = []
    run = state_graph_fold._Fold.run  # noqa: SLF001

    def noted(self: Any, cohorts: pl.DataFrame) -> pl.DataFrame:  # noqa: ANN401
        seen.append(self.args)
        return run(self, cohorts)

    monkeypatch.setattr(state_graph_fold._Fold, "run", noted)  # noqa: SLF001
    af, g, _ = _on_the_grid()
    af.lives = g.occupancy(af, state="s")
    af.collect()

    (args,) = seen
    folding = args.folding(None, full=frozenset()).meta.root_names()
    assert "age" not in folding
    assert "age" in args.kernel().meta.root_names()
    assert sum(len(stage.forces) for stage in args.stages) == 4


def test_a_pool_is_refused_on_the_lane_past_the_rung_in_its_own_words() -> None:
    """A life seeded past the rung is checked uncapped, and the pool is refused."""
    said, _ = _what_the_product_says(
        _a_seed_past_the_rung_on_a_force_that_varies, "streaming"
    )

    expected = (
        "StateGraph 'varies': 's' pools every life 6 or more periods into the "
        "state on one rung (ultimate_after=6), so the rates and patterns there "
        "must be the same however long past 6 periods the life has been in 's' "
        "and whenever it entered. The rate on 's' -> 'x0' is not: on the seed "
        "lane at t=0, d=9 it is 0.0010897845335602536, and on the pooled rung "
        "(d=6) it is 0.001087288295900577. If the basis means it to be the same "
        "from 6 periods on, write that into it: cap the periods in the state at "
        "6, or compare them only with numbers written into it that every count "
        "from 6 on meets alike, and key the rest on values every life on the "
        "rung shares, such as attained age, not a value fixed at entry. If it is "
        "not the same, pool from a later period, or drop ultimate_after for the "
        "full grid.\n"
        "For 's' that cap is g.time_in('s').clip(upper_bound=6).\n"
        "The policies it refuses are among those holding "
        "af.num_proj_months=19 and time_in=9 (as passed with time_in=); filter "
        "the frame on those values, then tell the ones refused from the others "
        "by af.age, which they read per period."
    )

    assert said == ("ComputeError", expected)


def test_a_miss_past_the_rung_on_the_lane_is_said_of_the_lane_and_the_pool() -> None:
    """Counts the rung caps are read uncapped only here, and refused only here."""
    said, _ = _what_the_product_says(
        _a_miss_only_the_lane_past_the_rung_reads, "streaming"
    )

    assert isinstance(said, tuple)
    kind, text = said
    first, keys, move, held = text.split("\n")
    assert kind == "ComputeError"
    assert first == (
        "StateGraph 'past_lane': the rate on 's' -> 'x0' on the seed lane past the "
        "rung pooled at 6: Lookup on table 'cohorts_short_0' has missing keys (or "
        "NaN-valued entries) for key columns 'age', 'd'."
    )
    assert "d=[8, 9, … 13]" in keys
    assert move.startswith(
        "'s' pools every life 6 or more periods in the state on one rung "
        "(ultimate_after=6), and nothing in the rate shows it the same there"
    )
    assert held == (
        "The policies it refuses are among those holding af.num_proj_months=7, "
        "time_in=8 (as passed with time_in=) and af.pool_at=6; filter the frame "
        "on those values, then tell the ones refused from the others by af.age, "
        "which they read per period."
    )


def test_a_force_is_counted_as_a_rate_and_slices_on_the_cells_alone(
    said: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ten cohorts, 78 cells: the lists a slice lays its forces in are not counted.

    Two exits and a payment hold 3 lists on each of the state's 78 cells, and 9
    lists of 12 periods hold the rest: 342 values a policy, so 2 policies in a
    slice of 1,000, in 5 slices. Counting the 3 staged lists would make it 576,
    one policy a slice, and move the figure the log line and the warning state.
    """
    af = ActuarialFrame(
        pl.DataFrame(
            {"policy_id": list(range(1, 11)), "k": [i / 10 for i in range(10)]}
        )
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=12, frequency="monthly"
    )
    af.benefit = af.k * 0.0 + 1.0
    g = StateGraph("sliced", states=["a", "s", "x0", "x1"])
    g.clock("s")
    g.intensity("a", "s", 0.05)
    g.intensity("s", "x0", af.k * g.time_in("s") * 0.001)
    g.intensity("s", "x1", 0.01)
    g.pays(af.benefit, while_in="s", timing="beginning_of_period", name="benefit")
    slices: list[int] = []
    fold = state_graph_fold._Fold._fold  # noqa: SLF001 -- the slice, counted

    def counted(
        self: Any,  # noqa: ANN401
        rows: pl.DataFrame,
        *rest: Any,  # noqa: ANN401
        **told: Any,  # noqa: ANN401
    ) -> pl.DataFrame:
        slices.append(rows.height)
        return fold(self, rows, *rest, **told)

    monkeypatch.setattr(state_graph_fold, "_CELLS_PER_SLICE", 1_000)
    monkeypatch.setattr(state_graph_fold, "_SHARED_CELLS_PER_SLICE", 1_000)
    monkeypatch.setattr(state_graph_fold._Fold, "_fold", counted)  # noqa: SLF001
    af.lives = g.occupancy(af, state="s")
    af.collect()

    (line,) = [one for one in said if one.startswith("StateGraph 'sliced': valued")]
    assert "as 10 cohorts" in line
    assert "; 3,420 rate values folded in " in line
    assert slices == [2, 2, 2, 2, 2]
