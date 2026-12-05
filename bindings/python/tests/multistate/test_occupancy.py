# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The expected lives in a state, valued on a frame through ``g.occupancy``.

A model writes ``af.on_claim = g.occupancy(af, state="disabled")``. The frame
folds the product once per valuation -- where the lives start, and the seeds
of a claim already open -- and every line reading that valuation reads the one
fold. The calculation graph records the product once, as a ``state_graph``
node, and each line that reads it as a column reading that node. These tests
hold the values to hand figures, the record to that shape, and every door a
book runs through -- ``collect()``, the two batch runners and ``gspio
audit export`` -- to an answer. The JAX engine's refusal by name is held in
``engines/jax/tests/test_state_graph_refused.py``, where that engine is
installed.
"""

from __future__ import annotations

import ast
import datetime
import json
import subprocess
import sys
import textwrap
from typing import TYPE_CHECKING

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio._canonical import short_fingerprint
from gaspatchio._semantic.ir import Call
from gaspatchio.cli import app
from gaspatchio.errors import ValidationError
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.lowering import artefacts
from gaspatchio.frame.lowering.rules.state_graph import _lower_occupancy
from gaspatchio.frame.lowering.state_graph_spec import (
    STATE_GRAPH_PREFIX,
    valuation_of,
)
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import compile_product
from gaspatchio.scenarios import PeriodSum, run_aggregated, run_to_parquet
from tests.multistate.referee import RefModel, solve
from tests.multistate.test_fold_plan import TOL, gap

if TYPE_CHECKING:
    from pathlib import Path

START = datetime.date(2025, 1, 31)
PERIODS = 3
STATES = ("active", "disabled", "dead")
# Dyadic rates, so every hand figure below is exact in binary and the fold's
# answer is held to it bit for bit.
BOOK = pl.DataFrame(
    {
        "policy_id": [1, 2, 3],
        "inception": [0.125, 0.0625, 0.25],
        "death": [0.0625, 0.03125, 0.125],
        "months_on_claim": [1, 0, 2],
    }
)
MODEL_SRC = """
import datetime

from gaspatchio import ActuarialFrame
from gaspatchio.multistate import StateGraph


def main(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    af.on_claim = g.occupancy(af, state="disabled")
    return af
"""


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def _projected(book: pl.DataFrame = BOOK) -> ActuarialFrame:
    return ActuarialFrame(book).projection.set(
        start_date=START, n_periods=PERIODS, frequency="monthly"
    )


def _unclocked(af: ActuarialFrame) -> StateGraph:
    """Income protection with no clock: a claim ends at 25% a month."""
    g = StateGraph("ip", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    return g


def _clocked(af: ActuarialFrame) -> StateGraph:
    """Return it with claims ending at 50% a month for two months on claim, then 25%."""
    g = StateGraph("ip", states=list(STATES))
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", when(on_claim < 2).then(0.5).otherwise(0.25))
    return g


def _lives_on_claim(inception: float, death: float) -> list[float]:
    """Return ``_unclocked``'s hand figures.

    a(t+1) = a(t)(1-i-k) and d(t+1) = 0.75d(t) + i a(t).
    """
    active, disabled = 1.0, 0.0
    lives = [disabled]
    for _ in range(PERIODS):
        active, disabled = (
            active * (1 - inception - death),
            disabled * 0.75 + active * inception,
        )
        lives.append(disabled)
    return lives


def _referee(row: dict[str, float]) -> RefModel:
    """``_clocked`` for one policy, as the per-cell referee reads it."""

    def prob(edge: tuple[str, str], _t: int, d: int | None, _e: int | None) -> float:
        if edge == ("active", "disabled"):
            return row["inception"]
        if edge == ("active", "dead"):
            return row["death"]
        assert d is not None
        return 0.5 if d < 2 else 0.25

    return RefModel(
        states=STATES,
        clocks={"disabled": None},
        edges=(("active", "disabled"), ("active", "dead"), ("disabled", "dead")),
        prob=prob,
        horizon=PERIODS,
        v=lambda _t: 1.0,
    )


def _column(af: ActuarialFrame, name: str) -> list[list[float]]:
    return af.collect().sort("policy_id")[name].to_list()


# --- the value ---------------------------------------------------------------


def _docstring_example() -> tuple[str, str, list[float]]:
    """Return the first ``::`` block of ``StateGraph.occupancy``'s docstring.

    As code to run, the column it assigns, and the answer its closing comment
    states for that column, so the docstring is held to what it prints.
    """
    doc = StateGraph.occupancy.__doc__
    assert doc is not None
    lines = doc.splitlines()
    opens = next(i for i, line in enumerate(lines) if line.rstrip().endswith("::"))
    indent = len(lines[opens]) - len(lines[opens].lstrip())
    block: list[str] = []
    for line in lines[opens + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        block.append(line)
    code = textwrap.dedent("\n".join(block)).strip()
    stated = code.splitlines()[-1]
    assert stated.startswith("# ")
    column, _, answer = stated.removeprefix("# ").partition(": ")
    return code, column, ast.literal_eval(answer)


def test_the_docstring_s_example_answers_what_it_states() -> None:
    """The example in ``StateGraph.occupancy``'s docstring, run as written there."""
    code, column, stated = _docstring_example()
    af = ActuarialFrame({"policy_id": [1], "inception": [0.125], "death": [0.0625]})
    scope: dict[str, object] = {
        "af": af,
        "datetime": datetime,
        "StateGraph": StateGraph,
    }

    exec(code, scope)  # noqa: S102 -- the docstring's own example, run as written

    valued = scope["af"]
    assert isinstance(valued, ActuarialFrame)
    assert valued.collect()[column].to_list() == [stated]
    assert stated == [0.0, 0.125, 0.1953125, 0.22900390625]


def test_a_column_passed_where_the_frame_goes_is_refused_by_af() -> None:
    af = _projected()

    with pytest.raises(ValidationError, match=r"af= was given a column") as refused:
        _unclocked(af).occupancy(af.inception, state="disabled")  # type: ignore[arg-type]

    assert refused.value.context.parameter_name == "af"
    assert "_df" not in str(refused.value)


@pytest.mark.parametrize(
    ("given", "said"), [(None, "None"), (3, "an int"), ("af", "a str")]
)
def test_something_else_passed_as_af_is_named_in_plain_words(
    given: object, said: str
) -> None:
    af = _projected()

    with pytest.raises(ValidationError, match="af= was given") as refused:
        _unclocked(af).occupancy(given, state="disabled")  # type: ignore[arg-type]

    assert f"and af= was given {said}. Pass the projected frame" in str(refused.value)


def test_the_lives_in_a_state_are_the_hand_figures_policy_by_policy() -> None:
    af = _projected()
    af.on_claim = _unclocked(af).occupancy(af, state="disabled")

    assert _column(af, "on_claim") == [
        _lives_on_claim(i, k)
        for i, k in zip(BOOK["inception"], BOOK["death"], strict=True)
    ]


def test_the_first_state_is_where_the_lives_start_unless_given_names_another() -> None:
    af = _projected()
    g = _unclocked(af)
    af.active = g.occupancy(af, state="active")
    af.from_claim = g.occupancy(af, state="disabled", given="disabled")

    assert [row[0] for row in _column(af, "active")] == [1.0, 1.0, 1.0]
    assert _column(af, "from_claim") == [[1.0, 0.75, 0.5625, 0.421875]] * 3


def test_a_state_the_product_does_not_declare_is_refused_with_the_near_one() -> None:
    af = _projected()
    g = _unclocked(af)

    with pytest.raises(
        ValidationError, match=r"did you mean state='disabled'"
    ) as refused:
        g.occupancy(af, state="disabld")

    message = str(refused.value)
    assert "'active', 'disabled', 'dead'" in message
    assert refused.value.context.parameter_name == "state"
    assert "__" not in message


def test_a_state_that_is_not_text_is_refused_by_its_argument() -> None:
    af = _projected()

    with pytest.raises(ValidationError) as refused:
        _unclocked(af).occupancy(af, state=1)  # type: ignore[arg-type]

    assert refused.value.context.parameter_name == "state"


def _first(af: ActuarialFrame) -> StateGraph:
    """``_unclocked`` under a name of its own, the product another one reads."""
    g = StateGraph("first", states=list(STATES))
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    return g


@pytest.mark.parametrize("written", ["a gaspatchio read", "a raw Polars chain"])
def test_a_rate_reading_another_product_s_lives_inline_is_refused_with_the_column(
    written: str,
) -> None:
    """A product's rates read columns; another product's lives are a valuation.

    Read inline, the lives would be a fold inside a fold, and the second
    product's fingerprint would hold the first's valuation as if it were a
    column. The refusal says to assign them to a column first.
    """
    af = _projected()
    lives = _first(af).occupancy(af, state="disabled")
    rate = (
        lives * 0.5
        if written == "a gaspatchio read"
        else lives.polars_native().list.eval(pl.element() * 0.5)
    )
    g = StateGraph("second", states=["in", "out"])

    with pytest.raises(ValidationError) as refused:
        g.probability("in", "out", rate)

    message = str(refused.value)
    assert message.startswith(
        "the rate on the edge 'in' -> 'out' reads the lives StateGraph 'first' "
        "values; assign them to a column first -- af.first_"
    ), message
    assert "and read that column in the rate on the edge 'in' -> 'out'" in message
    assert STATE_GRAPH_PREFIX not in message, message
    assert "__" not in message, message


def test_another_product_s_lives_read_through_a_column_answer_the_hand_figures() -> (
    None
):
    """The move the refusal names: the first product's lives, then a rate on them.

    Half the first product's lives on claim leave 'in' each month, read at the
    start of the month: in(t + 1) = in(t)(1 - 0.5 d(t)).
    """
    af = _projected()
    af.first_disabled = _first(af).occupancy(af, state="disabled")
    g = StateGraph("second", states=["in", "out"])
    g.probability("in", "out", af.first_disabled * 0.5)
    af.out = g.occupancy(af, state="out")

    for row, got in zip(
        BOOK.sort("policy_id").to_dicts(), _column(af, "out"), strict=True
    ):
        on_claim = _lives_on_claim(row["inception"], row["death"])
        staying, want = 1.0, [0.0]
        for t in range(PERIODS):
            staying *= 1 - 0.5 * on_claim[t]
            want.append(1 - staying)
        assert gap(got, want) <= TOL, row["policy_id"]
    # Policy 1 by hand: its lives on claim are 0, 0.125, 0.1953125.
    assert _column(af, "out")[0] == [0.0, 0.0, 0.0625, 0.154052734375]


@pytest.mark.parametrize("key", ["state", "given"])
def test_a_record_naming_a_state_the_product_lacks_is_refused_by_the_rule(
    key: str,
) -> None:
    """A call edited by hand reaches the lowering; it names the product's states."""
    af = _projected()
    written = _unclocked(af).occupancy(af, state="disabled")._node  # noqa: SLF001
    assert isinstance(written, Call)
    edited = Call(
        written.name,
        written.args,
        tuple((k, "retired" if k == key else v) for k, v in written.attrs),
    )

    with pytest.raises(ValueError, match=rf"{key}='retired'") as refused:
        _lower_occupancy(edited, None)

    message = str(refused.value)
    assert "StateGraph 'ip'" in message
    assert "'active', 'disabled', 'dead'" in message
    assert "__" not in message


# --- one product, two states, two valuations, one model ----------------------


def test_one_product_read_two_ways_is_one_node_and_one_fold_per_valuation() -> None:
    """Active lives and the lives on claim from them; claims open at valuation.

    Two valuations on one frame -- lives starting active, and the same policies
    as claims already ``months_on_claim`` months old -- are two folds; the two
    states read from the first share its fold. The record holds the product
    once, and each of the three lines as a column reading it.
    """
    af = _projected()
    g = _clocked(af)
    af.active = g.occupancy(af, state="active")
    af.on_claim = g.occupancy(af, state="disabled")
    af.open_claims = g.occupancy(
        af, state="disabled", given="disabled", time_in=af.months_on_claim
    )

    rows = BOOK.sort("policy_id").to_dicts()
    for column, given, state in (
        ("active", "active", "active"),
        ("on_claim", "active", "disabled"),
        ("open_claims", "disabled", "disabled"),
    ):
        for row, got in zip(rows, _column(af, column), strict=True):
            seed = row["months_on_claim"] if given == "disabled" else 0
            want = solve(_referee(row), given, seed).occupancy[state]
            assert gap(got, want) <= TOL, (column, row["policy_id"])

    folds = {
        valuation_of(name)
        for name in af._df.collect_schema().names()  # noqa: SLF001 -- the frame's plan
        if name.startswith(STATE_GRAPH_PREFIX)
    }
    assert len(folds) == 2, folds
    assert None not in folds, folds

    document = json.loads(GraphExporter(af).export(profile="executable"))
    parents = [node for node in document["nodes"] if node["kind"] == "state_graph"]
    assert len(parents) == 1
    (parent,) = parents
    assert parent["id"] == f"state_graph:{short_fingerprint(g.fingerprint())}"
    for column in ("active", "on_claim", "open_claims"):
        (node,) = [n for n in document["nodes"] if n["column"] == column]
        assert parent["id"] in node["reads"], column
        assert node["extracts"]["compilation"] == parent["id"], column
    assert validate_artifact(json.dumps(document), deep=True).ok


def test_the_product_s_node_does_not_move_when_its_lines_are_reordered() -> None:
    """Declare the same moves in another order: one fingerprint, node and answer."""
    af = _projected()
    g = _clocked(af)
    af.on_claim = g.occupancy(af, state="disabled")

    again = _projected()
    h = StateGraph("ip", states=list(STATES))
    h.clock("disabled")
    on_claim = h.time_in("disabled")
    h.probability("disabled", "dead", when(on_claim < 2).then(0.5).otherwise(0.25))
    h.probability("active", "dead", again.death)
    h.probability("active", "disabled", again.inception)
    again.on_claim = h.occupancy(again, state="disabled")

    assert h.fingerprint() == g.fingerprint()
    assert _column(again, "on_claim") == _column(af, "on_claim")
    parents = [
        [
            n
            for n in json.loads(GraphExporter(frame).export())["nodes"]
            if n["kind"] == "state_graph"
        ]
        for frame in (af, again)
    ]
    assert [[n["id"] for n in held] for held in parents] == [[parents[0][0]["id"]]] * 2
    # Each declaration writes its moves in the fingerprint's order on its own,
    # so neither payload depends on which declaration was valued first.
    canonical = [
        {"from": "active", "to": "dead"},
        {"from": "active", "to": "disabled"},
        {"from": "disabled", "to": "dead"},
    ]
    for declared in (g, h):
        written = compile_product(declared).product["transitions"]
        assert [{"from": t["from"], "to": t["to"]} for t in written] == canonical
    assert parents[0][0]["state_graph"] == parents[1][0]["state_graph"]


# One product declared two ways: the values fixed on entry to a claim, and the
# moves, in two line orders. Valued as open claims passing both values at
# entry, in a process of its own or after the other in one.
_TWO_ORDERS = """
import datetime
import json
import sys

import polars as pl

from gaspatchio import ActuarialFrame, when
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.multistate import StateGraph

BOOK = pl.DataFrame(
    {
        "policy_id": [1, 2],
        "inception": [0.125, 0.0625],
        "death": [0.0625, 0.03125],
        "months_on_claim": [1, 0],
        "age_at_claim": [40.0, 50.0],
        "waiting": [1.0, 2.0],
    }
)


def model(order):
    af = ActuarialFrame(BOOK).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    if order == "A":
        wait = g.at_entry("disabled", af.waiting, name="wait")
        age = g.at_entry("disabled", af.age_at_claim, name="age")
        g.probability("active", "dead", af.death)
        g.probability("active", "disabled", af.inception)
    else:
        age = g.at_entry("disabled", af.age_at_claim, name="age")
        wait = g.at_entry("disabled", af.waiting, name="wait")
        g.probability("active", "disabled", af.inception)
        g.probability("active", "dead", af.death)
    g.probability(
        "disabled",
        "dead",
        when(on_claim < wait)
        .then(0.5)
        .otherwise(when(age > 45.0).then(0.25).otherwise(0.125)),
    )
    af.open_claims = g.occupancy(
        af,
        state="disabled",
        given="disabled",
        time_in=af.months_on_claim,
        entry={"age": af.age_at_claim, "wait": af.waiting},
    )
    return af


answers = {}
for order in sys.argv[1:]:
    af = model(order)
    values = af.collect()["open_claims"].to_list()
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    (product,) = [n for n in document["nodes"] if n["kind"] == "state_graph"]
    (claims,) = [n for n in document["nodes"] if n["column"] == "open_claims"]
    answers[order] = {
        "graph": document["graph_fingerprint"],
        "formulas": document["formulas_fingerprint"],
        "payload": json.dumps(product["state_graph"]),
        "seeds": [arg.get("name") for arg in claims["expr"]["args"]],
        "values": values,
    }
print(json.dumps(answers))
"""


def _valued_in_one_process(*orders: str) -> dict[str, dict[str, object]]:
    """Return each order's export, every order valued in one fresh process."""
    ran = subprocess.run(  # noqa: S603 -- this interpreter, a script of the test's own
        [sys.executable, "-I", "-c", _TWO_ORDERS, *orders],
        capture_output=True,
        text=True,
        check=True,
        timeout=300,
    )
    answers: dict[str, dict[str, object]] = json.loads(ran.stdout.splitlines()[-1])
    return answers


def test_one_product_declared_in_two_line_orders_exports_one_identity() -> None:
    """Swap the values at entry, and the moves: one export, whatever ran first.

    Each declaration, valued alone in a process of its own, exports the same
    graph and formulas fingerprints and the same payload, and so does each
    valued after the other in one process. The seeds ride in the order the
    payload writes the values at entry, which is by name.
    """
    alone = {order: _valued_in_one_process(order)[order] for order in ("A", "B")}
    a_then_b = _valued_in_one_process("A", "B")
    b_then_a = _valued_in_one_process("B", "A")

    exports = [alone["A"], alone["B"], *a_then_b.values(), *b_then_a.values()]
    for export in exports:
        assert export == alone["A"], export
    payload = json.loads(str(alone["A"]["payload"]))
    assert [entry["name"] for entry in payload["entries"]] == ["age", "wait"]
    assert [(t["from"], t["to"]) for t in payload["transitions"]] == [
        ("active", "dead"),
        ("active", "disabled"),
        ("disabled", "dead"),
    ]
    assert alone["A"]["seeds"] == ["months_on_claim", "age_at_claim", "waiting"]
    # Policy 1 is a month on claim with a month's wait, aged 40 at claim: its
    # claim ends at 0.125 a month. Policy 2 waits two months at 0.5, then 0.25.
    assert alone["A"]["values"] == [
        [1.0, 0.875, 0.765625, 0.669921875],
        [1.0, 0.5, 0.25, 0.1875],
    ]


# --- every door a book runs through ------------------------------------------


def _model(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(start_date=START, n_periods=PERIODS, frequency="monthly")
    af.on_claim = _unclocked(af).occupancy(af, state="disabled")
    return af


def test_the_batch_runners_answer_the_whole_book_s_lives(tmp_path: Path) -> None:
    """One policy a batch, so each fold sees one row: the answer is the book's."""
    whole = _model(ActuarialFrame(BOOK)).collect().sort("policy_id")

    spilled = run_to_parquet(_model, BOOK, tmp_path / "spill", batch_size=1)
    assert spilled.n_batches == 3
    written = pl.read_parquet(tmp_path / "spill" / "*.parquet").sort("policy_id")
    assert written["on_claim"].to_list() == whole["on_claim"].to_list()

    folded = run_aggregated(
        _model,
        BOOK,
        aggregations=(PeriodSum("on_claim").alias("on_claim"),),
        batch_size=1,
    )
    totals = [
        sum(lives[t] for lives in whole["on_claim"].to_list())
        for t in range(PERIODS + 1)
    ]
    assert gap(folded.aggregations["on_claim"].tolist(), totals) <= TOL


def test_calc_graph_writes_the_product_and_its_line(tmp_path: Path) -> None:
    model_path = tmp_path / "model.py"
    model_path.write_text(MODEL_SRC)
    points_path = tmp_path / "model_points.parquet"
    BOOK.write_parquet(points_path)
    out = tmp_path / "graph.json"

    result = CliRunner().invoke(
        app, ["audit", "export", str(model_path), str(points_path), "-o", str(out)]
    )

    assert result.exit_code == 0, result.output
    kinds = [node["kind"] for node in json.loads(out.read_text())["nodes"]]
    assert kinds.count("state_graph") == 1
