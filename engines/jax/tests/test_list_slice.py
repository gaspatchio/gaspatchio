# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A window of each policy's own list runs on this engine, and gives Polars' own values.

Section 11.1.42's ``list.slice`` moves values and combines none, so the
answer is Polars' bit for bit on every book. The one thing this engine adds
is the padding: each policy's window is cut to its own length, never the
bucket's, and the answer is laid on a new axis of each policy's own count.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame

if TYPE_CHECKING:
    from collections.abc import Callable


def _bits(rows: list[Any]) -> list[Any]:
    return [None if row is None else [float(x).hex() for x in row] for row in rows]


_BOOK = pl.DataFrame(
    {
        "x": [[10.0, 20.0, 30.0, 40.0], [5.0, 6.0], [7.0], [1.0, 2.0, 3.0]],
        "o": [1, -1, 5, -3],
        "n": [2, 3, 1, 0],
    }
)

_LINES = {
    "literal": lambda af: af.x.list.slice(1, 2),
    "to-the-end": lambda af: af.x.list.slice(-2),
    "cut-at-the-start": lambda af: af.x.list.slice(-6, 3),
    "head": lambda af: af.x.list.head(3),
    "tail": lambda af: af.x.list.tail(2),
    "tail-nought": lambda af: af.x.list.tail(0),
    "per-policy": lambda af: af.x.list.slice(af.o, af.n),
    "per-policy-to-the-end": lambda af: af.x.list.slice(af.o),
}


@pytest.mark.parametrize("name", list(_LINES))
def test_each_window_is_polars_own_answer_to_the_bit(name: str) -> None:
    def build() -> ActuarialFrame:
        af = ActuarialFrame(_BOOK)
        af.kept = _LINES[name](af)
        af.total = af.kept.list.sum()
        return af

    on_polars = build().collect()
    on_jax = build().collect(engine="jax")
    assert _bits(on_jax["kept"].to_list()) == _bits(on_polars["kept"].to_list())
    assert on_jax["total"].to_list() == on_polars["total"].to_list()


def test_a_random_jagged_book_is_polars_own_answer() -> None:
    rng = random.Random(20261207)  # noqa: S311 -- a reproducible book, not a secret
    rows = [[rng.random() for _ in range(rng.randint(0, 30))] for _ in range(300)]
    book = pl.DataFrame(
        {
            "x": rows,
            "o": [rng.randint(-35, 35) for _ in rows],
            "n": [rng.randint(0, 35) for _ in rows],
        }
    )

    def build() -> ActuarialFrame:
        af = ActuarialFrame(book)
        af.kept = af.x.list.slice(af.o, af.n)
        return af

    assert _bits(build().collect(engine="jax")["kept"].to_list()) == _bits(
        build().collect()["kept"].to_list()
    )


def test_two_windows_of_one_length_combine_as_any_two_lists() -> None:
    def build() -> ActuarialFrame:
        af = ActuarialFrame(_BOOK)
        af.first = af.x.list.head(1)
        af.last = af.x.list.tail(1)
        af.spread = af.last - af.first
        return af

    assert (
        build().collect(engine="jax")["spread"].to_list()
        == build().collect()["spread"].to_list()
    )


def test_a_negative_length_read_from_a_column_is_refused_by_its_check() -> None:
    af = ActuarialFrame(pl.DataFrame({"x": [[1.0, 2.0], [3.0]], "n": [1, -1]}))
    af.kept = af.x.list.slice(0, af.n)
    with pytest.raises(Exception, match=r"list_slice\.length"):
        af.collect(engine="jax")


_BIG = 2**63 - 1


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (lambda af: af.x.list.slice(1, _BIG), [[2.0, 3.0], [5.0]]),
        (lambda af: af.x.list.slice(af.one, af.big), [[2.0, 3.0], [5.0]]),
        (lambda af: af.x.list.slice(-_BIG, 2), [[], []]),
        (lambda af: af.x.list.slice(_BIG, _BIG), [[], []]),
        (lambda af: af.x.list.slice(-(2**63), 1), [[], []]),
        (lambda af: af.x.list.head(_BIG), [[1.0, 2.0, 3.0], [4.0, 5.0]]),
        (lambda af: af.x.list.tail(_BIG), [[1.0, 2.0, 3.0], [4.0, 5.0]]),
    ],
    ids=["literal", "per-policy", "far-before", "far-after", "least", "head", "tail"],
)
def test_a_window_at_the_64_bit_edges_is_polars_own_answer(
    line: Callable[[ActuarialFrame], object], expected: list[list[float]]
) -> None:
    """An end past 2**63 - 1 is cut to the list, never wrapped to an empty window."""
    book = pl.DataFrame(
        {"x": [[1.0, 2.0, 3.0], [4.0, 5.0]], "one": [1, 1], "big": [_BIG, _BIG]}
    )

    def build() -> ActuarialFrame:
        af = ActuarialFrame(book)
        af.kept = line(af)
        return af

    assert build().collect()["kept"].to_list() == expected
    assert build().collect(engine="jax")["kept"].to_list() == expected


def test_a_filter_on_a_window_keeps_the_same_rows_on_both_engines() -> None:
    """The recorded condition is replayed against the book's own columns."""
    book = pl.DataFrame({"policy_id": [1, 2, 3], "x": [[1.0, 2.0], [0.0, 0.0], [3.0]]})

    def build() -> ActuarialFrame:
        af = ActuarialFrame(book)
        af = af.filter(af.x.list.head(2).list.sum() > 0)
        af.total = af.x.list.sum()
        return af

    assert build().collect()["policy_id"].to_list() == [1, 3]
    assert build().collect(engine="jax")["policy_id"].to_list() == [1, 3]


@pytest.mark.parametrize(
    "line",
    [
        lambda af: af.x.polars_native().list.head(2),
        lambda af: af.x.polars_native().list.tail(2),
        lambda af: af.x.polars_native().list.slice(1, 2),
    ],
    ids=["head", "tail", "slice"],
)
def test_a_window_written_through_the_escape_is_refused_as_on_1_0_0(
    line: Callable[[ActuarialFrame], object],
) -> None:
    """Polars text, which this engine does not read: 1.0.0's refusal, word for word."""
    af = ActuarialFrame(_BOOK)
    with pytest.warns(FutureWarning, match="from the next release it is refused"):
        af.y = line(af)
    with pytest.raises(
        Exception, match=r"This tree is engine_native; supply a core calculation\."
    ) as refused:
        af.collect(engine="jax")
    assert "before any book was read" in str(refused.value)
