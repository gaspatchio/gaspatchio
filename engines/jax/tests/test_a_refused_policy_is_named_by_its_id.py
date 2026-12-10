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
