# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A whole-frame total never computes a column it can only answer null for."""

from __future__ import annotations

import polars as pl
import pytest

from gaspatchio import ActuarialFrame

BOOK = pl.DataFrame({"label": ["a", "b"], "premium": [2.0, 3.0], "policies": [2, 5]})


def _with_a_date_that_does_not_parse() -> ActuarialFrame:
    issued = pl.col("label").str.to_date("%Y-%m-%d").alias("issued")
    return ActuarialFrame(BOOK.lazy().with_columns(issued))


@pytest.mark.parametrize(
    ("verb", "premium"),
    [("sum", 5.0), ("product", 6.0), ("std", 0.5**0.5), ("var", 0.5)],
)
def test_an_unreadable_date_does_not_stop_the_other_totals(
    verb: str, premium: float
) -> None:
    """The date column answers null, as it does when it can be read."""
    row = getattr(_with_a_date_that_does_not_parse(), verb)().to_frame.to_dicts()[0]
    assert row["premium"] == pytest.approx(premium)
    assert row["issued"] is None


@pytest.mark.parametrize("verb", ["max", "min", "mean", "median", "count"])
def test_a_total_that_reads_dates_still_refuses_one_it_cannot(verb: str) -> None:
    """An answer exists for a date here, so failing to compute it is an error."""
    with pytest.raises(pl.exceptions.InvalidOperationError):
        getattr(_with_a_date_that_does_not_parse(), verb)()


def test_product_puts_the_numbers_first() -> None:
    """The columns product cannot multiply follow, as nulls."""
    answered = ActuarialFrame(BOOK).product().to_frame
    assert answered.columns == ["premium", "policies", "label"]
    assert answered.rows() == [(6.0, 10, None)]


@pytest.mark.parametrize("verb", ["sum", "mean", "std", "var", "median", "count"])
def test_every_other_total_keeps_the_order_and_types_polars_gives(verb: str) -> None:
    """Totalling a column at a time gives the frame one plan would."""
    book = BOOK.with_columns(
        paid=pl.lit([1.0, 2.0]),
        on=pl.date(2025, 1, 1),
        lapsed=pl.lit(value=True),
        kind=pl.col("label").cast(pl.Categorical),
    )
    whole = getattr(book.lazy(), verb)().collect(engine="in-memory")
    assert getattr(ActuarialFrame(book), verb)().to_frame.equals(whole)
    assert getattr(ActuarialFrame(book), verb)().to_frame.schema == whole.schema


@pytest.mark.parametrize("header", ["*", "^p.*$"])
@pytest.mark.parametrize("verb", ["sum", "mean", "std", "var", "median", "count"])
def test_a_header_that_reads_as_a_pattern_is_only_a_name(
    verb: str, header: str
) -> None:
    """A text column headed ``*`` does not select, or repeat, the others."""
    book = BOOK.rename({"label": header})
    whole = getattr(book.lazy(), verb)().collect(engine="in-memory")
    assert getattr(ActuarialFrame(book), verb)().to_frame.equals(whole)


def test_a_book_with_nothing_to_total_answers_nulls() -> None:
    """No column is read, and every column still has its place in the row."""
    answered = ActuarialFrame(BOOK.select("label")).sum().to_frame
    assert answered.rows() == [(None,)]
