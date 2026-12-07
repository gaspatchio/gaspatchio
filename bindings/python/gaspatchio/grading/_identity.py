# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Which model, over which policy data, a grade graded -- as its audit file says.

A grade report and an audit file of the same model are read side by side,
so the report carries the four identities the audit file carries, each the
very string the exporter writes: the fingerprints off an export of the frame
the grade's own run finished on, the model file's digest by the function the
audit file's ``model.source_sha`` is taken with, and the policy data's
digest by the function and over the columns its ``book.digest`` is. Nothing
is hashed here by a rule of its own; a second rule would be a second chance
for the two files to disagree about one model.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from loguru import logger

from gaspatchio._dtypes import with_integers_as_i64
from gaspatchio.engines.protocol import digest_of_inputs
from gaspatchio.engines.reference import _exported
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.frame.graph._model_files import file_sha

from ._report import ModelIdentities

# The key the command line's log filter reads (``cli._READING_A_MANIFEST``):
# an export taken while reading a run's results reports no progress to the
# terminal, so the grade's identity export prints what ``gspio run -o``
# prints and no more. Spelled here, not imported, so grading does not import
# the command line; a test holds the two spellings together.
READING_A_RESULTS_MANIFEST: Final = "reading_a_results_manifest"

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    import polars as pl

    from gaspatchio.frame.base import ActuarialFrame

__all__ = ["of_the_audit_file", "of_the_run", "source_sha", "without_a_run"]


def source_sha(code_path: Path) -> str | None:
    """Return the model file's digest as ``model.source_sha`` records it.

    ``ModelIdentity.of`` stamps the resolved path's bytes with ``file_sha``;
    so does this, without asking git for the revision the grade never shows.
    """
    return file_sha(code_path.resolve())


def without_a_run(code_path: Path, why: str) -> ModelIdentities:
    """Return the identities of a model the grade has no run of, saying why.

    The model file's digest is its bytes', run or not, so it is still taken;
    the rest are facts about a run, and there is none to take them from.
    """
    return ModelIdentities(source_sha=source_sha(code_path), not_recorded=why)


def of_the_run(
    code_path: Path, frame: ActuarialFrame | None, book: pl.DataFrame
) -> ModelIdentities:
    """Return the identities of the grade's own run of the model over ``book``.

    The fingerprints are read off an export of the frame the run finished
    on -- the first batch's, where the book was cut, which states the model
    every batch states -- unsealed and without payloads, as a results file's
    manifest takes them. That frame holds the first batch's policies only,
    so the book's digest is taken again over every policy the grade read,
    of the columns the export says it digested, as ``gspio run -o`` takes a
    batched run's.

    Args:
        code_path: The model's entry file.
        frame: The frame the run finished on, or None where it kept none.
        book: Every policy the grade ran, as it read them.

    Returns:
        The four identities; any that could not be taken is None, and
        ``not_recorded`` says why.

    """
    sha = source_sha(code_path)
    if frame is None:
        return ModelIdentities(
            source_sha=sha, not_recorded="the run kept no frame to read them off"
        )
    try:
        with logger.contextualize(**{READING_A_RESULTS_MANIFEST: True}):
            document = _exported(GraphExporter(frame, data_columns=book.columns))
    except Exception as raised:  # noqa: BLE001 -- an identity not taken is said, never raised
        return ModelIdentities(
            source_sha=sha,
            not_recorded=f"the model could not be exported: {_said(raised)}",
        )
    graph = document.get("graph_fingerprint")
    formulas = document.get("formulas_fingerprint")
    stated = document.get("book")
    columns = stated.get("columns") if isinstance(stated, dict) else None
    digest: str | None = None
    why = "the export names no columns of the policy data"
    if isinstance(columns, list):
        named = [str(column) for column in columns if column in book.columns]
        try:
            digest = digest_of_inputs(with_integers_as_i64(book.select(named)), named)
        except Exception as raised:  # noqa: BLE001 -- as the exporter, said not raised
            why = f"the policy data could not be digested: {_said(raised)}"
    return ModelIdentities(
        graph_fingerprint=graph if isinstance(graph, str) else None,
        formulas_fingerprint=formulas if isinstance(formulas, str) else None,
        source_sha=sha,
        book_digest=digest,
        not_recorded=None if digest is not None else why,
    )


def of_the_audit_file(document: Mapping[str, object]) -> ModelIdentities:
    """Return the identities an audit file states, read rather than retaken.

    For a grade that did not run the model itself and whose audit theme
    exported it: the strings are the file's own. A book digest the file
    states as unavailable is None, with the file's own reason.
    """
    model = document.get("model")
    sha = model.get("source_sha") if isinstance(model, dict) else None
    book = document.get("book")
    digest = book.get("digest") if isinstance(book, dict) else None
    detail = digest.get("detail") if isinstance(digest, dict) else None
    graph = document.get("graph_fingerprint")
    formulas = document.get("formulas_fingerprint")
    found = (graph, formulas, sha, digest)
    return ModelIdentities(
        graph_fingerprint=graph if isinstance(graph, str) else None,
        formulas_fingerprint=formulas if isinstance(formulas, str) else None,
        source_sha=sha if isinstance(sha, str) else None,
        book_digest=digest if isinstance(digest, str) else None,
        not_recorded=None
        if all(isinstance(one, str) for one in found)
        else f"the audit's export states none: {detail or 'no reason given'}",
    )


def _said(raised: Exception) -> str:
    """Return an exception as one line: its type and its first line."""
    return f"{type(raised).__name__}: {raised}".strip().splitlines()[0]
