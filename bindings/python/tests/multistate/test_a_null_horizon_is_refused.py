# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A policy whose horizon is null is refused, not answered.

Section 17.1 places a policy whose horizon is null, which no projection lays,
outside occupancy: the producer refuses the line rather than answer it. A null
term never reaches that line -- projection.set() refuses it first (GitHub #189)
-- so the horizon is overwritten to null after the projection is set. A term of
0 is a horizon: one boundary, no periods, and an occupancy of that one boundary.
"""

from __future__ import annotations

import datetime as dt

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.multistate import StateGraph


def _graph() -> StateGraph:
    g = StateGraph("horizon", states=["healthy", "sick", "dead"])
    g.probability("healthy", "sick", 0.2)
    g.probability("sick", "dead", 0.1)
    return g


def _book() -> ActuarialFrame:
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1, 2], "term_months": [3, 3]}))
    return af.projection.set(
        valuation_date=dt.date(2025, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )


def test_a_null_horizon_for_one_policy_is_refused() -> None:
    af = _book()
    af.num_proj_months = (
        when(af.policy_id == 2).then(None).otherwise(af.num_proj_months)
    )
    af.z = _graph().occupancy(af, state="sick")
    with pytest.raises(pl.exceptions.ComputeError, match="the horizon is null"):
        af.collect()


def test_a_null_term_is_refused_at_set() -> None:
    """A null term states no horizon, so set() refuses it (GitHub #189)."""
    af = ActuarialFrame(
        pl.DataFrame(
            {"policy_id": [1, 2], "term_months": pl.Series([3, None], dtype=pl.Int64)}
        )
    )
    with pytest.raises(ValueError, match="with no term"):
        af.projection.set(
            valuation_date=dt.date(2025, 1, 1),
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )


def test_a_zero_term_lays_one_boundary_and_answers_its_occupancy() -> None:
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1, 2], "term_months": [3, 0]}))
    af = af.projection.set(
        valuation_date=dt.date(2025, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.z = _graph().occupancy(af, state="sick")
    out = af.collect().sort("policy_id")
    assert out["num_proj_months"].to_list() == [4, 1]
    assert out["z"].to_list()[1] == [0.0]
