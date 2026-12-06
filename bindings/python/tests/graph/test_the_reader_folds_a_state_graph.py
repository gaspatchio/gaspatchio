# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The reference reader folds a state graph's occupancy from the payload alone.

Section 17's payload is the product, whole, and a ``state_graph.occupancy``
call names it by fingerprint, with where the lives start and the state read.
The standard-library reader folds it forward one cell at a time -- a state
with no clock is one cell, a clocked state one cell per count of periods in it
-- evaluating every rate through its own evaluator. It keeps every count on its
own whatever ``ultimate_after`` says, so a pooled product the producer folded
is reproduced on the full grid. The hand values below are worked period by
period in each test's docstring; the producer's own fold is the second answer
key, on products that read a clock, a value at entry, a select table, annual
forces, a seeded claim and a book of uneven terms.
"""

from __future__ import annotations

import copy
import datetime
import json
import math
import sys
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio._semantic.vocabulary import VOCABULARY
from gaspatchio.assumptions import Table
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import compile_product
from gaspatchio.multistate._fold import fold

_CONFORMANCE = Path(__file__).resolve().parents[4] / "spec/graph-artifact/conformance"
sys.path.insert(0, str(_CONFORMANCE))
from reader.shared import Column, DomainRefusal  # noqa: E402
from reader.state_graph import _ONE_VALUE_CALLS, _fingerprint  # noqa: E402
from reference import Reader, verify  # noqa: E402

_FINGERPRINT = "sha256:" + "ab" * 32
_MONTHLY = {
    "periods": "num_proj_months",
    "frequency": "monthly",
    "intensity_basis": "annual",
}
_HAND = 1e-15
# The producer's fold and this reader sum a state's cells in different orders.
_PRODUCER = 1e-13


def _filed(
    tree: dict[str, Any], payload: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return ``tree`` naming ``payload`` by its identity, and the compilations.

    The reader recomputes a product's fingerprint and refuses a payload filed
    under any other, so a hand-written payload travels under its own. One no
    identity can be taken over is refused for its shape before that.
    """
    try:
        key = _fingerprint(payload)
    except (AttributeError, KeyError, TypeError, ValueError):
        key = _FINGERPRINT
    return json.loads(json.dumps(tree).replace(_FINGERPRINT, key)), {key: payload}


def _col(name: str) -> dict[str, Any]:
    return {"op": "col", "name": name}


def _lit(value: object) -> dict[str, Any]:
    return {"op": "lit", "value": value}


def _payload(
    states: list[str],
    moves: list[tuple[str, str, str, dict[str, Any]]],
    *,
    clocks: dict[str, int | None] | None = None,
    entries: list[tuple[str, str, dict[str, Any]]] = (),
    axis: dict[str, Any] = _MONTHLY,
) -> dict[str, Any]:
    """Return a section 17 payload: each move is (from, to, kind, rate)."""
    return {
        "name": "reader_probe",
        "states": states,
        "transitions": [{"from": a, "to": b, kind: rate} for a, b, kind, rate in moves],
        "clocks": {s: {"ultimate_after": k} for s, k in (clocks or {}).items()},
        "entries": [{"state": s, "name": n, "expr": e} for s, n, e in entries],
        "payments": [],
        "time_axis": dict(axis),
        "basis": [],
    }


def _call(state: str, given: str, *seeds: dict[str, Any]) -> dict[str, Any]:
    return {
        "op": "call",
        "name": "state_graph.occupancy",
        "args": list(seeds),
        "attrs": {
            "fingerprint": _FINGERPRINT,
            "schedule": "sha256:" + "cd" * 32,
            "state": state,
            "given": given,
        },
    }


def _lives(
    payload: dict[str, Any],
    inputs: dict[str, Column],
    state: str,
    given: str,
    *seeds: dict[str, Any],
) -> list[list[float]]:
    call, compilations = _filed(_call(state, given, *seeds), payload)
    answer = Reader(inputs, [], compilations).evaluate(call)
    assert answer.dtype == "list[f64]"
    return answer.values


def _table_read(
    name: str, ages: list[int], rates: list[float]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return a lookup of a table keyed by age, as a case carries it, and its entry.

    The lookup's tree reads the column ``age``; the entry is the table's
    payload in the case's assumptions, as an executable export writes both.
    """
    table = Table(
        name=name,
        source=pl.DataFrame({"age": ages, "q": rates}),
        dimensions={"age": "age"},
        value="q",
    )
    reads = ActuarialFrame(pl.DataFrame({"age": [ages[0]]}))
    reads.q = table.lookup(age=reads.age)
    document = json.loads(GraphExporter(reads).export(profile="executable"))
    (tree,) = [node["expr"] for node in document["nodes"] if node.get("column") == "q"]
    tables = [entry for entry in document["assumptions"] if entry["kind"] == "table"]
    return tree, tables


# --- hand values ----------------------------------------------------------------


def test_a_life_with_one_exit_survives_as_the_product_of_its_stays() -> None:
    """Alive to dead at 1% a month: alive is 0.99^t and dead the rest."""
    payload = _payload(["alive", "dead"], [("alive", "dead", "probability", _col("q"))])
    inputs = {"q": Column("f64", [0.01]), "num_proj_months": Column("i64", [4])}

    assert _lives(payload, inputs, "alive", "alive") == [
        pytest.approx([1.0, 0.99, 0.9801, 0.970299], abs=_HAND)
    ]
    assert _lives(payload, inputs, "dead", "alive") == [
        pytest.approx([0.0, 0.01, 0.0199, 0.029701], abs=_HAND)
    ]


def test_a_clock_counts_the_periods_on_claim() -> None:
    """Incidence 10% a month; half recover in the first month of a claim, none after.

    t=1: active 0.9, disabled 0.1 (count 0).
    t=2: 0.9 x 0.1 = 0.09 fall ill and 0.81 stay; of the 0.1 at count 0, 0.05
    recover and 0.05 reach count 1. Active 0.86, disabled 0.14.
    t=3: 0.086 fall ill, 0.774 stay; of the 0.09 at count 0, 0.045 recover and
    0.045 reach count 1; the 0.05 at count 1 stay. Active 0.819, disabled 0.181.
    """
    first_month = {
        "op": "when_then",
        "cond": {
            "op": "binop",
            "kind": "eq",
            "left": {"op": "time_in", "state": "disabled"},
            "right": _lit(0),
        },
        "then": _lit(0.5),
        "otherwise": _lit(0.0),
    }
    payload = _payload(
        ["active", "disabled"],
        [
            ("active", "disabled", "probability", _lit(0.1)),
            ("disabled", "active", "probability", first_month),
        ],
        clocks={"disabled": None},
    )
    inputs = {"num_proj_months": Column("i64", [4])}

    assert _lives(payload, inputs, "active", "active") == [
        pytest.approx([1.0, 0.9, 0.86, 0.819], abs=_HAND)
    ]
    assert _lives(payload, inputs, "disabled", "active") == [
        pytest.approx([0.0, 0.1, 0.14, 0.181], abs=_HAND)
    ]


def test_a_claim_open_at_valuation_keeps_its_own_values_at_entry() -> None:
    """Recovery is the benefit level fixed on entry: 0.5 for the open claim, 0.1 new.

    The open claim starts on its own lane, its level the seed's 0.5. t=1: 0.5
    recover. t=2: the 0.5 recovered fall ill at 20% (0.1, a new claim at level
    0.1 read at entry), 0.4 stay; the lane's 0.5 recover at half (0.25).
    Active 0.65, disabled 0.35. t=3: 0.13 fall ill, 0.52 stay; the new claim's
    0.1 recover at its own level (0.01); the lane's 0.25 recover at half
    (0.125). Active 0.655, disabled 0.345. A new claim sharing the lane's cell
    would have recovered at 0.5.
    """
    payload = _payload(
        ["active", "disabled"],
        [
            ("active", "disabled", "probability", _lit(0.2)),
            ("disabled", "active", "probability", {"op": "at_entry", "name": "level"}),
        ],
        clocks={"disabled": None},
        entries=[("disabled", "level", _col("level"))],
    )
    inputs = {
        "level": Column("list[f64]", [[0.1, 0.1, 0.1, 0.1]]),
        "level_at_claim": Column("f64", [0.5]),
        "num_proj_months": Column("i64", [4]),
    }
    seeds = (_lit(0), _col("level_at_claim"))

    assert _lives(payload, inputs, "active", "disabled", *seeds) == [
        pytest.approx([0.0, 0.5, 0.65, 0.655], abs=_HAND)
    ]
    assert _lives(payload, inputs, "disabled", "disabled", *seeds) == [
        pytest.approx([1.0, 0.5, 0.35, 0.345], abs=_HAND)
    ]


def test_competing_annual_forces_share_one_period_s_exits() -> None:
    """Forces of 6% and 6% a year on a monthly axis: 1 - e^-0.01 leave, half each.

    Staying put is e^(-0.12/12) a month, so alive is e^(-0.01 t), and the two
    exits share what leaves.
    """
    payload = _payload(
        ["alive", "dead", "lapsed"],
        [
            ("alive", "dead", "intensity", _lit(0.06)),
            ("alive", "lapsed", "intensity", _lit(0.06)),
        ],
    )
    inputs = {"num_proj_months": Column("i64", [3])}
    alive = [math.exp(-0.01 * t) for t in range(3)]

    assert _lives(payload, inputs, "alive", "alive") == [
        pytest.approx(alive, abs=_HAND)
    ]
    assert _lives(payload, inputs, "dead", "alive") == [
        pytest.approx([(1.0 - a) / 2 for a in alive], abs=_HAND)
    ]


@pytest.mark.parametrize(
    ("axis", "length"),
    [
        ({"frequency": "semi-annual", "intensity_basis": "annual"}, 0.5),
        ({"frequency": "annual", "intensity_basis": "annual"}, 1.0),
        ({"frequency": None, "step_years": 0.25, "intensity_basis": "annual"}, 0.25),
        ({"frequency": None, "steps_per_year": 4, "intensity_basis": "annual"}, 0.25),
        ({"frequency": "monthly", "intensity_basis": "per_period"}, 1.0),
    ],
)
def test_a_force_converts_on_the_length_of_the_axis_s_period(
    axis: dict[str, Any], length: float
) -> None:
    """A force of 0.2 over one period of length h takes 1 - e^(-0.2 h) of the lives.

    Half a year a period, a year, a fixed step of a quarter, four steps a year,
    and a force quoted per period itself: one period of each.
    """
    payload = _payload(
        ["alive", "dead"],
        [("alive", "dead", "intensity", _lit(0.2))],
        axis={"periods": "num_proj_months", **axis},
    )
    inputs = {"num_proj_months": Column("i64", [2])}

    assert _lives(payload, inputs, "dead", "alive") == [
        pytest.approx([0.0, 1.0 - math.exp(-0.2 * length)], abs=_HAND)
    ]


def test_a_policy_with_no_boundary_answers_no_lives_and_one_with_one_its_start() -> (
    None
):
    """Zero boundaries is no period at all; one boundary is the start alone."""
    payload = _payload(["alive", "dead"], [("alive", "dead", "probability", _lit(0.5))])
    inputs = {"num_proj_months": Column("i64", [0, 1])}

    assert _lives(payload, inputs, "alive", "alive") == [[], [1.0]]
    assert _lives(payload, inputs, "dead", "alive") == [[], [0.0]]


def test_a_one_value_rate_with_no_clock_is_read_only_where_lives_are() -> None:
    """A table that stops at the last age a life is exposed answers (section 17.1).

    Ages 40, 41 and 42 die at 50%, 25% and 12.5%; the policy is 43 at its last
    boundary, where no life leaves any more, and the table has no row for 43.
    Alive: 1, 0.5, 0.375, 0.328125.
    """
    tree, tables = _table_read(
        "reader_mortality_to_42", [40, 41, 42], [0.5, 0.25, 0.125]
    )
    payload = _payload(["alive", "dead"], [("alive", "dead", "probability", tree)])
    inputs = {
        "age": Column("list[i64]", [[40, 41, 42, 43]]),
        "num_proj_months": Column("i64", [4]),
    }
    call, compilations = _filed(_call("alive", "alive"), payload)
    assert Reader(inputs, tables, compilations).evaluate(call).values == [
        [1.0, 0.5, 0.375, 0.328125]
    ]


def test_the_empty_book_answers_no_rows_through_the_kit_s_own_run() -> None:
    """The empty-portfolio case: a typed answer with no policy in it."""
    payload = _payload(["alive", "dead"], [("alive", "dead", "probability", _col("q"))])
    call, compilations = _filed(_call("dead", "alive"), payload)
    case = {
        "id": "empty-portfolio-probe",
        "case_kind": "value",
        "inputs": {
            "q": {"dtype": "f64", "values": []},
            "num_proj_months": {"dtype": "i64", "values": []},
        },
        "compilations": compilations,
        "expr": call,
        "expected": {"dtype": "list[f64]", "values": []},
        "comparison": {"atol": 0.0, "rtol": 0.0},
    }

    assert verify(case) == []


# --- the producer's fold, a second answer key -------------------------------------


def _producer(
    af: ActuarialFrame, graph: StateGraph, valuation: dict[str, Any]
) -> pl.DataFrame:
    folded = fold(af, graph, **valuation)
    return folded.plan.select(
        pl.col(folded.occupancy(s)).alias(s) for s in graph.states
    ).collect()


def _label(dtype: pl.DataType) -> str:
    names = {pl.Float64: "f64", pl.Int64: "i64"}
    if isinstance(dtype, pl.List):
        return f"list[{names[dtype.inner]}]"
    return names[dtype]


def _held_to_the_producer(  # noqa: PLR0913 -- one parameter per part of a case
    af: ActuarialFrame,
    graph: StateGraph,
    columns: list[str],
    *,
    seeds: tuple[dict[str, Any], ...] = (),
    axis: dict[str, Any] = _MONTHLY,
    assumptions: list[dict[str, Any]] = (),
    valuation: dict[str, Any] | None = None,
) -> None:
    """Hold the reader to the producer's fold of ``graph``, state by state."""
    valuation = valuation or {}
    compiled = compile_product(graph)
    payload = {**copy.deepcopy(compiled.product), "time_axis": axis, "basis": []}
    data = af.collect()
    expected = _producer(af, graph, valuation)
    for state in graph.states:
        call = _call(state, valuation.get("given", graph.states[0]), *seeds)
        call["attrs"]["fingerprint"] = compiled.fingerprint
        case = {
            "id": f"probe-{state}",
            "case_kind": "value",
            "inputs": {
                name: {
                    "dtype": _label(data.schema[name]),
                    "values": data[name].to_list(),
                }
                for name in columns
            },
            "assumptions": list(assumptions),
            "compilations": {compiled.fingerprint: payload},
            "expr": call,
            "expected": {"dtype": "list[f64]", "values": expected[state].to_list()},
            "comparison": {"atol": _PRODUCER, "rtol": 0.0},
        }
        assert verify(case) == [], state


def _book(policies: int, periods: int = 6) -> ActuarialFrame:
    incidence = [0.010, 0.012, 0.014, 0.016, 0.018, 0.020, 0.022]
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "inc": pl.Series(
                    [
                        [incidence[t] * (1 + i) for t in range(periods + 1)]
                        for i in range(policies)
                    ],
                    dtype=pl.List(pl.Float64),
                ),
                "age": pl.Series(
                    [
                        [40.0 + i + t / 12 for t in range(periods + 1)]
                        for i in range(policies)
                    ],
                    dtype=pl.List(pl.Float64),
                ),
                "q": pl.Series(
                    [0.001 * (1 + i) for i in range(policies)], dtype=pl.Float64
                ),
                "months_on_claim": pl.Series(
                    [2 + i for i in range(policies)], dtype=pl.Int64
                ),
                "age_at_claim": pl.Series(
                    [39.0 + i for i in range(policies)], dtype=pl.Float64
                ),
            }
        )
    )
    return af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=periods, frequency="monthly"
    )


def _disability(af: ActuarialFrame, *, ultimate_after: int | None) -> StateGraph:
    """Recovery read off the clock (clipped) and the age at claim, for three months."""
    g = StateGraph("reader_disability", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=ultimate_after)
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
    return g


@pytest.mark.parametrize("ultimate_after", [None, 3])
def test_the_reader_folds_a_clocked_product_as_the_producer_does(
    ultimate_after: int | None,
) -> None:
    """Pooled at 3 or on the full grid, the reader's own full grid agrees."""
    af = _book(3)
    graph = _disability(af, ultimate_after=ultimate_after)

    _held_to_the_producer(af, graph, ["inc", "age", "q", "num_proj_months"])


def test_the_reader_folds_claims_open_at_valuation_as_the_producer_does() -> None:
    """Seeded with each policy's months on claim and age at claim."""
    af = _book(3)
    graph = _disability(af, ultimate_after=3)

    _held_to_the_producer(
        af,
        graph,
        ["inc", "age", "q", "num_proj_months", "months_on_claim", "age_at_claim"],
        seeds=(_col("months_on_claim"), _col("age_at_claim")),
        valuation={
            "given": "disabled",
            "time_in": af.months_on_claim,
            "entry": {"age_at_claim": af.age_at_claim},
        },
    )


@pytest.mark.parametrize(
    ("frequency", "label"), [("1M", "monthly"), ("3M", "quarterly")]
)
def test_the_reader_converts_annual_forces_on_the_axis_as_the_producer_does(
    frequency: str, label: str
) -> None:
    """An annual force converts on a twelfth of a year a month, a quarter a quarter."""
    data = _book(3).collect().drop("month", "num_proj_months")
    af = ActuarialFrame(data).projection.set(
        start_date=datetime.date(2025, 3, 31), n_periods=6, frequency=frequency
    )
    g = StateGraph("reader_forces", states=["active", "disabled", "dead"])
    g.intensity("active", "disabled", af.inc * 12.0)
    g.intensity("active", "dead", af.q * 12.0)
    g.intensity("disabled", "dead", af.q * 30.0)
    g.intensity("disabled", "active", 0.6)

    _held_to_the_producer(
        af, g, ["inc", "q", "num_proj_months"], axis={**_MONTHLY, "frequency": label}
    )


def test_the_reader_folds_a_book_of_uneven_terms_as_the_producer_does() -> None:
    """Each policy over its own boundaries, one of them a single boundary."""
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "issue_age": [40, 41, 42],
                "term_months": pl.Series([3, 5, 0], dtype=pl.Int64),
                "q": [0.01, 0.02, 0.03],
            }
        )
    ).projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph("reader_terms", states=["alive", "lapsed", "dead"])
    g.clock("lapsed", ultimate_after=None)
    g.probability("alive", "dead", af.q)
    g.probability("alive", "lapsed", af.q * 2.0)
    g.probability(
        "lapsed", "alive", when(g.time_in("lapsed") < 2).then(0.3).otherwise(0.0)
    )

    assert af.collect()["num_proj_months"].to_list() == [4, 6, 1]
    _held_to_the_producer(af, g, ["q", "num_proj_months"])


def test_the_reader_looks_a_select_table_up_on_the_cells_as_the_producer_does() -> None:
    """Recovery from a select table keyed by the age at claim and the clipped clock."""
    periods = 8
    select = Table(
        name="reader_recovery_select",
        source=pl.DataFrame(
            {
                "age_at_claim": [40, 40, 40, 41, 41, 41, 42, 42, 42],
                "claim_month": [0, 1, 2] * 3,
                "rate": [0.30, 0.20, 0.10, 0.28, 0.18, 0.09, 0.26, 0.16, 0.08],
            }
        ),
        dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
        value="rate",
    )
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "age_i": pl.Series(
                    [[40 + i + t // 4 for t in range(periods + 1)] for i in range(2)],
                    dtype=pl.List(pl.Int64),
                ),
                "inc": pl.Series(
                    [[0.05] * (periods + 1)] * 2, dtype=pl.List(pl.Float64)
                ),
                "q": [0.002, 0.004],
            }
        )
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=periods, frequency="monthly"
    )
    g = StateGraph("reader_select", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=None)
    on_claim = g.time_in("disabled")
    at_claim = g.at_entry("disabled", af.age_i, name="age_at_claim")
    g.probability("active", "disabled", af.inc)
    g.probability("active", "dead", af.q)
    g.probability(
        "disabled",
        "active",
        when(on_claim < 3)
        .then(select.lookup(age_at_claim=at_claim, claim_month=on_claim.clip(0, 2)))
        .otherwise(0.05),
    )
    g.probability("disabled", "dead", af.q * 2.0)
    # The table's payload in the form a case's assumptions carry it.
    reads = ActuarialFrame(pl.DataFrame({"a": [40], "m": [0]}))
    reads.r = select.lookup(age_at_claim=reads.a, claim_month=reads.m)
    document = json.loads(GraphExporter(reads).export(profile="executable"))
    tables = [entry for entry in document["assumptions"] if entry["kind"] == "table"]

    _held_to_the_producer(
        af, g, ["age_i", "inc", "q", "num_proj_months"], assumptions=tables
    )


# --- refusals ---------------------------------------------------------------------


def _refusal(
    payload: dict[str, Any] | None, call: dict[str, Any], **columns: Column
) -> str:
    inputs = {
        "q": Column("f64", [0.01]),
        "num_proj_months": Column("i64", [3]),
        **columns,
    }
    compilations: dict[str, Any] = {}
    if payload is not None:
        call, compilations = _filed(call, payload)
    with pytest.raises(DomainRefusal) as refused:
        Reader(inputs, [], compilations).evaluate(call)
    return str(refused.value)


def _two_states(
    rate: dict[str, Any], kind: str = "probability", frequency: str = "monthly"
) -> dict[str, Any]:
    return _payload(
        ["alive", "dead"],
        [("alive", "dead", kind, rate)],
        axis={**_MONTHLY, "frequency": frequency},
    )


def _clocked(rate: dict[str, Any]) -> dict[str, Any]:
    return _payload(
        ["active", "disabled"],
        [
            ("active", "disabled", "probability", _lit(0.1)),
            ("disabled", "active", "probability", rate),
        ],
        clocks={"disabled": None},
    )


def test_a_call_naming_no_payload_is_refused() -> None:
    assert _refusal(None, _call("dead", "alive")) == "compilation-missing"


def test_a_clocked_state_s_rate_that_reads_another_value_is_refused() -> None:
    """A running total has no single meaning on a grid of counts (section 17)."""
    running = {
        "op": "call",
        "name": "cum_sum",
        "args": [{"op": "time_in", "state": "disabled"}],
        "attrs": {"reverse": False},
    }

    assert (
        _refusal(_clocked(running), _call("active", "active"))
        == "state-graph-cell-domain"
    )


def test_a_count_read_outside_its_own_state_s_trees_is_refused() -> None:
    leaf = {"op": "time_in", "state": "disabled"}

    assert (
        _refusal(_two_states(leaf), _call("dead", "alive")) == "state-graph-cell-domain"
    )


def test_a_state_whose_exits_mix_forces_and_probabilities_is_refused() -> None:
    payload = _payload(
        ["alive", "dead", "lapsed"],
        [
            ("alive", "dead", "intensity", _lit(0.01)),
            ("alive", "lapsed", "probability", _lit(0.01)),
        ],
    )

    assert _refusal(payload, _call("dead", "alive")) == "state-graph-mixed-exits"


@pytest.mark.parametrize("frequency", ["weekly", "daily"])
def test_an_annual_force_on_an_axis_with_no_length_in_years_is_refused(
    frequency: str,
) -> None:
    payload = _two_states(_lit(0.1), "intensity", frequency=frequency)

    assert _refusal(payload, _call("dead", "alive")) == "state-graph-axis-capability"


@pytest.mark.parametrize(
    ("state", "given", "seeds"),
    [
        ("dying", "active", ()),  # a state the product does not declare
        ("active", "disabled", ()),  # a clocked start with no seeds
        ("active", "active", (_lit(3),)),  # seeds for a start with no clock
        ("active", "disabled", (_lit(-1),)),  # a negative count
    ],
)
def test_a_valuation_the_product_cannot_hold_is_refused(
    state: str, given: str, seeds: tuple[dict[str, Any], ...]
) -> None:
    payload = _clocked(_lit(0.1))

    assert _refusal(payload, _call(state, given, *seeds)) == "state-graph-valuation"


@pytest.mark.parametrize("rate", [_lit(1.5), _lit(-0.01)])
def test_a_probability_outside_0_and_1_is_refused(rate: dict[str, Any]) -> None:
    assert (
        _refusal(_two_states(rate), _call("dead", "alive")) == "state-graph-rate-domain"
    )


def test_a_probability_that_is_nan_is_refused() -> None:
    """A literal NaN has no canonical form to file under, so a column carries it."""
    refused = _refusal(
        _two_states(_col("q")),
        _call("dead", "alive"),
        q=Column("f64", [float("nan")]),
    )
    assert refused == "state-graph-rate-domain"


def test_exits_that_sum_above_1_are_refused() -> None:
    payload = _payload(
        ["alive", "dead", "lapsed"],
        [
            ("alive", "dead", "probability", _lit(0.6)),
            ("alive", "lapsed", "probability", _lit(0.6)),
        ],
    )

    assert _refusal(payload, _call("dead", "alive")) == "state-graph-rate-domain"


def test_a_per_period_column_of_another_length_is_refused() -> None:
    """Built for another projection, it would read one axis's values in another's."""
    payload = _two_states(_col("qt"))
    call = _call("dead", "alive")

    assert (
        _refusal(payload, call, qt=Column("list[f64]", [[0.01, 0.01]]))
        == "state-graph-period-count"
    )


def test_a_horizon_that_is_not_a_whole_count_is_refused() -> None:
    payload = _two_states(_lit(0.1))

    assert (
        _refusal(payload, _call("dead", "alive"), num_proj_months=Column("f64", [3.0]))
        == "state-graph-horizon"
    )


def test_a_move_declared_twice_is_refused() -> None:
    """Section 17 carries one entry per declared move; two would be summed."""
    payload = _payload(
        ["alive", "dead"],
        [
            ("alive", "dead", "probability", _lit(0.1)),
            ("alive", "dead", "probability", _lit(0.1)),
        ],
    )

    assert _refusal(payload, _call("dead", "alive")) == "state-graph-capability"


def test_a_seed_reading_a_column_the_case_does_not_give_is_refused() -> None:
    """Refused by code, so the kit records the case rather than stopping."""
    call = _call("active", "disabled", _col("months_on_claim"))

    assert _refusal(_clocked(_lit(0.1)), call) == "state-graph-capability"


@pytest.mark.parametrize(
    "payload",
    [
        _payload(["alive"], [("alive", "dead", "probability", _lit(0.1))]),
        _two_states(_col("lapse_rate")),
    ],
    ids=["one-state", "a-rate-reading-a-column-not-given"],
)
def test_a_payload_the_reader_cannot_read_is_refused(payload: dict[str, Any]) -> None:
    assert _refusal(payload, _call("dead", "alive")) == "state-graph-capability"


def test_a_horizon_naming_no_column_of_the_case_is_refused() -> None:
    payload = _payload(
        ["alive", "dead"],
        [("alive", "dead", "probability", _lit(0.1))],
        axis={**_MONTHLY, "periods": "num_proj_years"},
    )

    assert _refusal(payload, _call("dead", "alive")) == "state-graph-axis-capability"


@pytest.mark.parametrize(
    "payload",
    [
        _payload(
            ["active", "disabled", "lapsed"],
            [
                ("active", "disabled", "probability", _lit(0.1)),
                ("disabled", "active", "probability", _lit(0.1)),
                (
                    "lapsed",
                    "active",
                    "probability",
                    {"op": "at_entry", "name": "level"},
                ),
            ],
            clocks={"disabled": None, "lapsed": None},
            entries=[("disabled", "level", _col("q"))],
        ),
        _payload(
            ["active", "disabled"],
            [
                ("active", "disabled", "probability", _lit(0.1)),
                ("disabled", "active", "probability", _lit(0.1)),
            ],
            clocks={"disabled": None},
            entries=[("disabled", "level", {"op": "time_in", "state": "disabled"})],
        ),
    ],
    ids=["another-state-s-value-at-entry", "a-count-in-a-value-at-entry"],
)
def test_a_cell_leaf_read_where_it_has_no_cell_is_refused(
    payload: dict[str, Any],
) -> None:
    assert _refusal(payload, _call("active", "active")) == "state-graph-cell-domain"


def test_a_rate_held_as_text_is_refused() -> None:
    assert (
        _refusal(_two_states(_lit("0.01")), _call("dead", "alive"))
        == "state-graph-rate-domain"
    )


def test_a_seed_with_a_value_per_period_is_refused() -> None:
    """A count on claim is one value per policy, fixed at valuation."""
    call = _call("active", "disabled", _col("months_on_claim"))

    assert (
        _refusal(
            _clocked(_lit(0.1)),
            call,
            months_on_claim=Column("list[i64]", [[2, 3, 4]]),
        )
        == "state-graph-valuation"
    )


def test_a_seed_is_held_to_its_state_on_a_policy_with_no_boundary() -> None:
    """A negative count on claim is refused though the policy has no period."""
    call = _call("active", "disabled", _lit(-1))

    assert (
        _refusal(_clocked(_lit(0.1)), call, num_proj_months=Column("i64", [0]))
        == "state-graph-valuation"
    )


def test_the_calls_a_clocked_rate_may_make_are_section_11_1_s_one_value_rows() -> None:
    """The reader's list and the vocabulary's mark are one list, operators aside."""
    marked = {
        entry.identifier
        for entry in VOCABULARY
        if entry.one_value and entry.node_kind != "binary"
    }

    assert marked == _ONE_VALUE_CALLS
