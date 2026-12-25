# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A whole-column total answers the same bits every time it is asked.

``af.sum()`` and its siblings total a column across every policy. Polars'
streaming engine adds the rows in whatever order its threads finish, and its
in-memory engine, totalling several columns in one plan, splits a column's sum
or not by how busy its threads are. Either moves the last bit of a total of
doubles from run to run, so each column is totalled in a plan of its own.
"""

from __future__ import annotations

import pickle

import numpy as np
import polars as pl
import pytest

from gaspatchio import ActuarialFrame

# Enough policies that the streaming engine cuts the book into several pieces.
N_POLICIES = 300_000
REPEATS = 8


@pytest.fixture(scope="module")
def frame() -> ActuarialFrame:
    rng = np.random.default_rng(3)
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "sum_assured": rng.random(N_POLICIES) * 1e5 + 1e3,
                "rate": rng.random(N_POLICIES) * 0.01,
            }
        )
    )
    af.claim = af.sum_assured * af.rate
    return af


@pytest.mark.parametrize("verb", ["sum", "mean", "std", "var"])
def test_a_whole_column_total_answers_the_same_bits_on_every_run(
    frame: ActuarialFrame, verb: str
) -> None:
    answers = {
        pickle.dumps(getattr(frame, verb)().to_frame.to_dict(as_series=False))
        for _ in range(REPEATS)
    }
    assert len(answers) == 1
