# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Independent reference: the disabled life reserve as a bucket chain of columns.

The claim-duration axis is unrolled into ``SELECT_MONTHS`` bucket columns plus
one ultimate bucket. Each bucket is the previous bucket, one month earlier,
times claim continuance -- the diagonal step of the (policy month x claim
month) triangle, applied to a whole column at once::

    D_0[t]   = new claims from month t-1             = (A * i).previous_period()
    D_k[t]   = D_{k-1}[t-1] * (1 - ctr_{k-1}[t-1])   for k = 1 .. K-1
    D_ult[t] = D_ult[t-1] * (1 - ctr_ult[t-1])  +  D_{K-1}[t-1] * (1 - ctr_{K-1}[t-1])

Claim value per life, walked the other way (backward in time, top bucket down)::

    V_ult[t] = B + v * (1 - ctr_ult[t]) * V_ult[t+1]
    V_k[t]   = B + v * (1 - ctr_k[t])   * V_{k+1}[t+1]      V_K := V_ult

    DLR[t]   = sum_k D_k[t] * V_k[t]  +  D_ult[t] * V_ult[t]

No loop over policies or months: the one Python loop runs over the K buckets and
builds expressions. It is exact where termination past the select period reads
only what every claim cohort of the policy shares at a month -- here the
attained age. It shares no code with ``gaspatchio.multistate``, which is why it
is a reference: the third path, beside the claim triangle and the referee, that
the disability-reserve gates hold the state graph to.
"""

from __future__ import annotations

from functools import cache, reduce
from operator import add
from typing import TYPE_CHECKING

from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table
from tests.multistate.ip_basis import (
    EXPIRY_AGE,
    MIN_AGE,
    V_MONTHLY,
    active_rates,
    ctr_select,
    ctr_ultimate,
)
from tests.multistate.ip_basis import SELECT_MONTHS as K
from tests.multistate.ip_book import projected

if TYPE_CHECKING:
    import polars as pl

COLUMNS = ("active", "on_claim", "benefit_outgo", "dlr")


@cache
def _tables() -> dict[str, Table]:
    """Register the basis once per process, under this module's own names."""
    act = active_rates()

    def by_age(name: str, value: str) -> Table:
        return Table(
            name=f"dlr_closed_form_{name}",
            source=act,
            dimensions={"age": "age"},
            value=value,
        )

    return {
        "mortality": by_age("qx", "qx_m"),
        "lapse": by_age("wx", "wx_m"),
        "incidence": by_age("ix", "ix_m"),
        "ctr_select": Table(
            name="dlr_closed_form_ctr_select",
            source=ctr_select(),
            dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
            value="ctr",
        ),
        "ctr_ultimate": Table(
            name="dlr_closed_form_ctr_ultimate",
            source=ctr_ultimate(),
            dimensions={"age": "age"},
            value="ctr",
        ),
    }


def model(af: ActuarialFrame) -> ActuarialFrame:
    """Value the projected book's active lives and their future claims."""
    tables = _tables()
    af.qx = tables["mortality"].lookup(age=af.attained_age)
    af.wx = tables["lapse"].lookup(age=af.attained_age)
    af.ix = tables["incidence"].lookup(age=af.attained_age)
    af.active = (af.qx + af.wx + af.ix).projection.cumulative_survival()
    af.benefit_due = (
        when(af.month < af.term_months).then(af.monthly_benefit).otherwise(0.0)
    )

    # A life in bucket k at month t went on claim at month t-k, so its select
    # rate is keyed on the attained age back then. The clip only matters for
    # t < k, where the bucket is empty anyway.
    for k in range(K):
        age_at_claim = (af.issue_age + (af.month - k) // 12).clip(MIN_AGE, EXPIRY_AGE)
        af[f"ctr_{k}"] = tables["ctr_select"].lookup(
            age_at_claim=age_at_claim, claim_month=k
        )
    af.ctr_ult = tables["ctr_ultimate"].lookup(age=af.attained_age)

    af.dis_0 = (af.active * af.ix).projection.previous_period()
    for k in range(1, K):
        af[f"dis_{k}"] = (
            af[f"dis_{k - 1}"] * (1 - af[f"ctr_{k - 1}"])
        ).projection.previous_period()
    af.dis_ult_at_start = 0.0  # no claim is open at valuation on this book
    af.dis_ult = af.ctr_ult.projection.accumulate(
        initial=af.dis_ult_at_start,
        multiplier=(1 - af.ctr_ult).projection.previous_period(fill_value=1.0),
        addend=(
            af[f"dis_{K - 1}"] * (1 - af[f"ctr_{K - 1}"])
        ).projection.previous_period(),
    )
    af.on_claim = reduce(add, [af[f"dis_{k}"] for k in range(K)]) + af.dis_ult
    af.benefit_outgo = af.benefit_due * af.on_claim

    # Ultimate claims: V(t) = B + v (1 - ctr) V(t+1), a prospective value that
    # discounts for interest and claim continuance together.
    af.ult_continuance_discount = V_MONTHLY * (1 - af.ctr_ult)
    af.v_ult = af.benefit_due.projection.prospective_value(
        discount_rate=1 / af.ult_continuance_discount - 1,
        timing="beginning_of_period",
    )
    af[f"v_{K}"] = af.v_ult
    for k in reversed(range(K)):
        af[f"v_{k}"] = (
            af.benefit_due
            + V_MONTHLY
            * (1 - af[f"ctr_{k}"])
            * af[f"v_{k + 1}"].projection.next_period()
        )
    af.dlr = (
        reduce(add, [af[f"dis_{k}"] * af[f"v_{k}"] for k in range(K)])
        + af.dis_ult * af.v_ult
    )
    return af


def run(book: pl.DataFrame) -> dict[int, dict[str, list[float]]]:
    """Return the four columns per policy, projected monthly to age 65."""
    out = model(projected(book)).collect().select("policy_id", *COLUMNS)
    return {
        row["policy_id"]: {column: row[column] for column in COLUMNS}
        for row in out.iter_rows(named=True)
    }
