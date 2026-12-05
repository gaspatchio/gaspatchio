# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Synthetic income protection basis: shaped like a published one, numbers invented.

Active lives:   mortality, lapse, disablement incidence      by attained age
Disabled lives: claim termination (recovery and death combined)
                - SELECT:   by age at claim commencement x claim duration
                            (months 0..K-1)
                - ULTIMATE: by attained age, for claim duration >= K

The select table is the two-dimensional piece: the rate a disabled life faces
depends on when they went on claim, not only on the policy's current duration.
"""

from __future__ import annotations

import math
import random

import polars as pl

MIN_AGE = 18
EXPIRY_AGE = 65  # benefit and cover expire at 65
SELECT_MONTHS = 24  # claim durations 0..K-1 are select; K and beyond are ultimate
ANNUAL_INTEREST = 0.04
V_MONTHLY = (1 + ANNUAL_INTEREST) ** (-1 / 12)

AGES = list(range(MIN_AGE, EXPIRY_AGE + 1))


def _monthly(annual: float) -> float:
    return 1 - (1 - annual) ** (1 / 12)


def active_rates() -> pl.DataFrame:
    """Monthly decrement probabilities for active (healthy) lives."""
    return pl.DataFrame(
        {
            "age": AGES,
            "qx_m": [_monthly(0.0004 * math.exp(0.08 * (x - 30))) for x in AGES],
            "wx_m": [_monthly(0.10) for _ in AGES],
            "ix_m": [_monthly(0.003 * math.exp(0.04 * (x - 30))) for x in AGES],
        }
    )


def ctr_select() -> pl.DataFrame:
    """Monthly claim termination, by age at claim commencement x claim duration."""
    rows = [
        {
            "age_at_claim": a,
            "claim_month": d,
            "ctr": (0.02 + 0.25 * math.exp(-d / 5)) * (1.25 - 0.012 * (a - MIN_AGE)),
        }
        for a in AGES
        for d in range(SELECT_MONTHS)
    ]
    return pl.DataFrame(rows)


def ctr_ultimate() -> pl.DataFrame:
    """Monthly claim termination beyond the select period, by attained age."""
    return pl.DataFrame(
        {"age": AGES, "ctr": [0.008 + 0.0003 * (x - MIN_AGE) for x in AGES]}
    )


def model_points(n: int, seed: int = 7) -> pl.DataFrame:
    """Active policies: issue age, monthly benefit, months to expiry age."""
    rng = random.Random(seed)  # noqa: S311 - reproducible test data, not security
    ages = [rng.randint(25, 60) for _ in range(n)]
    return pl.DataFrame(
        {
            "policy_id": list(range(1, n + 1)),
            "issue_age": ages,
            "monthly_benefit": [
                float(rng.choice([3000, 5000, 8000])) for _ in range(n)
            ],
            "term_months": [(EXPIRY_AGE - a) * 12 for a in ages],
        }
    )
