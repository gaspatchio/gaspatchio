# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A run of flags shifted under a flag fill stays a run of flags.

The reference producer shifts a per-period Boolean run under a Boolean fill --
``False``, one flag per policy, or a flag for each period -- and keeps it
Boolean: the shift moves values and converts none. This engine read every
shift in doubles, so the record said ``list[bool]`` and the lowering answered
``f64``, and every such line was refused as a defect of this engine. Each case
is held to the reference producer's answer and to the rule written out by
hand: position ``t`` holds ``flags[t+k]`` where that period exists, and the
fill -- its own value for that period, where it has one -- elsewhere.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.engines.report import EngineRefusal

if TYPE_CHECKING:
    from collections.abc import Callable

# Two policies, the second on a shorter timeline.
_FLAGS = [[True, False, True, True], [False, True]]
_DEFAULTS = [[False, False, True, True], [True, True]]
_RIDER = [True, False]


def _book() -> ActuarialFrame:
    return ActuarialFrame(
        pl.DataFrame({"flags": _FLAGS, "defaults": _DEFAULTS, "rider": _RIDER})
    )


_CASES: list[tuple[str, Callable[[Any], Any], list[list[bool]]]] = [
    (
        "previous_period(fill_value=False)",
        lambda af: af.flags.projection.previous_period(fill_value=False),
        [[False, True, False, True], [False, False]],
    ),
    (
        "previous_period(fill_value=rider) -- one flag per policy",
        lambda af: af.flags.projection.previous_period(fill_value=af.rider),
        [[True, True, False, True], [False, False]],
    ),
    (
        "previous_period(fill_value=defaults) -- a flag for each period",
        lambda af: af.flags.projection.previous_period(fill_value=af.defaults),
        [[False, True, False, True], [True, False]],
    ),
    (
        "next_period(fill_value=defaults)",
        lambda af: af.flags.projection.next_period(fill_value=af.defaults),
        [[False, True, True, True], [True, True]],
    ),
    (
        "at_period(-2, fill_value=defaults)",
        lambda af: af.flags.projection.at_period(-2, fill_value=af.defaults),
        [[False, False, True, False], [True, True]],
    ),
]


@pytest.mark.parametrize(
    ("written", "line", "by_hand"), _CASES, ids=[c[0] for c in _CASES]
)
def test_a_flag_fill_shifts_a_run_of_flags_on_jax(
    written: str, line: Callable[[Any], Any], by_hand: list[list[bool]]
) -> None:
    af = _book()
    af.moved = line(af)
    polars = af.collect()
    jax = af.collect(engine="jax")
    assert polars["moved"].to_list() == by_hand, written
    assert jax["moved"].to_list() == by_hand, written
    assert polars.schema["moved"] == jax.schema["moved"] == pl.List(pl.Boolean)


def test_a_flag_fill_of_another_length_is_refused_as_arithmetic_is() -> None:
    """Neither padded nor cut: refused, as two runs of different lengths are."""
    af = ActuarialFrame(
        pl.DataFrame({"flags": [[True, False, True]], "defaults": [[False, True]]})
    )
    af.moved = af.flags.projection.previous_period(fill_value=af.defaults)
    with pytest.raises(EngineRefusal) as caught:
        af.collect(engine="jax")
    assert "different numbers of periods within a policy" in str(caught.value)
