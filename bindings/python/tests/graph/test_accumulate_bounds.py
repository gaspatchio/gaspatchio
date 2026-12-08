# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A floor and a cap on each period's state, recorded as their own identifier.

Section 11.1.43: ``accumulate(..., floor=, cap=)`` runs 11.1.20's recurrence and
then bounds each period's state by comparison -- a NaN step stays NaN, a NaN
bound leaves the value alone, ``-0.0`` against a floor of ``0.0`` keeps its
sign -- and the bounded value is what the next period opens with. A call that
sets neither records ``projection.accumulate`` byte for byte as 1.0.0 wrote it;
one that sets either records ``projection.accumulate_steps``.
"""

from __future__ import annotations

import json
import math
import random
from typing import Any

import numpy as np
import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio._semantic.ir import Call, Col, Lit
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.frame.graph.edges import Periods, ReadClaim, claim_over, classify_reads
from gaspatchio.frame.graph.graph_builder import fold
from gaspatchio.frame.graph.trace_voice import sentence_for

AGGREGATION = ("DIRECT", "AGGREGATION")


def _loop(  # noqa: PLR0913 -- the recurrence's own operands, as a sheet holds them
    initial: float,
    m: list[float],
    a: list[float],
    floor: list[float] | None,
    cap: list[float] | None,
    *,
    reverse: bool,
) -> list[float]:
    """Return the clause's answer, period by period in the sheet's order."""
    count = len(m)
    order = range(count - 1, -1, -1) if reverse else range(count)
    state, out = initial, [0.0] * count
    for t in order:
        state = state * m[t]
        state = state + a[t]
        if floor is not None and state < floor[t]:
            state = floor[t]
        if cap is not None and state > cap[t]:
            state = cap[t]
        out[t] = state
    return out


def _bits(rows: list[list[float]]) -> list[list[str]]:
    return [[float(x).hex() for x in row] for row in rows]


def _bounded(frame: dict[str, Any], **bounds: object) -> list[Any]:
    af = ActuarialFrame(frame)
    af.s = af.a.projection.accumulate(
        initial=frame.get("initial_value", 0.0),
        multiplier=af.m,
        addend=af.a,
        **bounds,  # type: ignore[arg-type]
    )
    return af.collect()["s"].to_list()


def test_the_clause_s_own_example_reads_the_bounded_value_next() -> None:
    frame = {"m": [[1.0, 1.0, 1.0]], "a": [[-30.0, -5.0, 7.0]], "initial_value": 10.0}
    assert _bounded(frame, floor=0.0) == [[0.0, 0.0, 7.0]]


def test_a_zeroized_reserve_rolled_back_is_one_line() -> None:
    af = ActuarialFrame({"cf": [[5.0, 1.0, -4.0], [-3.0]], "v": [[0.5] * 3, [0.5]]})
    af.reserve = af.cf.projection.accumulate(
        initial=0.0, multiplier=af.v, addend=af.cf, reverse=True, floor=0.0
    )
    assert af.collect()["reserve"].to_list() == [[5.5, 1.0, 0.0], [0.0]]


def test_a_cap_holds_the_value_and_the_next_period_opens_there() -> None:
    frame = {"m": [[1.0] * 3], "a": [[5.0] * 3], "initial_value": 90.0}
    assert _bounded(frame, cap=100.0) == [[95.0, 100.0, 100.0]]


@pytest.mark.parametrize("reverse", [False, True])
def test_a_random_book_matches_the_sheet_s_loop_to_the_bit(*, reverse: bool) -> None:
    rng = random.Random(20261207)  # noqa: S311 -- a reproducible book, not a secret
    lengths = [rng.randint(1, 60) for _ in range(200)]
    m = [[rng.choice([0.0, 0.97, 1.0, 1.013, 1.25]) for _ in range(n)] for n in lengths]
    a = [[rng.uniform(-50.0, 50.0) for _ in range(n)] for n in lengths]
    f = [[rng.uniform(-10.0, 0.0) for _ in range(n)] for n in lengths]
    c = [rng.uniform(20.0, 200.0) for _ in lengths]
    af = ActuarialFrame({"m": m, "a": a, "f": f, "c": c, "i": [5.0] * len(lengths)})
    af.s = af.a.projection.accumulate(
        initial=af.i,
        multiplier=af.m,
        addend=af.a,
        reverse=reverse,
        floor=af.f,
        cap=af.c,
    )
    got = af.collect()["s"].to_list()
    want = [
        _loop(5.0, m[k], a[k], f[k], [c[k]] * lengths[k], reverse=reverse)
        for k in range(len(lengths))
    ]
    assert _bits(got) == _bits(want)


def test_no_bound_is_the_plain_recurrence_byte_for_byte() -> None:
    """A call that sets neither keeps 1.0.0's record and its digest."""
    af = ActuarialFrame({"m": [[1.1, 1.1]], "a": [[1.0, 1.0]]})
    af.s = af.a.projection.accumulate(initial=1.0, multiplier=af.m, addend=af.a)
    tree = fold(af).op_trees["s@1"]
    assert tree == Call(
        "projection.accumulate",
        (Lit(1.0), Col("m"), Col("a")),
        (("reverse", False),),
    )


def test_a_bound_records_the_stepped_identifier_with_its_steps() -> None:
    af = ActuarialFrame({"m": [[1.1, 1.1]], "a": [[1.0, 1.0]], "c": [9.0]})
    af.floored = af.a.projection.accumulate(
        initial=1.0, multiplier=af.m, addend=af.a, floor=0.0
    )
    af.both = af.a.projection.accumulate(
        initial=1.0, multiplier=af.m, addend=af.a, floor=0.0, cap=af.c, reverse=True
    )
    trees = fold(af).op_trees
    assert trees["floored@1"] == Call(
        "projection.accumulate_steps",
        (Lit(1.0), Col("m"), Col("a"), Lit(0.0)),
        (("reverse", False), ("steps", "multiply add floor")),
    )
    assert trees["both@1"] == Call(
        "projection.accumulate_steps",
        (Lit(1.0), Col("m"), Col("a"), Lit(0.0), Col("c")),
        (("reverse", True), ("steps", "multiply add floor cap")),
    )
    nodes = {
        node["id"]: node for node in json.loads(GraphExporter(af).export())["nodes"]
    }
    assert nodes["both@1"]["tier"] == "core"


def test_nan_and_negative_zero_are_compared_not_maximised() -> None:
    af = ActuarialFrame(
        {
            "m": [[1.0], [1.0], [1.0]],
            "a": [[-0.0], [math.nan], [-3.0]],
            "f": [[0.0], [0.0], [math.nan]],
            "i": [-0.0, 1.0, 0.0],
        }
    )
    af.s = af.a.projection.accumulate(
        initial=af.i, multiplier=af.m, addend=af.a, floor=af.f
    )
    first, second, third = af.collect()["s"].to_list()
    assert first[0] == 0.0
    assert math.copysign(1.0, first[0]) == -1.0
    assert math.isnan(second[0])
    assert third == [-3.0]


def test_a_null_bound_loses_that_period_and_every_later_one() -> None:
    af = ActuarialFrame({"m": [[1.0] * 3], "a": [[1.0] * 3], "f": [[0.0, None, 0.0]]})
    af.s = af.a.projection.accumulate(
        initial=1.0, multiplier=af.m, addend=af.a, floor=af.f
    )
    assert af.collect()["s"].to_list() == [[2.0, None, None]]


def test_a_floor_given_per_policy_runs_along_that_policy_s_periods() -> None:
    af = ActuarialFrame(
        {"m": [[1.0, 1.0], [1.0, 1.0]], "a": [[-5.0, -5.0]] * 2, "f": [0.0, -100.0]}
    )
    af.s = af.a.projection.accumulate(
        initial=0.0, multiplier=af.m, addend=af.a, floor=af.f
    )
    assert af.collect()["s"].to_list() == [[0.0, 0.0], [-5.0, -10.0]]


def test_two_written_bounds_with_nothing_between_them_are_refused_at_the_call() -> None:
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]]})
    with pytest.raises(ValueError, match=r"the floor is above the cap"):
        af.a.projection.accumulate(
            initial=0.0, multiplier=af.m, addend=af.a, floor=5.0, cap=4.0
        )


def test_a_floor_above_its_cap_in_the_data_is_refused_naming_both() -> None:
    af = ActuarialFrame(
        {"m": [[1.0, 1.0]], "a": [[1.0, 1.0]], "f": [[0.0, 5.0]], "c": [4.0]}
    )
    af.s = af.a.projection.accumulate(
        initial=0.0, multiplier=af.m, addend=af.a, floor=af.f, cap=af.c
    )
    with pytest.raises(Exception, match=r"'f' is 5 and 'c' is 4 at period 1"):
        af.collect()


def test_a_bound_written_as_a_bare_string_is_refused() -> None:
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]]})
    with pytest.raises(TypeError, match=r"floor"):
        af.a.projection.accumulate(
            initial=0.0, multiplier=af.m, addend=af.a, floor="floor_col"
        )


def test_every_operand_after_the_opening_is_read_as_a_step_is() -> None:
    tree = Call(
        "projection.accumulate_steps",
        (Col("i"), Col("m"), Col("a"), Col("f")),
        (("reverse", True), ("steps", "multiply add floor")),
    )
    to_the_end = claim_over(AGGREGATION, (Periods(0, "last"),))
    assert classify_reads(tree) == {
        "i": ReadClaim(AGGREGATION),
        "m": to_the_end,
        "a": to_the_end,
        "f": to_the_end,
    }


def test_the_walk_through_names_the_steps() -> None:
    tree = Call(
        "projection.accumulate_steps",
        (Lit(0.0), Col("v"), Col("cf"), Lit(0.0)),
        (("reverse", True), ("steps", "multiply add floor")),
    )
    sentence = sentence_for(tree, None)
    assert "multiply add floor" in sentence


def test_a_stepped_node_with_steps_outside_the_grammar_is_refused_by_name() -> None:
    from gaspatchio.frame.lowering.polars import lower_polars

    tree = Call(
        "projection.accumulate_steps",
        (Lit(0.0), Lit(0.0), Col("m")),
        (("reverse", False), ("steps", "floor multiply")),
    )
    with pytest.raises(TypeError, match=r"11\.1\.43 states the steps"):
        lower_polars(tree, None)


def test_a_book_with_lists_of_another_length_in_one_policy_is_refused() -> None:
    af = ActuarialFrame(
        pl.DataFrame({"m": [[1.0, 1.0]], "a": [[1.0, 1.0]], "f": [[0.0]]})
    )
    af.s = af.a.projection.accumulate(
        initial=0.0, multiplier=af.m, addend=af.a, floor=af.f
    )
    with pytest.raises(Exception, match=r"floor"):
        af.collect()


@pytest.mark.parametrize("bound", ["floor", "cap"])
@pytest.mark.parametrize(
    ("values", "held"),
    [([True, False], "Boolean"), (["a", "b"], "String")],
    ids=["boolean", "text"],
)
def test_a_bound_read_from_a_column_that_is_not_a_number_is_refused_naming_it(
    bound: str, values: list[object], held: str
) -> None:
    """The same refusal the multiplier and addend get, naming the bound."""
    af = ActuarialFrame({"m": [[1.0], [1.0]], "a": [[1.0], [1.0]], "b": values})
    with pytest.raises(TypeError, match=rf"{bound}.*{held}|{held}.*{bound}"):
        af.s = af.a.projection.accumulate(
            initial=0.0, multiplier=af.m, addend=af.a, **{bound: af.b}
        )


_EDGES = [2**63 - 1, -(2**63)]


@pytest.mark.parametrize("edge", _EDGES, ids=["i64-max", "i64-min"])
@pytest.mark.parametrize("bound", ["floor", "cap"])
def test_a_whole_number_bound_no_double_names_is_refused_where_it_is_written(
    bound: str, edge: int
) -> None:
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]]})
    with pytest.raises(ValueError, match=r"outside \[-2\*\*53, 2\*\*53\]"):
        af.a.projection.accumulate(
            initial=0.0, multiplier=af.m, addend=af.a, **{bound: edge}
        )


@pytest.mark.parametrize("edge", _EDGES, ids=["i64-max", "i64-min"])
@pytest.mark.parametrize("bound", ["floor", "cap"])
def test_a_whole_number_column_bound_past_2_53_is_refused_when_the_plan_runs(
    bound: str, edge: int
) -> None:
    af = ActuarialFrame(
        pl.DataFrame(
            {"m": [[1.0]], "a": [[1.0]], "e": [edge]},
            schema={"m": pl.List(pl.Float64), "a": pl.List(pl.Float64), "e": pl.Int64},
        )
    )
    af.s = af.a.projection.accumulate(
        initial=0.0, multiplier=af.m, addend=af.a, **{bound: af.e}
    )
    with pytest.raises(Exception, match=r"outside \[-2\*\*53, 2\*\*53\]"):
        af.collect()


@pytest.mark.parametrize("bound", ["floor", "cap"])
def test_a_whole_number_bound_at_2_53_is_read_as_the_double_it_is(bound: str) -> None:
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]]})
    af.s = af.a.projection.accumulate(
        initial=0.0, multiplier=af.m, addend=af.a, **{bound: 2**53}
    )
    expected = 2.0**53 if bound == "floor" else 1.0
    assert af.collect()["s"].to_list() == [[expected]]


@pytest.mark.parametrize("engine", ["streaming", "in-memory"])
def test_under_reverse_a_floor_above_its_cap_names_the_policy_s_own_period_and_book_row(
    engine: str,
) -> None:
    """Period 2 of the policy at book row 4,001, not the reversed index or a batch row.

    The book is split into batches of 1,000 rows, so a row counted inside the
    kernel would be the batch's; the error report names the policy from the
    frame instead, and the kernel names the period in the policy's own order.
    """
    rows = 6_000
    bad = 4_001
    floors = [[0.0, 0.0, 0.0] for _ in range(rows)]
    floors[bad] = [0.0, 0.0, 5.0]
    book = pl.DataFrame(
        {
            "policy_id": [f"P{k:05d}" for k in range(rows)],
            "m": [[1.0, 1.0, 1.0]] * rows,
            "a": [[0.0, 0.0, 0.0]] * rows,
            "f": floors,
            "c": [4.0] * rows,
        }
    )
    with pl.Config(streaming_chunk_size=1_000):
        af = ActuarialFrame(book)
        af.s = af.a.projection.accumulate(
            initial=0.0,
            multiplier=af.m,
            addend=af.a,
            reverse=True,
            floor=af.f,
            cap=af.c,
        )
        with pytest.raises(pl.exceptions.ComputeError) as refused:
            af.collect(engine=engine)
    message = str(refused.value)
    assert "'f' is 5 and 'c' is 4 at period 2 of that policy" in message, message
    assert f"policy_id=P0{bad} (row {bad})" in message, message


@pytest.mark.parametrize(
    "value",
    [
        np.int64(2**53 + 1),
        np.int64(-(2**53) - 1),
        np.uint64(2**63),
        np.int64(2**63 - 1),
    ],
    ids=["int64-past", "int64-below", "uint64", "int64-max"],
)
@pytest.mark.parametrize("bound", ["floor", "cap"])
def test_a_numpy_whole_number_bound_no_double_names_is_refused(
    bound: str, value: np.integer
) -> None:
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]]})
    with pytest.raises(ValueError, match=r"outside \[-2\*\*53, 2\*\*53\]"):
        af.a.projection.accumulate(
            initial=0.0, multiplier=af.m, addend=af.a, **{bound: value}
        )


def test_the_zeroized_reserve_note_states_what_the_call_computes() -> None:
    """``multiplier=v, addend=cf`` is v * V[t+1] + cf, so the note says that."""
    from gaspatchio.accessors.projection import ProjectionColumnAccessor

    doc = " ".join((ProjectionColumnAccessor.accumulate.__doc__ or "").split())
    assert "MAX(0, v * V[t+1] + cf)" in doc
    assert "MAX(0, (V[t+1] + cf) * v)" not in doc


def test_a_policy_with_no_periods_is_not_blamed_for_another_s_bounds() -> None:
    """The kernel skips an empty run, so the error report must not name it."""
    book = pl.DataFrame(
        {
            "policy_id": ["P0", "P1"],
            "m": [[], [1.0]],
            "a": [[], [0.0]],
            "f": [5.0, 6.0],
            "c": [4.0, 4.0],
        },
        schema={
            "policy_id": pl.String,
            "m": pl.List(pl.Float64),
            "a": pl.List(pl.Float64),
            "f": pl.Float64,
            "c": pl.Float64,
        },
    )
    af = ActuarialFrame(book)
    af.s = af.a.projection.accumulate(
        initial=0.0, multiplier=af.m, addend=af.a, floor=af.f, cap=af.c
    )
    with pytest.raises(pl.exceptions.ComputeError) as refused:
        af.collect()
    message = str(refused.value)
    assert "policy_id=P1 (row 1)" in message, message
    assert "P0" not in message, message


def test_a_policy_past_the_report_s_row_cap_is_said_to_lie_past_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The search reads only the first rows; a refusal beyond them says so.

    The report's cap is lowered to 1,000 rows here so the book stays small;
    the bad cell sits at row 2,718, past it.
    """
    from gaspatchio.errors import boundary

    monkeypatch.setattr(boundary, "_REPLAY_MAX_ROWS", 1_000)
    rows = 3_000
    floors = [0.0] * rows
    floors[2_718] = 5.0
    book = pl.DataFrame(
        {
            "policy_id": [f"P{k:05d}" for k in range(rows)],
            "m": [[1.0, 1.0]] * rows,
            "a": [[0.0, 0.0]] * rows,
            "f": floors,
            "c": [4.0] * rows,
        }
    )
    af = ActuarialFrame(book)
    af.s = af.a.projection.accumulate(
        initial=0.0, multiplier=af.m, addend=af.a, floor=af.f, cap=af.c
    )
    with pytest.raises(pl.exceptions.ComputeError) as refused:
        af.collect()
    message = str(refused.value)
    assert "Policy:         past the first 1,000 rows" in message, message


def _crossed_book() -> pl.DataFrame:
    """Three policies under the report's head; A and C carry crossed bounds."""
    return pl.DataFrame(
        {
            "policy_id": ["A", "B", "C"],
            "keep": [0, 1, 1],
            "m": [[1.0]] * 3,
            "a": [[0.0]] * 3,
            "f": [5.0, 0.0, 7.0],
            "c": [4.0, 9.0, 6.0],
        }
    )


@pytest.mark.parametrize("engine", ["streaming", "in-memory"])
def test_a_small_book_filtered_after_the_bounds_claims_no_row_past_the_head(
    engine: str,
) -> None:
    """The reproduction: a filter after the call leaves the replay no frame.

    The replay reads the book's head and reproduces nothing, because the
    filter it replays drops the plan the failure ran in; the calculation is
    named from the plan alone. On a book of three rows the policy cannot lie
    past the first 10,000, so the report claims no such thing.
    """
    af = ActuarialFrame(_crossed_book())
    af.s = af.a.projection.accumulate(
        initial=0.0, multiplier=af.m, addend=af.a, floor=af.f, cap=af.c
    )
    af = af.filter(af.keep > 0)
    with pytest.raises(pl.exceptions.ComputeError) as refused:
        af.collect(engine=engine)
    message = str(refused.value)
    assert "floor above its cap in one policy" in message, message
    assert "past the first" not in message, message


def test_with_no_frame_beside_it_the_line_names_no_row_on_a_book_under_the_head() -> (
    None
):
    """The gate itself: no frame and a book within the head say nothing."""
    from gaspatchio.errors.policy_locator import policy_line

    error = pl.exceptions.ComputeError(
        "accumulate(): floor above its cap in one policy -- 'f' is 5 and 'c' is 4"
    )
    assert policy_line(object(), None, error) is None  # type: ignore[arg-type]
    assert policy_line(
        object(),  # type: ignore[arg-type]
        None,
        error,
        book_runs_past_the_head=True,
    ).startswith("past the first")


_PAST_2_53 = [
    2**53 + 1,
    -(2**53) - 1,
    np.int64(2**53 + 1),
    np.int64(-(2**53) - 1),
]
_PAST_IDS = ["int-past", "int-below", "int64-past", "int64-below"]


@pytest.mark.parametrize("value", _PAST_2_53, ids=_PAST_IDS)
@pytest.mark.parametrize("operand", ["initial", "multiplier", "addend"])
def test_a_whole_number_operand_no_double_names_is_refused_on_the_plain_call(
    operand: str, value: object
) -> None:
    """1.0.0's Polars read 2**53 + 1 as 2**53; the line is refused instead."""
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]]})
    call: dict[str, object] = {"initial": 0.0, "multiplier": af.m, "addend": af.a}
    call[operand] = value
    with pytest.raises(
        ValueError, match=rf"accumulate\({operand}=.*outside \[-2\*\*53, 2\*\*53\]"
    ):
        af.a.projection.accumulate(**call)


@pytest.mark.parametrize("value", _PAST_2_53, ids=_PAST_IDS)
@pytest.mark.parametrize(
    "operand", ["initial", "multiplier", "addend", "divisor", "floor", "cap"]
)
def test_a_whole_number_operand_no_double_names_is_refused_on_the_stepped_call(
    operand: str, value: object
) -> None:
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]], "d": [[2.0]]})
    call: dict[str, object] = {
        "initial": 0.0,
        "multiplier": af.m,
        "addend": af.a,
        "divisor": af.d,
        "order": ("multiply", "add", "divide"),
        "floor": -1.0e30,
        "cap": 1.0e30,
    }
    call[operand] = value
    with pytest.raises(
        ValueError, match=rf"accumulate\({operand}=.*outside \[-2\*\*53, 2\*\*53\]"
    ):
        af.a.projection.accumulate(**call)
