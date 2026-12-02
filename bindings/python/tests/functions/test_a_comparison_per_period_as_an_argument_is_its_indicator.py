# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A comparison held per period, passed as an argument, is its 0.0/1.0 indicator.

A stored comparison is 1.0/0.0 per period (section 11.1.26), and so is one an
arithmetic operand reads. Passed as another argument of an operation -- a
clip's bound, a shift's fill -- it reached the rule as a Polars predicate,
which has no per-period form, and the line assigned and then failed at
``collect()`` in Polars' words. Each expectation is written out by hand.
"""

from __future__ import annotations

import polars as pl

from gaspatchio import ActuarialFrame

_XS = [[1.0, 2.0, 3.0], [0.5, 4.0]]
_BS = [[3.0, 0.5, 1.0], [-2.0, 0.2]]


def _indicator(xs: list[list[float]]) -> list[list[float]]:
    return [[1.0 if v > 1.0 else 0.0 for v in x] for x in xs]


def test_a_comparison_bounds_a_clip_as_its_indicator() -> None:
    af = ActuarialFrame(pl.DataFrame({"x": _XS, "b": _BS}))
    af.held = af.b.clip(af.x > 1.0, 5.0)
    af.stored = af.x > 1.0
    af.held_by_stored = af.b.clip(af.stored, 5.0)
    out = af.collect()
    expected = [
        [min(max(b, lo), 5.0) for b, lo in zip(bs, los, strict=True)]
        for bs, los in zip(_BS, _indicator(_XS), strict=True)
    ]
    assert out["held"].to_list() == expected
    assert out["held_by_stored"].to_list() == expected


def test_a_comparison_per_policy_keeps_its_predicate() -> None:
    """One flag per policy is a flag, and fills a run of flags as one."""
    af = ActuarialFrame(
        pl.DataFrame({"on": [[True, False], [False, True]], "age": [50.0, 30.0]})
    )
    af.y = af.on.projection.previous_period(fill_value=af.age > 40.0)
    assert af.collect()["y"].to_list() == [[True, True], [False, False]]
