# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A period shift's fill can be a column or an expression, not only a number.

``af.av.projection.previous_period(fill_value=af.opening_av)`` -- each
policy's own opening value standing at period zero -- was accepted where it was
written and then failed at ``collect()`` with Polars' "named columns are not
allowed in ``eval`` functions": the shift ran inside ``list.eval``, which sees
one list's elements and no other column. The format takes the fill as the
shift's second operand precisely so that it can be a column or an expression
(section 11.1.19), so the shift now builds the moved run around such a fill.

The rule, for every shift: position ``t`` holds ``x[t+k]`` where that period
exists and the fill elsewhere -- a per-policy fill's one value, or a
per-period fill's own value at ``t``. Every expectation below is that rule,
written out as a plain loop and run over the same numbers.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.frame.graph import GraphExporter

if TYPE_CHECKING:
    from collections.abc import Callable

_OPENING = [100.0, 250.0]
_PERIODS = 4


def _book() -> ActuarialFrame:
    """Two policies, four periods: ``av[t] = opening + 10 t``."""
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1, 2], "opening_av": _OPENING}))
    af = af.projection.set(n_periods=_PERIODS - 1, steps_per_year=12)
    af.av = af.step * 10.0 + af.opening_av
    return af


def _av_by_hand() -> list[list[float]]:
    return [[opening + 10.0 * t for t in range(_PERIODS)] for opening in _OPENING]


def _shifted_by_hand(
    xs: list[Any], offset: int, fill: float | list[float] | None
) -> list[Any]:
    """``x[t+offset]`` where that period exists, the fill elsewhere."""
    out = []
    for t in range(len(xs)):
        source = t + offset
        if 0 <= source < len(xs):
            out.append(xs[source])
        elif isinstance(fill, list):
            out.append(fill[t])
        else:
            out.append(fill)
    return out


def test_an_opening_value_column_fills_period_zero() -> None:
    """The verifier's line, and the numbers it should have given."""
    af = _book()
    af.av_prev = af.av.projection.previous_period(fill_value=af.opening_av)
    got = af.collect()["av_prev"].to_list()
    assert got == [[100.0, 100.0, 110.0, 120.0], [250.0, 250.0, 260.0, 270.0]]
    assert got == [
        _shifted_by_hand(av, -1, opening)
        for av, opening in zip(_av_by_hand(), _OPENING, strict=True)
    ]


# (what the author wrote, the line, the offset in t, the fill per policy by hand)
_CASES: list[tuple[str, Callable[[Any], Any], int, Callable[[int], Any]]] = [
    (
        "previous_period(fill_value=opening_av)",
        lambda af: af.av.projection.previous_period(fill_value=af.opening_av),
        -1,
        lambda i: _OPENING[i],
    ),
    (
        "previous_period(fill_value=av * 0.5)",
        lambda af: af.av.projection.previous_period(fill_value=af.av * 0.5),
        -1,
        lambda i: [v * 0.5 for v in _av_by_hand()[i]],
    ),
    (
        "previous_period(fill_value=opening_av * 0.5)",
        lambda af: af.av.projection.previous_period(fill_value=af.opening_av * 0.5),
        -1,
        lambda i: _OPENING[i] * 0.5,
    ),
    (
        "next_period(fill_value=opening_av)",
        lambda af: af.av.projection.next_period(fill_value=af.opening_av),
        1,
        lambda i: _OPENING[i],
    ),
    (
        "next_period(fill_value=av * 0.5)",
        lambda af: af.av.projection.next_period(fill_value=af.av * 0.5),
        1,
        lambda i: [v * 0.5 for v in _av_by_hand()[i]],
    ),
    (
        "at_period(-2, fill_value=opening_av)",
        lambda af: af.av.projection.at_period(-2, fill_value=af.opening_av),
        -2,
        lambda i: _OPENING[i],
    ),
    (
        "at_period(2, fill_value=opening_av)",
        lambda af: af.av.projection.at_period(2, fill_value=af.opening_av),
        2,
        lambda i: _OPENING[i],
    ),
    (
        "at_period(-2, fill_value=av * 0.5)",
        lambda af: af.av.projection.at_period(-2, fill_value=af.av * 0.5),
        -2,
        lambda i: [v * 0.5 for v in _av_by_hand()[i]],
    ),
    (
        "at_period(2, fill_value=av * 0.5)",
        lambda af: af.av.projection.at_period(2, fill_value=af.av * 0.5),
        2,
        lambda i: [v * 0.5 for v in _av_by_hand()[i]],
    ),
    (
        "at_period(-6, fill_value=opening_av) -- past the whole timeline",
        lambda af: af.av.projection.at_period(-6, fill_value=af.opening_av),
        -6,
        lambda i: _OPENING[i],
    ),
    (
        "at_period(6, fill_value=av * 0.5) -- past the whole timeline",
        lambda af: af.av.projection.at_period(6, fill_value=af.av * 0.5),
        6,
        lambda i: [v * 0.5 for v in _av_by_hand()[i]],
    ),
]


@pytest.mark.parametrize(
    ("written", "line", "offset", "fill"), _CASES, ids=[c[0] for c in _CASES]
)
def test_a_column_or_expression_fills_the_periods_the_shift_runs_off(
    written: str,
    line: Callable[[Any], Any],
    offset: int,
    fill: Callable[[int], Any],
) -> None:
    af = _book()
    af.moved = line(af)
    got = af.collect()["moved"].to_list()
    expected = [
        _shifted_by_hand(av, offset, fill(i)) for i, av in enumerate(_av_by_hand())
    ]
    assert got == expected, written


def test_the_fill_column_is_a_read_of_the_line() -> None:
    """The record names the opening column as one of the shift's inputs."""
    af = _book()
    af.av_prev = af.av.projection.previous_period(fill_value=af.opening_av)
    assert "opening_av" in af.graph.precedents("av_prev")
    assert "av_prev@1" in af.graph.dependents("opening_av")


def test_jagged_timelines_and_a_missing_fill_keep_each_policy_s_own_periods() -> None:
    """Each policy's own length, and a null fill a null only where it lands."""
    xs = [[1.0, 2.0, 3.0], [4.0, 5.0], [], [6.0, 7.0]]
    fill = [10.0, 20.0, 30.0, None]
    af = ActuarialFrame(pl.DataFrame({"x": xs, "f": fill}))
    af.prev = af.x.projection.previous_period(fill_value=af.f)
    af.nxt = af.x.projection.next_period(fill_value=af.f)
    out = af.collect()
    assert out["prev"].to_list() == [
        _shifted_by_hand(x, -1, f) for x, f in zip(xs, fill, strict=True)
    ]
    assert out["nxt"].to_list() == [
        _shifted_by_hand(x, 1, f) for x, f in zip(xs, fill, strict=True)
    ]


def test_a_whole_number_run_under_a_decimal_column_is_widened_on_the_record() -> None:
    """As a ``0.0`` literal fill does: ``to_float`` on the record, ``f64`` back."""
    af = ActuarialFrame(pl.DataFrame({"n": [[1, 2, 3]], "f": [0.5]}))
    af.prev = af.n.projection.previous_period(fill_value=af.f)
    out = af.collect()
    assert out["prev"].dtype == pl.List(pl.Float64)
    assert out["prev"].to_list() == [[0.5, 1.0, 2.0]]
    document = json.loads(GraphExporter(af).export(profile="executable"))
    node = next(n for n in document["nodes"] if n.get("column") == "prev")
    assert '"to_float"' in json.dumps(node)


def test_a_whole_number_run_under_a_whole_number_column_stays_whole() -> None:
    af = ActuarialFrame(pl.DataFrame({"n": [[1, 2, 3]], "f": [7]}))
    af.prev = af.n.projection.previous_period(fill_value=af.f)
    out = af.collect()
    assert out["prev"].dtype == pl.List(pl.Int64)
    assert out["prev"].to_list() == [[7, 1, 2]]


def test_a_row_per_period_frame_takes_a_column_fill_too() -> None:
    """Without a timeline each row is a period, and the fill is that row's own."""
    xs = [1.0, 2.0, 3.0, 4.0]
    fill = [10.0, 20.0, 30.0, 40.0]
    af = ActuarialFrame(pl.DataFrame({"x": xs, "f": fill}))
    af.prev = af.x.projection.previous_period(fill_value=af.f)
    af.ahead2 = af.x.projection.at_period(2, fill_value=af.f)
    out = af.collect()
    assert out["prev"].to_list() == _shifted_by_hand(xs, -1, fill)
    assert out["ahead2"].to_list() == _shifted_by_hand(xs, 2, fill)


def test_a_literal_fill_keeps_its_values_and_its_plan() -> None:
    """The literal path is untouched: the same numbers, the same Polars plan."""
    af = _book()
    af.av_prev = af.av.projection.previous_period(fill_value=0.0)
    assert af.collect()["av_prev"].to_list() == [
        _shifted_by_hand(av, -1, 0.0) for av in _av_by_hand()
    ]
    plan = af._df.explain()  # noqa: SLF001 -- the plan text is what is pinned
    pinned = '.list.eval(element().shift_and_fill([dyn int: 1, 0.0])).alias("av_prev")'
    assert pinned in plan


_CONFORMANCE = Path(__file__).resolve().parents[4] / "spec/graph-artifact/conformance"


@pytest.mark.parametrize(
    ("written", "line", "offset", "fill"),
    [_CASES[0], _CASES[1], _CASES[4], _CASES[8]],
    ids=[_CASES[i][0] for i in (0, 1, 4, 8)],
)
def test_the_conformance_reader_reads_a_column_fill_as_the_frame_does(
    written: str,
    line: Callable[[Any], Any],
    offset: int,
    fill: Callable[[int], Any],
) -> None:
    """The kit's reader, given the record alone, answers the same numbers."""
    if str(_CONFORMANCE) not in sys.path:
        sys.path.insert(0, str(_CONFORMANCE))
    from reader.shared import Column
    from reference import Reader

    af = _book()
    af.moved = line(af)
    document = json.loads(GraphExporter(af).export(profile="executable"))
    node = next(n for n in document["nodes"] if n.get("column") == "moved")
    columns = {
        "opening_av": Column("f64", list(_OPENING)),
        "av": Column("list[f64]", _av_by_hand()),
    }
    answer = Reader(columns, [], {}).evaluate(node["expr"])
    expected = [
        _shifted_by_hand(av, offset, fill(i)) for i, av in enumerate(_av_by_hand())
    ]
    assert answer.values == expected, written


def test_a_bare_per_period_column_fills_with_its_own_value_per_period() -> None:
    xs = [[1.0, 2.0, 3.0, 4.0], [5.0, 6.0]]
    half = [[0.5, 1.0, 1.5, 2.0], [2.5, 3.0]]
    af = ActuarialFrame(pl.DataFrame({"x": xs, "half": half}))
    af.prev = af.x.projection.previous_period(fill_value=af.half)
    af.ahead2 = af.x.projection.at_period(2, fill_value=af.half)
    out = af.collect()
    assert out["prev"].to_list() == [
        _shifted_by_hand(x, -1, h) for x, h in zip(xs, half, strict=True)
    ]
    assert out["ahead2"].to_list() == [
        _shifted_by_hand(x, 2, h) for x, h in zip(xs, half, strict=True)
    ]


def _refusal_of(af: ActuarialFrame) -> str:
    with pytest.raises(Exception) as caught:  # noqa: PT011 -- the text is compared
        af.collect()
    return str(caught.value).splitlines()[0]


@pytest.mark.parametrize(
    "fill",
    [[[9.0, 8.0], [7.0]], [[9.0, 8.0, 7.0, 6.0, 5.0], [7.0, 6.0, 5.0]]],
    ids=["shorter", "longer"],
)
def test_a_per_period_fill_of_another_length_is_refused_by_its_name(
    fill: list[list[float]],
) -> None:
    """A fill run that is not the run's own length is refused, not cut or padded.

    The refusal names the fill and says what a per-period fill has to hold. It
    was the refusal ``x + fill`` gets, raised from list arithmetic over the
    fill's working copy: Polars' ``ShapeError``, quoting ``__POLARS_CSER_``
    names the model never wrote.
    """
    book = pl.DataFrame({"x": [[1.0, 2.0, 3.0, 4.0], [5.0, 6.0]], "f": fill})
    named = (
        "The fill_value 'f' holds another number of periods than the run it "
        "fills, in at least one policy."
    )
    for line in (
        lambda af: af.x.projection.at_period(1, fill_value=af.f),
        lambda af: af.x.projection.previous_period(fill_value=af.f),
        # No period is exposed, so the fill is never used -- but a fill of
        # another length is still the wrong fill, and JAX and the kit refuse it.
        lambda af: af.x.projection.at_period(0, fill_value=af.f),
    ):
        af = ActuarialFrame(book)
        af.y = line(af)
        assert _refusal_of(af) == named


def test_a_per_period_fill_of_another_length_is_refused_when_it_is_an_expression() -> (
    None
):
    """A fill that is no column is refused without a column name to give."""
    book = pl.DataFrame({"x": [[1.0, 2.0, 3.0, 4.0]], "f": [[9.0, 8.0]]})
    af = ActuarialFrame(book)
    af.y = af.x.projection.previous_period(fill_value=af.f * 2.0)
    assert _refusal_of(af) == (
        "The fill_value holds another number of periods than the run it "
        "fills, in at least one policy."
    )


def test_a_comparison_per_period_fills_with_its_indicator() -> None:
    """``fill_value=af.x > 1`` fills with 1.0/0.0, as the stored comparison would.

    It assigned and then failed at ``collect()`` with "expected List data type
    for list operation, got: Boolean": the fill reached the shift as a
    predicate, which Polars has no per-period form of.
    """
    xs = [[1.0, 2.0, 3.0, 4.0], [5.0, 0.5]]
    indicator = [[1.0 if v > 1.0 else 0.0 for v in x] for x in xs]
    af = ActuarialFrame(pl.DataFrame({"x": xs}))
    af.prev = af.x.projection.previous_period(fill_value=af.x > 1.0)
    af.ahead = af.x.projection.next_period(fill_value=af.x > 1.0)
    af.stored = af.x > 1.0
    af.prev_of_stored = af.x.projection.previous_period(fill_value=af.stored)
    out = af.collect()
    assert out["prev"].to_list() == [
        _shifted_by_hand(x, -1, i) for x, i in zip(xs, indicator, strict=True)
    ]
    assert out["ahead"].to_list() == [
        _shifted_by_hand(x, 1, i) for x, i in zip(xs, indicator, strict=True)
    ]
    assert out["prev"].to_list() == out["prev_of_stored"].to_list()


def test_a_comparison_per_period_cannot_fill_a_run_of_flags() -> None:
    """A per-period comparison fills as 1.0/0.0, so a run of flags refuses it by name.

    It failed at ``collect()`` in Polars' words; the refusal is the one a
    stored comparison already gets, where the line is written. A comparison
    per policy is a flag and still fills one.
    """
    af = ActuarialFrame(
        pl.DataFrame(
            {"x": [[1.0, 2.0, 3.0]], "on": [[True, False, True]], "age": [50.0]}
        )
    )
    with pytest.raises(TypeError, match="is not a flag"):
        af.y = af.on.projection.previous_period(fill_value=af.x > 1.0)
    af.z = af.on.projection.previous_period(fill_value=af.age > 40.0)
    assert af.collect()["z"].to_list() == [[True, True, False]]


def test_a_shift_of_no_periods_is_the_run_whatever_its_fill() -> None:
    """``at_period(0)`` exposes no period: the run, under a fill of its own length.

    A per-period fill missing for a whole policy fills nothing there either.
    """
    xs = [[1.0, 2.0, 3.0, 4.0], [5.0, 6.0]]
    fill = [[10.0, 20.0, 30.0, 40.0], None]
    af = ActuarialFrame(pl.DataFrame({"x": xs, "f": fill, "g": [7.0, 8.0]}))
    af.by_period = af.x.projection.at_period(0, fill_value=af.f)
    af.by_policy = af.x.projection.at_period(0, fill_value=af.g)
    out = af.collect()
    assert out["by_period"].to_list() == xs
    assert out["by_policy"].to_list() == xs


def test_a_missing_per_period_fill_is_missing_only_where_it_lands() -> None:
    """A fill run that is null for a whole policy nulls only the cells it fills."""
    xs = [[1.0, 2.0, 3.0, 4.0], [5.0, 6.0]]
    fill = [[10.0, 20.0, 30.0, 40.0], None]
    af = ActuarialFrame(pl.DataFrame({"x": xs, "f": fill}))
    af.prev = af.x.projection.previous_period(fill_value=af.f)
    af.nxt = af.x.projection.next_period(fill_value=af.f)
    out = af.collect()
    as_cells = [
        f if f is not None else [None] * len(x) for x, f in zip(xs, fill, strict=True)
    ]
    assert out["prev"].to_list() == [
        _shifted_by_hand(x, -1, f) for x, f in zip(xs, as_cells, strict=True)
    ]
    assert out["nxt"].to_list() == [
        _shifted_by_hand(x, 1, f) for x, f in zip(xs, as_cells, strict=True)
    ]


def test_the_conformance_reader_refuses_a_fill_of_another_length_and_reads_a_gap() -> (
    None
):
    """The kit's reader: the arithmetic refusal for a mismatch, a gap where it lands."""
    if str(_CONFORMANCE) not in sys.path:
        sys.path.insert(0, str(_CONFORMANCE))
    from reader.elementary import projection_values
    from reader.shared import Column, DomainRefusal

    run = Column("list[f64]", [[1.0, 2.0, 3.0], [4.0, 5.0]])
    with pytest.raises(DomainRefusal, match="period-count-mismatch"):
        projection_values(
            "projection.previous_period",
            [run, Column("list[f64]", [[9.0, 8.0], [7.0, 6.0]])],
            {},
        )
    gap = Column("list[f64]", [None, [7.0, 6.0]])
    answer = projection_values("projection.next_period", [run, gap], {})
    assert answer.values == [[2.0, 3.0, None], [5.0, 6.0]]


def _change_log_entries() -> list[str]:
    """Return section 14.1's entries, each joined onto one line."""
    spec = (_CONFORMANCE.parent / "v0-preview.md").read_text()
    log = spec.split("### 14.1 Change log", 1)[1].split("### 14.2", 1)[0]
    return [" ".join(entry.split()) for entry in log.split("\n- `v0-preview")[1:]]


def test_the_change_log_records_the_widened_fill() -> None:
    """Section 11.1.19's fill was widened, so section 14.1 says so and what moved."""
    (entry,) = [
        entry
        for entry in _change_log_entries()
        if "(section 11.1.19)" in entry and "per-period" in entry
    ]
    assert "of another length is refused" in entry
    assert "What moves" in entry
