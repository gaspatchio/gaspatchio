# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
"""A sub-expression's dtype is worked out once, however often it is read.

An unassigned expression read twice by each step of a chain appears twice in
the next step's tree, so lowering meets it 2**n times at depth n. When each
meeting resolved a schema, a chain over a ``round_sig_figs`` comparison took
2.0 s to build at depth 1 and 33.8 s at depth 4 (synthetic
data): every resolution re-typed the fifteen-digit rounding expression. The
schema resolutions must grow with the chain's length, not double with it.
"""

from __future__ import annotations

import itertools
from typing import TYPE_CHECKING

import polars as pl
import pytest
from polars import LazyFrame

from gaspatchio import ActuarialFrame, _shape, when

if TYPE_CHECKING:
    from collections.abc import Callable

# Past _MINIMAL_PROBE_MIN_COLS, so the cheap probe is the one in play.
_PAD_COLUMNS = 14


@pytest.fixture
def schema_calls(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Count every ``LazyFrame.collect_schema`` call while the test runs."""
    calls = [0]
    original: Callable[..., pl.Schema] = LazyFrame.collect_schema

    def counted(self: LazyFrame) -> pl.Schema:
        calls[0] += 1
        return original(self)

    monkeypatch.setattr(LazyFrame, "collect_schema", counted)
    return calls


def _chain_schema_calls(calls: list[int], *, depth: int, rounded: bool) -> int:
    """Build a chain of ``depth`` unassigned steps on one mask; count resolutions."""
    columns: dict[str, list[object]] = {
        "policy_id": ["a"],
        "t0": [3.5],
        "r": [0.06],
        "sig": [0.2],
    }
    columns |= {f"pad{i}": [float(i)] for i in range(_PAD_COLUMNS)}
    af = ActuarialFrame(pl.DataFrame(columns)).projection.set(
        n_periods=12, steps_per_year=12
    )
    af["t"] = af.projection.t_years()
    t, t0, r, sig = af["t"], af["t0"], af["r"], af["sig"]
    mask = (t0.round_sig_figs(15) >= t.round_sig_figs(15)) if rounded else (t0 >= t)
    x = when(mask).then(1.0).otherwise(t - t0)
    # Each build starts cold, so one depth's count does not ride on another's.
    _shape._DTYPE_CACHE.clear()  # noqa: SLF001
    calls[0] = 0
    for _ in range(depth):
        x = (x * r + sig * x.sqrt()) / (sig + 1.0)  # reads the step before twice
    af["out"] = when(mask).then(0.0).otherwise(x)
    return calls[0]


@pytest.mark.parametrize("rounded", [False, True], ids=["plain", "round_sig_figs"])
def test_schema_resolutions_grow_with_chain_length_not_double(
    schema_calls: list[int], *, rounded: bool
) -> None:
    """Each extra step adds the same number of resolutions; none re-types a step."""
    counts = [
        _chain_schema_calls(schema_calls, depth=depth, rounded=rounded)
        for depth in (1, 2, 3, 4)
    ]
    steps = [later - earlier for earlier, later in itertools.pairwise(counts)]
    assert steps[-1] <= steps[0], f"resolutions per depth 1-4: {counts}"


def test_a_field_read_outside_a_struct_is_not_typed_on_the_whole_plan(
    schema_calls: list[int],
) -> None:
    """``pl.field()`` with no struct around it is refused on any plan it is typed on.

    The minimal frame refuses it, and the whole plan would refuse it in the
    same words, so the whole plan is not resolved to learn that again: once a
    few state graphs are folded on a frame, that resolution is its longest
    walk. The answer is the one the whole plan gave, no type.
    """
    columns = {f"c{i}": [float(i)] for i in range(_PAD_COLUMNS + 4)}
    af = ActuarialFrame(pl.DataFrame(columns))
    _ = af._schema  # noqa: SLF001 -- typed once, before the probe is counted
    schema_calls[0] = 0

    dtype = _shape._probe_expr_output_dtype(af, pl.field("c0") + 1.0)  # noqa: SLF001

    assert dtype is None
    assert schema_calls[0] == 1
