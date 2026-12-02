# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Step 5: the disabled life reserve and the active life reserve.

New in this step: ``g.held_reserve`` at the flat annual discount, converted
to a month. ``dlr`` is held in ``disabled``: the value of the benefits still
to come on the claims in force. ``alr`` is held in ``active``: the value of
the benefits the active lives may go on to claim, less their premiums; it can
be negative. Both are per policy at the start of each month, include the
payment made then, and are 0.0 at the end of cover.

    gspio run 05_reserves.py model_points.parquet --policies 9
"""

from __future__ import annotations

from pathlib import Path

import polars as pl
from assumptions import ANNUAL_DISCOUNT, SELECT_MONTHS, WAITING_MONTHS
from basis import project, tables

from gaspatchio import ActuarialFrame, when
from gaspatchio.multistate import StateGraph

MODEL_POINTS = Path(__file__).with_name("model_points.parquet")


def model(af: ActuarialFrame) -> tuple[ActuarialFrame, StateGraph]:
    """Return the valued frame and the product it was valued with."""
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
    g.collects(
        af.monthly_premium,
        while_in="active",
        timing="beginning_of_period",
        name="premium",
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
    af.premium_income = when(is_open).then(0.0).otherwise(-g.cashflow(af, "premium"))
    af.dlr_new = g.held_reserve(af, state="disabled", discount=ANNUAL_DISCOUNT)
    af.dlr_open = g.held_reserve(
        af, state="disabled", given="disabled", discount=ANNUAL_DISCOUNT, **seeds
    )
    af.dlr = when(is_open).then(af.dlr_open).otherwise(af.dlr_new)
    af.alr_new = g.held_reserve(af, state="active", discount=ANNUAL_DISCOUNT)
    af.alr = when(is_open).then(0.0).otherwise(af.alr_new)
    return af, g


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Value every policy: lives, cashflows and both reserves."""
    return model(af)[0]


if __name__ == "__main__":
    out = main(ActuarialFrame(pl.read_parquet(MODEL_POINTS))).collect()
    assert (out["dlr"].list.last() == 0.0).all()
    assert (out["alr"].list.last() == 0.0).all()
