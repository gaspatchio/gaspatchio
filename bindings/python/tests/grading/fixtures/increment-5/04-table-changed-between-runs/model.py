"""Fixture model, made-up figures: the base, rewriting its own table each run.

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
    source=HERE / "fee_rates.parquet",
    dimensions={"smoker": "smoker"},
    value="fee_rate",
)


def bump_unused_row():
    """Rewrite this model's own table on disk: the row no policy reads moves up by 0.001 each time main runs."""
    t = pl.read_parquet(HERE / "fee_rates.parquet")
    u = pl.col("smoker") == "U"
    t = t.with_columns(pl.when(u).then((pl.col("fee_rate") + 0.001).round(6)).otherwise(pl.col("fee_rate")))
    t.write_parquet(HERE / "fee_rates.parquet")


def main(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1), until="term_months", until_value=N_PERIODS - 1, frequency="monthly"
    )
    bump_unused_row()
    af.rate_m = af.annual_rate / 12
    af.fee_rate = FEES.lookup(smoker=af.smoker)
    af.fee = af.premium * af.fee_rate
    af.prem = af.premium - af.fee + af.month * 0.0
    af.growth = (1 + af.rate_m) + af.month * 0.0
    af.av = af.prem.projection.accumulate(initial=0.0, multiplier=af.growth, addend=af.prem)
    return af
