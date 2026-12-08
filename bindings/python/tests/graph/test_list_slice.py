# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A window of each policy's own periods is one declared core operation.

Section 11.1.42: ``list.slice(value, offset[, length])`` keeps positions
``max(p, 0)`` up to ``min(q, T)`` of each policy's own list, where ``p`` is the
offset, counted back from the policy's length ``T`` when negative, and ``q`` is
``p + length``, or ``T`` with none. ``head(n)`` records as ``slice(0, n)`` and
``tail(n)`` as ``slice(-n, n)``. A null list, offset or length answers null; a
negative length is refused, at the call when written and at the run when read.
"""

from __future__ import annotations

import json
import random
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio._semantic.ir import Call, Col, Lit
from gaspatchio._warning import SpellingRemovedNextReleaseWarning
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.frame.graph.edges import Periods, ReadClaim, claim_over, classify_reads
from gaspatchio.frame.graph.graph_builder import fold
from gaspatchio.frame.graph.trace_voice import sentence_for

if TYPE_CHECKING:
    from collections.abc import Callable

AGGREGATION = ("DIRECT", "AGGREGATION")
FILTER = ("INDIRECT", "FILTER")


def _clause(
    row: list[Any] | None, offset: int | None, length: int | None, *, to_end: bool
) -> list[Any] | None:
    """Return 11.1.42's answer for one policy, worked from the clause."""
    if row is None or offset is None or (length is None and not to_end):
        return None
    size = len(row)
    start = offset if offset >= 0 else size + offset
    end = size if to_end else start + (length or 0)
    first, last = min(max(start, 0), size), min(max(end, 0), size)
    return row[first:last] if last > first else []


def _window(
    frame: dict[str, Any], line: Callable[[ActuarialFrame], object]
) -> list[Any]:
    af = ActuarialFrame(frame)
    af.kept = line(af)
    return af.collect()["kept"].to_list()


def test_the_clause_s_own_example_is_cut_to_the_list() -> None:
    """[10, 20, 30] with offset -5 and length 3 is the window [-2, 1): [10]."""
    assert _window({"x": [[10.0, 20.0, 30.0]]}, lambda af: af.x.list.slice(-5, 3)) == [
        [10.0]
    ]


@pytest.mark.parametrize(
    ("offset", "length", "expected"),
    [
        (0, 3, [[10.0, 20.0, 30.0], [5.0, 6.0], [7.0], []]),
        (1, 2, [[20.0, 30.0], [6.0], [], []]),
        (2, None, [[30.0, 40.0], [], [], []]),
        (-2, 2, [[30.0, 40.0], [5.0, 6.0], [7.0], []]),
        (-6, 3, [[10.0], [], [], []]),
        (1, 0, [[], [], [], []]),
        (9, 2, [[], [], [], []]),
    ],
)
def test_each_policy_keeps_its_own_window(
    offset: int, length: int | None, expected: list[list[float]]
) -> None:
    jagged = {"x": [[10.0, 20.0, 30.0, 40.0], [5.0, 6.0], [7.0], []]}
    assert _window(jagged, lambda af: af.x.list.slice(offset, length)) == expected


def test_a_random_jagged_book_matches_the_clause() -> None:
    """Literal and per-policy operands, over a seeded book of jagged lists."""
    rng = random.Random(20261207)  # noqa: S311 -- a reproducible book, not a secret
    rows = [
        [float(rng.randint(0, 99)) for _ in range(rng.randint(0, 9))]
        for _ in range(400)
    ]
    offsets = [rng.randint(-12, 12) for _ in rows]
    lengths = [rng.randint(0, 12) for _ in rows]
    frame = {"x": rows, "o": offsets, "n": lengths}
    per_policy = _window(frame, lambda af: af.x.list.slice(af.o, af.n))
    assert per_policy == [
        _clause(row, o, n, to_end=False)
        for row, o, n in zip(rows, offsets, lengths, strict=True)
    ]
    to_end = _window(frame, lambda af: af.x.list.slice(af.o))
    assert to_end == [
        _clause(row, o, None, to_end=True) for row, o in zip(rows, offsets, strict=True)
    ]
    for offset in (-12, -3, -1, 0, 1, 3, 12):
        for length in (0, 1, 4, 12):
            literal = _window(
                frame, lambda af, o=offset, n=length: af.x.list.slice(o, n)
            )
            assert literal == [
                _clause(row, offset, length, to_end=False) for row in rows
            ]


def test_head_and_tail_are_the_first_and_last_n_periods() -> None:
    jagged = {"x": [[10.0, 20.0, 30.0], [5.0], []]}
    assert _window(jagged, lambda af: af.x.list.head(2)) == [[10.0, 20.0], [5.0], []]
    assert _window(jagged, lambda af: af.x.list.tail(2)) == [[20.0, 30.0], [5.0], []]
    assert _window(jagged, lambda af: af.x.list.tail(0)) == [[], [], []]
    assert _window(jagged, lambda af: af.x.list.tail(9)) == [
        [10.0, 20.0, 30.0],
        [5.0],
        [],
    ]


def test_a_per_policy_tail_is_written_as_a_slice() -> None:
    frame = {"x": [[10.0, 20.0, 30.0], [5.0, 6.0]], "n": [1, 0]}
    assert _window(frame, lambda af: af.x.list.slice(-af.n, af.n)) == [[30.0], []]


def test_head_and_tail_record_as_the_one_identifier() -> None:
    af = ActuarialFrame({"x": [[1.0, 2.0, 3.0]]})
    af.first = af.x.list.head(2)
    af.last = af.x.list.tail(2)
    af.rest = af.x.list.slice(1)
    trees = fold(af).op_trees
    assert trees["first@1"] == Call("list.slice", (Col("x"), Lit(0), Lit(2)))
    assert trees["last@1"] == Call("list.slice", (Col("x"), Lit(-2), Lit(2)))
    assert trees["rest@1"] == Call("list.slice", (Col("x"), Lit(1)))


def test_a_slice_is_a_declared_core_node_not_an_engine_fragment() -> None:
    af = ActuarialFrame({"x": [[1.0, 2.0]], "o": [1]})
    af.kept = af.x.list.slice(af.o)
    nodes = {
        node["id"]: node for node in json.loads(GraphExporter(af).export())["nodes"]
    }
    assert nodes["kept@1"]["tier"] == "core"
    assert nodes["kept@1"]["engines"] == []


def test_a_null_period_moves_with_its_position_and_a_null_operand_answers_null() -> (
    None
):
    frame = {
        "x": [[1.0, None, 3.0], None, [1.0, 2.0], [1.0, 2.0], [5.0, 6.0]],
        "o": [1, 0, None, 0, -1],
        "n": [2, 1, 1, None, None],
    }
    assert _window(frame, lambda af: af.x.list.slice(af.o, af.n)) == [
        [None, 3.0],
        None,
        None,
        None,
        None,
    ]
    assert _window(frame, lambda af: af.x.list.slice(af.o)) == [
        [None, 3.0],
        None,
        None,
        [1.0, 2.0],
        [6.0],
    ]


@pytest.mark.parametrize(
    ("values", "dtype"),
    [
        ([[1, 2, 3]], pl.List(pl.Int64)),
        ([[True, False, True]], pl.List(pl.Boolean)),
        ([["a", "b", "c"]], pl.List(pl.String)),
    ],
)
def test_the_element_type_is_kept(values: list[Any], dtype: pl.DataType) -> None:
    af = ActuarialFrame(pl.DataFrame({"x": values}, schema={"x": dtype}))
    af.kept = af.x.list.slice(1)
    result = af.collect()["kept"]
    assert result.dtype == dtype
    assert result.to_list() == [values[0][1:]]


@pytest.mark.parametrize(
    ("line", "words"),
    [
        (lambda af: af.x.list.slice(1.5), r"offset as a whole number.*1\.5"),
        (lambda af: af.x.list.slice(True), r"offset as a whole number.*True"),  # noqa: FBT003
        (lambda af: af.x.list.slice(0, 2.0), r"length as a whole number"),
        (lambda af: af.x.list.slice(0, -1), r"length as a count.*-1 is negative"),
        (lambda af: af.x.list.head(-1), r"list\.head takes n as a count"),
        (lambda af: af.x.list.tail(af.n), r"list\.tail takes n as one whole number"),
    ],
)
def test_a_count_that_is_not_whole_or_is_negative_is_refused_where_it_is_written(
    line: Callable[[ActuarialFrame], object], words: str
) -> None:
    af = ActuarialFrame({"x": [[1.0, 2.0]], "n": [1]})
    with pytest.raises(TypeError, match=words):
        line(af)


def test_a_decimal_column_offset_is_refused_by_name() -> None:
    af = ActuarialFrame({"x": [[1.0, 2.0]], "o": [1.0]})
    with pytest.raises(
        TypeError, match=r"list\.slice takes its offset as a whole number"
    ):
        af.kept = af.x.list.slice(af.o)


def test_a_negative_length_read_from_a_column_is_refused_when_the_plan_runs() -> None:
    """Polars itself reads it as "to the end"; the run names the column instead."""
    af = ActuarialFrame({"x": [[1.0, 2.0], [3.0]], "n": [1, -1]})
    af.kept = af.x.list.slice(0, af.n)
    with pytest.raises(
        Exception, match=r"The length 'n' given to list\.slice\(\) is negative"
    ):
        af.collect()


def test_a_per_policy_value_has_no_periods_to_keep() -> None:
    af = ActuarialFrame({"x": [1.0, 2.0]})
    with pytest.raises(TypeError, match=r"list\.slice"):
        af.x.list.slice(0)


def test_the_escape_spelling_is_pointed_at_the_declared_one() -> None:
    """It still runs in this release, as 1.0.0 advised, and warns that it ends."""
    af = ActuarialFrame({"x": [[1.0, 2.0]]})
    with pytest.warns(
        SpellingRemovedNextReleaseWarning,
        match=r"Drop \.polars_native\(\) from this line",
    ):
        af.x.polars_native().list.slice(0, 1)


def test_an_undeclared_list_name_lists_slice_head_and_tail() -> None:
    """The three are declared now, and the refusal no longer sends them to Polars."""
    af = ActuarialFrame({"x": [[1.0, 2.0]]})
    with pytest.raises(AttributeError) as refused:
        af.x.list.first_n  # noqa: B018 -- the attribute read is the refusal
    message = str(refused.value)
    assert "get, head, max, mean, min, reverse, slice, sum, tail" in message


def test_the_list_is_read_across_the_whole_axis_and_its_counts_choose() -> None:
    """Position t reads p + t, p turning on the policy's length: the whole run."""
    tree = Call("list.slice", (Col("cf"), Col("start"), Col("count")))
    assert classify_reads(tree) == {
        "cf": claim_over(AGGREGATION, (Periods("first", "last"),)),
        "start": ReadClaim(FILTER),
        "count": ReadClaim(FILTER),
    }


def test_the_walk_through_names_the_window() -> None:
    assert sentence_for(Call("list.slice", (Col("cf"), Lit(2))), None) == (
        "the periods of cf from position 2, a window of each policy's own list"
    )


def test_a_window_totals_and_reads_as_any_list_does() -> None:
    af = ActuarialFrame({"x": [[10.0, 20.0, 30.0, 40.0], [5.0, 6.0]], "term": [3, 1]})
    af.run_off = af.x.list.slice(af.term).list.sum()
    af.first_year = af.x.list.head(2).list.sum()
    result = af.collect()
    assert result["run_off"].to_list() == [40.0, 6.0]
    assert result["first_year"].to_list() == [30.0, 11.0]


@pytest.mark.parametrize(
    ("line", "form"),
    [
        (lambda af: af.x.list.head(), r"list\.head\(n: object\)"),
        (lambda af: af.x.list.head(1, 2), r"list\.head\(n: object\)"),
        (lambda af: af.x.list.tail(), r"list\.tail\(n: int\)"),
        (lambda af: af.x.list.tail(1, 2), r"list\.tail\(n: int\)"),
        (lambda af: af.x.list.slice(), r"list\.slice\(offset: object"),
    ],
    ids=["head-none", "head-two", "tail-none", "tail-two", "slice-none"],
)
def test_a_window_called_with_the_wrong_arguments_names_its_form(
    line: Callable[[ActuarialFrame], object], form: str
) -> None:
    """head and tail record as list.slice, and each still names its own form."""
    af = ActuarialFrame({"x": [[1.0, 2.0]]})
    with pytest.raises(TypeError, match=form):
        line(af)


def test_a_filter_on_a_window_keeps_the_rows_it_names() -> None:
    af = ActuarialFrame({"policy_id": [1, 2, 3], "x": [[1.0, 2.0], [0.0, 0.0], [3.0]]})
    af = af.filter(af.x.list.head(2).list.sum() > 0)
    assert af.collect()["policy_id"].to_list() == [1, 3]
