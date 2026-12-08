# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A refusal at completion names the cell it caught by the book's own row.

The number is the zero-based row of the book the engine ran, which a
per-policy check already calls a row. It is not a policy id: after a filter
the two part company, and a reader told "policy 1" would look up a policy the
book no longer holds.
"""

from __future__ import annotations

import numpy as np
import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio_jax.checks import spelled_position

_BOOK = pl.DataFrame(
    {
        "policy_id": [1, 2, 3, 4],
        "x": [[1.0] * 8] * 4,
        "fl": [[0.0] * 8] * 4,
        "cp": [[9.0] * 8, [9.0] * 8, [9.0] * 6 + [-1.0, 9.0], [9.0] * 8],
    }
)


def _refusal(*, filtered: bool) -> str:
    af = ActuarialFrame(_BOOK)
    if filtered:
        af = af.filter(af.policy_id != 1)
    af.v = af.x.projection.accumulate(
        initial=0.0, multiplier=1.0, addend=af.x, floor=af.fl, cap=af.cp, reverse=True
    )
    with pytest.raises(Exception, match=r"accumulate_steps\.bounds") as refused:
        af.collect(engine="jax")
    return str(refused.value)


@pytest.mark.parametrize(
    ("filtered", "row"), [(False, 2), (True, 1)], ids=["whole-book", "filtered"]
)
def test_a_floor_above_its_cap_is_named_by_its_row(*, filtered: bool, row: int) -> None:
    """policy_id 3 is row 2 of the whole book and row 1 once policy 1 is gone."""
    message = _refusal(filtered=filtered)
    assert f"first at row {row}, period 6" in message, message
    assert "policy" not in message, message


@pytest.mark.parametrize(
    ("cells", "spelled"),
    [
        (None, "row 2, period 5"),
        ((np.arange(10, 18), None), "row 2, period 15"),
    ],
    ids=["periods", "named-periods"],
)
def test_a_per_period_cell_is_a_row_and_a_period(
    cells: tuple[np.ndarray, np.ndarray | None] | None, spelled: str
) -> None:
    assert spelled_position(2 * 8 + 5, (4, 8), cells) == spelled


def test_a_per_policy_cell_is_a_row() -> None:
    assert spelled_position(2, (4,)) == "row 2"
