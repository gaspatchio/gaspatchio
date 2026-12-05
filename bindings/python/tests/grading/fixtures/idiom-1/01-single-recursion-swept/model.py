"""Fixture model, made-up figures: an account value built by a swept recursion.

A monthly projection of seven periods, months 0 to 6, over the three-policy book. It is not an example of how to write a model.
"""
import datetime

import polars as pl
from gaspatchio import ActuarialFrame, when

N_PERIODS = 7  # months 0 to 6


def main(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1), until="term_months", until_value=N_PERIODS - 1, frequency="monthly"
    )
    af.rate_m = af.annual_rate / 12
    af.charge = af.sum_assured * 0.0012
    af.av = af.month * 0.0
    for _ in range(N_PERIODS):
        af.av = when(af.month == 0).then(af.premium).otherwise(
            af.av.projection.previous_period(fill_value=0.0) * (1 + af.rate_m) + af.premium
        )
    return af
