# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
"""A key the model calculated is named by the dimension it was handed to.

``af.issue_age + af.month // 12`` carries the name of its first column, so a
missing attained age of 48 was reported as ``issue_age=48``, on a book where no
policy was issued at 48.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table

if TYPE_CHECKING:
    from collections.abc import Callable

    Key = Callable[[ActuarialFrame], object]

BOOK = pl.DataFrame(
    {"issue_age": [46, 40], "month": [[0, 12, 24], [0, 12, 24]], "smoker": [1, 0]}
)


def _rates(name: str) -> Table:
    return Table(
        name=name,
        source=pl.DataFrame({"age": list(range(40, 48)), "rate": [0.01] * 8}),
        dimensions={"attained_age": "age"},
        value="rate",
    )


@pytest.mark.parametrize("engine", ["streaming", "in-memory"])
@pytest.mark.parametrize(
    "key",
    [
        pytest.param(lambda af: af.issue_age + af.month // 12, id="age-first"),
        pytest.param(lambda af: af.month // 12 + af.issue_age, id="month-first"),
        pytest.param(lambda af: af.issue_age + 2, id="per-policy"),
        pytest.param(
            lambda af: (
                when(af.smoker == 1).then(af.issue_age + 2).otherwise(af.issue_age)
            ),
            id="when",
        ),
    ],
)
def test_a_calculated_key_is_named_by_its_dimension(key: Key, engine: str) -> None:
    """The message says the attained age that is missing, as an attained age."""
    af = ActuarialFrame(BOOK)
    af.rate = _rates("calculated_key").lookup(attained_age=key(af))

    with pytest.raises(Exception, match=r"\(attained_age=48\)") as refused:
        af.collect(engine=engine)

    assert "key column 'attained_age'" in str(refused.value)
    # Polars adds the failing expression below, and that names every column.
    assert "issue_age" not in str(refused.value).split("\n", 1)[0]


def test_an_interpolated_read_names_a_calculated_key_the_same_way() -> None:
    """The read between pivots says the key as the exact read does."""
    af = ActuarialFrame(BOOK)
    af.rate = _rates("calculated_pivot").lookup(
        attained_age=af.issue_age + af.month // 12, interpolate="attained_age"
    )

    with pytest.raises(Exception, match=r"\(attained_age=48\)"):
        af.collect()


def test_only_the_calculated_one_of_two_keys_is_named_by_its_dimension() -> None:
    """Each key is named on its own: a column beside it keeps the column's name."""
    ages = list(range(40, 48))
    rates = Table(
        name="two_keys",
        source=pl.DataFrame({"age": ages, "smoker": [1] * 8, "rate": [0.01] * 8}),
        dimensions={"attained_age": "age", "smoker_status": "smoker"},
        value="rate",
    )
    af = ActuarialFrame(BOOK.filter(pl.col("smoker") == 1))
    af.rate = rates.lookup(attained_age=af.issue_age + 2, smoker_status=af.smoker)

    with pytest.raises(Exception, match=r"\(attained_age=48, smoker=1\)"):
        af.collect()


def test_a_key_read_from_another_table_is_named_by_its_dimension() -> None:
    """A looked-up key is calculated, whatever the inner lookup was keyed by."""
    band = Table(
        name="age_band",
        source=pl.DataFrame({"issue_age": [40, 46], "band": [40, 48]}),
        dimensions={"issue_age": "issue_age"},
        value="band",
    )
    af = ActuarialFrame(BOOK)
    af.rate = _rates("banded").lookup(attained_age=band.lookup(issue_age=af.issue_age))

    with pytest.raises(Exception, match="key column 'attained_age'"):
        af.collect()


@pytest.mark.parametrize("on_a_plain_frame", [False, True])
def test_a_key_that_is_a_column_keeps_its_own_name(*, on_a_plain_frame: bool) -> None:
    """The author can look a column up on the book, so it is named as written."""
    book = BOOK.with_columns(pl.lit(48).alias("age_now"))
    rates = _rates("column_key")

    if on_a_plain_frame:
        asked = book.lazy().select(rates.lookup(attained_age=pl.col("age_now")))
    else:
        asked = ActuarialFrame(book)
        asked.rate = rates.lookup(attained_age=asked.age_now)

    with pytest.raises(Exception, match=r"\(age_now=48\)"):
        asked.collect()


def test_the_name_is_the_message_s_alone() -> None:
    """The lookup answers in the column it always has."""
    found = BOOK.select(
        _rates("answer_name").lookup(attained_age=pl.col("issue_age") + 1)
    )

    assert found.columns == ["issue_age"]
