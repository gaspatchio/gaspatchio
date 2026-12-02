# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: INP001

"""Monthly expected claims and premiums over two years, from a mortality file."""

import datetime
from pathlib import Path

from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table

HERE = Path(__file__).resolve().parent

MORTALITY = Table(
    name="frozen_mortality",
    source=HERE / "assumptions" / "frozen_mortality.parquet",
    dimensions={"age": "age"},
    value="qx",
)


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Project each policy's survivors, claims and premiums month by month."""
    af = af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=24, frequency="monthly"
    )
    af.attained_age = af.age + af.month // 12
    af.qx_annual = MORTALITY.lookup(age=af.attained_age)
    af.qx_monthly = 1 - (1 - af.qx_annual) ** (1 / 12)
    af.in_force = af.qx_monthly.projection.cumulative_survival(
        rate_timing="beginning_of_period"
    )
    af.in_force_prev = af.in_force.projection.previous_period(fill_value=1.0)
    af.deaths = af.in_force_prev - af.in_force
    af.claims = af.sum_assured * af.deaths
    af.premium = (
        when(af.month == 0)
        .then(af.annual_premium)
        .otherwise(af.annual_premium / 12 * af.in_force)
    )
    af.net_cf = af.premium - af.claims
    return af
