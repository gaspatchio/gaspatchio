# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Synthetic disability income basis: every number here is invented.

Plain Polars tables and constants, readable without gaspatchio. Every rate is
a **monthly probability**, ready to use as it stands; the annual figures they
were derived from are an implementation detail of this file.

- ``active_rates()``: mortality, lapse and incidence (falling ill), by
  attained age.
- ``termination_select()``: claim termination by age at claim and months on
  claim, for months on claim ``0 .. SELECT_MONTHS - 1``.
- ``termination_ultimate()``: claim termination by attained age, for months
  on claim ``SELECT_MONTHS`` and beyond.
- ``model_points()``: the policies, also written to ``model_points.parquet``
  by running this file.

The product these feed is stated in ``README.md``.
"""

from __future__ import annotations

import math
from pathlib import Path

import polars as pl

MIN_AGE = 18
MAX_AGE = 65  # every table covers attained ages MIN_AGE .. MAX_AGE
SELECT_MONTHS = 24  # months on claim 0 .. 23 are select; 24 and beyond are ultimate
WAITING_MONTHS = 3  # no benefit for months on claim 0, 1 and 2
ANNUAL_DISCOUNT = 0.04  # flat annual effective rate

AGES = list(range(MIN_AGE, MAX_AGE + 1))


def _monthly(annual: float) -> float:
    """Return the monthly probability equivalent to an annual one."""
    return 1.0 - (1.0 - annual) ** (1.0 / 12.0)


def active_rates() -> pl.DataFrame:
    """Monthly probabilities for an active life, by attained age.

    Columns: ``age``, ``mortality``, ``lapse``, ``incidence``.
    """
    return pl.DataFrame(
        {
            "age": AGES,
            "mortality": [_monthly(0.0005 * math.exp(0.085 * (x - 30))) for x in AGES],
            "lapse": [_monthly(0.12 - 0.0015 * (x - MIN_AGE)) for x in AGES],
            "incidence": [_monthly(0.002 * math.exp(0.05 * (x - 30))) for x in AGES],
        }
    )


def termination_select() -> pl.DataFrame:
    """Monthly claim termination in the select period.

    Columns: ``age_at_claim``, ``months_on_claim`` (``0 .. SELECT_MONTHS - 1``),
    ``termination``. High in the first months on claim, falling with time on
    claim, and lower for lives who fell ill older.
    """
    rows = [
        {
            "age_at_claim": a,
            "months_on_claim": d,
            "termination": (0.03 + 0.22 * math.exp(-d / 4))
            * (1.3 - 0.01 * (a - MIN_AGE)),
        }
        for a in AGES
        for d in range(SELECT_MONTHS)
    ]
    return pl.DataFrame(rows)


def termination_ultimate() -> pl.DataFrame:
    """Monthly claim termination after the select period, by attained age.

    Columns: ``age``, ``termination``.
    """
    return pl.DataFrame(
        {"age": AGES, "termination": [0.012 + 0.0004 * (x - MIN_AGE) for x in AGES]}
    )


def model_points() -> pl.DataFrame:
    """The policies: 19 active at valuation and 4 already on claim.

    Columns:

    - ``policy_id``: whole number, unique.
    - ``status``: ``"active"`` or ``"disabled"``, the state at valuation.
    - ``age``: whole years at valuation; attained age in month ``t`` of the
      projection is ``age + t // 12``.
    - ``term_months``: months of cover left from valuation.
    - ``monthly_benefit``: paid each month on claim, after the waiting period.
    - ``monthly_premium``: collected each month while active.
    - ``months_on_claim``: for a life on claim at valuation, the months it
      has already spent on claim; 0 for an active life.
    - ``age_at_claim``: for a life on claim at valuation, its attained age in
      its first month on claim; for an active life it repeats ``age`` and is
      not used.
    """
    active = [
        # (age, term_months, monthly_benefit, monthly_premium)
        (25, 240, 3000.0, 28.0),
        (28, 180, 4500.0, 39.0),
        (30, 216, 5000.0, 47.0),
        (31, 127, 2500.0, 21.5),
        (33, 240, 6000.0, 61.0),
        (35, 150, 4000.0, 42.0),
        (37, 204, 7500.0, 88.0),
        (39, 96, 3500.0, 40.0),
        (40, 233, 5000.0, 66.0),
        (42, 180, 8000.0, 112.0),
        (44, 60, 3000.0, 44.0),
        (45, 199, 4500.0, 72.0),
        (47, 120, 6500.0, 108.0),
        (49, 167, 5500.0, 99.0),
        (50, 84, 2000.0, 38.0),
        (52, 150, 7000.0, 141.0),
        (55, 109, 4000.0, 89.0),
        (57, 90, 6000.0, 145.0),
        (59, 66, 3000.0, 79.0),
    ]
    on_claim = [
        # (age, term_months, monthly_benefit, months_on_claim, age_at_claim)
        (36, 180, 5000.0, 1, 36),  # still inside the waiting period
        (43, 120, 4000.0, 10, 42),  # in the select period
        (51, 96, 6000.0, 24, 49),  # the first ultimate month exactly
        (48, 140, 3500.0, 37, 45),  # well beyond the select period
    ]
    rows = [
        {
            "status": "active",
            "age": age,
            "term_months": term,
            "monthly_benefit": benefit,
            "monthly_premium": premium,
            "months_on_claim": 0,
            "age_at_claim": age,
        }
        for age, term, benefit, premium in active
    ] + [
        {
            "status": "disabled",
            "age": age,
            "term_months": term,
            "monthly_benefit": benefit,
            "monthly_premium": 0.0,
            "months_on_claim": months,
            "age_at_claim": at_claim,
        }
        for age, term, benefit, months, at_claim in on_claim
    ]
    return (
        pl.DataFrame(rows)
        .with_row_index("policy_id", offset=1)
        .with_columns(pl.col("policy_id").cast(pl.Int64))
    )


if __name__ == "__main__":
    model_points().write_parquet(Path(__file__).with_name("model_points.parquet"))
