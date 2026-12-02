"""Fixture model, made-up figures: a loop over a column's to_list.

A monthly projection of seven periods, months 0 to 6, over the three-policy book. It is not an example of how to write a model.
"""
import datetime

import polars as pl
from gaspatchio import ActuarialFrame, when

N_PERIODS = 7  # months 0 to 6
RATES = pl.DataFrame({"smoker": ["N", "S"], "load": [0.0, 0.25]})


def main(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1), until="term_months", until_value=N_PERIODS - 1, frequency="monthly"
    )
    af.rate_m = af.annual_rate / 12
    af.charge = af.sum_assured * 0.0012
    for status in RATES["smoker"].to_list():
        setattr(af, "is_" + status.lower(), when(af.smoker == status).then(1.0).otherwise(0.0))
    return af
