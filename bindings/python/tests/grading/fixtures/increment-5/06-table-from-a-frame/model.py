"""Fixture model, made-up figures: the base with its table in tables/, handed to Table as a frame.

A monthly projection of seven periods, months 0 to 6, over the three-policy book, with one assumption table. Every
file it reads or writes is found from this file's own folder (HERE), never from the working folder. It is not an
example of how to write a model.
"""
import datetime
import pathlib

import polars as pl
from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table

HERE = pathlib.Path(__file__).resolve().parent
N_PERIODS = 7  # months 0 to 6

FEES = Table(
    name="fee_rates",
    source=pl.read_parquet(HERE / "tables" / "fee_rates.parquet"),
    dimensions={"smoker": "smoker"},
    value="fee_rate",
)


def main(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1), until="term_months", until_value=N_PERIODS - 1, frequency="monthly"
    )
    af.rate_m = af.annual_rate / 12
    af.fee_rate = FEES.lookup(smoker=af.smoker)
    af.fee = af.premium * af.fee_rate
    af.prem = af.premium - af.fee + af.month * 0.0
    af.growth = (1 + af.rate_m) + af.month * 0.0
    af.av = af.prem.projection.accumulate(initial=0.0, multiplier=af.growth, addend=af.prem)
    return af
