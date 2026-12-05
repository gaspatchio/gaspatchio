# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The result's manifest can be read after its last row is written.

A result written as its batches arrive knows its manifest only at the end --
which columns name each row once is a fact about every row. Polars calls a
``sink_parquet`` metadata callable once the data is written, and the stream
accepts such a callable in the manifest's place. The first test pins the
Polars behaviour, so an upgrade that moves the call fails here by name.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import polars as pl
from polars.io.plugins import register_io_source

from gaspatchio.engines.protocol import _Stream, read_manifest
from tests.engines.test_result_file import MANIFEST

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


def test_the_footer_callback_runs_after_the_last_row(tmp_path: Path) -> None:
    """Polars reads the file's metadata only once the source has yielded every row."""
    rows_yielded: list[int] = []
    source_done: list[bool] = []
    seen_at_callback: dict[str, object] = {}

    def source(
        _with_columns: list[str] | None,
        _predicate: pl.Expr | None,
        _n_rows: int | None,
        _batch_size: int | None,
    ) -> Iterator[pl.DataFrame]:
        for start in range(0, 30, 3):
            rows_yielded.append(3)
            yield pl.DataFrame({"a": list(range(start, start + 3))})
        source_done.append(True)

    def metadata(_context: object) -> dict[str, str]:
        seen_at_callback["rows"] = sum(rows_yielded)
        seen_at_callback["done"] = bool(source_done)
        return {"when": "after"}

    path = tmp_path / "result.parquet"
    register_io_source(source, schema={"a": pl.Int64}).sink_parquet(
        path, metadata=metadata, row_group_size=3, engine="streaming"
    )

    assert seen_at_callback == {"rows": 30, "done": True}
    assert pl.read_parquet_metadata(path)["when"] == "after"
    assert pl.read_parquet(path).height == 30


def test_the_stream_takes_the_manifest_as_a_callable_read_at_the_end(
    tmp_path: Path,
) -> None:
    """A stream handed a callable writes what it returns after the last row."""
    path = tmp_path / "result.parquet"
    written = pl.DataFrame({"policy_id": [1, 2, 3, 4, 5], "reserve": [1.0] * 5})
    asked: list[int] = []

    def late() -> dict[str, str]:
        asked.append(stream._taken_in_all)  # noqa: SLF001 -- the rows cut so far
        return MANIFEST.to_metadata()

    stream = _Stream(written.schema, late, path, rows=2)
    stream.start()
    stream.write(written.head(3))
    stream.write(written.tail(2))
    stream.finish()

    assert asked == [5]
    assert read_manifest(path) == MANIFEST
    assert pl.read_parquet(path).equals(written)


def test_the_stream_still_takes_a_manifest(tmp_path: Path) -> None:
    """The sinks hand a manifest, and that path is unchanged."""
    path = tmp_path / "result.parquet"
    written = pl.DataFrame({"policy_id": [1, 2], "reserve": [1.0, 2.0]})
    stream = _Stream(written.schema, MANIFEST, path, rows=2)
    stream.start()
    stream.write(written)
    stream.finish()

    assert read_manifest(path) == MANIFEST
