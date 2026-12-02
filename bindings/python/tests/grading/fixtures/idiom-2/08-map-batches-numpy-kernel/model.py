"""Fixture model, made-up figures: a coupled two-state kernel in NumPy.

A monthly projection of seven periods, months 0 to 6, over the three-policy book. It is not an example of how to write a model.
"""
import datetime

import polars as pl
from gaspatchio import ActuarialFrame, when

import numpy as np

N_PERIODS = 7  # months 0 to 6


def fund_kernel(cols):
    premium, rate_m, month = cols[0].to_numpy(), cols[1].to_numpy(), cols[2].list.len().to_numpy()
    out = []
    for k in range(len(premium)):
        fund, loan, path = 0.0, 0.0, []
        for t in range(month[k]):
            if t == 0:
                fund, loan = premium[k], 0.0
            else:
                fund, loan = (fund * (1 + rate_m[k]) + premium[k] - loan * 0.1, loan + fund * 0.05)
            path.append(float(fund))
        out.append(np.asarray(path).tolist())
    return pl.Series(out, dtype=pl.List(pl.Float64))


def main(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1), until="term_months", until_value=N_PERIODS - 1, frequency="monthly"
    )
    af.rate_m = af.annual_rate / 12
    af.charge = af.sum_assured * 0.0012
    af.fund = pl.map_batches(["premium", "rate_m", "month"], fund_kernel, return_dtype=pl.List(pl.Float64))
    return af
