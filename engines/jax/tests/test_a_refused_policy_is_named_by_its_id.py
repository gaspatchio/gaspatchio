# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A refusal names the policy it caught as Polars does: ``policy_id=P4 (row 3)``.

A key the basis does not carry is refused before anything is compiled where
it arrived with the book, and at completion where the model calculated it.
Either way the first policy caught is named by the book's own identifier and
its row of the book -- also where the run cut the book into batches and the
policy sat on the first row of the second.
"""

from __future__ import annotations

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table
from gaspatchio_jax import plan

_BOOK = pl.DataFrame(
    {
        "policy_id": ["P1", "P2", "P3", "P4"],
        "age": [40, 41, 42, 99],
        "x": [[1.0] * 3] * 4,
    }
)


def _refused(*, computed: bool) -> str:
    table = Table(
        name=f"ages_for_a_named_miss_{computed}",
        source=pl.DataFrame({"age": [40, 41, 42, 43], "rate": [0.01] * 4}),
        dimensions={"age": "age"},
        value="rate",
    )
    af = ActuarialFrame(_BOOK)
    if computed:
        af.attained = af.age + 0
        af.q = table.lookup(age=af.attained)
    else:
        af.q = table.lookup(age=af.age)
    with pytest.raises(Exception, match=r"lookup\.miss_raise") as refused:
        af.collect(engine="jax")
    return str(refused.value)


@pytest.mark.parametrize("computed", [False, True], ids=["arriving", "calculated"])
def test_a_missed_key_is_named_by_its_policy(
    *, computed: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two policies a batch: P4 is the second batch's row 1 and the book's row 3."""
    monkeypatch.setattr(plan, "batch_size", lambda *_, **__: 2)
    assert "policy_id=P4 (row 3)" in _refused(computed=computed)


def test_a_key_past_the_interval_that_arrived_is_named_by_its_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A float key above 2**53 that came with the book names its policy too.

    It is refused before anything is compiled, in the read's own group, and the
    group keeps the row the refusal was met at: P4, the second batch's row 1.
    """
    monkeypatch.setattr(plan, "batch_size", lambda *_, **__: 2)
    table = Table(
        name="ages_for_a_key_past_the_interval",
        source=pl.DataFrame({"age": [40.0, 41.0, 42.0, 43.0], "rate": [0.01] * 4}),
        dimensions={"age": "age"},
        value="rate",
    )
    book = _BOOK.with_columns(
        pl.Series("age", [40.0, 41.0, 42.0, float(2**53) + 2048.0])
    )
    af = ActuarialFrame(book)
    af.q = table.lookup(age=af.age)
    with pytest.raises(Exception, match="outside the interval") as refused:
        af.collect(engine="jax")
    assert "policy_id=P4 (row 3)" in str(refused.value)
