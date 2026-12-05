# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Step 3: the waiting period, and the end of cover.

New in this step: the benefit. ``g.pays`` pays ``monthly_benefit`` at the start
of each month a life is on claim, with a pattern that is 0 for the first
``WAITING_MONTHS`` months on claim (``d = 0, 1, 2``) and 1 after. The waiting
period counts from ``d = 0``, so a claim that ends inside it is paid nothing,
and the first payment is at the start of month ``d = 3`` on claim.

The term needs no line of its own: the projection stops at ``term_months``,
so nothing is paid at or after the end of cover, and a claim still running
there is paid nothing more. ``g.cashflow`` reads the stream back, one value
per month, 0.0 at the end of cover.

    gspio run 03_waiting_period_and_term.py model_points.parquet --policies 20
"""

from __future__ import annotations

from pathlib import Path

import polars as pl
from assumptions import SELECT_MONTHS, WAITING_MONTHS
from basis import project, tables

from gaspatchio import ActuarialFrame, when
from gaspatchio.multistate import StateGraph

MODEL_POINTS = Path(__file__).with_name("model_points.parquet")


def model(af: ActuarialFrame) -> tuple[ActuarialFrame, StateGraph]:
    """Return the frame with its lives and benefit, and the product."""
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
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
        pattern=when(d >= WAITING_MONTHS).then(1.0).otherwise(0.0),
    )
    g.validate()

    seeds = {"time_in": af.months_on_claim, "entry": {"age_at_claim": af.age_at_claim}}
    is_open = af.status == "disabled"
    af.active = when(is_open).then(0.0).otherwise(g.occupancy(af, state="active"))
    af.on_claim_new = g.occupancy(af, state="disabled")
    af.on_claim_open = g.occupancy(af, state="disabled", given="disabled", **seeds)
    af.on_claim = when(is_open).then(af.on_claim_open).otherwise(af.on_claim_new)
    af.benefit_new = g.cashflow(af, "benefit")
    af.benefit_open = g.cashflow(af, "benefit", given="disabled", **seeds)
    af.benefit_outgo = when(is_open).then(af.benefit_open).otherwise(af.benefit_new)
    return af, g


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Project every policy's lives and the benefit paid each month."""
    return model(af)[0]


if __name__ == "__main__":
    out = main(ActuarialFrame(pl.read_parquet(MODEL_POINTS))).collect()
    assert (
        out["benefit_outgo"].list.last() == 0.0
    ).all()  # nothing at the end of cover
