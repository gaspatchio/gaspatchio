# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A results file written a batch at a time is the whole book's file.

``ResultsFile`` owns the file ``gspio run -o`` writes: each batch goes
into it as the batch finishes and nothing of the batch is kept afterwards,
the row groups are the same at any batch size so the bytes are, the
manifest goes in after the last row, and a run that fails leaves nothing
beside the destination.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio._results_file import _HEAD_ROWS, ResultsFile

if TYPE_CHECKING:
    from pathlib import Path


def _book(rows: int) -> pl.DataFrame:
    # A nullable column with a null inside the first rows and one well past
    # them, so whether a validity bitmap travels with a slice is put to the
    # test; and a per-period list column, the shape a model's results take.
    return pl.DataFrame(
        {
            "policy_id": list(range(1, rows + 1)),
            "age": [None if i in (10, 500) else 30 + i % 40 for i in range(rows)],
            "reserve": [[float(i), float(i) * 0.5, 1.0] for i in range(rows)],
        }
    )


def _write_in_batches(
    path: Path, book: pl.DataFrame, batch_size: int, *, block_bytes: int
) -> ResultsFile:
    results = ResultsFile(path, keep=["policy_id"], block_bytes=block_bytes)
    for start in range(0, book.height, batch_size):
        results.write(book.slice(start, batch_size))
    results.finish({"gaspatchio.test": "yes"})
    return results


def _beside(path: Path) -> list[str]:
    return sorted(entry.name for entry in path.parent.iterdir())


def test_a_batched_file_holds_no_batch_after_writing_it(tmp_path: Path) -> None:
    """After a write the file holds fewer than a row group of rows, and the identity."""
    book = _book(1_000)
    results = ResultsFile(
        tmp_path / "results.parquet", keep=["policy_id"], block_bytes=4_000
    )

    results.write(book.slice(0, 600))
    results.write(book.slice(600, 400))

    assert results.rows_per_group is not None
    assert results.rows_per_group < 600
    assert results.pending is None or results.pending.height < results.rows_per_group
    assert results.kept is not None
    assert results.kept.columns == ["policy_id"]
    assert results.kept.height == 1_000
    results.abandon()


@pytest.mark.parametrize("batch_size", [7, 100, 256, 700])
def test_the_file_is_byte_identical_at_any_batch_size(
    tmp_path: Path, batch_size: int
) -> None:
    """Row groups are cut from the first rows once, so the bytes do not move."""
    book = _book(700)
    whole = tmp_path / "whole.parquet"
    batched = tmp_path / "batched.parquet"

    _write_in_batches(whole, book, 700, block_bytes=4_000)
    _write_in_batches(batched, book, batch_size, block_bytes=4_000)

    assert (
        hashlib.sha256(batched.read_bytes()).hexdigest()
        == hashlib.sha256(whole.read_bytes()).hexdigest()
    )
    assert pl.read_parquet(batched).equals(book)
    assert pl.read_parquet_metadata(batched)["gaspatchio.test"] == "yes"
    assert _beside(batched) == ["batched.parquet", "whole.parquet"]


def test_the_row_group_is_fixed_from_the_first_rows(tmp_path: Path) -> None:
    """Nothing is handed to the writer until the head rows exist, then groups of K."""
    book = _book(_HEAD_ROWS + 10)
    results = ResultsFile(
        tmp_path / "results.parquet", keep=["policy_id"], block_bytes=4_000
    )

    results.write(book.slice(0, _HEAD_ROWS - 1))
    assert results.rows_per_group is None
    assert results.pending is not None
    assert results.pending.height == _HEAD_ROWS - 1

    results.write(book.slice(_HEAD_ROWS - 1, 11))
    assert results.rows_per_group is not None
    assert results.pending is None or results.pending.height < results.rows_per_group
    results.abandon()


def test_abandoning_leaves_nothing_beside_the_destination(tmp_path: Path) -> None:
    """A run that fails after a batch is written leaves no file and no temporary."""
    book = _book(1_000)
    path = tmp_path / "results.parquet"
    results = ResultsFile(path, keep=["policy_id"], block_bytes=4_000)
    results.write(book.slice(0, 600))
    assert len(_beside(path)) == 1

    results.abandon()

    assert _beside(path) == []
    with pytest.raises(RuntimeError):
        results.write(book.slice(600, 400))


def test_an_empty_result_is_written_with_its_columns(tmp_path: Path) -> None:
    """A model that filters every batch to nothing still writes its columns."""
    book = _book(10)
    path = tmp_path / "results.parquet"
    results = ResultsFile(path, keep=["policy_id"])

    results.write(book.clear())
    results.write(book.clear())
    results.finish({"gaspatchio.test": "yes"})

    written = pl.read_parquet(path)
    assert written.height == 0
    assert written.schema == book.schema
    assert pl.read_parquet_metadata(path)["gaspatchio.test"] == "yes"
    assert results.kept is not None
    assert results.kept.height == 0


def test_a_batch_of_other_columns_is_refused_and_the_file_abandoned(
    tmp_path: Path,
) -> None:
    book = _book(300)
    path = tmp_path / "results.parquet"
    results = ResultsFile(path, keep=["policy_id"], block_bytes=4_000)
    results.write(book.slice(0, 260))

    with pytest.raises((pl.exceptions.SchemaError, pl.exceptions.ShapeError)):
        results.write(book.slice(260, 40).drop("age"))

    assert _beside(path) == []


def test_the_metadata_is_read_after_the_last_row(tmp_path: Path) -> None:
    """What finish is handed is what the footer carries, written after the rows."""
    book = _book(300)
    path = tmp_path / "results.parquet"
    results = ResultsFile(path, keep=["policy_id"], block_bytes=4_000)
    results.write(book)

    assert results.kept is not None
    results.finish({"gaspatchio.rows": str(results.kept.height)})

    assert pl.read_parquet_metadata(path)["gaspatchio.rows"] == "300"
    assert results.schema is not None
    assert results.schema.columns == book.columns
