# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
"""A plan that panics when it is collected, and not before.

Until Polars 2, ``a * b + a * infl`` over raw operands inside a ``when`` had a
type when it was asked for and panicked when it was collected. Polars 2
answers it by broadcasting, and no formula is known that still panics that
way. ``PANICKING`` is an ordinary expression that stands in for one: while
``collecting_it_panics`` is on, every plan that holds it panics as it is
collected, a replay's as well as the model's own.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

import polars as pl

if TYPE_CHECKING:
    import pytest

MESSAGE: Final = "no valid schema can be derived for the query: SchemaMismatch(...)"
_MARK: Final = "0.8128128"
PANICKING: Final = pl.col("a") * float(_MARK)


def collecting_it_panics(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make collecting a plan that holds ``PANICKING`` panic."""
    collect = pl.LazyFrame.collect

    def collected(plan: pl.LazyFrame, *args: object, **kwargs: object) -> object:
        if _MARK in plan.explain(optimized=False):
            raise pl.exceptions.PanicException(MESSAGE)
        return collect(plan, *args, **kwargs)

    monkeypatch.setattr(pl.LazyFrame, "collect", collected)
