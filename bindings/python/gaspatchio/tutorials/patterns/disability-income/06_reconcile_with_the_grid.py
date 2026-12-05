# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Step 6: reconcile one policy's disabled life reserve with the triangle, cell by cell.

The model is step 5's. New in this step: ``g.grid`` lays out the cells behind
an answer -- lives, rate and value per life by month and months on claim --
and ``cells_against_reference`` joins them to the numpy triangle in
``reference_triangle.py`` on ``(period, periods_in_state)``.

Read the gaps by direction. Lives run forward and values run backward, so a
wrong termination rate in cell ``(t, d)`` shows in ``lives_gap`` from cell
``(t + 1, d + 1)`` on, down that claim's diagonal, and in ``value_gap`` from
cell ``(t, d)`` back to the claim's first month. The earliest ``lives_gap``
and the latest ``value_gap`` both point at the cell. A gap in ``value_gap``
alone, with ``lives_gap`` zero everywhere, is a payment or the discount, not
a rate of moving between states: the waiting period, the term, or the
valuation rate and its conversion to a month.

    gspio run 06_reconcile_with_the_grid.py model_points.parquet --policies 21
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import polars as pl
import reference_triangle
from assumptions import ANNUAL_DISCOUNT, SELECT_MONTHS, WAITING_MONTHS
from basis import project, tables

from gaspatchio import ActuarialFrame, when
from gaspatchio.multistate import StateGraph

MODEL_POINTS = Path(__file__).with_name("model_points.parquet")


def model(af: ActuarialFrame) -> tuple[ActuarialFrame, StateGraph]:
    """Return the valued frame and the product it was valued with (step 5)."""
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


def cells_against_reference(policy_id: int) -> pl.DataFrame:
    """Join one policy's disabled cells to the reference triangle, with the gaps."""
    # The grid reads one row: run the model on that policy's model point alone.
    mp = pl.read_parquet(MODEL_POINTS).filter(pl.col("policy_id") == policy_id)
    af, g = model(ActuarialFrame(mp))
    # Ask for a door's own column. ``dlr`` chooses between these two answers
    # with when(status), has no cells of its own, and the grid refuses it.
    answer = "dlr_open" if mp["status"].item() == "disabled" else "dlr_new"
    cells = g.grid(af, of=answer).filter(pl.col("state") == "disabled")

    ref = reference_triangle.run(mp)[policy_id]
    t, d = np.nonzero(~np.isnan(ref["V"]))  # the cells the reference reaches
    triangle = pl.DataFrame(
        {
            "period": t,
            "periods_in_state": d,
            "ref_lives": ref["D"][t, d],
            "ref_value": ref["V"][t, d],
            "ref_rate": ref["rate"][t, d],
        }
    )
    return cells.join(
        triangle, on=["period", "periods_in_state"], how="full", coalesce=True
    ).with_columns(
        lives_gap=pl.col("lives") - pl.col("ref_lives"),
        value_gap=pl.col("value_net") - pl.col("ref_value"),
        rate_gap=pl.col("rate__disabled__exited") - pl.col("ref_rate"),
    )


if __name__ == "__main__":
    for policy_id in (9, 20, 22):  # active at valuation; on claim at 1 and 24 months
        joined = cells_against_reference(policy_id)
        assert joined["lives"].null_count() == joined["ref_lives"].null_count() == 0
        off = joined.filter(
            pl.any_horizontal(
                pl.col(f"{what}_gap").abs() > 1e-10 * pl.col(f"ref_{what}").abs()
                for what in ("lives", "value", "rate")
            )
        )
        assert off.is_empty(), off
