# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A book built by a lazy Polars join is read in one row order every run.

A user joins their own rates onto their model points in Polars and hands the
unfinished plan over. Polars 2's default engine returns a join's rows in
another order each run. The batch runners cut the book by row, and its digest
is taken over the rows in order, so both read it in memory, where a join keeps
one order.
"""

from __future__ import annotations

import polars as pl
import pytest

from gaspatchio.frame.graph.artifact import book_of
from gaspatchio.scenarios._batch import book_in_hand

# Enough policies that the default engine cuts the join into several pieces.
N_POLICIES = 400_000
REPEATS = 6


@pytest.fixture(scope="module")
def joined() -> pl.LazyFrame:
    policies = pl.LazyFrame({"policy_id": range(N_POLICIES)}).with_columns(
        band=pl.col("policy_id") % 7
    )
    rates = pl.LazyFrame({"band": range(7), "rate": [0.01 * b for b in range(7)]})
    return policies.join(rates, on="band", how="left")


def test_a_batch_runner_reads_the_policies_in_one_order(joined: pl.LazyFrame) -> None:
    first = book_in_hand(joined, "run_aggregated")
    assert all(
        book_in_hand(joined, "run_aggregated").equals(first) for _ in range(REPEATS)
    )


def test_the_book_has_one_digest(joined: pl.LazyFrame) -> None:
    nodes = [
        {"id": f"{name}@0", "kind": "input", "column": name, "in_final_schema": True}
        for name in ("policy_id", "rate")
    ]
    members = [book_of(nodes, joined) for _ in range(REPEATS)]
    assert members[0]["columns"] == ["policy_id", "rate"]
    assert isinstance(members[0]["digest"], str)
    assert all(member == members[0] for member in members)
