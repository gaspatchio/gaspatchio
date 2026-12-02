# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The results file ``gspio run -o`` writes, a batch at a time.

A book too large to hold as one frame runs a batch of policies at a time, and
each batch's values go into the file as the batch finishes: what the run
holds afterwards is one batch, the few row groups Polars' writer has in
flight, and the columns that name each row -- never the book's results. The
file is the whole book's whatever the batch size: the same row groups, so
the same bytes, and the manifest written after the last row.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Final

import numpy as np
import polars as pl

from gaspatchio.engines.protocol import (
    _BLOCK_BYTES,
    _UNPUBLISHED,
    _same_columns,
    _Stream,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

__all__ = ["ResultsFile", "rehearse_a_write"]

# How many of the result's first rows size a row group of the file. A row
# group is a block of rows as they sit in memory, and the block is measured
# once, over these rows, so that the layout -- and so the bytes -- is the
# same at any batch size: a batch's own tail never becomes a short group.
_HEAD_ROWS: Final = 256

# What a results file says when it is used outside the life a run gives it.
_NOT_OPEN: Final = (
    "This results file was finished or abandoned: nothing more can be written to it."
)


class ResultsFile:
    """One results file, written as the run's batches arrive and published once.

    **Each batch goes as it comes.** :meth:`write` hands the batch's rows to
    Polars' own writer (:class:`~gaspatchio.engines.protocol._Stream`) and
    keeps nothing of them but the columns it was told to keep -- the
    candidates for the row identity, which is a fact about every row.

    **The row groups are the same at any batch size.** The writer cuts a
    row group from whatever it is handed, so a batch's tail would become a
    short group and the file's layout would follow the batch size. Rows are
    therefore handed over in multiples of one row group, :attr:`rows_per_group`,
    the remainder carried into the next batch; only the final tail is
    shorter. The group is sized once, from the first :data:`_HEAD_ROWS` rows
    of the result -- so nothing is handed over until those rows exist -- as
    the rows one block of memory holds: the layout the file sink gives every
    file it publishes.

    **The manifest goes in after the last row**, read by the writer through
    a callable once the data is written: :meth:`finish` is handed it, with
    every row's identity columns in :attr:`kept` by then.

    **Publication is one rename** of a uuid-named temporary beside the
    destination, as the file sink publishes. Whatever stops a batch being
    written, or the file being finished -- a failed model, a full disk, a
    key pressed -- removes the temporary and closes the file: a run that
    lost a batch has nothing worth publishing, and nothing of it is found
    later under a result's name.

    Attributes:
        schema: The result's columns and no rows, from the first batch;
            None until one is written.
        kept: The ``keep`` columns of every row written so far.
        pending: Rows written but not yet handed to the writer, fewer than
            a row group once the group is sized; None where there are none.
        rows_per_group: How many rows a row group of the file holds, once
            the first rows have sized it.

    """

    def __init__(
        self,
        path: Path,
        *,
        keep: Sequence[str] = (),
        block_bytes: int = _BLOCK_BYTES,
    ) -> None:
        """Name the destination; nothing is created until a batch has rows.

        Args:
            path: Where the result is published.
            keep: The columns retained across batches, for the manifest to
                read after the last row -- the candidates for the row
                identity. Each must be a column of every batch.
            block_bytes: How many bytes of rows, as they sit in memory, one
                row group of the file holds. The protocol's block by default.

        """
        self._path = path
        self._keep = tuple(keep)
        self._block_bytes = block_bytes
        working = f"{path.name}.{uuid.uuid4().hex}.{_UNPUBLISHED}"
        self._temporary: Path | None = path.with_name(working)
        self._stream: _Stream | None = None
        self._metadata: dict[str, str] = {}
        self.schema: pl.DataFrame | None = None
        self.kept: pl.DataFrame | None = None
        self.pending: pl.DataFrame | None = None
        self.rows_per_group: int | None = None

    def write(self, frame: pl.DataFrame) -> None:
        """Take one batch's rows: hand whole row groups on, carry the rest.

        Raises:
            RuntimeError: If the file was finished or abandoned.
            polars.exceptions.PolarsError: If the batch's columns are not the
                first batch's (see :func:`~gaspatchio.engines.protocol._same_columns`).
            BaseException: Whatever stopped the writer. The file is abandoned
                first.

        """
        if self._temporary is None:
            raise RuntimeError(_NOT_OPEN)
        try:
            if self.schema is None:
                self.schema = frame.clear()
            else:
                _same_columns(self.schema, frame)
            self._retain(frame)
            if not frame.height:
                return
            held = (
                frame
                if self.pending is None
                else pl.concat([self.pending, frame], rechunk=False)
            )
            self.pending = None
            if self.rows_per_group is None:
                if held.height < _HEAD_ROWS:
                    self.pending = held
                    return
                self.rows_per_group = self._rows_a_group(held)
            whole = held.height // self.rows_per_group * self.rows_per_group
            if whole:
                self._hand(held.slice(0, whole))
            if whole < held.height:
                # A copy, not a slice: a slice keeps the batch's buffers, and
                # so the batch, alive until the next batch replaces it.
                self.pending = _copied(held.slice(whole))
        except BaseException:
            self.abandon()
            raise

    def finish(self, metadata: Mapping[str, str]) -> None:
        """Write what is pending, the metadata after it, and rename into place.

        Args:
            metadata: The file's footer metadata -- a manifest's, or nothing
                where the run could not vouch for one.

        Raises:
            RuntimeError: If the file was finished or abandoned, or no batch
                was ever written: a file of no columns is a file a later
                reader takes for a result.
            BaseException: Whatever stopped the file being finished. Nothing
                is published and nothing written remains.

        """
        temporary = self._temporary
        if temporary is None:
            raise RuntimeError(_NOT_OPEN)
        if self.schema is None:
            self.abandon()
            message = (
                "No batch was written to this results file, so there are no "
                "columns to write."
            )
            raise RuntimeError(message)
        self._metadata = dict(metadata)
        try:
            if self.pending is not None:
                if self.rows_per_group is None:
                    self.rows_per_group = self._rows_a_group(self.pending)
                self._hand(self.pending)
                self.pending = None
            if self._stream is None:
                # No rows at all: the columns alone, as a run of one empty
                # batch is written, with the metadata.
                self.schema.write_parquet(temporary, metadata=self._metadata)
            else:
                self._stream.finish()
            # One rename, on the same file system, so there is no moment at
            # which the destination holds half a run.
            temporary.replace(self._path)
        except BaseException:
            self.abandon()
            raise
        self._close()

    def abandon(self) -> None:
        """Remove the temporary, stopping the writer first, and close the file."""
        stream, temporary = self._stream, self._temporary
        if stream is not None:
            # Told by a plain store first, so a second key press cannot come
            # between the telling and the stop (see _Stream).
            stream.abandoned = True
        try:
            if stream is not None:
                stream.stop()
        finally:
            self._close()
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def _close(self) -> None:
        """Forget this run's name and what it held; touch no file."""
        self._temporary = None
        self._stream = None
        self.pending = None

    def _retain(self, frame: pl.DataFrame) -> None:
        """Keep the batch's identity columns beside every earlier batch's."""
        if not self._keep:
            return
        taken = frame.select(self._keep)
        self.kept = taken if self.kept is None else pl.concat([self.kept, taken])

    def _hand(self, rows: pl.DataFrame) -> None:
        """Hand rows to the writer, starting it on the first."""
        if self._stream is None:
            if self._temporary is None or self.rows_per_group is None:
                raise RuntimeError(_NOT_OPEN)  # pragma: no cover -- set before use
            self._stream = _Stream(
                rows.schema,
                self._read_metadata,
                self._temporary,
                rows=self.rows_per_group,
            )
            self._stream.start()
        self._stream.write(rows)

    def _read_metadata(self) -> dict[str, str]:
        """Return the metadata :meth:`finish` was handed; on the writer's thread."""
        return self._metadata

    def _rows_a_group(self, held: pl.DataFrame) -> int:
        """Return how many rows one block of memory holds, measured on the first rows.

        Over a copy of the head rows, not a slice of the frame they sit in: a
        copy's buffers are its own rows' -- an all-valid column carries no
        validity bitmap, whatever its batch carried -- so the measure is of
        the rows, not of the batch they arrived in, and is the same at any
        batch size.
        """
        head = _copied(held.slice(0, min(held.height, _HEAD_ROWS)))
        per_row = -(-int(head.estimated_size()) // head.height)
        return max(1, self._block_bytes // max(1, per_row))


def _copied(rows: pl.DataFrame) -> pl.DataFrame:
    """Return the rows in memory of their own, sharing nothing with their frame."""
    return rows[np.arange(rows.height, dtype=np.int64)]


def rehearse_a_write(rows: pl.DataFrame, destination: Path) -> None:
    """Write rows as a results file at ``destination`` would, to scratch, and remove it.

    What handing a batch on costs is the file's own writer -- its row groups
    cut and encoded, Polars writing them to a path on the destination's disk
    -- so the auto sizer times this over a seed's rows: encoding into memory
    left out the write to a path, about seven times the encode on a local
    disk, and held about 2.4 times the seed's frame at once where the writer
    holds a few row groups. The scratch file is beside ``destination`` under
    a name of its own and removed whatever happens. ``gspio run -o`` and
    ``gspio grade`` both rehearse this way, so the grade's trial batches
    price the batch ``run -o`` would run (ruled 2026-11-22).
    """
    scratch = destination.with_name(
        f".{destination.name}.rehearsal-{uuid.uuid4().hex}.parquet"
    )
    rehearsal = ResultsFile(scratch)
    try:
        rehearsal.write(rows)
        rehearsal.finish({})
    finally:
        rehearsal.abandon()
        scratch.unlink(missing_ok=True)
