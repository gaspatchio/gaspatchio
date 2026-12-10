# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A refusal at completion names the cell it caught by its policy and its row.

As Polars does: ``policy_id=3 (row 2), period 6``. The id is read from the
column that names each policy, and the row is the zero-based row of the book
the engine ran, which a per-policy check already calls a row. After a filter
the two part company, so both are said: the policy is the same, its row the
row of the book the filter kept. A book with no such column is named by its
rows alone.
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
def test_a_floor_above_its_cap_is_named_by_its_policy(
    *, filtered: bool, row: int
) -> None:
    """policy_id 3 is row 2 of the whole book and row 1 once policy 1 is gone."""
    message = _refusal(filtered=filtered)
    assert f"first at policy_id=3 (row {row}), period 6" in message, message


def test_a_book_with_no_policy_id_is_named_by_its_rows() -> None:
    af = ActuarialFrame(_BOOK.rename({"policy_id": "contract"}))
    af.v = af.x.projection.accumulate(
        initial=0.0, multiplier=1.0, addend=af.x, floor=af.fl, cap=af.cp, reverse=True
    )
    with pytest.raises(Exception, match=r"accumulate_steps\.bounds") as refused:
        af.collect(engine="jax")
    assert "first at row 2, period 6" in str(refused.value), str(refused.value)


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
