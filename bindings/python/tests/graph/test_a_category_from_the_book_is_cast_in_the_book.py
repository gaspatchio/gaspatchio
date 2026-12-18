# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A category the book arrives with is refused with a cast in the book as its move.

The calculation graph has no name for a Categorical or an Enum. For a column
the model calculated, the move is ``.to_text()`` where it is written: under
the same name, the converted column is the one the frame holds. For a column
that arrived with the book that move does not work -- ``.to_text()`` writes a
text column beside it, and the category still arrives -- so the refusal names
the cast in the book instead.
"""

from __future__ import annotations

import json

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio._dtypes import UnmappedDtypeError
from gaspatchio.frame.graph import GraphExporter

STATES = pl.Enum(["active", "sick"])


def _export(af: ActuarialFrame) -> dict[str, object]:
    exported: dict[str, object] = json.loads(
        GraphExporter(af).export(profile="executable")
    )
    return exported


def _book(dtype: pl.DataType = STATES) -> pl.DataFrame:
    return pl.DataFrame(
        {"policy_id": [1, 2], "status": pl.Series(["active", "sick"], dtype=dtype)}
    )


@pytest.mark.parametrize(
    "dtype", [STATES, pl.Categorical()], ids=["enum", "categorical"]
)
def test_a_category_from_the_book_names_the_cast_in_the_book(
    dtype: pl.DataType,
) -> None:
    af = ActuarialFrame(_book(dtype))
    af.status_text = af.status.to_text()
    with pytest.raises(UnmappedDtypeError) as refused:
        _export(af)
    message = str(refused.value)
    assert "book.with_columns(pl.col('status').cast(pl.Utf8))" in message
    assert ".to_text() in the model does not clear it" in message
    assert refused.value.move is not None
    assert "cast(pl.Utf8)" in refused.value.move


def test_the_cast_in_the_book_clears_it() -> None:
    af = ActuarialFrame(_book().with_columns(pl.col("status").cast(pl.Utf8)))
    af.status_text = af.status + "!"
    assert _export(af)["nodes"]


def test_a_list_of_categories_from_the_book_names_the_list_cast() -> None:
    book = pl.DataFrame(
        {
            "policy_id": [1],
            "history": pl.Series([["active", "sick"]], dtype=pl.List(STATES)),
        }
    )
    af = ActuarialFrame(book)
    af.n = af.policy_id + 1
    with pytest.raises(UnmappedDtypeError, match=r"cast\(pl\.List\(pl\.Utf8\)\)"):
        _export(af)


def test_a_calculated_category_keeps_to_text_as_its_move() -> None:
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1, 2], "code": ["active", "sick"]}))
    af.status = af.code.polars_native().cast(STATES)
    with pytest.raises(UnmappedDtypeError) as refused:
        _export(af)
    assert ".to_text() carries every value unchanged" in str(refused.value)
    assert "book.with_columns" not in str(refused.value)


def test_a_category_nested_past_the_depth_keeps_the_depth_refusal() -> None:
    deep = pl.List(pl.List(pl.List(pl.List(STATES))))
    book = pl.DataFrame(
        {"policy_id": [1], "history": pl.Series([[[[["active"]]]]], dtype=deep)}
    )
    af = ActuarialFrame(book)
    af.n = af.policy_id + 1
    with pytest.raises(UnmappedDtypeError) as refused:
        _export(af)
    assert "book.with_columns" not in str(refused.value)
    assert "cast(pl.List(pl.List(pl.List(pl.List" not in str(refused.value)
