# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Step 2: months on claim, and select termination that reads them.

New in this step:

- ``g.clock("disabled")`` makes the disabled state count months on claim.
  ``d = g.time_in("disabled")`` is 0 in a claim's first month on claim -- the
  month after the life fell ill -- and rises by one each month on claim.
- The clock counts projection periods. It counts months here only because
  ``basis.project`` sets ``frequency="monthly"``; ``SELECT_MONTHS``,
  ``WAITING_MONTHS``, the ``months_on_claim`` seed and the select table's
  ``months_on_claim`` key all assume a period is a month. On another
  frequency, convert where the clock is read (``d * 3`` months on a
  quarterly projection) and convert the seed and the monthly rates too.
- ``g.at_entry`` fixes the age at claim: the attained age in month ``d = 0``.
- Termination is select for the first ``SELECT_MONTHS`` months on claim, by
  age at claim and months on claim, then ultimate by attained age. Both
  branches of ``when`` are evaluated in every cell, so the select lookup
  clips months on claim to its last row; the ``when`` still picks ultimate
  from ``SELECT_MONTHS`` on.
- The four claims open at valuation start in ``disabled`` at their own months
  on claim and age at claim; every other policy starts ``active``. ``given=``
  reads each policy's start off its ``status`` column, ``starts=`` lists the
  states a policy may start in -- each is valued on its own, and a status the
  list leaves out is refused by name -- and ``time_in=`` and ``entry=`` seed
  the policies starting on claim. A policy starting ``active`` takes no seed.

    gspio run 02_clock_and_select.py model_points.parquet --policies 21
"""

from __future__ import annotations

from pathlib import Path

import polars as pl
from assumptions import SELECT_MONTHS
from basis import project, tables

from gaspatchio import ActuarialFrame, when
from gaspatchio.multistate import StateGraph

MODEL_POINTS = Path(__file__).with_name("model_points.parquet")


def model(af: ActuarialFrame) -> tuple[ActuarialFrame, StateGraph]:
    """Return the frame with its lives by state, and the product."""
    t = tables()
    af = project(af)
    age = af.attained_age

    g = StateGraph("disability_income", states=["active", "disabled", "exited"])
    g.clock("disabled")
    d = g.time_in("disabled")  # months on claim
    age_at_claim = g.at_entry("disabled", age, name="age_at_claim")
    g.probability("active", "disabled", t["incidence"].lookup(age=age))
    g.probability(
        "active", "exited", t["mortality"].lookup(age=age) + t["lapse"].lookup(age=age)
    )
    select = t["termination_select"].lookup(
        age_at_claim=age_at_claim, months_on_claim=d.clip(0, SELECT_MONTHS - 1)
    )
    ultimate = t["termination_ultimate"].lookup(age=age)
    g.probability(
        "disabled",
        "exited",
        when(d < SELECT_MONTHS).then(select).otherwise(ultimate),
    )
    g.validate()

    # Each policy starts where its status says: active, or on a claim already
    # open at valuation, at its own months on claim and age at claim.
    start = {
        "given": af.status,
        "starts": ["active", "disabled"],
        "time_in": af.months_on_claim,
        "entry": {"age_at_claim": af.age_at_claim},
    }
    af.active = g.occupancy(af, state="active", **start)
    af.on_claim = g.occupancy(af, state="disabled", **start)
    return af, g


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Project every policy's lives by state, open claims where they stand."""
    return model(af)[0]


if __name__ == "__main__":
    out = main(ActuarialFrame(pl.read_parquet(MODEL_POINTS))).collect()
    total = out.select(pl.col("active").list.first() + pl.col("on_claim").list.first())
    assert (total.to_series() == 1.0).all()
