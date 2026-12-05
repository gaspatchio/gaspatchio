# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A shift's fill can be a column or an expression on this engine too.

11.1.19's shift takes its fill as the second operand, so a per-policy opening
value -- ``previous_period(fill_value=af.opening_av)`` -- or a per-period run
can stand in the periods the shift runs off. This engine already spread a
per-policy fill along each policy's own periods; a per-period fill stands
there with its own value for that period. Each case is held to the reference
producer's answer and to the rule written out as a plain loop.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.engines.report import EngineRefusal

if TYPE_CHECKING:
    from collections.abc import Callable

_OPENING = [100.0, 250.0, 40.0]
_LENGTHS = [4, 4, 2]


def _book() -> ActuarialFrame:
    """Three policies, the last on a shorter timeline: ``av[t] = opening + 10 t``."""
    av = [
        [opening + 10.0 * t for t in range(n)]
        for opening, n in zip(_OPENING, _LENGTHS, strict=True)
    ]
    half = [[v * 0.5 for v in run] for run in av]
    return ActuarialFrame(
        pl.DataFrame({"opening_av": _OPENING, "av": av, "half_av": half})
    )


def _av_by_hand() -> list[list[float]]:
    return [
        [opening + 10.0 * t for t in range(n)]
        for opening, n in zip(_OPENING, _LENGTHS, strict=True)
    ]


def _shifted_by_hand(
    xs: list[float], offset: int, fill: float | list[float]
) -> list[float]:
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


_CASES: list[tuple[str, Callable[[Any], Any], int, Callable[[int], Any]]] = [
    (
        "previous_period(fill_value=opening_av)",
        lambda af: af.av.projection.previous_period(fill_value=af.opening_av),
        -1,
        lambda i: _OPENING[i],
    ),
    (
        "previous_period(fill_value=opening_av * 0.5)",
        lambda af: af.av.projection.previous_period(fill_value=af.opening_av * 0.5),
        -1,
        lambda i: _OPENING[i] * 0.5,
    ),
    (
        "previous_period(fill_value=av * 0.5)",
        lambda af: af.av.projection.previous_period(fill_value=af.av * 0.5),
        -1,
        lambda i: [v * 0.5 for v in _av_by_hand()[i]],
    ),
    (
        "previous_period(fill_value=half_av) -- a per-period column",
        lambda af: af.av.projection.previous_period(fill_value=af.half_av),
        -1,
        lambda i: [v * 0.5 for v in _av_by_hand()[i]],
    ),
    (
        "next_period(fill_value=half_av) -- a per-period column",
        lambda af: af.av.projection.next_period(fill_value=af.half_av),
        1,
        lambda i: [v * 0.5 for v in _av_by_hand()[i]],
    ),
    (
        "next_period(fill_value=opening_av)",
        lambda af: af.av.projection.next_period(fill_value=af.opening_av),
        1,
        lambda i: _OPENING[i],
    ),
    (
        "at_period(-2, fill_value=opening_av)",
        lambda af: af.av.projection.at_period(-2, fill_value=af.opening_av),
        -2,
        lambda i: _OPENING[i],
    ),
    (
        "at_period(2, fill_value=av * 0.5)",
        lambda af: af.av.projection.at_period(2, fill_value=af.av * 0.5),
        2,
        lambda i: [v * 0.5 for v in _av_by_hand()[i]],
    ),
    (
        "previous_period(fill_value=0.0)",
        lambda af: af.av.projection.previous_period(fill_value=0.0),
        -1,
        lambda _i: 0.0,
    ),
]


@pytest.mark.parametrize(
    ("written", "line", "offset", "fill"), _CASES, ids=[c[0] for c in _CASES]
)
def test_a_column_or_expression_fill_runs_on_jax(
    written: str,
    line: Callable[[Any], Any],
    offset: int,
    fill: Callable[[int], Any],
) -> None:
    af = _book()
    af.moved = line(af)
    by_hand = [
        _shifted_by_hand(av, offset, fill(i)) for i, av in enumerate(_av_by_hand())
    ]
    assert af.collect()["moved"].to_list() == by_hand, written
    assert af.collect(engine="jax")["moved"].to_list() == by_hand, written


def _refusal_on_jax(af: ActuarialFrame) -> str:
    with pytest.raises(EngineRefusal) as caught:
        af.collect(engine="jax")
    return str(caught.value)


@pytest.mark.parametrize(
    "fill",
    [[[9.0, 8.0], [7.0]], [[9.0, 8.0, 7.0, 6.0, 5.0], [7.0, 6.0, 5.0]]],
    ids=["shorter", "longer"],
)
def test_a_per_period_fill_of_another_length_is_refused_as_arithmetic_is(
    fill: list[list[float]],
) -> None:
    """Neither padded with 0.0 nor cut: refused, as ``x + fill`` is."""
    book = pl.DataFrame({"x": [[1.0, 2.0, 3.0, 4.0], [5.0, 6.0]], "f": fill})
    added = ActuarialFrame(book)
    added.y = added.x + added.f
    expected = _refusal_on_jax(added)
    assert "different numbers of periods within a policy" in expected
    for line in (
        lambda af: af.x.projection.at_period(1, fill_value=af.f),
        lambda af: af.x.projection.previous_period(fill_value=af.f),
        lambda af: af.x.projection.next_period(fill_value=af.f * 1.0),
    ):
        af = ActuarialFrame(book)
        af.y = line(af)
        assert _refusal_on_jax(af) == expected
