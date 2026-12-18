# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Which column names each policy, and how a refusal names one policy by it.

A refusal that names a policy names it by the book's own identifier and its
row: ``policy_id=P002 (row 1)``. The runner, the Polars error report and an
engine of the format all read the identifier the same way, so the column is
chosen here once: the column the run was told where the book carries it, else
the first of :data:`POLICY_ID_CANDIDATES` it carries, matched without regard
to case. A per-period column names no policy and is passed over. Polars only;
nothing here reads a frame of the model's.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Final

import polars as pl

if TYPE_CHECKING:
    from collections.abc import Iterator

__all__ = [
    "POLICY_ID_CANDIDATES",
    "policy_id_column",
    "policy_named",
    "telling_the_policy_id_column",
]

# The names read as a policy identifier, in the order they are looked for.
POLICY_ID_CANDIDATES: Final[tuple[str, ...]] = (
    "policy_id",
    "policy_number",
    "policy number",
    "policyid",
    "pol_id",
    "point_id",
    "id",
)


_TOLD_ID_COLUMN: ContextVar[str | None] = ContextVar(
    "gaspatchio_told_policy_id_column", default=None
)


@contextmanager
def telling_the_policy_id_column(name: str | None) -> Iterator[None]:
    """Name the run's policy-id column for any refusal raised inside the block.

    The runner wraps a model run in this with the ``--policy-id-column`` it
    was given, so a refusal names the policy by the column the user named.
    ``None`` leaves the identifier names the runner reads as the default.
    """
    token = _TOLD_ID_COLUMN.set(name)
    try:
        yield
    finally:
        _TOLD_ID_COLUMN.reset(token)


def policy_id_column(schema: pl.Schema) -> str | None:
    """Return the column that names each policy, or None where none does.

    The column the run was told (``--policy-id-column``) is read first, where
    the book carries it.
    """
    told = _TOLD_ID_COLUMN.get()
    by_lower = {
        name.lower(): name
        for name, dtype in schema.items()
        if not isinstance(dtype, (pl.List, pl.Array, pl.Struct))
    }
    candidates = ((told,) if told is not None else ()) + POLICY_ID_CANDIDATES
    for candidate in candidates:
        name = by_lower.get(candidate.lower())
        if name is not None:
            return name
    return None


def policy_named(frame: pl.DataFrame, row: int) -> str:
    """Name the policy on one row of ``frame``: ``policy_id=P002 (row 1)``.

    ``row 1`` alone where the frame carries no identifier, or has no such row.
    """
    column = policy_id_column(frame.schema)
    if column is None or not 0 <= row < frame.height:
        return f"row {row}"
    return f"{column}={frame.get_column(column)[row]} (row {row})"
