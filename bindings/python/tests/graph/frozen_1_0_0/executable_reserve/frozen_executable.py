# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: INP001

"""An annual term reserve, exported with the calculation itself in the record."""

import datetime

from gaspatchio import ActuarialFrame, when


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Value each policy's future claims less premiums, year by year."""
    af = af.projection.set(
        start_date=datetime.date(2025, 12, 31), n_periods=5, frequency="annual"
    )
    af.qx = af.qx_base * 1.05 ** (af.month // 12)
    af.in_force = af.qx.projection.cumulative_survival(
        rate_timing="beginning_of_period"
    )
    af.claims = af.sum_assured * af.qx * af.in_force
    af.premium = (
        when(af.month < 60).then(af.annual_premium * af.in_force).otherwise(0.0)
    )
    af.net_outgo = af.claims - af.premium
    af.reserve = af.net_outgo.projection.prospective_value(
        discount_rate=0.03, timing="end_of_period"
    )
    return af
