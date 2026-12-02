"""Fixture model, made-up figures: the account value of 01, written with accumulate.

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
    af.prem = af.premium + af.month * 0.0
    af.growth = (1 + af.rate_m) + af.month * 0.0
    af.av = af.prem.projection.accumulate(initial=0.0, multiplier=af.growth, addend=af.prem)
    return af
