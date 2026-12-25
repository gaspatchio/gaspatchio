# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""An aggregated run answers the same bits every time at one batch size.

``run_aggregated`` promises it: across batch sizes a total agrees only to
floating-point reassociation, but one stated ``batch_size`` always gives one
answer. A grouped float ``sum`` on Polars' streaming engine adds its rows in
an order that differs from run to run, and the in-memory engine hands a
``sum`` over few distinct keys to the streaming one. Every per-period
reduction therefore goes through ``gaspatchio._grouped.reduce_by_keys``, which
gathers each group's values in row order before it reduces them.
"""

from __future__ import annotations

import pickle
from typing import TYPE_CHECKING

import numpy as np
import polars as pl
import pytest

from gaspatchio.scenarios import (
    PeriodMean,
    PeriodQuantile,
    PeriodStd,
    PeriodSum,
    PeriodVariance,
    run_aggregated,
)

if TYPE_CHECKING:
    from gaspatchio import ActuarialFrame

N_PERIODS = 25
REPEATS = 8


def _book(n_policies: int) -> pl.DataFrame:
    rng = np.random.default_rng(3)
    return pl.DataFrame(
        {
            "policy_id": list(range(n_policies)),
            "band": [["A", "B", "C"][i % 3] for i in range(n_policies)],
            "sa": (rng.random(n_policies) * 1e5 + 1e3).tolist(),
            "rate": (rng.random((n_policies, N_PERIODS)) * 0.01).tolist(),
        }
    )


def _main(af: ActuarialFrame) -> ActuarialFrame:
    af.claim = af.sa * af.rate
    return af


def _answers(book: pl.DataFrame, batch_size: int) -> dict[str, bytes]:
    result = run_aggregated(
        _main,
        book,
        aggregations=[
            PeriodSum("claim").alias("sum"),
            PeriodMean("claim").alias("mean"),
            PeriodVariance("claim").alias("variance"),
            PeriodStd("claim").alias("std"),
            PeriodQuantile("claim", levels=(0.05, 0.5, 0.95)).alias("quantiles"),
            PeriodSum("claim").alias("sum_by_band").over("band"),
            PeriodMean("claim").alias("mean_by_band").over("band"),
        ],
        batch_size=batch_size,
    )
    out = {}
    for alias, value in result.aggregations.items():
        held = (
            value.to_dict(as_series=False) if isinstance(value, pl.DataFrame) else value
        )
        out[alias] = pickle.dumps(held)
    return out


@pytest.mark.parametrize(
    ("n_policies", "batch_size"), [(40, 3), (40, 40), (2000, 700), (2000, 2000)]
)
def test_an_aggregated_run_answers_the_same_bits_on_every_run(
    n_policies: int, batch_size: int
) -> None:
    book = _book(n_policies)
    reference, *again = (_answers(book, batch_size) for _ in range(REPEATS))
    moved = sorted(
        {
            alias
            for run in again
            for alias, blob in run.items()
            if blob != reference[alias]
        }
    )
    assert moved == []
