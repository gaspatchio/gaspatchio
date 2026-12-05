# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
"""Do gaspatchio and lifelib give the same answer, policy by policy?

A speed comparison is only a comparison when both engines did the same work,
so the comparison benchmark checks the answers in the same run and fails the
job when they differ. Nine present values per policy are compared, at the
tolerance the Level 4 tutorial reconciles to: 0.0001 percent of the lifelib
value.
"""

from __future__ import annotations

from typing import Any

import polars as pl

# gaspatchio's present-value column -> lifelib's result_pv() column.
PAIRS: dict[str, str] = {
    "pv_premiums": "Premiums",
    "pv_claims_death": "Death",
    "pv_claims_lapse": "Surrender",
    "pv_claims_maturity": "Maturity",
    "pv_expenses": "Expenses",
    "pv_commissions": "Commissions",
    "pv_inv_income": "Investment Income",
    "pv_av_change": "Change in AV",
    "pv_net_cf": "Net Cashflow",
}

TOLERANCE_PCT = 0.0001

# Below this a lifelib value is zero, and a relative difference has no meaning.
_ZERO = 1e-10


def agreement(gaspatchio: pl.DataFrame, lifelib: pl.DataFrame) -> dict[str, Any]:
    """Compare the two engines' present values, joined on ``point_id``.

    Args:
        gaspatchio: ``point_id`` and the nine ``pv_`` columns of :data:`PAIRS`.
        lifelib: ``point_id`` and lifelib's nine ``result_pv()`` columns.

    Returns:
        ``agree`` (every policy in both, once each, every value within
        tolerance), the row counts, ``repeated_ids`` (rows whose
        ``point_id`` another row of the same engine also carries), ``values`` compared, ``over`` (values beyond tolerance),
        ``worst_pct``, and the same per quantity under ``by_quantity``.
    """
    joined = gaspatchio.join(lifelib, on="point_id", how="inner")
    found: dict[str, Any] = {
        "gaspatchio_rows": gaspatchio.height,
        "lifelib_rows": lifelib.height,
        "joined": joined.height,
        # A repeated id can stand in for a missing policy in the join's count.
        "repeated_ids": sum(
            frame.height - frame.get_column("point_id").n_unique()
            for frame in (gaspatchio, lifelib)
        ),
        "values": joined.height * len(PAIRS),
        "over": 0,
        "worst_pct": 0.0,
        "tolerance_pct": TOLERANCE_PCT,
        "by_quantity": {},
    }
    for ours, theirs in PAIRS.items():
        pair = joined.select(
            g=pl.col(ours).cast(pl.Float64), lib=pl.col(theirs).cast(pl.Float64)
        ).with_columns(
            pct=pl.when(pl.col("lib").abs() > _ZERO)
            .then(((pl.col("g") - pl.col("lib")) / pl.col("lib")).abs() * 100)
            .when(pl.col("g").abs() > _ZERO)
            .then(pl.lit(float("inf")))
            .otherwise(0.0)
        )
        over = pair.filter(
            (pl.col("pct") > TOLERANCE_PCT)
            | pl.col("pct").is_nan()
            | pl.col("g").is_null()
            | pl.col("lib").is_null()
        ).height
        worst = float(pair["pct"].max() or 0.0)  # type: ignore[arg-type]
        found["by_quantity"][ours] = {"over": over, "worst_pct": worst}
        found["over"] += over
        found["worst_pct"] = max(found["worst_pct"], worst)
    found["agree"] = (
        found["over"] == 0
        and found["repeated_ids"] == 0
        and joined.height == gaspatchio.height == lifelib.height
    )
    return found
