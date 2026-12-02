# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Step 1: three states, and the monthly rates that move lives between them.

A life is ``active``, ``disabled`` (on claim) or ``exited`` -- dead, lapsed or
off claim, for good. Each month an active life falls ill, dies or lapses at
the rates for its attained age. The three are dependent probabilities out of
the lives active at the start of the month: staying active is one less their
sum, and is never declared. Death and lapse both lead to ``exited``, so they
share one move.

For now a claim ends at the ultimate rate for attained age, and every policy
starts active. Step 2 gives claims their months on claim, the select rates
that read them, and starts the claims already open where they are.

    gspio run 01_states_and_rates.py model_points.parquet --policies 9
"""

from __future__ import annotations

from pathlib import Path

import polars as pl
from basis import project, tables

from gaspatchio import ActuarialFrame
from gaspatchio.multistate import StateGraph

MODEL_POINTS = Path(__file__).with_name("model_points.parquet")


def model(af: ActuarialFrame) -> tuple[ActuarialFrame, StateGraph]:
    """Return the frame with its lives by state, and the product."""
    t = tables()
    af = project(af)
    age = af.attained_age

    g = StateGraph("disability_income", states=["active", "disabled", "exited"])
    g.probability("active", "disabled", t["incidence"].lookup(age=age))
    g.probability(
        "active", "exited", t["mortality"].lookup(age=age) + t["lapse"].lookup(age=age)
    )
    g.probability("disabled", "exited", t["termination_ultimate"].lookup(age=age))
    g.validate()

    # Expected lives in each state at the start of each month, per policy.
    af.active = g.occupancy(af, state="active")
    af.on_claim = g.occupancy(af, state="disabled")
    return af, g


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Project every policy's lives by state."""
    return model(af)[0]


if __name__ == "__main__":
    out = main(ActuarialFrame(pl.read_parquet(MODEL_POINTS))).collect()
    total = out.select(pl.col("active").list.first() + pl.col("on_claim").list.first())
    assert (total.to_series() == 1.0).all()
