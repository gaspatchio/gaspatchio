# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Write the published cases for a state graph's occupancy, from the producer.

Ten cases join ``state-graph.json``, two join ``windows.json`` and one joins
``integrity.json``: a product's rate edited under its fingerprint, which the
reader must refuse. Nothing here is typed by hand but the rule each case
states: every ``expr`` is the line the producer's executable record writes for
``g.occupancy(...)``, every product is the payload its ``state_graph`` node
carries, and every expected value is the
producer's own answer off a collected frame, held to the per-cell referee
(``tests/multistate/referee.py``) before it is written. The refusal is checked
twice: the producer refuses the product where it is declared, in its own
words, and the reference reader refuses it with the code the case publishes.
A producer answering anything else cannot write a bundle, and neither can an
answer holding a negative zero.

Idempotent: a case is replaced by id, so running twice leaves the same bytes.

Run from ``bindings/python``::

    .venv/bin/python -B tests/multistate/make_occupancy_vectors.py
    .venv/bin/python -B ../../spec/graph-artifact/conformance/make_boundary_review.py
    .venv/bin/python -B ../../spec/graph-artifact/conformance/build_kit.py
"""

from __future__ import annotations

import copy
import datetime
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import polars as pl

sys.path.insert(0, str(Path.cwd()))
CONFORMANCE = Path("../../spec/graph-artifact/conformance").resolve()
sys.path.insert(1, str(CONFORMANCE))

from reference import verify  # noqa: E402

from gaspatchio import ActuarialFrame, when  # noqa: E402
from gaspatchio.assumptions import Table  # noqa: E402
from gaspatchio.errors import ValidationError  # noqa: E402
from gaspatchio.frame.graph import GraphExporter  # noqa: E402
from gaspatchio.frame.graph.fingerprint import state_graph_fingerprint  # noqa: E402
from gaspatchio.frame.graph.op_json import op_node_to_json  # noqa: E402
from gaspatchio.multistate import StateGraph  # noqa: E402
from tests.multistate.referee import RefModel, solve  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Callable

VECTORS = Path("gaspatchio/schemas/vectors")
BUNDLE = VECTORS / "state-graph.json"
WINDOWS = VECTORS / "windows.json"
INTEGRITY = VECTORS / "integrity.json"
ENVELOPE = {
    "schema": "gaspatchio-operation-vectors/v0-preview.1",
    "artifact_schema": "gaspatchio-graph/v0-preview.2",
    "fingerprint_algorithm": "gspv0-preview-3",
    "family": "state_graph",
}
START = datetime.date(2025, 1, 31)
PERIODS = 6
SETUP = {
    "kind": "projection_set",
    "start_date": START.isoformat(),
    "n_periods": PERIODS,
    "frequency": "monthly",
}
COMPARISON = {"atol": 1e-12, "rtol": 0.0}
HAND = 1e-12
STATES = ("active", "disabled", "dead")
MOVES = (
    ("active", "disabled"),
    ("active", "dead"),
    ("disabled", "active"),
    ("disabled", "dead"),
)
PERIOD_YEARS = 1 / 12
OUT_OF_THE_CELL = "does not mark as acting on one value"
READER_CODE = "state-graph-cell-domain"
PAYLOAD_IDENTITY_CODE = "state-graph-payload-identity"

_TYPES = {
    "bool": pl.Boolean,
    "i64": pl.Int64,
    "f64": pl.Float64,
    "list[i64]": pl.List(pl.Int64),
    "list[f64]": pl.List(pl.Float64),
    "str": pl.String,
}

SELECT = Table(
    name="state_graph_occupancy_select",
    source=pl.DataFrame(
        {
            "age_at_claim": [40, 40, 40, 41, 41, 41],
            "claim_month": [0, 1, 2, 0, 1, 2],
            "ctr": [0.08, 0.06, 0.05, 0.09, 0.07, 0.06],
        }
    ),
    dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
    value="ctr",
)

FLAG_KEYED = Table(
    name="state_graph_occupancy_flag_keys",
    source=pl.DataFrame(
        {
            "smoker": [0, 0, 1, 1],
            "settled": [0, 1, 0, 1],
            "ctr": [0.08, 0.06, 0.12, 0.09],
        }
    ),
    dimensions={"smoker": "smoker", "settled": "settled"},
    value="ctr",
)

type Inputs = dict[str, tuple[str, list[Any]]]
type Row = dict[str, Any]
type Rate = Callable[[Row, tuple[str, str], int, int | None, int | None], float]


@dataclass(frozen=True)
class Product:
    """A product as the model declares it, and its rates as the referee reads them.

    ``rate(row, move, t, d, entry_t)`` is the per-period probability of
    ``move`` for one policy at period ``t``, ``d`` periods into a clocked
    source state that the life entered at period ``entry_t`` (None on a
    pooled rung, and at or before 0 on the seed lane).
    """

    declare: Callable[[ActuarialFrame], StateGraph]
    clocks: dict[str, int | None]
    rate: Rate


def _book(policies: int) -> Inputs:
    """Return the rates and ages every case reads, one row per policy."""
    boundaries = PERIODS + 1
    base = [0.010, 0.012, 0.014, 0.016, 0.018, 0.020, 0.022]
    return {
        "inc": ("list[f64]", [[r * (1 + i) for r in base] for i in range(policies)]),
        "age": (
            "list[f64]",
            [[40.0 + i + t / 12 for t in range(boundaries)] for i in range(policies)],
        ),
        "q": ("f64", [0.001 * (1 + i) for i in range(policies)]),
    }


def _frame(inputs: Inputs) -> ActuarialFrame:
    frame = ActuarialFrame(
        pl.DataFrame(
            [
                pl.Series(name, values, dtype=_TYPES[dtype])
                for name, (dtype, values) in inputs.items()
            ]
        )
    )
    return frame.projection.set(
        start_date=START, n_periods=PERIODS, frequency="monthly"
    )


def _rows(inputs: Inputs) -> list[Row]:
    count = len(next(iter(inputs.values()))[1])
    return [
        {name: values[i] for name, (_, values) in inputs.items()} for i in range(count)
    ]


# --- the products -------------------------------------------------------------


def _pooled(af: ActuarialFrame) -> StateGraph:
    """Claims recover by age at claim for three months on claim, then at 5% a month."""
    g = StateGraph("di", states=list(STATES))
    g.clock("disabled", ultimate_after=3)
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


def _at_entry(row: Row, entry_t: int | None, seed: str, column: str) -> float:
    """Return a value at entry: the column at the entry period, or the lane's seed."""
    assert entry_t is not None
    return (
        float(row[seed])
        if entry_t <= 0 and seed in row
        else float(row[column][entry_t])
    )


def _pooled_rate(
    row: Row, move: tuple[str, str], t: int, d: int | None, e: int | None
) -> float:
    if move == ("active", "disabled"):
        return row["inc"][t]
    if move == ("active", "dead"):
        return row["q"]
    if move == ("disabled", "dead"):
        return row["q"] * 3.0
    assert d is not None
    if min(max(d, 0), 3) < 3:
        return _at_entry(row, e, "age_at_claim", "age") * 0.002
    return 0.05


def _full_grid(af: ActuarialFrame) -> StateGraph:
    """Claims recover by age at claim for two months on claim, then at 5%; full grid."""
    g = StateGraph("di_open", states=list(STATES))
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    age_at_claim = g.at_entry("disabled", af.age, name="age_at_claim")
    g.probability("active", "disabled", af.inc)
    g.probability("active", "dead", af.q)
    g.probability(
        "disabled",
        "active",
        when(on_claim < 2).then(age_at_claim * 0.002).otherwise(0.05),
    )
    g.probability("disabled", "dead", af.q * 3.0)
    return g


def _full_grid_rate(
    row: Row, move: tuple[str, str], t: int, d: int | None, e: int | None
) -> float:
    if move != ("disabled", "active"):
        return _pooled_rate(row, move, t, d, e)
    assert d is not None
    return _at_entry(row, e, "age_at_claim", "age") * 0.002 if d < 2 else 0.05


def _forces(af: ActuarialFrame) -> StateGraph:
    """Annual forces on a monthly axis, recovery among them."""
    g = StateGraph("di_forces", states=list(STATES))
    g.intensity("active", "disabled", af.inc * 12.0)
    g.intensity("active", "dead", af.q * 12.0)
    g.intensity("disabled", "active", 0.6)
    g.intensity("disabled", "dead", af.q * 30.0)
    return g


def _forces_rate(
    row: Row, move: tuple[str, str], t: int, _d: int | None, _e: int | None
) -> float:
    force = {
        ("active", "disabled"): row["inc"][t] * 12.0,
        ("active", "dead"): row["q"] * 12.0,
        ("disabled", "active"): 0.6,
        ("disabled", "dead"): row["q"] * 30.0,
    }
    total = sum(f for (src, _), f in force.items() if src == move[0])
    if total == 0:
        return 0.0
    return (1.0 - math.exp(-total * PERIOD_YEARS)) * force[move] / total


def _select(af: ActuarialFrame) -> StateGraph:
    """Claims recover by a select table keyed on age at claim and months on claim."""
    g = StateGraph("di_select", states=list(STATES))
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    age_at_claim = g.at_entry("disabled", af.whole_age, name="age_at_claim")
    g.probability("active", "disabled", af.inc)
    g.probability("active", "dead", af.q)
    g.probability(
        "disabled",
        "active",
        SELECT.lookup(age_at_claim=age_at_claim, claim_month=on_claim.clip(0, 2)),
    )
    g.probability("disabled", "dead", af.q * 3.0)
    return g


_CTR = {
    (40, 0): 0.08, (40, 1): 0.06, (40, 2): 0.05,
    (41, 0): 0.09, (41, 1): 0.07, (41, 2): 0.06,
}  # fmt: skip


def _select_rate(
    row: Row, move: tuple[str, str], t: int, d: int | None, e: int | None
) -> float:
    if move != ("disabled", "active"):
        return _pooled_rate(row, move, t, d, e)
    assert d is not None
    assert e is not None
    return _CTR[(row["whole_age"][e], min(max(d, 0), 2))]


def _flag_keys(af: ActuarialFrame) -> StateGraph:
    """Claims recover by a table keyed on two flags read off the clock.

    One is fixed on entry from a stored Boolean column, the other is ``not_`` of
    a comparison of the clock, and the record writes each as its number.
    """
    g = StateGraph("di_flag_keys", states=list(STATES))
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    smoker = g.at_entry("disabled", af.smoker, name="smoker_at_claim")
    g.probability("active", "disabled", af.inc)
    g.probability("active", "dead", af.q)
    g.probability(
        "disabled",
        "active",
        FLAG_KEYED.lookup(smoker=smoker, settled=~(on_claim < 2)),
    )
    g.probability("disabled", "dead", af.q * 3.0)
    return g


_FLAG_CTR = {
    (False, False): 0.08, (False, True): 0.06,
    (True, False): 0.12, (True, True): 0.09,
}  # fmt: skip


def _flag_keys_rate(
    row: Row, move: tuple[str, str], t: int, d: int | None, e: int | None
) -> float:
    if move != ("disabled", "active"):
        return _pooled_rate(row, move, t, d, e)
    assert d is not None
    return _FLAG_CTR[(row["smoker"], d >= 2)]


def _recovering_by(
    name: str, written: Callable[[Any], Any]
) -> Callable[[ActuarialFrame], StateGraph]:
    """Return a product whose claims recover at ``written`` of the clock; full grid."""

    def declared(af: ActuarialFrame) -> StateGraph:
        g = StateGraph(name, states=list(STATES))
        g.clock("disabled")
        g.probability("active", "disabled", af.inc)
        g.probability("active", "dead", af.q)
        g.probability("disabled", "active", written(g.time_in("disabled")))
        g.probability("disabled", "dead", af.q * 3.0)
        return g

    return declared


def _recovery_rate(by_count: Callable[[int], float]) -> Rate:
    """Return the referee's rate: recovery ``by_count`` on the clock, else pooled."""

    def rate(
        row: Row, move: tuple[str, str], t: int, d: int | None, e: int | None
    ) -> float:
        if move != ("disabled", "active"):
            return _pooled_rate(row, move, t, d, e)
        assert d is not None
        return by_count(d)

    return rate


POOLED = Product(_pooled, {"disabled": 3}, _pooled_rate)
FULL_GRID = Product(_full_grid, {"disabled": None}, _full_grid_rate)
FORCES = Product(_forces, {}, _forces_rate)
SELECTED = Product(_select, {"disabled": None}, _select_rate)
FLAG_KEYS = Product(_flag_keys, {"disabled": None}, _flag_keys_rate)
# A set, a mapping and bands written into a clocked rate: each list is the
# operation's own, for every period alike, and not a value per period.
A_SET = Product(
    _recovering_by(
        "di_a_set",
        lambda on_claim: when(on_claim.is_in([0, 3])).then(0.08).otherwise(0.04),
    ),
    {"disabled": None},
    _recovery_rate(lambda d: 0.08 if d in (0, 3) else 0.04),
)
A_MAPPING = Product(
    _recovering_by(
        "di_a_mapping",
        lambda on_claim: on_claim.replace({0: 3, 1: 2}) * 0.02,
    ),
    {"disabled": None},
    _recovery_rate(lambda d: {0: 3, 1: 2}.get(d, d) * 0.02),
)
BANDS = Product(
    _recovering_by(
        "di_bands",
        lambda on_claim: (
            when(on_claim.cut([1], labels=["early", "late"]) == "early")
            .then(0.08)
            .otherwise(0.04)
        ),
    ),
    {"disabled": None},
    _recovery_rate(lambda d: 0.08 if d <= 1 else 0.04),
)


# --- the cases ----------------------------------------------------------------


def _hand(
    product: Product, row: Row, *, state: str, given: str, seed: int
) -> list[float]:
    model = RefModel(
        states=STATES,
        clocks=product.clocks,
        edges=MOVES,
        prob=lambda move, t, d, e: product.rate(row, move, t, d, e),
        horizon=PERIODS,
        v=lambda _t: 1.0,
    )
    return solve(model, given, seed).occupancy[state]


def _held(answers: list[list[float]], hand: list[list[float]]) -> bool:
    return len(answers) == len(hand) and all(
        len(got) == len(want)
        and all(
            abs(x - y) <= HAND * max(1.0, abs(y))
            for x, y in zip(got, want, strict=True)
        )
        for got, want in zip(answers, hand, strict=True)
    )


def _a_negative_zero(answers: list[list[float]]) -> bool:
    return any(v == 0.0 and math.copysign(1.0, v) < 0 for row in answers for v in row)


def value_case(  # noqa: PLR0913 -- the case's parts, each named
    identifier: str,
    product: Product,
    inputs: Inputs,
    *,
    state: str,
    given: str | None = None,
    seeds: Callable[[ActuarialFrame], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return one value case, refusing to write it where the producer disagrees.

    Raises:
        ValueError: If the producer's type or values differ from the referee's,
            or hold a negative zero.

    """
    frame = _frame(inputs)
    g = product.declare(frame)
    valuation = {} if seeds is None else seeds(frame)
    frame.answer = g.occupancy(frame, state=state, given=given, **valuation)
    collected = frame.collect()
    answers = collected["answer"].to_list()
    document = json.loads(GraphExporter(frame).export(collected, profile="executable"))
    node = next(n for n in document["nodes"] if n["column"] == "answer")
    (parent,) = [n for n in document["nodes"] if n["kind"] == "state_graph"]
    start = given or STATES[0]
    hand = [
        _hand(
            product,
            row,
            state=state,
            given=start,
            seed=int(row.get("months_on_claim", 0)),
        )
        for row in _rows(inputs)
    ]
    if node["dtype"] != "list[f64]" or not _held(answers, hand):
        msg = (
            f"{identifier}: the producer answers {node['dtype']} {answers!r}; "
            f"the referee {hand!r}"
        )
        raise ValueError(msg)
    if _a_negative_zero(answers):
        msg = f"{identifier}: the producer writes -0.0 in {answers!r}"
        raise ValueError(msg)
    read = set(node["reads_assumptions"]) | set(parent["reads_assumptions"])
    written = {
        **{
            name: {"dtype": kind, "values": values}
            for name, (kind, values) in inputs.items()
        },
        "num_proj_months": {
            "dtype": "i64",
            "values": collected["num_proj_months"].to_list(),
        },
    }
    case: dict[str, Any] = {
        "id": identifier,
        "covers": ["state_graph.occupancy"],
        "structural_covers": ["state_graph"],
        "inputs": written,
        "expr": node["expr"],
        "producer_check": True,
        "case_kind": "value",
        "expected": {"dtype": "list[f64]", "values": answers},
        "comparison": dict(COMPARISON),
        "compilations": {node["expr"]["attrs"]["fingerprint"]: parent["state_graph"]},
        "producer_setup": dict(SETUP),
    }
    if read:
        case["assumptions"] = [
            _as_published(e) for e in document["assumptions"] if e["name"] in read
        ]
    reads_a_table = any(e["kind"] == "table" for e in case.get("assumptions", []))
    if not reads_a_table and (
        state_graph_fingerprint(parent["state_graph"])
        != node["expr"]["attrs"]["fingerprint"]
    ):
        msg = (
            f"{identifier}: the payload's own form does not reach the call's "
            "fingerprint"
        )
        raise ValueError(msg)
    return case


def _as_published(entry: dict[str, Any]) -> dict[str, Any]:
    """Return an assumption as a case carries it.

    A table travels as the record writes it, found by its ``fingerprint``. A
    schedule and a curve travel as every bundle writes them, the recipe under
    the ``source_sha`` a call's attribute names.
    """
    if entry["kind"] not in {"schedule", "curve"}:
        return entry
    return {
        "kind": entry["kind"],
        "payload": entry["payload"],
        "source_sha": entry["fingerprint"],
    }


def refusal_case(of: dict[str, Any]) -> dict[str, Any]:
    """Return the one-value rule's case: a running total in a clocked rate.

    The product is ``of``'s with the rate on 'disabled' -> 'dead' a running
    total of ``inc``. No declaration can hold it, so the payload is ``of``'s
    with that one tree replaced, its fingerprint read off the payload's form.

    Raises:
        ValueError: If the producer declares the product, or refuses it in other
            words, or the reader does not refuse it with the published code.

    """
    frame = _frame(_book(2))
    try:
        g = StateGraph("di", states=list(STATES))
        g.clock("disabled", ultimate_after=3)
        g.probability("disabled", "dead", frame.inc.cum_sum())
    except ValidationError as refused:
        if not re.search(OUT_OF_THE_CELL, str(refused)):
            msg = f"the producer refuses a running total in other words: {refused}"
            raise ValueError(msg) from refused
    else:
        msg = "the producer declares a running total in a clocked rate"
        raise ValueError(msg)
    running = op_node_to_json(frame.inc.cum_sum()._node)  # noqa: SLF001 -- the tree written
    case = copy.deepcopy(of)
    (payload,) = case["compilations"].values()
    for move in payload["transitions"]:
        if (move["from"], move["to"]) == ("disabled", "dead"):
            move["probability"] = running
    fingerprint = state_graph_fingerprint(payload)
    case["compilations"] = {fingerprint: payload}
    case["expr"]["attrs"]["fingerprint"] = fingerprint
    case["id"] = "state_graph-occupancy-a-running-total-in-a-clocked-rate-refuses"
    case["case_kind"] = "portable-domain-refusal"
    case["refusal"] = READER_CODE
    case["producer_message"] = OUT_OF_THE_CELL
    del case["expected"], case["comparison"]
    return case


def payload_change_case(of: dict[str, Any]) -> dict[str, Any]:
    """Return ``of`` with one rate edited and the key its payload is filed under kept.

    The ``'disabled' -> 'dead'`` rate's multiplier moves from 3.0 to 3.5, so
    the payload no longer hashes to the fingerprint the call names, and the
    reader refuses it before a life is read.
    """
    case = copy.deepcopy(of)
    (payload,) = case["compilations"].values()
    (move,) = [
        move
        for move in payload["transitions"]
        if (move["from"], move["to"]) == ("disabled", "dead")
    ]
    move["probability"]["right"] = {"op": "lit", "value": 3.5}
    case["id"] = "state-graph-payload-change"
    case["case_kind"] = "integrity-mutation"
    case["producer_check"] = False
    case["refusal"] = PAYLOAD_IDENTITY_CODE
    del case["expected"], case["comparison"]
    return case


def _seeded(frame: ActuarialFrame) -> dict[str, Any]:
    """Return the seeds of a claim open at valuation: months and age at claim."""
    return {
        "time_in": frame.months_on_claim,
        "entry": {"age_at_claim": frame.age_at_claim},
    }


def occupancy_cases() -> list[dict[str, Any]]:
    """Return the ten cases of ``state-graph.json``."""
    pooled = value_case(
        "state_graph-occupancy-pooled-at-a-rung-its-rate-proves",
        POOLED,
        _book(2),
        state="disabled",
    )
    open_claims = {
        **_book(2),
        "months_on_claim": ("i64", [0, 4]),
        "age_at_claim": ("f64", [39.5, 45.0]),
    }
    selected = {
        **_book(2),
        "whole_age": ("list[i64]", [[40] * (PERIODS + 1), [41] * (PERIODS + 1)]),
    }
    flagged = {**_book(2), "smoker": ("bool", [True, False])}
    empty: Inputs = {name: (dtype, []) for name, (dtype, _) in _book(1).items()}
    cases = [
        pooled,
        value_case(
            "state_graph-occupancy-claims-open-at-valuation",
            FULL_GRID,
            open_claims,
            state="disabled",
            given="disabled",
            seeds=_seeded,
        ),
        value_case(
            "state_graph-occupancy-annual-forces-on-a-monthly-axis",
            FORCES,
            _book(2),
            state="dead",
        ),
        value_case(
            "state_graph-occupancy-a-select-table-on-the-cells",
            SELECTED,
            selected,
            state="disabled",
        ),
        value_case(
            "state_graph-occupancy-flag-keys-written-as-their-numbers",
            FLAG_KEYS,
            flagged,
            state="disabled",
        ),
        value_case(
            "state_graph-occupancy-a-set-of-months-on-the-clock",
            A_SET,
            _book(2),
            state="disabled",
        ),
        value_case(
            "state_graph-occupancy-a-mapping-of-months-on-the-clock",
            A_MAPPING,
            _book(2),
            state="disabled",
        ),
        value_case(
            "state_graph-occupancy-bands-of-months-on-the-clock",
            BANDS,
            _book(2),
            state="disabled",
        ),
        value_case(
            "empty-portfolio-state_graph.occupancy",
            POOLED,
            empty,
            state="disabled",
        ),
    ]
    return [*cases, refusal_case(pooled)]


def window_cases() -> list[dict[str, Any]]:
    """Return the perturbation pair of ``windows.json``: one rate moved at period 2.

    The parent's reads state ``{first, last}``, so the window covers every
    period: the other policy must not move, and something must.

    Raises:
        ValueError: If the other policy's answer moves, or nothing does.

    """
    base_inputs = _book(2)
    base = value_case(
        "window-state_graph-occupancy", FULL_GRID, base_inputs, state="disabled"
    )
    moved_inputs = copy.deepcopy(base_inputs)
    moved_inputs["inc"][1][0][2] = 0.05
    moved = value_case(
        "window-state_graph-occupancy-moved", FULL_GRID, moved_inputs, state="disabled"
    )
    was, now = base["expected"]["values"], moved["expected"]["values"]
    if was[1] != now[1] or was[0] == now[0]:
        msg = f"the moved rate moved {now!r} from {was!r} outside policy 0, or nothing"
        raise ValueError(msg)
    moved["perturbation"] = {
        "of": base["id"],
        "operand": "inc",
        "policy": 0,
        "period": 2,
        "window": {"periods": {"from": "first", "to": "last"}},
    }
    return [base, moved]


def _write(path: Path, added: list[dict[str, Any]]) -> None:
    """Write ``added`` into the bundle: a case by id where it stands, a new one last."""
    bundle = (
        json.loads(path.read_text("utf-8"))
        if path.exists()
        else {**ENVELOPE, "cases": []}
    )
    by_id = {case["id"]: case for case in added}
    kept = [by_id.pop(case["id"], case) for case in bundle["cases"]]
    bundle["cases"] = kept + list(by_id.values())
    path.write_text(json.dumps(bundle, indent=2, allow_nan=False) + "\n", "utf-8")


def main() -> None:
    """Replace these cases in their bundles, each checked against the reader first."""
    cases, windows = occupancy_cases(), window_cases()
    integrity = [payload_change_case(cases[0])]
    for case in [*cases, *windows, *integrity]:
        failures = verify(case)
        if failures:
            msg = f"{case['id']}: the reference reader disagrees: {failures}"
            raise ValueError(msg)
    _write(BUNDLE, cases)
    _write(WINDOWS, windows)
    _write(INTEGRITY, integrity)
    for case in [*cases, *windows, *integrity]:
        said = case.get("refusal") or json.dumps(case["expected"]["values"])[:80]
        print(case["id"], "->", said)  # noqa: T201


if __name__ == "__main__":
    main()
