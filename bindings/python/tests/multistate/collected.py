# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A fold's bare plan, collected as a model's frame collects it.

The fold runs inside an expression of the plan, and the in-memory engine
raises an error from one again with the expression written beneath it: the
fold's working columns, which no model wrote. The frame cuts that back to the
fold's own words (``in_the_fold_s_words``), and so does this, for the tests
that read a fold's plan with no frame around it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from gaspatchio.frame.lowering.state_graph_refusal import folds_in_their_own_words

if TYPE_CHECKING:
    import polars as pl


def collected(plan: pl.LazyFrame, **options: Any) -> pl.DataFrame:  # noqa: ANN401 -- collect's own options
    """Collect ``plan``, a refusal a fold raises in the fold's own words."""
    with folds_in_their_own_words():
        return plan.collect(**options)
