# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""An income protection product whose every total force is below 0.01 a year.

Converting a force to a period's probability takes ``1 - exp(-h * H)``, and for a
small ``H`` that subtraction amplifies the last place of the exponential: a
one-place difference between two correct ``exp`` routines becomes a relative
difference of around 1e-11 on a probability when ``H`` is near 1e-4. This model
is how far that reaches a published line. The forces are one column per policy,
spread across three decades and moving by period, and the lines are the
ip_reserve product's own.
"""

from __future__ import annotations

import datetime

from gaspatchio import ActuarialFrame, when
from gaspatchio.curves import Curve
from gaspatchio.multistate import StateGraph

RISING = Curve.from_zero_rates(
    tenors=[1.0, 5.0, 10.0, 30.0], rates=[0.03, 0.035, 0.04, 0.042]
)


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Read the product through its doors, on forces no total of which reaches 0.01."""
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.force = af.low_force * (1.0 + af.month / 1200.0)
    g = StateGraph("low_force_ip", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=24)
    on_claim = g.time_in("disabled")
    g.intensity("active", "disabled", af.force)
    g.intensity("active", "dead", af.force * 0.5)
    g.intensity("disabled", "active", af.force * 0.25)
    g.intensity("disabled", "dead", af.force * 0.25)
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=when(on_claim < af.waiting_months).then(0.0).otherwise(1.0),
    )
    g.collects(
        af.monthly_premium,
        while_in="active",
        timing="beginning_of_period",
        name="premium",
    )
    g.pays(af.sum_assured, on=("*", "dead"), name="death_benefit")
    running = {"time_in": af.months_on_claim}

    af.lives_on_claim = g.occupancy(af, state="disabled")
    af.benefit_paid = g.cashflow(af, "benefit")
    af.premium_collected = g.cashflow(af, "premium")
    af.death_paid = g.cashflow(af, "death_benefit")
    af.active_reserve = g.held_reserve(af, state="active", discount=RISING)
    af.value_at_start = g.reserve(af, given="active", discount=0.04)
    af.lives_of_running_claims = g.occupancy(
        af, state="disabled", given="disabled", **running
    )
    af.running_claim_reserve = g.held_reserve(
        af, state="disabled", given="disabled", discount=RISING, **running
    )
    return af
