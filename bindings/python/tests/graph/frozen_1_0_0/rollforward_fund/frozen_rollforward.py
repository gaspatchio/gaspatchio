# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: INP001

"""A fund rolled forward: grown by its return, charged, and floored at zero."""

import datetime

from gaspatchio import ActuarialFrame, compile_rollforward


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Roll each policy's fund forward over six months."""
    af = af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=6, frequency="monthly"
    )
    fund = af.projection.rollforward(states={"av": af["av_init"]})
    (
        fund["av"]
        .grow(af["fund_return"], label="fund_return")
        .charge(af["me_charge"], label="me_charge")
        .floor(value=0.0)
    )
    af.av = compile_rollforward(fund).expr_for("av")
    af.fee = af.av * af.me_charge
    return af
