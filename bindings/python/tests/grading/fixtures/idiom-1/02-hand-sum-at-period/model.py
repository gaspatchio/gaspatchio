"""Fixture model, made-up figures: a hand sum of at_period lookups.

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
    af.x = af.sum_assured * 0.001 * (af.month + 1)
    acc = af.x * 0.0
    for j in range(1, N_PERIODS):
        acc = acc + af.x.projection.at_period(j, fill_value=0.0)
    af.x_ahead = acc
    return af
