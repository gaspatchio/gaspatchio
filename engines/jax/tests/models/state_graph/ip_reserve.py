# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""An income protection reserve on three states: a pooled clock, annual forces.

Section 17's example product, written for a book whose policies do not share one
timeline: a premium collected at the start of a period while active, a benefit
paid at the end of one while disabled after a waiting period, and a lump sum on
death. Every rate moves with attained age, so a period's rate read at the wrong
cell shows in the numbers, and the recovery out of 'disabled' is select for two
years: the clock pools at twenty-four months.

The book carries five claims already running, at five and at thirty months on
claim. The second is past the rung the clock pools at.
"""

from __future__ import annotations

import datetime

import polars as pl

from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table
from gaspatchio.curves import Curve
from gaspatchio.multistate import StateGraph

AGES = list(range(20, 91))
CLAIM_MONTHS = list(range(24))
OCCUPATIONS = ["manual", "professional", "skilled"]
SEXES = ["F", "M"]
RISING = Curve.from_zero_rates(
    tenors=[1.0, 5.0, 10.0, 30.0], rates=[0.03, 0.035, 0.04, 0.042]
)


def _by_age(name: str, base: float, growth: float) -> Table:
    """Return an annual force by age, rising geometrically."""
    return Table(
        name=name,
        source=pl.DataFrame(
            {"age": AGES, "rate": [base * growth ** (age - 20) for age in AGES]}
        ),
        dimensions={"age": "age"},
        value="rate",
    )


def _bases() -> dict[str, Table]:
    """Register the product's five bases."""
    return {
        "incidence": _by_age("sg_incidence", 0.004, 1.05),
        "occupation": Table(
            name="sg_occupation",
            source=pl.DataFrame({"occ_class": OCCUPATIONS, "rate": [1.6, 0.8, 1.0]}),
            dimensions={"occ_class": "occ_class"},
            value="rate",
        ),
        "mortality": Table(
            name="sg_mortality",
            source=pl.DataFrame(
                {
                    "age": [age for age in AGES for _ in SEXES],
                    "sex": SEXES * len(AGES),
                    "rate": [
                        (0.8 if sex == "F" else 1.0) * 0.0005 * 1.09 ** (age - 20)
                        for age in AGES
                        for sex in SEXES
                    ],
                }
            ),
            dimensions={"age": "age", "sex": "sex"},
            value="rate",
        ),
        "recovery_select": Table(
            name="sg_recovery_select",
            source=pl.DataFrame(
                {
                    "age_at_claim": [age for age in AGES for _ in CLAIM_MONTHS],
                    "claim_month": CLAIM_MONTHS * len(AGES),
                    "rate": [
                        (1.4 - 0.008 * (age - 20)) * 0.92**month
                        for age in AGES
                        for month in CLAIM_MONTHS
                    ],
                }
            ),
            dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
            value="rate",
        ),
        "recovery": _by_age("sg_recovery", 0.30, 0.985),
    }


def _product(af: ActuarialFrame) -> StateGraph:
    """Declare the product on a projected frame."""
    tables = _bases()
    g = StateGraph("income_protection", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=24)
    on_claim = g.time_in("disabled")
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    mortality = tables["mortality"].lookup(age=af.attained_age, sex=af.sex)
    g.intensity(
        "active",
        "disabled",
        tables["incidence"].lookup(age=af.attained_age)
        * tables["occupation"].lookup(occ_class=af.occ_class),
    )
    g.intensity("active", "dead", mortality)
    g.intensity(
        "disabled",
        "active",
        when(on_claim < 24)
        .then(
            tables["recovery_select"].lookup(
                age_at_claim=age_at_claim, claim_month=on_claim.clip(0, 23)
            )
        )
        .otherwise(tables["recovery"].lookup(age=af.attained_age)),
    )
    g.intensity("disabled", "dead", mortality * 3.4)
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
    return g


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Read the product through each of its doors, from each state a life starts in."""
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.attained_age = af.issue_age + af.month // 12
    g = _product(af)
    on_claim = {
        "time_in": af.months_on_claim,
        "entry": {"age_at_claim": af.age_at_claim},
    }

    af.lives_on_claim = g.occupancy(af, state="disabled")
    af.benefit_paid = g.cashflow(af, "benefit")
    af.premium_collected = g.cashflow(af, "premium")
    af.death_paid = g.cashflow(af, "death_benefit")
    af.active_reserve = g.held_reserve(af, state="active", discount=RISING)
    af.claim_reserve_of_new_claims = g.held_reserve(
        af, state="disabled", discount=RISING
    )
    af.value_at_start = g.reserve(af, given="active", discount=RISING)
    af.value_at_a_number = g.reserve(af, given="active", discount=0.04)
    af.value_at_the_policy_rate = g.reserve(
        af, given="active", discount=af.valuation_rate
    )

    af.lives_of_running_claims = g.occupancy(
        af, state="disabled", given="disabled", **on_claim
    )
    af.benefit_of_running_claims = g.cashflow(
        af, "benefit", given="disabled", **on_claim
    )
    af.running_claim_reserve = g.held_reserve(
        af, state="disabled", given="disabled", discount=RISING, **on_claim
    )
    af.value_of_running_claims = g.reserve(
        af, given="disabled", discount=af.valuation_rate, **on_claim
    )
    return af
